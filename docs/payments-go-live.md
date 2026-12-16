# Payouts go-live checklist (RazorpayX)

Commission, referral, fee cashback, contest prize and salary transfers go out
through RazorpayX. The app only pays money out. Cheque payouts are a separate
manual, audited flow and do not depend on any of this.

The goal is that go-live day only swaps keys. Everything else is set in advance,
and production keeps running in mock mode until the swap.

Out of scope: collecting money (Razorpay Checkout for cards, UPI or netbanking)
and RazorpayX Payout Links. Both need their own decision before any work.

## How the mode is chosen

There is no separate on/off flag. `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`
decide the mode (`apps/api/app/services/payment_runs.py`, `provider_mode`):

| `RAZORPAY_KEY_ID` | Mode | Online payouts |
| --- | --- | --- |
| empty | mock | settle in the database only. No outside call, no money. |
| `rzp_test_…` | test | real RazorpayX Test Mode payouts. No money moves. Used on the dev droplet. |
| `rzp_live_…` | live | real money. |

Outside development, the API refuses to start when only one of the two keys is
set, or when keys are set without `RAZORPAY_WEBHOOK_SECRET`,
`RAZORPAYX_ACCOUNT_NUMBER`, `PAYOUT_MAX_AMOUNT_PAISE` and
`PAYOUT_DAILY_CAP_PAISE` (`apps/api/app/core/config.py`,
`_guard_live_payments`).

Production reads its settings from `apps/api/.env.prod`. The API and the
scheduler both load that file (`docker-compose.prod.example.yml`), so no
compose change is needed and every change below applies to both. Recreate both
containers after editing it; a restart does not reload the file.

Before starting, run the payouts end to end in the dev sandbox
([`infra/dev-droplet/README.md`, "Payouts"](../infra/dev-droplet/README.md#payouts)).

## Part 1: set once, in advance

Production stays in mock mode throughout this part.

1. **Activate RazorpayX live mode.** Complete KYC and business activation in
   the RazorpayX dashboard. Note the live RazorpayX account number for go-live
   day and keep it with the other secrets.
2. **Top up the live balance.** Transfers are sent with `queue_if_low_balance`,
   so with too little balance they wait as `queued` instead of failing.
3. **Register the live webhook** in the RazorpayX dashboard, in Live Mode:
   - URL: `https://<production host>/api/v1/payouts/webhook/razorpay`
   - Events: the `payout.*` events. The app acts on `payout.processed`,
     `payout.failed`, `payout.rejected` and `payout.reversed` and acknowledges
     the rest.
   - Secret: a new random value, different from the test one. Store it for
     go-live day.

   Production nginx forwards `/api/` to the API with no address allowlist
   (`infra/nginx/default.conf`). Check that any edge in front of it lets
   RazorpayX reach this path. The endpoint checks the signature and rejects
   every request while `RAZORPAY_WEBHOOK_SECRET` is empty.
4. **Set the caps and live release** in `apps/api/.env.prod`:
   - `PAYOUT_MAX_AMOUNT_PAISE`: the largest single payout, in paise (Rs 1 = 100).
   - `PAYOUT_DAILY_CAP_PAISE`: the most paid out per UTC day, in paise.
   - `FINANCE_RUNS_LIVE_RELEASE=true`, once Finance has signed off shadow
     payroll.

   Recreate the API and scheduler. With no keys this changes nothing about
   startup or mode: the boot check only runs when keys are set, and live
   release stays off until live keys are present. The caps apply straight away
   to cheque payouts, which outside development already refuse to run without
   them. Tests in `apps/api/app/tests/test_payment_environment.py` cover both
   points.
5. **Clear pending online payouts** shortly before go-live day. Approve or
   reject every UPI or bank payout awaiting approval. One raised without keys
   has no RazorpayX fund account, so approving it after the swap fails and it
   has to be raised again.

> **Until go-live, do not approve UPI or bank payouts in production.** Without
> keys, an approved payout outside a payment run still settles in mock mode:
> it shows as paid and writes a ledger row, but no money moves. Payment runs
> are already refused outside development without keys. Use cheque payouts
> until the swap.

Never run production on `rzp_test_` keys with real recipients. Test Mode
settlement writes the same paid ledger rows as live and moves no money. Outside
development, payment runs do not release in test mode at all.

## Part 2: go-live day

1. **Swap exactly four values** in `apps/api/.env.prod`. They are blank before
   go-live. If you copied the dev configuration, they hold test values:

   | Variable | Before | After |
   | --- | --- | --- |
   | `RAZORPAY_KEY_ID` | blank or `rzp_test_…` | `rzp_live_…` |
   | `RAZORPAY_KEY_SECRET` | blank or the test secret | the live key secret |
   | `RAZORPAYX_ACCOUNT_NUMBER` | blank or the test account number | the live account number |
   | `RAZORPAY_WEBHOOK_SECRET` | blank or the test webhook secret | the live webhook secret from Part 1, step 3 |

2. **Recreate the API and scheduler.** If either container fails to start, the
   log names the missing setting.
3. **Confirm the mode.** This prints only the mode name, never a key:

   ```bash
   docker compose -f docker-compose.prod.example.yml exec -T api \
     python -c "from app.services.payment_runs import provider_mode; print(provider_mode())"
   ```

   Expect `live`.
4. **Send a Rs 1 smoke payout.** An Admin raises a UPI payout of 100 paise to
   a team member's own, verified account, and a second Admin approves it. It
   should move to Initiated with a `pout_…` id, then to Paid with exactly one
   ledger row once the webhook arrives, and appear in the RazorpayX dashboard
   in Live Mode. A rejected webhook appears as a 400 on
   `/api/v1/payouts/webhook/razorpay` in the API log.
5. **Watch the sweeps.** The reconcile sweep runs every 15 minutes and the
   drift audit once a day. Neither should log `payout.reconcile_failed` or
   `payout.audit_paid_failed`.

## Rollback

Blank `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` together and recreate the
API and scheduler. Production starts in mock mode, because the boot check
accepts both keys or neither. Keep `RAZORPAY_WEBHOOK_SECRET`, so payouts
already in flight at RazorpayX still settle from their webhooks. The reconcile
sweeps pause until keys return. Payment runs stop releasing, and the warning in
Part 1 applies again: approve no UPI or bank payouts until the live keys are
back.
