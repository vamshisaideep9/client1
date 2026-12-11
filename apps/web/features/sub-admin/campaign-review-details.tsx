import type { Banner } from "@/lib/banners-api";

type ReviewDetails = Pick<Banner, "creator_name" | "created_at" | "submitted_at" | "starts_at" | "ends_at">;

const dateTime = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});

function timestamp(value: string | null | undefined, empty: string) {
  return value ? `${dateTime.format(new Date(value))} IST` : empty;
}

export function CampaignReviewDetails({ campaign }: { campaign: ReviewDetails }) {
  const details = [
    ["Created by", campaign.creator_name || "Not recorded"],
    ["Created at", timestamp(campaign.created_at, "Not recorded")],
    ["Approval requested at", timestamp(campaign.submitted_at, "Not recorded")],
    ["Starts at", timestamp(campaign.starts_at, "On approval")],
    ["Ends at", timestamp(campaign.ends_at, "No end scheduled")],
  ];
  return <dl className="grid gap-3 text-sm sm:grid-cols-2">
    {details.map(([label, value]) => <div key={label}>
      <dt className="text-text-secondary">{label}</dt><dd className="font-medium">{value}</dd>
    </div>)}
  </dl>;
}
