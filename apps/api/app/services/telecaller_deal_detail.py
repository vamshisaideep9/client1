"""One property deal from start to end, for the Telecaller holding its lead.

Client feedback round 5, item 5. Everything is read on the caller's own
request session, so RLS decides which rows exist: the deal and its lead (the
caller must hold the lead), the listing, the client's enquiries and site visits
for that listing on this lead, the deal's stage history
(``property_deal_status_history``), the caller's own field tasks on the lead
and the caller's own calls about the deal, its visits or its enquiries.

Pickup status and times come from ``telecaller_visit_pickups``, a confined
database function: ``vehicle_arrangements`` stays closed to Telecallers and
the function returns no address, driver, phone or vehicle.

Values pass through the Admin's Telecaller field rules exactly as on the lead
page: the quoted price, booking amount and status reason (on every stage too)
are left out when the Admin hides them. No commission, payout, KYC document or
driver data is read here.
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import and_, bindparam, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enquiry import Enquiry
from app.models.lead_activity import LeadActivity
from app.models.property import Property
from app.models.property_deal import PropertyDeal, PropertyDealStatusHistory
from app.models.site_visit import SiteVisit
from app.schemas.telecaller import (
    DealPropertySummaryRead,
    DealSiteVisitRead,
    DealStageRead,
    DealTaskRead,
    DealVisitPickupRead,
    TelecallerPropertyDealDetailRead,
    TelecallerPropertyEnquiryRead,
)
from app.services.field_visibility import project_values
from app.services.lead_requests_view import FieldModes
from app.services.profile_metadata import task_staff_for_ids
from app.services.properties import cover_fields, image_urls, media_by_property
from app.services.telecaller import list_tasks_for_lead, to_activity_read

# The database function refuses more ids than this per call.
PICKUP_BATCH = 100

_PICKUPS = text("SELECT * FROM telecaller_visit_pickups(:ids)").bindparams(
    bindparam("ids", type_=ARRAY(PG_UUID(as_uuid=True)))
)

# Stage order breaks ties between stages stamped at the same moment (a forward
# jump, rebuilt from earlier records). Side branches and the end come last.
_STAGE_ORDER = (
    "new",
    "contacted",
    "site_visit_done",
    "negotiation",
    "booked",
    "agreement_signed",
)
_STAGE_RANK = {status: index for index, status in enumerate(_STAGE_ORDER)}


def _stage_rank(status: str) -> int:
    return _STAGE_RANK.get(status, len(_STAGE_ORDER))


async def visit_pickups(
    db: AsyncSession, visit_ids: Iterable[UUID]
) -> dict[UUID, DealVisitPickupRead]:
    """Pickup status and times of the caller's own leads' visits, by visit."""
    ids = list(dict.fromkeys(visit_ids))
    pickups: dict[UUID, DealVisitPickupRead] = {}
    for start in range(0, len(ids), PICKUP_BATCH):
        for row in await db.execute(_PICKUPS, {"ids": ids[start : start + PICKUP_BATCH]}):
            pickups[row.visit_uuid] = DealVisitPickupRead(
                status=row.pickup_status,
                scheduled_at=row.pickup_scheduled_at,
                completed_at=row.pickup_completed_at,
                cancelled_at=row.pickup_cancelled_at,
            )
    return pickups


async def _listing(db: AsyncSession, prop: Property | None) -> DealPropertySummaryRead | None:
    """The listing as the client pages show it, cover included. ``None`` once
    the listing is withdrawn (an inactive listing is Admin-only)."""
    if prop is None:
        return None
    cover = cover_fields(prop)
    cover_image_url: str | None = None
    if cover["cover_visible"]:
        images = image_urls(await media_by_property(db, [prop.id]))[prop.id]
        cover_image_url = images[0] if images else cover["image"]
    return DealPropertySummaryRead(
        id=prop.id,
        title=prop.title,
        location=prop.location,
        type=prop.type,
        price_display=prop.price_display,
        listing_intent=str(prop.listing_intent),
        category=str(prop.category),
        property_subtype=str(prop.property_subtype) if prop.property_subtype else None,
        bhk=prop.bhk,
        area_sqft=prop.area_sqft,
        furnishing=str(prop.furnishing) if prop.furnishing else None,
        construction_status=str(prop.construction_status) if prop.construction_status else None,
        developer_name=prop.developer_name,
        meta=prop.meta,
        cover_image_url=cover_image_url,
    )


def _stage(row: PropertyDealStatusHistory, modes: FieldModes) -> DealStageRead:
    # The stage reason is the deal's status reason at that moment, so the same
    # field rule applies; a hidden reason is left out of every stage.
    shown = project_values(modes, "property_deal", {"status_reason": row.reason})
    return DealStageRead(
        from_status=row.from_status,
        status=row.to_status,
        at=row.changed_at,
        actor_role=row.actor_role,
        source=row.source,
        **({"reason": shown["status_reason"]} if "status_reason" in shown else {}),
    )


async def load_deal_detail(
    db: AsyncSession, deal: PropertyDeal, modes: FieldModes
) -> TelecallerPropertyDealDetailRead:
    """The full picture of ``deal``. ``deal`` must come from
    ``get_deal_for_telecaller`` (the caller holds its lead), property loaded."""
    property_ref = str(deal.property_id)

    enquiries = list(
        (
            await db.scalars(
                select(Enquiry)
                .where(Enquiry.lead_uuid == deal.lead_uuid, Enquiry.property_ref == property_ref)
                .order_by(Enquiry.created_at, Enquiry.id)
            )
        ).all()
    )

    visit_filter = and_(
        SiteVisit.lead_uuid == deal.lead_uuid, SiteVisit.property_ref == property_ref
    )
    if deal.site_visit_uuid is not None:
        visit_filter = or_(visit_filter, SiteVisit.id == deal.site_visit_uuid)
    visits = list(
        (
            await db.scalars(
                select(SiteVisit).where(visit_filter).order_by(SiteVisit.created_at, SiteVisit.id)
            )
        ).all()
    )
    pickups = await visit_pickups(db, (visit.id for visit in visits))

    history = list(
        (
            await db.scalars(
                select(PropertyDealStatusHistory).where(
                    PropertyDealStatusHistory.deal_uuid == deal.id
                )
            )
        ).all()
    )
    history.sort(key=lambda row: (row.changed_at, _stage_rank(row.to_status), str(row.id)))

    tasks = await list_tasks_for_lead(db, deal.lead_uuid)
    task_staff = await task_staff_for_ids(db, (task.id for task in tasks))

    request_links = [LeadActivity.property_deal_uuid == deal.id]
    if visits:
        request_links.append(LeadActivity.site_visit_uuid.in_([visit.id for visit in visits]))
    if enquiries:
        request_links.append(LeadActivity.enquiry_uuid.in_([enquiry.id for enquiry in enquiries]))
    activities = list(
        (
            await db.scalars(
                select(LeadActivity)
                .where(LeadActivity.lead_uuid == deal.lead_uuid, or_(*request_links))
                .order_by(LeadActivity.created_at.desc(), LeadActivity.id)
            )
        ).all()
    )

    return TelecallerPropertyDealDetailRead(
        id=deal.id,
        deal_ref=deal.deal_ref,
        lead_uuid=deal.lead_uuid,
        status=deal.status,
        opened_at=deal.opened_at,
        closed_at=deal.closed_at,
        listing=await _listing(db, deal.property),
        enquiries=[
            TelecallerPropertyEnquiryRead.model_validate(enquiry, from_attributes=True)
            for enquiry in enquiries
        ],
        site_visits=[
            DealSiteVisitRead.model_validate(visit, from_attributes=True).model_copy(
                update={"pickup": pickups.get(visit.id)}
            )
            for visit in visits
        ],
        timeline=[_stage(row, modes) for row in history],
        tasks=[
            DealTaskRead.model_validate(task, from_attributes=True).model_copy(
                update=task_staff[task.id].model_dump() if task.id in task_staff else {}
            )
            for task in tasks
        ],
        activities=[to_activity_read(activity) for activity in activities],
        **project_values(
            modes,
            "property_deal",
            {
                "price_quoted": deal.price_quoted,
                "booking_amount": deal.booking_amount,
                "status_reason": deal.status_reason,
            },
        ),
    )
