"""Record private payment milestones alongside the committed financial transition."""

from alembic import op

revision = "f222a2b3c4d6"
down_revision = "f221a2b3c4d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'transaction_updated'")
    # All financial producers (manual, gateway, reconciliation) write as the owner.
    # Invoker rights preserve existing grants. Rolling back the payment also rolls back its notice.
    op.execute("""
        CREATE FUNCTION notify_ledger_transition() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
        DECLARE milestone text;
        BEGIN
            IF NEW.user_uuid IS NULL OR
                (TG_OP = 'UPDATE' AND OLD.status IS NOT DISTINCT FROM NEW.status) THEN
                RETURN NEW;
            END IF;
            milestone := CASE WHEN NEW.amount_paise < 0 THEN 'reversed' ELSE NEW.status::text END;
            INSERT INTO public.notifications (id,user_uuid,type,title,body,href,created_at)
            VALUES (gen_random_uuid(), NEW.user_uuid, 'transaction_updated',
                'Transaction ' || milestone,
                initcap(replace(NEW.type::text, '_', ' ')) || ' ' || milestone ||
                '. Receipt TXN-' || NEW.id::text || '.',
                '/dashboard/transactions?transaction=' || NEW.id::text, now());
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER ledger_transition_notice AFTER INSERT OR UPDATE OF status
        ON transactions FOR EACH ROW EXECUTE FUNCTION notify_ledger_transition()
    """)
    op.execute("""
        CREATE FUNCTION notify_payout_transition() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
        BEGIN
            IF NEW.recipient_user_uuid IS NULL OR NEW.status::text IN ('paid', 'reversed') OR
                (TG_OP = 'UPDATE' AND OLD.status IS NOT DISTINCT FROM NEW.status) THEN
                RETURN NEW;
            END IF;
            INSERT INTO public.notifications (id,user_uuid,type,title,body,href,created_at)
            VALUES (gen_random_uuid(), NEW.recipient_user_uuid, 'transaction_updated',
                initcap(replace(NEW.type::text, '_', ' ')) || ' payment update',
                'Payment ' || NEW.id::text || ' is ' || replace(NEW.status::text, '_', ' ') || '.',
                NULL, now());
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER payout_transition_notice AFTER INSERT OR UPDATE OF status
        ON payouts FOR EACH ROW EXECUTE FUNCTION notify_payout_transition()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER payout_transition_notice ON payouts")
    op.execute("DROP TRIGGER ledger_transition_notice ON transactions")
    op.execute("DROP FUNCTION notify_payout_transition()")
    op.execute("DROP FUNCTION notify_ledger_transition()")
