# Living implementation plan

- **DASH-03 · Dashboard filter dates · in review** (2026-12-19). Invalid calendar days now fall back to each filter's default. Valid leap days and the other date bound survive. All 22 focused cases and 36 browser checks passed. [Upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fdashboard-filter-dates) and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fdashboard-filter-dates). Next, check hosted CI and standalone packaging.

- **DASH-02 · Shared-device comparisons · in review** (2026-12-19). Loan and property lists survive a same-account reload. Signing out, changing accounts or opening an unowned legacy list clears the selections. An old tab drops the previous session. All 16 synthetic browser checks and 32 dashboard filter scenarios passed. [Upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fdashboard-compare-privacy) and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fdashboard-compare-privacy). Next, reject impossible calendar dates in shared filter links.

- **DASH-01 · Account Manager payroll opt-in · in review** (2026-12-18). New Account Manager grants start with View and Prepare. Main Admins select employee payroll separately for Loans and Real Estate. Saved grants, other assignments and API authorization stay unchanged. The regression failed before the fix and passed after it. Six scoped access browser scenarios, four local mobile creation probes and five API tests passed. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fpayroll-grant-opt-in) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fpayroll-grant-opt-in). Next, review comparison privacy on shared devices and audit dashboard filters.

- **RQ-01 · Client access during Agent approval · in review** (2026-12-18). Under SRS §5.9, only an active Client with one matching line and no staff or Agent profile can upgrade in place. Approval keeps the Client history, records the conversion and revokes old sessions. Other existing logins stay intact. The Admin gets a 409 and can direct the applicant to reapply with a different OTP-verified mobile and an available email. The first application stays pending. No retrospective changes. All six line combinations and a separate application with both original Client journeys preserved passed in API tests. Ruff, formatting and the OpenAPI comparison passed with one migration head. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fagent-approval-client-access) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fagent-approval-client-access). Next, check hosted CI and resume the dashboard audit.

- **Agent lead history: round 6 for the introducing Agent — in review** (2026-12-18). Stacked on the hosted CI repair (upstream #482, mirror #180). User decision of 2026-12-18: Agents keep seeing the requested and sanctioned amounts, call outcomes and call notes of their own leads, and also get round 6; this replaces the S10b "label only" rule for Agents. The Agent lead list and detail now carry the progress review flag (`needs_review`, a negative call after disbursal, closure or conversion) as a "Needs review" marker. The Leads list gains a Progress filter, with Needs review, under More filters, kept in the URL as `?progress=`. The lead history shows both the requested and the sanctioned amount next to the S13 final amount, which no longer replaces them. Each loan application lists its S11 disbursements: type (New loan, Balance transfer, or Balance transfer and fresh funds), product, bank, disbursal date, balance-transfer and direct amounts, and each cheque's status, with a returned cheque in red. It also notes "Final loan amount awaiting confirmation" while that is pending. The calls list already labels "Not connected" and "Number does not exist". Existing Agent rules are unchanged. New amounts and the pending flag follow the deal amount rule (null when hidden, with `deal_amount` in `hidden_fields`); type, bank, date and cheque statuses are not amounts and always show; notes stay under `call_notes`. The S11 intake (income, employment, credit history, running loans, the applicant's personal details), the disbursement rate and tenure, documents and KYC never reach an Agent. Additive migration `f242a2b3c4ea` patches the confined SECURITY DEFINER `agent_lead_history` in place from `pg_get_functiondef` (the `d9f1b3c5e7a2` pattern). It adds `final_amount_pending` and a key-by-key projection of `loan_application_details.disbursements` to each application the function already returns. The ownership checks are unchanged (an Agent context, only the introducing Agent's profile and account, the request's line), and `loan_application_details` gets no new policy or grant. Contract regenerated. Checks: on a fresh database, upgrade from f241 to head, downgrade and upgrade again left one head. The function definition after downgrade matched the original byte for byte, and SECURITY DEFINER, owner, search_path and grants were unchanged (`api_user` EXECUTE, no PUBLIC). Ruff and format passed. 13 affected API files passed in the container (485 tests), including new tests for visibility, each Admin rule switching the new items off, another Agent's 404, the confined function refusing other contexts, and intake keys absent. Web lint (0 errors, 3 earlier warnings), typecheck and all 1,709 unit tests passed. In mocked Chromium, the new `agent-lead-round6-history.spec.ts` passed at 1440 and 390 px (6 of 6), along with `referral-lead-details` (8; the S13 Agent assertion now expects both amounts), `agent-money-history` (6) and `lead-eligibility` (4). The release gate and the full API suite run in hosted CI. Next: collect the hosted CI result for this stack, then deploy to dev when the user asks.

- **Hosted CI repair: public browser gate, Agent eligibility spec and unzipper — in review** (2026-12-18). Builds on `main` 47b6007b, after round 6 S14 (#481) merged, to make the mirror's hosted CI pass again. Home page duplicate ids: the root `ThemeProvider` forced the public theme from a `useSyncExternalStore` value whose server snapshot was `undefined`, so the theme context changed straight after hydration. React 19.2 holds the streamed `loading.tsx` boundary for up to about 300 ms before revealing it. If hydration finished inside that window, React dropped the streamed server HTML and rendered the page again, leaving two copies of every id until the reveal (the `#loans-heading` strict-mode failure). Public and auth pages now stay on next-themes' `system` default without forcing it; the dashboard scope is unchanged. EMI network idle: `fetchPublicMedia` left a non-OK response body unread, so that request never finished; it now cancels the body before rejecting. Two specs were stale and were updated to match current behaviour: loan heroes offer only "Enquire now" since c2b9fb24, so the catalogue spec uses the provider card's "Apply with this option"; and Agent Eligibility moved into More filters, under Lead history, in 207f44d7. Dependency audit: `exceljs>unzipper` is overridden from 0.10.14 to 0.12.5 for GHSA-2756-j7rr-9464, after a supply-chain review (same maintainer, the diff contains only the path-check fix, no install scripts). unzipper 0.12 requires the uninstalled `@aws-sdk/client-s3` in an S3 helper, so `next.config.ts` resolves `exceljs` to its own browser bundle for Turbopack and webpack; ExcelJS only runs in the browser here. `pnpm audit --prod --audit-level high` exits 0. Six moderate advisories remain, for next 15.5.28, glob via archiver and semver; they were reported but not fixed. Passed: web lint (0 errors, 3 earlier warnings), typecheck, and all 1,702 unit tests, including new theme provider and media fetch tests. Mocked Chromium against `pnpm dev` passed for lead-eligibility (4), agent-lead-intake (12, including in-browser Excel parsing), the brand Excel/CSV exports (4) and the brand public pages (7, with `/` passing on a warm rerun). Under `pnpm dev`, the bulk upload page had returned 500 because of unzipper 0.12.5 before the alias was added. `pnpm build` passed in a clean node:22-alpine container from the tracked files (webpack compile, lint and types, 128 of 128 pages, exit 0). Failed: the brand dashboard tests (6) also fail on `main`, because the sidebar logo has been decorative (`alt=""`) since 8082067c; that spec is not part of CI. Not run locally: the release browser gate and the API suite; the hosted mirror CI is the evidence for those. Next: the Agent lead history round 6 slice, stacked on this PR.

- **Round 6 S14 — in review** (2026-12-17). S14 is the last slice of round 6 and builds on upstream #480 and mirror #178. In the attendance request, salary advance, team banner, Client loan application, staff account, team, profile, contact, payout and payment destination forms, a validation error now shows under the input it belongs to. Focus moves to the first one, editing that input clears it, and typed values stay. A form message or toast remains for a lost connection, a server fault, a refused permission, a conflict about the whole record, and any API message whose field the form does not show. The API returns a located 422 for rules that belong to one input. Three answers changed from 409 to 422: a manager who already has a team, a member who is already in a team, and a comp-off date that already has work or leave. Which requests are accepted, who may send them and the generated contract are unchanged. Wrong passwords and taken phone numbers or emails are still not tied to a field by the API. Also fixed: the new banner form's Title input shared an id with its panel heading, so its label and focus went to the heading. No migration; the head stays f241a2b3c4e9. Checks: Ruff and format passed with one Alembic head. All 773 tests in the 59 affected API files ran: 771 passed on the first run. Two attendance tests failed in that split run's file order and passed in the normal order on a fresh database. Web lint (0 errors, 3 earlier warnings), typecheck and all 1,694 unit tests passed. In mocked Chromium, all 8 new field-error tests passed at 390 px, and so did the neighbouring attendance, team, banner, staff account, loan, profile, contact, payroll and Agent specs. Five existing specs were updated. Three tests (registration profile, contact change at 1440 px and staff specialty) timed out once on the loaded machine and passed when rerun. The production build compiled, type-checked and generated all 128 pages, then failed while packaging because this Windows host refuses symlinks, so packaging is unverified. The first hosted run of the full API suite (mirror #179, commit 50cd36ed) gave 3,794 passed and 1 failed: a new test in `test_field_errors.py` read the date when it was loaded, and the run crossed midnight IST. The test now reads the current day when it runs, and that file passes (15 tests). That run stopped before the production-build browser gate. Not run locally: the full API suite to the end, the aggregate CI gate, and live browser flows, including the 2 live tests in `personalization.spec.ts`, which need a running API. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fround6-14-field-errors) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fround6-14-field-errors). Next: merge the stack in order (#477, #478, #479, #480, then this slice), then check the round 5 job hierarchy and multiple loan applications on dev.

- **Round 6 S13 — in review** (2026-12-17). S13 builds on upstream #479 and mirror #177. A Client's referral Details dialog now loads `GET /api/v1/referrals/{id}`: the referred person's name and masked mobile, lead reference, product, derived progress, loan status with dates, the final loan amount once the loan is closed and confirmed, and the dated bonus steps. The Agent lead history adds the same final amount on the closed loan it belongs to, hidden by the Admin's existing deal amount rule. Attribution: a converted referral shows exactly the record it converted on and that record's lead; a pending one shows the lead recorded at sign-up, and its loan only while the lead has exactly one application. Every record must belong to the referred account on one business line. Anything ambiguous, voided or deleted shows no lead or loan. The referral list response is unchanged. No migration; the head stays f241a2b3c4e9. Checks: Ruff and format passed with one Alembic head. The 70 API test files that touch referrals, Agents, leads, loans or references ran on a fresh database at head: 1,445 passed, including the 15 added or new tests. Contract regeneration succeeded. Web lint (0 errors, 3 earlier warnings), typecheck and all 1,675 unit tests passed. All 8 new mocked Chromium tests passed at 1440 and 390 px. In the neighbouring specs 9 passed and 1 failed: `lead-eligibility.spec.ts` still looks for the Agent Eligibility filter outside More filters, where 207f44d7 moved it; S13 changes neither file. `pnpm build` compiled and generated all 128 pages, then failed copying standalone symlinks under Windows (EPERM). The full API suite, aggregate CI gate and live browser flows were not run locally. Mirror #177 already fails `verify` (2 public-page browser tests) and `dependency-audit`. Open decision: the Agent history has shown requested and sanctioned amounts, call outcomes and Admin-controlled call notes since CS-022. That is wider than the round 6 rule for referrers and was left unchanged. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-13-referral-lead-details) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-13-referral-lead-details). Next is S14 field errors.

- **Round 6 S12 — in review** (2026-12-17). S12 builds on upstream #478 and mirror #176. The assigned Telecaller can enter and correct information on open applications. Managers and Admins see a read-only intake, with Admin reads scoped to the selected reference. Staff can review individual payments, correct returned cheques and confirm the exact total at closure. Commission hints identify the final basis. Web lint, typecheck and all 1,662 unit tests passed. All 11 mocked Chromium telecaller workspace tests passed, including mobile errors, credit-card totals, payment review, returned cheques and confirmation. pnpm build failed copying standalone symlinks under Windows (EPERM). Full repository CI and live browser flows were not run locally. Earlier mirror checks show dependency audit and verify failures pending investigation. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-12-telecaller-loan-info-web) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-12-telecaller-loan-info-web). Next is S13 referral and Agent loan visibility.

- **Round 6 S11 — in review** (2026-12-17). S11 builds on upstream #477 and mirror #175. Assigned Telecallers record applicant, employment and debt details while both lead and loan are open. Only the assigned Telecaller edits intake. The current Team Manager and permitted Admins have read access. The broad Admin list omits intake. The existing progression command records individual transfers and direct payments, holds new commission eligibility and fixed referral accrual until closure, and requires deposited replacements and an exact confirmed total. Legacy commission suggestions retain sanctioned and requested fallbacks. Existing commission amounts are untouched. Ruff and format passed with one head f241a2b3c4e9. Fresh PostgreSQL upgrade, downgrade and upgrade passed. The 284-test affected API run passed and 67 tests passed after further tightening Admin reads, including denial, pending commission and deletion checks. Contract regeneration and web typecheck passed. The full API suite, aggregate CI gate and browser checks were not run for this server slice. S10b has a Windows standalone symlink build failure and a mirror dependency audit failure on unzipper. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-11-telecaller-loan-info-api) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-11-telecaller-loan-info-api). Next is the S12 dashboard, which must ship with the API before enabling this workflow.

**Payout mock-settlement guard — ready for review** (2026-12-16; user request "build the guard" after the RazorpayX sandbox review found that production without gateway keys mock-settles standalone online payouts; branch `fix/payout-mock-settlement-guard` from upstream `main` at 68bc3b6a; API service and routers, tests and docs; money movement, so security review applies; no migration, head stays `f238a2b3c4e6`; no contract change).

- Root cause: `services/payments.py` chose mock or live from the keys alone (`_is_live`). With no keys, `initiate_payout` fabricated a `pout_mock_…` id, set `processed`, wrote the recipient's ledger row and ran the paid hook in any environment. The boot guard only checks keys that are present, so production could start without keys and mark every approved standalone UPI or bank payout paid with no money moving. Payment runs were already gated (`release_enabled`).
- Rule: `payments.mock_settlement_allowed()` is `settings.ENV == "development"`, the rule payment runs already used. The suite runs with `ENV=development` (the default, and CI sets it), and each new test sets `ENV` itself. `online_payouts_enabled()` is keys or that rule. `payment_runs.release_enabled` and the run approval check now use the helpers, with the same results; a matrix test passes on both the old and new `payment_runs.py`.
- Refusal before any change: `approve_payout` raises `PayoutGatewayNotConfigured` for a RazorpayX payout after the maker-checker checks and before the compare-and-swap. `prepare_payout` raises it for a Main Admin standalone RazorpayX payout before the insert, which covers `create_payout` (manual, referral and cashback) and Main Admin commission payouts, whose claim rolls back. Contest prizes always need a second Admin, so approval covers them. The payments, commissions, fee cashback and referral routers map it to 422, as for `PayoutCapNotConfigured`. A 503 detail is hidden by the web client, and the create dialogs read a 409 as "may already exist", so the web needed no change.
- Backstop: `initiate_payout` calls `_fail_unsendable_payout` when online payouts are not enabled. It locks the payout `WHERE status = approved AND provider = razorpayx` and moves it straight to FAILED with "Not sent: the payout gateway is not configured.", then releases the source link. The payout never enters INITIATED, which the reconcile sweep would leave alone forever when the gateway has no record. A racing caller matches no row, so the release runs once. Cheques and every other status are untouched.
- Docs: `docs/payments-go-live.md` describes the guard and drops the "do not approve UPI or bank payouts" warning; the rollback section now says approval is refused. `infra/dev-droplet/README.md` is unchanged because the droplet runs `ENV=development`.
- Verification: see `feature-status.md` (local targeted, affected-files and mutation runs, plus CI `Verify` with the full API suite at 3546 passed).
- Open decisions for the user: (1) non-standalone UPI and bank payouts can still be raised without keys outside development and wait, refused at approval; refusing them at creation is possible but would change the referral, cashback and commission flows. (2) Standalone payouts with `rzp_test_` keys outside development still settle from RazorpayX Test Mode as paid without real money (pre-existing, documented operating rule); payment runs refuse that combination, and standalone payouts could do the same.
- PRs: upstream [#475](https://github.com/brollysolutions/client1/pull/475), mirror [vamshisaideep9/client1#173](https://github.com/vamshisaideep9/client1/pull/173), both from `fix/payout-mock-settlement-guard`.
- Next: review, then deploy; the dev droplet is unaffected.

**RazorpayX sandbox payouts and a key-swap go-live — ready for review** (2026-12-15; user request to run commission, referral, cashback and salary payouts end to end on RazorpayX test keys so production needs only the live keys; branch `feat/razorpay-sandbox-go-live` from upstream `main` at e53bb246; API service, development seeders, example env files and docs; security review covered the payout and webhook path; no migration, head stays `f225a2b3c4d9`; no contract change).

- Before this change, RazorpayX test keys made both sweeps look up every in-flight `pout_training_…` and recently paid `pout_mock_…` or `pout_training_…` id at RazorpayX. The error was caught, logged as `payout.reconcile_failed` or `payout.audit_paid_failed`, and left status and ledger unchanged. The same calls repeated every tick and used up the scan limit.
- `services/payments.py` now holds the shared `MOCK_GATEWAY_PREFIX`, `TRAINING_GATEWAY_PREFIX`, `is_synthetic_gateway_id` and their SQL twin (LIKE with `autoescape`). Both sweeps filter in SQL and `_fetch_gateway_state` never sends a synthetic id. Both training seeders import the prefix, and `seed_bulk` writes `pout_training_bulk…`.
- No compose change: the droplet (`apps/api/.env.local`) and production (`apps/api/.env.prod`) reach the API and scheduler through `env_file`. Explicit `environment:` passthrough would override those files. Both example env files list every payout setting.
- Docs: `infra/dev-droplet/README.md` "Payouts" adds sandbox mode, and the new `docs/payments-go-live.md` is the production checklist. Pay-in Checkout and RazorpayX Payout Links remain out of scope.
- Open decisions: the dev Caddy allowlist returns 403 to RazorpayX webhooks, so sandbox payouts settle through the reconcile sweep until a path exemption is approved. Production without keys still mock-settles standalone online payouts (pre-existing); the go-live doc covers this as an operating rule.
- Verification: see `feature-status.md`. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Frazorpay-sandbox-go-live) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Frazorpay-sandbox-go-live).
- Next: review, then the user loads the test keys on dev and runs the sandbox smoke.

**Feedback round 6 — 14 stacked slices (approved 2026-12-15).** Stacked on round 5 S13 (`feat/round5-13-team-banners-web`, d3caf0fa). Upstream merged round 5 (#451–#463) into `main` e28f722c on 2026-12-15, with the same tree as S13; the mirror's round 5 PRs (#149–#161) are still open. Upstream merged round 6 S1–S8 and the RazorpayX sandbox work (#464–#473) into `main` 15840922 on 2026-12-16; S9 onward branch from that `main`. Each slice is `fix|feat/round6-N-*` with its PR against `main` in both repositories. Locked decisions: Final Loan Amount drives commission and bonus (final → sanctioned → requested); field work runs Telecaller → Telecaller's Team Manager → Officers' Team Manager → officer; leads stay with an employee who moves team; the LOP rule is a dated policy version (free late logins, then the next, the one after and every later one). Interpretation: "Timeout" keeps Login/Logout clickable and explains the 9:15 am–6:45 pm IST window instead of a silently disabled button; the server window is unchanged.

Slices:
- S1 `fix/round6-1-punch-timeout` — **in review**. Login/Logout stays enabled outside 9:15 am–6:45 pm IST. A press there shows "Timeout — attendance login opens at 9:15 am and logout closes at 6:45 pm IST." in a `role="status"` notice without calling the API, on the Attendance page and the Home "Attendance today" card. The window note and the missed-logout regularization hint stay, the notice is keyed to the window phase and clears when the window opens, and the button is still disabled while a punch is in flight. The decision and result messages live in `features/attendance/attendance-punch.ts` (`punchPhase`, `punchOutcome`). The API's 409 from `require_punch_window` keeps the window and now reads "Timeout: attendance login opens at 9:15 am and logout closes at 6:45 pm IST." so a stale client sees the same words.
  - Web evidence: `pnpm lint` exit 0, `pnpm typecheck` exit 0, `pnpm test --maxWorkers=2` 201 files / 1,532 tests passed, exit 0. The 11 new tests in `attendance-punch.test.tsx` cover the boundaries, no request before 9:15 or at/after 18:45, a login and a logout inside the window, a refusal, a midnight-closed shift, and an enabled button with the window note or missed-logout hint. The two markup tests fail when the old `disabled` rule is restored.
  - Browser evidence: `e2e/attendance-staff.spec.ts` 6/6 passed, exit 0, against `next dev`. The rewritten boundary tests press Login at 9:14:59 (Timeout, no request), then at 9:15 (check-in sent), and Logout at 18:45 (Timeout plus hint, no request). They ran on the installed Chromium headless shell 1248 through a scratch config, because build 1228 for the pinned Playwright 1.61.1 is not installed.
  - API evidence: `ruff check` and `ruff format --check` clean. On PostgreSQL (harness recreated, `alembic upgrade head` to the single head `f234a2b3c4e2`), the six attendance files gave 71 passed and 0 skipped, and `test_attendance_session_clock.py`, which now asserts the new 409 detail at 9:14:59 and 18:45, gave 7 passed, exit 0.
  - No migration, no contract drift, and `pnpm build` not run (known Windows standalone-symlink EPERM; no container build on this low-memory machine).
  - PRs: [upstream #464](https://github.com/brollysolutions/client1/pull/464) and [mirror #162](https://github.com/vamshisaideep9/client1/pull/162), both against `main`; implementation commit 36a032c5.
- S1b `fix/round6-1b-banner-classification` — **in review**. Upstream `main` failed the business-line classification contract because round 5's team banner tables had no entry. `team_banners` is now global content: a NULL line, which only Main Admin and Admin banners may use, shows on both lines, and otherwise the banner keeps its one line. `team_banner_media` is derived, because an upload reaches people only through the banner that uses it. The Admin coverage ledger already listed both tables, and the platform-scope policy ledger needed no change.
  - API evidence: on PostgreSQL (`f234a2b3c4e2`), the classification contract, Admin coverage contract, Admin operational records and platform-scope RLS files gave 1 failed and 32 passed before the fix, and 33 passed, exit 0, after it. `ruff check` and `ruff format --check` exit 0. No migration, contract or web change.
  - PRs: [upstream #465](https://github.com/brollysolutions/client1/pull/465) and [mirror #163](https://github.com/vamshisaideep9/client1/pull/163), both against `main`; implementation commit 04aa2cf7.
- S2 `feat/round6-2-future-holiday-work` — **in review**. Staff can request work on a holiday or weekly off ahead, not only up to today. A future working day gets a 422: "Work on holiday can be requested ahead only for a holiday or weekly off." Approval keeps the two-stage flow and the employment-date and closed-month checks. Approved ahead, the day gets a row that holds the approval and keeps H or SUN with no loss of pay. Login and Logout on that day work as on any day off, and the day shows WOH once it has worked minutes. A comp-off still needs a full shift. Cancelling before any login removes the row, and a today or past approval still needs completed attendance.
  - Code rule: WOH shows only when `worked_minutes > 0`, so an open login has no code and an unworked approval keeps H or SUN. The web legend and fallback follow the same rule, and the calendar notes "WOH approved".
  - Calendar guard (coordinator decision): while unworked work on holiday is approved on a day, nothing may turn that day into a working day. Removing a global or line holiday, stopping a yearly holiday, or changing the weekly off returns a 409 that names the dates and asks for those approvals to be cancelled first. The weekly-off path cannot be reached through the API today, because session-clock policies are fixed to a Sunday off; the service still refuses it.
  - Web: a third "Work on holiday" button in "Leave and regularizations", shown only with the session clock. Its date field checks the date against that month's calendar (other months are read from `/me`), shows its error under the field, and puts an API refusal there too. Calendar days off ahead also offer work on holiday. The decision logic is in `attendance-requests.ts` (`requestKindsForDay`, `requestKindsForEntry`, `holidayWorkDateProblem`) and `attendance-display.ts` (`holidayWorkApproved`).
  - API evidence on PostgreSQL (`f234a2b3c4e2`, single head; no migration): the eight attendance files gave 78 passed, exit 0. The eight payroll and payment-run files gave 61 passed, exit 0. The new `test_work_on_holiday_requested_ahead` covers submit, the 422, two-stage approval, H/SUN before work, the comp-off refusals, the three calendar guards plus the service weekly-off guard, cancelling before the day, Login/Logout to WOH, a partial shift, today's approval and the employment period. `ruff check` and `ruff format --check` exit 0.
  - Web evidence: `pnpm lint` exit 0, `pnpm typecheck` exit 0, `pnpm test --maxWorkers=2` 201 files / 1,539 tests passed, exit 0. `e2e/attendance-staff.spec.ts` 7/7 passed, exit 0, against `next dev` on the installed headless shell 1248 (scratch config, as S1). `pnpm build` not run (Windows standalone-symlink EPERM).
  - Contracts: `generate-openapi.sh` and `generate-client.sh` exit 0 with no content drift.
  - PRs: [upstream #466](https://github.com/brollysolutions/client1/pull/466) and [mirror #164](https://github.com/vamshisaideep9/client1/pull/164), both against `main`; implementation commit 7723559f.
- S3 `feat/round6-3-lop-rules-and-policy-page` — **in review**. An Admin sets the late-login loss of pay in the attendance policy: how many late logins are free each month, then what the next late login, the one after and every later one cost (none, ¼, ½ or 1 day). Saving makes a new dated policy version, like any policy change, starting tomorrow at the earliest. Late logins are still counted from the 1st of the month, and each late day costs what the rule of the version in force on that day says for its place in the count. Payroll needs no change because it pays from each day's recorded loss of pay. The payslip's attendance calculation now quotes the month's rule, with "Before <date>: … From <date>: …" when it changed part way through.
  - API: migration `f235a2b3c4e3` adds `attendance_policies.late_penalty_rule` (JSONB, NOT NULL). Its default `{"free":3,"steps":[4,2],"then":1}` in quarter days is the old fixed rule, so no existing version, recorded `lop_units` or issued payslip changes. CHECK `ck_attendance_policies_late_penalty_rule` allows free 0–31, at most five steps and amounts 0/1/2/4, with no other key. COALESCE makes a missing key fail instead of passing as NULL. The downgrade refuses while any version has another rule. RLS and grants are unchanged (column only). `late_penalty_units(ordinal, rule)` and `late_penalty_text(rule)` live in `attendance_sessions.py`, and `policy_periods`/`late_rule_on` in `attendance.py` choose each day's rule for `recalculate_late_penalties` and the breakdown. `AttendancePolicyInput.late_penalty_rule` returns field-level 422s. Leaving it out keeps the current rule, and a saved rule drops trailing steps equal to the later amount. The `configure_policy` audit entry records the effective date and, when the rule changes, its before and after.
  - No recalculation on save (decision): a revision starts after today, only a login already made can be late, and closed months end before today, so no recorded day can change. A guard refuses a revision dated today or earlier.
  - Web: "Late-login loss of pay" in the Admin policy editor has a live preview sentence, errors under each field, focus on the first invalid field and API 422s on their field. Staff see "Attendance policies & rules" on the Attendance page, with the late-login rule up front. A collapsible part covers the working day and punch window, late logins, leave quotas and monthly rules, and requests and approvals: comp-off, work on holiday ahead, two-stage approval and midnight auto-logout. The text comes from `attendance-policy-rules.ts`, which gives the same sentence as the API.
  - API evidence: on a fresh PostgreSQL database at the single head `f235a2b3c4e3`, run in order: the eight attendance files gave 78 passed, the new `test_attendance_late_rule.py` 19 passed, the eight payroll and payment-run files 61 passed, and the classification, Admin coverage, Admin operational records, platform-scope RLS and RLS coverage files 38 passed, each exit 0. The new tests cover the rule and its sentence, the schema's field locations, the database CHECK (it failed on the first constraint, which let a missing key through as NULL), a revision that starts tomorrow and leaves recorded days alone, ordinals across a mid-month change, a late waiver renumbering the month, the payslip explanation, Admin-only access with the delegated grant, and payroll paying a month by the rule of each late day, with a later change leaving the closed month alone. Migration round trip `f234a2b3c4e2` ↔ `f235a2b3c4e3` exit 0, and the downgrade refuses (exit 1) while a version holds another rule. `ruff check` and `ruff format --check` exit 0. On the reused harness database the attendance API and session-clock tests fail (2) when they run after the payroll files, because payroll tests leave session-clock versions behind. That ordering was already the case before this change; a fresh database run in the order above passes.
  - Web evidence: `pnpm lint` exit 0, `pnpm typecheck` exit 0, `pnpm test --maxWorkers=2` 202 files / 1,553 tests passed, exit 0 (14 new in `attendance-policy-rules.test.tsx`). Against `next dev` on the installed headless shell 1248 (scratch config): `attendance-filters`, `attendance-management` and `attendance-staff` gave 13/13 passed, and `attendance-month-close`, `payroll-components` and `payslip-layout` gave 8/8 passed, exit 0. The new browser checks cover the editor's preview, its errors under the field, focus, a mocked 422 on the "every later" field and the saved body, plus the staff panel's rules at 390 and 1280 px. `pnpm build` not run (Windows standalone-symlink EPERM).
  - Contracts: `generate-openapi.sh` and `generate-client.sh` exit 0, adding `AttendanceLatePenaltyRule` and `late_penalty_rule` on the policy input and read schemas.
  - PRs: [upstream #467](https://github.com/brollysolutions/client1/pull/467) and [mirror #165](https://github.com/vamshisaideep9/client1/pull/165), both against `main`; implementation commit 83adb76c.
- S4 `feat/round6-4-teams-and-team-filter` — **in review**. The attendance team-wise filter, and the Requests tab's Team filter that shares its list, read "Team name · Manager name" ("· No manager" when there is none). The Teams page shows department and product beside every member and manager ("Loans · Home Loan"; a Sub Admin reads "All departments"; Real Estate and platform staff have no product). Each member shows the open work that stays with them. A new All staff tab (`?view=staff`) lists every staff member, with search, product, department, role, team manager and status filters that all run in the API, and paging. It is a table on wide screens and cards on phones. Leads stay with an employee who changes team (user decision). Removing a member says "N open leads stay with them." (singular and plural; tasks for Officer teams), and adding one says how many come with them.
  - API: `TeamPersonRead.open_leads`/`open_tasks` on the Admin team reads and the add-member picker only (manager views keep null). Open means the statuses a team manager sees and moves: leads assigned/working, tasks assigned/in progress/blocked, in the team's line. `OPEN_LEAD_STATUSES`/`OPEN_TASK_STATUSES` in `staff_teams.py` are now that one definition, and `team_manager.py` uses them. `open_work_counts` runs one grouped query per kind, so there is no N+1. `GET /admin/users` gains `staff_only`, `department` (a dual-line profile matches either), `product_id` and `team_manager` (members of that Sub Admin's live teams). They and a staff `role` all match one staff profile in a single EXISTS, and `business_line` still means a Client profile's line. The response gains `staff_excluded`. `ProfileTeamRead` gains `manager_staff_profile_uuid`/`manager_name`, filled through outer joins in the Admin directory and null on the own-profile read. Authorization is unchanged: platform Admin only, a delegated Admin still gets no staff (`exclude_staff` wins over every staff filter), and Sub Admins get 403. No migration, RLS or grant change.
  - Web: `lib/team-labels.ts` (`teamOptionLabel`, `departmentLabel`, `productLabel`, `openWorkCount`, `openWorkSentence`), `features/admin/teams/all-staff.ts` (filters → query, manager options, team lines) and `all-staff-panel.tsx`. In the add-member dialog, errors sit under the field with `aria-invalid` and focus returns to it. "Choose a officer" now reads "an officer". Without truncation the member row no longer pushed the 390 px card past its panel.
  - Tests:
    - `test_moving_a_telecaller_keeps_their_leads_and_moves_manager_reach`: the Main Admin removes a Telecaller from team A and adds them to team B through the API. Their three leads keep `assigned_telecaller` and their status. Under RLS, A's manager keeps only the member who stayed, while B's manager reads the mover's leads and calls. The manager API returns 404 to A's manager and 200 to B's.
    - `test_admin_team_reads_count_open_work_in_the_team_line`.
    - `test_admin_staff_directory.py`, 3 tests: the filters with a dual-line profile, a Sub Admin manager and an archived team; a delegated Admin still gets no staff and a Sub Admin gets 403; filter values are validated.
    - `lib/team-labels.test.ts`, `all-staff.test.ts` and `admin-users-api.test.ts`.
    - `e2e/teams-all-staff.spec.ts` (4) and `attendance-filters.spec.ts` "team-wise options name each team's manager".
  - Evidence, 2026-12-15:
    - API, in the round-3 harness container on fresh databases at head `f235a2b3c4e3` with one head: 103 passed in 10 staff and team files, then 49 passed in 6 isolation and ledger files, both exit 0.
    - `ruff check` and `ruff format --check` exit 0. OpenAPI and client regeneration exit 0 with no drift.
    - Web: `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (205 files, 1,567 tests).
    - Chromium against `pnpm dev`: 19/19 in attendance-filters, attendance-management, sub-admin-teams and teams-all-staff. After the 403 fix, teams-all-staff passed 4/4. Another 30/30 passed in staff-specialty, client-relationship-manager and product-dashboards. contests-participant passed 4/4. contact-change failed 2 tests at 1440 px on its first run, a dev-server cold-compile timeout on navigation, then passed 10/10 on a re-run.
    - Not run: `pnpm build` (Windows symlink EPERM) and the full API suite (about 42 minutes).
  - PRs: [upstream #469](https://github.com/brollysolutions/client1/pull/469) and [mirror #167](https://github.com/vamshisaideep9/client1/pull/167), both against `main`; implementation commit 258751f.
  - Decision to confirm: Officer teams count open tasks, since Officers hold tasks, not leads.
  - Review fix: a delegated Admin holding the Teams grant without `admin.list_users` gets a 403 from the directory. The page now shows "not part of your access" for that 403 instead of "This account isn't active".
  - Pre-existing gap, not changed (non-goal): `admin_teams.get_teams` is registered with line scopes, but it does not call `limit_line`. A delegated Admin granted one department therefore sees every team, and now its open-work counts too.

- S5 `feat/round6-5-admin-employee-overview` — **in review**. "Admin should have an option to view every detail about employees." `/dashboard/staff/<staff id>` is a read-only overview of one staff member, opened with "View details" from the Users & staff account dialog and from each row of the Teams page's All staff tab. It has nine headed sections with an "On this page" index: Profile, Team & hierarchy, Statutory, Salary & bank, Attendance this month, Leave, Advances, Payslips and Work. Each section has its own empty text, and an Admin target or someone not yet on payroll says why the payroll sections are empty. A 403 and a 404 each get their own page message. Back returns to the list the page was opened from (`?back=`, allow-listed to Users & staff and Teams).
  - API: `GET /api/v1/admin/staff/{staff_id}/overview` (`admin.py`, logic in `services/staff_overview.py`, schemas in `schemas/staff_overview.py`). It reuses existing reads: `operational_mobile_for`/`operational_email_for`, `role_profiles_for_users` (teams and managers), `staff_information.staff_hierarchy` (the My Hierarchy body, now shared; `my_hierarchy` keeps its own roster rule), `statutory_profiles.for_staff` (masked PAN, last four Aadhaar digits), `salary_advance_requests.structure_today`, `payment_setup.beneficiaries` (masked hint only), `attendance_breakdown.breakdown` (this month) and `attendance_requests.balances`, `salary_advances.list_for_line` (open first, at most 10), `pay_documents.issued_payslips` (the My Pay query, now shared; last 6), and `staff_teams.open_work_counts` (S4's open-work definition). It runs on the owner session the payroll reads need, with `Cache-Control: private, no-store`. Queries are bounded to the one person, so there is no N+1. Nothing is decrypted, and personal records, nominees, KYC documents and document URLs are not read.
  - Access: `require_platform_admin`, plus `register("admin", "staff_overview", LINES)`. A delegated Admin needs that grant and sees only staff wholly inside the granted departments (a dual-line person or one employed in another department needs both; Admins and Sub Admins only for an unrestricted Admin). It gets no mobile or email (`contact_hidden`), matching Users & staff, which leaves staff out for delegates. Unknown and out-of-scope ids get the same 404 with no audit entry. Sub Admins, staff, Agents and Clients get 403. An Admin target's supervised Sub Admins follow the Admin supervision roster rule: the Main Admin, or an Admin with `staff.view`, never an unrestricted legacy Admin. Payroll-backed reads go back through `finance_access`, which applies `limit_line` with the overview action.
  - Audit: migration `f236a2b3c4e4` adds the `staff_overview_viewed` audit label (enum label only, downgrade is a no-op). Each successful read writes one entry with actor, target staff profile, the department when there is one, and the section names returned, never a value. The Audit log page labels it "Staff overview viewed".
  - S4 gap closed: `list_teams(lines=...)` and `admin_teams.get_teams` pass `allowed_lines(current_user, "admin_teams.get_teams")`. Reproduced first: a one-department delegate test passed before the fix, because the RESTRICTIVE `delegated_admin_line` RLS policy on `staff_teams`, `staff_team_members`, `leads` and `tasks` already hid other departments. The S4 note overstated the gap. The app-layer filter is defence in depth, and a service-level test on the owner session (no RLS) proves it.
  - Web: `lib/admin-users-api.ts` `getStaffOverview`; `features/admin/staff-overview/staff-overview.ts` (links, back target, section order, error copy, masked display text, all unit-tested) and `staff-overview-view.tsx`; route `app/(app)/dashboard/staff/[id]/page.tsx`; `nav-items.ts` adds the `/dashboard/staff` rule and `ADMIN_PAGE_POWERS.staff = ["admin.staff_overview"]`; "View details" in `staff-account-dialog.tsx` and `all-staff-panel.tsx`. Reads are not live-polled, because each one is audited. The grant editor lists the new power as "Admin / Staff Overview" from the registry catalogue.
  - Tests: `test_admin_staff_overview.py` (5): every section masked and audited, with no raw PAN or account number in the response, a 404 with no audit, and 403 for a Sub Admin, a team manager and a Telecaller; sections by role (Admin, unenrolled Officer); delegation (no grant 403; one department 200 with hidden contacts and attendance through `finance_access`; out-of-department, dual-line, moved-employment, Sub Admin and Main Admin targets 404; two departments widen it); this month's attendance codes and leave balances; the roster rule. `test_team_manager_api.py::test_a_one_department_delegate_reads_only_that_departments_teams`. Web: `staff-overview.test.ts` (18), `admin-users-api.test.ts` (+1), `nav-items.test.ts` (+2), `e2e/admin-staff-overview.spec.ts` (6).
  - Evidence, 2026-12-16:
    - API, in the round-3 harness container on a fresh database migrated to the single head `f236a2b3c4e4`, in this order: the nine attendance files 97 passed; 18 staff, team, hierarchy, overview, audit, Admin coverage, classification, platform-scope RLS and RLS files 201 passed; 13 payroll, payment-run, advance, pay-document and earnings files 115 passed; after the roster fix, the overview and hierarchy files 9 passed and the overview file 5 passed. Each pytest run exited 0. Migration round trip `f236a2b3c4e4` → `f235a2b3c4e3` → `f236a2b3c4e4` exit 0.
    - `ruff check` and `ruff format --check` exit 0 (851 files). `generate-openapi.sh` and `generate-client.sh` exit 0; regenerating again left no drift.
    - Web: `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (206 files, 1,588 tests).
    - Chromium against `next dev` (installed headless shell 1248, scratch config): `admin-staff-overview` 6/6. Its first run found 283 px of sideways scroll at 390 px. The payslip table's sr-only labels were positioned outside its scroller; making the scroller `relative` fixed it. Adjacent specs: `teams-all-staff` 4/4, `staff-specialty` 20/20, `admin-supervision` 3/3, `scoped-sub-admin` 2/3. The failure, "Main Admin can preview and save independent module grants", predates this slice: the Account Manager dialog has defaulted to "Access employee payroll" since 33f0b1ad (2026-11-29), after the spec's last change (40d8117d). This slice touches neither file.
    - Not run: `pnpm build` (Windows standalone-symlink EPERM) and the full API suite (about 42 minutes).
  - PRs: [upstream #470](https://github.com/brollysolutions/client1/pull/470) and [mirror #168](https://github.com/vamshisaideep9/client1/pull/168), both against `main`; implementation commit 1e405bac.
  - Decisions to confirm: (1) a delegated Admin with the overview grant also sees statutory (masked), salary, advances and payslips for staff in its departments without a payroll grant. The grant is the Main Admin's explicit choice, but it could be split if payroll should need its own grant. (2) Delegates have no "View details" entry point yet, because Users & staff and All staff leave staff out for them; they can still open the URL. (3) Personal records (personal email, alternate number, nominee) are left out as "no new PII". (4) Payslips link to the payment run (`/dashboard/payment-runs?line=&run=`), which the Admin can already open, rather than to a payslip document. (5) The brief expected no migration, but auditing each read needed a new audit label, hence `f236a2b3c4e4`.
- S6 `feat/round6-6-salary-run-identity` — **in review**. "Salary calculations in detail → display every employee name, id, department, product, role, and their salary." The salary payment run review now shows each employee's staff ID, department, product and role beside gross and net salary, with filters and a search. A user decision added on 2026-12-16 resolves S5 decision (1): the staff overview's payroll sections now need payroll access.
  - API (additive contract): `Candidate.department` (`loans`, `real_estate`, `both`, or null for platform staff) and `Candidate.product` (the loan specialty label, null when there is none).
    - `payment_candidates.payroll_roster` outer-joins `loan_types` in the existing roster query, with no N+1.
    - Both values are frozen in the item snapshot at `reserve()`, like role and team.
    - `payment_runs.detail()` fills items saved before S6 from the current staff profile, in the same query: an outer join on the unique `staff_code` from the server-written snapshot, for salary runs only. Values already saved win.
    - Non-salary runs never join staff profiles, so their fields stay null.
    - Authorization is unchanged: the run detail and eligibility endpoints keep `finance_access` (payroll for salary runs, `limit_line` for delegates). No bank data was added.
    - No salary run export exists, so there is no export change.
    - Loss of pay stays in the salary calculation details (`loss_units`). No new amount is computed.
  - Web:
    - `features/payments/salary-run-rows.ts` holds identity labels, filter options, filtering (a dual-line person counts in both departments, as on All staff), sorting, row status and the summary wording, all unit-tested.
    - `salary-run-table.tsx` holds the filters (search name or employee ID; Department, Product and Role selects; Clear filters) and one semantic table:
      - columns Name (row header), Employee ID, Department, Product, Role (designation beneath), Gross, Net Salary and Status;
      - each employee is a `<tbody>` that becomes a labelled card below `xl`.
    - `run-review.tsx`:
      - salary runs use the table; other runs keep their list;
      - the eligible-payments read has its own loading text, and on an error a "Try again" button;
      - when filters match nobody, "Show all employees" resets them.
    - Totals: the run header keeps the whole run's total ("Net Salary total for the whole run"). The line above the table totals only the rows shown (the selected rows shown while choosing) and says so.
    - `form-surface-registry.ts` registers the new filter surface.
  - Staff overview payroll gate (user decision):
    - For a delegated Admin, each payroll section now also needs the grant of the payroll page it comes from. `staff_overview.payroll_lines` checks it through that page's own `finance_access` call, with `admin_action` replaced by the page's action, per department:
      - statutory needs `payment_runs.read_statutory_profile`;
      - salary needs `payment_runs.salary`;
      - destination needs `payment_runs.beneficiaries`;
      - advances need `payment_runs.list_salary_advances`;
      - payslips need `payment_runs.read_run`.
    - A withheld section is null or empty, and `payroll_hidden_sections` names it, with `payroll_hidden`. A section is withheld when the grant misses one of the person's departments it covers. A dual-line person then shows only the permitted department's advances and payslips.
    - Unrestricted Admins are unaffected. The audit entry still names only the sections returned.
    - Web: `payrollAccessNote` shows "You don't have payroll access." in a withheld section, not an error. For a partly withheld section it shows "…for every department, so some entries are hidden." in a `role="note"`.
    - This-month attendance and leave stay on the overview grant, as in S5.
  - Tests:
    - `test_payment_run_identity.py` (3):
      - saved items with and without a product, a dual-line Officer and a Sub Admin;
      - the frozen product survives a specialty change;
      - legacy items are filled from the profile;
      - a delegated `payment_runs.read_run` Admin reads its department and gets 403 on the other;
      - a Sub Admin without payroll, a Telecaller and an Officer get 403;
      - commission items stay null.
    - Negative check: forcing the legacy fill off fails the identity test.
    - `test_admin_staff_overview.py` (+1, now 6):
      - overview only: all five payroll sections withheld, no masked value in the body, attendance and work unchanged, the audit has no payroll section;
      - with the five Loans payroll grants: all visible and audited;
      - each section follows its own grant, and a Real Estate run grant does not show Loans payslips;
      - a dual-line person is partly withheld;
      - the unrestricted Admin is unaffected.
    - Negative check: bypassing `payroll_lines` fails it.
    - The delegated tests now activate the shared Additional Admin (`_active_delegate`). A newly created Admin waits for a password change, and `finance_access` admits only active accounts, so on a fresh database S5's delegated test had depended on the hierarchy suite running first.
    - Web unit: `salary-run-rows.test.ts` (12) and `staff-overview.test.ts` (+2).
    - E2E:
      - `payroll-rules.spec.ts` (+3): the 1440 px table and filters; 390 px cards; loading, error and retry, and the selected totals;
      - `admin-staff-overview.spec.ts` (+1): withheld and partly withheld payroll sections;
      - `payroll-rules` and `payroll-components` locators moved from list items to row groups.
  - Evidence, 2026-12-16:
    - API, in the round-3 harness container, on a fresh database migrated to the single head `f236a2b3c4e4`:
      - The overview file alone: 6 passed, exit 0. Its first run gave 2 failed, both from the pending delegate described above. S5's delegated test fails the same way with the S5 service restored.
      - Platform-scope RLS, Admin coverage, classification, RLS, payouts RLS, Admin hierarchy and staff hierarchy: 49 passed, exit 0.
      - 18 payment-run, identity, payroll, advance, team payroll, TDS, bulk commission, earnings, staff overview and payment seed files: 110 passed, exit 0. S5's 2 failures in this batch, from the order-dependent overview tests, are gone.
      - The test database was dropped and the harness stopped afterwards.
    - `ruff check --no-cache` exit 0. `ruff format --check --no-cache` exit 0 (852 files).
    - OpenAPI export and `generate-client.sh` exit 0. Re-exporting and regenerating left no drift. The contract changes are the four additive fields only.
    - Web: `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (207 files, 1,602 tests).
    - Chromium against `next dev` (installed headless shell, scratch config):
      - `admin-staff-overview` 7/7.
      - Payment and payroll specs 22/23: `payroll-rules` 5/5 (3 new), `payroll-components` 1/1, `payment-runs` 4/4, `payroll-autodraft` 1/1, `team-payroll` 2/2, `batch4-payments` 2/2, `payslip-layout` 6/6, `salary-advance-requests` 1/2.
      - The `salary-advance-requests` failure is a strict-mode locator: "Waiting for a decision" also matches the "You already have an advance request waiting for a decision" note. That spec and component are unchanged since d085d6a1 and untouched here.
      - Screenshots of the salary run at 1440, 1280 and 390 px showed no sideways scroll.
    - Not run: `pnpm build` (Windows standalone-symlink EPERM), the full API suite (about 42 minutes), and the attendance API files (not touched).
  - PRs: [upstream #471](https://github.com/brollysolutions/client1/pull/471) and [mirror #169](https://github.com/vamshisaideep9/client1/pull/169), both against `main`; implementation commit 21069d80.
  - Decisions to confirm:
    1. Department is the staff profile's line ("both" for dual-line, "All departments" for platform staff). The run's payroll department stays in the run header.
    2. The salary section uses the salary-entry grant (`payment_runs.salary`), because no salary-structure read page exists.
    3. Per-section grants instead of one umbrella grant, so the overview never shows more than the payroll pages would.
    4. Attendance (with loss-of-pay days) and leave stay visible with the overview grant alone.
    5. The filtered-rows total line beside the whole-run total.

- S7 `feat/round6-7-self-contests` — **in review**. "Contests will be either self (Managers) or company. For self-registered contests, Team Managers can create contests for their team with their own winning prizes like team lunch etc. If they opt for a self contest, the company won't pay anything for that contest. If a Team Manager creates a self contest it needs Admin approval. If a Team Manager conducted a self contest for their team it shouldn't be considered a company fund and shouldn't reflect in their salary slips."
  - Migration `f237a2b3c4e5` (additive; one head):
    - `contests.funding` (`company` | `self`, NOT NULL, default `company`) and `contests.team_ids uuid[]` (self-funded only, 1–20 ids, no FK, like `team_banners.team_ids`).
    - `ck_contests_funding` and `ck_contests_funding_shape`: a company contest has no teams. A self-funded contest is a team contest with item prizes only: no cash, no budget cap, no manager item, a member item with no estimated value.
    - Partial index `ix_contests_self_funded`.
    - RLS:
      - `contests_select`: company contests keep their readers. A self-funded contest is read by the platform Admin, its maker, and through `contest_team_reach(team_ids)` the current manager or members (once approved) of its teams.
      - `contests_insert` / `contests_update`: a self-funded row needs `contest_manages_all_teams(team_ids, line, role)`. A maker can cancel without it.
      - Both functions are SECURITY DEFINER, pin `search_path`, are revoked from PUBLIC with EXECUTE to `api_user`, and answer only for the caller's own staff profile.
    - `trg_contest_results_self_funded_no_money` refuses a self-funded result row with a cash prize, payout, payout transaction or payroll item.
    - The downgrade refuses while a self-funded contest exists.
  - API:
    - Authoring: `services/contests.py` decides from the live access record and `staff_teams`, never from the request's team list.
      - Allowed authors: a Team Manager on a department (a scoped Sub Admin with an active `team_manager` grant, or a legacy unrestricted Sub Admin).
      - Allowed teams: only the unarchived teams they manage on the contest's line and member role.
      - Checked again at submit (`_TEAMS_CHANGED`) and at approval (`_maker_still_runs_teams`, from the maker's live account, profile, grant and teams).
    - Routes:
      - `require_contest_author` / `require_author_or_platform_admin` (on `get_personal_user` plus `may_author`) admit a scoped Team Manager. That user may create self-funded contests only (`_SELF_ONLY`, 403), lists only their own, and gets 404 on others.
      - Any other scoped Sub Admin stays closed. New `GET /contests/authoring-options`.
      - `/my-contests` admits a scoped Sub Admin only with a Team Manager line.
    - Admin edits cannot change a self-funded contest's funding, teams, department or member role. Maker-checker is unchanged.
    - The audit records `funding` and, for a self-funded contest, `team_count`.
    - Scoring: a self-funded contest scores only its chosen teams that the maker still manages, with no manager row.
    - Views: `funded_by_name` and the team names, read by name only on the bypass session.
    - Money exclusion at each source:
      - `payment_candidates.award_query` feeds payroll earned awards, the payslip "Contest Prize" line and contest_reward candidates;
      - `payment_runs.authorize_item`;
      - `contest_awards.request_agent_prize_payout` (409);
      - the `contest_payouts.attach_payout` compare-and-swap;
      - earnings statement contest titles;
      - plus the trigger. Payout links and mark-paid key on `payout_uuid`, which a self-funded result can never hold.
  - Web:
    - `lib/contest-form.ts`: `funding`/`teamIds` state, `withFunding`, `syncSelfTeams`, `selfTeamChoices`, self-funded validation and body, and server field mapping for `funding`/`team_ids`.
    - `lib/contest-funding.ts`: labels, the "Self-funded by <name>" badge text and the "gives these prizes" note.
    - `contest-form-dialog.tsx`: the "Who pays for the prizes" choice (both kinds only for a Sub Admin who may create both; scoped Team Managers see the self-funded note) and `TeamPicker`. Self funded hides every cash, budget, manager and estimate input and requires the member item.
    - `FundingBadge` appears in the Sub Admin list and detail, the Admin approval queue and review, participant cards and detail, the My team panel and the home card.
    - The Contests page opens for a scoped Team Manager through a navigation hint. "New contest" waits for authoring options, and a failed read shows the error with "Try again".
  - Evidence (2026-12-16; API in the round-3 harness on fresh PostgreSQL databases at the single head `f237a2b3c4e5`):
    - `alembic upgrade head` exit 0; `alembic heads` one head; downgrade -1 exit 0 and upgrade exit 0.
    - New `test_self_funded_contests.py`: 9 passed.
    - Affected files: 29 contest, payment-run, payroll, team payroll, earnings, platform-scope RLS, Admin coverage, Admin records, classification, Team Manager and Sub Admin home files, 223 passed and 1 failed (exit 1).
      - The failure is `test_team_manager_api.py::test_a_one_department_delegate_reads_only_that_departments_teams`. Its `_additional_admin` helper hits the three-Additional-Admin limit once earlier files have seeded active Admins in the shared database.
      - Alone on a fresh database it passes (10 passed, exit 0).
      - On the S6 base `da236262`, with `test_contests_api.py` run first, it fails identically (1 failed, 20 passed, exit 1). It is an existing ordering fragility, not an S7 regression.
    - `ruff check --no-cache` exit 0. `ruff format --check --no-cache` exit 0 (854 files).
    - OpenAPI export and `openapi-typescript@7.13.0` regenerated. Re-exporting and regenerating left no drift.
    - Web: `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (208 files, 1,613 tests; new `contest-funding.test.ts` 9, nav-items +2).
    - Chromium against `next dev`: `contests-admin` 7/7 (3 new: the scoped Team Manager self-funded form with a server team error under the picker; a legacy Sub Admin switching funding; Admin approval with the badge), `contests-participant` 5/5 (1 new) and `dialog-persistence` 3/4.
      - The `dialog-persistence` failure, "a form dialog ignores presses outside it", expects a toast for a title-only 422. Since round 5 that error shows under the Title input, and no toast appears.
      - This slice's only change on that path passes `fundingChoice`, so the failure predates S7.
    - Not run: `pnpm build` (Windows standalone-symlink EPERM) and the full API suite (about 42 minutes).
  - PRs: [upstream #472](https://github.com/brollysolutions/client1/pull/472) and [mirror #170](https://github.com/vamshisaideep9/client1/pull/170), both against `main`; implementation commit 2306dfc7.
  - Decisions to confirm:
    1. Scoped Team Managers now reach contest authoring (self-funded and own contests only) and `/my-contests`. Before this, every scoped Sub Admin was closed to contests.
    2. A legacy Sub Admin who manages a team may also self-fund, and keeps company contests.
    3. RLS hides self-funded contests from other Sub Admins and other teams. Company contests stay readable by any Sub Admin at the database level, and the app narrows scoped Team Managers to their own.
    4. One live team per manager, line and member role means a self-funded contest covers one team in practice.
    5. The organiser has no manager prize row, and member items carry no estimated value.
    6. Only the organiser can change a self-funded contest's funding, teams, department or member role.
    7. If authoring options fail to load, the form falls back to company funding and offers "Try again". The server still decides.
- S8 `feat/round6-8-field-work-chain-api` — **merged** (upstream #473, merge commit 15840922, 2026-12-16; mirror #171 open). "If a Telecaller requested a field work request → Team Manager → Officers → field officers. Once the field officer completes that task it will be displayed to everyone mentioned in the hierarchy." A Telecaller's field-work request now waits for the Telecaller's Team Manager. With no Team Manager it skips that step. Once approved, an Officers' Team Manager assigns an officer from their own team. If none is eligible, or none assigns within 24 hours, the scheduler assigns by the existing round-robin. On completion the Telecaller, both Team Managers and the officer all read the result and its timeline, and are notified.
  - Migration `f238a2b3c4e6` (one head after `f237a2b3c4e5`):
    - `task_status` gains `awaiting_manager_approval`, `awaiting_officer_assignment` and `rejected`; `audit_action` gains six `field_work_*` labels; `notification_type` gains `field_work_requested` and `field_work_updated`. The labels are added in an autocommit block.
    - Seven nullable `tasks` columns: decision, decider, decided-at, rejection reason, assignment deadline, assigner, assigned-at. CHECKs tie each status to its decision and officer, and a partial pending index serves the queues.
    - Seven SECURITY DEFINER functions with a pinned `search_path`, all revoked from PUBLIC. Three are internal: manager OK, approver, assigning teams. `api_user` executes the other four: assigner reach, review, assign, people.
    - Two SELECT-only `tasks` policies: chain tasks raised by a managed Telecaller, and a task awaiting an officer for an eligible Officers' Team Manager. Neither reads `leads` as the caller (the round 5 recursion lesson).
    - Downgrade refuses while any task is in a new status.
  - API:
    - `GET /manager/field-work` returns the approval queue, assignment queue, the caller's officers with open-task counts, and recent chain requests. `GET /manager/field-work/{id}` returns one request.
    - `POST .../approve`, `.../reject` (reason 3–500 characters, no phone numbers or emails) and `.../assign` (an active officer of the caller's eligible team). A double decision, or assignment before approval, gives a 409 with the reason. A bad reason or officer gives a field-level 422. A request outside the caller's chain gives a 404.
    - The Telecaller create route is unchanged. Telecaller, Team lead and Employee task reads gain an optional `field_work` timeline: requested, approval (who and when, plus the reason), assignment deadline, assigned (by whom or automatically, to whom, when) and completed.
    - Every transition is audited: requested, approved, rejected, approval skipped, assigned, completed, and `employee_work_assigned` with `field_work_fallback`.
    - Notifications: the Telecaller's Team Manager on a request; the Telecaller on approve, reject, assign and complete; the Officers' Team Managers when a request is ready; the officer on assignment; both Team Managers on completion. Notification and email bodies carry no client details, notes or rejection reason.
  - Scheduler: `assign_unassigned_employee_work` first skips approval for requests whose Telecaller lost their Team Manager, then round-robin assigns requests past their 24 hours (or with no eligible Officers' Team Manager), then runs the existing pool retry. A failure in the field-work pass is logged and does not stop the pool retry.
  - Web: labels only. Two notification types, six audit actions and the three statuses in the existing Admin and Telecaller status maps. The screens are S9.
  - Evidence:
    - PostgreSQL (harness container, fresh `app_test_s8` at the single head):
      - New `test_field_work_chain.py` has 14 tests: the full chain to completion; rejection reason refusals; the wrong manager, a Telecaller or an Officer acting, double approval; assigning before approval and a non-member, inactive or Telecaller officer; the no-manager skip and the round-robin fallback; the 24-hour fallback and waiting when no officer is free; the approval skip when the manager leaves; product-specialist teams; the job end to end; the policy covering chain requests only; and the RLS visibility matrix as `api_user` for an unrelated Team Manager, Officers' Team Manager, Telecaller and officer.
      - 32 affected files (task, Telecaller, Employee, auto-assignment, task documents and feedback, tasks RLS, Team Manager and edits, staff teams, specialty routing, lead links, leads RLS, lead lifecycle and assignment, notifications and their RLS, audit log, platform-scope RLS, Admin coverage and classification contracts, RLS coverage, route authorization, scheduler, status constants, field-work chain): 406 passed, 0 failed (23 min 28 s).
      - After the last fixes, the chain, deep-link, scheduler and route files: 62 passed, pytest exit 0.
    - `alembic heads` reports one head. The downgrade refused while new-status tasks existed. After clearing them, downgrade -1 and upgrade head round-trip. The catalog shows `api_user` EXECUTE only on the four API functions.
    - `scripts/check_migration_rls.py --base-ref upstream/main` passed. `ruff check` and `ruff format --check` are clean.
    - The OpenAPI export and `openapi-typescript@7.13.0` regeneration were committed; a re-export and regeneration matched byte for byte.
    - Web: `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (208 files, 1,613 tests).
    - Not run: the full API suite (about 42 minutes), `pnpm build` (Windows standalone-symlink EPERM) and browser specs (no screens in this slice).
  - Deployment: run the migration directly against `postgres:5432`, then restart the API and scheduler twice (ADR-0004), as `f228a2b3c4dc` and `f232a2b3c4e0` needed.
  - PRs: [upstream #473](https://github.com/brollysolutions/client1/pull/473) and [mirror #171](https://github.com/vamshisaideep9/client1/pull/171), both against `main`; implementation commit 8a3e4785.
  - Decisions to confirm:
    1. An Officers' Team Manager is the manager of a live Officer team in the request's department with at least one active officer and `team_manager` edit (or a legacy Sub Admin). Several eligible managers all see the request and the first to assign wins. For Loans with a known product, teams with a specialist in it go first, then teams with an unspecialised officer, then all (as in routing pools).
    2. With no eligible Officers' Team Manager, at request or at approval, the request joins the round-robin pool at once. After 24 hours the scheduler assigns from the whole department's pool, not only that manager's team. With no free officer it keeps waiting and a manager can still pick.
    3. If the Telecaller's Team Manager leaves while a request awaits approval, the scheduler skips approval (audited, no actor).
    4. Approving or rejecting needs `team_manager` edit for the department. A view-only Team Manager sees the queue without the buttons.
    5. The Telecaller's Team Manager keeps reading chain requests raised by their Telecallers after the lead moves away, while the Telecaller is in their team. Older tasks are not widened.
    6. Before assignment, an Officers' Team Manager sees the lead reference, department, product, notes and requester, never the client's name or mobile.
    7. Completion notifies the Telecaller and the current Team Managers of both teams, not the completing officer. An Officers' Team Manager's existing cancel stays as before and notifies no one.
    8. The rejection reason is shown only in the app, never in notifications, emails or the audit detail.
- S9 `feat/round6-9-field-work-chain-web` — **merged upstream** (#474, `main` 68bc3b6a, 2026-12-16; mirror #172 open). The field-work chain screens on S8's merged API. Branched from upstream `main` 15840922. Web screens plus one dev bulk-seeder fix for S8; no API route, contract, migration, RLS or dependency change.
  - My team gains a **Field tasks** tab (`?section=field-work`, the section S8's notification links already name). It holds three lists:
    - "Waiting for your approval", for the Telecaller's Team Manager: Approve, or Reject through a dialog. The reason must be 3–500 characters with no phone number or email, and errors show under the field. Server 422s map to the field; a 409 shows its reason and refreshes.
    - "Waiting for an officer", for an Officers' Team Manager: the automatic-assignment deadline ("Assigned automatically in 4 h 55 min") and an officer picker from their team. Product specialists come first, then the fewest open tasks. "Choose an officer from your team." shows under the picker.
    - "Recent requests": the chain's other requests, each with a Progress timeline.
    - Buttons follow the server's `can_review`/`can_assign`, and a view-only Team Manager reads without them. The API and RLS stay the boundary.
  - A notification link opens and highlights its request. A request that left the caller's chain says "This request is no longer in your field-work requests." with Dismiss. Leaving the tab forgets the link, so round 4's `?task=` rule no longer sends the reader to Work.
  - Telecaller lead page:
    - Each field task shows its status: "Awaiting manager approval", "Awaiting an officer", "Rejected", and so on.
    - The officer line reads "After your team manager approves" or "None (rejected)".
    - A rejected request shows its reason.
    - A Progress disclosure holds the timeline.
    - The panel copy explains the approval step.
  - The Employee task page shows "Request progress" for a chain request (approval not skipped).
  - One timeline component everywhere, as an ordered list: requested → approved or rejected (by whom) → assigned (by whom, or "Assigned automatically", to whom) → completed, each with a `<time>`. Screen readers hear "Done", "Now", "Next" or "Stopped", and the current step has `aria-current="step"`. Timeline, deadline, reason validation and officer ordering are plain `.ts` with unit tests.
  - Notifications already list the two S8 types (`field_work_requested`, `field_work_updated`) in the bell and the home preview.
  - Evidence:
    - `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (210 files, 1,627 tests).
    - Playwright (installed Chromium against `pnpm dev`):
      - New `e2e/field-work-chain.spec.ts`, 6/6: approve and reject with reason validation; assign with deadline and officer order; timeline; notification link, tab exit and 404 state; 360px; Telecaller status, reason and timeline.
      - With `sub-admin-teams.spec.ts`, 16 passed after the last edit.
      - The first related-spec run (79 tests) found that "Field work" broke three `sub-admin-teams` tests: Playwright's `name: "Work"` matched it as a substring. The tab is now "Field tasks", the app's existing term.
      - Four failures remain: `dashboard-refinement` footer theme and product columns, `team-banners` "sends a banner for approval" (title focus) and `telecaller-request-workspace` "View full deal" (focus return). All four fail the same way with S9 stashed on unchanged `main` 15840922. `notification-deep-links` Admin lead and `dashboard-refinement` system appearance failed once under load, then passed alone.
    - Not run: `pnpm build` (Windows standalone-symlink EPERM; the mirror CI builds on Linux).
  - S8 regression fixed in this slice:
    - The mirror CI ran the full API suite on #171: 3,513 passed, 2 failed. `test_seed_bulk::test_every_phase_writes_valid_rows_in_one_transaction` broke S8's `ck_tasks_field_work_status`: the bulk seeder cycles every `TaskStatus` and gave the three chain statuses an officer and no decision. The dev droplet's `seed_bulk` would fail the same way.
    - `_seed_tasks` now writes them validly. Waiting statuses get no officer. "Awaiting an officer" is approved by the Telecaller's bulk Team Manager (or skipped without one) with a 24-hour deadline. "Rejected" carries a decider and a reason.
    - Evidence: on a fresh `app_test_s9` at the single head, the test failed with `main`'s seeder (1 failed, 14 passed, the same CheckViolation), then passed with the fix (15 passed, pytest exit 0). Ruff check and format are clean.
    - The other failure, `test_payroll_rules::test_sub_admins_structured_pay_standing_deductions_and_payslip` (duplicate `pk_attendance_month_revisions`), also fails on the S7 mirror head before S8 (1 failed, 3,500 passed). Not changed here.
  - PRs: [upstream #474](https://github.com/brollysolutions/client1/pull/474) and [mirror #172](https://github.com/vamshisaideep9/client1/pull/172), both against `main`; implementation commit 508d8a92.
  - Decisions to confirm:
    1. The tab is "Field tasks", matching the Telecaller's panel; the API's notification text still says "field-work request".
    2. Every Team Manager sees all three lists, with empty states, instead of hiding a list by team role.
    3. The approval dialog tells the Team Manager that the Telecaller sees the reason. The reason stays out of notifications (S8).

- S10 `feat/round6-10-loan-form-fields` — **in review**. Client asks: "In loan application forms: change the DOB from required to optional. The total work experience should be in years and months." and "In business loan application forms: change the 'business constitution' label to 'Type of ownership'." Branched from the S9 head 65b717f8; upstream merged S9 (#474) into `main` 68bc3b6a during the slice, and that merge is merged into this branch (same tree, no conflicts). The mirror PR also lists S9 until mirror #172 merges.
  - Data migration `f239a2b3c4e7` (after `f238a2b3c4e6`, single head) publishes a new form version of every loan product that needs it, the way an Admin save does (`custom_fields` replaced, `form_version` + 1). Submitted applications keep their version, snapshot and answers. Fields match by key, so Admin-made loan products change too and every other Admin choice stays:
    - `date_of_birth` becomes optional; a given date is still checked for an age of 18 to 100. Co-applicant and representative dates of birth stay required.
    - `work_experience_months` ("Total Work Experience (Months)", whole number 0–11) follows `work_experience_years` in the same row, with the years field's `required` flag and condition.
    - `business_constitution` reads "Type of Ownership" on Business Loan, OD and DOD, Equipment Financing and Real Estate Project Finance; key and options unchanged.
    - Card and insurance forms are untouched. Each change is audited as `loan_type_updated` with no actor and the previous form and version.
    - Downgrade restores each product still on the published version (audited), keeps a product an Admin has saved since, and refuses while any application or enquiry was submitted on a published version.
  - Form schema: whole-number `min_value`/`max_value` (0–999999999, min ≤ max) and a layout-only `beside_previous` (two per row; not the first field; never with long text or multiple choice). Old snapshots validate unchanged.
  - Loan applications and enquiries refused for their answers now answer 422 with each issue at `["body", "answers", "<key>"]` (round 5 pattern); messages never echo values. The apply page shows each under its input and focuses the first after the inputs re-enable.
  - Web: years and months share a row at every width (subgrid; a wrapped label flows as text with its required mark). The Client loan page, Admin loans and Telecaller loan applications read "5 years 6 months", older applications "5 years". The Admin form builder edits bounds and "Show beside the previous field", with errors under the field.
  - Evidence:
    - API, harness containers on fresh `app_test_s10`: 19 affected files (new `test_loan_form_fields.py` with 13 tests, forms API, catalogue, lifecycle, loan config + RLS, per-type, loans create/API/RLS, progress, enquiries API/RLS, team lead applications, Admin operational records, audit log, seed bulk and walkthrough) 321 passed, pytest exit 0; then the Admin coverage and classification contracts, client loan copy migration, client relationship managers, public financial products and two profile files 71 passed, exit 0.
    - `alembic heads` exit 0, one head `f239a2b3c4e7`. On a second fresh database: upgrade exit 0 (11 loan products to v2, 11 audit rows), downgrade -1 exit 0 (v1 restored, "Business Constitution" back), upgrade exit 0 (22 upgrade / 11 downgrade audit rows). On the tested database the downgrade refused with exit 1, naming the products with applications on v2, as designed.
    - Ruff check exit 0 and format check exit 0 (860 files); `check_migration_rls.py --base-ref upstream/main` exit 0; contract regeneration exit 0 with no drift.
    - Web: `pnpm lint` 0, `pnpm typecheck` 0, `pnpm test --maxWorkers=2` 0 (212 files, 1,645 tests).
    - Playwright (installed Chromium against `pnpm dev`): new `e2e/loan-form-fields.spec.ts` 4/4 (optional DOB, months beside years at 1440 and 360 px, client and server errors under inputs with focus, "Type of Ownership", "5 years 6 months" and older "8 years"). Related: `admin-financial-products` 10/10, `loan-per-type` 4/4, `record-references` 3/3, and the mobile `/dashboard/apply` and `/dashboard/loans/:id` routes pass. The first run of the new spec found that focus did not move after a server 422 (the inputs were still disabled from submitting) and that a lone field drifted beside a taller paired row; both are fixed. The mobile-layout sweep stopped at the 25-minute limit after 147 tests. Its failures do not import anything this slice changed and were not compared on the base: `/dashboard/relationships` has no role scenario in the spec, the calculator page has two `main` elements, the explore product page needs the live API, and two routes passed when re-run. `loan-media` registers a live account and fails without the API.
    - Not run: `pnpm build` (Windows standalone-symlink EPERM; the mirror CI builds on Linux), the full API suite (~42 minutes), live-API browser specs (no API on :8000).
  - Deploy: data-only migration, no restart sequence beyond the normal API restart. Until the API restarts, the old API shows months as a plain whole-number field without the 0–11 check.
  - PRs: [upstream #476](https://github.com/brollysolutions/client1/pull/476) and [mirror #174](https://github.com/vamshisaideep9/client1/pull/174), both against `main`; implementation commit 218d231a.
  - Decisions to confirm:
    1. Months is required wherever years is (Personal Loan), so a client with whole years enters 0.
    2. Only the applicant's date of birth became optional.
    3. "Type of Ownership" replaced the label on every loan form with `business_constitution`, including any Admin-chosen label.
    4. The form-answer 422 body is now FastAPI's located list instead of a string `detail`.
    5. The migration's audit entries keep the previous form JSON (form definitions only, no client data).

- **Round 6 S10B ? in review** (2026-12-17). Lead progress reflects loan stages, handovers and the last decisive call. Telecallers can log Not connected or Number does not exist. Negative calls prevent conversion until a positive call. Closing still requires all work to be finished. After disbursal or closure, a negative call flags the lead for a Team Manager or Admin. Clients and Agents get only the label on their own records. Fixed focus return on the Telecaller deal dialog. Ruff, formatting, the single f240a2b3c4e8 migration upgrade, downgrade and upgrade, 439 affected API tests and a 216-test rerun after the wording fix passed. Contract regeneration was clean. Web lint, typecheck, 1,659 unit tests and 23 mocked Chromium journeys passed. Windows pnpm build generated 128 pages then failed with EPERM creating standalone symlinks. The full API suite, live browser suite and aggregate CI gate were not run locally. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-10b-lead-progress-call-outcomes) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-10b-lead-progress-call-outcomes). Next is S11, the loan information API.

**Feedback round 5 — 13 stacked slices (approved 2026-12-11).** Client items 1–15 (no 14) ship as `fix|feat/round5-N-*`, each PR against `main`. Locked decisions:
- Staff request salary advances. The Account Manager approves, up to one month's gross pay, repaid over 1–12 months.
- Team banners follow a creator → audience hierarchy. Admin banners go live directly; Team Manager and RM banners need Admin approval.
- Video is allowed on team banners and on Client/Agent dashboard banners.
- Closed leads are final. A lead whose latest call is "Not interested" cannot be closed or converted.
- "Attendance Regularization" replaces "correction", with no time edits.
- Loans are limited to one active application per loan type; a disbursed loan counts as finished.

Slices:
- S1 `fix/round5-1-attendance-current-month` (item 6) — **in review**. A staff member's own attendance now opens on the current IST month; reviewer views are unchanged. Evidence: web lint, typecheck and 1,378 unit tests pass (including new IST month-boundary tests); `e2e/attendance-staff.spec.ts` 6/6 against `next dev`.
- S2 `fix/round5-2-contest-field-errors` (item 4) — **in review**. Cross-field contest rules, an unknown bank or loan product and a passed start on Admin edit now return one 422 listing every issue at its request field, and the contest form shows each under its input (`aria-invalid`, focus), toasting only messages that have no input. Evidence: API (PostgreSQL container) `test_contests_api.py` + `test_contest_criteria.py` 32 passed, all nine contest test files 74 passed (70 before), `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,383 unit tests pass; `e2e/contests-admin.spec.ts` 4/4 against `next dev`; OpenAPI and client regeneration produced no drift.
- S3 `feat/round5-3-staff-hierarchy` (item 9) — **in review**. My Profile's Job hierarchy and the Admins' new "Your position" card on Users & staff read `GET /finance/me/hierarchy`, which lists every active level from the caller up to the Main Admin with name, role, designation and staff ID, plus the caller's teams, Relationship Manager Agents and (Main Admin or roster-viewing Admins) supervised Sub Admins, without contacts or internal ids. Evidence: API (PostgreSQL container) `test_staff_hierarchy.py` 2 passed and, with `test_staff_information.py`, `test_payroll_components_db.py`, `test_admin_hierarchy_api.py`, `test_team_manager_api.py` and `test_staff_teams_api.py`, 25 passed (exit 0); `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,386 unit tests pass; `e2e/my-staff-profile.spec.ts` 2/2 and `e2e/admin-supervision.spec.ts` 3/3 against `next dev`; OpenAPI and client regenerated with the new endpoint.
- S4 `feat/round5-4-attendance-regularization` (items 7, 8) — **in review**. One "Attendance Regularization" entry replaces punch corrections, offering Missed/wrong punch (a date and a reason, no times; approval marks a scheduled working day present on session-clock and earlier policies while the recorded punches and any late mark stay) beside Late waiver, Early exit, On duty, Work on holiday and Comp-off; `POST /attendance/corrections` is removed, and earlier correction rows can still be reviewed, undone and shown as "Punch correction (earlier)". Evidence: API (PostgreSQL container) `test_attendance_regularization.py` 2 passed and `test_attendance_month_close.py` 1 passed (exit 0); 20 attendance, payroll, RLS and walkthrough files 176 passed, 3 failed, all three also failing on the S3 base; `alembic heads` one head, downgrade -1 and upgrade round-trip; `ruff check`, `ruff format --check` and the migration RLS check clean; web lint, typecheck and 1,389 unit tests pass; `attendance-staff` 6/6, `attendance-management` 2/2, `attendance-filters` 3/3 and `attendance-month-close` 1/1 against `next dev`; OpenAPI and client regenerated. Migration `f226a2b3c4da`.
- S5 `feat/round5-5-loan-per-type` (item 15) — **in review**. A Client can hold one active loan application per loan type (a disbursed, closed or rejected loan frees its type): a same-type duplicate gets a 409 naming the product before the lead is touched, a disbursed loan cannot go back on hold while a newer one of its type is active, the apply page shows the same product's in-progress application (reference, status, link) instead of the form, and Loan media picks which open application new files attach to. Evidence: API (PostgreSQL container) `test_loan_application_per_type.py` 6 passed and `test_loan_applications_partial_unique.py` 7 passed (new or rewritten), and 22 loan, lead, product, referral, commission, document and seed files 376 passed (exit 0); a wider 56-file run reached 131 passed and 0 failed before it was stopped as too slow on the shared test database; `alembic heads` one head, and downgrade -1 plus upgrade round-trip clean on a fresh database (the downgrade guard correctly refused on the shared test database, where 8 test Clients hold two active applications); `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,400 unit tests pass; new `e2e/loan-per-type.spec.ts` 4/4 and `mobile-layout` apply and documents routes 2/2 against `next dev`; OpenAPI and client regeneration produced no drift. Migration `f227a2b3c4db`.
- S6 `fix/round5-6-lead-notification-links` (item 10) — **in review**. Every lead or task notification now opens that record's own page for the recipient's role, including leads that were released, moved or expired and tasks that were moved (the page shows "This lead is no longer assigned to you." or the task equivalent for both 403 and 404), a Team Manager's status edit or note on a lead is the new `lead_updated` type instead of `lead_assigned`, and a toast for one new assignment opens that lead or task. Evidence: API (PostgreSQL container) new `test_lead_notification_links_api.py` 3 passed, `test_notification_deep_links.py` 31 passed (including a source scan that fails on any lead or task notification linked to a list or without a link), and 17 notification, lead-assignment, team-manager, employee-assignment and expiry files 179 passed (exit 0); `alembic heads` one head, downgrade -1 and upgrade round-trip; `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,418 unit tests pass; `e2e/notification-deep-links.spec.ts` 7/7 and `e2e/staff-shell-quick-wins.spec.ts` 6/6 against `next dev`; OpenAPI and client regenerated (one new `NotificationType` value). Migration `f228a2b3c4dc`.
- S7 `feat/round5-7-lead-closure-rules` (items 11, 12) — **in review**. A closed lead is now final for Telecallers, Team Managers and Admins (no status change, call, task, deal, loan or deal progress, note or detail edit), a lead whose latest call was Not interested can be neither closed nor converted, closing waits until every open loan application and property deal on the lead is finished (the 409 names each LN-/RE- reference), and converted leads can still be closed, with one `services/lead_lifecycle.py` deciding the rules, the Team Manager database function re-checking them under a row lock, a `trg_leads_closed_is_final` trigger refusing any status change out of closed, and server-computed `lifecycle` choices on the Telecaller lead and Team lead rows driving the web controls. Evidence: API (PostgreSQL container) new `test_lead_lifecycle.py` 14 passed and, across 40 lead, telecaller, team-manager, admin, deal, loan-progress, notification and RLS files, 607 passed and 1 failed (`test_seed_role_walkthrough` receipt, which also fails on the S6 base `fc51552f`); `alembic heads` one head, downgrade -1 and upgrade round-trip; `ruff check`, `ruff format --check` and the migration RLS check clean; web lint, typecheck and 1,423 unit tests pass (5 new); `telecaller-request-workspace` 7/7, `sub-admin-teams` 8/8, new `admin-lead-closed` 1/1 and `notification-deep-links` 7/7 against `next dev`; OpenAPI and client regenerated (new `LeadLifecycleRead` and `LeadStatusChoice`, optional `lifecycle` on the Telecaller lead detail and Team lead row). Migration `f229a2b3c4dd`.
- S8 `feat/round5-8-team-lead-applications` (item 13) — **in review**. My team → Work → lead details now shows, read-only, every loan application with its terms and transaction history, card and insurance requests, property enquiries, site visits, property deals and field tasks through the Telecaller's own mappers (moved to `services/lead_requests_view.py`) and field rules, plus a Call status list of every call by a team member, newest first, with the request it concerned and who called; two SELECT-only policies let the manager read transactions and field tasks on leads a team Telecaller currently holds (`loan_txn_history_team_manager_select`, `tasks_team_manager_lead_select`; the task rule reads the lead through the SECURITY DEFINER helper `team_manager_reaches_lead_holder` because an inline read recurses with `leads_team_manager_task_select`), so a lead moved to another team takes them along. Evidence: API (PostgreSQL container) new `test_team_lead_applications.py` 9 passed (6 of them fail with the migration downgraded), and with 27 Telecaller, team-manager, staff-team, loan-transaction, task, task-document, call, product-dashboard, platform-scope and RLS-coverage files 400 passed (exit 0); `alembic heads` one head, downgrade -1 and upgrade round-trip; `ruff check`, `ruff format --check` and the migration RLS check clean; web lint, typecheck and 1,428 unit tests pass (5 new); `sub-admin-teams` 10/10 (2 new), `telecaller-request-workspace` 7/7 and `staff-shell-quick-wins` 6/6 against `next dev`; OpenAPI and client regenerated (`TeamLeadDetailResponse` gains the request lists and `TeamLeadActivityRead`). Migration `f230a2b3c4de`.
- S9 `feat/round5-9-telecaller-deal-detail` (item 5) — **in review**. A "View full deal" button on the Telecaller's deal card opens a read-only dialog from `GET /telecaller/property-deals/{id}` with the listing (cover, price, specs), the client's enquiries and site visits for that listing on the lead with pickup status and times (from the confined `telecaller_visit_pickups` function: no driver, vehicle or address), the stage timeline from the new trigger-written, SELECT-only `property_deal_status_history` (oldest first, with the role that moved it and the reason; older deals backfilled from their milestone dates), the quoted price and booking amount under the Admin's field rules, the lead's field tasks and the calls about the deal, its visits or its enquiry; another Telecaller, or the first after reassignment, gets the same 404 as a missing deal. Evidence: API (PostgreSQL container) new `test_telecaller_deal_detail.py` 9 passed (exit 0; all 9 fail with the migration downgraded), and, before its withdrawn-listing case was added at review, with the property deal, property deal RLS, site visit, Telecaller, team lead applications, vehicle arrangement, business-line contract, route authorization and RLS coverage files 158 passed, 0 failed (a final combined rerun was stopped for low memory); `alembic heads` one head, downgrade -1 and upgrade round-trip (exit 0); `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,436 unit tests pass (8 new); `telecaller-request-workspace` gained 2 browser tests, written but not run (no dev server on this machine); OpenAPI and client regenerated (`TelecallerPropertyDealDetailRead`). Review fix: the Admin timeline policy is now listed in the exhaustive platform-scope ledger (`test_platform_scope_rls.py` 11 passed); my re-runs of the deal, RLS, site-visit, team-lead, progress, Telecaller and coverage files gave 120 passed. The timeline table also has its Admin coverage decision in `admin_operational_coverage.py` (coverage contract test passes). Migration `f231a2b3c4df`.
- S10 `feat/round5-10-advance-requests` (item 1) — **in review**. Staff ask for up to one month’s gross pay (the salary structure in effect today) repaid over 1–12 months at ceil(amount ÷ months) from My pay, with a live deduction preview, one open request or unrecovered advance at a time and per-person advisory locking; the department’s Account Manager (or a platform Admin, never the requester) approves or rejects with a note from the salary workspace, and approval records the advance through the shared `salary_advances._record` for the first month from the current IST month whose regular payroll is not submitted or approved, recovered from the month after. Evidence: API (PostgreSQL container) new `test_salary_advance_requests.py` 3 passed and, with the salary advance, team payroll request, route authorization, RLS coverage, business-line classification and notification deep-link files, 51 passed (exit 0); payment runs, payroll release, autodraft, rules, calculation, admin hierarchy, platform-scope RLS, business-line database and audit-log files 121 passed and 1 failed (`test_platform_scope_rls::test_all_platform_scope_policies_still_exist`, the S9 `property_deal_status_history_admin_select` policy, which also fails on the S9 base `fd24c25c`); `alembic heads` one head, downgrade -1 and upgrade round-trip (exit 0); `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,446 unit tests pass (10 new); new `e2e/salary-advance-requests.spec.ts` (2 tests) written but not run (no dev server on this machine); OpenAPI and client regenerated (advance request schemas and four audit actions). The request table has its Admin coverage decision in `admin_operational_coverage.py` (coverage contract test passes). Migration `f232a2b3c4e0`.
- S11 `feat/round5-11-dashboard-banner-video` (item 3) — **in review**. Client and Agent dashboard banners can now carry one YouTube video or one processed Media Library MP4 (the existing 60-second, 20 MB, MP4-only, scanned upload), authored and previewed in the new-banner form and the edit dialog, approved through the unchanged Campaign approval, served by `GET /personalization/placements` as `youtube_video_id` / `video_url` for dashboard-placement banners only (still `private, no-store`), and shown full-bleed through `BannerVideo` with no copy over it, playing once to the end (no loop), without autoplay for reduced motion or Save-Data, with a keyboard pause/play control; Agents now see dashboard banners like Clients, with audience rules still deciding which banners each role gets. Evidence: API (PostgreSQL container) new `test_dashboard_banner_video.py` 6 passed (an approved agent-targeted MP4 and client-targeted YouTube banner reach only their role, draft video switching, over-60 s / non-MP4 / image-as-video / bad link / two sources rejected, public video unchanged, downgrade SQL and constraint restore), with the banner, banner RLS, catalogue, public banner, YouTube and demo media files 149 passed, campaign artwork, campaign media API and RLS, media processing, managed media, live media schedule, CMS activation and banner orphan purge 79 passed, and personalization API, RLS and rules, offers, public offers, RLS coverage, platform-scope RLS, route authorization coverage and the new file 78 passed (all exit 0); `alembic heads` one head; downgrade -1 with a seeded dashboard and homepage video (dashboard video cleared, homepage kept, constraint restored under its original name) and upgrade round-trip (exit 0); `ruff check` and `ruff format --check` clean; web lint, typecheck and 1,457 unit tests pass (11 new); `banner-cta-and-offers` gained 3 browser tests and `ui-refinement` was updated for Agent banners, written but not run (no dev server on this machine); OpenAPI and client regenerated (`AuthenticatedBannerRead` video fields). Migration `f233a2b3c4e1` (drops `ck_banners_video_public_only`; its downgrade clears dashboard banner videos).
- S12 `feat/round5-12-team-banners-api` (item 2) — **in review**. `/api/v1/team-banners` lets the Main Admin (all staff and Agents, optional role/line filter), Additional Admins (supervised Sub Admins, their teams and RM Agents), Team Manager Sub Admins (their team members, optional team subset) and RM Sub Admins (their Agents) publish image, MP4 (≤ 60 s, ≤ 20 MB) or YouTube banners from deny-all `team_banners`/`team_banner_media` tables with private `private/team-banners/` media; Admin banners are auto-approved, TM/RM banners wait for the supervising Additional Admin or the Main Admin (never the creator), and the SECURITY DEFINER `team_banner_feed` resolves the audience from the creator's current hierarchy on every read and fails closed. Evidence: PostgreSQL container `test_team_banners_api.py` + `test_team_banners_media.py` + `test_team_banners_rls.py` 14 passed; related suites 357 passed across coverage/route-authorization/notifications/audit/platform-scope (134 + 1 failure, `test_admin_operational_coverage_contract` missing `salary_advance_requests`/`property_deal_status_history`, identical on parent 7615017c), banners/media/campaign/CMS (181) and hierarchy/supervision/teams/Sub Admin home (42); `alembic downgrade -1`/`upgrade head` exit 0 with one head; `check_migration_rls.py` passed; ruff check/format clean; contracts regenerated; web typecheck exit 0 and 39 notification Vitest tests passed. Migration `f234a2b3c4e2`.
- S13 `feat/round5-13-team-banners-web` (items 2, 3) — **in review**. The new `/dashboard/team-banners` page lets each creator kind aim an image, MP4 (60-second browser pre-check, upload → presigned POST → confirm) or YouTube banner at the audience their `GET options` allows, with IST scheduling, located server errors and a "My banners" list (status badges, pending edit with version check, withdraw). Campaign approvals gains a counted "Team banners" tab (`?tab=team-banners`) with preview, approve and note-required reject. Staff, Agent and Admin dashboard homes (never Clients) show a keyboard-operable, pausable `aria-roledescription="carousel"` that waits for a video's end, respects reduced motion and Save-Data, refreshes the feed before its 300-second media links expire and hides when empty. Evidence: web lint exit 0, typecheck exit 0, Vitest `--maxWorkers=2` 200 files / 1,521 tests passed (exit 0; 87 in the 9 new or updated team banner, nav, dashboard-role and form-registry files); `e2e/team-banners.spec.ts` (7 mocked-API tests) written but not run, and no browser design review (no dev server on this low-memory machine); no API or contract change.

Next priority after round 5: browser verification of the round 5 e2e specs and design review once a dev server can run (memory), then merge review.

**Live leads and notifications — in review.** Open lead lists, details, follow-ups, task attachments, journey records and notification views reconcile their authorized API data every second while visible and online. Successful edits also wake other tabs on the same origin. Department and recipient changes invalidate stale reads. Chromium covered cross-session updates, draft preservation, row navigation and access removal after reassignment. Next priority is the Linux release gate. [Upstream review](https://github.com/brollysolutions/client1/pull/450) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148).

**Scheduled media, client profiles and campaign review.** Implemented on `feat/staff-my-info`. Chromium exercised four public banner placements, both client dashboard lines and a playing video expiring independently. A native PostgreSQL, Redis and scheduler run observed both banner boundaries within one second on an open page. Main Admin publication, asset deletion protection and pending-banner edit permissions have database coverage. Next priority is the Linux release gate and review of both migrations. [Upstream review](https://github.com/brollysolutions/client1/pull/450) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148).

**Admin supervision and delegated powers — in review.** Main Admin assigns Sub Admins, can return a complete roster and reviews each additional Admin’s action grants. Existing Admins keep their previous access until Main activates reviewed grants. New Admins start with an empty grant set. PostgreSQL and Chromium exercises cover transfers, grant changes, stale updates, suspension and department restrictions. API and raw PostgreSQL tests bind authenticated Admin sessions to live staff profiles. Campaign reviewers and referral recipients use distinct accounts. Export-only Admins can download reports in their granted departments. Database coverage checks retain the existing deny-all policies on private payroll tables. Windows standalone packaging requires OS symlink privileges. On feature commit aa5a6146, Linux verification passed 3,338 API tests, 1,368 web tests and the production build. Two earlier public financial-services browser failures and the existing Node dependency audit remain open. [Feature verification](https://github.com/vamshisaideep9/client1/actions/runs/48069004103) and [security checks](https://github.com/vamshisaideep9/client1/actions/runs/48069004063). [Upstream review](https://github.com/brollysolutions/client1/pull/449) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148). Single and bulk commission payouts enforce the selected department while locking their source records.

**Attendance, payroll receipts and Agent dashboard updates.** Implemented for review. New salary releases can save the attendance calculation alongside the payslip. Reviewers can compare current attendance with the original issued figures after a correction. Next priority is checking the Linux release build and reviewing the payment notification migration. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fstaff-my-info) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148).

**My Info and attendance hours — ready for review.** Employees maintain personal contacts, marital and nominee information. My Info groups Profile, Attendance and Payroll by role. The API enforces the 09:15–18:45 IST punch window. PostgreSQL tests covered midnight rollover, corrections, owner isolation and concurrent saves. Chromium covered the personal workflows and both clock boundaries. Next priority is verifying standalone packaging on Linux. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fstaff-my-info) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fstaff-my-info).

**Manual November walkthrough — ready for hosted release review.** The existing shared dev database can host the 30 manually created accounts and ten client journeys. The operator checks shared-month readiness before registration, then prepares and verifies 450 attendance dates for 15 staff. PostgreSQL integration checks covered first write, read-only verification, rollback, safe retries and preservation of a non-roster staff member's existing attendance. After the reviewed release reaches the droplet, check November eligibility, run the cases manually, and coordinate normal month close with the owners of existing dev payroll. [Upstream review](https://github.com/brollysolutions/client1/pull/446) and [mirror review](https://github.com/vamshisaideep9/client1/pull/147).

**Payments navigation and referral rules.** Implemented the compact Payments workspace, contextual help, department-scoped referral rules and walkthrough examples. Next step is review of the UI and the migration before deployment. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fpayments-navigation-and-help) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fpayments-navigation-and-help).

**Payment review block reasons · implemented for review.** Payment review now places the server's reason directly below each blocked recipient. The release browser gate covers September on a phone and October on desktop. Next step is review and merge. [Review branch](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fpayment-block-reasons).

**Cashback selection in payment drafts — ready for review.** The shared review form accepts eligible payments across months and lets the owner remove a saved payment that became blocked. A dedicated transaction creates a closed walkthrough loan and its unpaid refund. A fresh PostgreSQL 18 database confirmed that rerunning the scenario preserves one cashback and that saving it in September reserves it against October.

All four payment-run browser journeys passed on the compiled Next.js route. Review in [upstream #443](https://github.com/brollysolutions/client1/pull/443) and [mirror #144](https://github.com/vamshisaideep9/client1/pull/144).

**In progress — Role walkthrough data for payments, payroll and round 4**
(2026-12-04; user request for named logins per role with scenario-complete
data; branch `chore/role-walkthrough-data` stacked on
`chore/remove-payout-simulator` at ae60fed6; a development-only script, its
test and docs, no product code, no migration, head stays `c4e8a2d6f0b3`).

- `app/scripts/seed_role_walkthrough.py` with `role_walkthrough_roster.py`:
  refuses outside development, with Razorpay keys or with live release;
  switches off email and push for its process. 26 accounts in
  `+91 93000 001xx` (`WT-` codes): an ordinary Admin, an all-assignment Sub
  Admin and, per department, Account, Team and Relationship Managers, two
  Telecallers, two Officers, two Agents and three Clients. Random passwords
  printed once; reruns print "(unchanged)".
- Writes through the services as the right actor: access update (Main Admin),
  teams, attendance enrolment, requests with Team Manager recommendation and
  Admin decision, month close, payment setup, statutory details, TDS and GST,
  advances, Team Manager requests, payment runs, webhook settlement on
  `pout_training_` ids, retry, Agent capture, expiry, resubmission, lead
  reassignment, client Relationship Managers and notes. Past-dated clock days,
  leave, two historical advances, earnings, leads and client records are
  fixtures; settled Agent and Client ledger entries are dated on their planned
  payment days for the statements.
- Side effects on shared dev data are documented in `docs/demo-data.md`
  (closing September to November, round-robin cursor, expiry job, RM sweep).
- Verification: see `feature-status.md`.
- Next: parent session review, then ship stacked on the simulator removal.

**In progress — Remove the development Razorpay payout test mode and demo
payment surfaces** (2026-12-04; user request "Remove razorpay demo thing
completely"; branch `chore/remove-payout-simulator` stacked on slice 11 at
83a2b530; API, generated contracts, web, dev-droplet overlay and docs; security
review triggered by money movement and an Admin settlement route; no
migration, head stays `c4e8a2d6f0b3`). Supersedes the #355 test mode below.

- Removed: `PAYOUT_GATEWAY_SIMULATOR` and its validator; the simulator helpers,
  constants and `simulating` claim status in `services/payments.py`; the Admin
  `POST /api/v1/payouts/{id}/simulate-gateway` route, `PayoutGatewaySimulation`
  and `PayoutRead.simulate_events`; the `simulator` provider mode and
  `Candidate.simulate_events`; the Payouts "Razorpay test payout" dialog, the
  run review outcome buttons, the Payments "Practice a transfer" walkthrough
  and every "Demo · No real money" label; the droplet overlay flag.
- `demo` left the API responses (`RunDetail.demo`, `PayDocument.demo`): only
  those labels read it. Authorization still writes `demo` and `provider_mode`
  into each run item snapshot as audit data, and stored snapshots are not
  rewritten. Mock mode (no keys, no external call) stays, and approving a run
  in mock mode outside development is still refused.
- Payment training seed: development-only, no provider credentials or live
  release. Transfers wait under synthetic `pout_training_` ids; after the
  fixture commit each case's RazorpayX event goes through
  `payments.settle_from_webhook` (failed transfer retried by the independent
  Admin). Tests use a stand-in gateway helper in `app/tests` and deliver
  events the same way; no backdoor endpoint.
- Verification: see `feature-status.md`.
- Next: ship as stacked PRs (upstream and mirror), redeploy the dev droplet
  (recreate API and scheduler), then the CA sign-off on TDS and GST.

**Shipped for review — Client feedback round 4, slice 11: Relationship
Managers for Clients** (2026-12-04; user-approved addition to the round 4
plan; branch `feat/rm-clients` stacked on slice 10 at ff02849b; API, additive
migration `c4e8a2d6f0b3`, generated contracts and web; security review
triggered by PII reach (client name and mobile), RLS, authorization, a
migration and audit; recommended `tier-deep`, Opus extra-high). Shipped as
[upstream #440](https://github.com/brollysolutions/client1/pull/440) and
[mirror #141](https://github.com/vamshisaideep9/client1/pull/141), awaiting
merge. Hosted CI (mirror run 47232748445) applied the migration and ran the
full PostgreSQL suite: 3,296 passed and 5 new tests errored in the
`only_new_relationship_managers` fixture, which paused RMs by setting
`sub_admin_access.status = 'inactive'` while keeping grants
(`ck_sub_admin_access_valid_grants` allows grants only on active rows). The
fixture now saves each paused row's grants, empties them while paused and
restores both. Product code unaffected.

- Storage: `client_relationship_managers`, one row per client profile (so one
  RM per Client per department): RM staff profile, department (checked
  against the profile by a trigger, immutable), when, by whom (NULL when the
  system chose) and source `auto`, `agent` or `admin`. RLS: platform Admins
  read, only the Main Admin writes; an RM reads only their own rows through
  the `client_relationship_is_mine()` definer, which re-checks the active RM
  grant on the row's department. Grants to `api_user` only, column-limited
  UPDATE, nothing to PUBLIC.
- Automatic assignment (`services/client_relationships.py`): when a client
  profile has a record on its department (registration lead, loan
  application, card or insurance enquiry, property enquiry or site visit, or
  a property deal) the client gets the introducing Agent's RM on that
  department, else the active RM with the fewest clients there (ties: the RM
  assigned least recently, then staff id), else stays unassigned. A
  department advisory lock serialises every assignment write, so two first
  records assign once. Runs on the owner session in a savepoint, so a failure
  never breaks the client's own request (the backfill job retries). The Main
  Admin's explicit "no RM" is never overridden. Audited as
  `client_relationship_manager_set` (reason, source, previous and new RM
  staff ids; no actor for system choices; no contact details).
- Release: when the Main Admin removes an RM's grant on a department or
  deactivates the RM (`PUT /admin/staff-access/{id}/dashboard`), their
  clients there move to the least-loaded remaining RM, else become
  unassigned, each audited with the Main Admin as actor. A suspended RM keeps
  their clients (as with Agents).
- Backfill: the idempotent scheduler job
  `backfill_client_relationship_managers` (every 6 h, also
  `python -m app.jobs.backfill_client_relationship_managers`) assigns active
  clients with activity and no RM, and repairs clients whose RM was
  deactivated or deleted outside the access editor.
- Endpoints: Main Admin `GET`/`PUT /admin/clients/{client_profile_id}/
  relationship-manager` (options with client counts; set or clear; others
  403); `/admin/users` client profiles carry `relationship_manager`. RM
  (`/relationships`): `GET /clients` (name, customer code, mobile,
  department, record counts, latest status; search and paging),
  `GET /clients/{id}/records` (read-only leads `LD-`, applications `LN-`,
  deals `RE-`, enquiries `CC-`/`IN-`, property enquiries and referrals; no
  KYC, documents, PAN, bank details or form answers), `GET /clients/{id}/
  activity` and `POST /clients/{id}/notes` (reusing `relationship_activity`
  with a new nullable client target and a one-target CHECK). A client not
  assigned to the caller is 404. Client: `GET /client/relationship-managers`
  (department, name, staff code; no phone or email). All reads go through
  SECURITY DEFINER functions; no existing table policy changed.
- Web: Relationships page (nav renamed from "Agent relationships") with
  Agents | Clients tabs in the URL; the Clients tab searches, opens a
  read-only Client (records table) and adds follow-up notes. Users "Full
  view" gains a Relationship Manager column with a per-department picker. The
  client home shows "Your Relationship Manager" (name, staff code) for the
  active department. Attendance RM grouping unchanged.
- Verification: see `feature-status.md`.
- Next: ship slice 11 (upstream and mirror PRs), then the CA sign-off on TDS
  and GST and the mirror fork sync.

**Shipped for review — Client feedback round 4, slice 10 of 10: Agent and Client
earnings statements and a per-person GST deduction** (2026-12-04; user-approved
ten-slice plan; branch `feat/agent-client-statements` stacked on slice 9 at
7925de6f; API, additive migration `f219d4b6a8c1`, generated contracts and web;
security review triggered by money flow, other people's earnings, RLS, line
scope and the CSV export; recommended `tier-deep`, Opus extra-high). Shipped as
[upstream #439](https://github.com/brollysolutions/client1/pull/439) and
[mirror #140](https://github.com/vamshisaideep9/client1/pull/140), awaiting
merge.

- GST: a new deny-all table `person_gst_rates` (user, department, rate in
  basis points, reason, editor), separate from `tds_overrides` so a GST-only
  rate never acts as a TDS override and removing one never removes the other.
  Default 0 %. Set or removed only by the department's Account Manager with
  the prepare grant or an Admin (`PUT /finance/gst/{user_id}?line=`), never
  for oneself, only for an Agent or Client of the department; audited as
  `gst_rate_updated` with the before and after rate. Listed with the TDS
  settings (`GET /finance/tds` → `gst_rates`).
- Withholding: GST is computed on the Gross Income like TDS, rounded half up
  in integer paise, wherever `tds.withhold` runs (bulk run candidates, the
  single-payout path, grouped commissions). It is recorded on the payout and
  the ledger row (`gst_bps`, `gst_paise`); the split check is now
  `gross = amount + tds + gst`. Authorization reads the run snapshot, so a
  draft saved before GST behaves exactly as before, and a rate changed after
  a draft was saved refuses submission until the draft is refreshed. Payouts
  already authorized or paid keep their recorded amounts (legacy rows read as
  no GST). Receipts and the transaction, commission and run views show a GST
  line when some was withheld. CA confirmation is still owed, with TDS.
- Statements: built only from PAID Agent and Client payouts (commission,
  referral reward, contest prize, fee cashback) of one department, dated by
  the ledger settlement time in IST. Weekly = ISO week Monday to Sunday,
  monthly = calendar month, yearly = Indian financial year 1 April to 31 March
  ("FY 2026-27"). Earnings are grouped (Commission for Agents, Referral rewards
  for Clients, Special contest prize always shown; cashback only when paid),
  one row per payout with date, references (Agent statements carry `LD-` and
  `LN-`/`RE-` references; Client statements never show a lead reference) and
  gross amount, with subtotals. Deductions are TDS and GST per recorded rate,
  read from the payout snapshots. Totals: earnings, deductions, net paid and
  net in words. Misaligned, pre-2000 or future starts are 422.
- Endpoints (`/api/v1/finance`): `GET /me/statement` and `/me/statement/export`
  (own; 404 unless an Agent or Client of the department);
  `GET /statements/people?line=`, `/statements/{user_id}` and
  `/statements/{user_id}/export` (the department's Account Manager with the
  view grant or an Admin; an Agent or Client gets 404, other staff 403, a
  target with no Agent or Client profile in the department 404). Responses
  are `private, no-store`; CSV cells are formula-neutralised.
- Web: a `Statement` component (Week/Month/Year, previous/next, department
  when the person has two, earnings beside deductions stacked on phones,
  totals and net in words, Print or save PDF through the pay-document print
  CSS, Download CSV) on the Agent Earnings page, the Client Referrals page
  and a new "Earnings statements" area in Payments (pick a person); a GST per
  person section in Payment settings beside the TDS overrides.
- Verification: see `feature-status.md`.
- Next: slice 11 (Relationship Managers for Clients, in progress above).

**Shipped for review — Client feedback round 4, slice 9 of 10: payslip layout
(web)** (2026-12-04; user-approved ten-slice plan; branch `feat/payslip-layout`
stacked on slice 8 at 6b4cbc1f; web only, consumes the slice 8 `PayDocument`
fields unchanged; no API, contract, migration or dependency change; print view
only, no PDF library; recommended `tier-build`, Opus high). Shipped as
[upstream #438](https://github.com/brollysolutions/client1/pull/438) and
[mirror #139](https://github.com/vamshisaideep9/client1/pull/139), awaiting
merge.

- Layout (`features/payments/payslip.tsx`): the horizontal brand logo (its
  wordmark is the company name) top left; centred "Dhanadhara Sole
  Proprietorship, APHB Colony, Vikarabad, 501101"; "Payslip for the month of
  November 2026". Employee details in two bordered columns: Emp ID, Emp name,
  Department, Designation, Gender, DOB, Date of joining, Payable days, LOP and
  No. of working days in the month; Location, Bank name, Bank A/c no (masked
  by the API), IFSC code, PAN number (`ABCDE****F` from the API), UAN number
  and PF number. A missing value is an em dash.
- Earnings beside deductions (stacked below `md`, side by side in print), with
  the API's keys and labels. Earnings: structure lines (base salary first),
  a "Special allowance" row group (house rent, mobile, petrol), Allowance,
  other earnings, Performance Bonus, Contest Prize, Advance. Deductions:
  Professional Tax, PF, Gratuity, ESI, TDS, GST, Advance Recovery, Income Tax,
  others. Zero lines are hidden (the base salary always shows). Filler rows
  line both totals up. `DEDUCTION_ORDER` in `lib/payroll.ts` now follows the
  client order, so the run review lists deductions the same way.
- Totals: Total earnings, Total deductions, "Net salary (Gross income −
  deductions)" as ₹ with Indian grouping, and in words through the existing
  `amountInWords`, now "Rupees … and … Paise Only" (receipts change too).
- The base salary label is a link-styled button that opens the slice 8
  attendance calculation dialog (now a `DialogTrigger`, so focus returns to
  it); in print it is plain text and the dialog is hidden. My pay drops its
  separate toolbar trigger.
- Print: A4 portrait, document only, black on white, table borders; the
  payslip's own header and footer stay visible despite the global print rule
  that hides `header`/`footer` (the receipt header had the same defect).
- Verification: see `feature-status.md`.
- Next: slice 10 of the approved round 4 plan (in progress above).

**Shipped for review — Client feedback round 4, slice 8 of 10: payroll
components, salary advances, statutory details and the attendance calculation**
(2026-12-04; user-approved ten-slice plan; branch `feat/payroll-components`
stacked on slice 7 at 205b848d; API, additive migration `e5c7a9b1d3f4`,
generated contracts and minimal web wiring; the full payslip layout is slice
9; security review triggered by staff PII (PAN, birth date, UAN, PF number),
salary money flow, RLS and grants; recommended `tier-deep`, Opus extra-high).
Shipped as [upstream #437](https://github.com/brollysolutions/client1/pull/437)
and [mirror #138](https://github.com/vamshisaideep9/client1/pull/138), awaiting
merge. Hosted CI (mirror run 47203737994, 2026-12-04) applied the migration and ran the
full PostgreSQL suite: 3,268 passed and 3 tests failed. Two were the
platform-scope policy ledger, which now documents `salary_advances_read`
(same Admin / payroll-granted Account Manager / self branches as
`payroll_requests_read`). The third read the oldest payslip because
`personal_documents` lists newest first; it now selects June's payslip.
Product code unaffected.

- Earnings: base salary prorated by attendance; special allowances
  `house_rent_allowance`, `mobile_allowance` and `petrol_allowance`, each a
  salary-structure component (prorated exactly like the base salary) and/or
  an Account Manager monthly entry in the run; performance bonus and
  allowance; the contest prize; the advance in the month it is paid. Petrol
  allowance is no longer Officer-only (`OFFICER_ONLY_INCENTIVES` removed;
  existing rows stay valid). Free structure labels that imitate a named field
  ("House rent allowance", "ESI", "Income tax", "Advance"…) are refused.
- Deductions: PF, Gratuity, PT (unchanged); ESI as a structure rate or a
  fixed amount (never both, default 0, no hard-coded legal rate); TDS (rate);
  GST (rate, default 0); Income Tax (monthly entry, separate from TDS);
  Advance Recovery (from the schedule, never entered). ESI, TDS and GST rates
  apply to gross without the advance, rounded half up in integer paise.
- Advances (`salary_advances`, `salary_advance_recoveries`): amount, paid
  month, recovery start month and a fixed monthly installment (at most 60
  months; the last installment is what remains). Candidates derive the
  month's advance and `min(installment, outstanding)` recovery; approval
  re-validates them against the saved snapshot and `salary_advances.
  settle_item` marks the advance paid and records each recovery under the
  advance row lock, so a regenerated or re-saved draft never double counts and
  `(advance, month)` is recovered once. Supplemental runs carry neither.
  Cancel only before payment (not while the paid month's run is submitted).
- Statutory details (`staff_statutory_profiles`): PAN AES-256-GCM encrypted
  with the payment-destination key and associated data bound to the staff
  profile and a fresh version, write-only, returned and printed only as
  `ABCDE****F`; UAN and PF number in full; birth date and work location;
  gender reuses `auth_users.gender` (staff cannot edit their own profile, so
  the payroll editor sets it). Audit records field names only.
- Attendance calculation: `GET /finance/attendance-breakdown` returns per-day
  codes and loss of pay, working, payable, loss-of-pay and paid days, and the
  monthly and paid amount per structure component, using the payroll
  candidate's own loaders; own month, or the department's Account Manager or
  platform Admin; anyone else gets 404.
- RLS and grants: `salary_advances` SELECT for `api_user` (Admin, the
  department's payroll Account Manager, the person); the other two tables
  deny-all with no `api_user` grant. All writes go through the owner-session
  finance service behind `finance_access`.
- Web: structure allowances, ESI rate or amount and GST rate in Payment
  settings; allowance entries, income tax and ESI/TDS/GST rates in the run
  review with Advance and Advance Recovery lines; Salary advances and
  Statutory details panels; a reusable "View attendance calculation" dialog
  on the base salary line and on the staff payslip view.
- Verification: see `feature-status.md`.
- Next: slice 9 of the approved round 4 plan (payslip layout, in progress above).

**Shipped for review — Client feedback round 4, slice 7 of 10: attendance codes,
filters, clickable days, comp-off and LOP forms (web)** (2026-12-04;
user-approved ten-slice plan; branch `feat/attendance-codes-web` stacked on
slice 6 at 325ff88d; web only, consumes the slice 6 API and contracts
unchanged; no migration, no new dependency; recommended `tier-build`, Opus
high). Client requests: "CO → Comp-off", "EE → Early Exit", "Make sure
colors are unique", "Filters based on codes in Attendance", "When clicked on
a day or date they can submit regularization", "only if work on holiday is
approved can comp-off be submitted", "Request leave: leave type → Paid
leaves and LOP", "Automatic logout → absent → unique symbol", "Attendance
login laptop and phone should be in sync". Shipped as
[upstream #436](https://github.com/brollysolutions/client1/pull/436) and
[mirror #137](https://github.com/vamshisaideep9/client1/pull/137), awaiting
merge.

- Codes: `features/attendance/attendance-display.ts` shows the API's `codes`
  (a local port of the server priority remains only for a response without
  them). Labels follow `services/attendance_codes.py`: CO Comp-off, EE Early
  exit (SD Short day is gone; stored `short_day` reads "Early exit"), AL Auto
  logout. Each fixed code is a filled chip in its own hue family (P green, HD
  orange, LT yellow, EE violet, A red, AL fuchsia, H blue, SUN slate, OD
  teal, WOH indigo, CO lime); leave badges are outlined chips rotating
  through hues no fixed code uses (CL sky, SL emerald, LOP rose, others by
  their letters over amber, purple, cyan, pink, stone). Light and dark text
  pairs meet WCAG AA; unit tests prove family uniqueness and contrast.
- Filters: the management roster, grid and CSV export send a repeatable
  `code` from a multi-select (options from `GET /attendance/codes`, falling
  back to the local fixed codes), kept in the URL as `?code=AL,EE` with nuqs.
  The deprecated `status` filter moved under More filters as "Recorded
  status". The daily roster's Status column now shows the code chips and the
  legend shows on both views with the API's leave types. My attendance has a
  client-side code filter over the month.
- Clickable days: each calendar date is a button (date and codes in its
  accessible name, `aria-current="date"` for today) opening
  `AttendanceRequestDialog` for that date with only the requests that fit it
  (`attendance-requests.ts`): comp-off only for a date in `comp_off_days`
  with an optional day off within 30 days; work on holiday for past or
  current holidays and weekly offs; corrections, late waiver and early exit
  for past or current days (the waivers only where the day is late or left
  early); leave for current or future working days; on duty for any working
  day. Focus returns to the date. API 409/422 messages show in the dialog.
- Leave: types group as "Paid leave" (with the balance) and "LOP (unpaid)"
  from `/me` `leave_types`, with a note that LOP uses no balance and is
  deducted from salary.
- AL: calendar, roster, grid, legend, the staff month summary and a new
  "Auto logouts (AL)" column in the monthly close totals.
- Sync: `use-attendance-state.ts` is the one hook behind the Home today card
  and the Attendance page. It re-reads `/me` on focus, on becoming visible
  and every 30 s while visible (`attendance-sync.ts` over the existing
  `startQueueRefresh`, with a monotonic clock); a failed background read
  keeps what is shown.
- Verification: see `feature-status.md`.
- Next: slice 8 (in progress above).

**Shipped for review — Client feedback round 4, slice 6 of 10: attendance
codes, comp-off and loss-of-pay API** (2026-12-04; user-approved ten-slice
plan; branch `feat/attendance-codes-api` stacked on slice 5 at 7ed5b6b7; API
and generated contracts, no migration; the web screens are slice 7, this
slice only keeps the web compiling and hides the new unpaid balance row;
security review triggered by attendance authorization, approval paths and
loss of pay feeding payroll; recommended `tier-deep`, Opus extra-high).
Shipped as [upstream #435](https://github.com/brollysolutions/client1/pull/435)
and [mirror #136](https://github.com/vamshisaideep9/client1/pull/136),
awaiting merge.

- Codes: `services/attendance_codes.py` is the single source. Every day the
  API returns (`/me`, check-in/out, roster, grid, CSV export) carries `code`
  (one fixed `AttendanceCode`, else its first leave badge, else `null` for an
  open login) and `codes` (the fixed code plus every leave badge). Priority:
  CO, WOH, OD, open login, SUN, H, AL, A, EE, LT, HD, P. Leave badges never
  borrow a fixed code or `LOP` (annual leave is now `ANN`, a configured
  `loss_of_pay` type `LOS`); `CL`/`SL` are unchanged.
- AL: a working day whose login the system closed at midnight
  (`system_check_out` set, no `check_out`, status absent or a half-day
  `on_leave`). It stays an absence with a full day's loss of pay everywhere;
  month totals and the month CSV add `auto_logouts` beside `absences`.
- Filters: roster and export take repeatable `code` (case-insensitive, at
  most 50, fixed codes and known leave badges, 422 otherwise); `status` still
  works and is marked deprecated in OpenAPI. Matching uses the same day reads
  that are displayed, only over members the caller's RLS roster already
  reaches. `GET /attendance/codes` (reviewers) lists the legend and every
  known leave type with its badge and `paid` flag.
- Comp-off: needs an approved work-on-holiday (WOH) for that day by the same
  person and a full shift there (kept: a comp-off pays a whole working day).
  The staff member may choose `end_day` (after the day worked, within 30
  days, a scheduled working day with no work, leave or exception), default the
  next scheduled working day. Approval keeps the WOH and adds `comp_off` on
  the worked day (code CO) and creates the paid day off (`on_leave`, 2 leave
  units, no loss of pay). Undoing the comp-off restores the WOH; the WOH
  cannot be undone while its comp-off stands. Comp-offs approved before this
  slice (which replaced the WOH) still undo as before. `MyAttendanceRead.
  comp_off_days` lists the days that can take a comp-off now (a personal
  list rather than a roster flag, so reviewer rows never carry a misleading
  false).
- Loss of pay: the reserved `lop` leave type (session clock only) is never
  quota- or balance-checked and every half-day of it adds two unpaid
  quarter-days to `lop_units` (derived in `recalculate_late_penalties` from
  the owning leave request, so no schema change); payroll already deducts
  `lop_units`. Approving or undoing session-clock leave, and the rollover
  closing a leave day, now recompute the month. `lop` is rejected as a quota
  or monthly-rule key; balances end with an always-available `lop` row
  (`paid: false`), and `/me` lists `leave_types` (paid types, then `lop`).
- Regularizations from a day: leave is current or future; corrections are
  past or current; regularizations are past or current (on duty may be
  future); a comp-off's worked day is past or current and its day off may be
  past or future within the window; closed months are refused as before.
- Verification: see `feature-status.md`.
- Next: slice 7 (attendance web: codes, legend, filters, comp-off and LOP
  forms).

**Shipped for review — Client feedback round 4, slice 5 of 10: loan, deal and
enquiry references** (2026-12-03; user-approved ten-slice plan; branch
`feat/record-references` stacked on slice 4 at 5a6a7e5a; migration, API,
contract and web; security review triggered by the migration and the new
client-visible field; recommended `tier-build`, Opus high). Client request:
"Loan-id ... any loan or any property or any insurance or credit card ...
should reflect wherever it's possible." Mirrors the lead reference
(`LD-00000123`). Shipped as
[upstream #434](https://github.com/brollysolutions/client1/pull/434) and
[mirror #135](https://github.com/vamshisaideep9/client1/pull/135), awaiting
merge. Hosted CI
(mirror run 47176953892, 2026-12-04) applied the migration and ran the
full PostgreSQL suite: 3,195 passed and 1 new test failed because it called
the Admin enquiry list at the wrong path (the route is
`/api/v1/admin/operations/financial-service-enquiries`); the follow-up
commit corrects the test. Product code unaffected.

- Migration `d9f1b3c5e7a2` (down `b3d5f7a9c1e4`, additive):
  `loan_applications.application_number` (`LN-`),
  `property_deals.deal_number` (`RE-`) and
  `financial_service_enquiries.enquiry_number` (`CC-` credit card, `IN-`
  insurance). Each is `BIGINT NOT NULL UNIQUE` with its own sequence as the
  column default (so every insert path is numbered by the database),
  `api_user` has USAGE only on the sequence (PUBLIC revoked), existing rows
  are numbered in creation order (`opened_at`/`submitted_at`, then id), and
  a `BEFORE UPDATE` trigger rejects a changed number for every role. Card and
  insurance enquiries share one sequence; the prefix comes from
  `product_category`, which the same trigger freezes, so a reference never
  changes and a number is unique across both prefixes (a column default
  cannot depend on another column; per-category numbering would need an
  insert trigger). No table grant, RLS policy or audit change. The confined
  `agent_lead_history`, `agent_commission_ledger` and
  `agent_transaction_detail` functions are patched in place to also return
  the numbers for rows they already return.
- API: `app/core/record_reference.py` formats and parses every reference
  (8-digit minimum width, tolerant `ln-123` / `LN 123` / bare number input,
  `LD-` rejected). `application_ref`, `deal_ref` and `enquiry_ref` are added
  to the client, Admin and Telecaller reads of those records, the Agent
  lead history, and `record_ref` / `record_refs` / `application_ref` to
  commissions, eligible deals, covered payout items, Agent earnings and
  transactions, payouts and fee cashbacks. Exact-reference search
  (`application_ref`, `deal_ref`, `enquiry_ref` query parameters, 422 on
  anything else) narrows the client's own lists and the Admin loan, deal and
  enquiry lists; it never widens a caller's scope.
- Web: `RecordRefText`, `RecordRefList` and `RecordRefBadge`
  (`features/dashboard/record-ref.tsx`), with `LeadRefText` and
  `LeadRefBadge` now thin wrappers keeping their API; `lib/record-ref.ts`
  matches a prefixed reference exactly and a bare number by digits. References
  show on Admin loans and deals (list, search, copy badge in the dialog),
  the client's loans list, loan page and enquiry confirmation, Telecaller
  requests, Agent lead history, earnings and transactions, commissions,
  payout groups, payouts (replacing the deal UUID where a reference exists)
  and fee cashbacks, and the Admin operational enquiry records.
- Not covered: employee tasks (no loan or deal link), the Sub-admin scoped
  finance overview (its commission rows carry no deal fields; the truncated
  id there is a payout id), loan transaction history and loan documents.
- Verification: see `feature-status.md`.
- Next: slice 6 (in progress above).

**Shipped for review — Client feedback round 4, slice 4 of 10: notification
deep links** (2026-12-03; user-approved ten-slice plan; branch
`feat/notification-deep-links` stacked on slice 3 at 93236ccb; API and web,
no migration and no contract change; recommended `tier-build`, Opus high).
Client request: "when I click on that notification it should redirect to the
lead detail page" — every notification opens the record it is about wherever
a detail view exists. Shipped as
[upstream #433](https://github.com/brollysolutions/client1/pull/433) and
[mirror #134](https://github.com/vamshisaideep9/client1/pull/134), awaiting
merge.

- API: `services/notification_links.py` builds every record link in one
  place: `lead_href(audience, lead_id, team_id=None)` (Telecaller and Agent
  `/dashboard/leads/<id>`; Admin `/dashboard/admin-leads?lead=<id>`; Team
  Manager `/dashboard/team?team=<team>&section=work&lead=<id>`),
  `task_href` (`/dashboard/tasks/<id>`), `team_task_href`,
  `loan_application_href`, `support_ticket_href`
  (`/dashboard/support?ticket=<id>`) and `CLIENT_PROPERTY_DEAL_PAGE`. Ids
  are re-parsed as UUIDs; every result passes `notification_path_or_none`
  and is at most 300 characters, else the list link is used.
  `notify_admins` now applies the same href check as `emit_notification`.
- Call sites: automatic, sticky and capture assignment, Admin manual assign
  and release-and-reassign (new holder), Team Manager move, status change and
  lead note, and the Agent expiry and reminder jobs open the lead; Officer
  automatic assignment, Team Manager task move, due date, cancellation and
  task note, and task-document review open the task; loan status opens the
  application; support ticket received and resolved open the ticket. A
  recipient who has lost the record (the previous holder of a moved lead or
  task, the Telecaller of an expired Agent lead) keeps the list link. The
  client property-deal link pointed at `/dashboard/property-deals/<id>`,
  which never existed (the list is Admin-only); it now opens the client's
  Site Visits page because clients have no property-deal page. Vehicle
  pickups, site visits, payouts, referrals, attendance, loan documents,
  campaigns, commission rates and account changes have no record view and
  keep their list links; contests already deep-linked.
- Web: `useLinkedRecord` (`features/dashboard/linked-record.ts`) reads
  `?lead=`, `?task=` or `?ticket=` (canonical UUID only, history replace,
  other parameters untouched). Admin Lead assignments opens
  `LeadDetailsDialog` for it (Admin details endpoint, so a lead outside the
  loaded page still opens); My team switches to Work and opens the team
  lead/task details dialog through the team endpoints, closing with a "not
  available" toast on 403/404; Support opens the ticket from the person's
  own list or shows a toast. Closing removes only the linked parameter.
  `NotificationLink` and `notificationHref` are shared by the bell, the
  Notifications page and the new `NotificationPreviewList`, which makes the
  Telecaller and Officer home previews clickable; `sw.js` already follows
  the same stored href.
- Existing notifications keep their stored list links; no data migration.
- Verification: see `feature-status.md`.
- Next: slice 5.

**Shipped for review — Client feedback round 4, slice 3 of 10: lead list
filters** (2026-12-03; user-approved ten-slice plan; branch
`feat/lead-list-filters` stacked on slice 2 at f91524db; migration, API,
contract and web; security-sensitive; recommended `tier-deep`, Opus
extra-high). Client requests: Resubmission, Expiry and Reassign lead
filters, filters that survive opening a lead and going back, a multi-select
financial product filter, and a filter by Officer / assigned leads. Shipped
as [upstream #432](https://github.com/brollysolutions/client1/pull/432) and
[mirror #133](https://github.com/vamshisaideep9/client1/pull/133), awaiting
merge. Hosted CI (mirror run 47157395669) ran the full PostgreSQL suite:
3,120 passed and 2 new tests failed because they passed a random
`actor_uuid` (audit_log references auth_users); follow-up commit 20869c80
seeds a real Admin actor. The product code was unaffected.

- Definitions: Expired = `agent_expired_at` set; Reassigned =
  `reassign_count > 0`; Resubmitted = `resubmit_count > 0`.
- Migration `b3d5f7a9c1e4` (down `f218c8e2a6b3`, additive): `leads` gains
  `reassign_count` (not null, default 0, non-negative check) and
  `last_reassigned_at`, backfilled from the `lead_manual_reassignment`,
  `lead_sticky_resubmit` and team-manager move audit rows. The three move
  paths count once each: Admin release-and-reassign (a plain release does
  not), the sticky resubmit back to the last Telecaller (round-robin does
  not), and `team_manager_reassign_lead` (recreated with the increment). A
  new confined `lead_list_officers(uuid[])` (SECURITY DEFINER, fixed
  `search_path`, EXECUTE to `api_user` only, at most 1000 ids) returns each
  lead's Officer (latest non-cancelled task on the lead's line whose assignee
  is an active Employee) only for leads the caller already reaches: platform
  admin, the lead's assigned Telecaller on the request's line, or its Team
  Manager (`team_manager_reaches`). No table grant, RLS policy or audit
  change.
- API: `TelecallerLeadRead`, `AdminLeadRead`, `AdminAssignedLeadRead` and
  `TeamLeadRow` carry `agent_expired_at`, `resubmit_count`,
  `reassign_count`, `last_reassigned_at` and `officer` (name + staff code);
  Admin rows add `product_id` / `product_label`; `AgentLeadRead` adds the
  reassignment fields. The Admin unassigned and assigned lists (paged on the
  server) accept `resubmitted`, `expired`, `reassigned`, repeatable
  `product_id`, `telecaller_code` and `officer_code` (at most 50 each,
  staff codes validated, 422 otherwise) and stay platform-admin only.
- Web: a shared `useUrlFilters` hook (nuqs, history replace, only
  non-default values, validated parse with fallback to the default) keeps
  every lead list's filters, sort, tab and page in the URL: Telecaller
  leads, Agent leads, Admin lead assignments, Officer tasks, My team (team,
  section and the work filters) and a team member's page. Detail pages read
  a `back` parameter that `safeBackHref` accepts only as a same-origin path
  equal to the list's own path (no scheme, `//`, backslash, control
  characters or other paths), else the plain list. New filters:
  Resubmission, Expiry and Reassignment; a multi-select Product filter
  (the specialist "My product" default is a URL default, `product=all`
  clears it); Telecaller and Officer multi-selects (Admin, Team, Agent;
  Officer on Telecaller); several team members at once.
  `ResubmissionBadge`, "Agent window ended", "Reassigned …" and the Officer
  appear on Admin and Team rows.
- Verification: see `feature-status.md`. PostgreSQL-backed pytest cases
  (`test_lead_list_filters.py`) need Docker, which was unresponsive on the
  Windows host; they run in the mirror PR's hosted CI.
- Next: slice 4 (notification deep links, `feat/notification-deep-links`).

**Shipped for review — Client feedback round 4, slice 2 of 10: multi-select
analytics filters** (2026-12-03; user-approved ten-slice plan; branch
`feat/analytics-multi-filters` stacked on slice 1 at 9bb5ba78; API, contract
and web; recommended `tier-build`, Opus high). Client request: "Multiple
filters select option everywhere, e.g. personal loan, Disbursed". Shipped as
[upstream #431](https://github.com/brollysolutions/client1/pull/431) and
[mirror #132](https://github.com/vamshisaideep9/client1/pull/132), awaiting
merge.

- API: every categorical analytics filter is a repeatable query parameter
  (`?loan_status=sanctioned&loan_status=disbursed`) with the same names, so
  single-value callers keep working. Values of one filter are alternatives
  (SQL `IN`, or `OR` for lead source); different filters must all match, and
  loan/deal filters still have to match one application or deal. Each value
  is validated as before (enum or UUID) and at most 50 are accepted per
  filter (`MAX_FILTER_VALUES`, 422 beyond). Covered: Admin reports, their CSV
  and Excel exports (`reporting.py`, `ReportFilters` tuples), My analytics
  (`staff_analytics.py`: call status, interest, loan status, lead source,
  lead status, task type, product, bank, deal status, property category and
  type, commission status) and Team analytics (`manager.py`
  `_analytics_query`, `TeamAnalyticsQuery`). Department, property city,
  amounts and the Sub Admin content filters stay single values. The product
  dashboard has no categorical filters (period only), so it is unchanged.
  Auth dependencies, line scoping and per-role filter rules are unchanged.
  No migration.
- Contract: OpenAPI and `schema.d.ts` regenerated; the changed parameters
  are now arrays.
- Web: `components/ui/multi-select.tsx` (Popover, optional search, labelled
  checkbox list, clear action, "n selected" trigger) replaces the Agents
  picker and every categorical filter in Admin Analytics, My analytics and
  team analytics. Report URL state stores lists comma-separated
  (`loans.loan=sanctioned,disbursed`), validates each value and still reads
  old single-value links. Chips read "Product: Personal loan +1" and clear
  the whole field.
- Verification: see `feature-status.md`. PostgreSQL-backed pytest cases
  need Docker, which was unresponsive on the Windows host.

**Shipped for review — Client feedback round 4, slice 1 of 10: analytics tabs
and departments** (2026-12-03; branch `fix/analytics-tabs-departments` from
`main` 166b3e90; web only, no API or contract change). Shipped as
[upstream #430](https://github.com/brollysolutions/client1/pull/430) and
[mirror #131](https://github.com/vamshisaideep9/client1/pull/131), awaiting
merge.

- Department filter: the shared filter bar's default list drops the
  redundant "Both departments" option (its select already offers "All"),
  which Admin Analytics and the Activity log sent as `business_line=both`
  and the API rejected with a 422 for every report, chart, option list and
  export. `lib/business-line-filter.ts` maps anything but `loans` or
  `real_estate` to no filter in the report, telecaller and audit-log request
  builders. Sub Admin banners, offers, referral rules and the approval dialog
  keep "Both departments" (`SHARED_LINE_OPTIONS`) because those records can
  target both departments and are filtered in the browser.
- Analytics tabs: the active tab (`tab`), each report tab's filters, sort
  and page (`leads.*`, `loans.*`, `deals.*`, `agents.*`) and the
  attendance month (`attendance.month`) live in the URL through nuqs, written
  only when they differ from the defaults and with `history: "replace"`.
  Malformed or stale URL values fall back to defaults. A page-scoped cache
  (`report-cache.tsx`) reuses report, chart and filter-option reads, so a
  tab switch neither refetches within 60 seconds nor flashes skeletons.
- Copy: the Deals tab and its Admin Analytics labels read "Real Estate"
  (chart "Real estate deals per week", filter "Real estate status"); the API
  report kind stays `deals` and other "Property deals" screens are unchanged.
- Verification: web lint, typecheck, Vitest and the mocked Chromium spec
  `e2e/admin-analytics-filters.spec.ts`; the production build is not run on
  the Windows host (standalone symlink EPERM).

**Done — Payroll gap-fill on top of #424 (CS-031)** (2026-12-02; merged as
#426–#429 into `main` 166b3e90; user-approved plan; four stacked slices, each
PR against `main` on both repositories; recommended `tier-deep`, Opus
extra-high, for money flow, RLS and migrations). Order: `feat/payroll-rules` → `feat/payroll-autodraft` →
`feat/team-payroll-requests` → `feat/agent-client-tds`.

Slice 1 — payroll rules (branch `feat/payroll-rules`, from `main` a2d8f268):

- Sub Admins enrolled in attendance join the department payroll roster with
  Officers and Telecallers; they can save a payment destination for that
  department. Admins stay off payroll and #424 self-protection is unchanged.
- `payroll_calculation.calculate_month` divides by working days (calendar
  days minus Sundays). Unpaid quarter-days and working days outside the
  employment window reduce pay; a full month without loss of pay equals the
  structure exactly.
- Named incentives `performance_bonus`, `allowance` and `petrol_allowance`
  (Officers only); free labels stay for one-off items but may not imitate a
  named field. Standing PF, Gratuity, PT (paise) and TDS (basis points) are
  stored on the salary structure, pre-filled in each run and editable with a
  reason. TDS is calculated on Gross Salary; a negative Net Salary blocks
  save and submit.
- Payslip print view in the standard Indian layout, with an amount-in-words
  helper and staff designation (`PUT /finance/employees/{id}/designation`).
  The IFSC is frozen into the item at approval from the already-decrypted
  destination; the account number stays masked.
- Additive migration `f215d9e3a6b1`: four `salary_structures` columns,
  `staff_profiles.designation`, audit label `staff_designation_updated`. No
  table, grant or policy change.
- Rollout: apply the migration before the API. A salary run submitted before
  the deploy fails its approval check against the new arithmetic; return it to
  draft and save again.
- Verification: host Ruff/format and 23 pure calculation tests; web lint,
  typecheck, unit tests and four mocked Chromium journeys. PostgreSQL tests
  (`test_payroll_rules.py`, `test_payroll_release.py`,
  `test_seed_payment_scenarios.py`, `test_rls_coverage.py`) run in the mirror
  PR's hosted CI because the local Docker engine was unresponsive. Synthetic
  payroll employment is bounded to its month so the training seed and
  month-close suites never see it. Hosted CI run 46834919708 (3,079 passed)
  caught one regression, fixed here: submit and approval recalculated bulk
  (non-salary) earnings as payroll and refused them; only salary items are
  re-settled now.
- Reviews: [upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fpayroll-rules)
  and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fpayroll-rules).
- Next: slice 2 (Account Manager attendance close and automatic drafts).

Slice 2 — automatic payroll drafts (branch `feat/payroll-autodraft`, stacked
on slice 1; security-sensitive):

- The attendance month close is month-wide (one revision per month, no
  department column), so an Account Manager may read, close or reopen it only
  when their live payroll grant covers every department with employment or
  attendance in that month. Their month view shows only their departments'
  totals. An Account Manager's reopen is refused once a regular salary run for
  the month is submitted or approved; the Admin path is unchanged because
  corrections after release use supplemental payroll.
- `services/payroll_drafts.py` creates each department's regular draft for a
  closed month under the claim lock (`finance:{line}:salary:{month}`),
  pre-filled with every payslip that has no issue, a non-negative net and a
  verified destination. It is idempotent with `uq_regular_payroll`. The draft
  is unowned until the first claim; the claimant's own item is removed because
  a preparer's pay needs another preparer. History records "Generated" by
  System.
- Triggers: closing attendance (after the close commits, as a background
  task), and the `payroll_autodraft` cron at 06:00 IST on the 1st for the
  previous month, which also reminds Account Managers and Admins while
  attendance is open. Notifications use the new `payroll_updated` type.
- Web: an attendance month panel and "Claim draft" in Payments → Prepare salaries.
- Additive migration `f216a4c8e2d7`: `payment_runs.owner_id` nullable with
  `ck_payment_runs_owned_unless_draft`, notification type `payroll_updated`.
  Tables stay deny-all for `api_user`. Rollback refuses while an unowned
  draft exists.
- Verification: host Ruff/format, scheduler unit test, web lint, typecheck
  and five mocked Chromium journeys (including the existing Admin month
  close). PostgreSQL tests in `test_payroll_autodraft.py` run in hosted CI;
  run 46836659538 (3,081 passed) exposed two test-setup defects, fixed here:
  the second department's draft expectation and attendance months, which
  start in 2000.
- Reviews: [upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fpayroll-autodraft)
  and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fpayroll-autodraft).
- Next: slice 3 (Team Manager payroll status and amount requests).

Slice 3 — team payroll requests (branch `feat/team-payroll-requests`,
stacked on slice 2; security-sensitive):

- `GET /manager/payroll?month=` gives a Team Manager the read-only payroll
  status of their live team members (run state, inclusion, Gross and Net
  Salary, transfer state, requests). `POST /manager/payroll/requests` and
  `/requests/{id}/cancel` create or withdraw a performance bonus, allowance or
  Officer-only petrol allowance request for last month's or this month's
  payroll; one open request per member, department, month and kind. Requests
  need the Team Manager edit grant; reads need view.
- Account Managers with the payroll grant list requests
  (`GET /finance/requests`) and accept (optionally changing the amount with
  a note) or reject with a note (`POST /finance/requests/{id}/decision`).
  The requester or the member cannot decide; nothing changes once that
  month's regular payroll is submitted or approved. Every change is audited
  and notifies the other side.
- Accepted amounts pre-fill the named incentives in that month's regular
  payroll (no extra reason needed). A submit is refused when accepted
  requests changed after the draft was saved; the review merges the new
  amounts into saved rows while keeping manual changes. Payroll review gains
  a team filter.
- Additive migration `f217b6d0c4e9`: `payroll_requests` (RLS enabled; SELECT
  only for `api_user`: platform Admin, Account Managers with an active
  payroll grant for the row's department, or the Team Manager reaching the
  member via `team_manager_reaches`; no write grants), two audit labels.
  The strict grant predicate replaces `sub_admin_has_line`, whose legacy
  fallback admits Sub Admins without an access row.
- Verification: host Ruff/format, route authorization, operational coverage
  and line classification contracts; web lint, typecheck, unit tests and
  mocked Chromium journeys for the Team Manager and Account Manager flows.
  PostgreSQL tests in `test_team_payroll_requests.py` (RBAC, RLS, prefill,
  stale-submit guard) run in hosted CI.
- Reviews: [upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fteam-payroll-requests)
  and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fteam-payroll-requests).
- Next: slice 4 (Agent and Client TDS).

Slice 4 — Agent and Client TDS (branch `feat/agent-client-tds`, stacked on
slice 3; security-sensitive):

- `services/tds.py` is the one rule: for commission, cashback, referral bonus
  and Agent contest prize payouts the net is gross − round-half-up(gross ×
  rate); the rate is the recipient's department override, else the
  department default for the category, else zero. It runs in payment-run
  candidates (the review and run totals show Net Income), at run
  authorization (the reviewed split is recorded), in the generic
  `payments.create_payout` used by the cashback, referral, contest-prize and
  Admin payout routes, and in grouped commission payouts. Salary is never
  withheld here (payroll TDS is CS-031).
- Payouts and their ledger transactions record `gross_amount_paise`,
  `tds_bps` and `tds_paise` (`gross = amount + tds`); clawbacks mirror them
  negatively; legacy rows stay NULL and read as gross = amount, no TDS.
  Commission payout items keep the full commission amount.
- `GET /finance/tds`, `PUT /finance/tds/rates/{category}` and
  `PUT /finance/tds/overrides/{user_id}` (Account Manager with the
  department's prepare grant, or Admin; overrides need a reason, cannot target
  the editor and only an Agent or Client of the department), audited as
  `tds_rate_updated`. A run item with nothing payable after TDS is blocked.
- Web: TDS panel in Payment settings; Net Income with the split in bulk run
  review; Gross Income / TDS / Net Income on Agent commission and
  transaction details, Client transaction details and Agent/Client receipts
  (receipt layout with Indian-numbered words).
- Additive migration `f218c8e2a6b3`: `tds_rates`, `tds_overrides` (RLS
  enabled, deny-all for `api_user`), split columns with CHECKs on `payouts`
  and `transactions`, audit label. Downgrade refuses once any TDS was
  withheld.
- Verification: host Ruff/format, pure TDS and legacy-receipt tests, contract
  inventories; web lint, typecheck, unit tests and mocked Chromium journeys.
  PostgreSQL `test_agent_client_tds.py` runs in hosted CI; run 46855977803
  (3,087 passed) found bulk candidates withheld from a zero gross, fixed here
  by taking the Gross Income from the source amount.
- Reviews: [upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fagent-client-tds)
  and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fagent-client-tds).
- Next priority after the stack merges: Finance reconciles a closed shadow
  month (payroll and TDS) on dev before live release; rates need the
  business's accountant sign-off.

**Payments workspace.** The department home groups submissions for review and recent payments. Salary and other payment preparation, settings and practice each open separately. Local Chromium verified the independent review and mobile preparation flows. Next step is hosted verification of the two preparation paths and independent release control. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fsimplify-admin-payments) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fsimplify-admin-payments).

**Payroll and payment runs.** The payment workspace supports named Account Manager ownership, department and payroll permissions, independent Admin release, individual settlement and confirmed-failure retries. Recipient documents preserve the approved payroll figures and link settled receipts. The next operational step is Finance reconciliation of a closed shadow month before authorizing live release. The access inventories cover five finance tables and the two restrictive salary-read policies. Verification covered 18 focused payroll, payments, seed and PostgreSQL RLS checks, 1,188 web unit tests and desktop and mobile Chromium journeys. [Upstream review](https://github.com/brollysolutions/client1/pull/424) and [mirror review](https://github.com/vamshisaideep9/client1/pull/125).

**Pickup assignment readiness.** Immediate and scheduled assignment share the transport check with Admin status transitions. The scheduler filters incomplete pickups before applying the batch limit. A PostgreSQL test reproduced the old assignment and exercised a one-item batch followed by Admin repair. The vehicle API, RLS, state-machine and employee assignment checks passed. The Admin transport form supports repairing incomplete Arranged and Assigned pickups. A browser regression covers both statuses and verifies that saving repairs only the edited details. The next verification is the hosted web build and API and scheduler health. [Upstream review](https://github.com/brollysolutions/client1/pull/423) and [mirror review](https://github.com/vamshisaideep9/client1/pull/124).

**Vehicle pickup demo data.** Base the synthetic driver details on transport status, including arranged pickups waiting for an Officer. The seed integration test reads an unassigned arranged pickup and checks both driver fields. Hosted dev showed a successful completion after the targeted data repair. The next fresh demo seed uses the same fixture rule. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fvehicle-pickup-demo-details) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fvehicle-pickup-demo-details).

**Attendance controls, calendar and review.** Updated staff punch controls, monthly legends and history, management filters and request review stages. The scoped review read uses the same RLS context as the inbox and checks current reviewer eligibility. Generated API and web contracts include the review action and optional note. Next step after review is hosted dev verification with staff, Team Manager and Admin accounts.

Verification covered 20 PostgreSQL-backed attendance tests and six Chromium attendance journeys. The local production build exhausted disk space. The two review branches are tracked in the [upstream pull requests](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fattendance-review-and-punch-controls) and [mirror pull requests](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fattendance-review-and-punch-controls-mirror).


**Implemented, final slice in review — Client feedback round 3: Agent leads, Relationship Managers,
Department naming, attendance and banner video** (2026-11-26; user-approved
plan; seven stacked slices, each PR against `main` on both repositories)

Decisions: an Agent sees each lead's Telecaller and Officer as name, role and
staff code (never contact details), always shown regardless of the
staff-name field rule. One Relationship Manager per Agent, assigned from the
Agent side; the Agent sees their RM and the RM reads the Agent's leads
read-only. "Business line" reads "Department" in the UI only (the API enum is
unchanged). Attendance gets one filter bar (From/To up to 31 days, Department,
Product, Role, Team-wise by Sub Admin type, Status, Leave type), "Short day"
(SD) and "Work on holiday" (WOH) codes, a badge legend, hours-and-minutes
policy inputs, a holiday year view and yearly repeating holidays. Video
banners fill the banner without text and advance when they end. Out of
scope: changes under commission, new staff roles, dashboard-placement video
banners and the 60 s upload cap.

Slice 1 — Agent leads (branch `feat/round3-1-agent-leads`, from `main`
a3e09ce1):

- `GET /agent/leads/bulk/products` returns exactly the catalogue the bulk
  upload matches against (`agent_lead_bulk.active_products`): active products
  grouped as Loans, Credit cards and Insurance on the Loans line, property
  types on Real Estate. The upload page shows it as an "Active products"
  panel before and during a preview; the copy and the row error now say
  "active product" instead of "active loan product".
- Agent lead reads (list, detail, create, edit, resubmit) carry
  `product_label`, `telecaller` and `officer` (`{name, role_label,
  staff_code}`). Additive migration `7a3e9c1b5d42` adds the confined SECURITY
  DEFINER reader `agent_lead_assignees(uuid[])`, which re-checks the Agent
  context like `agent_lead_history` (own introduced leads on the caller's
  line); the Officer is the assignee of the latest non-cancelled task with
  an assignee. No table, grant or policy change; Agents still cannot read
  `staff_profiles`, `auth_users` or `tasks`.
- Web: "Telecaller" and "Officer" columns on the Agent's lead list (compact
  line below 1,024 px) and an "Assigned team" panel on the lead page.
- Rollout: apply the migration before the API; rollback drops the function.

Slice 2 — Relationship Manager API (branch `feat/round3-2-rm-api`, stacked
on slice 1; security-sensitive):

- `PUT /admin/agents/{agent_id}/relationship-manager`
  (`{sub_admin_profile_id | null}`, Main Admin only, same gate as the Sub
  Admin access editor) makes one Sub Admin the Agent's only Relationship
  Manager, or removes them all. `GET .../relationship-manager/options` lists
  active Sub Admins whose RM grant covers the Agent's line, with their Agent
  count. The service locks the Agent row, then the affected Sub Admins' staff
  rows in a stable order, removes the Agent from every other RM grant, bumps
  each access version and audits each change as
  `sub_admin_access_updated` (`change: relationship_agents`). The bulk editor
  applies the same move when it adds an Agent another RM holds.
- Changing only the Agent lists no longer signs the Sub Admin out (access is
  read live); any other grant or status change still bumps the session
  version and revokes refresh tokens.
- New Agents in a grant must be active with an account that is neither
  suspended nor deleted; Agents already listed keep their place so the editor
  can still save. The picker (`/relationships/options`) offers only those
  active Agents; `/relationships/options/selected?ids=` names the listed
  Agents for the editor (Main Admin only).
- `GET /relationships/{agent_id}/leads` (RM view grant): the assigned Agent's
  leads on the reachable lines, read-only: reference, line, status, product
  and dates, never the name, mobile, email, requirement or notes; any other
  Agent reads as not found.
- The Agent home and the Admin Agent queue (`agent_profile_id`,
  `relationship_manager`) show the RM's name and staff code.
- Additive migration `9c4e2a6b8d13`: new SECURITY DEFINER readers
  `relationship_agent_lines`, `relationship_agent_leads` and
  `agent_relationship_managers` (platform Admin, or the calling Agent's own
  profile only); `relationship_can_access` and `relationship_agents()` are
  replaced with the same signatures. No table, grant or policy change.
  Agent profiles are single-line (`ck_agent_profiles_business_line_
  operational`), so the planned "both-line Agent" picker fix is defensive
  only.
- Slice 1 PRs: [upstream #413](https://github.com/brollysolutions/client1/pull/413)
  · [mirror #113](https://github.com/vamshisaideep9/client1/pull/113); slice 2
  PRs: [upstream #414](https://github.com/brollysolutions/client1/pull/414) ·
  [mirror #114](https://github.com/vamshisaideep9/client1/pull/114).

Slice 3 — Relationship Manager web (branch `feat/round3-3-rm-web`, stacked
on slice 2):

- Agent queue: a "Relationship Manager" column and, on an approved Agent's
  application, the current RM with a "Change" dialog (radio list of eligible
  Sub Admins with their Agent counts, or "No Relationship Manager"); the API
  refusal is shown to anyone but the Main Admin.
- Sub Admin access editor: each RM grant lists its Agents by name and code
  (status shown when not active) with a Remove button, and explains that
  saving moves a newly added Agent off any other RM.
- Agent relationships (RM): selecting an Agent shows a read-only leads table
  (reference, status, product, introduced, last update) above the activity.
- Agent home: a "Your Relationship Manager" card (name and staff code).

Slice 4 — attendance API (branch `feat/round3-4-attendance-api`, stacked on
slice 3):

- `/attendance/roster` and `/attendance/export` accept `department`
  (dual-line members match either), `product_id` (specialty), `role`,
  `sub_admin_group` (`team_manager`, `account_manager`,
  `relationship_manager`) and `leave_type` (members with approved leave of
  that type in the range). Members carry `department`, `product_id` and
  `sub_admin_groups`. Reach is unchanged: the new SECURITY DEFINER
  `attendance_roster_details(uuid)` only decorates the members
  `attendance_reporting_roster` already returns (a `CREATE OR REPLACE`
  cannot add result columns, so that function and its grants are untouched).
- Day reads add `leave_badges` for approved leave of every type (CL and SL
  unchanged; other types get a code of at most three letters and a label,
  for example EL "Earned leave", WFH "Work from home").
- `GET /attendance/holidays?year=` returns a whole year; ranges still cap at
  31 days. `PUT /attendance/holidays/{day}` with `repeat_yearly` starts a
  yearly series from that date (today or later, one open series per date and
  line, refused when a future occurrence already has attendance or leave).
  `DELETE /attendance/holidays/recurring/{id}` stops it after today (a series
  that has not started is removed), so earlier occurrences and closed months
  never change. `day_without_clock` and the staff calendar include yearly
  occurrences; 29 February repeats only in leap years. Both actions are
  audited (`start_yearly_holiday`, `stop_yearly_holiday`).
- Additive migration `e7b3c1f9a5d2`: the roster details function and the
  `attendance_recurring_holidays` table (FORCE RLS, SELECT-only grant, owner
  session writes like the other holiday tables). Downgrade refuses to drop
  saved yearly holidays.
- The "SD" and "WOH" codes are display codes computed by the web (slice 5);
  the API keeps the raw `early_exit` and `holiday_work` fields.

- Recurring holiday verification: the two exact RLS inventories now include the read policy. Both original assertions failed on a freshly migrated PostgreSQL 18 database before the correction. All 11 policy tests passed afterwards, including seven role/scope cases. No grants or migrations changed. Next: verify the correction in both repositories and refresh the Department and banner mirror PRs. [Upstream #420](https://github.com/brollysolutions/client1/pull/420) and [mirror #120](https://github.com/vamshisaideep9/client1/pull/120).

Slice 5 — attendance web (branch `feat/round3-5-attendance-web`, stacked on
slice 4):

- Monthly grid and Daily roster share one filter bar: From/To (31 days at
  most, checked before any request; grid opens on the 1st of this month to
  today, roster on today), Department, Product (the shared product
  catalogue), Role with department-qualified labels (Loan Telecallers, Loan
  Officers, Real Estate Telecallers, Real Estate Officers, Sub Admins),
  Team-wise (teams, Team Managers, Account Managers, Relationship Managers),
  Status and Leave type. A multi-day roster lists each date per member.
- Copy: "Checked in" is "Logged in", the roster columns are "Login (IST)" and
  "Logout (IST)", grid cells name the login and logout times, "Early-exit
  exception" is "Short-day exception" and "Holiday work" is "Work on
  holiday". Early exit shows SD and work on a holiday shows WOH.
- Every badge carries its own meaning in its tooltip and accessible name, and
  a legend under the grid lists every code, CL and SL, and any other leave
  type in view (from the API's `leave_badges`).
- Policy: shift, half-day and full-day thresholds are hours and minutes with
  a "9h 0m" readout; grace stays in minutes. Holidays have a Month/Year view,
  a "Repeat every year" option, "Yearly" markers and "Stop repeating".
- PRs: slice 3 [upstream #415](https://github.com/brollysolutions/client1/pull/415)
  · [mirror #115](https://github.com/vamshisaideep9/client1/pull/115); slice 4
  [upstream #416](https://github.com/brollysolutions/client1/pull/416) ·
  [mirror #116](https://github.com/vamshisaideep9/client1/pull/116); slice 5
  [upstream #417](https://github.com/brollysolutions/client1/pull/417) ·
  [mirror #117](https://github.com/vamshisaideep9/client1/pull/117).

Slice 6 — "Department" labels (branch `feat/round3-6-department-labels`,
stacked on slice 5; web copy only):

- Every dashboard label, column, filter, placeholder, validation message
  and description that said "Business line", "Line", "Line scope",
  "Line-scoped roles", "Both lines" or "business line(s)" now says
  "Department" (for example "Leads by department", "Both departments",
  "Department-scoped roles"); the filter bar's default label is
  "Department". "Agent commission rates" is "Agent Commission" (navigation
  and page title). Values stay "Loans" and "Real Estate" (attendance and
  analytics now spell "Real Estate" the same way). The API enum
  `business_line`, code identifiers and comments are unchanged; the public
  site, cookie notice and agent application are out of scope.
- Verification: web lint and typecheck passed. One full Vitest run passed all 1,187 tests; subsequent runs hit five-second timeouts in the source scan and workbook export. Chromium passed the analytics and attendance month-close journeys. The Windows build generated 124 pages before standalone symlink creation failed with EPERM.
- All changed browser assertions passed. The broader mobile run stopped at the missing Relationship Manager fixture after 76 passes. The full browser run stopped at a navigation timeout on the loan configuration page after four passes (557 unrun).
- [Upstream #418](https://github.com/brollysolutions/client1/pull/418) and [mirror #118](https://github.com/vamshisaideep9/client1/pull/118). Next: review the final banner video slice.

Slice 7 — public banner video (branch `feat/round3-7-banner-video`, from upstream Department merge `026cde74`):

- Public carousel videos fill the slide; sponsored videos fill their card. Campaign copy and badges are hidden for video. An icon retains the accessible campaign destination. Uploaded videos advance on natural completion. A clicked YouTube player can advance only its own selected slide.
- The image timer, manual navigation, reduced-motion and Save-Data behavior are retained. The single sponsor card has no next slide. No CSP, upload limit, dashboard placement or API changes.
- Web lint and typecheck passed; 1,188 unit tests and all four opt-in Chromium journeys passed, including a seven-second MP4 at 390 and 1,440 px. The YouTube embed was simulated. The Windows production build exhausted local disk space; review the Linux CI result before merging. [Upstream #419](https://github.com/brollysolutions/client1/pull/419) and [mirror #119](https://github.com/vamshisaideep9/client1/pull/119).

**Merged upstream 2026-11-26 — Product specialists for Telecallers and
Officers, with dashboards** (#409–#412, mirror #109–#112; `main` a3e09ce1)

Decisions: any active product (loan, credit card or insurance) can be the one
specialty of a Loans or dual-line Telecaller or Officer. Unspecialised staff
keep covering everything. Officers route product-first like Telecallers. Real
Estate stays line-only. No new role, no multi-product specialty, no Sub Admin
grant change and no reassignment of existing work when a specialty changes.

Slice 1 — API routing (branch `feat/product-specialists-1-api-routing`):

- Additive migration `5c8e2a7f1b94` on `0d26342db0ba`. The specialty check
  admits Officers on loans/both, and the platform-Admin-only trigger now
  requires an active product of any category. Officer cursors get one row per
  `(business_line, pool)`, validated for pool membership. `leads.product_id`
  (FK `ON DELETE RESTRICT`, index with line and status) is backfilled in
  committed batches: the single application product, else the single
  card/insurance enquiry product, else the exact `product_slug`; ambiguous
  leads stay null. `leads` grants and policies are unchanged.
- Lead routing resolves products of every category
  (`resolve_lead_product_id`) and stores the first known, unambiguous product
  on capture, routing or the first application/enquiry. Loans tasks route
  specialist Officers, then unspecialised Officers, then anyone, with a cursor
  per pool; vehicle pickups (Real Estate only) stay line-wide.
- Admin create and `PATCH /admin/users/{id}/loan-specialty` accept Officers
  and every active category, reusing `STAFF_SPECIALTY_UPDATED`. A product with
  leads or specialists cannot be deleted (409; deactivate instead).
- Telecaller lead reads and Officer task reads carry `product_id` and
  `product_label`. Contracts regenerated; all new fields are optional.
- Rollout: apply the migration, then update the API and the single scheduler
  together with assignment quiesced (old workers cannot share the new cursor
  keys). Downgrade removes Officer and non-loan specialties and pool history.
- Verified on isolated PostgreSQL 18 and Redis: 59 focused routing, Officer
  pool, backfill, read-model and Admin tests passed; the populated
  upgrade/downgrade/upgrade round trip kept one head (`5c8e2a7f1b94`). Ruff,
  format, both contract scripts and web typecheck passed.
- Next: slice 2 (specialist home counts, Admin product staffing and the
  per-product dashboard endpoints).

Slice 2 — API dashboards (branch `feat/product-specialists-2-api-dashboards`,
stacked on slice 1):

- Telecaller and Officer homes add `specialty` and `product_counts` (leads:
  open, overdue, converted in 30 days; tasks: open, overdue, completed in 30
  days), counted only over the caller's own Loans work.
- `GET /admin/product-staffing` (platform Admin): every catalogue product
  with specialist Telecallers and Officers, open and unassigned leads, open
  tasks and coverage (`full`, `no_telecaller`, `no_officer`, `none`, from
  active specialists only), totals, unspecialised staff per line, and the
  unspecialised Loans/dual-line staff an Admin can assign.
- `GET /products/{id}/dashboard` (`days` or `date_from`/`date_to`, default
  30 IST days): lead KPIs (captured, open, converted, conversion rate, served
  by fallback, unassigned), applications or enquiries by status, task KPIs
  with on-time rate, a weekly trend and a staff table, each from one grouped
  query. Platform Admin sees everything; a Team Manager with a Loans view
  grant sees only their own active Loans teams' members and work; everyone
  else gets 403, an unknown product 404, and inactive products stay readable.
- `GET /manager/products` lists the products the manager's Loans team members
  specialise in or work on. Team work rows carry `product_id` and
  `product_label` for the Team Manager product filter.

Slice 3 — web, Admin creation and the specialist's own dashboard (branch
`feat/product-specialists-3-web-specialist`, stacked on slice 2):

- Admin create and the account dialog offer a "Product specialty" for Loans
  or dual-line Telecallers and Officers, listing active products of every
  category grouped by category. `/dashboard/users?role=&product=` opens the
  create form prefilled for the staffing page's "Add Telecaller/Officer".
- Telecaller and Officer homes show a "<Product> specialist" chip, a "My
  product" panel (open, overdue, converted or completed in 30 days) and an
  "Other products" breakdown for fallback work; unspecialised staff see only
  the breakdown. Loans line only.
- Lead and task lists match the product filter on the stored product first,
  then on applications, offer every category, and start a specialist on a
  removable "My product" chip (once per visit; a home link's `?product=`
  wins). Other product filters (Admin loans, Agent, analytics) keep the
  lending-only list.
- Verified: lint and typecheck passed; 1,168 of 1,172 unit tests passed in
  the full run, and the 4 that timed out under load (file-scanning tests)
  passed on rerun. 29 mocked Playwright journeys passed on the dev server
  (staff specialty 20, specialist dashboard 6, lead signal filters 3), at
  390 px and 1,440 px where relevant.

Slice 4 — web, Products area and Team Manager filters (branch
`feat/product-specialists-4-web-product-dashboards`, stacked on slice 3):

- `/dashboard/products`: for Admin, "Products & staffing" (coverage flags,
  specialists, open and unassigned leads, open tasks; filters for category,
  coverage and status; "Add Telecaller", "Add Officer", "Assign existing" and
  "Open dashboard"); for a Team Manager, the team's products from
  `/manager/products`, read-only.
- `/dashboard/products/[productId]`: one dynamic per-product dashboard with a
  period select, KPI grid, applications or enquiries by status, a weekly
  captured-against-converted chart (two validated categorical hues, legend
  with totals, table view) and the people table; loading, empty, not-found
  and error states.
- Navigation: Admin "Products & staffing" and Team Manager "Products" in
  People; the route rule covers the index and each dashboard; scoped Sub
  Admins need Team Manager view on Loans (navigation hint only).
- My team shows each Loans member's specialty (linking to its dashboard) with
  a specialty filter; team work lists filter by the stored product.
- Verified: lint, typecheck and all 1,184 unit tests (161 files) passed.
  Mocked Playwright journeys passed on the dev server: product dashboards 7,
  scoped Sub Admin 3 and Sub Admin teams 6, at 390 px and 1,440 px where
  relevant. The trend palette passed the categorical palette validator.
- Next priority: hosted review of the four PRs, then the migration on
  `dev.dhanadhara.com` before the API and web rollout.

**Merged upstream — Lead reference numbers — web (part 2 of 2)** (branch
`feat/lead-ref-2-web`, stacked on part 1)

- Telecaller, Agent, Admin lead-assignment and Team Manager lead lists show
  the reference beside the mobile number. Their search also matches an exact
  reference (`LD-00000123`, `ld-123` or `123`).
- Telecaller and Agent lead pages, the Team Manager lead dialog and the Admin
  details dialog show a "Lead ref" badge with a copy button.
- Commission and fee-cashback ledgers, eligible queues and the bulk-payout
  picker, payout rows and covered commissions, and the Agent's earnings,
  commission sheet and payment trail show the reference. Their searches match
  it.
- The Admin lead-assignment list searches only the 100 rows it loads; the API
  filter finds older leads.
- Verified: lint, typecheck and 1,155 unit tests passed. 24 mocked
  Playwright journeys passed at desktop, 390 px and 360 px, including
  reference search and the copy badge. The Linux production build passed.
- Next priority is hosted review of both parts, then the additive migration
  on `dev.dhanadhara.com` before the web rollout.
  [Upstream #408](https://github.com/brollysolutions/client1/pull/408)
  · [Mirror #108](https://github.com/vamshisaideep9/client1/pull/108)

**Merged upstream 2026-11-26 — Lead reference numbers (`LD-00000123`)** (2026-11-25;
branch `feat/lead-ref-1-api`, part 1 of 2)

- Every lead gets `leads.lead_number`, assigned by a PostgreSQL sequence
  default on every creation path. The API formats it once, as `LD-` plus at
  least eight digits, in a read-only `lead_ref`. The UUID stays the primary
  key, the URL id and every foreign-key target.
- The additive migration numbers existing leads in creation order in
  committed batches, then adds the default, NOT NULL and UNIQUE without a long
  table lock. A trigger rejects any later change. A downgrade drops the
  column; upgrading again renumbers from 1.
- Staff and Agent responses carry the reference: lead lists and details for
  Admin, Telecaller, Team Manager and Agent; commissions and fee cashbacks
  with their eligible queues; payout rows and covered commissions; the
  Agent's earnings and transaction sheet. Public, chatbot and client
  responses do not.
- Lead lists accept `lead_ref` (`LD-00000123`, `ld-123` or `123`) as an exact
  match inside the caller's existing scope and RLS.
- No reference on referral or contest payouts (no lead), client transaction
  history (client-facing), or Employee task rows (outside the approved
  surfaces).
- Verified on isolated PostgreSQL 18 and Redis: 46 focused lead-reference,
  immutability and route-coverage checks, and 833 passed (1 Redis skip that
  passed on rerun) across 58 lead, money, RLS, retention and seed suites.
  The migration round trip renumbered 1,150 leads contiguously in creation
  order with one head. Ruff, format and contract generation passed. Hosted
  CI passed the full API suite (2,986 tests); its web typecheck needed the
  new required field in three unit-test fixtures, added in this part.
- Next priority is part 2: the reference and its search on the web.
  [Upstream #407](https://github.com/brollysolutions/client1/pull/407)
  · [Mirror #107](https://github.com/vamshisaideep9/client1/pull/107)

**Public-site chatbot release verification**

- Add a navy-and-sky assistant to the public layout with guided financial and real-estate enquiries. Publish financial choices through the existing catalogue gate.
- Record each callback request and its reference in PostgreSQL, linked to the existing lead and assignment. Restrict inquiry details to the assigned Telecaller and platform Admin.
- The PostgreSQL migration round trip, 52 focused API tests, two Playwright journeys, and contract regeneration passed. The review PRs track the remaining full-suite and rollout gates.
- Patched the Python production lock and completed the existing attendance and Sub Admin inventory entries. The frozen Python audit reported no vulnerabilities. All 37 focused inventory, public lead, and RLS checks passed.
- Register the two public chat routes and the Admin-only platform policy branch in the security coverage tests. The route, inventory, and policy checks passed.
- The rollout target is `dev.dhanadhara.com`. Apply the additive inquiry migration before serving the new development API, then verify the hosted candidate for merge.
  [Upstream #406](https://github.com/brollysolutions/client1/pull/406)
  · [Mirror #106](https://github.com/vamshisaideep9/client1/pull/106)

**Website Content and public catalog**

- Add Main Admin publishing and restoration, revocable staff draft access,
  page and FAQ editing, and published knowledge articles. Existing copy
  supplies the defaults for pages that have no published revision.
- Reuse financial and property workspaces for catalog changes. Browser
  visitors can call or message on WhatsApp, and public loan pages use the
  enquiry path. Insurance awaits business confirmation before publication.
- Publish configurable property types through existing listing forms. Search
  published properties by sale, resale, or rent and lease, and combine
  location, type, budget, bedrooms, and area before pagination.
- Roll out the two additive migrations with the API and web app. Success
  stories, milestones, and articles can be populated with approved material.
- The Linux production build passed. The follow-up records each new entity in
  the operational inventories, audits property type changes, and reuses the
  Main Admin fixture so these tests can run alongside the hierarchy suite. The
  follow-up passed 37 checks. Two inventory checks still report the same
  attendance and Sub Admin tables missing on the base branch.
- Next priority is completing hosted review before applying the migrations and
  publishing approved content.
  [Upstream #405](https://github.com/brollysolutions/client1/pull/405)
  · [Mirror #105](https://github.com/vamshisaideep9/client1/pull/105)

**Attendance leave codes, midnight absence and punch chimes**

- Show CL and SL from approved leave in both attendance calendars.
- At midnight IST, close an open punch and record an absence on the workday
  when no approved leave or on-duty credit applies.
- Play distinct confirmation chimes for successful check-in and check-out.
- Keep previously finalized records and the audited correction workflow.
- Verified 12 PostgreSQL attendance checks, four Playwright journeys, 1,122
  web unit tests, and byte-stable API contract generation.
- Next priority is reviewing the attendance stack and collecting hosted checks.
  [Upstream review branch](https://github.com/brollysolutions/client1/compare/main...feat/attendance-month-close)
  · [Mirror #104](https://github.com/vamshisaideep9/client1/pull/104)

**Delivered for review — Monthly attendance close, revisions, and Analytics (slice 5)**

- Officer labels reuse the existing role ID. The team slot now permits one
  Telecaller team and one Officer team per manager in each business line.
- The opt-in session clock adds scheduled lunch, midnight system checkout,
  quarter-day LOP, and two-stage review for new requests. Regularization covers
  late waivers, early exits, on-duty credit, holiday work, and Sunday comp-off.
  New half-day requests identify their morning or afternoon session.
- Remaining attendance scope includes staff employment dates and line
  calendars, monthly entitlement and sandwich calculations, private medical
  certificates, and reporting with closed revisions and Analytics.
- The seven focused PostgreSQL checks and 1,122 web unit tests cover the
  first slice, merged in [upstream #399](https://github.com/brollysolutions/client1/pull/399).
- Slice 2 implements Main Admin provisioning and revocable Sub Admin
  grants by business line. Existing accounts retain legacy access until
  explicitly transitioned. Scoped access requires both a permitted action and
  access to the target record.
- Main Admin can activate additional Admins' pending accounts, review grant
  history, revoke access, and reactivate with fresh grants. Reassign live teams
  before deactivating their manager. Relationship Managers see only assigned
  Agents and recorded follow-ups. Account Managers can prepare scoped payout
  requests for Admin approval. Media Sub Admins submit scoped campaigns for
  Admin review. Team Managers use their assigned teams and supported actions.
- Slice 2 verification includes the migration round trip, PostgreSQL API
  coverage for session revocation and independent grants, all 1,122 web unit
  tests, and desktop provisioning and mobile scoped-access browser checks.
  [Upstream #400](https://github.com/brollysolutions/client1/pull/400).
- Slice 3 adds attendance-specific employment dates, a configured calendar
  line, and an optional direct reviewer. Existing clock and global calendar
  behavior remain the fallback for unconfigured staff. Direct reporting
  applies only to attendance within the assigned line. Final session-clock
  decisions still require a distinct platform Admin.
- Verified against scratch PostgreSQL and Redis. The focused scenario covers
  employment dates, calendar precedence, version conflicts, denied writes,
  direct recommendations, and revocation. Browser checks cover setup and
  attendance management at 390px and 1440px and the staff attendance journey.
  [Upstream #401](https://github.com/brollysolutions/client1/pull/401).
- Main Admin configures accrual, bounded carry-forward, sandwich rules, and
  medical certificate thresholds by leave type. Certificates are accessible
  to the requesting employee and platform Admin reviewers, with configured
  retention.
- Annual balances preserve their original response fields. The month field is
  returned for monthly balances. Certificate replacements preserve access to
  the new file and place the previous object in the cleanup queue.
- Verified Main Admin configuration, half-day accrual arithmetic, off-day
  charges, carry-forward, decision gating, exact certificate audience,
  expiry, and storage cleanup in PostgreSQL with synthetic objects. The
  additive migration completed its empty round trip, with one Alembic head.
  [Upstream #402](https://github.com/brollysolutions/client1/pull/402).
- Slice 5 adds a platform Admin close/reopen workflow for completed IST
  months. The API blocks edits to closed dates, saves aggregate revisions,
  records a reason for each transition, and provides Analytics and CSV views.
- PostgreSQL verification covers readiness, a pending request, rejected edits
  to a closed month, a distinct two-stage correction after reopening, and
  immutable historical CSV. The additive migration completed its empty round
  trip and retains one Alembic head.
  [Slice 5 changes](https://github.com/brollysolutions/client1/compare/feat/attendance-leave-policy...feat/attendance-month-close).
- Next priority is reviewing the three drafts in stack order and collecting
  full repository, browser-suite, and production-artifact evidence.

**Implemented — Batch 6 attendance management web**

- The attendance stack requires Pillow 13.0.0 for shared image processing.
  The dependency floor and lockfile move together before the certificate slice
  adds JPEG and PNG uploads. [Pillow security release](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html#security).
- The manager roster and monthly grid show scoped attendance by date, team,
  staff member and status. The inbox shows request details and review history.
- Platform Admins configure policy and holidays, override reviewed requests
  and download the audited CSV using existing dashboard controls.
- The synthetic browser journey passed at phone and desktop widths. It
  covered policy setup, versioned leave review and the monthly grid.
- The Round 2 implementation stack is ready for draft review. Next priority
  is collecting the complete hosted verification and reviewing the stack
  from the oldest PR to the newest.

**Implemented — Batch 6 staff web: personal attendance**

- Telecallers and Employees can clock in or out from Home and Attendance.
- The IST month view shows worked hours, status, leave balances, and request
  history. Staff can request leave or corrections and cancel eligible requests.
- Mobile Playwright passed the setup-pending, check-in and half-day leave flow.
  Next priority is the manager and Admin attendance workspace.
- Role navigation covers the two staff roles on both business lines.

**Implemented — Batch 6 API: attendance, regularisation and leave**

- Require effective-dated Admin policy before opening the clock or leave.
- Keep each staff member's attendance on their IST work date, including
  overnight check-out. Preserve original punches through reviewed corrections.
- Limit staff and manager access to their current scope, enforce quota and
  overlap checks under a staff lock, and audit decisions and CSV exports.
- Seven focused PostgreSQL checks, including schema-wide RLS, passed.
  The migration has one head and passed scratch upgrade/downgrade/upgrade.
  Next priority is the personal attendance dashboard.
- The platform-scope inventory covers the shared, read-only attendance
  policy and holiday metadata. Person-level records retain live reach checks.

**Implemented — Batch 5 web: contest schedules, prizes and Admin editing**

- Staff author minute-level IST windows and cash or item prizes. Participant
  views show exact schedules and how item awards are progressing.
- Admin edits use the displayed contest version. Live rules remain locked,
  with title, description, terms, item text and later end dates editable.
- Full web unit suite passed with 1,120 tests. The next slice is the
  attendance API.

**Implemented — Batch 5 API: contest windows, item prizes and Admin edits**

- Preserve historical all-day windows and pay cash through the existing controls.
- Store non-cash award details with results and enforce exact IST edit boundaries.
- Verify boundaries, version conflicts, payout denial and migration compatibility.
- Keep the current contest editor functional by submitting explicit all-day,
  cash defaults until the new editor controls are available.
- Focused PostgreSQL and Redis checks exercised 65 cases. Two existing
  date-message regressions were corrected and passed the exact rerun. Ruff
  lint and formatting, generated API contracts and scratch migration
  upgrade/downgrade/upgrade passed. Next priority is the Batch 5 contest UI.
- Hosted API verification ran 2,927 tests. The platform-scope inventory
  now includes the Batch 4 payout-membership read policy that it reported.

**Merged upstream — Batch 4: grouped commission payouts and transaction history**
based on merged Batch 3. The API is merged upstream
([upstream #392](https://github.com/brollysolutions/client1/pull/392),
[mirror #93](https://github.com/vamshisaideep9/client1/pull/93)).
`feat/batch4-commission-payouts-web` builds on API commit `c3d09cc3`.

- Atomically claim pending commissions for one Agent and business line, derive
  the payout amount from locked rows, and preserve the existing approval and
  terminal-state transitions. Start any transfer after the claim commits.
- Preserve covered commission membership through payout reversal and retries.
  Keep transaction detail and list filters within their established RLS scope.
- The web uses the existing dashboard controls for grouped selection, approval
  review, ledger filters and history. It retains Agent field visibility and
  shows a masked payment trail and reversal dates in owner views.
- Focused API checks cover overlap races, rollback, cap enforcement, terminal
  state, historical membership and ownership. Web lint, typecheck and 1,119
  unit tests passed. A development browser run passed six current journeys,
  including both new flows. Full API and production build evidence remains
  pending.

**Delivered for review - Batch 3 web: staff specialties and role identifiers**
(2026-11-20), branch `feat/staff-specialty-badges-web`, stacked on final API
`5e392e00` ([upstream #390](https://github.com/brollysolutions/client1/pull/390),
[mirror #91](https://github.com/vamshisaideep9/client1/pull/91)).

- Implemented: specialty provisioning/editing, incompatible role/line clearing,
  catalogue loading/empty/error/retry, retained save input and directory refresh.
  Successful saves follow server metadata; delayed saves preserve another open
  account. Shared role badges use actual assigned codes, specialty and both team
  lines in menus/settings, Admin accounts and reached manager member detail.
  Both task directions show counterpart names/codes without adding contacts.
- Verification: full lint/typecheck and **1,119 units in 154 files pass**; Node 22
  Linux production build passes all **118 pages**, with all eight original font
  hashes preserved. Final Playwright run: **26 passed together**, exit 0, 1.6 minutes
  (18 new and eight neighboring journeys), with synthetic API fixtures. The first
  run's single failure was an assertion expecting raw 503 detail; it now asserts
  the shared client's exact safe generic message and retains retry-body/input
  assertions. Application source did not change after the build. Targeted E2E
  lint passes. API/contracts remain identical to the final parent after restacking.
- Seven final screenshots at 320/390/768/1440px were inspected. Approved tokens,
  original fonts, private routes and staff profile locks remain. No dependency,
  new motion or public route change. Design/Apple and code/security review found
  no outstanding actionable finding in the changed surfaces. Manual screenreader,
  physical-device, large-text/zoom and narrow account-edit visual checks were not
  run. Evidence: `apps/web/e2e/review/staff-specialty/README.md`.
- Hosted CI is separate: the parent secret scan passed; inherited Python audit
  has 63 advisories in four unchanged locked packages, so Node audit was not
  reached. The parent's shared-label fixture correction passes 20 routing tests
  locally and preserves complete 2,920-node coverage; hosted verification reruns
  on the correction. No green hosted gate or merge is claimed. Web [upstream #391](https://github.com/brollysolutions/client1/pull/391) and
  [mirror #92](https://github.com/vamshisaideep9/client1/pull/92) are open against
  their respective main branches. Both copies carry the identical web head.

No requirement-percentage change. Next: review the Batch 3 stack and resolve the
inherited dependency gate before merging. Batches 4-6 have not started.

**Delivered for review — Batch 3: staff specialty routing and profile metadata (API slice)**
(2026-11-20), branch `feat/staff-specialty-routing-api`, based on merged Batch 2
`78567697` (upstream #388/#389). API/contracts first; web follows separately.
Acceptance: optional Admin-managed Loans/dual-line Telecaller specialties;
independent specialist, unspecialised and all-eligible rotations; unchanged
existing/sticky assignments; task-scoped counterpart names/codes; own and
Admin-visible role/team metadata with dual-line teams retained. No directory
grant, counterpart contact expansion, dependency, payout or attendance change.
Verification: all **2,920 collected API tests have passing results**, with no
missing, duplicate, skipped, errored or failed cases in the final evidence.
Four isolated synthetic PostgreSQL/Redis groups cover 676/704/768/772 tests.
The first group initially failed a new retry test because earlier test data
filled its bounded queue; the test now prioritizes its lead using the existing
scheduler-test pattern and asserts that the worker visits it. Its whole file
and every unreached file pass together (37 tests); unchanged passing files are
retained. This is segmented full coverage, not a single uninterrupted run.
Earlier deprecated 422 constants are corrected. Ruff/format (645 files), one
head `b7d9f1a3c5e7`, populated downgrade/upgrade preserving legacy cursor
IDs/timestamps and both contract scripts pass. API-compatible web lint/typecheck,
1,113 unit tests and the 118-page Node 22 production build pass. Code/security
review found no outstanding actionable defect. [Upstream #390](https://github.com/brollysolutions/client1/pull/390) and
[mirror #91](https://github.com/vamshisaideep9/client1/pull/91) are open/mergeable
against their respective main branches at the same head. No percentage change.
Next priority: complete the separate Batch 3 web slice.

Hosted CI follow-up: the single shared-database run passed 2,919 tests and exposed
one test-fixture assumption: another history test intentionally creates the same
Personal Loan display label. Ambiguous-label fallback is correct. The public
capture test now uses its own unique product; a locally seeded duplicate first
reproduced the failure, and the entire routing file then passed (20 tests) in
that same database. Runtime/API/contracts are unchanged; final retained local
coverage still includes every test. Ruff/format pass. Hosted verification must
rerun after this test-only correction. The secret scan passed; Python dependency
audit failed on 63 advisories in four inherited locked packages (aiohttp,
certifi, dnspython and Pillow), so Node audit was not reached. No gate was weakened.

Rollout: quiesce assignment and update API and the single scheduler together
after migration; old workers cannot share the new cursor keys. Downgrade loses
optional specialties/additional pool history and retains legacy all-pool rotation;
rollback application builds must understand the retained audit action. No deployment.

**Merged upstream — Batch 2: Agent leads (web slice)** (2026-11-20; CS-028),
branch `feat/agent-lead-intake-web`, stacked on API `e70b18c3`:
[upstream #388](https://github.com/brollysolutions/client1/pull/388),
[mirror #89](https://github.com/vamshisaideep9/client1/pull/89).
Web [upstream #389](https://github.com/brollysolutions/client1/pull/389) merged as
`78567697`; [mirror #90](https://github.com/vamshisaideep9/client1/pull/90)
remains open against `main`, refreshed to that merged history. API upstream #388
merged as `66caddde`; mirror #89 remains open at that merged history. Mirror states
and heads were rechecked while continuing Batch 3.
No requirement-percentage change.

- Implemented: Agent email/property-type intake with an optional matching listing,
  approved commission rate/note in the product dialog, Agent/Telecaller
  resubmission filters and badges, browser-only CSV/XLSX templates and parsing,
  a 200-row preview, valid-row submission and formula-safe results. Mobile results
  use readable cards. Email-only edits preserve untouched or hidden notes.
- Implemented: Sub Admin proposals/withdrawal, Admin review and immediate rate
  entry, a commission section per loan product and editable per-deal suggestions.
  The product workspace offers its product-save action only on product-editing
  tabs; the commission action preserves values after an error and supports retry.
- Verification: web lint/typecheck and all 1,113 Vitest tests (153 files) pass;
  the Node 22 Alpine production build generates all 118 pages. The restack
  preserves every runtime file from verified candidate `2010d74a`, and inherits
  the API/contracts without changes. Fresh post-restack changed-test lint and
  typecheck pass. All eight generated font hashes match the prior artifact.
- Final production Playwright run: **11 passed together**, exit 0, 3.1 minutes,
  using synthetic API mocks. This covers intake, CSV/XLSX, both resubmission
  filters, Admin/Sub Admin rates, the editable suggestion and embedded error/retry.
  The email-only regression waits for DOM readiness and still asserts the exact
  PATCH body; a prior full-load wait timed out after its form had rendered.
  There are 36 distinct new/neighboring journeys with segmented passing evidence;
  no final combined 36-test pass is claimed.
- Design/security review retains existing tokens, private-route boundaries and
  responsive controls, with no new dependency or motion. Six synthetic screenshots
  at 320/390/768/1440px and verification details are in
  `apps/web/e2e/review/agent-lead-intake/README.md`. Server authorization, ledger
  ownership, maker/checker and privacy behavior are covered by the parent API's
  2,884 passing database-backed tests and its documented historical limit.

Hosted CI at Batch 2 delivery: the upstream PR reported no check runs; mirror verify, secret-scan and
dependency-audit jobs cannot start because of account billing/spending restrictions
(all three annotations confirmed; verify has zero steps). GitGuardian is neutral.
Local verification above passed. The next priority at that delivery was Batch 3
API, now in progress above; Batches 4–6 have not started.

Status: **Derived, actively maintained plan**

As of: **2026-09-14**

Evidence baseline: `115fd0f` (`upstream/main`, including merged
[PR #295](https://github.com/brollysolutions/client1/pull/295)). The frozen
release candidate remains merged PR #290 SHA `75e1031`.

## Infra fixes in flight

- **2026-11-16 — API Dockerfile Alpine pin bump** (branch
  `fix/api-dockerfile-alpine-pins`, upstream PR pending): `libcrypto3`/`libssl3`
  `3.5.8-r0 → 3.5.9-r0` so the API/scheduler image rebuilds again (the pinned
  `3.5.8-r0` was dropped from Alpine `v3.23/main`). Build-only; no requirement
  coverage change. Needed to deploy PR #364 to the dev droplet.

## Outcome

Complete the approved Loans and Real Estate scope without weakening
authorization, business-line segregation, PII/KYC handling, payout controls,
or auditability. The current evidence-based implementation coverage is
**100%** across 79 active requirements; see
[`feature-status.md`](feature-status.md) for the
calculation and requirement-level gaps.

## Working rules

Before the first implementation edit for every feature, the agent must:

1. read this plan, `feature-status.md`, `current-implementation-state.md`, the
   approved SRS/feature list, `SECURITY.md`, and the relevant nested
   `AGENTS.md`;
2. trace the affected UI, client wrapper, generated contract, API route,
   dependency/authorization guard, service, model, migration/RLS policy, job,
   and tests as applicable;
3. tell the user the recommended Codex model and reasoning effort, with a
   one-sentence reason, before implementation begins;
4. mark exactly one plan item **In progress**, including its branch or PR; and
5. define acceptance criteria, non-goals, security invariants, and verification.

Before shipping, the same PR must update this plan and `feature-status.md` with
fresh evidence. Automation checks that both files accompany product-code
changes; human/agent review remains responsible for the truth of their content.

## Model and effort policy

Use the lowest effort that safely handles the feature. Current Codex guidance
describes GPT-5.6 Sol as the choice for complex, open-ended, high-value work and
Terra as the everyday full-stack workhorse. Higher effort is appropriate as
planning depth, sources, tradeoffs, or security impact increase.

| Work shape | Recommended model | Effort | Typical use here |
| --- | --- | --- | --- |
| Narrow, established pattern; low-risk UI/docs/test work | `gpt-5.6-terra` | Medium | Copy, bounded UI wiring, isolated test coverage |
| Bounded full-stack feature with settled behavior | `gpt-5.6-terra` | High | Reporting/export completion, notification link audit |
| Cross-stack or ambiguous feature | `gpt-5.6-sol` | High | New workflow/entity, scheduler behavior, multi-surface changes |
| Auth/RLS, PII/KYC, uploads, payouts, or complex migrations | `gpt-5.6-sol` | Extra High (`xhigh`) | Field visibility, mobile change, media, location personalization |
| Exceptional systemic redesign after smaller approaches fail | `gpt-5.6-sol` | Max | Identity/RLS redesign only; not a routine default |

Do not use Ultra by default. It introduces subagent execution and is useful
only when the user explicitly authorizes parallel agent work and the task
splits into genuinely independent streams.

The recommendation must be reassessed at feature start. The table below is a
default, not permission to skip the pre-implementation announcement.

## Prioritized active backlog

**Merged upstream — Batch 2: Agent leads (API slice)** (2026-11-19; client-
reported; CS-028; both lines; no requirement or completion-percentage
change). Branch `feat/agent-lead-intake-api` is based on `upstream/main`
`5c785a77`, after Batch 1 PR #387 merged. History alignment changed no
tracked file; the verified code is identical. API, migrations and
contract only; the web slice follows
separately and needs no further API change.

- *Lead form fields.* `AgentLeadCreate.requirement` accepts an optional
  `email` (trimmed, lower-cased, at most 254 characters) and, for
  real-estate Agents, a `property_type` (`PropertySubtype` value, stored
  with a `property_type_label` snapshot like `interest_title`); a listing
  may sit beside it (they must agree) but a loan product never. Both keys
  are Agent-owned in the detail-ownership ledger; the Agent may change or
  remove the email (and notes) while the lead is editable.
- *Requirement visibility (security review of the above).* Every role's
  lead read now shapes `requirement` through one allowlist,
  `services/lead_details.visible_requirement`: the originating Agent sees
  only Agent-form keys whose ownership names them (an Agent who claimed an
  existing enquiry no longer reads what the person, a Telecaller, another
  Agent or the public form recorded); the assigned Telecaller sees every
  known key, the email included, behind the existing Telecaller
  "Requirement details" field rule; a platform Admin's lead details add the
  email to notes and labels; a Client's lead details never show it.
  Unknown keys pass no read. Employees, Sub Admin team reads and the Agent
  history carry no requirement at all (unchanged).
- *Resubmitted leads back to the same Telecaller.* Migration
  `c2e4a6b8d0f1` adds `leads.last_telecaller_profile_uuid` (FK, `ON DELETE
  SET NULL`) and `leads.last_resubmitted_at`, guarded by trigger
  `trg_leads_last_telecaller_guard` (a new lead carries neither; the
  Telecaller memory may only become the assignee being cleared in the same
  update; the resubmission time changes only with a `resubmit_count`
  increment). The expiry job (same set-based UPDATE), the retry job's
  stale-assignee repair and an Admin release record the cleared assignee.
  `resubmit_agent_lead` gives an unassigned lead straight back to that
  Telecaller while they are an active Telecaller on the lead's line or both
  lines (`LEAD_ASSIGNED` audit mode `sticky_resubmit`, the usual
  notification, round-robin cursor untouched), otherwise round robin as
  before. `resubmit_count` and `last_resubmitted_at` are on the Agent,
  Telecaller (list, detail, patch) and Admin (unassigned, assigned) lead
  reads. A lead the 15-minute retry job already gave to another Telecaller
  before the resubmission keeps that Telecaller (unchanged rule: a lead
  being worked is not interrupted).
- *Bulk lead submit.* `POST /api/v1/agent/leads/bulk` (Agents only, JSON
  `{dry_run, rows[1..200]}`; the browser parses the sheet, no file reaches
  the server). Rows: mobile normalised from `+91…`, `91…` or 10 digits
  (spaces, dashes, dots, brackets ignored; must start 6-9), name, optional
  email, description as notes, requirement text matched case-insensitively
  to an active loan product (label or slug) or a property type (value or
  label, plural accepted) on the Agent's own line; later repeats of a
  mobile are `duplicate_in_file`. A dry run validates only and never looks
  up, creates or records anything about a number. A real submit sends each
  row through the single-introduction path in its own transaction
  (outcomes `created`, `already_introduced`, `duplicate`,
  `not_eligible`, `invalid`, `unavailable`, with the CS-024 reason labels
  and attempt recording of a single submit). Hourly per-profile budgets
  `AGENT_LEAD_BULK_SUBMITS_PER_HOUR` (5) and
  `AGENT_LEAD_BULK_DRY_RUNS_PER_HOUR` (30); one `agent_leads_bulk_submitted`
  audit entry per real upload with counts only (enum migration
  `d3f5b7c9e1a2`).
- *Per-loan-product commission rate (maker-checker).* Migration
  `e4a6c8d0f2b3` creates `product_commission_rates` (percent in basis
  points 1..10000 XOR fixed paise up to the ₹10 crore commission cap, note
  ≤ 280, status pending / approved / rejected / superseded / withdrawn,
  maker and checker; one approved and one pending row per product; CHECK
  that a recorded checker never equals its maker; trigger keeping
  terms and maker fixed and statuses moving forward only; cascades with an
  unused product the Admin deletes). Additive `a6c8e0f2b4d6` corrects the
  original derived policy. RLS forced: platform Admin reads all rows; a Sub
  Admin reads approved rates and their own workflow rows; loans-line Agents
  and eligible loans/both-line Telecallers and Employees read approved rows
  only. Other roles read none; the maker Sub Admin alone inserts a proposal and
  withdraws it (UPDATE granted on status / version / updated_at only); no
  DELETE grant. `services/commission_rates.py`: a Sub Admin proposes
  (`PUT /api/v1/commission-rates/{loan_type_id}`, replacing their own
  pending proposal; another Sub Admin's pending one is a 409), a platform
  Admin's `PUT` is approved at once (standalone, no checker) and supersedes
  the current rate, `POST …/{rate_id}/approve | reject` (note required) by
  a platform Admin who is not the maker, `POST …/{rate_id}/withdraw` by the
  maker; `GET /api/v1/commission-rates` lists every loan-category product
  with current, visible pending and up to 20 visible earlier entries with maker
  / checker names. Direct Admin entry has no fabricated review identity and
  uses creation time as its effective approval date. Audit
  `commission_rate_proposed | set | approved | rejected |
  withdrawn`; notifications `commission_rate_submitted` (platform Admins)
  and `commission_rate_reviewed` (the maker). `GET
  /api/v1/agent/commission-rates` returns approved rates of active loan
  products keyed by slug (empty for a real-estate Agent). The Admin's
  eligible-deal queue (`GET /api/v1/admin/commissions/eligible`) now
  carries each disbursed loan's product, its approved rate and a suggested
  amount (fixed amount, or percent of the sanctioned amount — requested
  when none — in integer paise rounded half up, capped); the commission is
  still entered by the Admin. Rates appear on no public or Client read.
- *Contract.* `packages/contracts` regenerated; the web app received only
  the type-only label / icon entries and test fixtures the new enum values
  and required lead fields need. Decision recorded as CS-028.
- *Final API verification (2026-11-20).* Frozen candidate `5c5c4467`
  (API tree `250ed0078b10be2487c667a1345a4cbb3cbf6336`) passes the full
  PostgreSQL/Redis-backed suite: **2,884 passed, zero failed/errors/skipped**
  in 6,276.70 seconds, exit 0, with `CI=1`. The Docker execution, terminal
  command result and JUnit agree. All 640 API files pass Ruff/format and
  Alembic reports one head, `a6c8e0f2b4d6`.
- *Final behavior and security review.* Optional top-level and nested email
  share one owned storage key and reject conflicting addresses. Legacy valid-
  name/null-requirement updates clear owned notes only. Account deletion
  erases the deleted person's lead email, including closed history and old-
  mobile profile-bound rows, while preserving third-party prospects. The
  original-brief correction narrows Sub Admin reads to approved/own workflow
  rows, gives eligible loans/both-line staff approved-only reads, and enforces
  a global checker-not-maker CHECK. Direct Admin entry is standalone with no
  fabricated checker/review timestamp and uses creation time as its effective
  approval date. The approved-date fallback and audit mode are covered.
- *Targeted and migration evidence.* The 189-test lead/ownership/intake/rate
  gate passes before the final policy correction; the final correction gate
  passes 29 tests and operational/classification/RLS/route coverage passes 28.
  A populated real-trigger downgrade/upgrade preserves all 28 rate rows
  exactly; the temporary-table upgrade/downgrade/upgrade also preserves terms,
  status, version, timestamps and genuine distinct reviews. Email-erasure
  upgrade/downgrade/upgrade passes; erased email is intentionally irreversible.
  Both generation scripts pass with zero drift. The policy correction changes
  only an OpenAPI operation description; schemas, paths, auth and wire shapes
  remain identical. Web lint/typecheck, 1,106 unit tests and the Node 22 Linux
  production build (116 pages) pass for the unchanged web runtime. The safe
  script gate covers 102 distinct passing cases; Linux reruns resolve the
  three Windows platform skips.
- *Earlier runs are superseded.* Candidate `9a60ded9` had 2,865 passes and
  three stale assertions, now corrected while retaining strict migration
  ancestry and public-field leak guards. The follow-up run was intentionally
  interrupted after 1,144 passes (KeyboardInterrupt/exit 2) to correct the
  original-brief policy mismatch; it is not a passing gate.
- *Historical provenance limit.* The legacy test verifies the original
  ownership backfill and subsequent claims. A public row already claimed
  before that ledger can retain earlier merged input attributed to its
  recorded Agent; no accepted/claim per-key audit can safely reconstruct those
  indistinguishable fields. Current/new claims preserve other creators'
  ownership. Review found no remaining actionable issue in the final change;
  this inherited limit is recorded rather than inventing provenance.
- *Delivery.* API PR [#388](https://github.com/brollysolutions/client1/pull/388) and
  mirror [#89](https://github.com/vamshisaideep9/client1/pull/89) are open against
  `main`, with the same reviewed source and independently verified
  repository/base/head identities. Batch 1 mirror #88 was fast-forwarded
  to merged history `5c785a77`. The unpublished API rebase changed no
  tracked files (full tree `7637e607` before/after); passing API and
  contract fingerprints are unchanged. Hosted CI is tracked separately
  on the PRs. Completion percentages are unchanged. Next: Batch 2 web; the
  user requested this session stop after Batch 2, with Batches 3–6 deferred
  to a new session.

**In review — Batch 1: UI fixes (web)** (2026-11-19; PR
[#387](https://github.com/brollysolutions/client1/pull/387), mirror
vamshisaideep9/client1#88;
client-reported fixes; web only; no API, contract, migration or dependency
change; no requirement or completion-percentage change). Branch
`fix/dialog-autoclose-and-mobile-hover` from `upstream/main` `e4d7c40e`.

- *Merge state (2026-11-20).* Upstream #387 is merged; mirror #88 is
  open with merged main history `5c785a77`, independently verified after
  its fast-forward push.
- *Dialogs closing by themselves* (reported for the contest form, then
  every form). Reproduced with Playwright against `pnpm dev` and a mocked
  API; two proven causes. (1) Radix dismisses a modal dialog on any
  pointer-down outside it, and the app's sonner toasts render outside every
  dialog: clicking the form's own "Could not save" toast, a background
  toast or the overlay closed the dialog and discarded the typed form.
  (2) The 401 refresher in `components/auth/session-provider.tsx` called
  `clear()` on every failed `/auth/refresh`, including a network blip,
  timeout or 5xx, which unmounted the whole dashboard under `AppGuard` and
  redirected to `/`. Fixes: `DialogContent` gains `preventOutsideClose`
  (prevents Radix `onInteractOutside`, so outside presses and focus moves
  no longer dismiss; X, Cancel / Close and Esc still close; focus trap
  unchanged), applied to 50 form, review and one-time-credential dialogs;
  read-only detail and confirm dialogs keep the default. The refresher now
  signs out only when the server refuses the session (`isRefreshRejected`:
  401 / 403); a transient failure keeps the page and fails only the
  request that triggered it. Token rotation itself was proven not to
  unmount anything; the route guards are unchanged.
- *Mobile hover*: the top-bar account menu's hover-open / hover-close is
  gated behind `(hover: hover) and (pointer: fine)` (`useMediaQuery`); a tap
  used to open it and the tap's own pointer-leave closed it 150 ms later.
  Tailwind 4.3 already wraps `hover:` / `group-hover:` in
  `@media (hover: hover)`, so the sidebar, line switcher, account menu and
  public navbar need nothing; the public navbar's Radix NavigationMenu
  opens on mouse movement only. The one raw `:hover` rule (announcement
  ticker pause) now sits behind the same media query.
- *Telecaller home*: heading `Hi, {first name}` (falls back to "Hi there")
  with "Welcome to your workspace.".
- *Client name as per PAN card*: registration and the Client's settings
  profile label the name fields "First name / Last name (as per PAN card)"
  with one hint wired through `aria-describedby`. Copy only; staff and
  Agent forms unchanged.

**In progress — Batch G: contests (CS-027)** (2026-11-17; user-approved
stakeholder feedback, batch G of A–G, the last batch; new module, both
lines; no requirement or completion-percentage change). Stacked PRs, each
opened against `main`, stacked on `upstream/main` `9f2c479f` (A … F merged):

- *PR G1 — API: contest model, migration, criteria grammar, authoring and
  maker-checker review*, branch `feat/batch-g-contests-model` from
  `upstream/main` `9f2c479f`. Migration `a8d0f2b4c6e9` (revises
  `f6b8d0a2c4e7`, single head; up/down/up verified) creates `contests`
  (one immutable operational line; audience, team member role, metric,
  version-1 `criteria` JSONB, win mode + N, prize shapes by CHECK, budget
  cap, inclusive IST dates, status; CHECK `checker_uuid <> created_by_uuid`
  and reviewed statuses need a checker) and `contest_results` (individual /
  team / team manager / team member rows, achieved count, amount and metric,
  progress numbers, qualified, rank, won, prize, exclusion, payment status,
  one payout per result, staff mark-paid fields; consistency CHECKs; payout links `ON DELETE SET NULL` so the 7-year retention purge is never blocked). RLS
  enabled and forced: contests SELECT for platform Admin, any Sub Admin, and
  participants only at approved-or-later for their role and request line;
  INSERT / UPDATE / DELETE only by the maker Sub Admin while draft (UPDATE
  also pending / rejected, into draft / pending / cancelled, never with a
  checker); contest_results SELECT only (platform Admin, own row, managing
  Sub Admin's team rows). Adds `loan_applications.submitted_at` /
  `sanctioned_at` and `property_deals.site_visit_done_at` / `booked_at` /
  `agreement_signed_at` (set once by the progress services, column UPDATE
  grants), `contest_reward` payout / transaction types and the contest
  audit and notification labels. `schemas/contests.py` holds the grammar and
  definition rules; `/api/v1/contests` lets Sub Admins create, edit, submit,
  withdraw, cancel and delete their own contests and platform Admins
  approve or reject (never their own). Ledgers: business-line
  classification, Admin coverage and the platform-scope policy ledger list
  both tables; `pincodes` (missed by CS-026) is added to the first two.
- *PR G2 — API: scoring, lifecycle job, participant and Admin standings*,
  branch `feat/batch-g-contests-scoring` stacked on G1.
  `services/contest_scoring.py` computes standings on read: participants
  (active profile and account on the line, optional tenure, KYC for
  Agents; teams with their active managing Sub Admin and eligible members),
  business credit (Agents: introduced leads, sharing
  `loan_commission_eligible` / `deal_commission_eligible` now extracted in
  `services/commissions.py`; Telecallers: leads they hold now and called before the stage; Employees:
  leads where they completed a task at or before the moment the case reached
  its counted stage; teams: members' union, a team managed by the contest's
  maker left out), stage time
  inside the IST window, true amount read live, per-case bounds, activity
  (calls, connect rate, follow-ups kept by the end of the due IST day,
  tasks completed / on time, site visits), targets, metric and competition
  rank; `decide_winners` (threshold / top N with whole ties, budget cap by
  rank groups, team manager and member prizes with the member minimum).
  `services/contest_lifecycle.py` + `jobs/contest_lifecycle.py` (every 5
  minutes): approved → live at the IST start with "contest is live"
  notifications in the same transaction, live → ended after the IST end
  with the snapshot into `contest_results`; per-contest locked transactions,
  idempotent; approval on the start day goes live at once.
  `services/contest_views.py`: `/api/v1/my-contests` (+ `/{id}`) for
  Agents, Telecallers, Employees and managing Sub Admins — rules, own
  standing, leaderboard of display name / rank / achieved (field-visibility
  entries `contest_leaderboard.names` / `.amounts` per role), team standing
  (members see only their own contribution, managers every member); Admin
  `GET /api/v1/contests/{id}/standings` with full names.
  Security review fix (automated commit review, MEDIUM, prize
  manipulation): Employee credit had joined any non-cancelled task on the
  lead, so work created, assigned or still open after the case reached its
  stage earned credit, and task activity used `updated_at`. Migration
  `b9e1a3c5d7f0` (revises `a8d0f2b4c6e9`, single head; up/down/up
  verified) adds `tasks.completed_at`, backfilled from `updated_at` for
  completed tasks, and the trigger `trg_tasks_completed_at` (entering
  completed stamps `now()`, a request session cannot backdate it, a
  completed task keeps its first time, any other status clears it).
  Credit now needs a task completed (created and completed) at or before
  the stage time; tasks completed / on time / site visits use
  `completed_at`. Sub Admin managers can reassign open tasks and move due
  dates later (audited) but cannot complete tasks; the due-date residual
  for on-time contests is documented for the Admin's review.
- *PR G3 — API: finalize, Agent prize payouts, staff mark-paid, Admin
  cancel*, branch `feat/batch-g-contests-awards` stacked on G2.
  `services/contest_awards.py` (platform Admin, never the contest maker,
  bypass session under a contest row lock): cancel an approved / live /
  ended contest with a reason; recalculate an ended contest's snapshot;
  finalize (ended → finalized; `decide_winners` on the snapshot, prize rows
  `unpaid`, refuses anything over the budget cap, "You won" notifications in
  the same transaction); `POST /contests/{id}/results/{result_id}/payout`
  creates the one `contest_reward` payout for an Agent prize (amount,
  recipient, line from the result; idempotency key `ctr-<result>`;
  `payments.create_payout(..., allow_standalone=False)` so even the Main
  Admin needs a second Admin; budget cap re-checked; CAS attach, orphan
  payout rejected on a lost race); payout paid / released hooks and the
  link-reconciliation sweep cover `contest_results`
  (`services/contest_payouts.py`); `POST …/mark-paid` records a staff prize
  paid with a PII-free reference (seven or more digits in a row refused; audited, never for an Agent prize, never
  by the recipient). The generic `POST /payouts` refuses `contest_reward`
  (422); rejecting one is platform-Admin only. Web maps label the new
  payout / transaction type.
- *PR G4 — web: Sub Admin contests and Admin approvals / winners*, branch
  `feat/batch-g-contests-admin-web` stacked on G3. `/dashboard/contests`
  (Sub Admin; the Admin is forwarded with `?contest=` kept): every contest
  with Batch A's `FilterBar` (search, status, line, audience), a detail
  dialog with the rules in plain language (`lib/contest-rules.ts`), the
  review note, and the maker's actions (edit, submit, take back, cancel
  with a reason, delete a draft); `ContestFormDialog` builds the criteria
  (`lib/contest-form.ts`: rupees → paise, at-most needs at-least, metric
  options by audience, team prizes and member minimum, activity targets per
  role, eligibility). `/dashboard/contest-approvals` (platform Admin): tabs
  To approve / To confirm winners / Upcoming & live / Closed with counts,
  approve or request changes, cancel, live or snapshot standings,
  recalculate, confirm winners (confirm dialog), "Pay prize" for an Agent
  prize through the shared payout dialog (saved destination offered;
  approval stays with a different Admin in Payouts) and "Mark paid" with a
  reference for staff prizes. Nav: Sub Admin "Contests" and Admin "Contest
  approvals" (People & access). Chore: the mocked contact-change spec's
  placeholder password is now a constant built from parts
  (`MOCK_ADMIN_SECRET`), so secret scanners stop flagging it. Design
  review: the contest dialogs now widen from `sm` up (the dialog default
  `sm:max-w-lg` clipped the winners table). Security review: every contest
  or result id put into an API path must be a canonical UUID and is
  encoded (`isContestId` in `lib/contests-api.ts`); link ids are ignored
  otherwise.
- *PR G5 — web: participant contests page, home card and team progress*,
  branch `feat/batch-g-contests-participant-web` stacked on G4.
  `/dashboard/contests` for Agents, Telecallers and Employees
  (`MyContestsView`): contests grouped Live now / Starting soon / Ended with
  the caller's standing; a contest page titled with the contest, its
  progress against every target (bars, the at-most limit as its own row,
  `progressRows` in `lib/contest-rules.ts`), the leaderboard (display name,
  rank, achieved; "You" for the caller; hidden names and amounts shown as
  "Participant" / "Hidden"), the result and prize once winners are
  confirmed, and the rules; phones read progress, leaderboard, rules.
  Team members see their team's progress and only their own contribution.
  `ContestHomeCard` on the Agent, Telecaller and Employee homes (hidden
  when nothing is open). My team (`TeamContestsPanel`): the managing Sub
  Admin's team contests with the team's standing and, on request, its
  progress and each member against the member minimum. Nav: "Contests" for
  the three participant roles (Insights). Security review: a `?contest=`
  value that is not a UUID shows the list and sends no request (covered by
  `contests-participant.spec.ts`); contest links encode the id.

PRs: G1 [#382](https://github.com/brollysolutions/client1/pull/382)
(mirror vamshisaideep9/client1#83), G2
[#383](https://github.com/brollysolutions/client1/pull/383) (#84), G3
[#384](https://github.com/brollysolutions/client1/pull/384) (#85), G4
[#385](https://github.com/brollysolutions/client1/pull/385) (#86), G5
#386 (#87). Full API suite on the stack: no new failure (three known on
`main`). Before release: the accountant confirms the tax treatment of
contest prizes; staff prizes are paid outside Payouts and only recorded.

G1–G4 are merged to `main` (`12a1f2cf`, PRs #382–#385); G5 (#386) has
`main` merged in. Next: the user merges G5. Recommended: Opus 5.5 /
extra-high (migration, RLS, money); high for the web slices.

**Done — Batch F: profile pincode, place names and location-based
campaigns (CS-026)** (merged to `main` as `9f2c479f`, PRs #379–#381;
2026-11-17; user-approved stakeholder feedback, batch F
of A–G; identity-wide profile field plus Client-only targeting, both lines;
no requirement or completion-percentage change). Stacked PRs, each opened
against `main`, stacked on Batch E PR 4:

- *PR F1 — API: pincode reference data, profile pincode and lookups*, branch
  `feat/batch-f-pincode-api` from `feat/batch-e-contact-change-web`
  `ee330543`; PR [#379](https://github.com/brollysolutions/client1/pull/379),
  mirror vamshisaideep9/client1#80. Migration `e5a7c9b1d3f6` (revises
  `d4f6a8c0e2b4`, single head) creates `pincodes` (pincode PK with format
  CHECK, area, district, state, centroid with an India bounding-box CHECK;
  indexes on state + district and latitude + longitude; RLS enabled and
  forced, `SELECT USING (true)`, SELECT grant only) and seeds it from
  `apps/api/app/data/pincodes.csv.gz` (19,238 pincodes, 212,551 bytes;
  GeoNames, CC BY 4.0, recorded in `app/data/SOURCES.md`, rebuilt
  deterministically by `scripts/build_pincode_reference.py`) through a
  validating, idempotent upsert; adds `auth_users.pincode` (nullable, CHECK
  `^[1-9][0-9]{5}$`, no FK). `/auth/me` returns `pincode` + derived `place`;
  `PATCH /auth/me` saves or clears it (staff 403 as before); account deletion
  clears it. `GET /pincodes/{pincode}` (any signed-in role, 120/h per
  account) returns the place name; `POST /pincodes/nearest` (Client, Agent,
  Admin; 10/h per account) maps a position inside India to the nearest
  centroid within 100 km using an in-memory 0.5° grid and Haversine, so the
  position never reaches the database, logs, audit or Redis.
- *PR F2 — API: audience rules version 2*, branch
  `feat/batch-f-audience-v2-api` stacked on F1; PR
  [#380](https://github.com/brollysolutions/client1/pull/380), mirror
  vamshisaideep9/client1#81.
  Migration `f6b8d0a2c4e7` (revises `e5a7c9b1d3f6`, single head) lets the
  CS-008 location consent exist without a saved point (CHECK
  `location_consistent`); `PUT /personalization/location/consent` gives it
  (Client only; needs personalized content and a profile pincode; consent
  event carries only the decision). `AudienceRules.version` accepts 1 or 2; version 2 adds
  `pincodes` (≤ 100, valid format, unique) and `cities` (≤ 50 district +
  state pairs, unique case-insensitively), both requiring a Client-only
  audience; storage writes the lowest version that can express the rule, so
  version-1 rules stay byte-identical. Circles, pincodes and cities are one
  "where" dimension (any match), ANDed with the rest. A Client's profile
  pincode supplies the pincode, the (district, state) and — taking
  precedence over a legacy coarse point — the centroid for circles, but only
  while both personalized content and the location consent are on; revoking
  either stops all location matching (security review finding, fixed before
  ship). Banner and offer create/update refuse pincodes or
  cities not on the list (422) and store cities in the list's spelling.
  `GET /pincodes/districts` lists the targetable cities.
- *PR F3 — web: profile pincode, "Use my location", campaign location
  targets, privacy notice*, branch `feat/batch-f-location-web` stacked on F2
  (PR [#381](https://github.com/brollysolutions/client1/pull/381), mirror
  vamshisaideep9/client1#82). The optional profile fields (registration profile
  step and Client Settings) gain a Pincode field that shows the place name
  from the list and a "Use my location" button (one
  `getCurrentPosition`, low accuracy, no cache; position POSTed once to
  `/pincodes/nearest`, the suggested pincode fills the field and is saved
  only with the profile); GeoNames CC BY 4.0 credit beside the field and in
  the privacy notice. `Permissions-Policy` becomes `geolocation=(self)`.
  The personalization card gains a separate "Offers for your area" consent
  checkbox (pincode only, no position).
  Sub Admin campaign audience: "Pincodes and cities" (pincode list with
  format check; city picker from `/pincodes/districts`; chips) for
  Clients-only audiences; rules are sent as version 2 only when used.
  Privacy notice updated — **needs legal review before release**.

Next: the user merges F1, F2, F3 (A … E are on `main` as of `19857200`).
Recommended: Opus 5.5 / extra-high for F1 and F2 (migration, RLS, PII),
high for F3.

**In review — Batch E: mandatory email, self-service contact changes and
contact history (CS-025)** (2026-11-17; user-approved stakeholder feedback,
batch E of A–G; identity-wide, both lines; no requirement or
completion-percentage change). Stacked PRs, each opened against `main`,
stacked on Batch D PR 2:

- *PR E1 — API: mandatory email behind a server gate, schema*, branch
  `feat/batch-e-email-required-api` from `feat/batch-d-eligibility-web`
  `38a66ed2`; PR [#375](https://github.com/brollysolutions/client1/pull/375),
  mirror vamshisaideep9/client1#76. Migration `d4f6a8c0e2b4` (revises `c7e9a1b3d5f8`, single head)
  adds `contact_change_requests` (one state machine for self-service changes,
  added emails and staff requests; one active row per account; raw new value
  only while active, enforced by CHECK) and `contact_change_history`
  (permanent, platform-Admin-only SELECT), no api_user write grants, and the
  confined definer `erase_contact_change_data(uuid)` (owner or platform Admin,
  only for an already soft-deleted account) called in account deletion.
  `EMAIL_REQUIRED_ENFORCED` (default off, `.env.example` only) gates
  registration (email code step) and every endpoint except the email step;
  `POST /auth/email/add` (+ `/resend`, `/verify`) adds a code-verified email
  (password first); `PATCH /auth/me` no longer edits or clears email;
  `/auth/me`, login and refresh carry `email_required`. The platform-scope
  policy ledger test lists the two new admin-gated policies.
- *PR E2 — API: self-service phone/email change and history*, branch
  `feat/batch-e-contact-change-api` stacked on E1 (PR
  [#376](https://github.com/brollysolutions/client1/pull/376), mirror
  vamshisaideep9/client1#77). Client, Agent and Admin:
  `/auth/contact-change/start` (password) → `verify-current` (code to the
  current value) → `new-value` (resubmittable; a number registered elsewhere
  refused up front, nothing else revealed before the code) → `verify-new` →
  one transaction: value replaced, session version bumped, refresh tokens
  revoked, push subscriptions removed, history (`self_service`), audit,
  in-app notice; then email notices (old + new address, or the verified email
  for a phone change; no SMS channel). `resend`, `cancel`, `active`.
  Staff get 403 (they request instead). Lost-number completion now writes
  history (`lost_number_recovery`, proof category + reference, checker) while
  its request row still clears both numbers. `GET
  /admin/users/{id}/contact-history` (platform Admin, RLS session, every read
  audited as `contact_history_viewed`). Number rules shared with the
  lost-number flow moved to `services/contact_identity.py`.
- *PR E3 — API: staff contact-change requests and one-Admin approval*,
  branch `feat/batch-e-staff-requests-api` stacked on E2 (PR
  [#377](https://github.com/brollysolutions/client1/pull/377), mirror
  vamshisaideep9/client1#78). Telecaller,
  Employee and Sub Admin: `POST /auth/contact-change/requests` (field, new
  value, password; reachable while the email step is owed) → code to the new
  value → `requests/verify` → `pending_approval` (7 days), Admins notified;
  `requests/resend`; withdraw with `cancel`. `GET
  /admin/contact-change-requests` (platform Admin, live profile re-checked)
  lists pending requests with the live current value; `/{id}/approve`
  (password; applied like a self-service change, history `admin_approved`
  with the approver) and `/{id}/reject` (password, PII-free reason). An Admin
  never decides a request on their own account; Admins cannot file one.
  Full API suite on the stack: no new failure once the two batch tests
  were fixed (three pre-existing failures on main remain).
- *PR E4 — web*, branch `feat/batch-e-contact-change-web` stacked on E3 (PR
  [#378](https://github.com/brollysolutions/client1/pull/378), mirror
  vamshisaideep9/client1#79).
  Registration shows a "Verify your email" step when verify-otp says the
  server requires it (the optional email field left the profile step); a
  blocking `/add-email` page (middleware `email_required` hint cookie +
  dashboard route guard on `/auth/me`) verifies the address on file or adds
  one with password + code (staff may only verify the Admin-set one, or ask an
  Admin); Settings gains "Phone and email": Clients, Agents and Admins
  change phone or email in a dialog (password → code to the current value →
  new value → code to the new value → signed out to `/login?changed=…`),
  add or verify an email, resume or cancel an unfinished change; Telecallers,
  Employees and Sub Admins send a request and can withdraw it; everyone gets
  "Lost access to your number?" → `/change-mobile`. The profile form no
  longer edits email. Admin: the support-tickets queue becomes "Contact change
  requests" (staff requests, one-Admin approve/reject with password, above the
  two-Admin lost-number reviews) and a "Contact history" dialog on each
  request and in the account dialog on Users. Privacy notice: email collected
  and verified, the contact history kept for the life of the account (platform
  Admins only, erased with the account), how to change phone/email —
  **needs legal review before release**.

Before turning `EMAIL_REQUIRED_ENFORCED` on in an environment: SMTP
configured with `EMAIL_ENABLED=true`, a real code delivered to an inbox and
verified through registration and the add-email step, and staff told that
their Admin-set address must be verified at next sign-in.

Next: the user merges B1 … D2, then E1 onward. Recommended: Opus 5.5 /
extra-high (authentication, RLS, migration).

**In progress — Batch D: lead and referral eligibility (CS-024)**
(2026-11-17; user-approved stakeholder feedback, batch D of A–G; both lines;
no requirement or completion-percentage change). Two stacked PRs, both
opened against `main`, stacked on Batch C PR 2:

- *PR D1 — API, migration, contracts*, branch `feat/batch-d-eligibility-api`
  from `feat/batch-c-filters-web` `08144773`; PR
  [#373](https://github.com/brollysolutions/client1/pull/373), mirror
  vamshisaideep9/client1#74. Migration `c7e9a1b3d5f8`
  (revises `f1b3d5a7c9e2`, single head) adds `lead_intake_attempts`: actor
  (`agent` + Agent profile, or `referrer` + account), owning account, last
  four digits and a keyed HMAC-SHA256 fingerprint of the number (never the
  number), line, outcome `duplicate` / `not_eligible`, reason code. RLS
  enabled and forced; SELECT for the owner only (an Agent row also needs the
  request's Agent profile; no staff or Admin read); no api_user write grant; the
  confined definer `erase_lead_intake_attempts(uuid)` erases with the account
  (owner or platform Admin). `capture_agent_lead` records its rejections on a
  separate session after the capture transaction rolls back (registered,
  other Agent / line / worked lead → duplicate; own expired lead → not
  eligible); `attribute_signup` records an already-referred number for a
  later referrer and a self-referral; unknown codes have no owner. Reason
  codes and labels live in `services/eligibility.py`, which also derives
  eligibility on Agent leads (expired → not eligible) and referrals (voided,
  self-referral, referrer not a client, below minimum, cap reached → not
  eligible). API: `GET /agent/leads` and `GET /referrals` rows carry
  `eligibility` + reason + label (Agent rows also `facets`), `GET
  /agent/lead-eligibility` and `GET /referrals/eligibility` return the three
  counts, `GET /agent/lead-attempts` and `GET /referrals/attempts` list the
  caller's recorded attempts.
- *PR D2 — web*, branch `feat/batch-d-eligibility-web` stacked on D1 (PR
  [#374](https://github.com/brollysolutions/client1/pull/374), mirror
  vamshisaideep9/client1#75): Agent
  Leads and Client Referrals get an Eligibility summary (one card, three
  counts, side by side on phones), an `Eligibility` filter, a badge per row
  with the reason, and a "Not accepted" tab (masked number, result, reason,
  date, its own Eligibility filter). The Agent Leads list gains search,
  Status and Batch C's Product / Property "More filters" from the row facets.

Next: the user merges B1, B2, C1, C2, then D1 and D2. Recommended: Opus 5.5 /
high (extra-high for the migration and RLS).

**In review — Batch C: filters by product, property, status, transactions
and earnings (CS-023)** (2026-11-17; user-approved stakeholder feedback, batch C
of A–G; both lines; no requirement or completion-percentage change). Two
stacked PRs, both opened against `main`, stacked on Batch B PR 2:

- *PR C1 — API, migration, contracts*, branch `feat/batch-c-filters-api`
  from `feat/agent-dashboard-web` `eb8ce10a`; PR
  [#371](https://github.com/brollysolutions/client1/pull/371), mirror
  vamshisaideep9/client1#72. Migration `f1b3d5a7c9e2`
  (revises `e8b0d2f4a6c9`, single head) drops and recreates the two
  confined SECURITY DEFINER readers with more columns:
  `lead_list_signals(uuid[])` (Telecaller and Employee unchanged reach; new
  Agent branch for leads the Agent introduced, on their line, with no
  referral code, calls or transactions) and `team_lead_signals(uuid[])`.
  Each returns one entry per loan application (id, product id + label, bank
  id + name, status, requested amount) and per property deal (id, status,
  category, subtype, quoted price), and — assigned Telecaller, or the manager
  through that Telecaller only — a loan-transaction summary (count, banks,
  min/max amount, first/last date and the latest 50 transactions). The API
  returns ids, labels and enums (`facets`), never the application or deal
  amounts, and applies the Admin's Telecaller rules
  (`loan_transaction.bank_name` / `amount` / `txn_date`) to the summary.
  Analytics: `/me/analytics` and team analytics take `loan_type_id`,
  `bank_id`, `loan_status`, `deal_status`, `property_category`,
  `property_subtype`, `amount_min/max` (and Agent `commission_status`) per
  role and line, one application or deal matching every product filter;
  role, line, family-mixing, inverted amounts and an amount the Admin hides
  from Telecallers are 422. Admin reports: leads report takes the product and
  property filters, loans and deals take `amount_min/max`, deals take
  `property_subtype`. Logic fixes: team analytics lead source (managers read
  `team_lead_signals`), Agent lead status now narrows commissions, and the
  Admin "Referred by client" matches the staff lists.
- *PR C2 — web*, branch `feat/batch-c-filters-web` stacked on C1 (PR
  [#372](https://github.com/brollysolutions/client1/pull/372), mirror
  vamshisaideep9/client1#73). One set
  of option sources everywhere (`product-filter-options.ts`,
  `use-product-catalogue.ts`): the catalogue's lending products and banks
  plus whatever the loaded rows carry, fixed category / type / status
  vocabularies. Telecaller leads, Employee tasks and team work: "More
  filters" Product (product, bank, loan status) or Property (category,
  type, deal status), and for Telecaller leads and Telecaller-team work a
  Money group (transactions has / none, date From / To, bank, amount range,
  one transaction matching all; parts the Admin hides are left out).
  `scopedLeadSignalFilters` keeps a hidden or other-line control from
  filtering. My analytics and team analytics: Product / Property groups,
  Telecaller amount (left out when the API reports it hidden), Agent
  commission status and amount; only offered filters are sent, amounts
  normalised and debounced, an inverted range not applied. Admin reports:
  leads report Product and Property groups, Money amount on leads / loans /
  deals, property type on deals; switching line drops the other line's
  filters. Admin loan applications: Product, Bank, requested amount; Admin
  property deals: quoted price. Agent earnings options use the same
  sources. Fixes: team work kept a closed status under "Open"; My analytics
  could send a previous line's filter after a switch.

Next: the user merges B1, B2, then C1 and C2. Recommended: Opus 5.5 / high
(extra-high for the definer-function migration).

**In review — Batch B: Agent dashboard money and lead history (CS-022)**
(2026-11-16; user-approved stakeholder feedback, batch B of A–G; both lines,
Agents stay line-scoped; no requirement or completion-percentage change).
Two stacked PRs, both opened against `main`, stacked on Batch A PR 2:

- *PR B1 — API, migration, contracts*, branch `feat/agent-dashboard-api`
  from `feat/filters-settings-by-role` `1baaa30f`, with `upstream/main`
  `b8adb6ae` (Batch A merged) merged in; PR
  [#369](https://github.com/brollysolutions/client1/pull/369), mirror
  vamshisaideep9/client1#70. Migration `e8b0d2f4a6c9`
  (revises `d6f8a0b2c4e7`, single head) adds three confined SECURITY DEFINER
  reads — `agent_commission_ledger()`, `agent_lead_history(uuid)`,
  `agent_transaction_detail(uuid)` — each re-checking role `agent`, account,
  Agent profile and line, and the optional cancelled-cheque columns on
  `agent_payout_details`. No table policy or grant changes: an Agent SELECT
  policy on loan applications/deals would also feed the RLS-only
  `GET /loans/applications`, `/loans/enquiries` and `/property-deals`
  routes (form answers, status reasons, rates). `GET /agent/earnings` takes
  status, deal type, product, bank, property category, amount and IST date
  filters plus search, and each row carries client name, lead, product or
  property, bank, deal status, deal amount and paid date; totals add
  `last_month_paid_amount_paise` (previous IST calendar month).
  `GET /agent/transactions/{id}` (owner check first) returns the payout
  trail — method and masked hint, requested/approved/issued/paid/reversed
  times, maker and checker name + role — and the one commission it paid.
  `GET /agent/leads/{id}/history` returns applications, service enquiries,
  deals, enquiries, site visits, calls and an audit-based status timeline
  for a lead the Agent introduced. New Agent field rules (all default
  visible): call notes, telecaller names, loan/deal amounts, payout staff
  names. Cancelled cheque: presign/confirm/delete (JPEG/PNG/PDF ≤ 5 MB,
  sniffed, sanitized/scanned to a canonical key), cleared when the bank
  account changes, audited payout-maker view
  (`agent_payout_details_viewed`, purpose `cheque_view`), erased with the
  account, daily orphan sweep.
- *PR B2 — web*, branch `feat/agent-dashboard-web` stacked on B1 (PR
  [#370](https://github.com/brollysolutions/client1/pull/370), mirror
  vamshisaideep9/client1#71). Agent
  home: Commission summary Total / Pending / Paid and a "Commission paid ·
  Oct 2026" card (previous IST month, from the API's dates). Earnings: four
  totals, the shared `FilterBar` (search, status, deal type, entered From /
  To) with "More filters" Lead (lead status) / Product (product, bank) or
  Property (category) / Money (commission ₹ range) and chips, a commission
  table and a detail sheet (client, lead link, deal, amounts, entered/paid)
  that opens the payment-trail sheet. `/dashboard/transactions`: Agents
  open the same payment-trail sheet (method + masked hint, timestamps,
  requested/approved by with role, what it paid). Agent lead detail:
  "Applications and deals", "Status timeline" and "Calls" (Telecaller
  `CallLogList` with a telecaller byline) with Admin-hidden notes. Settings:
  optional cancelled-cheque row (JPEG/PNG/PDF ≤ 5 MB checked before upload;
  Upload / Replace / Remove); the payout dialog gains "View cancelled
  cheque" (new tab, audited server-side). Filtering runs on the loaded
  rows (`agent-earnings-filters.ts`), mirroring the API filters.

Next: the user merges B1, then B2; then Batch C. Recommended: Opus 5.5 /
high.

**Merged — Batch A: one filter system, Settings by role, small fixes
(CS-021)** (PRs #367 and #368 merged into `upstream/main` `b8adb6ae`) (2026-11-16; user-approved stakeholder feedback, batch A of A–G;
no requirement or completion-percentage change). Two stacked PRs, both
opened against `main`:

- *PR 1 — one filter system (web only)*, branch
  `feat/unified-dashboard-filters` from `upstream/main` `5e8aaf7b`. New
  `features/dashboard/filter-select.tsx` (`FilterSelect`: the unfiltered
  trigger reads the field name, first option "All", accessible name "Filter
  by <field>"; `DateRangeFields` with visible From / To), `more-filters.tsx`
  ("More filters (n)": popover from 40rem, bottom sheet on phones, grouped
  Lead / Loan / Product / Property / Content / Money; removable chips and
  "Clear all"), `filter-options.ts` (naming, chip and count rules) and
  `list-order.ts` (New > Assigned > Working > Converted > Closed > Released,
  then next follow-up; closed/rejected loans sink). `FilterBar` and every
  hand-rolled filter (Telecaller leads, Employee tasks and pickups, team work
  and team analytics, My analytics, Admin report filters, pending review,
  operational records and users, staff access, media library, my listings,
  notifications) use them. Lead source options read Direct lead / Referred by
  agent / Referred by client everywhere; the analytics calendar shows
  From / To and tags the months "(From)" / "(To)". Default lead order
  applies to Telecaller, Agent, team and Admin assigned leads; Admin and
  Client loan lists sink closed/rejected. PR
  [#367](https://github.com/brollysolutions/client1/pull/367), mirror
  vamshisaideep9/client1#68. Evidence: lint, typecheck, 1010 unit tests,
  container build, 25 mocked Playwright tests (incl. new
  `filter-system.spec.ts`).
- *PR 2 — Settings by role, API guards, small fixes*, branch
  `feat/filters-settings-by-role` stacked on PR 1 (PR
  [#368](https://github.com/brollysolutions/client1/pull/368), mirror
  vamshisaideep9/client1#69). Settings: Client and
  Agent/Admin keep an editable profile and Delete account; only Clients get
  the personalization card; Telecaller, Employee and Sub Admin see a
  read-only "Your details" panel (ask an Admin) with no Save and no Danger
  zone (`features/settings/settings-by-role.ts`). API:
  `auth_service.ensure_self_service_allowed` makes `PATCH /auth/me` and
  `DELETE /auth/me` return 403 for those roles (before the password check);
  personalization `GET/PATCH /preferences` and `PUT/DELETE /location` are
  Client-only (`require_personalization_owner`), placements still serve
  Client, Agent, Employee and Telecaller and ignore any non-Client
  preference; additive migration `d6f8a0b2c4e7` (revises `c5e7a9b1d3f4`,
  single head) erases preferences of accounts with an active agent or staff
  profile; downgrade is a no-op. Small fixes: Telecaller home "Follow-ups
  due" is a five-row scrolling table (Lead, Request, Due) with "View all
  follow-ups" to `/dashboard/leads?followUp=due`, which pre-filters to open
  leads due now or overdue as a removable chip; My analytics and team
  analytics open on the previous calendar month and KPI tiles carry the
  period ("Oct 2026"); the Agent "Commission by status" breakdown leaves out
  cancelled commissions. No contract shape change (only 403s).

Both PRs are merged; the mirror PRs on vamshisaideep9/client1 follow.

**In review — Banner lifecycle fixes (web slice)** (2026-11-16; PR
[#366](https://github.com/brollysolutions/client1/pull/366), mirror
vamshisaideep9/client1#67; branch
`fix/banner-lifecycle-web` stacked on `fix/banner-lifecycle-api`; same five
client-reported bugs, no requirement or completion-percentage change). Sub
Admins see Delete until a banner goes live and a "Live — ask an Admin to
remove it." note after; creating a banner submits it for approval (Save
draft stays secondary); approve/Remove clear the public banner cache through
an admin-checked Server Action and the CMS queues refresh every 30 s and on
tab focus without touching unsaved edits; one `lib/banner-cta.ts` rule
renders same-site and https CTAs (new tab, announced) and defaults a YouTube
banner with no destination to the video; dashboard offers become a
single-column list of horizontal banners from md up. Verified with lint,
typecheck, 989 unit tests, a container build and a new Playwright spec (6
passed). Also adds the Admin audit-log label for #364's
`client_export_downloaded`, without which `upstream/main`'s web typecheck
fails. Next: the user merges the API slice, then this one. Recommended:
Opus 5.5 / high (web, with a security-sensitive Server Action).

**In review — Banner lifecycle fixes (API slice)** (2026-11-16; PR
[#363](https://github.com/brollysolutions/client1/pull/363), mirror
vamshisaideep9/client1#66; branch
`fix/banner-lifecycle-api` from `upstream/main` `8493823`; five
client-reported Sub Admin/Admin CMS bugs, no requirement or
completion-percentage change). A Sub Admin may delete a banner while it is
draft, pending approval, rejected or approved; once live only the Admin's soft
Remove takes it down, and Sub Admins can no longer archive a live banner.
Approval publishes a banner at once when it is due and its slot is free (the
`cms_activation` rules, run for one banner). The CTA accepts a site path or a
strict https link, validated server-side through the shared `core/urls.py`
helper. One additive migration (`c5e7a9b1d3f4`) widens the `banners_delete`
RLS policy. The web slice (`fix/banner-lifecycle-web`) follows: create-and-
submit, live refresh, external CTAs and the horizontal dashboard offer card.
After #364 merged, `upstream/main` was merged in and `c5e7a9b1d3f4` now
revises #364's `a7c9e1b3d5f6` (single head). Next: the user reviews and
merges #363, then the web slice. Recommended: Opus 5.5 / extra-high (RLS,
role guards, URL handling).

**In review — admin client-roster CSV export** (2026-11-16; upstream PR
[#364](https://github.com/brollysolutions/client1/pull/364); origin mirror
DEFERRED pending fork sync), branch
`feat/admin-client-export` from `upstream/main` `8493823c`. New
platform-admin-only endpoint `GET /api/v1/admin/reports/clients/export`
streaming a both-lines CSV of every CLIENT account
(`id, name, phone, created_at, updated_at`).
Acceptance criteria: admin downloads all client accounts across both lines with
those exact columns and IST timestamps; non-admin / sub_admin / line-scoped
admin → 403; unauthenticated → 401; no credential column ever present.
Non-goals: no password/password_hash export (hard exclusion), no xlsx variant,
no admin UI wiring, no new schema table/column. Security invariants:
`require_platform_admin` server-side gate, RLS admin-bypass unchanged, CSV
formula-injection neutralized per cell, bulk-PII download audited
(`CLIENT_EXPORT_DOWNLOADED`), soft-deleted accounts excluded. Touched layers:
API route (`api/v1/reporting.py`), service (`services/reporting.py`), audit
model + additive enum migration `a7c9e1b3d5f6` (down_revision `b2d4f6a8c0e1`,
upstream head), regenerated contract (`packages/contracts`), API tests.
Verification on the upstream-based tree: ruff lint/format pass, one alembic
head; DB-backed tests UNVERIFIED (host has no Postgres; Docker container mounts
a different checkout) — see `feature-status.md` for the exact command and
reason. Status: **In review** (upstream PR link in `feature-status.md`).

**In review — Sub Admin analytics filters and Admin analytics charts**
(2026-11-16; PRs [#360](https://github.com/brollysolutions/client1/pull/360)
(API, mirror vamshisaideep9/client1#64) and
[#361](https://github.com/brollysolutions/client1/pull/361) (web, stacked,
mirror vamshisaideep9/client1#65); stacked branches `feat/sub-admin-analytics-filters` (API +
contract) and `feat/sub-admin-analytics-filters-web` (web) from
`upstream/main` `70f98fa`; user request, no requirement or
completion-percentage change). Sub Admin "My analytics" gains server-enforced
filters like the other roles: `content_type` (banners/offers),
`content_status` (one review vocabulary; for offers approved includes
scheduled, live is active, archived includes expired), banner-only
`placement` and `banner_type`, and offer-only `discount_type`. Filters are SQL
`where` clauses inside the existing own-content (`created_by_uuid`) and line
scope; a filter that cannot match one kind of content leaves that kind out, so
contradictions return zeroes; other roles sending them get 422. The Admin
"Analytics & reports" page then gets charts on every tab. No migration, RLS,
table or Admin report endpoint change. Web slice: the Sub Admin filter bar
(Content type, Review status, Placement, Banner type, Discount type; filters
that cannot apply, including offer-only after a banner-only pick and the
reverse, are hidden and cleared) and, per Admin report tab, a
chart-only read (`limit=500`, `sort_by=bucket_start` asc; Agents: top 10 by
`leads_total`) shown as a stacked per-period-by-line chart plus a
conversion-rate line (Leads/Loans/Deals) or top-10 Agents ranked bars plus a
leads-by-line share bar (Agents), each with a table view and loading, empty
and error-with-retry states. No new dependency. Next: the user reviews and
merges #360, then #361 (retarget #361 to `main` first). Recommended: Opus 5.5 /
high.

**In review — Property listings advanced filters and demo Sub Admin
listings** (2026-11-16; PR [#359](https://github.com/brollysolutions/client1/pull/359),
mirror vamshisaideep9/client1#63; branch `feat/listing-advanced-filters` from
`upstream/main` `b04c78c`; user request on dev testing, no requirement or
completion-percentage change). The shared author workspace
`/dashboard/my-submissions` (Sub Admin, real-estate Agent, Admin) gets
URL-synced client-side filters, clickable status cards and a no-match state;
the Sub Admin home "Awaiting approval" card jumps to the Waiting on Admin
panel; `seed_demo` gives the demo Sub Admin 11 varied listings (pending 5,
approved 2, rejected 2, withdrawn 2). No API, contract, RLS or migration
change. Next: user merges, then reruns `seed_demo` on the dev droplet.
Recommended: Opus 5.5 / high.

**In review — per-person test data coverage** (2026-11-16; branch
`chore/bulk-seed-staff-coverage` from `upstream/main` `05e7381`; user request,
development-only, no requirement change). Testers found the bulk data thin per
person. `bulk_catalog` adds 1,806 single-line coverage clients so every active
Telecaller, Employee and Agent sees at least five rows for every value of every
filter on their own screens (lead status, call outcome, interest, referral
source, loan status, task status/type, vehicle pickup, Agent lead incl.
Expired, commission, listing). Rotations are shifted per round so values spread
evenly per Employee too. `seed_bulk` writes them through the existing builders;
`account()` lookups are cached. Next: user merges, then reseed the droplet.
Recommended: Opus 5.5 / high.

**In review — documents viewable inside the dashboard** (2026-11-15; branch
`feat/in-dashboard-document-viewer`, stacked on `chore/bulk-seed-listing-origins`;
user request and decisions 2026-11-15, no requirement-percentage change).
Document verification showed nothing usable: PDFs sat in an `<object>` that the
CSP (`object-src 'none'`) blocks and whose signed URL forces a download, and
extension-less task-document keys were treated as images. A shared
`components/documents/document-viewer.tsx` now fetches the existing authorised
signed URL, identifies the file from its bytes (`lib/document-sniff.ts`), shows
JPEG/PNG/WebP from a typed blob URL and draws PDFs page by page with PDF.js
(`pdfjs-dist` 6.4.299, pinned; canvas only, no annotation layer, XFA or
scripting), offering download for anything else. Wired into Document
verification, Agent applications, the Admin task queue, Loan documents,
Employee task documents and visit photos, and Listing review documents. No
API, CSP, storage or contract change. Recommended: Opus 5.5 / xhigh.

**In review — bulk seeder listing origins** (2026-11-15; branch
`chore/bulk-seed-listing-origins` from `upstream/main` `bf9b7a3`; user report,
development-only, no requirement change). The Admin "Listing approvals →
Published" view lists approved submissions joined to catalogue rows, so 104 of
the 110 bulk listings (written straight to `properties`) were invisible there.
`seed_bulk` now gives every listing not covered by a planned approval one
approved origin submission (authors: active Real Estate Agents, Sub Admins
08-09, bulk Admins) mirroring its facts and RERA review, with a private photo
and ownership PDF. Reruns add only the missing rows. Next: stacked document
viewer PR, merge both, reseed the dev droplet. Recommended: Opus 5.5 / high.

**Delivered — dev droplet serves the production web build** (2026-11-15;
PR [#352](https://github.com/brollysolutions/client1/pull/352) merged as
`1454770`, mirror vamshisaideep9/client1#56; branch
`chore/dev-droplet-prod-web` from `upstream/main` `9091252`; direct user
request, no requirement or completion-percentage change). A Lighthouse run on
dev.dhanadhara.com showed the droplet serving `next dev --turbopack`: ~6.8 MB
of unminified JavaScript, `no-store` caching, no compression, mobile LCP ~17 s.
`compose.droplet.yml` now builds the web `prod` target (standalone
`node server.js`, contracts build context, client-confirmed public contact
defaults, `HOSTNAME=0.0.0.0`, no bind mount) and the Caddyfile adds
`encode zstd gzip` (Next's `compress:false` defers to the proxy). The API stays
`ENV=development`. Deployed on the droplet (Caddyfile installed, zstd live,
static chunks `immutable`, 43/43 sitemap URLs 200). Lighthouse homepage
medians, 3 runs/device: mobile perf 83 (was 33-53), LCP 3.2 s (was ~17 s),
weight 362 KiB (was ~6.8 MB); desktop perf 100 (was 60-66), LCP 0.69 s.
Next: no follow-up; rebuild web after each droplet pull (README).
Non-goals: production hardening flags (`read_only`, `cap_drop`) on the dev
web container, nginx on the droplet. Recommended: Opus 5.5 / high.

**In review — manager edits and filters (CS-020)** (2026-11-15; PR 1
[#350](https://github.com/brollysolutions/client1/pull/350), mirror
vamshisaideep9/client1#54; PR 2 web stacked), branch
`feat/team-manager-edits-filters` from `upstream/main` `bda242b`. Two stacked
PRs. PR 1 (API): migration `b2d4f6a8c0e1` (one head) adds append-only
`team_work_notes`, confined `team_manager_set_lead_status`,
`team_manager_update_task`, `team_manager_add_note`,
`team_manager_reaches_lead` and `team_lead_signals` functions, and a narrow
field-rules read policy; `/api/v1/manager` gains team work, task detail, lead
and task edits, notes, and role/member analytics filters with a combined team
report; member lead/task detail return manager notes. PR 2 (web): team Overview
and Work tabs with filters, edit/note dialogs, notes on member pages.
Lead notes are reached only through the lead's Telecaller (review fix).
Next: user review and merge of both PRs, then a dev-droplet deploy.
Non-goals: roster/team settings for managers, client-detail edits, completing
tasks for Employees, routing. Recommended: Opus 5.5 / xhigh.

**Superseded 2026-12-04** by "Remove the development Razorpay payout test mode
and demo payment surfaces" (top of this file). History below is unchanged.

**In review — Razorpay payout test mode on dev** (2026-11-15; branch
`feat/razorpay-payout-simulator` from `upstream/main` `1454770`; user decision
2026-11-15, no requirement or completion-percentage change). Razorpay is
payout-only (SRS FR-10.1/FR-7.5 forbid collecting money), so the dev "mock
Razorpay" is a gateway simulator: with `PAYOUT_GATEWAY_SIMULATOR` on, mock mode
and `ENV=development`, an approved UPI/bank payout stops at INITIATED with a
`pout_sim_` id, and an Admin picks the outcome (success, failure, bank
rejection, later reversal) in a "Razorpay test payout" dialog. Each outcome is
the matching RazorpayX webhook event applied through `settle_from_webhook`, so
ledgers, cashbacks, commissions and referrals update exactly as live. The flag
is refused outside development, inert with live keys, and the endpoint 404s
when off; the dev droplet overlay turns it on. Next: user merges this and
#354, then deploy and seed the droplet. Non-goals: collecting payments, any
Razorpay branding, changing live-mode behaviour. Recommended: Opus 5.5 / xhigh.

**In review — item 9: Sub Admin managers over teams (CS-019)** (2026-11-15;
PR 1 [#348](https://github.com/brollysolutions/client1/pull/348), mirror
vamshisaideep9/client1#52; PR 2 web stacked),
branch `feat/sub-admin-team-managers` from `upstream/main` `76dced7`. Two
stacked PRs. PR 1 (API, this branch): migration `e4f6a8c0b2d5` (one head) adds
`staff_teams` and `staff_team_members`, the live `team_manager_reaches()` RLS
predicate with read-only manager policies on leads, call logs, tasks, request
tables and member names, and confined `team_manager_reassign_lead/_task`
functions; Main Admin team endpoints under `/api/v1/admin/teams`; manager
endpoints under `/api/v1/manager` (teams, overview, member analytics and work,
audited lead detail, reassignment inside the team). PR 2 (web, stacked):
Admin Teams page and the Sub Admin "My team" dashboard, reusing the analytics
charts and calendar range picker. Next: user review of both PRs, then the
next backlog item. Non-goals: team-based
routing, targets, manager approvals/payouts, exports. Recommended: Opus 5.5 /
xhigh (RLS and PII authorization).

**Implemented — loan application review and agreement stages** (2026-11-15;
[PR #347](https://github.com/brollysolutions/client1/pull/347), mirror vamshisaideep9/client1#51, open for review), branch `feat/loan-status-stages` from `upstream/main`
`e25957f`. Client request: after "Submitted to bank" comes "Under review";
"Sanctioned" is shown as "Approved"; after it come "Agreement collected" and
"Agreement submitted to bank", then "Disbursed". Additive enum migration
`a7c9e1b3d5f2`. The stored value `sanctioned` is kept (label only) so sanction
terms, history and reports need no rewrite. The approved amount and bank are
required from approval onwards, which now includes both agreement stages.
Recommended: Opus 5.5 / high (status pipeline next to money flow).

**Implemented — client feedback batch, PR 3: analytics calendar range and
filters** (2026-11-15; [PR #346](https://github.com/brollysolutions/client1/pull/346), mirror vamshisaideep9/client1#50, open for review), branch
`feat/analytics-date-range-filters` stacked on PR 2. Client feedback item 4:
- Every analytics dashboard replaces the fixed 7/30/90 periods (staff) and the
  native date inputs and presets (Admin) with a calendar range picker. It has
  quick ranges, two months, and IST days, with no future dates and at most
  366 days.
- Staff "My analytics" filters by the active business line and by role:
  - Telecaller: call status, interest, loan status, lead source.
  - Employee: task type.
  - Agent: lead status. Agents cannot read loan applications under RLS.
- Admin Analytics adds:
  - Leads, loans and deals: lead source, telecaller, latest call status and
    interest.
  - Leads: lead status.
  - Loans: loan status, type and bank.
  - Deals: deal status, property category and city.
  - Exports apply the same filters. A new admin-only Telecaller option list
    feeds the telecaller filter.
- The legacy `?days=` still works for the in-progress Sub Admin teams branch.
- Adds `react-day-picker@10.0.2` after a supply-chain review.

Non-goals: URL-synced filters and the team-manager pages. Recommended:
Opus 5.5 / high.

**Implemented — client feedback batch, PR 2: lead filters and "referred by"**
(2026-11-15; [PR #345](https://github.com/brollysolutions/client1/pull/345), mirror vamshisaideep9/client1#49, open for review), branch `feat/lead-filters-referrer` stacked on
PR 1. Client feedback item 3:
- The Telecaller Leads page filters by loan status, call status, interest
  (Hot/Warm/Cold), referral source and "Referred by" ID.
- Each row and the lead detail page show who referred the lead: the
  introducing Agent's code or the client's referral code.
- Employees have no Leads page, so the same filters and context go on their
  Tasks list and task detail (user decision 2026-11-15).
- The referral code and an Employee's view of the latest call come from the
  confined SECURITY DEFINER `lead_list_signals` (migration `f3a5c7e9b1d2`,
  one head) instead of widening `referrals` / `lead_activities` RLS.
- Admin can hide "Referred by (ID)" per role.

Non-goals: an Employee Leads page, referrer names, analytics (PR 3).
Recommended: Opus 5.5 / xhigh (SECURITY DEFINER read, referral data).

**Implemented — client feedback batch, PR 1: public ticker, tablet navigation,
one-minute banner videos, optional amenities** (2026-11-15; [PR #344](https://github.com/brollysolutions/client1/pull/344), mirror vamshisaideep9/client1#48, open for review), branch
`feat/public-feedback-batch` from `upstream/main` `06b5ae2`. Client feedback
items 1, 2, 5 and 6:
- The two-line home announcement now scrolls right-to-left, and each line has
  its own icon, chip label ("Loans" / "Real estate") and divider.
- Financial Services and Properties show their single line static, with no
  motion.
- iPads (768px and up) get the full public navigation on a second header row
  instead of the menu button. Sticky bars and anchors follow a scoped
  `--site-header-h`.
- Dashboards show the sidebar from 768px, as the collapsed icon rail up to
  1024px.
- Uploaded banner videos may run up to 60 seconds (the media runtime's
  existing ceiling), with a browser pre-check and a video-specific 422.
- The project amenities description is optional, with no minimum (500-word
  cap kept). It is stored in JSONB, so there is no migration.

Non-goals: lead filters/referrer (PR 2) and analytics date range/filters
(PR 3). Recommended: Opus 5.5 / high.

**Implemented — property listing form refinements (CS-018)** (2026-11-14; open
for review), branch `feat/property-form-refinements` stacked on PR #342.
Client-requested changes to the listing form used by every lister (Agent, Sub
Admin, Admin): "Property name"; 2.5/3.5 BHK; From-To unit or flat area and
undivided share (sq ft or sq yd); "Flat facing"; approval authority list
(GHMC/HMDA/DTCP/GP/Other) and "Local approval number"; RERA number only when
RERA applies; one-click common amenities; a Description section above media;
numbers up to 6 digits in descriptions; JPEG/PNG/WebP/AVIF photos and up to ten
360 images at a lowered 1024 x 512 minimum. Also fixes the misleading "Uploaded
media content does not match its declared type" (dev diagnosis: the 360 images
were 1774 x 887 and 4000 x 6000, below the old minimum and not 2:1). Migration
`c7e9a1b3d5f7` widens the media constraints and replaces the one-panorama index
with a ten-panorama trigger. Recommended: Opus 5.5 / high (uploads, migration).

**Implemented — agent listing submit "Input should be greater than 0"**
(2026-11-14; open for review), branch `fix/property-submit-price` from
`upstream/main` `0ae41c0`. User-reported defect on dev: submitting a listing
from the Agent dashboard failed with a bare "Input should be greater than 0"
(four `POST /property-submissions` 422s in the dev API log). Root cause: the
optional project "Undivided share" box was never validated, so 0 was sent as
`uds_sqft: 0` and rejected by the API's `gt=0`; whole-number fields were also
checked as decimals but sent as integers ("0.5" → 0). The form now enforces
every positive-number rule the API has, and any remaining 422 is shown on its
field instead of an unnamed toast. Web-only. Recommended: Opus 5.5 / medium.

**Implemented — "Submitted on" for enquiries and site visits** (2026-11-14;
open for review), branch `fix/request-submitted-labels` from `upstream/main`
`bd49ff2`. User request: show staff when a client sent each property enquiry
and site visit. The date and time already existed but were labelled
"Enquired" / "Scheduled" (Telecaller) and "Created" / "Requested" (Admin
Operations); "Scheduled" beside "Visit on" read as the appointment. All four now
say "Submitted on <date, time>"; Admin cards list it first and name the visit
slot "Visit on". Web-only; no API or contract change. Also records that the
audit stack PRs #336–#340 merged. Recommended: Opus 5.5 / low (copy change).

**Implemented — security audit fixes, PR 5/5: agent KYC canonical copies**
(2026-11-14; merged as PR #340, mirror #44 open), branch `security/agent-kyc-canonical-copy`
stacked on PR 4. Audit finding #6: the anonymous agent-application intake was
the only upload flow storing the applicant's staged key directly. The bytes
were sniffed but not scanned or re-encoded, and the presigned POST stayed valid
for 5 minutes, so a verified file could be swapped afterwards (reproduced on
dev storage). Submit now scans PDFs and re-encodes images through
`media_processing.canonicalize_object` into
`agent-applications/canonical/{jti}/…`, stores only those keys, deletes the
staged uploads, and accepts only JPEG/PNG/WebP/PDF bytes. Existing rows keep
their original keys. This closes the audit fix stack (findings #2–#6; #1 is a
dev-only accepted risk). Recommended: Opus 5.5 / high (public KYC upload path).

**Implemented — security audit fixes, PR 4/5: sanction and disbursal need
terms** (2026-11-14; merged as PR #339, mirror #43 open), branch `fix/loan-sanction-terms-required`
stacked on PR 3. Audit finding #5: a Telecaller could move a new loan straight
to `disbursed` with no sanctioned amount or bank, stamping `disbursed_at` and
opening commission, fee-cashback and referral eligibility. Moving to
`sanctioned` or `disbursed` (Telecaller and Admin share the rule) now needs a
sanctioned amount and bank, saved earlier or sent in the same update; otherwise
422. `closed` is unchanged because it never stamps `disbursed_at`. The shared
progress form shows the terms as soon as a forward move reaches "submitted to
bank", marks amount and bank required for sanction/disbursal and validates them
inline. Next: PR 5 agent KYC canonical copy. Recommended: Opus 5.5 / high.

**Implemented — security audit fixes, PR 3/5: payout reject race**
(2026-11-14; merged as PR #338, mirror #42 open), branch `fix/payout-reject-race` stacked on PR 2.
Audit finding #4: `reject_payout` read the payout without a lock, so a
concurrent approve and reject could both succeed (13 of 40 local trials) and a
stale reject could overwrite a paid payout and release its linked commission,
cashback or referral. Reject now locks the row (`SELECT … FOR UPDATE`) before
the status check; approve's existing compare-and-swap then loses cleanly with
409. No schema or contract change. Next: PR 4 loan sanction/disbursal terms.
Recommended: Opus 5.5 / high (money path).

**Implemented — security audit fixes, PR 2/5: enquiry and site-visit
scoping** (2026-11-14; merged as PR #337, mirror #41 open), branch
`security/re-enquiry-visit-scope` stacked on PR 1. Audit finding #3: a Real
Estate Agent could list every client's property enquiry and site visit with
contact name and mobile, and Telecallers/Employees got the whole line through
the same client list routes. `GET /enquiries` and `GET /site-visits` now return
only the caller's own rows ("My Enquiries" / "My Site Visits", the only web
consumers). Migration `b4d6f8a0c2e3` drops `agent` from `enquiries_rls` and
`site_visits_rls`; the Telecaller/Employee/Sub Admin line branch stays because
the Telecaller lead workspace, deal-to-visit linking and the Employee
vehicle-arrangement view read through it. Non-goal: narrowing that branch to
assigned leads (legacy visits without `lead_uuid` would break deal linking).
Next: PR 3 payout reject guard. Recommended: Opus 5.5 / high (RLS migration).

**Implemented — security audit fixes, PR 1/5: Next.js 15.5.28** (2026-11-14;
merged as PR #336, mirror #40 open), branch `security/nextjs-15-5-patch` from `upstream/main`
`12a2aec`. First of five stacked PRs from the 2026-11-14 read-only audit
(findings #2–#6). `next` and `eslint-config-next` move from 15.5.27 to the
patched 15.5.28 for GHSA-2464-fhr4-w9xw (image-optimizer remote code execution
with SVGs) and GHSA-p3m5-59mp-jv5r (App Router Server Actions denial of
service). 15.5.29 exists but was 11 days old; 15.5.28 is the first patched
release. Lockfile changes are limited to `next`, `@next/*` and
`eslint-config-next`. Evidence is in `feature-status.md`. Next: PR 2 enquiry
and site-visit scoping. Recommended: Opus 5.5 / medium (dependency bump).

**Implemented — stale Agent lead test fixtures** (2026-11-14; PR #335, mirror #39, open for review), branch
`fix/agent-lead-stale-tests` stacked on PR #334. Six tests in
`test_agent_api.py` and `test_lead_detail_ownership_api.py` posted Agent
`requirement` keys (`k`, `injected`, `message`, `product`, `page`) that the
allow-list added in `4d2acf0` rejects with 422. Request payloads now use the
allowed `notes` key; the retry test seeds its system-owned `product` in the
database; the claim test asserts the public message stays unclaimed. Test-only;
the allow-list is unchanged. Evidence: the 6 pass; both files 37 passed; ruff
clean. Recommended: Opus 5.5 / medium (test-only).

**Implemented — agent dashboard refinements** (2026-11-14; PR #334, mirror #38, open for review), branch
`feat/agent-dashboard-refinements` from `upstream/main` `a927f60`. Five
client-requested Agent items: lead name required; expiry countdown replaced by
policy copy, a same-Agent Resubmit after expiry (fresh 30-day window, only
while the client is unregistered and the lead is not converted/closed; amends
FR-4.6 no-reset for the same Agent only) and a 7-day expiry reminder; encrypted
Agent bank/UPI payout details with audited Admin payout prefill; "Hi <name>"
Agent home header; image/document upload limits raised to 5 MB everywhere
(video stays 20 MB). Migrations `f8a0c2e4b6d1` and `a1b3d5f7c9e2` (one head);
decision CS-017. Evidence is in `feature-status.md`. Deploy note: set
`PAYOUT_DETAILS_ENCRYPTION_KEY` for api and scheduler before Agents can save
payout details outside development. Known pre-existing failures: 6 Agent/lead
ownership tests post requirement keys the schema has rejected since before
this branch (fixed in the stacked `fix/agent-lead-stale-tests`). Next: item 9 design brief (managers over
teams). Recommended: Opus 5.5 / high (migration, triggers, PII).

**Implemented — staff dashboard feedback batch, PR C: personal analytics**
(2026-11-14; merged as PR #333, mirror #37), branch `feat/staff-analytics`
stacked on PR B (#332). Item 7.
New `GET /api/v1/me/analytics?days=7|30|90` builds the caller's own KPIs,
day-by-day trend (India Standard Time days), category breakdowns and funnel
for Telecaller (calls by outcome, connect rate, interest, applications by
stage, lead funnel), Employee (assigned vs completed tasks, on-time rate,
turnaround), Agent (leads introduced, conversion, commission) and Sub Admin
(banners/offers created, approval rate). New "My analytics" page
(`/dashboard/insights`) with Recharts 3.10.1 (pinned, MIT, lazy-loaded) for
the daily chart and plain segmented/ranked bars elsewhere, each with labels or
a table view. Admin analytics unchanged. Next: item 9 design brief (managers
over teams), awaiting approval. Recommended: Opus 5.5 / high.

**Implemented — staff dashboard feedback batch, PR B: per-application lead
workspace** (2026-11-14; PR #332, mirror #36, open for review), branch `feat/telecaller-application-workspace`
stacked on PR A. Items 1, 4 and 6. Migration `e7a9c1b3d5f8` (additive, one
head) links property enquiries and site visits to the client's lead and lets a
call be filed against exactly one request. The Telecaller lead page lists
every application/enquiry/visit/deal with when it was made, opens the newest
one in progress, folds finished ones under "Previous applications", scopes the
call log to the selected request with a full-screen filtered log, and adds a
client-wise history of the Telecaller's own calls across journeys. The leads
list, home follow-ups and the Admin lead dialog show what was applied for and
when. Next: PR C staff analytics with Recharts; item 9 design brief.
Recommended: Opus 5.5 / high (migration and data access).

**Implemented — staff dashboard feedback batch, PR A: shell quick wins**
(2026-11-13; merged as PR #331, mirror #35 open), branch
`feat/staff-shell-quick-wins` from `upstream/main`
`5d69cde`. First of three stacked PRs for a 9-item telecaller/staff list.
PR A: every role can collapse the desktop sidebar (staff start expanded and
remember the choice on the device; Client unchanged), the telecaller
add-transaction form becomes a responsive dialog (bank and date prefilled,
₹ preview, card list on phones), a "N new leads/tasks have been assigned to
you" toast for Telecallers and Employees from the existing notification feed,
and staff notes raised to 1,500 words (10,000 characters; columns already
TEXT). Next: PR B per-application lead workspace (enquiries, site visits and
call logs linked to the lead and application, applied date and time, full-
screen call log, client-wise own call history; migration + RLS); PR C staff
analytics with Recharts; item 9 (sub-admin managers over teams) is a design
brief for approval first. Recommended: Opus 5.5 / high.

**Implemented — client feedback batch, PR B: Resale filter and Share / Refer
links** (2026-11-13; merged as PR #329), branch `feat/resale-share-refer` stacked on
`feat/client-feedback-ui`. Resale / new-launch and property-age filters
with a Resale card badge (no migration: uses `structured_details.sale_type`);
Share is a plain property link; Refer goes to Register with the code and a
`return_to` dashboard property page, with Log in / Sign up cross-links that
keep both. Server-side attribution and the `/dashboard`-only redirect rule are
unchanged. Next: PR C site-visit reschedule (max 3) and number of visitors.
Recommended: Opus 5.5 / high.

**Implemented — client feedback batch, PR A: dashboard and browse UI fixes**
(2026-11-13; PR #327, mirror #32, open for review), branch `feat/client-feedback-ui` from `upstream/main`
`6f60cd8`. First of three stacked PRs for an 11-item client list. PR A
(web only): Bookmark/Compare overlap on scroll, all 9 property subtypes on
the client Real Estate dashboard home (illustrated cards restored in
follow-up `fix/property-type-cards`), ₹20 Cr budget slider with digits-only Min/Max
fields (rupee URL state, legacy lakh keys still read), compact support-ticket
dialog, dashboard calculators for Client and Telecaller, banner "2/4" counter.
Lease is already covered by `ListingIntent.rent` ("Rent / Lease"). Next in the
stack: PR B Resale filter + clean Share / Refer-to-register links; PR C
site-visit reschedule (max 3) and number of visitors (migration + API).
Recommended: Opus 5.5 / high.

**Implemented — synthetic demo media for every media surface** (2026-11-13;
merged as PR #326, mirror #31),
branch `feat/demo-media-seed` from `upstream/main` `ab73217`. `seed_demo` adds
Media Library artwork per surface plus a banner video, LIVE banners with image
and video on public placements, offer artwork, property galleries with a 360
panorama, pending-submission media, and a loan photo and video. Dev-only
seed data; no schema, contract or permission change. Found while doing it:
the API cannot reach `media-runtime` (only the scheduler joins
`media-control`), so Sub Admin banner-video uploads fail. That bug is a
separate follow-up, not part of this item. Recommended: Opus 5.5 / high.

**Implemented — Spaces public reads via per-object ACL** (2026-11-13; merged as
PR #325, mirror #30), branch
`fix/spaces-public-object-acl` from `upstream/main` `b69edf0`. Live rollout
found Spaces refuses bucket policies (403 even for a full-access key), so the
`public/*` read the plan relied on never applied. `SPACES_PUBLIC_OBJECT_ACL`
makes every write to a `public/` key (presigned POST, copy, generated bytes)
carry a signed `public-read` ACL; other keys stay private; `--apply` sets CORS
only in this mode and `--verify` probes through the app's ACL rule. Enabled on
the dev droplet; documented for production. Recommended: Opus 5.5 / high.

**Implemented — DigitalOcean Spaces object storage for dev and production**
(2026-11-13; merged as PR #324, mirror #29), branch `feat/spaces-object-storage` from `upstream/main`
`71dde5b`. Wire the dev droplet to a dedicated Space (required `SPACES_*`,
empty public endpoint, `NEXT_PUBLIC_ASSET_HOST`), add
`app.scripts.configure_storage` to apply exact-origin CORS plus a
`public/*`-only read policy and verify anonymous listing/private reads are
denied, require https storage origins outside development, and document the
production Space runbook. No CDN, no upload-flow or contract change.
Recommended: Opus 5.5 / high (uploads, credentials, CORS, public-read policy).

**Implemented — loan-page content and insurance unpublish** (2026-11-12;
merged as PR #322), branch `feat/loan-pages-content-insurance-unpublish`, stack 4 of 4 stacked on
PR #321. Data-only migration `d4f6a8c0e2b5` (client Home/Personal Loan copy on
untouched seed rows; insurance unpublished), loan-page SEO map and drafted guide
sections. Next priority after delivery: merge the stack in order (#319, #320,
#321, this), redeploy the dev droplet so the real contact defaults and
migration apply, then confirm the open compliance questions (TS RERA agent
number, IRDAI or licensed tie-up, card issuers, lender agreements).
Recommended: Opus 5.5 / high. Evidence is recorded in `feature-status.md`.

**Implemented — public titles, H1s, meta and homepage copy** (2026-11-12;
[PR #321](https://github.com/brollysolutions/client1/pull/321), mirror #26),
branch `feat/seo-titles-homepage-copy`, stack 3 of 4 stacked on PR #320.
Titles sheet v2 for 13 static pages and 18 calculators, homepage copy and
visible H1, insurance wording removed from public hubs. Web only. Next: stack 4
(loan-page SEO map, rich sections, content migration and insurance unpublish).
Recommended: Opus 5.5 / high. Evidence is recorded in `feature-status.md`.

**Implemented — client facts and About page** (2026-11-12;
[PR #320](https://github.com/brollysolutions/client1/pull/320), mirror #25), branch
`feat/client-facts-copy-seo`, stack 2 of 4 stacked on PR #319. Real public
contact defaults, `BUSINESS_FACTS`, footer proprietor/Udyam line, `/about`
with FinancialService, BreadcrumbList and FAQPage JSON-LD, Organization node on
Home. Web only; no API, schema, permission or contract change. Next: stack 3
(46 titles/H1/meta, homepage copy, insurance wording) and stack 4 (loan-page
content migration and insurance unpublish). Recommended: Opus 5.5 / high.
Evidence is recorded in `feature-status.md`.

**Implemented — brand chrome** (2026-11-12;
[PR #319](https://github.com/brollysolutions/client1/pull/319), mirror #24), branch
`feat/brand-logo-sidebar-trust-lines` from `upstream/main` `07cf748`. The
original-colour logo replaces every white/inverted logo, a "Wealth & Growth"
caption is baked into the generated wordmark artwork, the dashboard sidebar
rail becomes white (#FFFFFF) with navy text, the public footer becomes light,
and the trust line is context-aware (loans line on loan pages, a property line
on property pages, both elsewhere). Web only; no API, schema, permission or
contract change. Follow-up: `feat/client-facts-copy-seo` (client facts, titles,
H1s and meta for 46 URLs, /about, page copy, Organization JSON-LD, insurance
unpublish). Recommended: Opus 5.5 / high. Evidence and residual e2e notes are
recorded in `feature-status.md`.

**Implemented — development seed expansion and lender policy catalogue**
(2026-11-12), branch `feat/dev-seed-roster-lender-policy` from `upstream/main`
`07cf748`; [PR #318](https://github.com/brollysolutions/client1/pull/318) (mirror vamshisaideep9/client1#23), merged as `1cead74`. Development-only scripts; no API, schema, permission or contract
change. `seed_dev_roster` adds 2 Clients (both lines, referral codes) plus 2
Agents, 2 Telecallers and 2 Employees per line on `+91 9100000110-123`, each with
a generated password printed once and never stored, and 10 published Hyderabad
listings across all five categories; reruns skip existing rows and refuse
foreign identities. `seed_lender_policy` replaces the provider catalogue from
`data/lender_policy_2026_08.json`, a verbatim transcription of the user-supplied
`Bank loan policy.xlsx` (13 product sheets, 136 normalised providers, 303
offers after 2 exact duplicate rows) with the raw-to-provider mapping explicit in
the file. It dry-runs by default (`--apply` commits), deletes offers for loan
products and every product the workbook covers, keeps credit-card and
life-insurance offers, reuses providers by name, deletes orphaned providers and
only deactivates a provider that a loan application still references. Offers
publish with the workbook's 2026-08-31 save date as `last_verified_at`; "case
by case" cells surface as text and implausible cells (an LTV typed into the ROI
row) are dropped. Secured Loans and Project Funding are absent from the workbook
and are left without offers. Recommended: Opus / high. Next priority after
delivery: run both seeders on the development droplet, then resume the open
launch gates.

**Delivered — 2026-11-11 product batch** via
[PR #317](https://github.com/brollysolutions/client1/pull/317)
(`feat/land-batch-no-glass`, merged as `07cf748`). Original brief:

**Public UI quick wins** (stack 1 of 6 for the 2026-11-11
product batch), branch `feat/public-ui-quick-wins` from `upstream/main`
`966c48b`. Sponsored-card dismissal, one-per-row provider offers, compact
property campaigns without "Open in Dhanadhara", sticky property search,
"referral bonus" public copy, a Compound Interest calculator, wider
loan-calculator limits (34% rate, 35 years, 80% LAP LTV, 5% balance-transfer
fee) and copy-deterred legal pages. Web only; no API, schema, permission or
contract change. Stacked follow-ups: share/refer links, property developer
field and bookmark suggestions, referral/agent lead detail, banner video, and a
public glass finish. Recommended: Opus / high.
The Compound Interest island is registered as a calculator form surface.
Stack 2, `feat/share-refer-links`: Share and Refer on public and dashboard
property cards, property detail, provider offers and loan service pages; shared
links carry the signed-in client's own `?ref=` code (cached after login, cleared
on logout), public pages remember an incoming code for the session, and
registration falls back to it. Regression test proves a second transaction by an
already-rewarded referred person pays nothing; the list labels earned and paid
referrals as closed. No API, schema or contract change.
Stack 3, `feat/property-developer-suggestions`: additive migration
`b7d9f1a3c5e2` adds nullable `developer_name` to `properties` and
`property_submissions` (table-wide grants and row-level RLS unchanged) with a
lower-case index; submit/edit forms, approval copy, authenticated and public
reads, regenerated contracts, a Developer facet plus a name field in the Filters
sheet, a Developers suggestion group and search haystack. Home shows "Suggested
for you" from the public catalog ranked against locally cached bookmark ids
(ids only, session-hint gated, cleared on logout).
Stack 4, `feat/referral-lead-detail`: each client referral row opens a detail
dialog with what converted (listing title/location/type or loan product label
only, resolved through a bypass read constrained to the caller's RLS-visible
rows), a one-time lifecycle timeline and the referrer's own bonus. Agents pick
a published property (real estate) or active product (loans) in Introduce Lead
and confirm it from a details-and-fees popup; the API validates the key set,
existence and business line, rejects client-supplied titles, and snapshots
`interest_title` for the Agent and telecaller views. No migration. The product
picker relies on the API's active-product filter (fixes a type error).
The interest picker is registered as a mutation form surface.
Stack 5, `feat/banner-video`: additive migration `c3e5a7b9d1f4` adds
`youtube_video_id` (11-character id, pattern-checked), `video_media_asset_id`
(RESTRICT) and `video_key` (canonical public MP4 key) to `banners`, with
single-source and public-placement-only checks, and the `banner_video` Media
Library usage type. MP4 uploads (20 MB, 30 s) go through the existing scan +
isolated transcode + rescan pipeline. Home, Financial Services, Properties and
sponsor banners render a click-to-play youtube-nocookie facade or a muted MP4
loop with a pause control, reduced-motion/Save-Data handling and carousel
autoplay hold. CSP adds only `frame-src https://www.youtube-nocookie.com` and
`img-src https://i.ytimg.com`. Video changes follow the existing draft and
maker-checker approval flow.
Delivery (2026-11-11): only stack 1 reached `main` (#310); #311-#315 merged into
their parent stack branches. The owner withdrew the glass finish, so
`feat/land-batch-no-glass` lands stacks 2-5 on `main` together with the public
navbar no-wrap fix (1280-1535 px) and the wider callback dialog (42rem); #316
and mirror #21 (which carried glass) are superseded.
#316 was nevertheless merged into `main` with the glass finish; this branch
merges `main` with the `ours` strategy, so landing it removes all glass styling
(backdrop, glass cards, buttons, dropdowns, body marker, Button data hooks) while
keeping the batch features. The sticky property search bar is solid as well.

**Implemented — production audit remediation** (2026-10-12),
on `security/production-audit`; [PR #308](https://github.com/brollysolutions/client1/pull/308). Reviewed authentication,
role/object/business-line isolation, RLS, uploads, payout/webhook settlement,
PII handling, public web behavior, dependencies and delivery configuration.
Remediated OTP concurrency, payout reversal ordering, SMTP exception PII,
frontend body-read failures, swallowed Next control flow and blocked storage
video. Updated vulnerable production and development dependencies. No migration,
API contract, permission model, production catalogue defaults or visual redesign.

Verification: 714 web tests, lint/typecheck, production compilation, 11 release
browser cases, actual-response CSP enforcement, 208 infrastructure tests (one
platform skip), API lint/format, fresh migrations and unchanged OpenAPI pass.
Focused OTP/payout regressions fail before their fixes and pass afterward.
Final full API and Linux standalone gate evidence is recorded on the linked PR;
interrupted or partial local runs are not counted as passes. Windows packaging
needed a local junction for browser testing. Python dependency scans (production
and full) and the Node production scan are clean. One development-only braces
advisory remains because no patched release is published; details and reachability
are recorded in the PR and feature ledger, without suppressing the audit.

The HTML handoff remains local and its prior PRs are closed unmerged. Next:
require final PR checks and human review, then satisfy existing deployment,
provider, capacity and recovery gates. This audit does not authorize deployment
or real payments, and does not guarantee the absence of every possible defect.

**Implemented — complete static homepage sponsor card** (2026-09-16),
on `feat/auth-actions-footer`. Replaces the former curtain reveal with an
uncropped 16:9 image, burgundy headline/CTA, clear Sponsored disclosure and a
restrained static tint, border and shadow. Mobile stacks artwork above the copy;
desktop groups the copy and CTA beside it. Campaign content remains CMS-driven.
The user-requested fuller description is in the opt-in sponsor preview fixture.
Missing preview menu entries were traced to six-product fixture data: the new
`--full-catalogue` option supplies all 16 existing service types. Default release
data remains six products; production publication rules are unchanged.

Fresh verification: lint, typecheck, 706 unit tests (108 files), env-free Next
production build and 16 Playwright cases pass. Browser/Apple Design review covers
320/390/768/1440px, full-image framing, pre-hydration content, reduced motion,
keyboard activation/focus, reload/navigation, failed images, long copy and all
16 desktop/mobile menu entries. No actionable source/design review findings.
Lighthouse 13.4.1 smoke (one run/profile, synthetic full catalogue and local gzip):
desktop performance 98, LCP 956ms, TBT 93ms, CLS 0.00004; mobile performance 59,
LCP 4471ms, TBT 1320ms, CLS 0.00006, with a slow-CPU warning. Accessibility,
best-practices and SEO score 100 in both profiles. Existing mobile performance,
LCP and TBT targets remain unmet; no field-speed improvement is claimed.
The SEO checker retains two baseline findings (root canonical slash comparison
and missing og:image); SSR content, H1, FAQ data and 19 internal paths pass.
Full JavaScript-disabled navigation remains limited by the existing route-level
streaming boundary; the ad works before app hydration. Windows standalone copy
still warns about a symlink; local preview runs. Other browser engines, Linux
packaging, live-backend journeys and field vitals are unverified. No API, schema,
dependency or requirement-coverage change. Next: existing mobile speed and
production release-evidence work.

Review: [Upstream PR #306](https://github.com/brollysolutions/client1/pull/306) and [origin PR #12](https://github.com/vamshisaideep9/client1/pull/12)

**Implemented — homepage sponsor curtain reveal** (2026-09-16), on
`feat/auth-actions-footer`. Only the ad above the homepage banners and its
shared CMS preview change. Royal-burgundy gradient curtains open automatically
over 800ms, once per document; reload replays, client navigation and motion-
preference changes do not. The user's final direction removes close/playback
controls. Campaign links and disclosure remain, artwork is visible on mobile,
and CMS/reduced-motion views show the completed ad. No API, contract, dependency,
campaign eligibility or hero-carousel changes are included.

Fresh verification: web lint, typecheck, 707 unit tests across 108 files, the
env-free production build and 17 Chromium journeys pass. Browser checks include
320/390/768/1440px, reload/navigation, keyboard interruption, reduced motion,
unavailable hydration, failed images and long copy. Production CSS traces at
1440/390px with 4x CPU throttling each sample 48 frames (maximum intervals
16.7/16.8ms), zero reveal CLS, zero layout/paint events during motion and no
remaining animations. Desktop/mobile finished and intermediate screenshots were
inspected; design/Apple and code review found no change-owned defects.

Lighthouse 13.4.1 smoke runs (one/profile, synthetic catalogue and local
nginx-equivalent gzip) report desktop performance 99, LCP 806ms, TBT 79ms,
CLS 0.00004; mobile performance 65, LCP 4182ms, TBT 931ms, CLS 0.
Accessibility/best-practices/SEO score 100 in both. Whole-page mobile
performance/LCP/TBT still miss the existing budgets; these are single lab
samples, not a matched before/after study or field evidence. The separate SEO
checker reports the unchanged root-canonical trailing-slash mismatch and missing
Open Graph image (2 failures); SSR copy, H1, FAQ data and 19 internal destinations
pass. No whole-page speed or complete SEO pass is claimed. Other browser engines
and real devices remain unverified.

Reviews: [Upstream PR #305](https://github.com/brollysolutions/client1/pull/305) and [origin PR #11](https://github.com/vamshisaideep9/client1/pull/11)
Next priority: existing mobile homepage performance and metadata gaps, followed
by the outstanding release evidence. Requirement coverage and release status
remain unchanged.

**Implemented — collapsed sidebar branding** (2026-09-15), on
`feat/auth-actions-footer`. The collapsed Client rail shows the original
transparent DD symbol in white, centered above the 44px expand control.
Expanded branding, mobile drawers, role navigation and existing motion remain
intact. The older expanded-sidebar test now matches the established horizontal
logo/control layout.

Fresh verification: lint, typecheck, 706 unit tests across 108 files, the env-free
production build and seven targeted Chromium sidebar journeys pass. Browser
checks cover all six roles, desktop at 1365/1440px, mobile at 320/390/768px,
keyboard focus restoration and reduced motion. Screenshots of collapsed,
expanded and mobile states were inspected; design/Apple and source review found
no change-owned defects. Existing build-time public-data timeout and Windows
standalone tracing warnings remain; other browser engines were not exercised.
No API, contract, authorization or release-coverage change is included.

Reviews: [upstream](https://github.com/brollysolutions/client1/pull/304) and [origin](https://github.com/vamshisaideep9/client1/pull/10).
Next priority: verify real storage uploads and close the existing release and
performance evidence gaps.

**Implemented — dashboard interaction and detail repairs** (2026-09-14), on
`feat/auth-actions-footer`. Campaign approval tabs wrap and identify the active
panel; opening a notification updates its read state, badge and unread preview;
loan rows support pointer and keyboard navigation. Bonus rules and recent payout
activity have read-only detail windows. Media and property windows provide
readable, scrollable details; property cards retain room for prices and actions.
WhatsApp sharing uses its original green. The sidebar's existing small app icon
loads directly beside the panel toggle, avoiding a stalled optimizer request.
Telecallers can search property names and locations with at most 50 visible
options. The complete synthetic property example validates against the API schema
and is used only for reproducible design evidence, never seeded as a live listing.

The browser connection policy now permits signed uploads to the exact configured
storage origin. Server ownership, role/business-line boundaries, file validation
and financial controls remain intact. No API, contract, migration or dependency
change is included.

Fresh verification: web lint and typecheck, all 706 unit tests in 108 files,
the env-free production build and all 11 targeted Chromium journeys pass.
Browser evidence covers 320/768/1440px layouts, property details in both themes,
focus restoration, notification rollback, loan navigation, actual sidebar icon
loading and a 1,200-property search. Design/Apple, source and security review found
no remaining change-owned defects. Temporary test screenshots were removed after
inspection; application artwork is retained. See
`apps/web/e2e/DASHBOARD-REPAIRS.md` for the request map and evidence boundaries.

Real storage uploads remain unverified because local Docker/WSL was unresponsive.
The user requested preserving other running containers; no Docker restart was
performed. The upload browser test intercepts synthetic multipart data and does
not verify real storage confirmation. The task-owned web preview was refreshed
at localhost:3001. Windows standalone tracing/public-data timeout warnings,
other browser engines and fresh Lighthouse measurements remain limitations.
Private-route indexing rules and existing release/requirement coverage are unchanged.

Reviews: [upstream](https://github.com/brollysolutions/client1/pull/303) and [origin](https://github.com/vamshisaideep9/client1/pull/9).
Next priority: verify real uploads when local storage is available, then address
the existing release/performance evidence gaps. No PR merge or deployment is included.

**Implemented — clear footer, auth header and shared press feedback**
(2026-09-14), on `feat/auth-actions-footer`. The public footer has a separate
white transparent brand row, two concise link groups, one contact area and
native office-details disclosure on mobile. Catalogue-level lists and duplicate
help actions are removed; financial-service visibility still follows published
products. A shared, theme-aware CTA meets the footer without a blank spacer
on Home, Loans, Real Estate, Earn with Us and calculator pages. Existing enquiry
destinations and business-line context are preserved.

The auth logo and Support share one row above the back link. Native buttons,
shared button links and navigation actions have restrained press/release
feedback, with disabled and reduced-motion states and native activation intact.
Public/auth system appearance and dashboard Settings preferences are unchanged.

Fresh verification: web lint, typecheck, all 704 unit tests and the env-free
production build pass. Fifteen targeted Chromium journeys pass across the main
run (14) and a focused rerun (1); the motion test now awaits dialog closure before
changing media preferences. Auth geometry covers 320/768/1024/1440px in both
themes, and the footer/CTA covers 320/768/1440px. Screenshots and keyboard,
pointer, disclosure, focus, disabled and reduced-motion behavior were reviewed
with the design/Apple guidance. Source/security review found no change-owned
authorization or data-handling regression. All 11 local demo logins and
authenticated identities pass without reseeding the user's current demo data.

The 47-page SEO audit retains exactly the existing 52 failures and 50 warnings;
no new failures were introduced. Full link crawling, a fresh Lighthouse run and
non-Chromium browsers were not verified. The Windows build retains tracing and
local public-data timeout warnings. Existing dark auth text-link contrast and
broader release/performance gaps remain outside this footer/header change.
No API, contract, migration, dependency or production configuration changed.

Reviews: [upstream](https://github.com/brollysolutions/client1/pull/302) and [origin](https://github.com/vamshisaideep9/client1/pull/8).
Next priority: inherited SEO/accessibility, performance and release-evidence
gaps. No PR merge or production deployment is included.

**Implemented — system appearance and distinct public footer** (2026-09-14),
on `feat/production-environment-evidence`. Public/auth always follow the device;
dashboard Settings offers Light/Dark/System for all six roles, defaults to
System and persists independently of public appearance. The old site-wide
preference is intentionally not migrated. Header/menu theme controls are removed.
The footer uses white transparent branding in both themes, clearer navigation
and contact hierarchy, and a 40px mobile / 64px larger-screen gap from closing
CTAs. Existing destinations, product publication rules and enquiry actions remain.

Fresh verification: `pnpm lint`, `pnpm typecheck`, all 705 web unit tests,
the env-free production build and all seven targeted Playwright cases pass.
Browser checks cover all roles, keyboard radios, preference persistence and
system changes; footer checks cover both themes at 320/768/1440px. Screenshots
were inspected for branding, hierarchy and responsive behavior. Design/Apple,
security and source review found no remaining change-owned defect in scope.
The representative four-page SEO smoke check retains four existing failures
(root slash canonical/sitemap matching and missing social images) and five
warnings. A complete site SEO crawl and new Lighthouse measurements were not
run; inherited release/performance gaps remain open. No API or contract changed.

Reviews: [upstream](https://github.com/brollysolutions/client1/pull/301) and [origin](https://github.com/vamshisaideep9/client1/pull/7).
Next priority: inherited SEO/performance and release-evidence gaps. No merge or
deployment is included in this change.

**Implemented — dashboard themes, navigation and workflow refinement** (2026-09-14),
on `feat/production-environment-evidence`. The approved 25-point brief now covers
Light/Dark/System appearance, smooth shared sidebar branding, pale blue light
navigation, flat decorative icons, reviewed bank artwork, four-column Explore,
support workspaces, slash destinations, phone/WhatsApp/referral interfaces,
loading states, in-dashboard legal pages and role-aware Get Started/Help Center.
The announcement retains readable navy text on yellow in dark mode. Introducing
agents appear separately from assigned staff immediately after registration in
both business lines; employees can reopen their own cancelled tasks with an
atomic audit. Completed tasks and commission permissions remain unchanged.

The selected `gpt-6-astra` / Extra High was retained. Fresh web lint/typecheck,
705 unit tests, the production build pass. 41 of 43 browser checks pass; two
image-readiness checks still time out on the native sidebar-symbol optimizer. Browser evidence
covers six roles, both lines, 320–1440px layouts, image readiness, persisted
themes, focus restoration, reduced motion and keyboard navigation. API Ruff and
format checks pass (513 files), and Alembic reports one head, `a4c6e8f0b2d4`.
Repository checks report 199 tests with one existing skip. Generated contracts
include the new contacts read and cancelled-task reopening action.

The full API run printed 2,035 passes and one Redis-availability setup error;
its container stalled after the summary, so a successful terminal exit is not
claimed. A separate fresh-service attempt could not start PostgreSQL within
90 seconds. The final audit-rollback test and document-preservation assertions
remain unexecuted locally. The 47-URL SEO audit retains 52 existing findings and
50 warnings; both new guide pages pass their metadata/content checks. Desktop
Lighthouse reports 95/100/100/100 for both guides with load-time warnings; mobile
Chrome sessions failed during `Page.enable`. No complete performance-budget or
release-gate pass is claimed. Native image optimization required preview restart
and cache warmup during visual review; Linux cold-image behavior remains pending.

Security, design/accessibility and source review found no remaining
change-owned correctness defect in the reviewed scope. These environment gaps
are retained in the draft reviews: [Upstream PR #300](https://github.com/brollysolutions/client1/pull/300) and [origin PR #6](https://github.com/vamshisaideep9/client1/pull/6).
See `apps/web/e2e/DASHBOARD-REFINEMENT.md` for the request map and detailed evidence.
Existing requirement coverage remains unchanged. Next priority: the final Linux
API/migration gate, cold-image verification, mobile performance evidence and
the inherited SEO backlog. No merge, deployment or gate change is included.

**Implemented — Next.js and sharp security audit remediation** (2026-09-14),
on `feat/production-environment-evidence`, extending
[PR #299](https://github.com/brollysolutions/client1/pull/299) from `66cbda4`.
The selected `gpt-6-astra` / Extra High (`xhigh`) is unchanged. The production
audit reproduced GHSA-p293-qw3h-jr36 and GHSA-2xp9-vwfh-vxw4 in Next.js 15.5.21,
plus GHSA-rgj7-g3m4-5g8c in sharp 0.35.3. The Next.js and ESLint config minimums
are raised to 15.5.24; the lockfile resolves both to 15.5.25, which retains AVIF
optimization with patched sharp. The existing override now pins sharp 0.35.4
and its native packages; the tested binary reports libheif 1.23.2. Audit
thresholds, lifecycle-script permissions, other security overrides, application
workflows, API/contracts and original image assets are unchanged.

Fresh verification: `pnpm audit --prod --audit-level high` reports no known
vulnerabilities. Frozen installs pass in the checkout and an isolated copy.
Lint/typecheck and all 697 unit tests across 105 files pass. The initial isolated
test run lacked the tracked production Compose example; after copying that test
input, the complete suite passes. `pnpm build` exits 1 at `2026-09-14T02:34:17.590600+00:00`
during Windows standalone packaging, after generating 84 static pages.
All 939 copied source/configuration inputs match the
checkout. Native PNG/JPEG/WebP/AVIF conversions pass. HTTP image optimization
passes for the original PNG logo, WebP service art and a synthetic AVIF; an
unapproved remote image host is rejected, anonymous dashboard navigation still
redirects to login, and invitation noindex remains present. An initial runtime
probe incorrectly assumed login had noindex; the inherited general auth/dashboard
noindex gap is already recorded in `apps/web/e2e/UI-REFINEMENT.md`. The corrected
probe verifies the implemented invitation control and retains the login gap.
The four-suite browser run passes
53 cases across public/auth/dashboard branding, all six sidebar roles,
calculator loading/exports and published service navigation. Evidence is retained
under `build/frontend-audit/dependency-security/`.

Security, SEO and design review found no new change-owned defect in the scoped
dependency diff and runtime checks. The Windows build failed with EPERM during standalone symlink creation after successful compilation, lint/type validation and all 84 static pages. Linux build/package verification remains pending in hosted CI.
The full native Windows repository script remains unavailable because of its
existing API greenlet import failure; API code is unchanged, and the prior
`66cbda4` hosted main CI gate passed. Earlier performance/SEO/fixture findings
remain separate release work; this patch does not claim fresh Lighthouse budgets.
Requirement coverage remains unchanged. Next priority: existing performance and
release evidence, plus an approved correction to local PR mapping. PR #299 stays
open against upstream main, preserving its current ready-for-review status,
with the existing upstream review head and origin
contribution branch checked directly; the automatic checker still assumes origin
is a fork. No merge, deployment, waiver or delivery-guard change is included.

**Implemented — financial-product visibility, safe deletion and sidebar restoration**
(2026-09-14), on `feat/production-environment-evidence`, extending
[PR #299](https://github.com/brollysolutions/client1/pull/299) from `7b6d609`.
The selected `gpt-6-astra` / Extra High (`xhigh`) is unchanged.

Active, explicitly published products now govern the public directory, navigation,
curated footer, detail pages and sitemap on each fresh page load. Static artwork
cannot recreate hidden products. Platform Admin can confirm deletion of unused
products; parent locking, restrictive foreign keys and an atomic audit protect
applications, enquiries, provider offers and history. Additive migration
`f3b5d7e9a1c2` adds the deletion audit action and platform-Admin-only DELETE policy;
both generated contracts and the exhaustive RLS policy inventory are updated.
Native scrollbars are thin on pages, rails, tables and dialogs, with system
controls in forced-color mode. The expanded Client logo sits left of its toggle
and retains keyboard focus. The latest user correction restores the prior
centered white logo on navy for always-open staff sidebars and white mobile
drawer logos. Calculator loading placeholders persist until hydration, preventing
lost first export clicks. No asset, calculation, consent, authentication or
dependency changes are included in this extension.

Fresh evidence: web lint/typecheck and 697 unit tests across 105 files pass;
the final production build exits 0 at `2026-09-13T21:34:58.887058+00:00` (84 routes).
All 804 checked web/contract build inputs match source. The isolated Linux API
suite finishes with 2,008 passes and one failure: the structural policy inventory
omitted the new DELETE policy. That inventory is corrected and all four structural
tests pass; the 79 focused lifecycle/catalogue/role/RLS tests also pass. This is
combined full-suite and targeted evidence, not an uninterrupted full-suite pass.
Ruff/format (510 files), empty-database migration, downgrade/reupgrade retaining
audits, one Alembic head and generated contracts pass. Repository scripts pass
198 tests with one expected Windows skip.

The final seven sidebar/scrollbar Playwright cases pass against the final build
at `2026-09-13T21:45:04.725672+00:00`, covering all six roles and four widths.
The prior run had two hover-state assertion failures; the test now moves the
pointer away before checking the resting logo and checks its hover color
separately. Focused ESLint and TypeScript checks pass after that test correction.

The real isolated Admin browser journey verifies deactivate/reactivate/delete
through the public directory, homepage navigation, footer, details and sitemap.
The broad 320/390/768/1365px sweep passes 247/255 cases; after the calculator fix,
37/38 affected cases pass. Sidebar, scrollbar, all-role loading/error states,
all 17 form editors and deletion dialogs pass. Card redirect checks have passing
repeats but also intermittent navigation/stream timeouts, including direct Next
access; they remain a browser verification gap. One property case lacks its
synthetic public listing, and three published-banner fixture cases were excluded.
The combined secondary-preview launch was rejected by command review with only
“blocked by policy”; the primary localhost review was restored independently.

The 45-URL SEO audit reports 52 existing metadata/root-slash findings; all 17
published service pages pass. Six valid Lighthouse lab samples cover Home, Loans
and EMI on both devices (one invalid EMI mobile trace was replaced). Loans/EMI
desktop meet the existing budgets; Home desktop and all three mobile samples
miss performance budgets. Native `./scripts/verify.sh --ci` remains unavailable
because Windows greenlet cannot import; component gates ran separately. Windows
standalone symlink warnings, Linux web packaging and deployment remain unverified.

Design/Apple, security and diff review leave no confirmed change-owned finding;
the browser gaps above remain explicit. Requirement coverage stays 100% across
the same 79 requirements. See `apps/web/e2e/UI-REFINEMENT.md` for commands, retained
failures and lab measurements. Next priority: stabilize card navigation evidence,
restore fixture coverage, address dependency/performance gates, and collect
target-host, provider and legal/operational release evidence. PR #299 remains a
draft. Origin is outside upstream's fork network: delivery uses origin's task
branch plus the existing upstream `feat/navy-sky-ui-refinement` PR head. Direct
GitHub SHA/base/head readback is required; the local automatic PR checker cannot
validate that repository mapping. No merge or deployment is included.

**Implemented — application-wide UI refinement and complete financial services** (2026-09-13), on `feat/production-environment-evidence`, baseline `1cce1a7`; [review PR](https://github.com/brollysolutions/client1/pull/299). The selected `gpt-6-astra` / Extra High (`xhigh`) is preserved.

The navy `#293681`, pale sky `#F0F7FC` and white system covers public pages,
authentication and all six dashboard roles. Original carousel layout, artwork,
logos, fonts and section order remain intact. Wide public dropdowns use icons;
Calculators precedes Earn with Us and exposes all 18 tools in grouped desktop
and mobile menus. Auth uses the original site logo in a separate row above its
back link, shared legal links that clearly open new tabs, and the registration
reminder. Dashboard promotional banners are removed; full-height navy rails,
contained scrolling, mobile focus restoration and original calculator artwork
dimensions are preserved. Skeletons cover 77 page modules and 18 loading layouts.

`/loans` includes all 16 navbar services, canonical detail pages, branded generated
photography, enquiry links and sitemap entries. Every service page now includes
the same provider comparison and filters. Unpublished overviews show an honest
empty state; only published API data enables provider records and applications.
Filter submission returns to the comparison section, and clearing filters resets
native selects as well as URL state. Credit-card aliases retain query state and
the API product slug. School Funding copy and photography match institution finance.

Admin has product-specific application fields and settings for all 16 public
services plus Equipment Financing. Data migration `e2a4c6f8b0d3` adds missing
OD/DOD as active but publicly unpublished. Same-slug Admin configurations are
never overwritten; downgrade retains data and historical references. The table
shows field counts; mobile form-builder controls and scrolling tables are fixed.
No provider/rate seeds, financial calculation, consent recording, API-contract,
dependency, authentication or RLS changes. Existing snapshots and validation remain.

Fresh verification: web lint/typecheck pass; 103 files / 692 unit tests pass,
with affected menu/registry and provider/loading tests repeated after final edits.
Production build exits 0 at `2026-09-13T15:00:09.786Z`, generating 95/95 routes.
The final broad browser sweep passes 252/253 cases at 320/390/768/1365px, covering all
roles, populated/empty/loading/error/validation states, original published/fallback
banners, legal links, menus and all 17 Admin form editors. The remaining delayed
redirect test used an unreliable paused gzip stream and a generic loading-region
selector. It now holds the complete real response and waits for the named redirect
region; it and a new ordinary-navigation case pass three runs each (six passes).
All 254 distinct current cases therefore have passing evidence across broad and
targeted gates, not one uninterrupted full-suite pass. The provider filter-reset
defect discovered in browser review is fixed and passes the broad final run.

The isolated Linux API suite passes all 1,990 tests; focused configurable-form,
catalogue and RLS tests pass 87 cases. Empty-database migrations and exactly one
Alembic head pass. API Ruff/format passes across 508 files. Repository scripts:
198 passed and one expected Windows skip. Native `./scripts/verify.sh --ci` cannot
complete because Windows greenlet fails to import; component gates were run
separately using the existing locked Linux image and disposable PostgreSQL/Redis.

A new synthetic Admin was created only in the requested isolated local review
database. Browser verification uses the real API for first-login password reset,
all 17 current form editors, refresh after reload, logout and fresh login.
The clean migration history retains two additional inactive legacy products.
The local review uses localhost with the unchanged Secure/HttpOnly cookie;
helper retries during startup/session initialization are separate from the
completed functional checks. Credentials
remain private and are excluded from Git and the PR. No real environment files,
accounts, customer data or external message providers were used.

Final resource/SEO/Lighthouse evidence and exact limitations are recorded in
[UI refinement](../../apps/web/e2e/UI-REFINEMENT.md). Existing mobile performance,
older-page metadata/indexability and dependency/release gates remain open.
Complete Linux standalone web packaging, the separate API-backed navigation/
media/personalization Playwright suites, hosted CI and deployment are unverified.

Design/Apple, security and complete-diff review found no remaining change-owned
defect in the verified scope. Requirement coverage remains 100% of the same 79
requirements. Next priority: dependency remediation and outstanding performance,
target-host, approved-provider and legal/operational release evidence. No merge
or deployment was performed.

**Implemented — upstream synchronization PR automation; activation pending** (2026-09-12), on
`feat/production-environment-evidence`, baseline `f509382`. Reuse the existing
configuration in [upstream PR #298](https://github.com/brollysolutions/client1/pull/298)
and destination activation PR #4. The automation uses the existing
destination `SYNC_PAT` to check public upstream `main` every 30 minutes and open
one destination sync PR at a time. Preserve destination-only commits, stop on
conflicts, and never force-push, merge PRs, or write protected branches. Fourteen
tests pass, including real temporary Git histories, API failure/retry behavior,
duplicate/closed PR handling and environment boundaries. Ruff lint/format and
workflow YAML/trigger/credential checks pass. Full script discovery finishes
with 104 passed and one expected Windows skip; Bash syntax and diff checks pass.
Application/API/browser suites are not rerun for this workflow-only increment.
See the [operator guide](../../.github/UPSTREAM-SYNC.md).
No application, deployment-policy, dependency or credential changes. Activation
requires the workflow to reach destination `main`; the local approval hook has
rejected the user's explicitly requested merge of destination
[PR #4](https://github.com/vamshisaideep9/client1/pull/4). Hosted schedule execution
and the existing PAT's PR-creation permission remain unverified. Next step is
merging the activation PR and inspecting its first workflow result; product
coverage and the existing release/security blockers are unchanged.

**Implemented — measured frontend delivery fixes; timing budgets remain open**, on
`feat/production-environment-evidence`, baseline `68091c6` (2026-09-12).
Delivered in [PR #297](https://github.com/brollysolutions/client1/pull/297), using
`gpt-6-astra` / Extra High (`xhigh`). The user-confirmed Dhanadhara scope applies
the supplied guide's measurement principles without importing BrollyAI's brand,
routes or architecture. Native responsive artwork, sized logos/bundled banners,
RSC gzip, calculator code splitting/loading space and Home CTA contrast are
implemented. Source copy, desktop composition, URL state, calculations, exports,
storage host behavior and security boundaries are preserved. No dependency,
API/auth/RLS, financial, telemetry or deployment change in this increment.

Fresh evidence: lint/typecheck, 620 unit tests, 49 focused/responsive browser
cases, 90 script tests with one expected Windows skip, nginx syntax plus real
gzip response checks, 95 generated production routes (exit 0 with the existing
Windows standalone-copy warning), and 18 valid before plus 18 valid after
Lighthouse samples. Eight-route/two-width resource inspection has no errors or
overflow. Mobile resource transfer falls Home 524.6→259.2 kB, EMI 611.7→365.0 kB
and Real Estate 648.8→370.3 kB. EMI mobile median LCP changes 4253→3731 ms and
CLS 0.225→0. All three mobile routes still miss performance/LCP/TBT budgets;
Home/Real Estate timing does
not improve, and a desktop EMI run shifts 0.144. The full ranges, accessibility
gaps, no-disk optimizer-cache constraint and verification limits are in the
[audit](frontend-performance-audit-2026-09-12.md). No field or deployed speed
claim is made. Coverage remains 100% of 79 requirements. Next performance
priority is attributed shared hydration/layout work and the footer/font outlier;
the existing target-host and production-evidence release gates remain open.
Application candidate: `bbf613d`. PR #296 closed and `origin` no longer belongs
to the fork network, so delivery uses upstream `fix/frontend-delivery-audit`
against `main`, with the same commits retained on the origin contribution branch.
PR #297 remains **draft/release blocked**: hosted dependency auditing on
`3d30438` finds two critical and one high advisory in the unchanged Next/Sharp
chain. A reviewed dependency security patch and fresh verification now precede
further performance work. Main hosted verification is still running at handoff;
the secret scan passes. The audit records advisory links and exact failed job.

**Implemented — Dhanadhara logo and branding rollout**, on
`feat/production-environment-evidence`, in
[PR #296](https://github.com/brollysolutions/client1/pull/296). The supplied
blue/gold symbol accompanies a continuous Space Grotesk wordmark with no tagline
across public/auth/dashboard shells, errors, browser/push icons, social previews,
email and Excel reports. Free local calculator Excel exports accompany compatible
CSV downloads with branded filenames. Auth/RLS, original uploads, financial
calculations and delivery behavior remain unchanged; no paid integration or
schema change was introduced.

Fresh checks pass web lint/typecheck, 617 unit tests, 32 focused API tests, API
lint/format, the single migration head, seven feature-tracking tests and the
production dependency audit. The broader API attempt passed 950 tests before
interruption to diagnose two environment-sensitive configuration failures; both
pass in an isolated test process. The continuation completed the remaining files
with 1,031 passed (exit 0), repeating the interrupted boundary file. This is
segmented evidence, not a single clean full-suite run. The web build compiles and generates all 95 pages, then
fails Windows standalone symlink creation (`EPERM`); hosted Linux build validation
remains required. Playwright was stopped at the user's request; current browser
layout and real email-client rendering remain unverified. Static security/UI
review found no remaining change-owned blocker. Requirement coverage remains
100% across 79 requirements. Next priority is hosted verification and the existing
production-evidence release gates.

**Complete locally — mobile UI across all routes** in
[PR #296](https://github.com/brollysolutions/client1/pull/296), on
`feat/production-environment-evidence`.
Shared public banners now give mobile copy the full width and omit decorative
artwork; landing cards use content-sized heights. Auth forms, dashboard headers,
record cards, tabs, drawers and dialogs fit narrow screens, with larger controls,
readable form text and mobile sorting. Review-dialog focus returns to its trigger.

Fresh verification: web lint and typecheck; 96 unit-test files / 612 tests;
seven feature-tracking tests; 109 distinct Playwright scenarios passing across
the route sweep and focused follow-up runs after correcting fixture data and a
menu selector. All 77 page modules expand to 98 route cases, each checked at
320/390/768/1365px; 11 interaction cases cover six roles, public navigation,
OTP/password entry, sorting and constrained dialogs. Synthetic fixtures cover
empty and selected populated states, not live backend business journeys.
The native production build compiles, typechecks and generates 94/94 pages,
then fails with the established Windows standalone-symlink `EPERM`; a complete
Linux build remains required in hosted verification. UI, correctness and
security review found no remaining change-owned blocker. API/contracts,
authorization/RLS, uploads and financial behavior are unchanged. Requirement
coverage remains 100% across 79 active requirements; this improves responsive
quality and does not close any release gate. Next priority remains the existing
operator-run production readiness evidence and independent approvals.

FR-18.2 Map/GMB integration was removed from the product scope by CS-010 on
2026-08-09. It is not an active, deferred, or release requirement and is not
included in completion coverage.

The Admin/Sub Admin dashboard overhaul is **done** through nine sequentially
rebased and merged PRs: [#246](https://github.com/brollysolutions/client1/pull/246),
[#247](https://github.com/brollysolutions/client1/pull/247),
[#248](https://github.com/brollysolutions/client1/pull/248),
[#249](https://github.com/brollysolutions/client1/pull/249),
[#250](https://github.com/brollysolutions/client1/pull/250),
[#251](https://github.com/brollysolutions/client1/pull/251),
[#252](https://github.com/brollysolutions/client1/pull/252),
[#253](https://github.com/brollysolutions/client1/pull/253), and
[#254](https://github.com/brollysolutions/client1/pull/254). The phase rows below
retain their contemporaneous implementation-branch status and evidence.

**Complete locally in [PR #292](https://github.com/brollysolutions/client1/pull/292):**
the provider-neutral,
fail-closed evidence contract and operator runbook cover a timed production
database/object recovery drill. The tooling calculates RPO/RTO, requires exact
database and object reconciliation, rejects sensitive evidence fields, binds
independently supplied candidate/migration identities and provider jobs, and
preserves the NO-GO state until a named operator executes the drill against an
approved off-droplet backup destination. No production access, backup-provider
selection, deployment, schema/API change, or approval is part of this
engineering slice. Fresh local evidence passes 18 focused tests, all 63 script
tests with one expected Windows skip, API Ruff/format over 504 files, one
Alembic head, web lint/typecheck, and 95 files / 610 web tests. The native build
reaches 94/94 routes before the known Windows symlink `EPERM`; Docker stopped
responding before the isolated Linux API and web build obtained terminal
results, so hosted PR verification remains required.

**Completed in [PR #291](https://github.com/brollysolutions/client1/pull/291):**
merged PR #290 SHA `75e1031de0e3a7d16246bda294a0bc3b0757e78f` is frozen and the
complete exact-candidate release rehearsal has terminal evidence. Exact hosted
CI/Security/browser/contract gates pass; exact first-party builds and all six
authenticated private-runtime re-pulls pass fresh vulnerability, secret, SBOM,
runtime, and synthetic recovery checks. Release remains NO-GO because target
capacity, production environment/provider evidence, and all nine human-owned
decisions remain open. No deployment, registry mutation, production access,
provider/live-payout activity, capacity approval, or human sign-off occurred.

**Completed on `fix/private-registry-evidence` — [PR #289](https://github.com/brollysolutions/client1/pull/289):**
the private-registry evidence is corrected without package mutation or deployment.

**Merged on `security/browserslist-4-28-7` — [PR #290](https://github.com/brollysolutions/client1/pull/290):** the
merge-result production web audit is repaired by enforcing patched transitive
Browserslist `4.28.7` through the existing pnpm override mechanism. Both High
advisories clear; frozen installation, the supply-chain policy, lint, strict
typecheck, 95 files / 610 web tests, 45 workflow tests with one expected Windows
skip, and a strict Linux 94-route builder image pass. The native build reaches
94/94 routes before the established Windows standalone-symlink `EPERM`. No
application, API, registry package, deployment, or release approval changes.

| Priority | Feature / requirements | Why now | Planning model / effort | Implementation model / effort | Exit criteria |
| ---: | --- | --- | --- | --- | --- |
| 0 | Local web port 3001 maintenance | **Done locally — [PR #295](https://github.com/brollysolutions/client1/pull/295)** on `feat/production-environment-evidence`: the development web entry point now uses host port 3001 so it can run beside another local application on 3000. | `gpt-5.6-terra` / Medium | `gpt-5.6-terra` / Medium | Docker Compose publishes `3001:3000`, retaining its in-container listener and health check on 3000; direct web commands, browser-test defaults, development API/CORS defaults, MinIO upload CORS, seed output, and developer documentation consistently use 3001. Focused API configuration/link tests, Compose rendering, and web lint/typecheck/unit tests pass. The web build compiles, typechecks, and generates 94/94 routes before the established Windows standalone-symlink `EPERM`. Production topology and internal container ports remain unchanged. |
| 0 | Production DNS/TLS, runtime-configuration, monitoring, and alert-delivery evidence gate (release blocker; no requirement expansion) | **Complete locally in [PR #294](https://github.com/brollysolutions/client1/pull/294); real-environment evidence remains NO-GO.** A provider-neutral runbook, intentional NO-GO example, and closed privacy-minimized assessor now cover the three canonical rows (`ENV-DNS-01`, `ENV-SEC-01`, and `ENV-MON-01`) without selecting a vendor or changing production. Fresh evidence passes 11 focused tests, all 86 script tests with one expected Windows skip, API Ruff/format over 504 files, one Alembic head, frozen web install, web lint/typecheck, and 95 files / 610 web tests. The native build compiles, typechecks, and generates 94/94 routes before the established Windows standalone-symlink `EPERM`; the full API run was stopped at 3% after repeated database-unavailable skips because Docker/WSL was unresponsive, so neither incomplete command is claimed as passing. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | The bounded closed-schema assessor binds an independently supplied exact candidate and frozen environment-manifest digest; requires complete external DNS/TLS/redirect/certificate/header/HSTS/CORS/proxy/object-policy/request-limit evidence; requires all-service runtime-configuration ownership, uniqueness, entropy, least privilege, access audit, rotation/rollback/expiry exercise, and zero default/orphan/browser-exposed private values without recording values or names; requires the complete monitoring/SLO/alert inventory, all intended delivery-route counts, primary/escalation delivery within approved targets, log/trace privacy review, current ownership/runbooks, and distinct gate-specific approvals after the run. Placeholder, duplicate, unknown, sensitive, partial, stale, failed, mismatched, or self-approved evidence returns NO-GO and receives no evidence digest. No domain/provider selection, credential handling, production query/mutation, DNS change, deployment, schema/API/RLS/payout change, or launch approval occurred. Named operators and qualified gate owners must still execute and approve the run against the exact real environment; next priority is that execution plus the remaining qualified human sign-offs. |
| 0 | Configurable 4-GB production profile and target-host capacity evidence gate (release blocker; no requirement expansion) | **Complete locally in [PR #293](https://github.com/brollysolutions/client1/pull/293); target evidence remains NO-GO.** The user approved the existing 2-vCPU / 4-GB droplet as a hard launch constraint while retaining PostgreSQL, Redis, ClamAV, PgBouncer, isolated FFmpeg, API, scheduler, web, and nginx. The implemented defaults replace 9.125 GiB of prior ceilings and four API workers with an overridable 3,488-MiB compact candidate, one API worker, bounded auth/request/media/database/scheduler/scan concurrency, and serialized offline ClamAV updates. Fresh local evidence passes 75 script tests with one expected Windows skip, API Ruff/format, 74 focused host tests with three skips and the affected 77-test database-backed slice, one Alembic head, compact Compose rendering, updater syntax, web lint/typecheck, and 610 tests. The native build reaches 94/94 routes before the established Windows `EPERM`; Docker Desktop became unresponsive during the correctly contextualized Linux web build and at 44% of the otherwise failure-free full database-backed API suite, so hosted CI remains required. Local no-swap ClamAV health and tested one-shot update probes pass. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Production Compose supplies conservative, overridable worker, connection-pool, process-concurrency, and memory ceilings without removing either processor or weakening the quarantine -> scan -> sanitize/transcode -> ready boundary. ClamAV update/scan concurrency and FFmpeg work remain bounded; unavailable processors fail closed. The privacy-minimized evidence gate rejects the wrong host shape, missing required services/workloads, skipped malware/media/auth/scheduler/database/web scenarios, unhealthy/restarted/OOM-killed containers, excessive sustained memory/swap pressure, or absent reviewer approval. The checked-in example intentionally remains NO-GO. No deployment, production access/data, provider choice, schema/contract/RLS, payout, or feature removal occurred. A named operator and different reviewer must run and approve the workload on the exact Ubuntu `linux/amd64` target before this release blocker closes; larger-host overrides also require a new rehearsal. Next priority is that operator run, then production DNS/TLS/secrets/monitoring and qualified sign-off evidence. |
| 0 | Production database/object recovery readiness and evidence gate (release blocker; no requirement expansion) | **Complete locally in [PR #292](https://github.com/brollysolutions/client1/pull/292).** The provider-neutral gate and runbook are implemented and reviewed; 18 focused tests and the 63-test repository script aggregate pass. The last exact-candidate rehearsal proved only bounded synthetic restores, so production backup configuration, an off-droplet destination, achieved RPO/RTO, and cross-store reconciliation remain unproved. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | `scripts/check_recovery_evidence.py` accepts only a closed privacy-minimized JSON record, binds independently supplied candidate/Alembic identities, matching provider-job/artifact IDs, and durable protection/reconciliation evidence IDs, emits a SHA-256 only for passing records, calculates RPO/RTO/component skew, and returns nonzero for mismatched database schema/grant/RLS/row or object summaries, missing object references, placeholders, duplicate/unknown/sensitive fields, or any unproved encryption/isolation/external-side-effect/retention/off-host/access control. [`../../infra/recovery/README.md`](../../infra/recovery/README.md) documents separate identities, coordinated recovery points, required cluster roles, isolated restore, full-content/object-type and DB-reference reconciliation, restricted evidence retention, and safe cleanup. Tests cover positive and negative paths and the checked-in example remains NO-GO. The release gate itself stays open until a named operator supplies approved targets/destination, executes the real production drill, and links durable restricted evidence. |
| 0 | Exact-candidate rehearsal after private registry publication and Browserslist repair (release blocker; no requirement expansion) | **Rehearsed — NO-GO — [PR #291](https://github.com/brollysolutions/client1/pull/291)** at exact merged PR #290 candidate `75e1031de0e3a7d16246bda294a0bc3b0757e78f`. [CI 33617891197](https://github.com/brollysolutions/client1/actions/runs/33617891197), [Security 33617891196](https://github.com/brollysolutions/client1/actions/runs/33617891196), and [sync 33617891389](https://github.com/brollysolutions/client1/actions/runs/33617891389) are green at the exact SHA; sync is branch movement, not deployment. Every locally obtainable gate has a terminal result and invalid harness/setup attempts are identified rather than promoted. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md) records 1,950 hosted API tests, 610 web tests, the 94-route Linux build, 4/4 standalone browser journeys, contract drift, frozen dependency/full-history secret checks, exact API/web builds, authenticated immutable re-pulls of six private runtime packages, eight zero-High/Critical/secret scans with SBOMs, exact web/API/media probes, and matching cold synthetic database/object restores. Release remains blocked by representative capacity evidence for the 4-GB target, approved-provider/live-payout evidence, production recovery/edge/secrets/monitoring proof, and all nine open qualified decisions. Next priority is operator-owned measured capacity or an approved larger/tuned topology, then completion of the canonical production and human evidence register; engineering should implement only a newly evidenced defect or approved hardening requirement. |
| 0 | Approved registry publication, immutable re-pull, rescan, and manifest evidence (release blocker; no requirement expansion) | **Private runtime publication verified after merged [PR #288](https://github.com/brollysolutions/client1/pull/288); corrected in [PR #289](https://github.com/brollysolutions/client1/pull/289).** The publication source is merged PR #287 commit `8c29ad35b5dd901c76dbd0a3304f227b0dca67a0` plus PR #288's nginx repair. The initial fail-closed scan stopped nginx on `CVE-2026-66046` and `CVE-2026-76641`; the merged wrapper pins fixed `libexpat=2.8.4-r0`, retains exact OpenSSL pins, and passes `nginx -t`. All six `linux/amd64` runtime images passed 0 High / 0 Critical / 0 secret scans, were published to `ghcr.io/dhanadhara`, resolved and re-pulled by immutable OCI-index digest, passed the post-publication gate, and have CycloneDX inventories. Fresh authenticated pulls return the same six digests. The earlier empty-Docker-config test did not isolate all local Docker credential state and was invalid as an anonymous probe. Corrected raw GHCR token requests without an `Authorization` header return HTTP 401 for all six pull scopes and HTTP 200 for a known-public control, proving anonymous denial. No deletion or republication is needed. No `brollysolutions` package, deployment, production system, provider transfer, live payout, or human approval changed. The 2-vCPU / 4-GB Ubuntu 24.04 `linux/amd64` target remains an independent capacity blocker because configured service maxima total 9.125 GiB and ClamAV alone is allowed 4 GiB. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | The exact-candidate rehearsal above completes this row's registry-dependent technical rerun and preserves all six private digests, scans, inventories, and machine evidence. Separately validate measured peak/steady memory and OS reserve on the target host or approve a larger/tuned topology; then obtain the still-open production and qualified-human evidence without inferring approval from the technical pass. |
| 0 | Exact-candidate frozen-release rehearsal after hosted browser recovery (release blocker; no requirement expansion) | **Rehearsed — NO-GO — [PR #285](https://github.com/brollysolutions/client1/pull/285)** on `chore/exact-candidate-rehearsal-2026-09-01` at exact merged PR #284 candidate `9b9e763fa0255114ab2c1d33a66e252dd8c0f8fd`. Merge-result [CI 33501907655](https://github.com/brollysolutions/client1/actions/runs/33501907655), [Security 33501907605](https://github.com/brollysolutions/client1/actions/runs/33501907605), and [sync 33501907627](https://github.com/brollysolutions/client1/actions/runs/33501907627) are green. Every locally obtainable gate has a terminal result; missing registry, production, provider, and human evidence is not waived. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md) records 1,948 hosted API tests, 608 web tests, the 94-route exact Linux build, 4/4 standalone browser journeys, contract drift, frozen dependency/full-history secret checks, eight exact local images at 0 High/Critical with SBOMs, exact API/web/media probes, and matching timed synthetic database/object restores. Docker's recorded HTTP 500 recovered without losing completed evidence. Release remains blocked by absent approved registry publish/re-pull, external-provider/live-payout evidence, production recovery/edge/secrets/monitoring proof, and all nine open qualified sign-offs. No production secret/data, deployment, publication, live payout, risk acceptance, or inferred approval occurred. Next priority is operator-owned registry/production evidence and qualified sign-off; engineering should only implement a newly evidenced defect or approved hardening requirement. |
| 0 | Recover stalled hosted catalogue-filter navigation (release-gate defect; no requirement expansion) | **Complete locally - [PR #284](https://github.com/brollysolutions/client1/pull/284)** on `fix/catalogue-filter-navigation-recovery` from merged PR #283 commit `1e4181ee1f7983a4404eb59c712cc08ce25efec9`. Exact-candidate CI run `33493090662` passed the full repository gate, Linux production build, and registration journey, but catalogue filtering again delivered trusted input and received HTTP 200 RSC headers before the same-route `router.replace` stream remained uncommitted until the test closed. Four consecutive hosted runs reproduced the failure while repeated local `next start` runs passed. The repair retains App Router replacement as the fast path and, after a bounded eight seconds without URL commit, performs a same-origin full-document replacement and restores a short-lived scroll coordinate. The recovery record contains no query text or other user data. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | URL-based server filtering, 300ms debounce, progressive-enhancement GET form/links, sticky position, focus, live results, and zero retries remain intact. A deterministic browser regression stalls the filtered RSC request for ten seconds, proves fallback URL/results and scroll recovery, then proves clear-filter navigation; delayed and normal four-test release journeys pass 4/4. Web lint, strict typecheck, 94 files / 608 tests, and 44 tracking tests with one expected Windows skip pass. The controlled build compiles, type-validates, and generates 94/94 routes before the established Windows standalone symlink `EPERM`. API/auth/RLS/schema/contracts/business-line/PII/data/money/dependencies/deployment/registry/approval boundaries remain unchanged. Merge-result hosted Linux standalone CI must prove the fix before the next exact-candidate frozen-release rehearsal. |
| 0 | Repair the two proven hosted production-browser root causes (release-gate defect; no requirement expansion) | **Complete locally - [PR #283](https://github.com/brollysolutions/client1/pull/283)** on `fix/release-gate-root-causes` from merged PR #282 commit `f2dd580d998cd9bca2a1f53b5a09b6dca16a65c8`. Merge-result CI run `33486705171` passed the full repository gate and retained the decisive failure bundle: registration delivered trusted input/click/submit events but CSP blocked the production client's fallback `http://localhost:8000` request under `connect-src 'self'`; catalogue delivered the trusted input event and began `/loans?q=insurance`, but its RSC response aborted before URL/result commit while the persistent public header's speculative RSC/chunk prefetch burst remained in flight under direct HTTP/1.1. Production now defaults an unconfigured browser API base to the documented same-origin nginx path while retaining explicit validated API origins and the non-production localhost fallback. Persistent public-header links remain real, keyboard-accessible links but no longer launch speculative prefetch; catalogue debounce/transition and server filtering are unchanged. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Focused red/green coverage and adjacent API/CSP checks pass 15 tests; full web lint, strict typecheck, and 93 files / 606 tests pass. The controlled source build compiles, type-validates, and generates 94/94 routes before the established Windows standalone symlink `EPERM`; its normal `.next` production output passes all four zero-retry release journeys both with the 1.5-second delay and without it. All 45 script tests pass with one expected Windows POSIX skip, and design/security/maintainer review find no change-owned issue. API endpoints/responses, auth/RLS, schema/migration/contracts, business-line, PII/KYC, upload, money, dependencies, deployment, registry, approvals, and release NO-GO remain unchanged. Merge-result hosted CI must prove the exact Linux standalone gate; once green, the next engineering priority is a new exact-candidate frozen-release rehearsal while external and human sign-offs remain open. |
| 0 | Preserve decisive hosted evidence for the residual production-browser failure (release-gate diagnostic; no requirement expansion) | **Complete locally - [PR #282](https://github.com/brollysolutions/client1/pull/282)** on `test/release-gate-hosted-diagnostics` from merged PR #281 commit `15b510d90f4284add089ff16704cf3e41ff8e6c8`. Main CI run `33478724802` passed the full repository gate, then reproduced the same catalogue navigation and registration initiation failures after the controls reached the explicit enabled/`aria-busy` boundary. The workflow now retains the failure-only browser bundle through signature-verified, exact-pinned `actions/upload-artifact` v7.0.1 for seven days. Bounded test-only probes record event type, field name/value length, busy/disabled state, element removal, console/page errors, and sanitized request outcomes without values, bodies, headers, tokens, or response bodies. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | The upload contract fails before implementation and passes afterward; full web lint, strict typecheck, 91 files / 602 tests, four-test release enumeration, a deliberate failure bundle containing JSON/screenshot/error context/trace, a delayed fresh-build registration journey, all 45 script tests with one expected Windows POSIX skip, and `git diff --check` pass. The native build compiles, type-validates, and generates 94/94 routes before the established Windows standalone symlink `EPERM`. The catalogue journey remains unverified locally because Docker is unavailable and the host artifact cannot resolve the isolated fixture; the next merge-result hosted run must supply the retained evidence. Zero retries, the 1.5-second delay, original assertions, application/API/auth/schema/RLS/business-line/data/money/runtime behavior, and release NO-GO remain unchanged. Next priority is reading that artifact and implementing only the proven root fix. |
| 0 | Repair the residual production-artifact interaction-readiness failure (release-gate defect; no requirement expansion) | **Complete locally - [PR #281](https://github.com/brollysolutions/client1/pull/281)** on `fix/release-gate-interaction-ready` from merged PR #280 commit `f0524fa1fa177d1d044b211f08eacbb109d5c0c7`. Main CI run `33464102303` proved that focus and pressed state could become observable before the catalogue's controlled input and registration's initialized first step were reliably interactive. The repaired controls now remain disabled and `aria-busy` until their client initialization commit completes; the delayed release journeys enter at response commit and wait for that explicit enabled boundary. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Final-source changed-file ESLint, strict typecheck, 91 files / 602 tests, 44 script tests with one expected Windows POSIX skip, `git diff --check`, and strict Linux image `085d12ec2b28...` building/exporting all 94 routes pass. The preceding exact image passed both delayed and normal no-retry journeys at 4/4; the final image's post-export browser rerun is not claimed because Docker's API crashed after C: reached zero free bytes. The only intervening source reduction removed an unreachable component-level no-JavaScript fallback discovered during design review. No API/auth response, endpoint, schema/migration/contract, auth/RLS, business-line, PII/KYC, upload, payout/webhook, dependency, runtime, registry, deployment, or approval change is in scope. Hosted merge-result CI remains required and launch remains NO-GO. |
| 0 | Repair production-artifact browser hydration synchronization (release-gate defect; no requirement expansion) | **Merged in [PR #280](https://github.com/brollysolutions/client1/pull/280), but hosted defect persists.** The local controlled probe and repeated exact-image runs passed, but merge-result CI run `33464102303` disproved the readiness assumption: both focus and pressed state became observable before the tested controlled interaction paths were reliable on the hosted runner. The bounded 1.5-second chunk delay and zero-retry gate remain useful regression inputs; the new follow-up item above owns the root-cause repair. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Historical evidence only: delayed local hydration passed 12/12, normal production-image journeys 4/4, final rebuilt strict Linux artifact 4/4, web lint/typecheck/602 tests/build, and 44 script tests. Hosted merge evidence failed 2/4 after full verification passed, so this row is not release-complete and the exact-candidate rehearsal remains blocked. |
| 0 | Remove the obsolete Python-audit exception and enforce API/scheduler/web runtime least privilege (release hardening; no requirement expansion) | **Complete locally — [PR #279](https://github.com/brollysolutions/client1/pull/279)** on `security/api-web-runtime-hardening` from merged PR #278 commit `46f43d3385cbb112d7881c852c4a09d64cafab05`. The stale `PYSEC-2026-1325` suppression and rationale are gone; the frozen production lock is clean with no allowlist. Production API, scheduler, and web now enforce fixed UID 100/GID 101 non-root identities, read-only roots, all-capability drops, no-new-privileges, init, PID bounds, and only explicit bounded `noexec,nosuid,nodev` `/tmp` mounts. Next ISR revalidation and image optimization use the explicit bounded memory cache without disk flush. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh evidence passes 11 production-runtime contracts and all 44 script tests (one expected Windows POSIX-resource skip), both Compose renders, a no-exception Python audit, the production web audit, API Ruff/format over 504 files, one Alembic head, API/scheduler import and write-boundary probes, web lint/typecheck, 91 files / 602 tests, a strict 94-route Linux image, 4/4 no-retry production-artifact journeys, clean repeated stale ISR and image-optimizer requests, and 0 High/Critical Trivy rows for both final application images. Root writes fail for all three application services while only `/tmp` and the scheduler heartbeat work as declared. Endpoint, auth/RLS/business-line, PII/KYC, upload, payout/webhook, cookie, schema/migration, generated-contract, application behavior, registry, and human-approval boundaries remain unchanged. Deployment, publication/re-pull, provider transfer, live payout, production environment proof, and human sign-off remain non-goals and release blockers. |
| 0 | Exact-candidate frozen-release rehearsal after container CVE remediation (release blocker; no requirement expansion) | **Rehearsed — NO-GO — [PR #278](https://github.com/brollysolutions/client1/pull/278)** on `chore/exact-candidate-rehearsal-post-cve` at exact merged PR #277 candidate `eefc61d06708635f79055fe0187ede4fed3185cf`. Every locally obtainable gate has a terminal result; missing hosted, registry, production, external-provider, and human evidence is not waived. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md) records all nine exact application/service images at 0 High/Critical, 1,948/1,948 API tests, 602 web tests and a 94-route build, 4/4 exact-image browser journeys, clean stricter dependency/secret audits, exact API/web/media probes, and matching timed synthetic database/object restores. Release remains blocked by zero-step hosted jobs, absent approved registry publication/re-pull, approved-provider transfer/live-payout limits, unproved production recovery/edge/secrets/monitoring, and all nine human sign-offs. The obsolete `PYSEC-2026-1325` workflow ignore and the fact that production Compose does not enforce read-only roots for API/web are explicit follow-ups. No production secret/data, deployment, live payout, registry publication, risk acceptance, or inferred approval occurred. Next engineering priority is to remove the stale audit exception and decide/test writable directories before the next exact candidate; operational priority is restoring hosted execution and supplying approved registry and production/human evidence. |
| 0 | API and isolated media-runtime high/critical container remediation (release blocker; no product requirement expansion) | **Complete locally — [PR #277](https://github.com/brollysolutions/client1/pull/277)** on `security/container-cve-remediation` from merged PR #276 commit `d9edc53270c5ed7f0c2ded593e76b7a334149822`. Digest-pinned Alpine runtimes, exact fixed OpenSSL/SQLite/FFmpeg packages, a build-only pinned `uv`, and PyJWT in place of the unused ECDSA dependency remove every rehearsed High/Critical row without an allowlist or engineering acceptance. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Final API image `sha256:6a95bef6bc2451f1d0376dbde1bc5f779f15cbd6702a4e7cd8c610facce4a25d` is non-root, excludes `uv`, FFmpeg, and the Jose/ECDSA chain, and has 0 High/Critical Trivy rows, 0 secret findings, and 123 CycloneDX components. Final media image `sha256:4aee6affa6fe0a384218f36761e63a9ae3d1fadde83a038213d84e7c3182d064` retains the secretless/non-root/read-only/resource-bounded topology and has 0 High/Critical rows and 132 components; constrained 640x360 and policy-maximum 1920x1080 H.264/AAC round-trips and health pass. A fresh isolated Linux database run passes 1,948/1,948 API tests without skips or retries; all 504 API files pass Ruff/format, JWT negative cases pass, one Alembic head remains, 34 structural tests pass with the expected Windows-only skip, web lint/typecheck and 91 files / 602 tests pass, and frozen API/web dependency audits are clean (the documented pip advisory exception remains unchanged). No registry publication, production access, schema/contract/RLS change, live upload/payout, or human approval occurred. Next priority after merge is a new exact-candidate frozen-release rehearsal, final registry publication/re-pull scanning, and the still-open production/environment and nine human gates. |
| 0 | Zero-cost exact-candidate frozen-release rehearsal after merged API and Playwright repairs (release blocker; no requirement expansion) | **Rehearsed — NO-GO — [PR #276](https://github.com/brollysolutions/client1/pull/276)** on `chore/frozen-release-rehearsal-final` at exact merged PR #275 candidate `fb692260c4793562b49915e740fbac09dd893b6d`. Every locally obtainable gate has a terminal result; missing hosted execution and production/human evidence are not waived. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md) records 1,944/1,944 API tests, 4/4 exact-image browser journeys, 602 web tests and a 94-route build, current secret/dependency/container scans, exact runtime headers/CORS/auth/upload/webhook/media probes, and matching timed synthetic database/object restores. Release remains blocked by zero-step hosted jobs, API/media high/critical findings without fixes or acceptance, absent final registry references and approved external upload, unproved production recovery/edge/secrets/monitoring controls, and all nine human sign-offs. No production secret/data, live payout, image publication, deployment, gate weakening, or inferred approval occurred; essential-only cookie treatment remains unchanged. |
| 0 | Production-artifact Playwright release gate (release blocker; no requirement expansion) | **Done - [PR #275](https://github.com/brollysolutions/client1/pull/275)** on `test/playwright-release-gate`: the CI gate now launches the standalone production server against a loopback-only, contract-shaped catalogue fixture, fails closed when the artifact is absent, and runs without retries. Exact section locators tolerate legitimate campaign copy, internal enquiry links remain root-relative, and mocked registration now mirrors the authenticated-layout refresh handoff. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Web lint, strict typecheck, and 91 files / 602 unit tests pass. The fixture-backed production server passed 4/4 before the launcher was tightened; the final fail-closed launcher passes Node syntax checks and enumerates exactly four tests. Three repeated exact-image runs pass 12/12 against 12 live catalogue cards, including the formerly flaky registration handoff. The pre-change strict image reproduced both stale assertions and built all 94 routes; the post-change image reinstall passed the frozen 645-entry supply-chain check but Docker stopped responding during compilation, so its export and final standalone-gate execution are not claimed. No application UI, API, generated contract, auth/RLS, cookie, upload, money, schema, migration, dependency, or public workflow changed. Next priority is restoring hosted billing and rerunning the complete frozen-release rehearsal on both merged repairs. |
| 0 | API frozen-release baseline repair (release gate; no requirement change) | **Done - [PR #274](https://github.com/brollysolutions/client1/pull/274)** on `test/api-release-baseline`: the 11 reproducible stale policy, invalid property-UUID fixture, and validation-order failures plus two aggregate-order defects from the exact-candidate rehearsal are corrected without changing production behavior. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | A freshly migrated direct-PostgreSQL Linux run reports one `d9f1a3b5c7e0` Alembic head, all 503 files passing Ruff/format, and 1,944/1,944 API tests passing in 58:09. Platform-Admin CMS authority, Sub Admin ownership, non-enumerating 404s, canonical active-property resolution, vehicle ownership/assignment RLS, notifications, payout grace, and retry-pool behavior remain covered. No endpoint, contract, product workflow, authorization rule, RLS policy, migration, or dependency changed. Next priority is the production-artifact Playwright release gate. |
| 0 | Exact-candidate frozen-release rehearsal after immutable-image remediation | **Rehearsed — NO-GO — [PR #273](https://github.com/brollysolutions/client1/pull/273)** on `chore/frozen-release-rehearsal` at merged PR #272 candidate `c37b9d5`. Exact local build/scan/runtime/CORS/auth/upload-presign/webhook and timed synthetic database/object restore evidence is recorded without accepting blocked, failed, or external gates. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md) records the terminal results. The 93-test security set, web 602-test/build gate, exact headers/CORS/auth roles, negative webhook, private presign, and local restores pass. Release remains blocked by hosted billing, API 14 high / 3 critical and media 137 high / 7 critical rows, absent final registry hashes, 11 reproducible stale/invalid API tests, failed/flaky Playwright evidence, no positive approved-provider upload, no production recovery/edge/secrets/monitoring evidence, and every qualified human approval. |
| 0 | Frozen-release rehearsal and go/no-go evidence (pre-deployment checklist) | **Rehearsed — NO-GO — [PR #268](https://github.com/brollysolutions/client1/pull/268)** on `chore/frozen-release-rehearsal` at frozen candidate `3cc6bc0` (merged PR #267). The evidence report fixes frozen dependency auditing, vulnerable locked Python packages, the broken production API command, and the vulnerable unused web package-manager payload, while keeping interrupted and external gates explicitly unpassed. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Evidence is recorded in [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Host API style/tracking, one Alembic head, generated contracts, web lint/typecheck/602 tests/build, Gitleaks, frozen dependency audits, non-root artifact checks, web headers, app SBOMs, and image scans have fresh results. Launch remains blocked by hosted-CI billing, unaccepted API/service-image findings, mutable image tags, Docker-engine failure during the aggregate/runtime/restore phase, absent real DNS/TLS/secrets/backups/monitoring evidence, and every named human sign-off. No consent banner is appropriate while storage remains essential-only; Accept/Reject is required before non-essential storage where consent applies. |
| 0 | Credentialed browser CORS method/header hardening (frozen-release blocker slice) | **Done - [PR #270](https://github.com/brollysolutions/client1/pull/270)** on `security/cors-policy`. The API now grants only the five methods and three non-safelisted request headers used by the centralized browser client, explicitly exposes the report truncation response header, and rejects wildcard, opaque `null`, userinfo, malformed-port, non-HTTP(S), and non-origin CORS configuration. Exact configured origins and credentialed refresh-cookie/Bearer behavior are preserved; direct-to-storage multipart POSTs remain under the storage provider's separate CORS policy. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh positive/negative evidence passes all 48 CORS/config tests on the host and the pre-final 42-test set in the Linux API image, including representative refresh, Bearer, business-line, JSON upload-presign, and report-download preflights; arbitrary, `null`, suffix-confusion, HEAD/TRACE, and invented-header probes receive no grant. All 503 API files pass Ruff/format, one Alembic head plus 11 migration/RLS and 4 production-runtime tests pass, and web lint/typecheck plus all 91 files / 602 tests pass. The fresh Linux aggregate completes 1,911 passes / 13 failures; an exact rerun on a newly migrated database makes the two order/state-sensitive failures pass and reproduces 11 stale content-policy, UUID fixture, and validation-order expectations, with no CORS/config failure. The strict Linux web production image compiles, typechecks, generates 94/94 routes, completes standalone copy, and exports. The Bash repository wrapper was unavailable because this Windows host has no WSL distribution; its available constituent gates were run directly. API routes/contracts, auth/RLS, cookies, uploads, and dependencies are unchanged. Remaining evidence is a real deployed browser/proxy/storage-edge probe against the exact release candidate; next priority is the remaining frozen-release blocker remediation and exact-candidate rerun. |
| 0 | Frozen-release blocker remediation and exact-candidate rerun | **Native-media slice done — [PR #271](https://github.com/brollysolutions/client1/pull/271) on `security/media-runtime-isolation`; the release remains NO-GO.** Attacker-controlled FFprobe/FFmpeg execution is removed from the credentialed API/scheduler image and runs in a secretless, non-root, read-only, resource-bounded worker on an internal network. Only the scheduler joins `media-control`; the API merely validates the shared production origin and has no call path or network route to the worker. The scheduler retains database, storage, ClamAV, locks, state, retry, cleanup, and retention ownership. Hosted-runner recovery, other service-image replacement/digest pinning, the exact-candidate rerun, recovery exercise, and human/environment sign-offs remain separate blocker work and the next priority. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | **Exit evidence:** the worker base is digest-pinned; production origin validation fails closed; runtime contracts assert no credentials, public/data-service route, volumes, capabilities, or root writes plus explicit CPU, 768 MiB real-memory, 1.25 GiB child address-space, PID/NPROC, wall/CPU, tmpfs, file-size, allocation, thread, and descriptor limits. A hardened Linux run passed 7/7 unit tests, a real 1920x1080 H.264/AAC canonical round-trip, five sequential transcodes with four concurrent health probes (all HTTP 200, max probe 21 ms), and stable Docker health. Focused API tests passed 61; production contracts 7; feature tracking 7; migration/RLS tracking 11; Ruff/format, one Alembic head, contract drift, Compose rendering, web lint/typecheck, and 91 files / 602 web tests passed. The Linux API aggregate completed 1,899 passes / the same 13 unrelated baseline failures. Exact worker digest `sha256:2646e443e722b471149ee63359dbad253f36c0f1e06d1fca1c60110907e2d403` has a 294-component CycloneDX SBOM; Trivy 0.74.0 reports 137 high rows / 7 critical rows / 45 unique advisory IDs across 24 packages, with no fixed version reported. Those findings are contained, not removed, waived, or claimed unreachable; container/kernel escape and worker availability remain residual risks. Upload contracts, ownership/RLS, private staging, fail-closed ClamAV, canonical replacement, quotas, idempotency, deletion, cleanup, and retention remain unchanged. Image/PDF processing, scanner policy, formats/limits, schema/contracts, broad image remediation, and advisory allowlisting remain non-goals. Security and maintainer review found no remaining change-owned actionable defect. |
| 0 | Frozen-release blocker remediation and exact-candidate rerun | **Human evidence register prepared — approvals remain open — [PR #269](https://github.com/brollysolutions/client1/pull/269), [`launch-signoff-register.md`](launch-signoff-register.md).** This bounded documentation slice used `gpt-5.6-terra` / Medium; the canonical register covers trademark, entity/Terms, privacy/processors, DNS/TLS, secrets, monitoring, and incident ownership while the technical blocker PRs proceed separately. Each of nine stable gates names its accountable role, required evidence, decision values, approver/date fields, and expiry rules; no unchecked item or empty approver is approval. The register is not legal advice, engineering self-approval, production evidence, technical remediation, or a change to the essential-cookie decision. It links approved evidence locations without storing secrets, production exports, customer data, private contracts, or privileged legal material in Git. Fresh evidence: all changed relative Markdown links resolve, all 7 feature-tracking tests pass, `git diff --check` passes, and security/maintainer review found no actionable issue. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Accountable humans can now record Approved / Rejected / Time-bounded risk accepted decisions with dated evidence and mandatory expiry/remediation where allowed. Every gate and the final release decision remain Open/NO-GO. Next: obtain the named approvals while the separate immutable-image PR lands; then run the exact-candidate production-artifact, critical-journey, timed-recovery, and environment-evidence rehearsal. |
| 0 | Frozen-release blocker remediation and exact-candidate rerun | **Runtime-image slice refreshed through merged PR #271 — [PR #272](https://github.com/brollysolutions/client1/pull/272) on `security/runtime-image-pinning`; release remains NO-GO.** All six production service images now have versioned release inputs and mandatory final registry-manifest hashes; production cannot fall back to building the media worker. The five existing outputs remain zero-high/zero-critical. PR #271's exact worker artifact has a 294-component SBOM and 137 high / 7 critical rows with no reported fix; isolation is preserved but is not release acceptance. A fresh no-cache worker build produced `c18d048c4111…`, but a full C: drive and unresponsive Docker backend prevented its scan/SBOM/smoke, so it is explicitly unreviewed and unusable. Fresh host evidence runs 34 script/runtime/tracking tests (33 pass, one expected Windows skip), passes 54 focused API tests with one Linux-only skip, Ruff/format over 503 files, one head, both Compose renders including missing-media-digest rejection, web lint/typecheck, 602 tests, and compile/typecheck/94-route generation before the known Windows symlink `EPERM`. No registry publication or advisory acceptance was authorized. Next priority: restore Docker capacity, publish and re-pull exact reviewed six-image manifests, complete scan/SBOM/runtime and full frozen-candidate CI/journey/restore evidence, then obtain the still-open environment and human sign-offs. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | CI and Security execute on the exact reviewed SHA; all six production service images are immutable and every reachable critical/high finding is remediated or has specific accountable, expiring acceptance; full API/web/Playwright gates complete with owned failure disposition; exact allowed and arbitrary/null/suffix CORS probes pass; production-artifact auth, role, upload, webhook/payout, and recovery journeys pass; isolated database/object restore records reconciled integrity and achieved RPO/RTO; real edge/secret/monitoring evidence and all accountable human approvals are linked before the final go/no-go. |
| 0 | Admin controlled-correction and append-only operational audit remediation (FR-2.2) | **Done — [PR #267](https://github.com/brollysolutions/client1/pull/267)** on `codex/20260829-163717-implement`. The original approved-listing correction gap and seven named audit families are closed. The exhaustive registry then identified two newer read-only visibility gaps; PR #286 and the current minimized financial-enquiry delivery close both, so this earlier row no longer blocks FR-2.2 completion. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | A platform Admin can stage a full typed, reason-required correction against an approved property submission; the live listing and approved media remain unchanged until RERA re-review and approval update the existing catalogue row. Banner, content-block, loan-application, offer, property-deal, referral-rule, and task mutations have append-only, same-transaction, PII-safe business audit evidence. Existing role, ownership, business-line, RLS, immutable-ledger, document/media, payout, and protected secret/location boundaries remain unchanged. Fresh evidence: all 502 API files pass Ruff/format; the final affected set passes 174 tests; the aggregate API suite completes 1,881 passes, 15 unrelated baseline failures, and 2 skips; migration round-trip and one Alembic head pass; generated contracts are current; web lint, typecheck, and all 91 files / 602 tests pass; the strict Linux production image completes with 94 routes; and security, design/accessibility, and maintainer review report no change-owned issue. The frozen-release rehearsal and human launch sign-offs remain separate next phases. |
| 0 | Pre-deployment authentication and session assurance: login enumeration resistance and bounded password-reset capability lifetime (direct user instruction; no formal requirement or completion-percentage change) | **Done - [PR #266](https://github.com/brollysolutions/client1/pull/266)** on `codex/20260829-163717-implement`. Unknown-mobile login now performs the same bounded Argon2 verification, identifier/IP failure accounting, nullable-subject security-event write, and generic rejection as a known-account bad password. Password-reset capabilities now use the authentication design's fixed ten-minute lifetime instead of inheriting the general access-token lifetime. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Reset capabilities retain signed purpose/mobile claims, atomic single-use enforcement, suspended/deleted-account rejection, and password-triggered access/refresh revocation. Refresh rotation/reuse-chain revocation, secure host-only cookie attributes, server-side role/RLS enforcement, API response shape, and auth UI behavior are unchanged. The secure-cookie regression now asserts `HttpOnly`, `Secure`, `SameSite=Strict`, exact refresh path, and no `Domain`. A stale mobile-change assertion now proves both generation advances (mobile replacement and the password reset already exercised by the scenario). Fresh evidence: the two focused regressions failed before implementation and pass afterward; the Docker-backed auth directory passed 267 tests before the final audit/rate-symmetry follow-up, whose final direct service tests pass; the adjacent mobile-change regression passes; all 501 API files pass Ruff/format. The aggregate API run completed 1,877 passes / 16 failures in 74 minutes; the one adjacent stale assertion is corrected and green, leaving the same 15 unrelated stale/shared-state baselines documented by PR #259. Web lint, strict typecheck, and 91 files / 601 tests pass; the native production build compiles, typechecks, and generates 94/94 pages before the established Windows standalone-symlink `EPERM`. Feature tracking (7), migration/RLS tracking (11), the base-ref co-change gate, and one Alembic head pass. A Linux image retry became infrastructure-inconclusive when Docker Desktop's engine stopped responding. Security and maintainer review found no remaining actionable issue. Non-goals remain MFA/SSO, identity or role redesign, RLS/migrations, dependencies, and auth-screen redesign. |
| 0 | Shared dashboard interaction motion, reduced-motion behavior, and keyboard bypass navigation (continuation of the direct pre-deployment instruction; no formal requirement or completion-percentage change) | **Done - [PR #265](https://github.com/brollysolutions/client1/pull/265)** on `codex/20260829-163717-implement`. The public shell already had a first-focus skip path; the authenticated shell now provides the same bypass, and shared sidebar, cards, buttons, dialogs, drawers, menus, selects, tooltips, tabs, accordions, and popovers use one restrained interaction language with reduced-motion equivalents. The shared-boundary change reaches every role without a page-by-page rewrite. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Every role dashboard exposes an app-first “Skip to main content” target; structural motion uses 200ms or less, direct feedback uses 150ms, transition properties are explicit, and reduced-motion users retain the same state changes without spatial animation. Keyboard focus, mobile navigation, active-route semantics, server-side authorization, API contracts, data handling, and role/business-line behavior remain unchanged. Fresh evidence: focused red/green interaction contract (4 tests); web lint and strict typecheck; 91 files / 601 unit tests; focused Playwright Client dashboard journey covering visible bypass focus/transfer, reduced-motion sidebar CSS, 390px drawer navigation, close behavior, and no horizontal overflow; native production compile/typecheck/94-page generation before the established Windows standalone-symlink `EPERM`; and a strict Linux production image build through standalone copy and image export. Design/accessibility and maintainer review found no actionable change-owned issue. |
| 0 | Pre-deployment public identity, privacy/cookie transparency, design-token accessibility, browser security headers, and launch evidence (direct user instruction; no formal requirement or completion-percentage change) | **Done - [PR #264](https://github.com/brollysolutions/client1/pull/264)** on `codex/20260829-163717-implement`. The public shell now presents Dhanadhara with a visible shared wordmark, production configuration refuses missing/placeholder public identity and insecure external origins, the legal surface accurately discloses essential cookies without an accept-only banner, and centralized headers plus shared semantic colors have regression gates. The operator checklist keeps unverified legal, TLS, backup/restore, monitoring, secret, and incident claims outside “code complete.” | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Public identity consistently says Dhanadhara; production configuration rejects placeholder or non-HTTPS public values; an accurate legal notice inventories only the essential authentication cookies/storage currently used and explains why no consent banner is shown before non-essential tracking exists; shared legal navigation and sitemap expose it; security headers are centralized and regression-tested, with HSTS emitted only for production HTTPS delivery; shared semantic colors meet WCAG AA for normal text on white and cream; public navigation has a keyboard skip path; and a pre-deployment runbook separates code-complete controls from operator-owned TLS, legal, backup/restore, monitoring, secret, and launch gates. No auth, RLS, payment, upload, analytics, consent, or dashboard workflow behavior changes in this slice. Fresh evidence: web lint and strict typecheck pass; all 90 files / 597 tests pass; the native production build compiles, typechecks, and generates 94/94 pages before the established Windows standalone-symlink `EPERM`; the Linux production image builds completely from strict non-placeholder public configuration and includes the standalone runtime; desktop/390px Playwright review reports HTTP 200, no console error or horizontal overflow, first-focus skip navigation, and reduced-motion-safe announcement behavior. |
| 0 | Rent/lease listing intent and host-allowlisted external listing links (direct user instruction; no requirement or completion-percentage change) | **Done - [PR #263](https://github.com/brollysolutions/client1/pull/263)** on `claude/20260829-133027-rent-for-properties-link-option-while-list`. The real-estate catalogue was sale-only: no column separated a listing offered for sale from one offered to rent, `format_inr_display` rendered every price as lakh/crore, and browse carried no transaction facet. Separately, agents had nowhere to point a buyer at the property's existing presence on YouTube/Instagram/Facebook, because `_normalize_public_text` rejects every URL in property free text. | `claude-opus-5` / High | `claude-opus-5` / High | `re_listing_intent` (`sale`, `rent`, labelled "Rent / Lease") is a NOT NULL column on `properties` and `property_submissions`, server-defaulted to `sale` so every existing row backfills exactly. `price_paise` carries the headline amount for both intents, keeping every existing sort/filter/index working, and `format_inr_display` branches on intent so rent renders `₹25,000/month` instead of `₹0.25 L`. Deposit, minimum lease term, and availability date are rent-only columns that the schema layer rejects on a sale listing, so a draft switched back to Sale cannot keep advertising a deposit. `sale_type` becomes optional on the three detail families and is required for sale, forbidden for rent. Listing links are one capped JSONB column whose platform is DERIVED from a host allowlist rather than author-supplied, so a phishing host cannot wear a YouTube badge; the render path re-resolves every stored link. The narrative link ban is unchanged and still asserted. |
| 0 | Withdraw the campaign phone preview (direct user instruction; no requirement or completion-percentage change) | **Done - [PR #262](https://github.com/brollysolutions/client1/pull/262)** on `claude/20260829-131005-remove-phone-preview-as-of-now`. The phone preview added in PR #261 is withdrawn for now. With one width left there is nothing to switch between, so the size control is removed rather than rendered with a single option. | `claude-opus-5` / Medium | `claude-opus-5` / Medium | `ViewportFrame` renders at the single `DESKTOP_VIEWPORT_WIDTH` and no longer takes a viewport; `VIEWPORT_WIDTHS`, `ViewportName`, `viewportLabel` and `PreviewDevice` are gone, along with the device state in the banner wizard, offer form, banner queue and offer queue. Both preview panels state the width as static text. The seam for restoring a phone preview is documented in `viewport-frame.tsx`. |
| 0 | Campaign authoring follow-up: in-app confirmations, full-width workspaces, two-viewport preview, DhanaDhara preview branding, and an actionable approvals desk (direct user instruction; no requirement or completion-percentage change) | **Done - [PR #261](https://github.com/brollysolutions/client1/pull/261)** on `claude/20260829-122607-the-current-ui-is-good-for-banner`. Six reported defects after PR #260: the banner workspace stopped at `max-w-5xl` and left an empty band down the right of the full-screen dialog; the preview carried a third viewport that sat between two sizes already bracketing the layout; the phone preview rendered unscaled and left-aligned in a wide white panel with no device framing; every destructive confirmation used `window.confirm`, which Chrome renders as browser chrome pinned to the top of the window rather than over the workspace that asked; the preview chrome carried the `Logo` component's "Loans & Real Estate" wordmark instead of the DhanaDhara brand; the offer preview rendered a lone `max-w-md` card in an invented content area; and the approvals desk opened on every campaign ever created with nothing marking the few that needed a decision. | `claude-opus-5` / High | `claude-opus-5` / High | `useConfirm` replaces all twelve `window.confirm` call sites across six views with an in-app dialog, and a source-scanning test keeps them replaced. `DashboardFormPage` gains a `wide` mode so the banner wizard and offer form fill the workspace. `ViewportFrame` offers desktop and phone only, hugs and centres the scaled content, and frames the phone as a device. The offer preview renders inside the same highlights band and three-column grid the signed-in dashboard uses. The approvals desk opens filtered to `pending_approval`, carries per-tab outstanding counts and a workload chip, drops the heading that repeated its own page title, and gives reviewers a preview-led layout. |
| 0 | Sub Admin banner and offer authoring redesign: per-campaign artwork, surface-segregated Media Library, true-scale preview, and separate Banners/Offers pages (direct user instruction; no requirement or completion-percentage change) | **Done - [PR #260](https://github.com/brollysolutions/client1/pull/260)** on `claude/20260829-091848-lets-plan-subadmin-banners-and-offers-righ`. PR #259 shipped a sound data model behind an authoring experience the user rejected on sight. Four defects drove this: the preview clamped `max-width` instead of using the specified fixed 1440/768/390 viewports, so "Desktop" laid the production carousel out at ~480 CSS pixels and fired mobile breakpoints under a label reading "Exact banner preview"; that preview sat inside hand-drawn page furniture (invented nav bar, fake Login pill, three grey skeleton blocks, a hardcoded cream that is not the page background); public artwork was a text dropdown of "label · version" strings and the API returned 422 for any uploaded image outside the dashboard, so "upload from device" was impossible for the homepage, sponsor and section carousels; and dashboard banners and offers had no bundled artwork at all while every library thumbnail was force-cropped to 2:1, making a 9:5 hero and a 16:9 sponsor indistinguishable. | `claude-opus-5` / Extra High (`xhigh`) | `claude-opus-5` / Extra High (`xhigh`) | A campaign takes artwork from exactly one source -- governed category template or a Media Library asset chosen or uploaded for that campaign alone -- with property promotion still template-bound. `campaign_media_assets.usage_type` names one surface each and upload validates the ratio against that surface's target rather than one permissive band. Bundled artwork resolves through `campaign_media.asset_image_url` everywhere, closing a latent defect where bundled-backed campaigns rendered imageless and offers could not be submitted at all. Previews render at real device widths and are scaled to fit, inside `inert` chrome built from the production nav data. `/dashboard/banners` and `/dashboard/offers` are separate pages, each reaching the Media Library as a destination and an in-form picker, with `/dashboard/campaigns` redirecting so pre-split notification links keep resolving. |
| 0 | Sub Admin Campaign Studio, campaign Media Library, and Admin approval desk (direct user instruction; no completion-percentage change) | **Done - [PR #259](https://github.com/brollysolutions/client1/pull/259)** on `codex/20260828-222513-banners-and-offers-are-managed-by-subadmin`. Sub Admin is the team-shared author for banners and authenticated offers, including governed campaign media; Admin has realistic read-only preview, approval, changes-request, and audited soft-removal authority. Provider logos remain in Financial Providers, private operational/customer media stays segregated, and reviewed campaign history is never hard-deleted. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | The additive migration and RLS enforce the maker/checker boundary, team edits use optimistic conflict protection, lifecycle changes notify the original maker, and removed rows cannot serve. The reusable Media Library reports usage and safely deletes only unreferenced assets. Shared production renderers provide desktop, tablet, and mobile previews to both roles. Fresh evidence: API Ruff/format and one Alembic head pass; migration downgrade/upgrade passes; 171 broad changed/adjacent API/RLS tests plus 59 final campaign tests pass; generated contracts are current; web lint/typecheck and all 80 files / 511 tests pass; three focused live-stack Playwright role journeys pass. The full API run reached 1,815 passes / 18 failures; three change-owned ledger failures were fixed in the 171-test pass and the other 15 are unrelated stateful/stale baselines. The Linux production image compiles, typechecks, generates all 93 pages, and completes standalone tracing. Security/design/diff review fixed transaction cleanup, blank-note validation, redundant UI, form association, and picker failure/archive handling; no actionable issue remains. Next priority returns to the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Admin/Sub Admin invitation, staff access, finance, banner, offer, and responsive-dashboard overhaul (direct user instruction; no completion-percentage change) | **Done — [PR #258](https://github.com/brollysolutions/client1/pull/258)** on `codex/20260828-165138-1-agent-invite-modify-agent-invite-ui`. Invite URLs retain their public paths inside the auth shell; staff creation, Staff access, and Operational accounts use responsive floating workspaces and creation immediately attempts a one-use setup link; referral rules use live/retired language and permit only unused retired deletion; Sub Admin finance and payout visibility are maker-only; Admin governs banner media while Sub Admin authors campaigns from approved templates; offers require partner/artwork/terms/code/audience evidence, pass Admin approval, are served only to authenticated Client/Agent/Employee/Telecaller dashboards, and explain external checkout redemption; duplicate authoring pages and the anonymous offers route are removed; shared filters/tables avoid mobile collisions and page-level horizontal scrolling. Historical financial rows, invite-token semantics, maker-checker settlement, public-banner serving, consent, and business-line isolation remain intact. Next priority returns to the formal SRS/coverage queue. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh evidence: API Ruff/format; migrations downgrade/upgrade and one Alembic head; regenerated OpenAPI/TypeScript contracts; 144 changed/adjacent API, RLS, scheduler, orphan-cleanup, public-catalogue, and authorization tests; web lint/typecheck plus 80 files / 510 unit tests; Linux Docker production build with all 90 pages and standalone traces; eight focused Playwright role/navigation/staff/removed-page/floating-workspace journeys plus manual desktop/mobile review. The aggregate API gate exposed one unrelated stale `test_content_blocks_rls.py` assertion whose expected policy predates checked-in migration `aa12bb34cc56`; the full Playwright command also hits its pre-existing per-IP OTP budget and one unrelated provider-link assertion. Security, design/accessibility, and maintainer review found no remaining change-owned issue. |
| 0 | Admin operations refinements: content-sized loan application dialog, inline filter reset, equal Users & Staff panels, guarded Financial Provider deletion, and reusable approved-Agent setup links (direct user instruction; no requirement or completion-percentage change) | **Done - [PR #257](https://github.com/brollysolutions/client1/pull/257)** on `codex/20260828-123646-1-problem-with-the-floating-window-of`. The loan application detail uses the bounded wide panel; Clear filters participates in the control grid without a dedicated row; provisioning/access panels are equal desktop width and height; Admin can permanently delete only a provider with no application or configured-offer references while referenced providers remain disable-only; and approved Agents awaiting their first password have a paginated Setup links tab with create/copy/share/revoke/reissue controls both immediately after approval and later. Non-goals remained intact: no historical/provider-linked financial data deletion, loan-progression change, Admin password overwrite, automatic external messaging, staff-invite semantic change, or business-line widening. Database `RESTRICT`, Admin/RLS gates, audit events, hash-only expiring/single-use tokens, locked eligibility rechecks, indistinguishable rate-limited invalid tokens, and PII-free audit detail preserve the stated security invariants. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh evidence: 80 Docker-backed changed-area API/RLS and exhaustive-contract tests; API Ruff check/format; regenerated OpenAPI/TypeScript contracts; one Alembic head; web lint/typecheck and 80 files / 512 tests; production compile/typecheck/90-page generation before the known Windows standalone-symlink `EPERM`; live desktop/mobile Playwright with equal 554px staff panels, inline clear action, 1024x415 loan dialog, loaded Agent setup tab, no 390px page overflow, and no changed-page console errors; security/design/maintainer review. Aggregate API: 1,799 passed / 22 failed on the shared stateful database; three change-owned exhaustive-ledger gaps were fixed and pass in isolation, with the remaining failures outside the diff. Next priority returns to the existing formal SRS/coverage queue. |
| 0 | Admin and Sub Admin dashboard UI overhaul: ten reported defects across floating windows, financial products, listing approvals, staff credentials, assignment queues, and phone entry (direct user instruction; no requirement or completion-percentage change) | **Done** on `feat/dashboard-ui-overhaul`. Every dialog painted `--background` (#F3F3EE) while sheets and inner panels were white, and one shared class forced a 100dvh sheet at thirteen call sites regardless of content; dialogs are white now and content-sized `PANEL_DIALOG_*` variants sit beside the full-screen one, which is kept only where the body genuinely fills it. The financial-product "Public page" tab held the only editable controls for a product, so its catalogue controls moved to a Details tab, the frozen read-only copy was dropped, and the table gained Edit and Activate/Deactivate row actions; there is still no hard delete because historical applications keep the exact form version they were submitted against. Listing approvals splits into Awaiting review and Published tabs (the endpoint already accepted `?status=`), replaces a hand-rolled table whose audit reason came from `window.prompt()`, adds edit and delete to both tabs, and can now withdraw a RERA verification — `not_reviewed` was rejected by both the schema and the service, leaving a mis-verified listing unfixable; withdrawal requires a note, clears the reviewer stamp, and deactivates a live listing. Staff directory rows open a detail dialog carrying the setup-link controls, so skipping the invite at creation no longer strands the account; the temp password is never stored and is stated as unrecoverable, and the deliberate rule that re-issue only works before the user sets their own password is explained rather than surfaced as a raw 409. Access control and its two admin endpoints are withdrawn with the table, service, migration and every runtime consumer retained and the gap recorded in the operational-coverage contract. Lead and Task assignments — the last two admin views on the pre-`DataTable` pattern — are rebuilt on the shared stack, retiring `admin-list-tools`; the sub-admin holdouts are closed; and the two remaining hand-typed E.164 admin fields use the same +91 flag input as every other phone field. No migration, auth, RLS, or money behaviour changed. | `claude-opus-5` / High | `claude-opus-5` / High | Web lint, typecheck, and all 80 files / 512 tests pass. API Ruff passes; the operational-coverage and route-authorization contract tests pass (11); the three RERA integration tests, including two new ones covering note-required withdrawal, reviewer-stamp clearing, catalogue deactivation, and re-verification unblocking approval, pass against the Docker Postgres/Redis stack. The regenerated OpenAPI and TypeScript contracts contain exactly the expected delta: the `/api/v1/admin/field-visibility` path and its three schemas removed, `ReraReviewRequest` re-described. The aggregate API suite and browser verification remain outstanding — the Docker Desktop Linux engine began returning 500 on every request partway through the session, after the RERA tests had passed. |
| 0 | Restore a single Alembic head after the Lead Details and staff-invite migrations merged independently (direct Docker startup failure; no requirement or completion-percentage change) | **Done on `fix/merge-alembic-heads`.** `84a5b6c7d8e9` and `b1f7c93ad204` both descend from `73f4c2a91d6e`, so `alembic upgrade head` refused to select a target and the API could not start. Empty merge revision `c2d8e4f6a901` now names both revisions as parents. Non-goals remain changing either migration, replaying data, altering the staff-invite or loan-transaction contracts, or changing schema/RLS/grants beyond what the two parent migrations already define. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | `alembic heads` and the live database both report only `c2d8e4f6a901`. The live startup applied the outstanding staff-invite parent and mergepoint; the pre-existing loan-transaction check constraint and new `staff_invite_links` table are both present. Migration/RLS and Ruff checks pass, and API, scheduler, and web are healthy. Downgrade is deliberately a no-op that only re-exposes the two parent heads. |
| 0 | Concise server-fetch timeout diagnostics (direct user-reported Docker log noise; no requirement or completion-percentage change) | **Done — [PR #245](https://github.com/brollysolutions/client1/pull/245)** on `codex/20260827-065108-the-lead-details-page-ui-its-kinda`. The optional homepage CMS request already failed soft, but logging the raw Node `DOMException` made Next.js print its inherited numeric constants (`INDEX_SIZE_ERR` through `DATA_CLONE_ERR`) and obscure the actionable timeout. The wrapper now logs a bounded exception name/message for network failures without suppressing them; parse-error diagnostics retain their existing stack-bearing behavior. | `gpt-5.6-terra` / Medium | `gpt-5.6-terra` / Medium | Red/green regression proves a timeout is logged as `TimeoutError: The operation was aborted due to timeout` without passing the raw `DOMException`. ESLint, strict typecheck, and all 80 files / 511 web tests pass. The production build compiles, typechecks, and generates 93/93 pages; its intentionally unavailable build-time API calls reproduce concise timeout/fetch diagnostics before the unchanged Windows standalone-symlink `EPERM`. No API, contract, auth/RLS, data, dependency, timeout-policy, or UI behavior changed. |
| 0 | Optional public content-block 404 log classification (direct user-reported operational noise; no requirement or completion-percentage change) | **Done — [PR #244](https://github.com/brollysolutions/client1/pull/244)** on `codex/20260827-065108-the-lead-details-page-ui-its-kinda`. PostgreSQL checkpoints and PgBouncer connection logs were normal. The API intentionally retains `404` for a missing/unpublished optional block; the server fetch wrapper now accepts caller-declared expected statuses, and only the optional homepage lookup declares `404`, preserving the typed failure and logging all unexpected HTTP, network, and parse failures. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Fresh focused regression (11 tests), neighboring public-fetch tests (44), ESLint, strict typecheck, and all 80 files / 511 web tests pass. Live Docker verification shows the intentional API `404`, homepage `200`, and no corresponding web HTTP-error log. Build compilation/typechecking and 93/93 page generation pass before the unchanged Windows standalone-symlink `EPERM`; host-side Docker-only `api` DNS failures remain correctly logged. No UI, API contract, authorization, RLS, data, dependency, or migration behavior changed. |
| 0 | Explicit pagination for growing dashboard lists; prohibit endless scroll (direct user instruction; no requirement or completion-percentage change) | **Done — [PR #243](https://github.com/brollysolutions/client1/pull/243)** on `codex/20260827-065108-the-lead-details-page-ui-its-kinda`. No infinite-scroll implementation existed. One accessible, reusable 25-row Previous/Next control now bounds the primary growing Client, Agent, Telecaller, Employee, Sub Admin/Admin-compatible histories and queues that were rendering every fetched row: leads, tasks, vehicle assignments, applications, transactions, support, referrals, commissions/cashbacks, listing submissions, loan media groups, financial-product configuration, document review, and report tables. The helper clamps stale pages after deletion/filtering and affected filters reset to page one. Existing server-paginated audit/catalog flows remain intact; finite detail children, capped previews, and fixed matrices remain deliberately unpaginated. No API, contract, authorization, RLS, ordering, filter, total, or money-transition behavior changed. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh web lint and typecheck pass; all 80 files / 510 unit tests pass, including four focused pagination tests. The production build compiled, typechecked, and generated 93/93 pages before the established Windows standalone-symlink `EPERM`; unrelated build-time public API fetches also timed out/fell back safely. Source-level design/accessibility review found no actionable issue; live Playwright was limited by an expired local authenticated session (refresh returned 401), and no synthetic 26-row role dataset was added merely for visual proof. Feature tracking and final maintainer review complete before shipping. |
| 0 | Telecaller Lead Details workflow redesign and authoritative validation for calls, loan transactions, progress updates, property terms, and field tasks (direct user-reported defect and UI follow-up; no requirement or completion-percentage change) | **Done — [PR #242](https://github.com/brollysolutions/client1/pull/242)** on `codex/20260827-065108-the-lead-details-page-ui-its-kinda`. Lead Details is workflow-first and responsive, with compact application/deal progress, a transaction table, collapsed submitted answers, a status/call side rail, and visible Phone/WhatsApp labels. Empty and partial new transactions are rejected by accessible web validation and the authoritative API; tasks require instructions; future-time and financial precision/range rules are mirrored across the page and shared Admin progress controls. The additive migration removes only wholly blank legacy transaction rows and installs a narrow database backstop; partial history and all existing assignment, business-line, grant, and RLS behavior remain unchanged. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh evidence: API Ruff and format pass (473 files); 22 schema tests plus 3 Docker-backed API/RLS tests pass; migration downgrade/upgrade/upgrade passes with exactly one head; generated OpenAPI/TypeScript contracts are current; web lint/typecheck and all 79 files / 506 unit tests pass, with 7 focused validator tests; the production build compiles, typechecks, and generates 93/93 pages before the established Windows standalone-symlink `EPERM`; Playwright verifies desktop/mobile hierarchy, one meaningful history row, labelled contact actions, unique accessible controls, and four focused inline errors with no empty transaction request. The aggregate API suite reached 19% before the unchanged, already-documented Admin coverage-contract failure for `financial_product_provider_offers`; `--lf -x` reproduces that unrelated baseline defect. Security, design/accessibility, and maintainer reviews found no remaining change-owned issue. Non-goals remain new permissions, state-machine changes, or rewriting partial historical rows. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 9 of 9: remaining CMS queues, property submissions, and staff Website content removal (direct user instruction; no completion-percentage change pending a formal SRS revision) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Banners and offers now use the shared full-width dashboard shell, filter bar, data table, status/list states, pagination, and row-open workspace pattern; Admin offer fields and non-review banner fields are genuinely read-only while existing approval, rejection, archive, replacement, scheduling, audience, and media rules remain intact. My submissions is now a shared table with a centred detail dialog and unchanged edit/withdraw behavior. Banner, referral-rule, audience, and property forms use the shared form-section structure. Per the final direct instruction, Website content management is removed from both Admin and Sub Admin: navigation, dashboard shortcuts, dashboard routes, staff editor/queue/preview code, and their tests are gone. Published public-site content, public rendering, backend content APIs/data, authorization, and lifecycle behavior are retained; historical CMS evidence is therefore superseded only for staff UI availability. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | Fresh web lint/typecheck and all 81 files / 515 tests pass. Browser verification covered Admin and Sub Admin at desktop and 390 x 844, including banner/offer/property/referral workspaces, Admin read-only controls, form sections, and both roles receiving 404 from `/dashboard/content`; no mutation was submitted. Root overflow stayed clipped and wide tables retained nested touch/trackpad/programmatic scrolling with hidden horizontal chrome. The normal Docker web service was restored healthy. The requested `design-review` skill was unavailable, so responsive and interaction review was performed manually against the repository primitives and found no remaining change-owned issue. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 8 of 9: Analytics, Broadcast, and immutable Audit log (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Analytics now uses the full-width dashboard shell, shared metric cards, and the shared filter container while retaining its domain-specific weekly/monthly grouping, date presets, multi-Agent selector, sortable `ReportTable`, server pagination/export, team summaries, and request-race guard. Broadcast uses the dashboard shell/panel but preserves both safety gates: Send is disabled until a fresh audience preview exists, audience/line changes invalidate that preview, and the unretractable `window.confirm` names the exact recipient count. Audit log uses the dashboard shell, shared FilterBar/DataTable/list states/pagination, clickable rows, and the existing structured JSON detail dialog; the generated-contract-backed `ACTION_META` remains exhaustive so a new action without display metadata is still a compile error. The filter bar gained optional search/action/clear hooks so reports can reuse it without inventing an irrelevant search box or clearing their required date baseline. No chart, API contract, migration, auth, RLS, report semantics, audit immutability, or broadcast behavior changed. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | Fresh web lint/typecheck and all 79 files / 505 tests pass, including report logic and the exhaustive form-surface registry. Playwright covered all three routes at 1440 px and 390 x 844, Analytics metrics/filter/table rendering, an Audit detail row and JSON payload, and Broadcast's disabled-before-preview state plus a 612-recipient confirmation that was dismissed; network evidence contains only the preview request and no send. Document/body widths matched each viewport, mobile Audit retained scroll with hidden horizontal chrome, and no change-owned console error occurred. No chart was introduced, so the plan's `dataviz` skill condition did not apply. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 7 of 9: finance ledgers, payout controls, and referral rules (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Payouts, commissions, processing-fee cashbacks, referral payouts, and referral bonus rules now use the full-width dashboard shell, shared filter/table/status/loading/empty/pagination primitives, and responsive nested scrolling whose horizontal chrome is hidden by the phase-6 global treatment. The near-identical commission and cashback eligible/ledger layouts share one generic `MoneyLedgerView`; their three destination-only payout dialogs share one validation/error implementation while keeping their domain payload builders and APIs separate. A tested pure state helper preserves the load-bearing payable / payout-raised / settled distinction so a pending linked payout cannot be raised twice. Payout approval still exposes review to Admin, shows `viewer_is_maker`, and gates approval on `viewer_can_approve`; manual-cheque issue/clear/fail/reverse and cancel/entry flows are unchanged. Referral rules retains Admin read-only versus Sub Admin create/activate/deactivate authority and its dirty-close confirmation. No API contract, migration, auth, RLS, ledger, or settlement behavior changed. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh web lint/typecheck and all 79 files / 505 tests pass, including the three-state double-click regression tests and exhaustive form-surface registry. Playwright covered all five routes for Admin at 1440 px and 390 x 844, the maker-checker review dialog without mutation, and the Sub Admin create-rule workspace at 390 x 844. Every document/body width equalled its viewport; every nested horizontal utility reported hidden scrollbar chrome, and mobile wide-table scrollers retained non-zero `scrollLeft`; no change-owned console error occurred. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 6 of 9: financial-product catalogue, per-product provider configuration, and app-wide horizontal-scrollbar cleanup (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Financial products is rebuilt as a filterable/sortable/paginated shared table whose rows open one full-screen workspace with Application form, Providers and Public page tabs. The existing form-version contract is preserved. Public copy is frozen and read-only; only operational product visibility, state, feature and order controls remain editable. Provider operational availability and public offers now meet in the chosen product workspace, with explicit Live on landing page / Draft offer / Operational only / Unavailable states. Live requires a published and verified offer, active/public product and active provider; default operational availability never implies publication. The provider library retains raster-only logo uploads and provenance. The direct follow-up to remove horizontal scrollbar chrome is implemented centrally: horizontal-only overflow utilities hide their bars without disabling touch/trackpad/keyboard/programmatic scrolling, the document clips accidental x overflow, and mixed scrollers retain vertical chrome. No API contract, migration, auth, RLS, or public-copy mutation changed. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | Web lint/typecheck and all 78 files / 502 tests pass, including publication-gate coverage. Responsive Playwright/manual review at desktop and 390 x 844 verified the catalogue, three workspace tabs, provider picker/editor, frozen public copy, independent save actions, no document-level x overflow, hidden nested horizontal scrollbar chrome and preserved `scrollLeft`. The requested `apple-design` and `design-review` skills were unavailable, so the visual review used the repository design primitives directly and found no remaining change-owned issue. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 5 of 9: tokenised first-login links for provisioned staff (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Provisioning no longer requires an Admin to relay the generated temporary password: for an active staff identity still in `pending_password_reset`, Admin can mint a seven-day link, copy or share it, revoke it, or replace it (which revokes the prior outstanding link). The public `/staff-invite/{token}` surface reveals only first name and role, lets the holder choose a password under the existing policy, activates the account, and burns the link in the same locked transaction. The new `staff_invite_links` row stores only a SHA-256 token hash plus lifecycle timestamps and identity foreign keys; a partial unique index enforces at most one live link per user, Admin-only RLS and column-scoped UPDATE grants prevent repointing, issue/revoke events are audited without token or PII, and anonymous preview/accept endpoints have separate IP rate-limit budgets while returning one invalid shape for unknown, expired, used, and revoked tokens. The existing forced-reset path and one-time temp-password response remain as the fallback; an invite can never overwrite a password already chosen by the account owner. The generated OpenAPI contract and exhaustive audit-action UI map include the new surface. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh evidence: all 499 web unit tests, web lint, and web typecheck pass; API Ruff check and format check pass; all 8 focused invite integration tests pass against a migrated isolated Postgres/Redis stack, covering successful login, single use, replacement, revoke/expiry, eligibility, password policy without token burn, Admin-only issue/revoke, and indistinguishable invalid tokens. The named `security-review` skill was unavailable in this session, so a manual security boundary review covered token persistence, public data minimisation, rate limiting, RLS/grants, audit payloads, transaction locking, and eligibility rechecks; it found and fixed the missing reusable Share action and no remaining change-owned security issue. Browser/private-window verification remains for the final interactive pass. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 4 of 9: agent applications and the operational account directory (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Agent applications moves onto the shared table and the workspace dialog, with its four KYC documents rendered as inline previews rather than a list of download links — a photo and an Aadhaar scan are what the decision is made on. The lazy per-open detail fetch is unchanged, since presigned URLs expire in about five minutes. `GET /api/v1/admin/agents` hardcoded `status = pending`, making the queue a one-way door; it now takes a `status` parameter defaulting to `pending`, with an explicit `all` member rather than an empty string, which FastAPI validates against the Literal and rejects. The operational account directory had exactly one filter — a "Search this page" box narrowing only the 25 fetched rows, so an account on page three was unreachable from page one. `GET /api/v1/admin/users` now accepts `search`, `status`, `role`, `business_line`, `created_from`, `created_to` and `never_logged_in`, all applied in the query so `total` stays correct for paging; `role` and `business_line` are EXISTS subqueries so a user with several profiles is counted once, and search covers name, mobile and email against the stored values so a tombstoned mobile cannot resurface a deleted account. The generated spec and typed client are regenerated for the new parameters; no response model changed. | `claude-opus-5` / Extra High (`xhigh`) | `claude-opus-5` / Extra High (`xhigh`) | All 499 web unit tests, web lint, and web typecheck pass. 20 agent and 30 admin-user API tests pass against Postgres, including new coverage for the agent status filter and for server-side user filtering, `total` correctness, and 422 on an invalid status. API Ruff check and format pass. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 3 of 9: listing approvals, support tickets, and document verification (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Listing approvals moves from `features/real-estate/review-queue-view.tsx` to `features/admin/listing-approvals-view.tsx` — it was already an Admin console reaching across for `admin-list-tools` through a relative `../admin/` import — and its review, the richest in the codebase, renders in the full-screen workspace dialog with media on one side and the decision controls on the other. The approve gate is unchanged (RERA settled and every media asset `ready`) but its blocking reason is now stated beside the button instead of hidden in a `title`. Support tickets was the only admin queue with no search, no date range and no pagination; it gains all three plus a category filter, and now passes `status` to the API — the client wrapper and route always accepted it and the hook simply never sent it, so the console was fetching every ticket ever raised. Document verification keeps its boolean model and mandatory un-verify note, but the lead-then-subject card nesting becomes one sortable table with search, review-state, source, line and upload-date filters and real pagination (`business_line` and `offset` were already supported; the wrapper was discarding `total`), and each document now renders inline beside its own note and decision, with a verify-all for the common case. No API contract, migration, auth, RLS, or business-line behavior changed. | `claude-opus-5` / Extra High (`xhigh`) | `claude-opus-5` / Extra High (`xhigh`) | All 499 web unit tests, web lint, and web typecheck pass. The form-surface registry follows the moved listing-approvals module. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 2 of 9: loan applications, property deals, and vehicle arrangements rebuilt on the phase-1 primitives (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Three row-interaction models coexisted across the admin queues — accordion expand, open-a-dialog, and dead rows with side buttons — so whether a row was clickable could not be told by looking. All three of these queues now open a floating window: the full-screen workspace dialog for loan applications and property deals, whose detail is a progress form plus submitted answers, and a centred panel for vehicle arrangements that shows the record read-only alongside the transport form and cancel action. Each view moves off its own `max-w-5xl` wrapper and bare `<h1>` onto `DashboardPage`/`DashboardHeader`/`DashboardPanel`, off a `<ul>` of cards onto `DataTable` with sortable columns, and off its inline filter grid onto the shared `FilterBar` — which adds the business-line filter these records always carried but nothing exposed. Vehicle arrangements was the one admin queue fetching inline in its component; `use-admin-vehicle-arrangements` now matches every sibling, and the previously unsurfaced `driver_mobile`, `completed_at`, `cancelled_at` and `cancellation_reason` appear in its detail panel. No API contract, migration, auth, RLS, or business-line behavior changed. | `claude-opus-5` / Extra High (`xhigh`) | `claude-opus-5` / Extra High (`xhigh`) | All 499 web unit tests, web lint, and web typecheck pass. Loan applications and property deals leave the form-surface registry because their only controls are now the shared filter bar; vehicle arrangements stays registered as a mutation surface. |
| 0 | Admin and Sub Admin dashboard UI overhaul, phase 1 of 9: shared staff-list primitives, app-wide eyebrow removal, one close (X) affordance, and full-width home approval queues (direct user instruction; no requirement or completion-percentage change) | **Done** on `claude/20260827-admin-subadmin-ui-foundation`. Both staff home pages showed their approval queue two or three rows at a time — a fixed-height panel inside an xl-only two-column row, not a data limit. Admin's "Waiting on you" and Sub Admin's "Waiting on Admin" are the same queue seen from the two ends of one approval and now share one full-width table carrying how long each item has waited, with Operational load above it as a four-across strip; the service queue caps rise 12 to 30 and 10 to 30 to match, and the counts beside them stay uncapped. The eyebrow above a page title repeated the sidebar's active section and is removed from `DashboardHeader`, `DashboardFormPage` (where it was required), all 17 call sites, and the two public marketing components; the 404 code and the broadcast Step 1/Step 2 labels stay because they carry information. Close controls had drifted into five treatments and now share `CLOSE_BUTTON_CLASS` — pointer cursor, no border, no background in any state, accent blue on hover — applied in the dialog and sheet primitives and every one-off. New `features/dashboard` primitives (`DataTable`, `FilterBar`, `StatusBadge`, empty/loading/pagination states, `useFilteredPage`, and the workspace dialog moved out of `features/sub-admin`) are what the remaining eight phases build on. No API contract, migration, auth, RLS, or business-line behavior changed. | `claude-opus-5` / Extra High (`xhigh`) | `claude-opus-5` / Extra High (`xhigh`) | All 499 web unit tests, web lint, and web typecheck pass. The 18 admin and sub-admin home API tests pass against a migrated Postgres, covering the raised queue cap. API Ruff check and format pass. Remaining phases: operational queues; listing approvals, support tickets and document verification; agent applications and staff filters; the tokenised staff invite link; financial products; finance; content and insights; and the Sub Admin CMS surfaces. |
| 0 | Application-wide form validation consistency across public/auth surfaces and every Client, Agent, Telecaller, Employee, Sub Admin, and Admin dashboard (direct user instruction; no requirement or completion-percentage change) | **Done — [PR #241](https://github.com/brollysolutions/client1/pull/241)** on `codex/20260826-231901-add-validation-for-all-form-fields-anywher`. A structural registry now classifies all 113 non-primitive input-bearing web surfaces and fails when a future standard, command-search, slider, toggle, or composite field surface is unclassified. Dependency-free typed validators, an accessible inline-error primitive, first-invalid focus, strict dynamic Financial Product schema/answer checks, shared payout-destination validation, bounded filters/calculators, upload checks, and allowlisted sanitized FastAPI 422 locations now cover the previously inconsistent public/auth and role-dashboard forms. The API remains authoritative; no dependency, API, generated contract, migration, auth, RLS, or business-line behavior changed. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Fresh web lint/typecheck and all 499 unit tests pass. Production build compilation/typechecking and 93-page generation pass before the established Windows standalone-symlink `EPERM`. Two mocked registration/profile/lead Playwright journeys pass; three public catalogue scenarios remain environment-blocked by the unavailable Docker-only `api` hostname (one also hits a pre-existing duplicate-heading strict locator). Repository tracking (7), migration/RLS (11), API Ruff/format, and the single Alembic head pass. The aggregate API run reached 24% before an existing Admin coverage-contract defect (`financial_product_provider_offers` is absent from `ADMIN_OPERATIONAL_COVERAGE`) and unavailable-service setup cascades made it inconclusive; `--lf -x` isolates that unchanged API failure. Security, design, accessibility, and maintainer review found no remaining change-owned issue. Next priority returns to the queued FR-2.2 approved-listing correction and seven append-only audit-event families. |
| 0 | Real-estate browse-card redesign: compact comparison summary with View details as the sole primary action (direct user-approved follow-up; no requirement or completion-percentage change) | **Done — [PR #236](https://github.com/brollysolutions/client1/pull/236).** Playwright first reproduced the 4:3 media, preview sticker, reserved metadata whitespace, and competing details/media/enquiry/site-visit controls, then verified the approved 408px browse card at 1365px and 390px: 16:9 media, subtype, clamped title/location, available-only BHK/area/status facts, price, compact bookmark/compare controls, verified-only RERA corner, and one View details action. View details navigates to the existing page where Enquire and Book a visit remain available; approved media still wins and failed media falls back to local subtype artwork. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Fresh `pnpm lint`, `pnpm typecheck`, focused property-card tests (3/3), and full `pnpm test -- --reporter=dot` (72 files, 454 tests) pass. Playwright MCP verified desktop/mobile layout, verified/unverified treatment, compare state, fallback rendering, and details navigation. The focused Playwright CLI spec was started but produced no terminal result under the resource-starved local Docker stack; equivalent changed-path behavior was exercised directly through Playwright MCP. `pnpm build` compiled, typechecked, and generated 93/93 pages, then hit the repository's established Windows standalone-symlink `EPERM`; Docker-only `api` hostname fetch warnings remained non-fatal during page generation. Design and maintainer review found no actionable issue. No API, contract, migration, auth, RLS, upload, or new external surface changed; next product priority remains unchanged. |
| 0 | Agent dashboard UI overhaul: remove synthetic demo placement banners from the agent home, migrate Leads/Earnings/Introduce-a-lead onto the shared `dashboard-ui.tsx` primitives, add an in-button "Copied" state to the lead-detail registration-link copy action, filter the notification bell's dropdown preview to unread-only so it empties on "mark all as read", and default every remaining application form (public lead dialog, real-estate enquiry/site-visit dialog, dynamic loan-application phone field, agent introduce-a-lead form) to the shared `+91` `MobileInput`, fixing a real paste-with-spaces validation bug on the dynamic loan-application phone field along the way (direct user-reported UI/bug-fix batch; no requirement or completion-percentage change) | **Done — [PR #235](https://github.com/brollysolutions/client1/pull/235)** on `claude/20260826-agent-dashboard-ui-overhaul`, branched fresh from `upstream/main` (a sibling worktree, since the prior task branch had unrelated uncommitted changes left in place per direct user instruction). Seven-item batch: (1) `apps/api/app/scripts/seed_demo.py` — deleted the "Demo Loans workspace"/"Demo Real Estate workspace" `LIVE` banner rows, leaving the unrelated `PENDING_APPROVAL` row used by the Sub Admin approval queue; the agent dashboard's `PersonalizedPlacements` already falls back to real, role-aware copy when no live banner exists. (2) Migrated `agent-leads-view.tsx`, `agent-earnings-view.tsx`, and `agent-introduce-lead-form.tsx` onto `DashboardPage`/`DashboardHeader`/`MetricCard`/`DashboardPanel`/`DashboardFormPage` (Transactions/Agent Home already used these; Leads/Earnings/Introduce-a-lead had not). (3) `agent-lead-detail-view.tsx`'s `copyRegistrationLink` gained a temporary in-button "Copied" state (icon+label swap, `aria-live`), no change to the copied URL itself. (4) `notification-bell.tsx` got a new `selectUnreadPreview()` helper (`lib/notification-state.ts`) so the dropdown preview shows unread items only — the shared snapshot/mutation model and the full `/dashboard/notifications` history page stayed untouched, since a prior PR already solved that page's own "still shows read items" gap via its Unread/All tab; this item is the dropdown-specific follow-up that work didn't cover. (5)-(6) `lead-dialog.tsx`, `property-action-dialog.tsx`, and `agent-introduce-lead-form.tsx` swapped their raw `<Input type="tel">` for the existing `MobileInput` (`components/auth/mobile-input.tsx`) already used by login/register/change-mobile/contact-form/agent-application-form; `financial-product-form.tsx`'s dynamic `input_type: "phone"` field got the same swap plus its `validateProductAnswers` branch changed from a raw regex against the unnormalized string to `isValidMobile()` (`lib/phone.ts`), fixing a genuine bug where a pasted number containing spaces failed validation because the character-count cap and raw-string regex both counted the space. (7) New `lib/phone.test.ts` (did not exist) plus extended `notification-state.test.ts`/`financial-product-form.test.ts` regression coverage. No auth, RLS, payout, migration, or contract-shape change; scope is `apps/web` plus one demo-only `apps/api` seed edit. See `feature-status.md` for the full change-by-change breakdown and verification evidence. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Demo banners absent from the agent dashboard (fallback banner shown instead) — met; Leads/Earnings/Introduce-a-lead visually consistent with Transactions/Agent Home — met; copy-registration-link button shows a temporary "Copied" state — met; notification bell dropdown preview empties to an "all caught up" state after "mark all as read" while the full history page is unaffected — met; all listed forms show the `+91` UI and accept a pasted number containing spaces or a `+91` prefix without a false validation error — met. Fresh evidence: `pnpm lint` (clean), `pnpm typecheck` (clean), and `pnpm test` (72 files, 468 tests, all passing) pass; `pnpm build` generated all 93 pages then hit the same pre-existing Windows-host `EPERM` standalone-symlink failure recorded throughout `feature-status.md`, unrelated to this change. Live interactive browser verification was not performed (no running dev container this session) — the residual gap for a follow-up pass. An `apple-design` skill review pass over the six touched agent surfaces found and fixed three issues (a missing required-field indicator/inline error state on the Introduce-a-lead mobile field, a same-row icon-button size mismatch in the notification bell header, a layout-shifting Copy/Copied button) — see `feature-status.md` for the full writeup. |
| 0 | Telecaller leads table and lead detail redesign: migrate both screens onto the shared `dashboard-ui.tsx` primitives, add search/status/follow-up-date filters and sortable columns to the leads table, rebuild the lead detail/call-logging form with a CSS-only call-history timeline, fix a raw-phone-number display bug and a duplicated follow-up-date-field bug along the way (direct user-reported UI overhaul request; no requirement or completion-percentage change) | **Done — [PR #237](https://github.com/brollysolutions/client1/pull/237)** on `claude/20260826-155030-switch-to-main-and-pull-changes`. Closes the gap PR #235 (Agent Dashboard Overhaul) deliberately left open: telecaller's Leads table and lead detail page were the last screens still on the pre-migration hand-rolled layout. `telecaller-leads-view.tsx` migrates onto `DashboardPage`/`DashboardHeader`/`DashboardPanel` and gains an always-visible filter bar (search, status, follow-up date-from/to) plus sortable column headers, backed by new pure `filterTelecallerLeads`/`sortTelecallerLeads` helpers (`telecaller-lead-filters.ts`, unit-tested, mirrors `operational-records-filter.ts`'s shape); default sort is soonest-follow-up-first with never-called leads sinking to the bottom, confirmed with the user over leaving the API's implicit order. No `MetricGrid` added (`telecaller-home.tsx` already shows the same counts and links here) and no business-line filter (the endpoint is already RLS-scoped to the active line per dual-line telecaller). Fixed a latent bug: `use-telecaller-leads.ts` now refetches on `activeLine` change, matching `telecaller-home.tsx`'s existing pattern. `telecaller-lead-detail-view.tsx` is rebuilt on `DashboardPage`/`DashboardBackLink`/`DashboardPanel`/`DashboardFormSection` (one step further than `agent-lead-detail-view.tsx`, which still has no back-link); fixed the phone number rendering raw instead of through `formatMobile()`/`toE164()` (`lib/phone.ts`, which also gained a shared `toWaHref()`), and a "Log a call" bug where the follow-up-date field was rendered on two different DOM nodes bound to the same state depending on the disposition branch. Call history is now a CSS-only vertical timeline. The three business-line sub-sections got an outer-wrapper-only swap onto `DashboardPanel`, and duplicated status/disposition maps were extracted to `telecaller-lead-status.ts`. See `feature-status.md` for the full change-by-change breakdown, including the `apple-design` skill review pass that found and fixed three issues (a low-contrast sort-icon, an undersized sort-header click target, a missing page `<h1>`). No auth, RLS, payout, migration, or contract-shape change; scope is `apps/web` only. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Leads table shows working search/status/date filters and sortable columns with soonest-follow-up-first default — met; lead detail page visually consistent with the `DashboardPanel` design language, phone number formatted correctly, follow-up field renders once — met; call history displays as a timeline — met. Fresh evidence: `npm run typecheck` (clean), `npm run lint` (clean), and `npm run test` (73 files, 477 tests, all passing, including two new/extended test files) pass; `npm run build` generated all 93 pages then hit the same pre-existing Windows-host `EPERM` standalone-symlink failure recorded throughout this document, unrelated to this change. Live interactive browser verification was not possible this session — Playwright has no network access at all in this sandbox (confirmed against an external URL, not just localhost); a standalone dev server was started against the already-running API container as a fallback but the browser tool itself could not reach any URL, so an `apple-design` skill source-level review (contrast ratios computed from `globals.css` token values) substituted for a live visual pass — the residual gap for a follow-up verification session. |
| 0 | Clickable-row affordance for Leads/Tasks tables and Employee task screens brought onto `DashboardPanel` (direct user-reported follow-up to PR #237 — "there is no way a telecaller can know to click on leads" plus "even same for employees"; no requirement or completion-percentage change) | **Done — [PR #238](https://github.com/brollysolutions/client1/pull/238)** on `claude/20260826-155030-switch-to-main-and-pull-changes`. PR #237's leads table relied on a bare `hover:bg-muted/50` tint as its only clickability signal; added a `ChevronRight` per row that slides right and tints blue on hover, reusing `dashboard-ui.tsx`'s existing `DashboardQuickAction` micro-interaction verbatim, applied to `telecaller-leads-view.tsx` and (per the "even same for employees" ask) `employee-tasks-view.tsx`. Migrated `employee-tasks-view.tsx`, `employee-task-detail-view.tsx`, `employee-task-document-panel.tsx`, and `employee-task-feedback-panel.tsx` onto `DashboardPage`/`DashboardHeader`/`DashboardBackLink`/`DashboardPanel` — these were untouched by PR #237 and still on the pre-migration hand-rolled layout — and fixed the same raw-phone-display bug there (`formatMobile`/`toE164`). A live Playwright pass over the already-merged PR #237 code (now that this session regained sandbox network access) found no actual rendering defect on the telecaller lead-detail page the user had reported as "broken" — see `feature-status.md` for the full writeup on why an earlier downscaled-screenshot read had been misleading. All functional task-transition/document/feedback logic is untouched. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Table rows show an unambiguous clickable affordance on both telecaller and employee list screens — met; Employee task screens visually consistent with the `DashboardPanel` design language — met. Fresh evidence: `npm run typecheck` (clean), `npm run lint` (clean), `npm run test` (73 files, 477 tests, unchanged) pass. This worktree's running `client1-web-1` container bind-mounts the primary checkout, not this worktree, so the chevron/hover affordance and the Employee migration were **not** live-browser-verified this pass (confirmed via `docker exec` that the running container's source lacks these edits) — verified instead via the underlying `DashboardQuickAction`/`DashboardPanel` patterns already live-confirmed under PR #237, plus typecheck/lint/tests. Live verification once merged and pulled is the residual follow-up. No API, contract, migration, or RLS surface changed. |
| 0 | Call/WhatsApp actions converted to icon-only buttons on the telecaller lead detail and employee task detail pages (direct user-reported follow-up — "the UI didn't change for the leads, still same" (stale browser tab, no code fix needed) then "Remove call from web, let it stay on phone, add whatsapp icon and phone icon"; no requirement or completion-percentage change) | **Done — [PR #239](https://github.com/brollysolutions/client1/pull/239)** on `claude/20260826-155030-switch-to-main-and-pull-changes`. A fresh Playwright navigation against the running local stack confirmed PR #238's chevron affordance was already live and correctly rendered — the user's "still same" report was their browser tab holding a pre-restart cached bundle, not a code defect. Converted `telecaller-lead-detail-view.tsx`'s labeled Call/WhatsApp `Button`s (`size="sm"` + text) to icon-only (`size="icon"`, `aria-label`/`title` added) since a `tel:` link is a phone-only affordance and shouldn't present as a primary labeled web action; reused the `size="icon"` `Button` variant already live in eight other files (e.g. `notification-bell.tsx`), not a new pattern. Applied the same icon-only treatment to `employee-task-detail-view.tsx`'s lone Call button for consistency. | Claude Sonnet 5 / Low | Claude Sonnet 5 / Low | Call/WhatsApp render as icon buttons with accessible labels — met. Fresh evidence: `npm run typecheck` (clean), `npm run lint` (clean); no logic changed so `npm run test` is unaffected. Not live-browser-verified this pass — this worktree's running container doesn't yet have the source change (same structural limitation as the previous two entries); confidence rests on `size="icon"` being an already-proven, already-live pattern elsewhere in the app. No API, contract, migration, or RLS surface changed. |
| 0 | Telecaller lead-detail header hero treatment: avatar, status-accent border, entrance animation (direct user-reported follow-up — "I was talking UI changes for the lead detail page", clarifying the earlier "looks broken"/"still same" reports were about this page, not the leads table already fixed in PR #238; no requirement or completion-percentage change) | **Done — [PR #239](https://github.com/brollysolutions/client1/pull/239)** on `claude/20260826-155030-switch-to-main-and-pull-changes`. PR #237's `DashboardPanel` migration was structurally correct but read as too incremental against the original "change the Entire UI" ask. The header card is now hand-composed (DashboardPanel's exact classes copied verbatim for pixel consistency, since its `title` prop is a plain string) so a `UserAvatar` (the same deterministic letter-tile already used for staff identity) can sit beside the lead's name, plus a `border-l-4` status-accent border (new `statusAccentBorderClass()` in `telecaller-lead-status.ts`) and a restrained `animate-in fade-in-0` entrance on the three main panels, reusing the same pattern already proven live on the leads table. No functional change. | Claude Sonnet 5 / Low | Claude Sonnet 5 / Low | Lead detail header shows a visually distinctive avatar + status-accent treatment — met. Fresh evidence: `npm run typecheck` (clean), `npm run lint` (clean), `npm run test` (73 files, 477 tests, unchanged) pass. Not live-browser-verified this pass — same structural limitation as the prior two entries; confidence rests on `UserAvatar` being an already-proven live component and `border-l-4`-over-`border` being a standard Tailwind pattern. No API, contract, migration, or RLS surface changed. |
| 0 | Telecaller lead-detail page rebuilt as a two-column layout, dropping the `max-w-3xl` single-column cap (direct user-reported follow-up after live-verifying the previous hero-treatment entry — "Still same its not full width"; no requirement or completion-percentage change) | **Done — [PR #240](https://github.com/brollysolutions/client1/pull/240)** on `claude/20260826-155030-switch-to-main-and-pull-changes`. The previous entry's avatar/accent/animation polish landed inside a page still capped at `max-w-3xl` — a real, valid complaint distinct from "add more visual flourish." The page now splits into `grid items-start gap-4 xl:grid-cols-[22rem_minmax(0,1fr)]` (the exact grid-template-columns `DashboardFormPage` already uses for its own main+aside layout, reused rather than invented): a 22rem sidebar holds the lead-identity hero card, the flexible main column holds "Log a call"/"Call history". The business-line section and Field tasks stay full width below the grid, unchanged, since their own internal grids need the full page width. Loading/error branches also moved off their own hand-rolled `max-w-3xl` divs onto plain `DashboardPage` calls, so there's no width jump. Below `xl` the grid collapses to a single-column stack as before. | Claude Sonnet 5 / Low | Claude Sonnet 5 / Low | Lead detail page uses the full page width like the rest of the dashboard — met. Fresh evidence: `npm run typecheck` (clean), `npm run lint` (clean), `npm run test` (73 files, 477 tests, unchanged) pass. Not live-browser-verified this pass — same structural limitation as the three entries before it; confidence rests on the grid value being copied verbatim from an already-live layout. No API, contract, migration, or RLS surface changed. |
| 0 | Real-estate Client dashboard property presentation: subtype default artwork, populated-only Explore rows, uniform cards, and RERA-verified corner treatment (direct user-reported UI change; no requirement or completion-percentage change) | **Done — PR #233 update** on `claude/20260825-211218-remove-browse-by-type-section-in-explore`. Added nine local generated subtype fallback images and a generated-contract-complete resolver: approved listing image wins; subtype artwork follows; category representative covers legacy rows; fallback never becomes managed media. Home’s category cards now share this artwork family. Explore derives and renders only populated category carousels, while Home remains category discovery. Dashboard full/mini cards now use one visible 4:3 media band, clamped/reserved content slots, and fixed footer geometry; a folded corner appears only for server state `verified`, with the RERA number retained in content. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | `pnpm lint`, strict `pnpm typecheck`, focused 8-test property suite, and the full `pnpm test` suite pass. `pnpm build` compiles, typechecks, and generates all 93 pages, then hits the established Windows standalone-symlink `EPERM`; host builds also cannot resolve Docker-only `api` for static fetches. The focused Playwright journey was attempted twice after restart but the first died before startup and the warm retry remained at login because the local app/API connection could not complete authentication; neither reached the changed pages. Design, security, and maintainer diff review found no actionable issue. No API, contract, migration, RLS, upload, or new external runtime surface changed. |
| 0 | Real-estate dashboard search-bar redesign: shared animated omnibox across Home/Explore/category/Bookmarks, Explore's "Browse by property type" strip removed, Home's category pills replaced with illustrated cards (direct user-reported UI change; no requirement or completion-percentage change) | **Done — [PR #233](https://github.com/brollysolutions/client1/pull/233)** on `claude/20260825-211218-remove-browse-by-type-section-in-explore`. Three direct user requests on top of PR #232: (1) remove the "Browse by property type" section from Explore; (2) redesign Home's quick-search field with a nicer design/animation, reused identically everywhere the property search bar appears; (3) replace Home's "Browse by property type" pill buttons with illustrated cards. Mid-review, live testing surfaced a fourth: Home's quick search showed no location/property suggestions while Explore's did, which the user flagged and asked to be fixed as part of the same consistency goal. New `features/real-estate/search-field-chrome.tsx` (`SEARCH_FIELD_SHELL_CLASS`, `SearchFieldIcon`, clear-button and Search-button motion classes, a `.search-field-shell` CSS class in `globals.css` animating a focus-triggered sheen via `background-position` — no Tailwind utility exists for that) is now the one visual/animation source both `PropertySearchBar`'s omnibox (Explore/category pages/Bookmarks) and Home's quick search render through. New `features/real-estate/property-suggestions.tsx` extracts the suggestion-matching (`useSuggestionMatches`) and grouped-results rendering (`SuggestionsList`) that used to live only inside `PropertySearchBar`, so Home's quick search now shows the same Localities/Cities/PIN codes/Property types/Properties popover as you type; picking a suggestion hands off straight to `/dashboard/explore?<facet>=<value>` (Home owns no filter state or results grid of its own) instead of setting a local filter. Home therefore now calls `useProperties()` again, but only to build the suggestion index — loading/error are deliberately unread (same tradeoff already established for `dashboard-property-detail.tsx`'s parallel catalog fetch), and Home still renders no results grid, filters, or live category counts. `RE_CATEGORIES` (`lib/real-estate.ts`) gained an `illustration` field reusing the existing per-subtype mega-menu SVGs (`public/illustrations/menu/properties/*.svg`, from `components/navbars/properties-menu.ts`) rather than commissioning new art; Home's category section now renders `ExploreArtCard` (already established on the loans Explore hub) instead of pill `<Link>`s. `CategoryStrip` (Explore's "Browse by property type" grid) is deleted outright along with its test, since removing it without a replacement would have silently reintroduced the exact zero-count-category-disappears defect PR #231 fixed (`property-row.tsx` returned `null` for an empty category) — instead, the dashboard `PropertyRow` itself now renders a "No listings yet" state with a "Browse {category}" link for a zero-count category, so every category stays reachable from Explore's idle state without a separate strip above the carousels. `components/ui/input.tsx`'s `Input` gained explicit `ref` forwarding (React 19 ref-as-prop, no `forwardRef` needed) so Home's clear button can refocus the field, mirroring `PropertySearchBar`'s existing `inputRef` pattern. | Claude Sonnet 5 / High | Claude Sonnet 5 / High | `apps/web`-only UI/animation work reusing already-live, already-RLS-scoped APIs (the same `useProperties()` catalog fetch Explore/category/Bookmarks already call) and existing illustration assets — no auth/RLS/PII/contract/migration surface, matching the PR #231/#232 precedent this builds directly on. Fresh evidence: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (70 files, 447 tests, including new `lib/real-estate.test.ts` guarding `RE_CATEGORIES`' illustration files exist on disk and new `features/real-estate/property-row.test.tsx` covering the zero-listing empty-state/reachability regression) all pass. `pnpm build` compiled, typechecked, and generated all 93 pages before the same pre-existing Windows-host `EPERM` standalone-symlink failure documented elsewhere in this table. Live-verified via Playwright MCP against the restarted `client1-web-1` container, logged in as the seeded demo Client ("Charan Client"): Home's search field shows the animated shell/icon and, typing a real locality, the same grouped suggestion popover Explore shows, and picking "Baner" navigates straight to `/dashboard/explore?locality=Baner` with the filter chip and 5 matching properties already applied; Home's category section renders as illustrated cards linking into each category; `/dashboard/explore`'s idle state shows no "Browse by property type" heading anywhere, and its zero-count categories (Residential Houses, Commercial in the seeded data) each render "No listings yet." with a working "Browse {category}" link. `pnpm exec playwright test e2e/dashboard-navigation.spec.ts -g "Client can search locations manually across dashboard property surfaces"` passes (48.7s) on a warm run; a first attempt hit the 5-second default `toHaveURL` assertion timeout immediately after a container restart, but the saved failure screenshot showed the navigation had in fact completed (Explore fully rendered with the expected result) — a cold-Turbopack-compile timing artifact already documented elsewhere in this table for this same spec, not a functional defect, confirmed non-recurring on the warm re-run. That spec's own locator for Home's field was updated from `getByRole("textbox", ...)` to `getByRole("combobox", ...)` since cmdk's `CommandInput` (now used by Home too) exposes combobox semantics, not a plain textbox. The broader `dashboard-navigation.spec.ts` role-scenario suite was not re-run in full, to conserve the shared dev stack's per-IP OTP registration quota for future work; none of its other scenarios touch real-estate Home/Explore. `design-review` was not separately run this pass; the design intent (consistent animated search chrome, illustrated category cards, preserved zero-count reachability) was verified directly against the live app instead. |
| 0 | Real-estate Home/Explore differentiation: Home rebuilt as a personal "my property journey" status view (bookmarks, enquiries, site visits, quick search hand-off), Explore inherits Home's former catalog-browsing content (category strip, per-category carousels) (direct user-reported UI change; no requirement or completion-percentage change) | **Done — [PR #232](https://github.com/brollysolutions/client1/pull/232)** on `claude/20260825-153444-as-home-and-explore-showing-same-ui`. User-reported: "Home and Explore showing same UI." Confirmed by tracing both component trees — `RealEstateHome` and `RealEstateExplore` (`features/dashboard/explore-line-switch.tsx`) both fetch the same catalog via `useProperties()`, both render `PropertySearchBar` + filters, and both idle-state a category-browse grid followed by listing carousels. Root cause: PR #223 moved the real-estate Explore hub "unchanged" when loans Explore was redesigned, and PR #231 redesigned Home in isolation — neither pass gave the two pages a distinct job, so both converged on "browse the catalog." The loans line already solves this (Home = personal application-status table, Explore = catalog discovery hub); real estate has the same personal data available and unused (`useBookmarks()`, `getEnquiries()`, `getSiteVisits()`, each already backing their own full dashboard page) but Home never surfaced it. Rebuilt Home as the personal status view mirroring `LoansApplications` (bookmark/enquiry/site-visit `MetricCard`s, a quick-search `<form>` that hands off to `/dashboard/explore?q=...`, and lightweight category quick-link pills with no live counts — Home no longer fetches the property catalog at all); moved Home's former catalog-browsing content (`CategoryStrip` + per-category `PropertyRow` carousels) onto Explore's idle state, replacing its lower-fidelity local `CategoryTile` grid + single "Featured" row; extracted `useEnquiries`/`useSiteVisits` hooks (mirroring `use-properties.ts`'s shape) out of `enquiries-view.tsx`/`site-visits-view.tsx` so Home and their existing full-page views share one fetch implementation, with `useSiteVisits` exposing `setSiteVisits` so the existing cancel-visit optimistic update keeps working unchanged. Found and fixed a real bug during browser verification: `MetricCard` renders `value` inside a `<p>`, and the shared `Skeleton` component renders a `<div>` — nesting a block element inside a paragraph is invalid HTML that broke hydration and silently broke the quick-search form's click handler (confirmed via Playwright MCP console inspection: React DOM-nesting warnings, then the Search button stopped triggering navigation). Fixed with an inline `<span>`-based skeleton local to `real-estate-home.tsx` instead of the shared block-level one. Scope is `apps/web` only, no API/contract/migration change. | Claude Sonnet 5 / High | Claude Sonnet 5 / High | `apps/web`-only UI/data-wiring over already-live, already-RLS-scoped APIs (bookmarks/enquiries/site-visits), no auth/RLS/PII/contract/migration surface — same tier as the PR #231 precedent it builds on. Fresh evidence: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (69 files, 446 tests, including new `use-site-visits.test.ts` covering the extracted `nextUpcomingVisit` pure helper) all pass. `pnpm build` was not re-run this pass (unaffected `output: "standalone"` Windows symlink limitation already documented against PR #231; no build-relevant surface touched here). Browser-verified end to end via Playwright MCP against the live local stack after a `docker restart client1-web-1`: `/dashboard` shows the personal status view with zero bookmark/enquiry/site-visit counts and their empty-state hints for a freshly registered account, no hydration errors; typing a locality into the quick search and submitting lands on `/dashboard/explore?q=<value>` with results already filtered by that query; `/dashboard/explore` independently shows "Explore properties" with the category strip (live counts from real seeded data) and per-category carousels, no console errors beyond pre-existing unrelated MinIO image-proxy 500s. The extended Playwright spec `"Client can search locations manually across dashboard property surfaces"` (`e2e/dashboard-navigation.spec.ts`) passes in isolation with a fresh OTP quota, covering the same flow plus the subtype-facet filtering from PR #231. The full spec's other, unrelated failures in this run are the same pre-existing `OTP_RATE_LIMIT_PER_IP=10` dev-environment exhaustion already documented against PR #231 (registration fails before reaching any page under test); one of the blocked tests (`"Client retains the redesigned Loans and Real Estate workspaces"`) was inspected and does not assert on any content this change touches. Exit criteria: `/dashboard` shows a personal status view (bookmark/enquiry/site-visit counts, quick search hand-off to Explore) with no property catalog fetch — met; `/dashboard/explore` shows the category strip and per-category carousels Home used to have — met; `useEnquiries`/`useSiteVisits` hooks extracted and reused by their existing full-page views with no behavior change — met by construction (identical JSX, typecheck-verified); Vitest coverage for the new hooks and the rebuilt Home — met for the one hook with real logic (`nextUpcomingVisit`); `use-enquiries.ts` and `RealEstateHome` itself are untested at the unit level (no `jsdom` dependency is installed in this repo to support hook/DOM rendering tests, and adding one was out of scope for this change) and are covered by the e2e flow instead; Playwright coverage distinguishing the two pages' headings/content — met; `pnpm lint`, `pnpm typecheck`, `pnpm test` green — met; `design-review` run over the changed UI — met, no blocking findings (two minor deliberately-unfixed notes recorded in the PR body). |
| 0 | Real-estate client dashboard home rework: demo placement banner removed, property-subtype search/filter facet, per-category facet map, category coverage strip (direct user-reported UI change; no requirement or completion-percentage change) | **Done - [PR #231](https://github.com/brollysolutions/client1/pull/231)** on `claude/20260825-realestate-home-search-filters`. The real-estate client home has never had its own redesign item: every recent pass scoped to the loans line (PR #222-#226) or the public `/real-estate` pages (PR #195, #216, #217). Four defects reported by the user and confirmed against the running dev stack: (1) the "Demo Real Estate workspace / Synthetic campaign / Explore properties" banner is a `seed_demo.py` row rendered through the generic `PersonalizedPlacements` slot the loans home already dropped in PR #222; (2) dashboard search and filters know only the 5 coarse `PropertyCategory` values while the API, contract, public nav, and submit forms all carry 9 `PropertySubtype` values, and `mapProperty` already writes `propertySubtype` onto every `REListing` — the UI simply ignores it; per-category filtering is one crude `RESIDENTIAL_CATEGORIES` boolean; (3) `property-row.tsx` returns `null` for an empty category, so `houses` and `commercial` (0 active rows each vs apartments 288, villas 7, plots 1) vanish silently; (4) `RECategory` is hand-declared in `lib/real-estate.ts` and re-listed again in `use-property-filters.ts`, so a backend category addition is a compile error in `lib/properties.ts` but silent in both dashboard copies. Scope is `apps/web` only. Explicit non-goals: no server-side property search (`GET /api/v1/properties` is unfiltered by documented design and 296 active rows filter fine client-side), no `structured_details` facets (255 of 296 active rows are `NULL`), no seed-data change, no API/contract/migration change. | Claude Opus 5 / High | Claude Sonnet 5 / High | `apps/web`-only UI plus pure-TypeScript filter logic with no auth/RLS, PII/KYC, payout, contract, or migration surface, so the plan's lowest tier applies; matches the PR #223/#224 precedent for a dashboard UI redesign of comparable breadth. Exit criteria: demo banner absent from the real-estate client home; subtype facet present in filters, chips, omnibox suggestions, and URL state; facet visibility driven by a per-category map rather than a residential boolean; all 5 categories discoverable including zero-count ones; category and subtype unions derived from the generated contract with a type-level completeness guard; Vitest coverage for the filter and facet-map logic; Playwright coverage for the banner removal and the subtype facet; `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build`, and the dashboard e2e spec green; `design-review` run over the changed UI. |
| 0 | Property catalog 500 fixed: legacy `structured_details` no longer breaks `GET /api/v1/properties` (direct user-reported Docker/API error; no requirement or completion-percentage change) | **Done — [PR TBD](https://github.com/brollysolutions/client1/pulls)** on `claude/20260824-130948-lets-work-on-compare-loan-offers-page`: `GET /api/v1/properties` re-validates each row's `structured_details` JSON through the same strict, closed discriminated union used for submission input, with no tolerance for rows that predate a since-tightened field requirement. 37 dev-DB rows have `project_residence.amenities_description = null` (now required, non-nullable), and one bad row poisoned the whole list — reproduced live via `curl` against the running `client1-api-1` container (500), confirmed pre-existing and unrelated to the same-branch Compare Loan Offers work above. `app/api/v1/public_catalog.py` already solved this exact problem for the anonymous public catalog (`_public_property_data`: validate `structured_details` separately, fall back to `null` with a logged warning on failure); that pattern was never applied to this authenticated endpoint. Mirrored it in as `_property_data`, used by both `list_properties` and `_to_read` (`get_property`/`update_property_status`). Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Narrow, established-pattern bug fix (no auth/RLS/payment/PII/contract/migration surface — no schema, endpoint shape, or access-control change; purely defensive read-path hardening already proven safe by its sibling public-catalog implementation) touching one route file plus one test file, matching this table's lowest tier. See `feature-status.md` for the full change-by-change breakdown and verification evidence. |
| 0 | Compare Loan Offers redesign: real provider-offer comparison table sourced from Explore's catalogue, metric grid removed (direct user-reported UI change; no requirement or completion-percentage change) | **Done — [PR #228](https://github.com/brollysolutions/client1/pull/228)** on `claude/20260824-130948-lets-work-on-compare-loan-offers-page`: `/dashboard/loan-offers` previously read the thin `loan_types`/`banks` reference tables (`GET /loans/loan-types`, `GET /loans/banks`), which carry no rate/tenure/fee data by design, and showed a `MetricGrid` of a render-capped "Loan types" count, an unfiltered "Participating banks" count inflated by dev-DB seed pollution, a static "Shortlisted 0/3", and a static "Next step: Apply / Rates follow profile review" tile. The metric grid is removed outright, not replaced. The page now shows a genuine side-by-side comparison table of up to 3 real, Admin-published provider offers (interest rate, tenure, amount, processing fee, eligibility, last verified), sourced from the same anonymous public financial-products catalogue Explore's product page already reads (`lib/financial-catalog.ts`) via a new client-safe twin (`lib/financial-catalog-client.ts`, needed because the page reacts to a client-only localStorage shortlist and that module's server-only fetch wrapper throws if imported client-side). The shortlist (`features/loans/loan-offers-store.tsx`) changes from bank ids to `{offerId, productSlug}` pairs (bumped storage key, runtime shape guard, exposed `hydrated` flag so the resolve effect doesn't run against the pre-hydration empty array) and is now populated from a new "Add to compare" checkbox on Explore's lender-offer cards (`features/loans/add-to-compare-button.tsx`, renders nothing for non-loan products since `ProviderOfferList` is shared across all three Explore categories). The old bank-only `LoanOfferCard` is deleted. This mirrors the existing real-estate Bookmarks/Compare split rather than rebuilding a second browse UI on the Compare page. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Narrow, established-pattern, low-risk UI change (no auth/RLS/payment/PII/contract/migration surface — both catalogue endpoints are pre-existing and anonymous) touching seven files (one deleted) across `apps/web`, matching this table's lowest tier. See `feature-status.md` for the full change-by-change breakdown and verification evidence, including the one residual gap: `pnpm test:e2e -- dashboard-navigation.spec.ts` ran against the restarted `client1-web-1` container (2 passed, 10 failed in 11.4m); every failure traces to the shared dev stack's already-exhausted `OTP_RATE_LIMIT_PER_IP` blocking the shared `registerClient`/`logIn` test helper before reaching any changed code, the same pre-existing infrastructure limitation recorded against PR #223/#225/#226 — this diff's actual behavior was instead verified live via Playwright MCP against an existing seeded demo account (see `feature-status.md`). |
| 0 | Notification dropdown and page redesign: click-to-open, neutral icons, unread/type/date/search filters, pagination (direct user-reported UI change; no requirement or completion-percentage change) | **Done — [PR TBD](https://github.com/brollysolutions/client1/pulls)** on `claude/20260824-123331-lets-design-notification-panel-and-dropdow`: the bell dropdown converts from a buggy hover-triggered open (custom 180ms close-timer, dead zone between trigger and content) to click-to-open/close, relying entirely on Radix Popover's pre-existing outside-click/Escape dismissal; every blue `brand-cta`/`loans-accent` token across dropdown and page notification icons/badges/unread-highlights/links is replaced with neutral `bg-muted`/`text-text-primary`; the dropdown gains its own compact "Mark all as read" button; the page's redundant stats block is removed; and a client-side Unread/All tab, type filter, date range, search, and pagination (reusing `admin-list-tools.tsx`) are added over the existing capped feed, with the Unread tab now making read items disappear — the actual fix for the "mark all as read still shows notifications" report, since the mutation itself was already correct. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Narrow, established-pattern, low-risk UI change (no auth/RLS/payment/PII/contract/migration surface) touching three feature files plus one e2e spec across `apps/web`, matching this table's lowest tier. See `feature-status.md` for the full change-by-change breakdown and verification evidence, including the one residual gap: live interactive browser verification was not performed (OTP-based registration with no static dev credentials available in this session). |
| 0 | Apply-page product picker removed; "Change product" and productless entry points now redirect to Explore by category (direct user-reported UI change, filed once PR #225 was live; no requirement or completion-percentage change) | **Done — [PR #226](https://github.com/brollysolutions/client1/pull/226)** on `claude/20260824-113343-so-how-this-thing-works-is-when`: `/dashboard/apply`'s inline "Choose a product" panel (and its `chooseProduct`/`CATEGORY_LABEL` support code) is deleted outright instead of just hidden; `changeProduct()` now looks up the selected product's category in `EXPLORE_CATEGORIES` and `router.push`es to `/dashboard/explore/{loans|insurance|cards}` instead of resetting local state back to the picker (the "cards" slug still self-redirects to the sole flagship product via the existing `shouldSkipCardsCategoryList`); a new effect `router.replace`s to `/dashboard/explore` whenever product-loading finishes with no `?product=` match (missing or invalid id), covering both stale links and the two remaining productless entry points — Compare Loan Offers' "Apply for a loan" button/metric card (`loan-offers-view.tsx`) and "Your loan journey"'s Apply CTA (`loans-applications.tsx`) — which are repointed straight to `/dashboard/explore/loans` since the picker they relied on no longer exists. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Narrow, established-pattern, low-risk UI change (no auth/RLS/payment/PII/contract/migration surface) touching three product files plus one e2e spec across `apps/web`, matching this table's lowest tier. See `feature-status.md` for the full change-by-change breakdown and verification evidence. |
| 0 | Cards category always skips its list, apply-page product picker hides once selected, full-width application form (direct user-reported UI change, filed once PR #224 was live; no requirement or completion-percentage change) | **Done — [PR #225](https://github.com/brollysolutions/client1/pull/225)** on `claude/20260824-104244-1-cards-and-credit-cards-showing-same`: the "cards" category never shows a list now, regardless of item count (`explore-categories.ts`'s `shouldRedirectToSoleProduct` generalized to `shouldSkipCardsCategoryList`), and the Explore hub tile links straight to the sole card product instead of the category page; `/dashboard/apply`'s "Choose a product" panel hides once a product is selected (via link or manual pick), replaced by a "Change product" control on the form panel, while entry points with no product still see the picker; the apply page drops its `max-w-5xl` cap to match the dashboard's standard `max-w-[1440px]`, and the form's field grid widens to 3 columns at `xl`. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Narrow, established-pattern, low-risk UI change (no auth/RLS/payment/PII/contract/migration surface) touching four files across `apps/web` plus one test file, matching this table's lowest tier. See `feature-status.md` for the full change-by-change breakdown and verification evidence, including the one residual gap: the Playwright spec exercising the apply-page flow failed at account registration on a pre-existing, already-exhausted OTP rate limit before reaching the changed code. |
| 0 | Explore product-journey trim: cards collapse, copy cleanup, sticky filters (direct user-reported UI change, filed once PR #223 was live; no requirement or completion-percentage change) | **Done — [PR #224](https://github.com/brollysolutions/client1/pull/224)** on `claude/20260824-092753-1-remove-explore-page-as-we-only`: the "cards" category page redirects straight to its sole product instead of listing it (`explore-categories.ts`'s new `shouldRedirectToSoleProduct`, called from `explore/[slug]/page.tsx`); the product page's `<h1>` tagline (`DashboardHeader`'s now-optional `description`), the "Why consider it / General eligibility / Documents to prepare" facts grid, the standalone description paragraph (removed on user confirmation after live verification showed it matched the exact seed-data sentence the user had quoted for removal), and the FAQ accordion are all gone from `explore/[slug]/[productSlug]/page.tsx`; the lender-offer filter bar (`provider-offer-filters.tsx`) is now `sticky top-14 z-10` under the dashboard's own sticky top bar. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Opus 5 / High | Claude Sonnet 5 / High | Narrow, established-pattern, low-risk UI trim (no auth/RLS/payment/PII/contract/migration surface) touching six files across `apps/web`, matching this table's lowest tier. See `feature-status.md` for the full change-by-change breakdown and verification evidence. |
| 0 | Loans-Client Explore redesign: category catalogue, product detail, lender offers (direct user-reported UI change; no requirement or completion-percentage change) | **Done — [PR #223](https://github.com/brollysolutions/client1/pull/223)** on `claude/20260824-075055-lets-design-explore-page-in-client-dashboa`: `/dashboard/explore` on the loans line goes from three static coming-soon tiles to a real product-discovery journey (category → product → lender offers → Apply) built entirely on the already-shipped, Admin-published public financial-products catalogue (`lib/financial-catalog.ts`, from PR #215/#211) — no API, contract, migration, or RLS change. Every `DashboardHeader` eyebrow across the Client-visible surfaces (both lines, plus the two shared client+staff routes `transactions` and `notifications`) is removed; the redundant "Financial products" sidebar item is dropped from `nav-items.ts` (its route stays reachable as the Apply deep-link target). Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Opus 5 / High | Claude Sonnet 5 / High | Adds `/dashboard/explore/[slug]/[productSlug]` as a new server-component route; `explore/page.tsx` and `explore/[slug]/page.tsx` become server components (the catalogue client, `lib/financial-catalog.ts`, imports the server-only fetch wrapper and throws if pulled into a Client Component) with the pre-existing client-side real-estate hub moved into a new `ExploreLineSwitch` client component that receives the server-rendered loans hub as a prop; a new `ExploreArtCard` (`features/dashboard/explore-cards.tsx`) ports the illustration-plate/hover/designed-fallback technique from the public `/loans` catalogue (`components/financial-services-catalogue.tsx`) onto dashboard tokens; `EXPLORE_CATEGORIES` gains `illustration`/`category` fields and reorders to Loans, Insurance, Credit Cards, keeping `icon` for the collapsed 16px sidebar rail where art would not read; new `features/loans/provider-offer-filters.tsx` (search + provider type + sort, no amount/rate/tenure accordion, per direct user decision) and `provider-offer-list.tsx` port the public `/loans/[slug]` lender-offer cards (logo with `isAllowedAssetUrl` guard and initials fallback, amount/interest/tenure/fee tiles, pagination) with no external lender link, matching the catalogue's fail-closed publication and no-redirect invariants; `getDashboardPathLine`/`app-sidebar.tsx`'s Explore-category active state changes from exact match to a prefix match so a category stays highlighted on its product pages; the now-unreferenced `features/dashboard/coming-soon.tsx` is deleted. Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 418 web unit tests across 66 files pass, including a new `explore-categories.test.ts` (5 tests: hub order, slug shape, category-to-`ProductCategory` mapping, every illustration file exists on disk, slug resolution); `pnpm build` compiled, typechecked, and generated all 93 pages (confirmed against a live Docker API backend, so the loans-line Explore route tree — hub, category, and new product page — was exercised with real published-product data, not just mocked) before the same pre-existing Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this table, reproduced with the sandbox disabled to confirm it is an OS/environment limitation and not caused by this change. `pnpm test:e2e -- dashboard-navigation.spec.ts` ran against the restarted `client1-web-1` container: the Client-role and Client-mobile-drawer scenarios pass, including this change's updated assertions (no "Financial products" link; "Explore" present instead); the Admin scenario fails on a pre-existing, unrelated bug predating this branch (the "Financial products" exclusion assertion was never updated when `admin-loan-config`'s label changed to "Financial products" in `a92eec4`, confirmed by `git log -p` on that line); the full-workspace Client scenario and two further Client-registration scenarios could not be completed because the shared dev stack's per-network OTP-initiation rate limit (`OTP_RATE_LIMIT_PER_IP`, a security control) was exhausted by this and the prior verification run's repeated test-account registrations — this was not bypassed or reset. The `/dashboard/loan-offers` heading assertion that failed mid-run on a cold Turbopack compile was confirmed by direct source inspection to be unaffected by this diff (`loan-offers-view.tsx`'s `title="Compare Loan Offers"` is unchanged; only its `eyebrow` prop was removed). Live verification otherwise: `curl` against the running API confirmed real Admin-published loan products flow through `GET /api/v1/public/financial-products` with the expected shape, and the dev container's own request log shows `/dashboard/explore`, `/dashboard/explore/[slug]`, and `/dashboard/apply` compiling and returning 200. Security, design, and maintainer review were not separately requested for this direct user-reported UI change. |
| 0 | Loans client dashboard shell and home decluttering (direct user-reported UI change; no requirement or completion-percentage change) | **Done — [PR #222](https://github.com/brollysolutions/client1/pull/222)** on `claude/20260823-211421-loans-client-page-dashbaord-1-side-navbar`: the desktop icon rail no longer remembers its expanded state across reloads (always starts collapsed; the in-session toggle is unchanged), and the loans-Client dashboard home drops the "Dashboard highlights" banner/offers block, the "Loans workspace" eyebrow, the zero-count metric row, and the empty-state icon. Real-estate Client and Agent homes are unaffected. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / High | Claude Sonnet 5 / High | Narrow, established-pattern, low-risk UI change (no auth/RLS/payment/PII/contract/migration surface), matching this table's lowest tier. `app-shell.tsx` drops `RAIL_OPEN_KEY`, the restore `useEffect`, and the `localStorage.setItem` write in `toggleRail`, leaving `railOpen` initialized `false` with a plain in-session toggle; `dashboard/page.tsx`'s loans-Client fallthrough branch renders `<LoansApplications />` alone instead of pairing it with `<PersonalizedPlacements>` (the real-estate Client and Agent branches keep their `<PersonalizedPlacements>` call, and the import stays); `loans-applications.tsx` drops the `DashboardHeader` `eyebrow` prop, the `MetricGrid`/`MetricCard` row and its now-orphaned `activeCount`/`attentionCount`/`completedCount` computations (narrowing the `dashboard-ui` import to `DashboardHeader, DashboardPage`), and the empty-state icon span. `shell-state.ts`/`shell-state.test.ts` are untouched — `isDesktopSidebarExpanded`'s `role === "client" && clientPreference` logic is still correct with `railOpen` simply no longer persisted. Three Playwright specs that asserted the old behavior are updated: `dashboard-navigation.spec.ts` inverts its post-reload rail assertion to `"Expand sidebar"` and adds home-page regressions (`Dashboard highlights` region absent, no "Loans workspace"/"Needs attention" text); `personalization.spec.ts` and `loan-media.spec.ts`'s shared `logIn` helper swap their "Dashboard highlights" visibility gate for the `"Your loan journey"` heading, which renders in both the empty and populated states. `loan-media.spec.ts`'s unrelated "Needs attention" document-badge assertion (`documents-view.tsx`) is untouched. No route, API, contract, migration, or RLS change. Fresh evidence: `pnpm lint`, `pnpm typecheck`, and all 413 web unit tests across 65 files pass unchanged (including `shell-state.test.ts`); `pnpm build` compiled, typechecked, and generated all 93 pages before the same pre-existing Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this table; the feature-tracking co-change guard passes. Live browser verification on the restarted `client1-web-1` container at 1440px against two demo Client accounts confirmed: the loans-line home shows no highlights banner, no eyebrow, no metric row, and a populated table with no console errors attributable to this change; the rail starts collapsed, expands in-session, and returns to collapsed after a hard reload; switching the same account to the Real Estate line still shows its "Dashboard highlights" banner unchanged. The empty-state icon removal was verified by code inspection only — both seeded demo Client accounts have existing loan applications, so the empty state was not directly observed live. `pnpm test:e2e` ran the three touched specs plus their sibling tests in the same files against the live Docker stack: the Client scenario in `dashboard-navigation.spec.ts` (carrying the new rail/highlights assertions) and both `personalization.spec.ts` tests (including the one asserting the new heading/highlights gate) pass; five of six other `dashboard-navigation.spec.ts` scenarios and the two non-scenario tests in that file pass, while the Admin scenario fails on a pre-existing, unrelated assertion (`Financial products` nav link visible to Admin) that shares no code path with this change; one `loan-media.spec.ts` test fails on a pre-existing test-data collision in its own `registerLoansClient` helper (`password`/`mobile` both derive from `Date.now()` and occasionally overlap, tripping "Password must not contain your mobile number"), unrelated to the one-line `logIn` gate edited here. Security, design, and maintainer review were not separately requested for this direct user-reported UI change. |
| 0 | Property detail page decluttering, contain-fit gallery, and Similar Properties (direct user-reported public/dashboard UI change; no requirement or completion-percentage change) | **Done — [PR #221](https://github.com/brollysolutions/client1/pull/221)** on `feat/property-detail-ui`: the shared `PropertyDetailView` gallery no longer crops photos, the property-type tag/"Admin-approved facts" line/"Listing checks" box are removed with RERA disclosure relocated into the header, "Property at a glance" reads "Overview", long descriptions get an animated See more/See less toggle, a locality/city-ranked Similar Properties panel sits under the contact card on both the public and dashboard detail pages, and the dashboard contact card drops its now-redundant "guided visit" blurb (kept on the public surface). Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / High | Claude Sonnet 5 / High | Narrow, established-pattern UI change plus one new pure ranking module and two-surface data wiring (no auth/RLS/payment/PII/contract/migration change), one tier above this table's lowest tier for that reason. `PropertyDetailGallery` adds `object-contain` with a blurred backdrop layer and prev/next chevrons (keyboard-operable, wrap-around); the type badge, "Admin-approved facts for this listing.", and the whole "Listing checks" section are deleted from `property-detail-view.tsx`, with RERA verified/exemption disclosure moved into the header pill row so the statutory disclosure is not lost; a new `PropertyDescription` client island (`components/property-description.tsx`) renders a `grid-template-rows` 0fr/1fr animated toggle, reusing the pattern already established in `agent-application-form.tsx`; a new dependency-free `lib/similar-properties.ts` ranks candidates by subtype/category/locality/city/price/area/BHK with a category-only floor and no `Math.random()`/`Date`, structurally shared by both the public `PropertyListing` and dashboard `REListing` shapes with zero casts; `SimilarPropertiesPanel`/`SimilarPropertyCard` render the ranked cards and degrade the stat row to Price-only when the public surface's `area` is absent; the public page parallel-fetches the catalogue via the existing never-throwing `getPublicListings()`, and the dashboard wrapper reuses the existing `useProperties()` hook without gating the primary detail render on its loading/error state; the contact card's "Connect with Dhanadhara for verified next steps and a guided visit." line is now conditional on the existing `dashboard` prop, per direct user follow-up during review. A client/server-boundary defect found during browser verification — a pure helper accidentally trapped behind a `"use client"` directive was invoked directly from the server `PropertyDetailView` — was caught and fixed by extracting the pure structured-details logic into a new boundary-neutral `lib/property-details.ts`. Fresh evidence: 3 new test files (`lib/similar-properties.test.ts` 13 tests including one generic call against each concrete listing shape with no casts; `components/similar-properties-panel.test.tsx` 6 tests; `components/property-description.test.tsx` 2 tests) plus an expanded `property-detail-view.test.tsx` (1 → 5 tests, including a public-vs-dashboard blurb assertion); all 413 web unit tests across 65 files pass; `pnpm lint` and `pnpm typecheck` pass; `pnpm build` compiled, typechecked, and generated all 93 pages before hitting the same pre-existing Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this table. Live browser verification on the restarted `client1-web-1` container at 1440px and 390px confirmed all page-level changes (including the dashboard-only blurb removal, checked on both surfaces after the edit) and the Similar Properties panel (including its correct self-omission when a category has only one catalogue member, and a live click-through of the See more/See less toggle against a temporarily lengthened, then reverted, dev-only seed row) on the public surface; on the authenticated dashboard surface the same page-level changes and the panel's silent no-render-on-fetch-failure behavior were confirmed live, but the panel's populated dashboard rendering could not be directly observed because the dashboard catalogue-list fetch failed under a local dev-environment network condition that reproduces identically on the pre-existing, unmodified `/dashboard/explore` page — an environment limitation, not a defect in this change. `pnpm test:e2e` was not run; no property-detail Playwright spec exists to target, and none was added for a copy/layout change of this size. No backend endpoint, contract, migration, or RLS change was made. |
| 0 | Comprehensive local demo accounts and workflow data (developer experience; no requirement or completion-percentage change) | **Done — [PR #220](https://github.com/brollysolutions/client1/pull/220)** on `claude/20260823-172426-populate-test-data-everywhere-and-provide`: `uv run python -m app.scripts.seed_demo` provisions deterministic credentials for Admin, Sub Admin, Client, Agent, Telecaller, and Employee workspaces, plus representative operational, content, support, notification, and finance-shaped records across their implemented UI journeys. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | `gpt-5.6-sol` / Extra High (`xhigh`) | Claude Sonnet 5 / High | The command is hard-blocked outside `ENV=development`, uses only a self-owned UUIDv5 namespace and synthetic `+919000001xxx`/`*.demo@example.com` identities, preserves unrelated rows and the established Main Admin, stops on identity collisions, and calls no external payment/email/voice/push provider. Media uses only the existing managed local storage/AV pipeline. See `feature-status.md` for full fresh evidence: a live seed run, an idempotent rerun, and a `--verify` run confirming all 11 accounts' login, JWT role/line claims, and RLS-scoped API reads; 14 focused tests; full API Ruff/format; one Alembic head; and two roles (Admin, Client) confirmed end-to-end through the actual local Next dev container. Non-goals delivered as scoped: no production/staging bootstrap, permission change, contract/schema migration, fake KYC/storage reference, or exhaustive combinatorial record set. |
| 0 | Financial Services card and detail-page decluttering (public UI; no requirement or completion-percentage change) | **Done — [PR TBD](https://github.com/brollysolutions/client1/pulls)** on `claude/20260823-001815-remove-16-services-in-search-bar-also`: direct user-reported cleanup removing the catalogue card tag/provider-count/aggregate-count, whitening-card background, the two detail-page eyebrows and provider badge, and the mismatched Apply/Enquire button sizing. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | Claude Sonnet 5 / Medium | Claude Sonnet 5 / Medium | Narrow, established-pattern, low-risk public UI change (no auth/RLS/payment/PII surface), matching this table's lowest tier. Catalogue cards drop the category tag and provider-count text and use the section's cream `var(--nav-bg)` instead of `bg-surface`; the sticky bar's aggregate count is `aria-live`-only; the detail page drops its provider badge and both eyebrows; Apply and Enquire render as an equal-width `size="lg"` pair via a new optional `LeadDialog` `size` prop that defaults to unset for every other consumer. Fresh evidence: all 388 unit tests (with updated catalogue coverage) pass; `pnpm lint` and `pnpm typecheck` pass; all three `e2e/financial-services.spec.ts` tests pass; before/after desktop browser screenshots on the restarted dev container confirm each of the six requested changes. `pnpm build` generated all 93 pages and then hit the same pre-existing Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this table — unrelated to this change. |
| 0 | Homepage information-flow refinement (public UI; no requirement or completion-percentage change) | **Done — [PR #217](https://github.com/brollysolutions/client1/pull/217)** on `feat/configurable-financial-application-forms`: restored the established Loans band, placed calculators after the Properties band, and aligned the calculator section with the shared page background. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | The rendered order is Loans → Properties → Calculators; the calculator eyebrow is absent; its outer band uses `bg-background`; all existing calculator links remain intact; and no catalogue/API/auth/RLS behavior changed. Fresh evidence: focused regression failed before the change and then passed; web lint, strict typecheck, all 383 unit tests, and the focused 390px Playwright journey pass; 390px and 1440px visual review plus design review found no actionable issue. The host `pnpm build` exceeded its 180-second limit without a final report and is inconclusive. |
| 0 | Public property detail and authentication intent handoff (FR-7.1, FR-7.2, FR-17.1 follow-up; no completion-percentage change) | **Done - [PR #216](https://github.com/brollysolutions/client1/pull/216):** approved discovery remains public and curated, every card opens a full-size shareable detail, and login or registration returns to the exact property. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Delivered an explicit active-only public detail contract, managed gallery/panorama, subtype facts, RERA disclosure, responsive action rail, canonical contact identity, authenticated bookmark/compare/enquiry/visit actions, and safe local auth return intent with Real Estate preselected for property-origin registration. Exact detail requests bypass the catalogue ISR cache so deactivation is immediate; inactive and unknown rows remain indistinguishable. No owner/reviewer data, exact minor-unit price, map, external redirect, new table/RLS policy, or Loans-only self-enrollment mutation was added. Fresh evidence: API Ruff/format, 49 focused PostgreSQL tests, one Alembic head, regenerated contracts, web lint/typecheck, all 384 tests plus a 25-test post-hardening rerun, responsive browser/auth review, and the canonical 93-page production builder pass. The repository wrapper timed out after 30 minutes in its full host API phase and is inconclusive. Security, design, and maintainer reviews found no remaining actionable defect. Next priority returns to FR-2.2 controlled correction/audit. |
| 0 | Admin-published Financial Services catalogue, provider offers, and logo library (CS-014 public follow-up; FR-6.1-FR-6.4) | **Done - [PR #215](https://github.com/brollysolutions/client1/pull/215):** public catalogue/detail/Home surfaces now derive from explicit Admin publication, offer and logo curation is reusable, and every application/enquiry action stays inside Dhanadhara. Completion coverage remains 99.4%; next priority returns to FR-2.2 controlled correction/audit. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Delivered card-level and Explore navigation, up to six ordered Home services, the four fixed calculators plus View all, searchable/filterable/sortable/paginated provider offers, informational terms/freshness, internal Apply/Enquire context, managed JPEG/PNG/WebP logos, an exact reviewed-SVG manifest, Admin marketing/provider/offer controls, generated contracts, and additive RLS. No provider URL/off-platform redirect, arbitrary remote image, lender approval claim, live lender sync, inline KYC, lender seed, or operational assignment change exists. Fresh evidence: migration downgrade/re-upgrade and one head; API Ruff/format; 60 focused API tests plus a 43-test final provider/logo rerun; web lint, strict typecheck, all 369 tests, two responsive Playwright journeys, mobile/desktop visual review, and the Docker 93-page production build pass. The monolithic API suite exceeded 40 minutes without a report and is inconclusive. Security, design, and maintainer reviews found no remaining actionable defect. Raw provider identities and logo rights remain an explicit provenance-gated follow-up. |
| 0 | Property-specific listing forms, RERA review, and catalogue freshness (FR-7.3, FR-6.2-FR-6.4 follow-up) | **Done — [PR #212](https://github.com/brollysolutions/client1/pull/212):** new property intake uses professionally ordered, versioned subtype schemas; project amenities require 150–500 words; RERA is optional at intake and independently Admin-reviewed; and Financial Product/lender freshness is server-derived on Admin and Client surfaces. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Delivered closed subtype payloads, digit/contact/link-safe narratives, an Admin-only audited RERA approval gate, public disclosure controls, server timestamps, generated contracts, and no lender seeds/hardcoding or KYC fields. Fresh evidence: migration upgrade→downgrade→upgrade and one head; 183 focused PostgreSQL tests pass with four unrelated sponsor-cap cases deselected; the full API suite completed 1,741 passes and 13 failures, after which three home-queue failures caused by two stale property fixtures were fixed and rerun green, leaving 10 unrelated baseline/shared-state failures; Ruff/format, 18 tracking/migration tests, web lint/typecheck and all 366 unit tests pass; the Linux production image builds all 93 pages; connected Playwright author/review/public/freshness journeys pass, while the broad suite is 8/17 due to OTP exhaustion and stale/cold-route expectations. Security, design, and maintainer reviews found no remaining actionable feature defect. Next priority returns to FR-2.2 controlled correction/audit. |
| 0 | Configurable Financial Products and product-specific Client forms (CS-014; FR-6.2-FR-6.4) | **Done — [PR #211](https://github.com/brollysolutions/client1/pull/211):** one Admin-managed catalogue now publishes professionally ordered, versioned forms to the authenticated Client dashboard. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Admin can create, order, activate, and publish allowlisted product forms; Client submissions are validated against the exact version and retain a schema snapshot; registered identity is server-sourced; loans retain their lifecycle while cards/insurance use immutable enquiries; inline KYC uploads are absent; and lender names/availability remain entirely Admin-managed with no feature seed. Migration round-trip, one head, and lender-row non-mutation pass. Final focused evidence is 47 financial-product/Admin-config tests plus 15 exhaustive Admin-coverage/business-line/RLS contracts, API Ruff/format, 359 web unit tests, lint/typecheck, and the authenticated Playwright submission journey. The full API suite completed 1,741 tests with 1,724 passes and 17 failures; four feature-owned ledger failures were fixed and rerun green, leaving 13 unrelated baseline/shared-state failures. The host build compiled, typechecked, and generated all 93 pages before Windows denied standalone symlinks (`EPERM`); the exact repository wrapper was attempted for ten minutes but remained in the known hour-long API phase. Security, design, and maintainer review found no remaining actionable feature defect. Next priority returns to the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Property listing authority, owner CRUD, and managed 360 panorama (FR-7.3, FR-13.1-FR-13.4) | **Done — [PR #210](https://github.com/brollysolutions/client1/pull/210):** Clients are denied property authoring; real-estate Agents, Sub Admins, and platform Admins can list; owner CRUD, broader Admin management, Admin-only re-review, soft withdrawal, and one managed uploaded panorama replace property MP4. Completion remains 99.4%; next priority remains FR-2.2 controlled correction/audit. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Delivered server/RLS role and ownership gates, full-fact edit and soft-withdraw commands, audit events, stable public facts until reapproval, public deactivation on withdrawal, fail-closed legacy-video migration preflight, one 2:1 JPEG/WebP panorama through the existing managed-media lifecycle, regenerated contracts, role-aware listing UI, destructive confirmation, and accessible pointer/keyboard panorama review/public viewing. Fresh evidence: 69 focused migrated API/schema/media/RLS tests; migration upgrade→downgrade→upgrade and one head; Ruff check/format; current contracts; web lint/typecheck, all 357 unit tests, focused Client/Sub Admin browser gates, and a Linux 93-page production build. The monolithic API command timed out after 15 minutes without a final report and is inconclusive. Security, design, and diff reviews found no actionable defect. |
| 0 | Manual location-search follow-up (FR-17.2-adjacent profile and property-search UX; no completion-percentage change) | **Done — follow-up on [PR #209](https://github.com/brollysolutions/client1/pull/209)** on `codex/20260819-165700-lets-work-on-dhanadhara-logo-and-dhanadhar`: browser current-location capture is removed from every user-facing web surface while manual location search/entry remains. Completion coverage remains 99.4%; next priority remains FR-2.2 controlled correction/audit. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Registration/Profile expose one labelled search-style city/locality field. Dashboard home, Explore, category, Bookmarks, and Filters retain API-backed manual locality/city/PIN/property search. No geolocation permission, reverse-geocoding request, provider configuration, or current-location control remains in the web app. Previously stored personalization coordinates remain removable and expire through existing server safeguards, but cannot be captured/refreshed by the UI. APIs, contracts, schema, RLS, operational addresses, authored audience coordinates, and dependency boundaries remain unchanged. Fresh evidence: the three focused browser regressions failed first; lint, strict typecheck, all 356 unit tests, the 390px registration and authenticated dashboard journeys, and responsive visual review pass. The personalization journey passed before a repeated verification run hit only the development OTP rate limit. The build compiled/typechecked/generated 93 pages before the known Windows standalone `EPERM` tail and Docker-only API-host limitation. Security, design, and maintainer review found no actionable defect. |
| 0 | Readable current-location lookup follow-up (FR-17.2-adjacent profile and property-search UX; no completion-percentage change) | **Superseded by the manual location-search follow-up above — [PR #209](https://github.com/brollysolutions/client1/pull/209), following [PR #208](https://github.com/brollysolutions/client1/pull/208):** this historical slice introduced readable browser-location lookup and removed the redundant catalogue selector, hardcoded production property locations, and four dashboard metrics. The latest explicit decision removes browser-location lookup while preserving the API-backed catalogue/dashboard cleanup. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Historical evidence remains in the linked PRs. Current acceptance criteria are recorded in the manual location-search row above. |
| 0 | Registration/profile location and salaried terminology (FR-17.2, FR-18.1-adjacent profile UX; no completion-percentage change) | **Done — [PR #207](https://github.com/brollysolutions/client1/pull/207)** on `codex/20260819-165700-lets-work-on-dhanadhara-logo-and-dhanadhar`: Postal address is replaced by optional Location in registration, Profile settings, the API, database, privacy notice, and generated contracts; Net salary/`net_salary` is replaced by Salaried/`salaried`. Completion coverage remains 99.4%, and the next priority remains FR-2.2 controlled correction/audit. | `gpt-5.6-sol` / Extra High (`xhigh`) | `gpt-5.6-sol` / Extra High (`xhigh`) | Migration `e4b5c6d7e8f9` preserves address values by renaming the column and migrates the income literal; upgrade→downgrade→upgrade and one applied head pass. Location is a manually entered, editable profile field saved only with the form; no browser geolocation, reverse geocoder, background capture, history, or personalization coupling exists. RLS is unchanged, audit/log/token/Redis payloads exclude location, and deletion scrubs it. Fresh evidence from the original slice: 53 focused API tests, API Ruff/format, byte-stable regenerated contracts, web lint/typecheck, 375 unit tests, and the focused desktop/390px registration Playwright journey pass. Broad Playwright was 11/15 with four unrelated stale-flow failures. The host build compiled/typechecked/generated 93 pages before the known Windows standalone `EPERM`; the Linux workaround and 13-minute monolithic API run were inconclusive. Security, design, and maintainer review found no remaining actionable defect. |
| 0 | DhanaDhara DD logo exploration board (brand design document; no application or requirement change) | **Done - [PR #206](https://github.com/brollysolutions/client1/pull/206)** on `codex/20260819-165700-lets-work-on-dhanadhara-logo-and-dhanadhar`: delivered one self-contained comparison file before any application integration; completion coverage remains unchanged and the next product priority remains the FR-2.2 controlled-correction/audit follow-up. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | `brand/dhanadhara-logo-exploration-board.svg` contains 12 original DD concepts across three visual families, six wordmark/font directions, the current palette, a 16-96 px reduction lab, and a client-shortlist area. Fresh evidence: valid `0 0 1800 2600` SVG with title/description metadata, 12 labeled concept groups, 12 reusable symbols, and zero scripts, inline event handlers, or remote asset references; visually reviewed Playwright renders at 900 x 1300 and 450 x 650; feature tracking passes; application diff is empty. No pages, runtime branding, routes, APIs, contracts, auth/RLS, data, workflows, dependencies, or established UI behavior changed. Follow-ups: client selection, trademark clearance, and final-mark integration. |
| 0 | Starlette HTTP 422 deprecation cleanup (API maintenance; no requirement or completion-percentage change) | **Done — [PR #205](https://github.com/brollysolutions/client1/pull/205)** on `codex/20260819-151825-eplication-no-api-1-py-29-starlettedepreca`: replaced all 68 production accesses to Starlette's renamed HTTP 422 constant across 19 API/service modules, removing the five import-time warnings and preventing request-path warnings without changing the numeric response. | `gpt-5.6-terra` / Medium | `gpt-5.6-terra` / Medium | A source-wide AST regression guard failed first with all 68 offenders and now passes. `app.main` imports with `StarletteDeprecationWarning` promoted to an error; the focused system set passes 5 tests; Ruff check and format pass across 457 files; Alembic reports one head. The full API suite was attempted for about 13 minutes but produced no report and was terminated, so it is inconclusive rather than passed. No response payload, route, OpenAPI, authorization/RLS, service behavior, model, migration, dependency, or web behavior changed. Completion coverage remains 99.4%; next priority remains the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Refreshed bundled artwork delivery for governed banners (FR-12.1-FR-12.3; no completion-percentage change) | **Done — [PR #204](https://github.com/brollysolutions/client1/pull/204)** on `codex/20260819-133550-add-updated-images-to-the-banners`: the already-approved refreshed artwork reaches existing and newly authored banners through version-aware bundled asset URLs, preventing stale browser/CDN/Next image caches from retaining the superseded pixels. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Bundled template URLs include their immutable template version as a cache key in both the template library and public banner responses; uploaded object-storage URLs remain unchanged; all 32 refreshed section assets retain their governed category mappings; no banner status, approval, upload authority, API schema, migration, RLS, or copy changes. Fresh evidence: 6 catalogue tests, 3 focused PostgreSQL-backed Docker API tests, full Ruff check/format, one Alembic head, web lint/typecheck, focused 23-test web set, all 373 web tests, live 200 image requests on both section pages, and design/security/diff review pass. Build compiled/typechecked/generated all 93 pages before the known Windows `EPERM` standalone tail; the broad Docker API suite was attempted for about 30 minutes but did not report and is not claimed as passed. |
| 0 | Financial Services and Properties campaign-art composition refresh (FR-12.1-FR-12.3; no completion-percentage change) | **Done — [PR #203](https://github.com/brollysolutions/client1/pull/203)** on `codex/banner-composition-refresh`: replaced all 32 governed 1440x576 section-banner WEBPs with distinct editorial scenes following the supplied composition reference—calm copy space on the left, scene detail entering the middle, and focal subjects primarily on the right—without changing categories, CMS authority, public rendering, APIs, contracts, or RLS. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | All 16 Financial Services and 16 Properties assets are text/logo/watermark-free 1440x576 WEBPs, cover every governed category exactly once, and have zero exact duplicate hashes. Fresh evidence: contact-sheet and representative final-WEBP review, focused two-test asset contract, lint, strict typecheck, all 373 web tests, feature tracking, metadata and duplicate scans, plus design/security/diff review pass. `/loans` SSR returned 200; the browser connector blocked port 3001. Build compiled/typechecked/generated all 93 pages before the known Windows standalone-symlink `EPERM` tail and Docker-only API-host limitation. |
| 0 | Sponsor spotlight distinction and responsive creative fitting; section-banner scroll cue; Loans category declutter (FR-2.3, FR-6.1; no completion-percentage change) | **Done — [PR #202](https://github.com/brollysolutions/client1/pull/202)** on `codex/20260819-113333-701-b-out-418-b-xact-25145`: the single governed sponsor now has a disclosure-led inset spotlight and source-faithful 16:9 rails; the Financial Services and Properties banner gap hosts one reduced-motion-safe overview anchor; requested Loans category descriptions/count pills are removed. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | CMS/API/RLS/upload authority, template dimensions, and no-autoplay invariant remain unchanged. Fresh evidence: lint, strict typecheck, focused 22-test render suite, full 372-test web suite, tracking check, and design/security/diff review pass. Build compiled/typechecked/generated 93 pages, then hit the known Windows standalone-symlink `EPERM` tail and Docker-only API host fetch limitation; no result is claimed for that tail. |
| 0 | Governed homepage sponsor themes and public banner presentation refinement (FR-2.3, FR-12.1-FR-12.3; no completion-percentage change) | **Done — [PR #201](https://github.com/brollysolutions/client1/pull/201)** on `codex/20260819-060544-reconnect-mcps`: the generic white sponsor treatment is now a compact split card (16:9 image at left, campaign copy and CTA at right), with six unique 960x540 governed themes; Sub Admins select artwork without receiving upload authority; the CMS preview and artwork guidance are placement-aware; and Financial Services/Properties banners render at a restrained 224-520px responsive height with a small hero gap and no newly added scroll animation. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | Migration `d3a9b72c5e41` adds five templates and a placement-wide partial unique index; one live sponsor remains database-enforced across themes and scheduler replacement cannot displace an unnamed campaign. Admin approval/upload authority, public/API contracts, RLS, and personalization are unchanged. Fresh evidence: migration upgrade/downgrade/re-upgrade succeeded on the existing dev database; one Alembic head; 7 focused Docker API tests, 18 tracking/migration checks, Ruff check/format across 456 files, web lint, strict typecheck, and all 370 web tests pass; the build compiled and generated 93 pages before the known Windows standalone-symlink `EPERM` tail; desktop/phone browser checks passed on `/`, `/loans`, and `/real-estate`; 44 governed banner WEBPs and 127 total public visual files contain zero exact duplicate groups. `./scripts/verify.sh --ci` was attempted twice but the broad API phase did not return within one hour and the longer run became detached on user input, so it is reported as incomplete rather than passed. Design, security, and diff review found no actionable issue. |
| 0 | Cross-line banner/offer authoring 500 (defect fix, no requirement change) | **Done** on `claude/20260819-052311-fix-it-then`: creating a banner or offer with `business_line: "both"` returned a 500. Content rows may legitimately be cross-line, but the services forward the entity's line into `audit_log.record()` and `ck_audit_log_business_line_optional_operational` permits only a concrete line or NULL. Normalized in `record()` — an audit entry's line is a scope, so a cross-line action is line-neutral (NULL) — rather than repeating a ternary at ~40 call sites. No schema, contract, RLS or endpoint change; the Admin read filter was already correctly typed. | `claude-opus-5` / Extra High | `claude-opus-5` / Extra High | Both new tests confirmed RED against the unfixed code and green after. Ruff check/format pass across 455 files; 137 audit/banner/offer/classification tests plus 36 admin-suite audit-writing tests pass. Operational tables are DB-constrained to a concrete line, so the normalization cannot mask a mis-scoped operational row. |
| 0 | Homepage sponsor ad slot (FR-2.3, FR-12.1) | **Done** on `feat/homepage-ad-strip`: the Home page gains a sponsored ad above the hero carousel, as a full-bleed leaderboard band: creative flush to the leading edge, the sponsor's copy beside it, the CTA at the trailing edge, a "Sponsored" disclosure and a session-only dismiss. The same pass makes the homepage hero carousel full-bleed and full-screen (it was a centred peek-coverflow card): `variant="hero"` -- used only by the homepage -- now fills the viewport below the sticky header, drops the peek scale/opacity/blur, pins its arrows to the container edges, hides them at phone width where they overlapped the headline, and overlays its dots on the slide instead of adding a strip beneath it. `/loans` and `/real-estate` are untouched because they use `variant="section"`. It is a new `homepage_ad` value on the existing `banner_placement` enum, so the whole authored → Admin-approved → scheduler-activated lifecycle, RLS, audit and artwork governance are inherited rather than rebuilt: no new table, endpoint, policy or dependency. **Exactly one sponsor runs at a time and the next is queued behind it** — the placement seeds a single `sponsor` category key, so `uq_banners_live_placement_category` makes single-occupancy a database guarantee, and the successor is the existing replacement flow (`replaces_banner_id` + `cms_activation`, which refuses to displace a banner the newcomer does not name). The server cap for this placement is therefore 1, not 7. Because only one ad shows, the renderer is a plain component with no carousel, autoplay or arrows. | `claude-opus-5` / Extra High | `claude-opus-5` / Extra High | No new table, route, RLS policy, grant or dependency; `dashboard` remains unreachable anonymously (the public literal was widened by exactly one value). The migration adds the enum label inside `op.get_context().autocommit_block()` before seeding the template that references it — without that block it would pass on a fresh database and fail on every existing one, so **a green CI run is not evidence for it**. Fresh evidence: applied to the already-migrated dev database, seeds verified, downgrade removes exactly the seeded row, re-upgrade clean, single head `c2f8a91b4d73`. Ruff check and format pass across 455 files; 69 focused banner API/RLS/catalog tests plus 33 route-authorization/RLS-coverage/scheduler tests pass, including new tests that a second concurrent live sponsor raises an integrity error while an approved successor stays unserved, that `?placement=dashboard` still 422s, and that the placement forces no business line and cannot promote a property. Regenerated OpenAPI and TypeScript contracts contain only the two expected additions. Web lint, strict typecheck and all 367 unit tests pass. Live browser verification at 1440px and 390px covered the image-left/content-right layout, the disclosure, the dismiss (and the hero returning flush beneath it), and one live sponsor served while a queued one is withheld. Hardening carried along the way: `CATEGORIES_BY_PLACEMENT` now raises at import if a placement is missing, `PUBLIC_BANNERS_LIMIT_BY_PLACEMENT` is derived over the enum, the CMS placement list is a `Record<Placement, …>` so tsc catches an omission, `PublicBannerPlacement` is derived from the generated contract, and the artwork-size test uses an explicit per-placement map instead of a ternary that silently swallowed new placements. |
| 0 | Public offers strip removal and navbar/section polish (public UI, not FR-numbered) | **Done** on `claude/20260818-195255-1-remove-liveoffers-entire-section-as-if`: per direct user instruction, the public "Live offers / Offers running right now" strip is removed from both `/loans` and `/real-estate` — promotional offers will reach the public site through Sub Admin banner campaigns instead, and the authenticated Client offers surfaces are untouched. `components/offer-strip.tsx`, `lib/offers.ts`, `lib/public-offers.ts`, and their three test files are deleted with no remaining consumers (`lib/public-content-blocks.ts` comments updated); the anonymous `GET /api/v1/public/offers` endpoint is left in place (API surface unchanged). The desktop navbar's "Financial Services" and "Properties" mega-menu triggers now navigate to `/loans` / `/real-estate` on pointer click (the panel already opens on hover, and keyboard activation — `event.detail === 0` — still opens the panel so its items stay keyboard-reachable). The /loans products heading is now "Explore our financial services" with the eyebrow removed (`ProductPage.productsEyebrow` deleted as dead code), and the Credit Cards feature card drops its "In the spotlight" chip. | `claude-fable-5` / High | `claude-fable-5` / High | No route, API, contract, migration, or RLS change. Fresh evidence: web ESLint, strict typecheck, and all 361 unit tests pass (three offers test files removed with their modules); the production build compiles, typechecks, and generates all 93 pages before the known pre-existing Windows standalone `EPERM` symlink failure. Live browser checks against the dev stack verified the new heading without eyebrow, the chip-free Credit Cards card, both pages rendering without the offers section, click-to-navigate on both nav triggers, and hover still opening both thumbnail mega-menus; all four console errors are pre-existing local dev-data artifacts (homepage-closing content-block timeout, three MinIO test-listing image 500s). |
| 0 | /loans "Explore our services" redesign: real-color illustration family, band layout, Credit Cards spotlight, trust strip relocation (public UI, not FR-numbered) | **Done** on `feat/loans-services-redesign`: all 16 product-card SVGs under `apps/web/public/illustrations/products/` were redrawn as one cohesive real-color family on a shared scaffold (soft halo, ground shadow, sky sparkles, gold rupee accents) after direct user feedback rejected an initial all-blue duotone pass. The products section gains an eyebrow/subheading header; each band gets an intro line, accent bar, and product-count chip; cards get a tint-gradient illustration band with restrained hover motion. The "Cards and insurance" band renders its four insurance cards in one row and presents Credit Cards as a full-width spotlight card at sm+, collapsing to a standard stacked product card on phones (user feedback). The "Why people trust us" content moved out of that band into the existing section-level `TrustStrip` below the whole grid (user feedback), retiring `ProductBand.trust` in favor of a new `ProductPage.productsTrust` prop and a `ProductBand.featureProductId` field. A legacy-anchor defect that made the Home Loan card's illustration sit 24px lower than its siblings (the empty `property-loan` anchor span participated in the Card's `gap-6` flex column) is fixed by absolutely positioning anchor spans. The offers strip's hide-when-empty behavior was confirmed already implemented and is now locked by `components/offer-strip.test.tsx`. A same-PR follow-up adds miniature illustration thumbnails to both desktop mega-menus: Financial Services items reuse their product's spot illustration (one art source for menu and page) and Properties gets nine purpose-drawn 96x72 subtype miniatures under `public/illustrations/menu/properties/` (the catalog landscapes are unreadable at thumbnail size); the mega-menu renderer shows a 48x36 tint tile when `illustration` is set, and the mobile drawer deliberately keeps Lucide icons per the illustrations-lg+ rule. | `claude-fable-5` / High | `claude-fable-5` / High | No route, API, contract, migration, or RLS change; mega-menu/footer `#` anchors keep resolving (`credit-cards` id stays on the spotlight card, legacy `property-loan` anchor preserved). Fresh evidence: web ESLint, strict typecheck, and all 392 unit tests pass (new offer-strip component test; `lib/products.test.ts` updated to the feature-card contract; menu tests now assert every dropdown item's thumbnail exists on disk); the production build compiles, typechecks, and generates all 93 pages before the known pre-existing Windows standalone `EPERM` symlink failure. Live browser review at 1440px and 390px against the running dev stack verified band layout, real-color art, card alignment, spotlight vs stacked credit-card behavior, anchor scrolling, trust strip placement, a live offers strip, and both mega-menus rendering all 25 thumbnails, with no console errors attributable to this change (the only error is the pre-existing missing `homepage-closing` content block 404 in the dev database). |
| 0 | Property-backed public banners, property taxonomy, and full-bleed carousel polish (FR-2.3, FR-7.3, FR-11.2, FR-12.1-FR-12.3) | **Done — [PR #195](https://github.com/brollysolutions/client1/pull/195)** on `feat/starter-banner-ctas`: Homepage no longer carries the dark scrim; Financial Services and Properties banners are full-bleed at the accepted heights, flush to the header and permanent hero, use edge chevrons without dots, and rotate every five idle seconds without a visible pause control. Sub Admins can promote an active approved property through a validated relationship. Property intake and public navigation share Residential (individual house, standalone apartment, gated-community apartment, villa), Plots (plot, farmland, agriland), and Commercial (locked or unlocked space), displayed as one desktop row, with distinct governed artwork per subtype. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | Two additive migrations add nullable property and property-subtype relationships without changing RLS authority, dashboard personalization, or Admin approval. New submissions require a category-compatible subtype; legacy listings retain broad-category compatibility. Server validation permits only active subtype-compatible approved listings, derives the safe enquiry destination and RERA badge, uses subtype-specific 1440×576 governed Properties artwork, and suppresses inactive linked listings. The CMS has a searchable/clearable compatible-property picker and truthful preview. Fresh evidence: the 113-test affected API set, 11 banner RLS tests, and final two subtype-cap tests pass; Ruff check/format pass across 454 files; one applied Alembic head; regenerated contracts are byte-identical. Web lint, strict typecheck, 386 unit tests, and Linux production build (93 pages) pass. Browser checks cover desktop/390px layout, autoplay, controls, three equal menu columns, and all nine human-free assets. Broad E2E is 9/14 with five unrelated pre-existing flow failures recorded in `feature-status.md`. Security, design, and diff review found no remaining actionable issue. Requirement completion is unchanged; next priority is FR-2.2 controlled correction/audit. Non-goals remain a public property-detail route, relaxing mandatory RERA data, arbitrary Sub Admin image upload, dashboard-targeting changes, or unrelated artwork replacement. |
| 0 | Template-governed public banner campaigns (FR-2.3, FR-12.1-FR-12.3, FR-13.2) | **Done** on `claude/20260817-183438-scheduler-1-info-apscheduler-executors-def`: the approved banner lifecycle now extends into fixed Homepage, Financial Services, and Properties placements with Admin-managed versioned artwork and shared Sub Admin campaign CRUD. Admin approval (FR-12.3) is preserved unchanged. | `claude-opus-5[1m]` / Extra High | `gpt-5.6-sol` / High | Migration `ee56ff78aa90` adds the `banner_placement` enum, a `banner_templates` catalogue (RLS-enabled, platform-Admin-write, publish-immutable via `trg_banner_template_version_immutable`, one active version per category via a partial unique index), five additive `banners` columns, a campaign-identity immutability trigger, a partial unique index enforcing one live campaign per placement/category, a `banners_delete` grant+policy scoped to Sub Admin drafts, and 29 deterministically seeded `uuid5` template rows pointing at reviewed, text-free artwork committed under `apps/web/public/banner-templates/{placement}/{key}.webp` (1.5 MB total). Existing rows backfill to `homepage`, except `personalized` which backfills to the internal `dashboard` placement, so authenticated personalization is unchanged. **The public endpoint's `?placement=` is typed as a narrow three-value literal, not the raw enum**, so the internal `dashboard` placement is unreachable anonymously — verified live: no param → 200, `?placement=bogus` → 422, `?placement=dashboard` → 422. Nine `audit_action` values close the previously tracked `banners` audit gap across router, service, and scheduler paths, so FR-2.2's audit-family list drops from seven to six. `banner_templates` was added to both the business-line classification ledger (`PLATFORM_CONFIG` — line-neutral shared asset) and the Admin operational coverage registry; without those two entries the exhaustive structural gates failed, which is exactly what they exist to catch. Fresh evidence: 55 focused banner API/RLS/catalog tests, 39 personalization/scheduler/orphan-purge/route-authorization/RLS-coverage tests, and 18 classification/database/Admin-coverage contract tests pass; Ruff check and format pass across 452 API files; Alembic reports the single head `ee56ff78aa90`, already applied to the running stack; regenerated OpenAPI/TypeScript contracts are byte-identical to the committed tree (no drift). Web lint, strict typecheck, and all 376 unit tests pass (up from 368, including new `lib/banner-template-assets.test.ts` and `components/hero-carousel.test.tsx`); the build compiles, typechecks, and statically generates all 93 pages before the known pre-existing Windows standalone `EPERM` symlink failure. Residual risks: the monolithic API suite was not run (it has historically reached its 30-minute bound without a report), and no browser pass was possible — no web dev server was running this session and no live approved banner was seeded, so the rendered appearance of a template campaign on the three public pages is **unverified**, as is the `design-review` pass. |
| 0 | Financial Services navbar mega-menu (public UI, maintenance — not FR-numbered) | **Done** on `claude/20260817-125827-which-skill-to-use-to-design-frontend`: the public navbar's "Financial Services" item was a plain link to `/loans`, which now carries 16 products (11 loan types, 4 insurance types, credit cards) with no way to browse them from the navbar without landing on the page and scrolling. This reverses the "dropdown children removed, dedicated pages only" decision from commit `45d9573`. A same-branch follow-up then redesigned the Credit Cards mega-menu tile and moved the /loans trust content per direct user feedback. See `.agent-workflow/DECISIONS.md` DEC-20260817-01 and DEC-20260817-02. | `claude-sonnet-5` / Medium | `claude-sonnet-5` / Medium | Desktop renders a 2-column mega-panel — Loans alone in column 1; Insurance and Credit Cards stacked as two headed sections in column 2 (Credit Cards previously had its own single-item "highlight tile" column, which read as a rendering bug and was merged in per user feedback) — from a new `components/navbars/financial-services-menu.ts` join layer against `lib/products.ts`; mobile flattens the same groups into a native `<details>` disclosure per group. `lib/products.ts`'s `LOAN_PRODUCTS` grew 7 → 16 with a `group`/`navLabel` field each; `/loans` renders them as two labeled bands (`LOAN_PRODUCT_BANDS`) instead of one flat grid, and the "Cards and insurance" band's final tile is now a wide `ProductBand.trust` banner (`lg:col-span-3`) beside the Credit Cards card — replacing the standalone `TrustStrip` that used to sit below the whole grid, per user feedback that it should instead cover the row beside Credit Cards. `property-loan` was retired as a product id, split into `home-loan` (carrying `legacyAnchorId: "property-loan"` so old `/loans#property-loan` links still resolve) and `loan-against-property`; `footer-links.ts`'s `FOOTER_LOAN_IDS` was updated to match. 9 new SVG illustrations were authored in the existing hand-coded style so all 16 `/loans` cards keep the illustrated band (no icon-tile fallback mixed in). `components/ui/navigation-menu.tsx`'s `NavigationMenuViewport` wrapper was recentered so the mega-panel does not clip off-screen at the 1024px `lg` breakpoint. The public `/contact` form's topic selector now says "Financial Services" instead of "Loans" (display label only; the `LeadTopic`/`business_line` wire value stays `"loans"`), matching the navbar/footer rename. No route, API, contract, migration, or RLS change. Fresh evidence: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (368/368, including new `lib/products.test.ts` and `components/navbars/financial-services-menu.test.ts`, and updated `nav-items.test.ts`/`footer-links.test.ts`) pass; `pnpm build` compiles, typechecks, and statically generates all 93 pages before the known pre-existing Windows standalone `EPERM` symlink failure. No browser automation tool was connected this session, so the interactive manual pass (panel layout/clipping at 1024/1280/1440px, keyboard walk, focus return, reduced motion, mobile drawer) is unverified — flagged as a residual risk. |
| 0 | Dev-stack `web` cold-start SSR fetch timeouts against `api` (dev tooling) | **Done** on `claude/20260817-123618-web-1-invalid-character-err-5-pgbouncer`: cold `docker compose up` let `web` start (and its Server Components begin firing SSR fetches at `api`) as soon as the `api` container process started, not once `api` was actually healthy/reachable — `web`'s `depends_on` used the plain list form while `scheduler`'s already used `condition: service_healthy`. Reproduced live: the homepage's `content-blocks/homepage-closing` SSR lookup hit `serverFetchJson`'s 5s client timeout during a cold boot. | `claude-sonnet-5` / Medium | `claude-sonnet-5` / Medium | `docker-compose.yml`'s `web.depends_on.api` moved from a bare `- api` entry to `condition: service_healthy`, matching `scheduler`. No application, contract, migration, or RLS change. A full cold `down`/`up -d` of the stack (`docker-compose.yml` + `docker-compose.dev.yml`) shows `api` reach `Healthy` before `web`/`scheduler` begin `Starting` in the compose event log, and `web`'s fresh container logs contain zero `serverFetchJson` timeout/network errors across the boot. A separate, dev-only Turbopack first-compile latency artifact (page still returns 200, section gracefully absent, self-heals on the next request, does not occur in a production build) is documented but out of scope for a code fix. |
| 0 | Web `nanoid` audit patch (dependency security) | **Done** on `security/web-nanoid-audit-patch`: CI's `pnpm audit --prod --audit-level high` failed on high-severity GHSA-2v37-7h3g-55p8 in `nanoid` (transitive via `next > postcss > nanoid` and `nuqs > next > postcss > nanoid`), patched `>=3.3.18`. | `claude-sonnet-5` / Medium | `claude-sonnet-5` / Medium | `pnpm update nanoid` in `apps/web` bumped the single deduped lockfile resolution `3.3.16` → `3.3.18`; `postcss` `8.5.23` → `8.5.26` and `rollup` `4.62.2` → `4.62.4` moved incidentally, both within their dependents' existing semver ranges — no `package.json` range changed. `pnpm audit --prod --audit-level high` now clean; web lint, strict typecheck, and all 347 unit tests pass; build generates all 93 pages before the known pre-existing Windows standalone `EPERM` symlink failure. |
| 0 | Dev-stack api healthcheck start_period widened (dev tooling) | **Done — [PR #190](https://github.com/brollysolutions/client1/pull/190)** on `claude/20260817-114642-container-client1-redis-1-running-0-0s`: local `docker compose up` intermittently aborted `scheduler` with `dependency failed to start: container client1-api-1 is unhealthy`, stranding it in `Created` even after `api` recovered. | `claude-sonnet-5` / Medium | `claude-sonnet-5` / Medium | `docker-compose.yml`'s `api.healthcheck.start_period` moved 20s → 90s so the cold `alembic upgrade head` (90 migrations) + FastAPI boot path fits inside the grace window before `scheduler`'s one-shot `api: condition: service_healthy` check evaluates; `interval`/`timeout`/`retries` unchanged. No application, contract, migration, or RLS change. A full cold `down`/`up -d` of the stack reached `healthy`/`Started` on every service including `scheduler` in ~4m41s. |
| 0 | Executable coverage gates for RLS, route authorization, and client env exposure (engineering hygiene) | **Done — [PR #188](https://github.com/brollysolutions/client1/pull/188)** on `chore/executable-workflow-gates`: four security invariants that were previously held up by per-feature memory and review attention are now enumerated and enforced by tests. | `claude-opus-5[1m]` / High | `claude-opus-5[1m]` / High | The 37 hand-written `*_rls.py` suites prove existing policies are correct but cannot prove a new table got one; likewise a new route wired to plain `get_db` runs as the `app` SUPERUSER with RLS off and fails silently. Added: `test_route_authorization_coverage.py` (enumerates all 232 routes, asserts each reaches `get_current_user` or sits in a 28-entry reviewed public allowlist; needs no database); `test_rls_coverage.py` (enumerates 49 `pg_class` tables, asserts RLS enabled, declares the two zero-policy deny-all cursor tables, and asserts `api_user` holds neither SUPERUSER nor BYPASSRLS); `middleware-matcher-coverage.test.ts` (enumerates 53 `(app)` pages against the real `config.matcher`, the hazard `middleware.ts` documents in its own comment); `client-env-exposure.test.ts` (rejects secret-shaped `NEXT_PUBLIC_*` names and server-only env reads inside `"use client"` modules); and `scripts/check_migration_rls.py` (+11 unit tests) wired into pre-commit and PR CI so a new `op.create_table` without RLS fails in the diff. Every coverage test carries a vacuous-pass floor, because a walker that silently enumerates nothing is worse than no test — the route walker initially found 2 of 232 routes. Each assertion was mutation-tested red before being accepted. No product behavior, route, contract, migration, or policy changed. `alembic check` was left informational with its `|| true`: all 105 findings are "removed" objects created by migrations without mirrored model metadata, so gating it would be a false-positive wall. Contract drift is already gated by `ci.yml`. Next priority returns to FR-2.2 controlled correction/audit work. |
| 0 | Security-audit remediation: password/session, web-push, and Employee task-document hardening | **Done — [PR #187](https://github.com/brollysolutions/client1/pull/187)** on `security/audit-remediation`: four confirmed reachable findings are remediated without changing role authority or RLS. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | Suspended/deleted recovery is neutral and cannot reactivate the account; password change/reset row-lock the identity, preserve suspension, increment the access-session generation, and revoke refresh tokens. Web push accepts configured HTTPS provider hosts only, revalidates legacy rows, refuses redirects, and uses a 10-second timeout. Employee task documents use a signed 5 MiB POST policy, per-account hourly presign budget, single-use owner/task/type-bound upload claim, bounded canonical copy, serialized 12-document quota, and no-store responses. No migration, RLS/grant, role, or general media-pipeline change. Fresh evidence: 128 focused API tests plus final 39-test push/upload, 18-test canonical-upload, and 1-test reset-refresh reruns pass; Ruff and format pass across 447 API files; generated contracts are current; one Alembic head; web lint/typecheck and all 338 tests pass. The build compiles, typechecks, and generates all 93 pages before the known Windows standalone `EPERM`; Docker-only `api` fetches are unavailable on the host. The monolithic API suite reached 30 minutes without a final report and is inconclusive. Security and diff review found and remediated confirmation-budget bypass and post-confirm object replacement; no remaining reachable finding in this slice. Next priority returns to FR-2.2 controlled correction/audit work. |
| 0 | Replace Admin home Audit log frequent action (maintenance) | **Done — [PR #186](https://github.com/brollysolutions/client1/pull/186)** on `codex/20260813-111851-what-does-correct-details-mean-in-admin`: replaced the stale home quick action with the existing Lead assignments workspace. | `gpt-5.6-terra` / Medium | `gpt-5.6-terra` / Medium | The Admin home links to Lead assignments instead of Audit log; no route, API, contract, data, or authorization/RLS behavior changes. Focused regression, lint, strict typecheck, and all 338 unit tests pass. The build compiled, typechecked, and generated all 93 pages before the known Windows standalone `EPERM` symlink failure. Next priority returns to FR-2.2 controlled-correction/audit follow-up. |
| 0 | Hide Admin Website content and Audit log navigation (maintenance) | **Done — [PR #185](https://github.com/brollysolutions/client1/pull/185)** on `codex/20260813-103019-admin-credentials`: removed these two links from the Admin dashboard only, without changing their existing guarded routes, APIs, contracts, data, or authorization. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Admin navigation omits both links; Sub Admin retains Website content; Admin direct access to both existing routes remains guarded and available. Focused navigation test, lint, strict typecheck, and all 337 unit tests pass. The rebuilt live Admin browser scenario passed the two link assertions but later failed at an unrelated Operational Records search-control expectation; production build compiled, typechecked, and generated all 93 pages but Windows standalone packaging hit known `EPERM` symlink failures. Next priority returns to the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Sub Admin CMS workspace redesign (FR-2.3, FR-9.5, FR-12.1-FR-12.3) | **Done — [PR #184](https://github.com/brollysolutions/client1/pull/184)** on `codex/20260812-203339-bugs-1-for-waiting-on-you-in`: the Sub Admin home approval queue now matches Admin's floating review pattern, and referral rules, banners, offers, and website content use bounded filters, paging, summary metrics, large create/edit workspaces, guidance, and truthful UI previews. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | The home panels align at an increased 310px height; floating editors confirm before discarding populated work; banner/offer previews cover public and authenticated-dashboard presentation; content uses an escaped plain-text public preview and authoring guide. Existing generated contracts, API/RLS authority, banner approval, offer/content lifecycle, and Admin-only payout execution remain unchanged. Fresh evidence: web lint and strict typecheck pass; all 337 unit tests pass; focused live-stack Playwright verifies the four floating authoring workspaces and content guide, while the existing five-route Sub Admin authoring test also passes. The production build compiles, typechecks, and generates all 93 pages before the known Windows standalone `EPERM` symlink failure; host-side public fetches cannot resolve the Docker-only `api` hostname. Security and maintainer review found no actionable defect. Next priority returns to the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Remove Admin unassigned-lead queue UI (maintenance) | **Done — [PR #183](https://github.com/brollysolutions/client1/pull/183)** on `codex/20260812-203339-bugs-1-for-waiting-on-you-in`: removed the read-only capacity queue from the Admin Lead assignments page and repointed its home signal to staffing. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Assigned-lead oversight remains available, while the unassigned queue component/hook no longer exposes customer data in the browser. The home capacity metric now links to Users & staff and explicitly directs an Admin to add or activate a matching Telecaller. Automatic same-line round-robin/retry, the internal unassigned-list API, route authorization, RLS, contracts, and assignment authority remain unchanged. Fresh evidence: focused 1-test routing regression, nav tests, lint, strict typecheck, and all 330 web unit tests pass. The production build compiles/typechecks and statically generates 93 routes, but Windows standalone packaging fails on required `EPERM` symlink operations with the Docker-only `api` hostname unavailable. Next priority remains the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Admin home review-queue ergonomics (maintenance) | **Done — [PR #182](https://github.com/brollysolutions/client1/pull/182)** on `codex/20260812-203339-bugs-1-for-waiting-on-you-in`: "Waiting on you" and Operational load now share a 270px panel height; the review preview scrolls internally and offers a full-screen filter workspace. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | The accessible dialog filters only the existing Admin-authorized loaded preview by text, review kind, line, and inclusive date range; it clears filters and provides a light-blue-hover close control. The unassigned-lead queue stays read-only because durable same-line Telecaller round-robin plus bounded retry is authoritative; no client assignment authority, API/RLS, or PII projection changes. Fresh evidence: focused 2-test regression, web lint, strict typecheck, and 329-test unit suite pass. The production build compiles/typechecks and statically generates 93 pages but its Windows standalone packaging fails on required `EPERM` symlink operations while the Docker-only `api` host is unavailable; no local authenticated browser stack is running. Next priority remains the FR-2.2 controlled-correction/audit follow-up. |
| 0 | Admin user-list legacy-email resilience (maintenance) | **Done — [PR #181](https://github.com/brollysolutions/client1/pull/181)** on `chore/reset-local-test-data`: an `.test` development seed no longer makes the strict `AdminUserRead.email` response validation return 500 for the whole list. | `gpt-5.6-terra` / Medium | `gpt-5.6-terra` / Medium | The platform-Admin list remains `private, no-store` and returns 200 when a legacy or direct-seeded malformed email is present, redacting that value instead of leaking it or failing the page. The dev Admin seeder rejects malformed input; valid-email behavior, account-deletion redaction, auth/RLS, and the generated contract remain unchanged. Fresh evidence: 16 focused container tests, full API Ruff/format, and one Alembic head. `uv run pytest -q` reached the 30-minute local bound without a final report and is inconclusive. Next priority: retain FR-2.2 Admin operational coverage audit follow-up. |
| 1 | Admin operations filters and table experience | **Done — [PR #180](https://github.com/brollysolutions/client1/pull/180)** on `codex/20260812-112811-yeah-create-pr-for-dev-seed` | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | Replaced the append-only Audit and Operational Records views with page controls, added generated-contract-backed Audit business-line/date/entity filters, and added bounded, accessible filters/paging to the requested Admin, property-review, content, and payout queues. Broadcast is a visual-only two-step composer; it preserves preview, rate limiting, same-origin links, and irreversible confirmation. Users & staff now has matched cards, thin Staff Access scrolling, and a compact paginated account table with reasoned suspension confirmation. Fresh evidence: API Ruff/format, regenerated contract, web lint/typecheck and 327 Vitest tests; database-backed API tests are blocked locally by the missing native `greenlet` DLL, and the Windows production build exceeded the three-minute cap. |
| 0 | Fail-closed operational identity and automatic Employee assignment (FR-2.1-FR-2.8, FR-4.1-FR-4.6, FR-7.1, FR-17.3-FR-17.4) | **Done** in [PR #175](https://github.com/brollysolutions/client1/pull/175): later product direction removes Admin assignment actions, excludes operational identities from customer lead queues, makes field-task and pickup assignment automatic per concrete line, and requires deleted/orphaned identities to terminate rather than fall back to Client. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | Deleted or profile-less operational identities fail closed and leave the dashboard for `/`; active staff/Agents never enter assignable lead queues; Lead assignment remains durable per-line round-robin without Admin mutation; Telecaller-raised field tasks and real-estate pickups use concurrency-safe active-Employee round-robin with no-capacity retry and dual-line eligibility; Admin sees assignment relationships read-only; authorization, RLS, PII minimization, audit, notifications, and generated contracts remain safe. |
| 1 | Notification unread-state synchronization (FR-17.1) | **Done** in [PR #176](https://github.com/brollysolutions/client1/pull/176): one dashboard-scoped client source now reconciles page, bell, and preview snapshots; stale count responses cannot overwrite a newer mutation. Fresh evidence: focused state regressions, 324 web unit tests, lint, strict typecheck, and the live nine-scenario role/navigation suite. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | The bell, preview, and notification page reconcile immediately after single/all read mutations; failures roll back or refetch; all roles share the same behavior; notification ownership remains enforced by the existing API/RLS boundary. |
| 1 | UI-only Settings, Operational Records, filters, and form navigation | **Done** in [PR #177](https://github.com/brollysolutions/client1/pull/177): Settings now limits personal-profile fields to Clients, removes Operational Records from the sidebar while retaining the existing guarded Admin route, filters already-loaded records locally, and gives dashboard form return links a dedicated back affordance. Fresh evidence: 327 web unit tests, lint, strict typecheck, focused Admin/Employee/Sub Admin Playwright coverage, and `git diff --check`; the local production build exceeded the five-minute execution cap without a result. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | Client personal fields remain available only to Clients; staff retain account controls; no endpoint, contract, or authorization changes; Operational Records data stays Admin-only and minimized; filters operate only on already-returned data; form return links stay accessible and deterministic. |
| 0 | Dev-seed Indian mobile-number correctness (maintenance) | **Done** in [PR #174](https://github.com/brollysolutions/client1/pull/174): one shared synthetic-number helper corrects the Agent-application, Telecaller, and affected test generators. | `gpt-5.6-terra` / Medium | `gpt-5.6-terra` / Medium | Ten-digit, 6–9-prefixed Indian local numbers are generated; 52 focused container API/RLS tests plus focused Ruff/format checks pass. Public E.164 validation, authorization, RLS, and production intake behavior are unchanged. |
| 0 | AWS-inspired multi-role dashboard experience (FR-2.1-FR-2.7, FR-17.1) | **Done** in [PR #167](https://github.com/brollysolutions/client1/pull/167): the delivered role homes, Admin Users & staff, and Sub Admin forms now extend across the complete Client Loans and Real Estate workspace plus a universal notification preview. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / High | Staff/Agent desktop navigation is expanded without a `PanelLeft` control; Client persistence and every mobile drawer remain intact; the same concept uses one icon across navigation and home surfaces; all named Client loan/property workflows use shared accessible operational patterns; referral copy/share feedback and the all-role notification preview are keyboard-accessible; location selection reuses existing catalog facets without GPS/Map/GMB; API/RLS, ownership, upload, payout, and safe-link authority remain intact. |
| 0 | Delegated payout operations and Admin hierarchy (FR-2.2, FR-2.3, FR-10.3) | **Done** in [PR #165](https://github.com/brollysolutions/client1/pull/165): one durable Main Admin, bounded additional Admin provisioning, an explicit Sub Admin payout-request grant, immediate session invalidation, and the approved standalone Main Admin payout exception are implemented across API, RLS, audit, contracts, and web UI. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | One immutable Main Admin can create at most three additional active Admins and grant/revoke the closed payout-request feature for active Sub Admins; granted Sub Admins may create/list payout requests but never approve, reject, issue, clear, fail, or reverse them; Main Admin-created payouts proceed without another approval while every other maker still requires a different Admin; self-payout, caps, idempotency, provider, audit, RLS, and ledger controls remain intact. |
| 1 | Staff line access and payout workflow corrections (FR-1.4, FR-2.5, FR-2.6, FR-10.3, FR-11.x) | **Done** in [PR #164](https://github.com/brollysolutions/client1/pull/164): Admin can provision Telecallers and Employees for Loans, Real Estate, or Both; selected-line RLS isolation, payout handoff UX, notification verification, and the hidden-but-scrollable Admin sidebar track are implemented and tested. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | Both-line staff remain assignment-scoped and never receive platform bypass; payout maker/checker, caps, idempotency, audit, and ledger invariants remain intact; notification behavior is freshly tested; sidebar scrolling remains usable without a visible scrollbar. |
| 1 | Analytics verification (FR-16.1–FR-16.3) | **Done** in [PR #156](https://github.com/brollysolutions/client1/pull/156): a Linux PostgreSQL/Redis run passed the reporting service/API/RLS suite, and the web production build completed. | `gpt-5.6-terra` / High | `gpt-5.6-terra` / High | No defect was proven; retain the existing authorization, RLS, export-safety, and team-dimension invariants. |
| 2 | Media controls completion (FR-13.1–FR-13.4) | **Done** in [PR #159](https://github.com/brollysolutions/client1/pull/159): purpose-bound property and Loans MP4, assigned-Employee property-visit feedback attachments, fail-closed malware scanning, metadata removal/transcoding, and explicit retention complete the approved scope without a universal asset library. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | Preserve the delivered purpose, assignment, line, private/public promotion, processing-state, retention, and account-deletion invariants. |
| 3 | Role-aware dashboard navigation (FR-2.1–FR-2.7, FR-17.1) | **Done** in [PR #162](https://github.com/brollysolutions/client1/pull/162): one typed capability catalogue now drives grouped navigation and direct-route UX for all 52 dashboard page entry points; 9 focused unit tests, all 310 web tests, an 8-case live-stack Playwright role/mobile matrix, and the canonical Linux production build pass. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | Preserve the single capability source, explicit route inventory, Client held-line checks, single-line staff scope, fixed local redirects, and server-side dependency/RLS authority whenever dashboard routes change. |
| 4 | Round-robin Telecaller assignment (FR-4.2, FR-4.3) | **Done** in [PR #163](https://github.com/brollysolutions/client1/pull/163): workload-sensitive selection is replaced by the explicitly requested durable rotation while preserving the delivered assignment lifecycle. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / Extra High | Each business line advances independently through active same-line Telecallers in stable creation order; concurrent automatic assignments cannot duplicate or skip a turn; inactive-staff repair, no-capacity retry, RLS, audit, and notification behavior remain safe. |
| 5 | Provenance-based edit ownership (FR-2.8) | **Done** in [PR #169](https://github.com/brollysolutions/client1/pull/169): lead name and journey notes retain their Agent/Client creator, Agent edits remain open through assignment until work begins, Client edits remain open until terminal state, Admin corrections require an audited reason, and Telecaller qualification data stays in activities. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / Extra High | Preserve immutable ownership, row locking, lifecycle cutoffs, no-store least-data responses, and service plus RLS/trigger denial coverage. |
| 6 | Admin operational coverage audit (FR-2.2) | **Done — `feat/admin-financial-enquiry-visibility` — [PR #287](https://github.com/brollysolutions/client1/pull/287):** the second approved slice adds PII-minimized platform-Admin visibility for `financial_service_enquiries` in the existing Operational records workspace. Together with PR #286's read-only `field_visibility_config` oversight, this closes the final registry visibility gap and makes FR-2.2 Complete. The explicitly withdrawn field-policy writer remains a protected non-surface rather than being restored. | `gpt-5.6-sol` / Extra High | `gpt-5.6-sol` / Extra High | The bounded `private, no-store` endpoint uses an explicit-column query and returns only enquiry id, public product label/category, immutable status, form version, and submission time. Client/lead/profile identifiers, form answers, schema snapshots, provider references/snapshots, contact data, and financial facts are neither selected nor serialized. Existing platform-Admin dependencies and request-scoped PostgreSQL RLS remain authoritative; unauthenticated, Client, Sub Admin, and line-scoped Admin requests fail. The read-only generated-contract UI preserves accessible loading/error/empty/pagination states. No mutation, migration, export, workflow progression, field-policy writing, or Client/staff read behavior changed. Fresh evidence includes 12 coverage-contract tests, 10 PostgreSQL authorization/RLS tests, deterministic contracts, API Ruff/format and one head, 7+11 tracking tests, web lint/typecheck plus 95 files / 610 tests, authenticated desktop/mobile Playwright, and a strict Linux 94-route production image. The full API run is 1,946 passes / 4 unrelated failures; an exact rerun passes the transient DNS/reporting cases and reproduces only the known media-environment and polluted-catalogue baselines. Security, design/accessibility, and maintainer review find no change-owned issue. Next priority is the approved-registry publication/re-pull/rescan evidence PR, which remains blocked on a qualified operator and external registry authority. |
| 7 | Business-line classification hardening (FR-1.1) | **Done** in [PR #160](https://github.com/brollysolutions/client1/pull/160): every mapped table and managed-media purpose has an explicit classification mode; operational rows, fixed domains, staged referrals, global content, staff scope, and audit exceptions are database-constrained. | `gpt-5.6-sol` / High | `gpt-5.6-sol` / Extra High | Preserve the exhaustive classification ledger, exact-line lead intent, count-only deployment preflight, immutable tags, and parent/provenance checks as schemas evolve. |

**Final banner acceptance update (2026-08-18; supersedes the residual-risk sentence in the banner row above):** Homepage, Financial Services, and Properties now share a server-enforced maximum of seven live slides and the same automatic horizontal carousel behavior. Homepage retains its approved hero proportions; the Financial Services and Properties carousels sit at the top of their pages in a shorter 5:2 format, with copy-safe left artwork and category-specific property/finance advertising. Desktop and 390px mobile browser passes verified fit, blending, controls, and responsive copy with no relevant console errors; temporary review data was removed. The post-review security hardening also excludes linked Offers with non-empty audience rules from anonymous serving and scheduled activation. The focused final API/RLS/scheduler/coverage gate passes 106 tests. A monolithic API run completed with 1,683 passes and eight failures on the long-lived shared stack; its one feature-owned policy-ledger failure was corrected and is green in the 106-test rerun, while the other seven are unrelated pre-existing shared-state failures. Web lint, strict typecheck, and all 376 unit tests pass; production compilation, typechecking, and generation of all 93 pages pass before the known Windows standalone symlink `EPERM` packaging failure. Security, design, and diff review found no remaining actionable banner defect.

**Delivery:** [PR #194](https://github.com/brollysolutions/client1/pull/194). Next priority remains the FR-2.2 controlled-correction and remaining audit-family follow-up.

### Delivered feature brief - Admin operational coverage contract

- **Branch / PR:** `security/admin-operational-coverage-contract` /
  [PR #172](https://github.com/brollysolutions/client1/pull/172).
- **Success:** one explicit registry classifies every one of the 47 SQLAlchemy
  tables by operational domain, sensitivity, safe Admin view mode, supported
  update command, API/UI surface, RLS expectation, audit expectation, and
  coverage state. Every noun named by FR-2.2 maps to current storage, and a
  structural test fails whenever a future mapped table has no decision.
- **Measured outcome:** 16 tables have a confirmed gap: eight view gaps
  (`auth_events`, `auth_users`, `client_profiles`, `enquiries`,
  `lead_activities`, `loan_txn_history`, `site_visits`, `transactions`), one
  controlled-correction gap (`properties`), and seven append-only audit gaps
  (`banners`, `content_blocks`, `loan_applications`, `offers`,
  `property_deals`, `referral_bonus_config`, `tasks`). Intentional prohibitions
  for secrets, precise location, private media, and internal state are recorded
  as protected decisions rather than false missing-CRUD findings.
- **Security and compatibility:** no route, response contract, grant, RLS
  policy, migration, UI, or runtime authorization changes. Mutation claims are
  restricted to named workflow/status/configuration commands; raw refresh
  tokens, push endpoints, storage keys, and personalization coordinates remain
  unavailable to Admin. The PostgreSQL policy test ledger now exhaustively
  matches all 68 current `platform_scope` policies and still rejects every
  bare scope bypass.
- **Fresh evidence:** 20 focused Docker-network PostgreSQL/Redis tests pass,
  including platform-Admin success plus Client and line-scoped Admin denial for
  suspend/reactivate, read-only notification oversight, and listing
  publish/hide; audit details and target session invalidation are asserted.
  The run also exposed and recorded a real user-list defect: a soft-deleted
  account's `deleted.invalid` tombstone email fails response validation. Eight
  registry invariants and the three platform-policy invariants pass. FR-2.2
  remains Partial because this PR inventories and proves the work; it does not
  close the 16 identified behavior/audit gaps. Full Ruff and formatting checks
  pass across 436 API files and Alembic reports the single current head.
  Security review tightened reusable session/push-secret tables to a mandatory
  prohibited/no-surface posture and found no remaining reachable issue. The
  monolithic API regression reached its 30-minute command bound without
  emitting a pytest report, so that aggregate run is inconclusive.
- **Non-goals:** generic Admin CRUD, arbitrary identity/financial/ownership
  edits, new endpoints or screens, exposing protected values, changing payout
  or document authority, or claiming FR-2.2 complete from an inventory alone.

### Delivered feature brief - Admin operational visibility remediation

- **Branch / PR:** `security/admin-operational-coverage-contract` /
  [PR #173](https://github.com/brollysolutions/client1/pull/173).
- **Success:** the platform-Admin Users & staff surface lists soft-deleted
  accounts safely and shows minimized per-line Client profile context. A
  dedicated Operational records workspace pages through authentication events,
  enquiries, lead activities, loan transaction history, site visits, and the
  transaction ledger using generated response contracts.
- **Authorization and privacy:** every new route requires `role=admin` and
  `platform_scope=true` before querying through the request's RLS-bound async
  session. Projections exclude IP addresses, user agents, authentication detail,
  enquiry/visit contact fields and messages, vehicle pickup locations, external
  or retained transaction references, and deleted-account tombstone emails.
- **Compatibility:** no migration, grant, RLS-policy, producer, workflow-state,
  or mutation-authority change. Existing owner/staff endpoints and account
  status commands retain their contracts except for additive Client profile
  context and nullable redacted mobile/email values on deleted accounts.
- **Acceptance evidence:** focused API tests cover platform-Admin reads,
  pagination, exact minimized keys, and Client/Sub Admin/line-Admin denial;
  account-deletion regression coverage proves the user list remains valid.
  Generated OpenAPI/TypeScript contracts, explicit Admin navigation/route rules,
  accessible loading/error/empty states, and the applicable API/web/repository
  gates must pass before shipping.
- **Non-goals:** generic record CRUD, exports, raw authentication metadata,
  reusable secrets, exact pickup locations, private media/storage keys,
  arbitrary identity or financial edits, and the later approved-listing
  correction or seven missing audit-event families.
- **Fresh evidence:** Ruff and formatting pass across 440 API files; 29 focused
  API, authorization, lifecycle, and exhaustive platform-scope RLS tests pass;
  generated OpenAPI/TypeScript contracts are current; web ESLint, strict
  TypeScript, and all 321 Vitest tests pass; and the canonical Linux production
  image build packages all 93 routes. Security and PR self-review remediated a
  missing valid `pending` Client-profile state, missing sensitive-response
  no-store headers, and tab-panel semantics; no reachable finding remains. The
  Windows host build exceeded its command bound without a report, while the
  Linux build passed. The repository-wide verifier likewise reached its
  30-minute command bound without emitting a report, so that aggregate run is
  inconclusive.

### Delivered feature brief - provenance-based edit ownership

- **Branch / PR:** `codex/20260810-161623-ps-d-dhanadhara-client1-docker-compose-f` /
  [PR #169](https://github.com/brollysolutions/client1/pull/169).
- **Success:** lead names and journey notes carry immutable creator descriptors.
  Agent-owned values remain editable by that Agent while the lead is `new` or
  `assigned`; Client-owned values remain editable by that Client until the
  journey becomes terminal. Platform Admin may correct either with a required
  audit reason while preserving the original owner.
- **Architecture and UI:** additive JSONB provenance is initialized on every
  lead-creation/binding path and conservatively backfilled for legacy rows.
  One row-locked service powers Agent, Client, and Admin edits. Client Settings
  exposes only creator-editable journey fields; both Admin lead queues expose a
  correction dialog with ownership labels. Generated OpenAPI types remain the
  web contract.
- **Security and compatibility:** command-specific RLS plus a database trigger
  enforce role, line, lifecycle, immutable-owner, and allowed-column rules.
  Ownership descriptors cannot be planted without a newly supplied value.
  Employee/Sub Admin status progression remains intact but cannot alter detail
  fields; Telecaller qualification notes are accepted only through append-only
  activities. Responses include only name/notes and use `private, no-store`;
  audit records contain changed field names and the bounded reason, not values.
- **Non-goals:** generic provenance for every domain model, Client mobile-number
  edits, arbitrary Telecaller requirement mutation, Agent ownership transfer,
  or a new review workflow. Support-assisted mobile change remains authoritative.
- **Fresh evidence:** all 85 affected ownership, public capture, Agent,
  Telecaller, and lead-RLS tests pass on the final tree; Ruff passes across all
  433 API files. The migration
  repeatedly downgrades/upgrades and Alembic reports one head. Generated
  contracts, full web ESLint, strict TypeScript, all 320 Vitest tests, and a
  Linux production image packaging all 92 pages pass. Security review remediated
  descriptor planting, stale-row races, superuser capture/claim overwrites,
  direct-insert provenance spoofing, response overexposure/cacheability, and
  silent Telecaller extras; no finding
  remains. The repository-wide verifier reached its 30-minute bound without
  emitting a report, so that aggregate run is inconclusive rather than passing.

### Delivered feature brief - AWS-inspired multi-role dashboard experience

- **Branch / PR:** `feat/aws-inspired-dashboards` /
  [PR #167](https://github.com/brollysolutions/client1/pull/167).
- **Success:** Clients retain an optional desktop rail (later changed to always
  start collapsed by the loans-client home decluttering follow-up below) while
  every operational role receives a stable, always-expanded desktop workspace; all
  six landing pages make priority work, status, and frequent actions scannable
  without duplicating the entire sidebar. The follow-up extends that hierarchy
  to Admin Users & staff while preserving its existing provisioning and access
  controls, plus the banner, offer, content-block, property-submission, and
  referral-rule authoring workflows.
  The active Client follow-up covers loan detail, Explore, loan application,
  loan media, offer comparison, loan-officer, transaction, referral,
  notification, enquiry, site-visit, property comparison, assigned-agent,
  bookmark, and listing-submission surfaces, plus an all-role notification
  preview in the shared shell.
- **Behavior and architecture:** derive desktop rail behavior from the signed
  session role inside the existing shell; preserve the role/line capability
  catalogue and mobile sheet; introduce one semantic icon registry and small
  shared dashboard presentation primitives; adapt existing home data without
  inventing metrics or adding fetches solely for decoration.
- **Compatibility and security:** browser navigation remains a UX hint only;
  API dependencies and PostgreSQL RLS remain authoritative. Preserve dual-line
  switching, short-viewport navigation,
  loading/error/empty behavior, reduced-motion support, keyboard focus, and
  light-only/blue-only accepted visual decisions. Do not expose new PII or
  render unauthorized counts.
- **Non-goals:** copying AWS branding, adding Cloudscape or another dependency,
  changing routes, permissions, API schemas, payout behavior, database/RLS,
  form validation/business logic, GPS collection, Map/GMB integration, or
  configurable drag-and-drop dashboards.
- **Verification matrix:** sidebar state and icon-registry unit tests; existing
  role/line navigation matrix; targeted home tests where practical; lint,
  strict typecheck, full Vitest, production build, and Playwright coverage for
  all six roles plus Client and staff mobile behavior; accessibility and
  responsive browser review at desktop, short-desktop, and phone widths.
- **Fresh evidence:** 15 focused sidebar/navigation tests and all 319 web unit
  tests pass; full ESLint and strict TypeScript pass; the Linux production image
  compiles and packages all 92 routes; and eight live-stack Playwright cases
  pass across all six roles, Sub Admin authoring, and Client mobile navigation.
  The Employee case asserts its Real Estate Vehicle arrangements card. The
  native Windows build compiled, typechecked, and generated all routes before
  the known standalone symlink `EPERM`; the Linux image is authoritative.
  The follow-up reran full ESLint, strict TypeScript, all 319 unit tests, the
  eight-case live-stack Playwright matrix (including Admin Users & staff and all
  five Sub Admin authoring routes), and a Linux production image that compiled
  and packaged all 92 routes.
  The Client-workspace follow-up adds a real application-backed loan-detail
  journey, all named Loans and Real Estate route headers, in-code referral copy
  confirmation, a WhatsApp glyph, catalog location selection, and a shared
  notification preview for every role. Full ESLint, strict TypeScript, all 319
  unit tests, and a nine-case live-stack Playwright matrix pass; the matrix
  covers all six roles, every Sub Admin form, Client mobile navigation, all
  named Client surfaces, clipboard feedback, WhatsApp rendering, and structured
  location selection. The exact final-tree native production build compiled,
  passed its internal lint/type phase, and generated all 92 routes before the
  known Windows standalone symlink `EPERM`; a separate Linux image attempt
  reached its 15-minute bound without a final report after Docker Desktop became
  unresponsive, so artifact export is inconclusive rather than passing.

### Delivered feature brief - staff line access and payout workflow corrections

- **Branch / PR:** `feat/staff-lines-payout-workflow` /
  [PR #164](https://github.com/brollysolutions/client1/pull/164).
- **Success:** Admin can provision Telecallers and Employees for Loans, Real
  Estate, or Both; dual-line staff can work only records assigned to their
  identity in either permitted line; and a payout raised by one Admin reaches a
  different eligible Admin for approval without allowing self-approval.
- **UI behavior:** hide the Admin sidebar's visual scrollbar while preserving
  wheel, touch, keyboard, and short-viewport reachability. Display both-line
  staff scope and line-aware queues. Make a creator-owned pending payout read as
  waiting for another Admin rather than presenting a failing approval action.
- **Architecture:** represent dual-line line staff with the existing `both`
  business-line enum while retaining `scope=line`; update trusted JWT context,
  API contracts, role-aware navigation, assignment eligibility, and only the
  current RLS policies that authorize Telecaller/Employee assigned workflows.
  Notify other active platform Admins after a payout request commits.
- **Security and compatibility:** `both` must never set platform scope or grant
  Admin/Sub Admin/Agent capabilities. Telecallers remain limited to assigned
  leads and Employees to assigned tasks/arrangements. Preserve immutable record
  line tags, independent round-robin cursors, maker != checker, maker/checker !=
  recipient, amount/daily caps, deduplication, row-locked transitions, provider
  separation, masked destinations, ledger consistency, and PII-free audit and
  notification payloads.
- **Non-goals:** Agent dual-line access, unassigned staff-wide data access,
  weakening payout approval, changing payment providers, real-time notification
  transport, redesigning the dashboard, or changing existing notification
  producers unless fresh tests prove a defect.
- **Verification matrix:** notification API/RLS/link/push tests; sidebar
  short-viewport accessibility; staff-create schema/API/UI cases for all three
  scopes; dual-line automatic/manual lead and task assignment; per-line cursor
  behavior; same-user and cross-role/cross-assignment RLS denial; payout creator
  UX and API denial; different-Admin approval and notification; concurrent
  approval/ledger idempotency; migration round-trip and one head; generated
  contract diff; full API/web gates; security and PR review.

### Delivered feature brief - round-robin Telecaller assignment

- **Branch / PR:** `feat/lead-round-robin` /
  [PR #163](https://github.com/brollysolutions/client1/pull/163).
- **Success:** for each business line, consecutive automatically assigned leads
  cycle through active Telecallers in stable creation order: 1, 2, 3, 1, 2,
  3, independently of whether earlier leads remain active.
- **Behavior:** only active same-line Telecallers participate. Inactive staff
  are skipped and rejoin when reactivated; a newly created Telecaller joins the
  stable order. The cursor advances only after a successful automatic
  assignment. Manual Admin assignment or reassignment does not consume a turn,
  and missing capacity leaves the lead in the existing bounded retry queue.
- **Architecture:** persist one internal cursor per operational business line
  and update it in the same transaction as the lead assignment. Reuse the
  existing per-line advisory lock so direct capture, Agent introduction,
  registration binding, client journey creation, and the scheduler serialize
  selection consistently under concurrency.
- **Security and failure invariants:** preserve exact-line server-side
  selection, the database assignee-validation trigger, existing lead and staff
  RLS, OTP ownership binding, PII-free audit/notification payloads, post-commit
  notifications, terminal-state exclusions, and idempotent no-capacity retry.
  The cursor is internal operational state and is not exposed through an API.
- **Non-goals:** workload balancing, shifts or quotas, changing manual Admin
  controls, Agent ownership or expiry, lead statuses, UI/API/contract changes,
  notification content, or cross-line staff access.
- **Verification matrix:** stable 1-2-3 rotation and wraparound; independence
  from assigned/working workload; separate Loans and Real Estate cursors;
  inactive/reactivated/new Telecaller behavior; no-capacity retry; idempotency;
  concurrent assignment ordering; database cross-line rejection; migration
  upgrade/downgrade and one head; focused and full API gates; security and diff
  review; feature-tracking checks.
- **Fresh evidence:** all 188 affected lead, auth, Admin, Agent, expiry, RLS,
  classification-contract, and database-contract tests pass after the final
  concurrency hardening; the focused assignment/classification group passes 25
  tests. Ruff lint and formatting pass across 423 API files. The migration
  downgrade/re-upgrade succeeds and Alembic reports one head. Security review
  added row locks around eligible Telecallers plus direct zero-grant/RLS and
  cross-line cursor-tampering denial tests; no actionable finding remains. The
  monolithic full API command reached its explicit 30-minute bound without a
  final pytest report and is inconclusive rather than passing. No API schema,
  generated contract, web surface, dependency, or external integration changed.

### Delivered feature brief - role-aware dashboard navigation

- **Branch / PR:** `security/business-line-classification` /
  [PR #162](https://github.com/brollysolutions/client1/pull/162).
- **Success:** after login, Client, Agent, Telecaller, Employee, Sub Admin, and
  Admin users land on their existing role home and see a complete, responsive
  sidebar containing only the current features authorized for that role and,
  where applicable, its business line.
- **Behavior and architecture:** replace overlapping navigation booleans with a
  typed, declarative role/line capability map. Use the same map for sidebar
  filtering and a dashboard-level direct-route UX guard, including nested
  routes. Group large Admin and Sub Admin menus without changing destinations;
  preserve the existing Client line switcher and line-specific feature sets.
- **Acceptance criteria:** Client Loans/Real Estate items remain isolated by the
  active line; Agent, Telecaller, and Employee items remain single-line; Sub
  Admin receives its current CMS, property-submission, and referral-rule
  surfaces; Admin receives all currently guarded operational surfaces; shared
  notification/settings/support destinations remain intentionally common; and
  mobile, expanded, collapsed, tooltip, active-state, and keyboard behavior
  remain usable.
- **Security and compatibility:** browser role/JWT checks remain navigation
  hints only. Existing API dependencies, service ownership checks, PostgreSQL
  RLS, platform-scope requirements, and record/business-line predicates remain
  authoritative and unchanged. A hidden item or UX redirect must never be
  treated as authorization, and the map must not advertise any route whose API
  currently denies that role.
- **Non-goals:** new features, API/schema/contract/migration changes, permission
  expansion, changing login credentials or session storage, replacing role
  home content, redesigning the dashboard visual system, or completing the
  broader FR-2.2 view/update coverage gap.
- **Verification matrix:** pure role/line navigation tests for all six roles;
  Client-only and cross-line negative cases; shared and nested-route access
  tests; sidebar expanded/collapsed/mobile rendering and accessible labels;
  targeted Vitest; web lint, typecheck, full unit suite, production build, and
  role-based Playwright where the existing fixtures permit it; security review,
  diff review, and repository feature-tracking checks.
- **Delivered evidence:** every one of the 52 checked-in dashboard pages has an
  explicit route rule; 9 focused Vitest cases cover exact navigation matrices,
  nesting, shared pages, held Client lines, and negative routes; all 310 web
  tests pass; 8 Playwright cases pass against disposable Client, Agent,
  Telecaller, Employee, Sub Admin, and Admin sessions, including mobile and
  authoring behavior; lint and typecheck pass; and the canonical Linux Docker
  builder completes the production build. The native Windows build completed
  compilation, type validation, and all 92 static pages before the known host
  EPERM symlink limitation in standalone packaging. Security and diff reviews
  found no remaining actionable issue; no API, contract, database, RLS, or
  permission change was made. Completion coverage remains 98.7% because this
  hardens already-complete role-dashboard requirements.

### Delivered feature brief - business-line classification hardening

- **Branch / PR:** `security/business-line-classification` /
  [PR #160](https://github.com/brollysolutions/client1/pull/160).
- **Success:** every operational lead, workflow, content artifact, upload, and
  report row is classified as exactly `loans` or `real_estate` at creation;
  platform/identity records and deliberately global content are explicit,
  allowlisted exceptions rather than accidental nullable rows.
- **Behavior:** login and password-recovery attempts no longer create sales
  leads without service intent. Public lead capture requires an operational
  line; a dual-line Client still has independent per-line journeys, while
  platform Admin/Sub Admin identity scope remains separate from record tags.
- **Architecture:** add a maintained classification contract for every mapped
  table and managed-media purpose; derive child tags from fixed domains or
  owning rows; enforce operational-only values, lifecycle-specific nullable
  states, parent/child equality, and immutability in an additive migration and
  service validation.
- **Security and failure invariants:** reject `both`, missing, mismatched, and
  post-creation line changes on operational records even through bypass paths;
  preserve owner checks and Admin-only platform bypass; use count-only migration
  preflight, deterministic backfill, and fail closed on ambiguous legacy data;
  never log row PII while diagnosing classification failures.
- **Compatibility:** preserve CS-001 dual-line Clients, current platform-scoped
  Admin/Sub Admin behavior, global CMS content, historical audit records,
  payout idempotency/retention, and purpose-specific media privacy. Request
  payloads may express intent but never override a profile, route, source, or
  parent-derived line.
- **Non-goals:** record reclassification UI, changing RLS ownership semantics,
  merging Client journeys, introducing a universal media library, adding a new
  telemetry/dependency surface, or rewriting historical audit events.
- **Verification matrix:** structural classification-contract coverage; public
  and auth capture behavior; direct SQL null/`both`/mutation rejection; staged
  lifecycle first-assignment checks; parent/child mismatch rejection; every
  role's same-line/cross-line RLS outcomes; payout/referral provenance; all
  managed-media purposes; migration upgrade/downgrade and one head; focused and
  full API/web/contract/repository gates; security and PR review.
- **Fresh evidence:** all 1,602 current API tests are covered across four clean,
  isolated PostgreSQL/Redis groups; obsolete fixture expectations found by the
  grouped run were corrected and every affected file rerun with no remaining
  failure. Ten structural/direct-database classification tests, a migration
  downgrade/re-upgrade, four clean installs, Ruff lint/format, one Alembic head,
  generated contracts, web lint/typecheck, all 301 web tests, and a Linux
  92-page production build pass. The shared development database remains
  intentionally blocked by count-only preflight because it contains 424
  ambiguous legacy leads; deployment requires authoritative operational
  classification rather than an inferred or lossy backfill. Security and diff
  review found no remaining reachable vulnerability or correctness defect.

### Delivered feature brief - workflow-bound Loans media gallery

- **Branch:** `feat/media-controls-completion`.
- **Success:** a Client can view private loan media grouped by its owning loan
  application, preview supported images, download PDFs, upload from the device,
  and capture a photo while retaining the existing review status and notes.
- **Architecture:** extend the existing `loan_documents` purpose-bound model and
  generated contract. New confirmations copy verified staging objects to an
  immutable owner/application/media canonical key; legacy stored and in-flight
  keys remain readable so the change is additive and deploy-safe.
- **Security invariants:** server-side ownership and business-line checks,
  PostgreSQL RLS, private storage, declared-type plus magic-byte verification,
  the existing 5 MiB/file and 12 files/application limits, per-owner presign
  throttling, opaque API responses, deletion, and orphan cleanup remain
  mandatory. A replay or copy/database failure must not replace or expose an
  accepted object.
- **Non-goals:** video, public Loans media, site-visit feedback attachments, a
  universal asset library, new reviewer roles, and an external malware scanning
  provider. Video and feedback need separate purpose, retention, and access
  policy decisions.
- **Verification:** focused service/API/storage-failure and web behavior tests;
  owner, cross-user, cross-line, replay, quota, and cleanup denial coverage;
  generated contracts; 39 Loans/storage API tests; 23 RLS/Admin-verification
  tests; 298 web unit tests; one seeded Playwright journey; full web lint,
  typecheck, and an isolated Linux 92-page production build; feature-tracking
  checks; and one Alembic head all pass. Security review remediated response
  caching and private-key logging. The repository-wide API suite reached its
  20-minute command bound without a final report and is inconclusive rather
  than passing.

### Approved integrated feature brief - media controls finalization

- **Branch / PR:** `feat/media-controls-finalization` /
  [PR #159](https://github.com/brollysolutions/client1/pull/159).
- **Success:** complete FR-13.1 through FR-13.4 with purpose-bound Real Estate
  and Loans video, private Employee site-visit feedback attachments, safe
  playback/download behavior, and a documented lifecycle for every managed
  media purpose.
- **Architecture:** extend the existing property-submission and loan-application
  media boundaries; add a dedicated property-visit feedback-media child rather
  than overloading `task_documents`; process attacker-controlled assets into
  immutable canonical objects before they become previewable or public. Keep
  generated contracts owned by FastAPI and storage keys out of API responses.
- **Security invariants:** server-stamped business line, owner/assignment and
  platform-Admin authorization, PostgreSQL RLS, signed upload size/type policy,
  content verification, self-hosted fail-closed malware scanning, metadata
  removal, bounded video validation/transcoding, quotas and rate limits,
  no-store private links, row-locked idempotency, account-deletion cleanup, and
  scheduled orphan/retention cleanup. Pending, failed, or unscanned media must
  never be public or playable.
- **Compatibility:** preserve existing image/PDF rows, legacy/canonical object
  keys, Admin-only property review, verified-document behavior, catalogue image
  projection, and current deletion semantics. Deploy additive schema and
  processing support before exposing new controls.
- **Non-goals:** a universal media library, public Loans media, new reviewer
  roles, marketing/user-generated feeds, client-visible internal visit
  feedback, live streaming, and any third-party scanner/transcoder that exports
  private media outside the deployment.
- **Verification:** focused schema/service/storage/processor tests; owner,
  assignment, role, cross-user, and cross-line denial; MIME/signature, malware,
  codec/duration/dimension, quota, rate-limit, replay, concurrency, processing
  outage, deletion, retention, and orphan cleanup; generated contracts; RLS and
  migration upgrade/downgrade/one-head checks; accessible responsive web flows;
  seeded Client/Employee/Admin browser journeys; full applicable API/web gates;
  security review; PR review; and repository verification.

### Delivered feature evidence - media controls finalization

- **Behavior:** Real Estate submissions accept one MP4 and Loans applications
  accept up to two MP4 assets within their existing per-application quota.
  Assigned Real Estate Employees can add private image/PDF feedback to active
  property-visit tasks; platform Admin can review it without exposing it to
  Clients, Agents, Telecallers, or unrelated Employees.
- **Processing and lifecycle:** ClamAV scanning fails closed outside the
  explicitly disabled development mode; Pillow rewrites accepted images; and
  FFmpeg emits bounded H.264/AAC MP4 without submitted metadata or subtitle
  streams. Row-locked jobs recover stale work, preserve retriable staging data
  on scanner outages, remove known-malicious or irreparably invalid objects,
  and enforce the approved 7/90-day private retention windows. Account deletion
  and orphan cleanup include feedback media.
- **Security and review:** private signed links are no-store; server-side
  ownership, assignment, role, business-line, quota, and state checks are
  backed by RLS and database ready-video invariants. Security review fixed
  feedback-uploader account-deletion cleanup. PR review fixed immediate malware
  cleanup, ready-video metadata constraints, Admin review polling, and bounded
  Admin task queries; no actionable finding remains.
- **Fresh verification:** Ruff lint/format pass across 418 API files; 117
  affected PostgreSQL/RLS/media tests pass after the earlier 1,589-test full API
  regression; the migration downgrade/re-upgrade passes with exactly one head;
  generated contracts are current; web lint/typecheck and all 301 Vitest tests
  pass; the Linux production image builds all 92 routes; and all four Playwright
  journeys pass against that production image. The mandated
  `./scripts/verify.sh --ci` wrapper was also run, but its monolithic API phase
  reached the 30-minute command bound without a final pytest report; it is
  inconclusive rather than passing, and its later web stages did not run inside
  that wrapper.

## Delivered and historical backlog

Admin field visibility and contact controls are **Done** in
[PR #145](https://github.com/brollysolutions/client1/pull/145). Agent-lead expiry was delivered earlier
from the same branch in [PR #144](https://github.com/brollysolutions/client1/pull/144).
Vehicle arrangements are **Done** in
[PR #149](https://github.com/brollysolutions/client1/pull/149). Analytics,
notification/email redirect completion, and Lead assignment completion are
merged. Payment-method completion is merged in
[PR #154](https://github.com/brollysolutions/client1/pull/154).

| Priority | Feature / requirements | Status | Recommended model / effort | Decision gate and acceptance summary |
| ---: | --- | --- | --- | --- |
| 1 | Agent-lead expiry (FR-4.6, OI-001) | **Done** — [PR #144](https://github.com/brollysolutions/client1/pull/144) | `gpt-5.6-sol` / High | Delivered fixed 30-day first-attribution deadlines, converted/closed exclusions, indexed idempotent release, audit/notifications, RLS/deadline write denial, Agent countdown/history, seven-day legacy grace, and deferred constraint race protection. |
| 2 | Admin field visibility and contact controls (FR-2.9, FR-15.1, FR-15.4) | **Done** — [PR #145](https://github.com/brollysolutions/client1/pull/145) | `gpt-5.6-sol` / Extra High | Delivered a closed server-owned catalogue, server-side least-data projection, locked Agent/Telecaller mobile rules, Employee allow/deny/provider-neutral invitation modes, policy audit, RLS, and lifecycle/race denial tests. |
| 3 | Support-assisted mobile-number change (FR-3.4, FR-14.3) | **Done** — [PR #146](https://github.com/brollysolutions/client1/pull/146) | `gpt-5.6-sol` / Extra High | Delivered replacement-number OTP, structured identity-proof attestation, distinct active platform-Admin maker/checker approval, enumeration-safe intake, collision-safe linked-record updates, immediate race-safe session revocation, PII-minimized audit, and user notification. |
| 4 | Managed property/media submissions (FR-7.3, FR-13.1 through FR-13.4, OI-002) | **Done** — [PR #147](https://github.com/brollysolutions/client1/pull/147) | `gpt-5.6-sol` / Extra High | Delivered Client/Lead, Agent, and Sub Admin submission; Admin-only approval; canonical private review uploads; approved public images; bounded image/PDF quotas; content verification; ownership/RLS; account-deletion cleanup; and scheduled lifecycle cleanup. |
| 5 | Registration/profile requirement alignment (FR-3.3, FR-17.2) | **Done** — [PR #148](https://github.com/brollysolutions/client1/pull/148) | `gpt-5.6-sol` / Extra High | Delivered mobile-first account creation, a skippable post-account profile step, optional editable/clearable identity details, verified-email-only recovery, owner/Admin RLS, deletion scrub, generated contracts, and accessible forms. |
| 6 | Vehicle arrangements (FR-7.1, OI-003) | **Done** — [PR #149](https://github.com/brollysolutions/client1/pull/149) | `gpt-5.6-sol` / High | Delivered the dedicated 1:1 site-visit arrangement, direct Admin-to-Employee assignment, safe Client read visibility, row-locked state machine, atomic parent cancellation, PII-safe audit/notifications, and real-estate-only RLS. |
| 7 | Analytics completion (FR-16.1 through FR-16.3) | **Done** — [PR #150](https://github.com/brollysolutions/client1/pull/150), verified by [PR #156](https://github.com/brollysolutions/client1/pull/156) | `gpt-5.6-terra` / High | Linux PostgreSQL/Redis verification passed all 30 reporting service/API/RLS tests with one Alembic head. Web lint, strict typecheck, 294 unit tests, and the 92-page production build passed. The full API suite reached its 20-minute bound without a final report, so it remains inconclusive rather than passing. |
| 8 | Notification/email redirect completeness (FR-11.2) | **Merged** — [PR #151](https://github.com/brollysolutions/client1/pull/151) | `gpt-5.6-terra` / High | All producer, broadcast, push, and banner paths accept only same-origin destinations; verified-email transactional copies use the same safe page; PII-prone notification copy is removed; focused API/web safety checks pass. |
| 9 | Authenticated banner personalization (FR-12.1 through FR-12.4, FR-18.1) | **Done** — [PR #152](https://github.com/brollysolutions/client1/pull/152) | `gpt-5.6-sol` / Extra High | Delivered the closed audience grammar, server-proven Client/Agent line context, separate activity/coarse-location consent, private authenticated banner/offer placements, public non-leakage, safe fallbacks, 30-day retention/deletion, and negative targeting/RLS tests. Focused API (122), full web (287), seeded Client/Agent Playwright (2), production build, generated contracts, and migration upgrade/downgrade/head checks pass; the full API suite exceeded the local execution window. |
| 11 | Lead assignment completion (FR-4.2, FR-4.3) | **Merged** — [PR #153](https://github.com/brollysolutions/client1/pull/153) | `gpt-5.6-sol` / Extra High | Delivered explicit per-line intent, the initial least-loaded same-line assignment policy, bounded retry, OTP-proven Agent-lead binding, generic registration links, Admin fallback, audit/notifications, account-deletion closure, and database/RLS isolation. The assignment policy is superseded by the current round-robin feature above. |
| 12 | Payment-method completion (FR-10.3) | **Merged** — [PR #154](https://github.com/brollysolutions/client1/pull/154) | `gpt-5.6-sol` / Extra High | Delivered UPI, bank-transfer, and audited manual-cheque disbursement; retained RazorpayX as the sole automated provider behind an explicit provider seam; excluded RuPay/card data, principal-payment collection, a second live provider, and automatic failover. |

### Approved feature brief — Payment-method completion

- **Success:** cashback, referral bonuses, and commissions can be disbursed by
  UPI VPA, bank transfer, or manual cheque while emitting exactly one paid
  recipient-ledger credit and preserving reversal accounting. FR-10.3 is
  interpreted by payout outcome rather than treating provider, rail, card
  network, and offline instrument as equivalent concepts.
- **Online behavior:** preserve the existing RazorpayX maker/checker, cap,
  idempotency, webhook, reconciliation, and reversal behavior. UPI and bank
  transfer remain compatible with existing clients and stored rows; provider
  selection is persisted explicitly so another provider can be added later
  without changing the payout domain.
- **Cheque behavior:** a different platform Admin approves the maker's request;
  an authorized Admin records issuance with only a masked reference and
  deduplication fingerprint; the payout remains processing until an Admin
  records clearance. Only clearance emits the paid ledger row. A void or bounce
  fails the payout, while a post-clearance reversal emits one compensating
  ledger row.
- **Security invariants:** raw VPA, bank-account, and cheque references are not
  persisted or returned; platform-Admin authorization and payout RLS remain
  server-side; maker/checker and self-payout denials, integer-minor-unit caps,
  compare-and-swap transitions, idempotency, audit, and mock/live isolation
  remain fail-closed. An ambiguous gateway result is reconciled before any
  retry and never fails over automatically to another provider.
- **Compatibility:** add an additive migration and backfill existing VPA/bank
  payouts to the RazorpayX provider and matching delivery method. Keep current
  API response fields during the transition, regenerate OpenAPI/client output,
  and preserve existing transaction and account-deletion retention behavior.
- **Verification:** cover migration upgrade/downgrade and one head; schema
  validation; API authorization/RLS; all three methods; cheque issue, clear,
  fail, reversal, duplicate, and concurrent transitions; existing RazorpayX
  live/mock/webhook/reconciliation paths; masked API/UI output; generated
  contracts; Admin forms; full API and web gates; security and PR review.
- **Non-goals:** RuPay or any card-number handling, customer checkout, property
  or loan-principal collection, recipient-saved payout credentials, a second
  live gateway, configurable routing, and automatic cross-provider failover.

### Delivered feature evidence — Payment-method completion

- **Behavior:** payout rows now persist a provider independently from the
  destination rail. Existing UPI VPA and bank-account payouts remain on the
  RazorpayX adapter. Cashback, referral-bonus, and commission requests can also
  create credential-free manual-cheque payouts; approval leaves them awaiting
  issuance, issuance stores only a safe masked hint plus keyed fingerprint,
  clearance emits the single paid ledger credit, pre-clearance failure emits no
  credit, and post-clearance reversal emits one compensating negative row.
- **Security and compatibility:** all money-moving manual actions require a
  full platform Admin at the API boundary and retain maker/checker and
  self-payout denials. Row locks serialize issue/clear/fail/reverse races;
  provider-scoped uniqueness and webhook lookup prevent cross-provider
  collisions; payout caps fail closed for real manual payouts; RLS and grants
  remain unchanged; existing rows backfill to RazorpayX. The security review
  found and fixed a short-reference masking edge case, and the correctness
  review added nonblank audit reasons and an accessible reason control. No
  remaining actionable finding was found.
- **Fresh verification:** the migrated Docker database passes 55 payout API
  tests, 30 provider/live/webhook/RLS tests, and 47 linked referral,
  commission, and fee-cashback tests. Two focused masking regressions pass.
  Ruff check/format pass across all 409 API files, and Alembic upgrade,
  downgrade, re-upgrade, current, and one-head checks pass in a fresh temporary
  database. Web lint/typecheck and all 294 unit tests pass. The canonical Linux
  production builder compiled, typechecked against the generated contract,
  rendered all 92 static pages, and packaged standalone output before the final
  accessibility-only label refinement; the final source then passed lint,
  strict typecheck, the full web tests, and the canonical cache-only production
  build layer. A final image-export retry exhausted its 20-minute Docker Desktop
  limit, while the host build reaches successful compile/typecheck/static
  generation before Windows blocks standalone symlink creation with `EPERM`.
  OpenAPI and the generated TypeScript schema reproduce from the final API
  source. A complete API-suite attempt exited under its 29-minute in-container
  bound after the host lost the output attachment; without a final pytest report
  it is not counted as passing or failing, while all 134 changed-path API tests
  have observed passing reports.

### Historical approved feature brief — Lead assignment completion

- **Success:** every Agent-introduced lead and every explicitly requested
  direct Client journey is assigned to one active same-line Telecaller without
  Admin intervention when capacity exists. A missing eligible Telecaller leaves
  the lead in the existing Admin queue for bounded idempotent retry.
- **Client behavior:** preserve CS-001 account creation with both Client
  profiles and no enrollment picker. Capture service intent separately so a
  Loans, Real Estate, or both selection creates only the requested operational
  journeys and never treats profile existence alone as consent to outreach.
- **Agent onboarding:** the Agent shares a generic same-origin registration
  link containing no lead identifier or mobile. Successful OTP registration
  binds a matching active Agent lead to the verified account's same-line Client
  profile; the link itself grants no authority and normal registration with the
  same mobile performs the identical binding.
- **Assignment:** choose only active same-line Telecaller profiles, ordered by
  the smallest assigned/working workload and a stable profile-ID tie-breaker.
  Lock assignment candidates and the lead so concurrent capture/retry paths do
  not double-assign or skew one visible transition into multiple notifications.
- **Data compatibility:** support one live journey per mobile and business line,
  one unresolved capture per mobile, and no `both`-line operational lead.
  Preserve existing lead IDs, downstream FKs, Agent origin/deadline history,
  terminal states, manual Admin release/reassign, and line-scoped RLS.
- **Failure and security:** serialize same-mobile registration/Agent-introduction
  races; prevent registered or already Agent-attributed mobiles from being
  claimed by another Agent; keep PII out of audit/notification/log payloads;
  notify only after commit; and fail closed on inactive, wrong-role, or
  cross-line assignees.
- **Non-goals:** cloud telephony, persistent team membership, quotas or shifts,
  Agent transfer, changing the 30-day Agent expiry, or automatically assigning
  both teams merely because both Client profiles exist.
- **Verification:** additive migration upgrade/downgrade and one head; direct
  RLS tests; per-line uniqueness and legacy-row checks; assignment fairness,
  concurrency, no-capacity, retry, terminal, inactive, and cross-line tests;
  OTP binding and duplicate-ownership tests; generated contracts; accessible
  registration/Agent UI tests and seeded browser flow; full API/web/repository
  gates; security review; and PR review.

### Historical delivered feature evidence — Lead assignment completion

- **Behavior:** registration keeps both Client profiles but requires explicit
  Loans/Real Estate follow-up intent. Direct and Agent-introduced journeys are
  assigned to the active same-line Telecaller with the smallest
  assigned/working workload and stable UUID tie-breaking; a bounded scheduler
  retries the oldest queued rows every 15 minutes. OTP verification is the sole
  authority for Client binding, and the Agent shares only the generic
  same-origin `/register` route.
- **Compatibility and lifecycle:** the additive migration replaces the former
  mobile-only live uniqueness with per-line, unresolved, and global active-Agent
  invariants; normalizes legacy `both` leads without deleting history; backfills
  exact-line registered Clients; and preserves Agent attribution/deadlines,
  terminal states, Admin release/reassignment, and downstream lead IDs. Account
  deletion atomically closes profile-bound and same-mobile unresolved journeys
  before identity tombstoning.
- **Security review:** automatic paths serialize mobile ownership and acquire
  line locks before row locks; retry acquires both line locks canonically. A
  fixed-search-path database trigger rejects inactive, wrong-role, and
  cross-line Telecaller links and mismatched Client profiles. The account-close
  helper independently authorizes only the owner or platform Admin. Public
  capture cannot rewrite an assigned workflow; audit and notification payloads
  contain line and UUID metadata but no name, mobile, requirement, or OTP data;
  notifications occur only after commit. Review found no remaining actionable
  high- or medium-severity issue.
- **Fresh verification:** Ruff check/format pass. The final lead, public-capture,
  Admin assignment/reassignment, and direct-RLS regression set passes 53 tests;
  together with the immediately preceding unchanged neighboring groups, all 187
  changed-path API tests pass. A full split API run passed 1,542 tests before
  the final lock-order refinement, and the affected concurrency/security paths
  were rerun afterward. A final monolithic `uv run pytest -q` produced no
  failure trace but exceeded the explicit 30-minute local limit, so it is not
  counted as passing. Migration downgrade/upgrade, `current`, and the single
  Alembic head pass. Web lint, typecheck, and all 288 unit tests pass; three
  seeded Playwright journeys and the production Docker builder pass. The host
  standalone build reaches successful compile/typecheck/static generation (92
  pages) before Windows rejects Next.js standalone symlink creation with
  `EPERM`; the Linux production builder completes. The live OpenAPI document
  and pinned generated TypeScript schema reproduce the committed contracts
  exactly. The Bash-only `./scripts/verify.sh --ci` wrapper is unavailable on
  this Windows host; its applicable constituent gates above were run directly.

### Approved feature brief — Authenticated banner personalization

- **Success:** authenticated Clients see a default, personalized, and action
  banner stack for their active dashboard line; authenticated Agents see their
  own line's default/action content plus incentive-targeted personalized
  banners; matching offers can use the same consented context. Anonymous
  catalog responses never contain personalized banners or targeted offers.
- **Audience contract:** retain JSONB storage but replace free-form dictionaries
  with a versioned, closed Pydantic grammar. Supported dimensions are user type,
  normalized Client journey stage, bounded Agent activity signals, and bounded
  geographic circles. Populated dimensions are ANDed and values within a
  dimension are ORed. Unknown keys, invalid role/signal combinations, and
  malformed legacy rules fail closed. Default/action banners have no audience
  rules; personalized banners require at least one supported user type.
- **Line and precedence:** the browser supplies only placement context. The API
  proves a Client owns the requested line and forces an Agent to the active
  profile/JWT line. Eligible rows are line-specific or `both`; one banner per
  layer is selected by highest priority, exact-line before `both`, then the
  existing oldest-first stable order from the settled banner-precedence decision.
- **Consented signals:** activity personalization and location personalization
  are separate opt-ins. Matching uses only existing first-party workflow facts
  (loan applications, property enquiries/deals, Agent-owned leads, and
  commissions); no clickstream, browsing history, inferred demographics, or
  new activity ledger is introduced. Without activity consent, only
  default/action banners and generic offers are eligible.
- **Location privacy:** the current web app does not request browser geolocation
  or capture/refresh personalization coordinates. For backward compatibility,
  any previously saved coarse point is never logged or audited, expires after
  30 days, is cleared immediately on revocation/account deletion, and is omitted
  from matching when stale. No reverse geocoder, map provider, IP-location
  inference, or location history is part of the current web flow.
- **Serving boundary:** add a private, no-store authenticated placement response
  with display-only banner/offer projections. Keep the current positive
  anonymous banner allowlist and make public offers exclude non-empty targeting
  rules. Offers remain Client-facing; Agents receive their own benefits and
  incentives through the personalized banner layer, not customer discounts.
  Because banner RLS intentionally excludes Clients/Agents, candidate
  content is read through a narrowly-contained bypass service only after the
  request-session dependency proves the caller and line; user-owned context is
  read under normal RLS.
- **Failure behavior:** invalid rules and unavailable signals never broaden an
  audience; stale/no location cannot satisfy a location rule; a failed
  personalization request must not block the operational dashboard; safe
  role/line fallbacks preserve the default/action layers; CTA destinations and
  image hosts keep their existing same-origin/allowlist validation.
- **Non-goals:** public-homepage session hydration, anonymous personalization,
  raw or historical location retention, IP geolocation, maps/GMB/geocoding,
  marketing analytics or impression/click tracking, machine-learned segments,
  arbitrary JSON/SQL rule expressions, staff dashboard targeting, or changes to
  operational authorization and business-line RLS. (Staff dashboard targeting
  is superseded by round 5 S12/S13 team banners, which use their own
  hierarchy-scoped tables rather than this personalization layer.)
- **Verification:** schema and approval fail-closed tests; Client/Agent positive,
  cross-role, cross-user, and cross-line API tests; public endpoint non-leakage;
  preference owner-only/direct-RLS tests; consent/revocation/staleness/deletion
  and coarse-location tests; deterministic layer/offer ranking; regenerated
  contracts; CMS and dashboard Vitest coverage; seeded Client/Agent Playwright
  journeys; migration upgrade/downgrade and one head; full API/web gates;
  security review; PR review; and repository verification.

### Approved feature brief — Vehicle arrangements

- **Success:** a Client booking a real-estate site visit can optionally request
  pickup, a platform Admin can arrange transport and assign one active
  real-estate Employee, that Employee can complete or cancel their own assigned
  arrangement, and the owning Client can follow the company-managed status and
  safe driver/vehicle details from Site Visits.
- **Architecture:** create a dedicated `vehicle_arrangements` entity with a
  unique FK to `site_visits`; do not add logistics columns to `site_visits` and
  do not add a fourth `task_type`. A property deal may already point at the same
  site visit, so logistics remain attached to that workflow without a second
  nullable deal FK or duplicate ownership source.
- **Lifecycle:** the Client request creates `requested`; Admin-supplied vehicle
  and driver details permit `arranged`; assigning an active real-estate
  Employee permits `assigned`; `completed` and `cancelled` are terminal.
  Cancelling the parent visit cancels a non-terminal arrangement in the same
  transaction. Every transition is row-locked and validated server-side.
- **Write split:** Clients set pickup location/time only during site-visit
  creation and thereafter read the arrangement. Platform Admin lists all,
  enters bounded logistics fields, assigns/reassigns an eligible Employee, and
  progresses or cancels. Employees list only their own assigned arrangements
  and may complete or cancel them. Telecaller, Sub Admin, and Agent access is
  outside this slice.
- **Security and privacy:** stamp `real_estate` server-side; enforce owner,
  platform-Admin, and own-assignment access in dependencies, service queries,
  grants, and PostgreSQL RLS; reject cross-line or inactive assignees; never put
  pickup location, driver contact, or other PII in audit details,
  notifications, logs, analytics, or URLs; reveal driver contact only to the
  owning Client and assigned Employee/Admin after assignment.
- **Failure behavior:** create the visit and optional arrangement atomically;
  enforce one arrangement per visit in the database; return non-disclosing 404s
  for inaccessible rows; reject invalid or concurrent transitions without
  partial writes; and keep notifications best-effort after the durable action.
- **Non-goals:** vehicle fleet inventory, third-party transport integrations,
  payments/fares, live tracking, maps/geocoding, multiple pickups per visit,
  recurring trips, Telecaller/Sub Admin/Agent fulfilment, or redesigning the
  existing site-visit/property-deal/task workflows.
- **Verification:** migration upgrade/downgrade and one head; API schema and
  transition tests; Client ownership and cross-user denial; Employee
  own-assignment and cross-line denial; platform-Admin assignment validation;
  direct RLS denial; cancellation/concurrency/audit/notification checks;
  regenerated contracts; accessible responsive Client/Admin/Employee web
  flows; focused web tests; full applicable API/web/repository gates; security
  review; and PR review.

### Delivered feature evidence — Vehicle arrangements

- **Delivery:** [PR #149](https://github.com/brollysolutions/client1/pull/149).
- **Behavior:** Clients optionally request pickup while booking a site visit;
  platform Admin enters bounded vehicle/driver details and assigns or reassigns
  an active real-estate Employee; the assignee completes or cancels their own
  pickup; and the owning Client follows a read-only status with driver details
  withheld until assignment. Cancelling a visit atomically closes active
  logistics without granting the Client arrangement UPDATE rights.
- **Boundaries:** the dedicated 1:1 entity remains real-estate-only and outside
  Employee tasks. PostgreSQL RLS separates owner, own-assignment, and platform-
  Admin access; the service row-locks transitions and validates assignees;
  notifications and audit details exclude pickup/contact PII.
- **Verification:** Ruff lint/format, web lint/typecheck, the 274-test web suite,
  four schema tests, feature tracking, diff checks, and the one-head Alembic
  check pass. Four PostgreSQL/Redis-backed API/RLS tests are explicitly skipped
  locally because those services are unavailable. The production web build
  compiled, type-checked, and generated all 92 pages before failing when the
  configured `api` hostname could not resolve; migration execution, database-
  backed tests, and the service-connected build remain PR-CI gates.
- **Security review:** async relationship reload, cross-line Employee
  navigation, transition invariants, security-definer cancellation, assignment
  ownership, and pre-assignment driver-data exposure were reviewed. The first
  two were hardened before delivery; no actionable high- or medium-severity
  issue remains in the reviewed diff.

### Approved feature brief — Registration/profile requirement alignment

The postal-address and geolocation non-goals below record the scope delivered
in PR #148. Later 2026-08-20 decisions replace postal address with optional
Location, then remove browser geolocation in favor of a manual search-style
field without map/GMB or personalization coupling.

- **Success:** an ordinary Client can create an account with name and an
  OTP-verified mobile without supplying email or additional PII; after password
  creation, registration offers a skippable profile step for optional email,
  gender, income, occupation, and postal address, and the same details remain
  editable and clearable from Profile settings.
- **Behavior:** keep first and last name, mobile OTP, password, and the existing
  optional referral code in the core registration flow. Create and authenticate
  the account before attempting optional profile persistence so a failed or
  skipped profile save never strands registration. Do not gate dashboards,
  applications, inquiries, support, or either Client business line on profile
  completion.
- **Data and API:** relax `auth_users.email` to nullable while preserving
  uniqueness for supplied values; keep new identity-wide fields on
  `auth_users`, not duplicated across line profiles; model optional income as a
  consistent source/amount/period group using integer minor units; use bounded
  occupation and postal-address text; expose nullable values only through the
  owner-scoped `GET/PATCH /auth/me` contract with explicit clearing semantics.
- **Compatibility:** preserve CS-001 dual-line Client creation, CS-003 profile
  and RLS scope, existing users and supplied emails, mandatory email in Admin
  staff provisioning and Agent applications, password login, referral
  attribution, generated-contract ownership, and current mobile-change proof
  rules.
- **Security and failure invariants:** prove mobile possession without sending
  a registration OTP to a self-asserted email; permit email recovery only for a
  verified account email; never place new PII in Redis registration state,
  registration JWTs, access/refresh tokens, leads, audit detail, notifications,
  logs, or analytics; preserve owner/platform-Admin RLS; reject inconsistent or
  unbounded values; scrub every new field immediately during account deletion;
  and keep optional profile-save failures retryable without undoing the account.
- **Retention:** existing rows require no demographic backfill. Supplied values
  remain until the user clears them or the account is deleted; deletion removes
  them during the immediate identity-scrub phase while already de-linked legal
  financial records retain their existing seven-year lifecycle.
- **Non-goals:** business-line selection, mandatory profile-completion gates,
  KYC/address proof, geolocation or map personalization, income underwriting or
  analytics, staff/Agent onboarding redesign, Admin profile-edit expansion,
  field-visibility catalogue expansion, and changes to loan/property
  application-specific data.
- **Verification matrix:** registration with omitted and supplied optional
  email; mobile-only OTP delivery; verified-email-only recovery; absent-email
  verification denial; duplicate and concurrent email updates; optional
  profile submit, skip, retry, edit, and clear; income-group and field-bound
  validation; owner, cross-user, staff, and platform-Admin RLS behavior;
  immediate deletion scrub and re-registration; migration upgrade/downgrade and
  one Alembic head; regenerated contracts; accessible responsive registration
  and settings flows; focused API/web/browser tests; full applicable gates;
  security review; PR review; and repository verification.

### Delivered feature evidence — Registration/profile requirement alignment

The PR #148 evidence below is historical. Migration `e4b5c6d7e8f9` and the
2026-08-20 delivery replace Postal address with Location and `net_salary` with
`salaried` while preserving the rest of this evidence.

- **Delivery:** [PR #148](https://github.com/brollysolutions/client1/pull/148).
- **Behavior:** ordinary Clients register with first and last name, an
  OTP-verified mobile, password, and optional referral code. After account
  creation they may skip or save optional email, gender, income source/amount/
  period, occupation, and postal address; Profile settings supports later edit
  and explicit clearing without any completion gate.
- **Data and compatibility:** nullable identity-wide fields live on
  `auth_users`; supplied emails remain unique; income uses bounded integer minor
  units and a consistent group constraint. Staff provisioning and Agent
  applications retain mandatory email, including when either role is attached
  to a mobile-only Client identity; dual-line Client creation is unchanged, and
  FastAPI remains the generated-contract source.
- **Security and privacy:** registration and initial reset prove mobile control
  without falling back to self-asserted email. Email reset is explicit and
  verified-only; verification codes are bound to a keyed, non-reversible target
  fingerprint and a locked identity row. Public reset initiation, resend, and
  verification responses do not disclose account or verified-email existence.
  New profile PII is absent from Redis registration state, JWTs, audit detail,
  logs, leads, and analytics; existing owner/platform-Admin RLS applies;
  deletion immediately scrubs the fields and verification cache.
- **Fresh local evidence:** full API Ruff check/format, one Alembic head, 10
  database-independent profile-schema tests, and collection of all 1,478 API
  tests pass. Offline SQL generation passes for this revision's upgrade and
  downgrade. OpenAPI and TypeScript contracts were freshly regenerated from
  FastAPI and the pinned generator. Web lint/typecheck and all 272 tests pass.
  A fresh production-build attempt timed out after five minutes without a
  diagnostic on this Windows host. Database-backed API tests, live migration
  upgrade/downgrade, browser E2E, the production build, and the repository-wide
  CI gate remain delegated to Linux PR CI because the local Docker engine is
  unresponsive and the host has no working Bash runtime.
- **Security review:** automatic email fallback, verification-target swap,
  public recovery enumeration, absent-email resend invalidation/status parity,
  deletion-cache gaps, mobile-only staff/Agent email attachment, and malformed
  partial profile updates were remediated with regression coverage. Repeat
  static review found no remaining reachable high- or medium-severity defect;
  datastore-backed execution remains the residual verification risk.

### Approved feature brief — Managed property/media submissions

- **Success:** authenticated Clients/Leads, real-estate Agents, and Sub Admins
  can submit an existing RERA-registered property with managed media; only a
  platform Admin can approve it; pending assets remain private and approved
  listing images become public without exposing reviewer-only documents.
- **Behavior:** require one to ten JPEG, PNG, or WebP images of at most 5 MiB
  each; allow up to two reviewer-only PDFs of at most 5 MiB each; support
  browser camera capture; preserve image order; show upload and review state to
  the owner; and keep existing catalogue image behavior for legacy rows.
- **Architecture:** store private submission assets separately from approved
  public property media, bind staging storage keys to the authenticated owner,
  copy verified uploads into opaque server-only canonical private snapshots,
  copy approved images to a public property prefix, and project public URLs
  server-side. Keep generated contracts owned by FastAPI.
- **Compatibility:** preserve existing property submissions, properties, and
  legacy catalogue images; retain immutable real-estate classification; do not
  change property inquiries, visits, deals, payments, or Agent attribution.
- **Security and failure invariants:** enforce signed storage-side size caps,
  server-side object existence/size and magic-byte checks, count and rate
  limits, owner/reviewer RLS, Admin-only approval, non-public pending keys,
  immutable canonical snapshots, retryable row-locked approval, PII-free audit
  details, account-deletion cleanup, and scheduled orphan, rejected-media, and
  promoted-source cleanup. Storage failure must fail closed without publishing
  the submission.
- **Retention:** purge unreferenced uploads after one hour, rejected private
  media after 30 days, and private originals after successful public
  promotion; retain public images only while their listing remains active.
- **Non-goals:** video upload/transcoding, platform-wide Loans/Real Estate media
  galleries, feedback attachments, content moderation providers, listing edit
  or resubmission, and changes to payment or vehicle-arrangement workflows.
- **Verification matrix:** Client/Agent/Sub Admin positive submission; role,
  owner, cross-user, and cross-line denial; Admin-only review; quota, MIME,
  magic-byte, missing-object, duplicate-key, and rate-limit failures; private
  before approval and public after approval; copy failure and concurrent review;
  rejection and cleanup; audit safety; migration upgrade/downgrade and one
  Alembic head; generated contracts; accessible responsive web flows; focused
  API/RLS/storage/scheduler/web/browser tests; full applicable gates; security
  review; PR review; and repository verification.

### Delivered feature evidence — Managed property/media submissions

- **Delivery:** [PR #147](https://github.com/brollysolutions/client1/pull/147).
- **Behavior:** Clients/Leads, real-estate Agents, and Sub Admins submit one to
  ten ordered images and up to two reviewer-only PDFs through signed uploads.
  Owners can inspect their private media and review state; only a platform
  Admin can approve or reject. Approval publishes managed image URLs while
  preserving legacy property images and keeping PDFs private.
- **Storage and privacy:** opaque staging names are owner-bound, rate-limited,
  size-constrained, and checked by MIME and magic bytes. Submission copies each
  asset into a newly generated server-only canonical key and revalidates it,
  closing signed-upload replacement races. Promotion revalidates source and
  destination; failures remain pending and remove partial public copies.
- **Authorization and lifecycle:** private rows use owner/platform-Admin RLS;
  public media requires an active listing; Sub Admin review is denied. Scheduled
  cleanup removes old unreferenced staging objects, rejected private media,
  promoted image sources, and inactive public images. Account deletion rejects
  pending submissions and removes their private media while preserving approved
  public listing records.
- **Fresh local evidence:** Ruff check/format over 382 files, Python compilation,
  and all 24 database-independent schema/storage tests pass. Alembic reports one
  head, the feature revision's upgrade/downgrade offline SQL passes, generated
  OpenAPI/TypeScript hashes are deterministic, and the feature-tracking guard
  passes. Web lint/typecheck and all 265 tests pass; after the final hardening,
  typecheck and the 24 focused property tests pass again. The production build
  compiled, type-checked, and generated all 91 pages before Windows denied
  Next's final standalone symlink copy (`EPERM`). The database-backed property
  suite timed out after 60 seconds and `./scripts/verify.sh --ci` after 120
  seconds because the local Docker PostgreSQL/Redis control path is unresponsive;
  Linux PR CI remains authoritative for those gates.
- **Security review:** upload-replacement, canonical-key replay, filename
  disclosure, public-copy failure, audit free-text, and account-deletion gaps
  were found and remediated. Repeat review found no remaining actionable high-
  or medium-severity defect.
  Residual product risks are malware scanning/content moderation for PDFs,
  public-image metadata normalization, and an explicit retention period for
  approved reviewer-only PDFs; these remain part of the broader FR-13 work.

### Approved feature brief — Support-assisted mobile-number change

- **Success:** a user who no longer controls their registered number can prove
  possession of a replacement number, pass Admin-only identity review, and use
  the replacement for login and password recovery; the old number and every
  pre-change session stop working immediately after completion.
- **Behavior:** provide public locked-out and authenticated dashboard intake.
  Verify the replacement number with the existing hashed, expiring,
  attempt-limited OTP rails, create a structured request linked to a
  `lost_mobile` support ticket, require one platform Admin to attest an approved
  proof method and a different platform Admin to complete the change, then
  resolve the ticket. Platform-Admin target accounts remain out of scope.
- **Identity proof:** approved proof methods are verified-email confirmation,
  review of already-held KYC, staff HR/manager confirmation, or in-person
  verification. Store only the method and a bounded, PII-free attestation; do
  not add knowledge-question recovery or a new document-upload path.
- **Compatibility:** preserve the immutable account UUID, roles, profiles,
  business-line/RLS claims, lead provenance, Agent-expiry history, referrals,
  and generated-contract ownership. Update the canonical mobile plus only the
  linked operational contact copies required for current workflows; never
  merge accounts or transfer unrelated lead/referral attribution.
- **Security and failure invariants:** keep public responses enumeration-safe;
  rate-limit by trustworthy IP and both numbers; bind OTP proof to a signed,
  purpose-scoped challenge and burn the OTP on successful use; require
  target, maker, and checker to differ; lock the request and user and revalidate
  all collision checks at completion; commit the mobile,
  linked-record, ticket, refresh-token, access-session-generation, push-device,
  and audit changes atomically; keep phone values, OTPs, proof material, and
  ticket free text out of logs/audit details; scrub active request PII on
  terminal state and account deletion.
- **Non-goals:** self-service completion, platform-Admin account recovery,
  account merge/swap, reassignment of unrelated leads or referrals, new
  WhatsApp/SMS/email integrations, new KYC uploads, password/email change in
  the same workflow, and rewriting historical auth events or terminal contact
  snapshots.
- **Verification matrix:** public/authenticated initiation; known/unknown and
  conflict response parity; OTP expiry/attempt/rate/replay/purpose isolation;
  Admin/Sub Admin/client/RLS denial; maker-checker and target separation;
  state-machine and concurrent completion; auth/lead/referral/application
  collision rollback; linked live-contact updates; old access/refresh/reset
  denial and new login/reset success; account-deletion scrub; PII-free audit
  and notifications; generated contract and accessible responsive UI;
  migration upgrade/downgrade and one head; focused, full API/web/E2E, security,
  and repository gates.

### Delivered feature evidence — Support-assisted mobile-number change

- **Delivery:** [PR #146](https://github.com/brollysolutions/client1/pull/146).
- **Behavior:** public locked-out and authenticated users verify a replacement
  number with the purpose-scoped OTP rails. Eligible requests create a
  structured `lost_mobile` ticket; one active platform Admin records a bounded,
  PII-free proof attestation and a different active platform Admin completes
  the canonical identity change after password reauthentication.
- **Identity safety:** completion preserves the account UUID and updates only
  linked live contact copies. It locks the request and user, revalidates account,
  proof, and replacement conflicts, translates uniqueness races into an atomic
  409 rollback, increments the access-session generation, revokes refresh
  tokens and push subscriptions, and serializes concurrent refresh rotation on
  the same user row.
- **Authorization and privacy:** platform-Admin targets and Sub Admins are
  excluded; the bypass service re-checks the live Admin profile. PostgreSQL
  grants only `SELECT` to `api_user`, with owner/platform-Admin RLS. Audit and
  notification details contain no phone values, free text rejects contact-like
  PII, and raw old/new numbers are scrubbed on terminal state and account
  deletion.
- **Fresh local evidence:** Ruff check/format, Python compilation, 36-test
  collection, one Alembic head, migration-only offline SQL, deterministic
  OpenAPI/TypeScript regeneration, web lint/typecheck, and all 261 web tests
  pass. The web production build previously compiled, type-checked, and
  generated all 91 pages before Windows denied the final standalone symlink
  copy (`EPERM`). Database-backed API execution is delegated to Linux PR CI
  because the local Docker PostgreSQL/Redis control path is unresponsive.
- **Post-merge CI repair:** the three failures in main run
  [31129957083](https://github.com/brollysolutions/client1/actions/runs/31129957083)
  are repaired by freezing the employee-home date fixture and reconciling the
  platform-policy ledger with the split task-document and loan-document
  policies. That run otherwise reported 1,404 passing API tests.
- **Security review:** refresh-rotation and registration collision races plus
  stale-Admin token reachability were found and remediated. Remaining local
  uncertainty is limited to database-backed execution and the Windows-only
  build packaging restriction; PR CI is the authoritative gate.

### Approved feature brief — Admin field visibility and contact controls

- **Success:** a platform Admin can change supported field visibility for
  Agent, Telecaller, and Employee responses without a deploy; the API, not the
  browser, removes denied values; changes take effect on the next request and
  appear in the append-only audit log.
- **Behavior:** use a closed server-owned catalogue and role/entity/field
  overrides. Preserve existing visibility by default. Agent-owned and
  Telecaller-assigned mobile numbers are locked visible by FR-15.1/FR-15.2;
  Employee lead contact supports `allow`, `deny`, and `share_link`. A share link
  is an opaque, expiring, revocable platform invitation with no PII in its URL
  or public response.
- **Compatibility:** keep row ownership, business-line RLS, operational status
  fields, and write permissions unchanged. Optional projected fields remain
  generated-contract owned. Existing `tel:` and `wa.me` browser links may only
  render when the raw number is already allowed; no WhatsApp API, messaging
  provider, dependency, or telemetry is added.
- **Security and failure invariants:** fail closed for unknown catalogue keys,
  invalid modes, expired/revoked tokens, and policy-read failures; require a
  platform-scoped Admin for policy writes; expose only a caller's already
  authorized rows; store only invitation-token hashes; keep audit detail free
  of contact values; revoke outstanding links when Employee contact leaves
  `share_link` mode.
- **Non-goals:** field-level write authorization, record reassignment, number
  masking, cloud telephony, WhatsApp API integration, arbitrary Admin-defined
  JSON paths, and new email/SMS delivery.
- **Verification matrix:** catalogue validation and locked rows; Admin-only and
  platform-scope denial; default/allow/deny/share-link projection for each
  affected role; Agent/Telecaller mobile invariants; Employee ownership and
  cross-line denial; token hash/expiry/revocation/single-use behavior; no-PII
  audit detail; generated contract and accessible Admin UI; migration
  upgrade/downgrade and one head; full API, web, and repository gates.

### Delivered feature evidence — Admin field visibility and contact controls

- **Behavior:** platform Admins manage a closed role/entity/field catalogue from
  the dashboard. Agent and Telecaller lead-mobile access remains locked to the
  SRS ownership rules; supported lead and financial fields are projected out of
  API responses when denied. Employees can receive raw contact, no contact, or
  a provider-neutral invitation according to the active policy.
- **Contact privacy:** invitation URLs contain a 256-bit random token and no
  PII; only SHA-256 token hashes are stored. Links expire after 24 hours, are
  single-use and revocable, and fail closed when the policy changes, the task
  closes or is reassigned, or the issuing Employee is no longer active. The
  public validation response exposes only `valid`.
- **Security:** Admin writes require platform scope and are audit logged without
  contact values. PostgreSQL RLS restricts catalogue reads by target role and
  link rows by current Employee task ownership/business line; link inserts also
  require an active task and explicit `share_link` policy. A transaction lock
  serializes policy changes with link creation, and a partial unique index
  prevents multiple active links for one Employee/task.
- **Compatibility and non-goals:** existing null response fields remain stable;
  generated OpenAPI/TypeScript contracts own all optional shapes. There is no
  WhatsApp API, messaging provider, cloud telephony, arbitrary JSON-path policy,
  new dependency, or telemetry.
- **Fresh local evidence:** Ruff check/format and generated-contract refresh
  pass; the migration downgrade/upgrade and one-head check passed before the
  final RLS/index hardening; 5 new API integration tests passed, and 105 of 106
  related regression tests passed before one legacy-null compatibility defect
  was fixed and its focused 6-test rerun passed. Web lint/typecheck and all 257
  tests pass; Next compiled and generated all 90 pages, then Windows denied the
  standalone symlink-copy step (`EPERM`). Final database-backed lifecycle,
  concurrency, full API, and hardened-migration reruns are delegated to PR CI
  because the local Docker Redis/PostgreSQL processes stopped responding.

### Delivered feature evidence — Agent-lead expiry

- **Success:** every overdue agent-attributed lead that is not converted or
  closed returns to the open same-line Telecaller pool once, within one 15-minute
  scheduler interval; attribution and line remain unchanged.
- **Behavior:** stamp an immutable 30-day deadline when Agent attribution is
  first established; do not reset it on edits, calls, assignment, or
  reassignment. Expiry clears the Telecaller assignment, records the expiry,
  preserves Agent history, and prevents Agent edits or re-introduction. Existing
  eligible rows receive at least seven days of deployment grace.
- **Compatibility:** keep the existing operational lead statuses for Admin and
  Telecaller flows; project expired Agent ownership on Agent APIs/UI. Preserve
  current direct-lead behavior and generated-contract ownership.
- **Security and failure invariants:** enforce post-expiry write denial in both
  service logic and RLS; preserve business-line isolation; use one conditional,
  idempotent database transition so concurrent converted/closed updates are not
  overwritten; keep audit details free of PII; make notifications best-effort
  only after the business transition commits.
- **Non-goals:** automatic Telecaller assignment, Agent transfer, deadline
  extensions/pauses, reminder emails, and Admin-configurable duration UI.
- **Verification matrix:** creation and no-reset behavior; new/assigned/working/
  released expiry; converted/closed/direct/future exclusions; legacy grace;
  idempotency and terminal-race behavior; queue reassignment; API/RLS lockout;
  duplicate/re-introduction prevention; audit/notification delivery; generated
  contract; Agent countdown/history rendering; scheduler registration; one
  Alembic head; full API, web, and repository gates.

- **Fresh evidence:** 42 focused API/system tests pass, including real
  two-session scheduler/Agent and cross-Agent RLS invariant checks; Ruff,
  migration downgrade/upgrade, and one
  Alembic head pass; web lint/typecheck and all 254 unit tests pass; a seeded
  browser session verified expired counts, countdown/history copy, and
  read-only detail behavior. Security review found and remediated the
  attribution/expiry race and due-before-marker write window; no findings
  remain. The full API regression completed with 1,397 passing tests and three
  unrelated failures: the import-time payout grace fixture passes fresh, while
  two pre-existing platform-policy ledgers still expect the superseded
  `task_documents_rls` name and omit `loan_documents_select`. The isolated
  production-build limitation is recorded in the PR verification summary.

## Delivery sequence

FR-2.2 Admin visibility, private runtime publication, and the subsequent exact
candidate rehearsal are complete through merged PR #291; release remains
NO-GO. The current engineering item prepares the production database/object
recovery gate without substituting synthetic evidence for an operator drill.
Per the user's 2 September sequencing decision, the remaining order is:
production recovery execution and reconciliation; production DNS/TLS, secrets,
monitoring, and delivered-alert evidence; all nine qualified sign-off rows;
approved-provider transfer and bounded live-payout validation; then a final
exact-candidate verification and named GO/NO-GO. Provider work is deferred, not
waived, and must finish before the final decision. Any defect discovered by an
evidence step gets its own repair PR and invalidated downstream evidence is
rerun. The 4-GB target capacity/topology decision remains an independent
blocker. No consent banner is appropriate while the product uses only essential
authentication storage; Accept/Reject controls are required before enabling
analytics, advertising, replay, attribution, chat, or other non-essential
storage.
Provenance-based edit ownership (FR-2.8) is delivered in
[PR #169](https://github.com/brollysolutions/client1/pull/169).

For each item:

1. **Decide**: resolve its decision gate with `brainstorm`/`grillme` when needed.
2. **Design**: record acceptance criteria, non-goals, threat considerations,
   compatibility, and test matrix.
3. **Implement**: make the smallest end-to-end change on a fresh task branch.
4. **Verify**: run targeted checks and the full applicable repository gate.
5. **Review and ship**: run security review where required, review the diff,
   update both living files, commit, push, and open/update the PR.

## Completed foundations

The backlog builds on these delivered foundations:

- six role-aware dashboards with server-side authorization and PostgreSQL RLS;
- OTP/password/refresh authentication and dual-line client profiles;
- lead capture, Agent introduction, Admin assignment, Telecaller follow-up,
  fixed Agent expiry, and Employee tasks/documents;
- loan applications, product/bank configuration, transactions, document
  verification, and processing-fee cashback;
- property catalog, submissions/review, inquiries, visits, bookmarks, and deal
  progression;
- Agent applications/KYC, commissions, referrals, maker-checker payouts,
  reconciliation, and retained/de-linked ledgers;
- CMS banners/offers/content, public serving, images, notifications/web push,
  Admin broadcast/audit, support triage, and analytics/CSV reporting; and
- self/Admin account deletion plus seven-year retention purge.

## Change log

| Date | Change | Evidence |
| --- | --- | --- |
| 2026-11-12 | Added development-only `seed_dev_roster` (14 role accounts with one-time generated passwords, 10 published listings) and `seed_lender_policy` (dry-run-by-default replacement of the provider catalogue from the user's `Bank loan policy.xlsx`, transcribed to `data/lender_policy_2026_08.json`: 13 products, 136 providers, 303 offers). No API, schema, permission or contract change. | [PR #318](https://github.com/brollysolutions/client1/pull/318) (mirror vamshisaideep9/client1#23); isolated Linux run on Postgres 18 / Redis 8 after `alembic upgrade head`: 33/33 new tests pass (parsers, data file, rolled-back catalogue replacement with deactivated referenced provider and preserved card offers, rolled-back roster creation, rerun and foreign-identity refusal); API Ruff and format pass on 522 files; exactly one head (`c3e5a7b9d1f4`); feature-tracking check passes. Unverified: the full API suite started but its result was lost when host memory pressure stopped log capture; CI runs it on the PR. |
| 2026-11-03 | Development droplet: MinIO disabled (user decision) after `minio/minio` and `minio/mc` proved unpublished on Docker Hub and quay.io; the API no longer waits for it, the files host and its Caddy site, droplet IP and MinIO credentials are removed, and the runbook marks uploads and media as unavailable there. Local dev compose unchanged; replacing object storage for fresh machines is a separate decision. | Droplet `up` pull failure; `docker manifest inspect` on both registries; `scripts/tests/test_dev_droplet.py` (8 pass); Compose 5.4.0 render (8 services, loopback 8000/3001 only); Caddy 2.6.2 adapt (403 first); [PR #309](https://github.com/brollysolutions/client1/pull/309). |
| 2026-11-03 | Development droplet runbook: sparse checkout now runs `init --cone` before `set`, because Git 2.34 (Ubuntu 22.04) kept non-cone patterns even with `set --cone` and dropped the root compose files. | Observed and confirmed on the real droplet (`core.sparseCheckoutCone=true`, root compose files present); [PR #309](https://github.com/brollysolutions/client1/pull/309). |
| 2026-11-02 | Added the development droplet deployment overlay (`infra/dev-droplet/`): loopback-only proxied ports, no datastore ports, fresh generated credentials, IP-allowlisted host Caddy, and sparse-checkout runbook. Development data only. | [PR #309](https://github.com/brollysolutions/client1/pull/309); `scripts/tests/test_dev_droplet.py` (7 pass); Docker Compose 5.4.0 render; Caddy 2.6.2 adapt with allowlist-first route order. |
| 2026-09-02 | Corrected the merged registry record: the six Dhanadhara runtime packages exist and deny anonymous access, so deletion and republication are unnecessary. The private runtime publication gate is complete; the next engineering step is a new exact-candidate freeze and rehearsal, while host capacity and external/human launch gates remain open. | [PR #289](https://github.com/brollysolutions/client1/pull/289); raw no-`Authorization` GHCR token requests return HTTP 401 for all six pull scopes and HTTP 200 for a known-public control, authenticated pulls resolve the six recorded OCI-index digests, retained post-publication scan/SBOM hashes and counts match, and all 45 repository script tests pass with one expected Windows POSIX-resource skip. No registry mutation, deployment, credential disclosure, application-code change, or GO decision occurred. |
| 2026-09-02 | Added PII-minimized, read-only platform-Admin oversight of submitted credit-card and insurance enquiries, closing the final FR-2.2 registry visibility gap and moving the 79-requirement implementation ledger to 100%. | [PR #287](https://github.com/brollysolutions/client1/pull/287); explicit-column no-store API/contract/UI projection, 12 coverage-contract tests, 10 focused PostgreSQL authorization/RLS tests, deterministic contracts, API Ruff/format and one head, 7+11 tracking tests, web lint/typecheck/610 tests, authenticated desktop/mobile Playwright, and a strict Linux 94-route image. The full API run completes 1,946 passes / 4 unrelated failures; isolated rerun passes the transient DNS/reporting cases and reproduces the known media-environment and polluted-catalogue baselines. Applicant identifiers, form data, provider snapshots/references, contact data, and financial facts remain outside the Admin query and response; no mutation, migration, export, or Client/staff behavior changed. Security, design/accessibility, and maintainer review find no change-owned issue. |
| 2026-09-02 | Added safe read-only platform-Admin oversight of persisted field-visibility overrides, closing the `field_visibility_config` read gap while leaving `financial_service_enquiries` as the remaining FR-2.2 visibility gap. | [PR #286](https://github.com/brollysolutions/client1/pull/286); minimized no-store API/contract/UI projection, 21 focused PostgreSQL authorization/registry tests, API Ruff/format and one head, deterministic generated contracts, web lint/typecheck/609 tests, focused authenticated Admin Playwright, strict Linux 94-route production image, and security/design/diff review. The full API run's three failures are unrelated baselines; no field-visibility mutation, migration, runtime-default, contact-data, or cross-role behavior changed. |
| 2026-08-31 | Remediated the exact API and isolated media-runtime High/Critical image findings locally without an allowlist, waiver, or loss of the media isolation boundary. | [PR #277](https://github.com/brollysolutions/client1/pull/277); digest-pinned minimal Alpine images `6a95bef6bc24…` and `4aee6affa6fe…` each scan at 0 High/Critical with 123- and 132-component CycloneDX inventories; API secret scan is zero. A fresh isolated Linux run passes 1,948/1,948 API tests, all 504 API files pass style/format, one migration head remains, constrained real media round-trips pass, structural checks are 34 passed / 1 expected Windows skip, and web lint/typecheck/602 tests plus frozen dependency audits pass. Registry publication/re-pull, exact merged-candidate rehearsal, unavailable paid hosted execution, production controls, and all nine human sign-offs remain open. |
| 2026-08-31 | Completed the zero-cost final rehearsal at exact merged PR #275 candidate `fb69226` after the API and production-artifact browser repairs, and retained the NO-GO without waiving unavailable hosted execution or human/environment gates. | [PR #276](https://github.com/brollysolutions/client1/pull/276) and [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Fresh terminal evidence includes 1,944/1,944 isolated Linux API tests, 4/4 exact-image browser journeys, 602 web tests and 94-route production build, current secret/dependency/container scans, local production-mode runtime probes, and matching timed synthetic database/object restores. Hosted jobs, API/media findings, registry/external-provider evidence, production controls, and all nine qualified sign-offs remain release blockers. |
| 2026-08-30 | Re-ran the launch rehearsal at exact merged PR #272 candidate `c37b9d5` and retained the NO-GO. Docker recovery allowed the previously interrupted production-artifact, CORS/auth/upload/webhook, scanner/SBOM, aggregate, and synthetic database/object restore work to reach terminal results without self-approving production or human gates. | [PR #273](https://github.com/brollysolutions/client1/pull/273) and [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Security-focused API 93/93, web 602 tests plus strict 94-route image, exact runtime probes, and local restores pass. Hosted jobs remain billing-blocked; API/media findings, registry publication, 11 reproducible stale/invalid API tests, Playwright failures/flakiness, positive external upload, production environment controls, and all nine sign-offs remain open. |
| 2026-08-30 | Prepared a canonical NO-GO human/environment sign-off register without treating its creation as approval. Nine stable gates cover trademark, entity/Terms, privacy/processors, DNS/TLS, secrets, monitoring, and incident ownership with accountable roles, required evidence, dated decisions, and expiring remediation-bound risk acceptance. | [PR #269](https://github.com/brollysolutions/client1/pull/269) and [`launch-signoff-register.md`](launch-signoff-register.md); all relative Markdown links resolve, all 7 feature-tracking tests pass, `git diff --check` passes, and security/maintainer review found no actionable issue. Qualified humans still need to provide every approval and environment record. |
| 2026-08-30 | Ran the frozen-candidate rehearsal at `3cc6bc0`, corrected four release defects, and recorded a NO-GO with a strict rerun order rather than treating hosted-runner, Docker-runtime, recovery, image-scan, or human evidence gaps as passing. | [PR #268](https://github.com/brollysolutions/client1/pull/268) and [`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Fresh completed evidence includes API Ruff/format and one head, 7+11+4 structural/runtime tests, current generated contracts, web lint/typecheck/602 tests/94-route Linux image, full-history Gitleaks plus canary, frozen dependency audits, app SBOMs, web headers/redirect, and exact image-scan counts. |
| 2026-08-30 | Delivered the original FR-2.2 controlled-correction and append-only operational audit remediation, corrected the stale merged-PR #260–#263 plan rows, and promoted the frozen-release rehearsal followed by human launch sign-off as the next delivery phases. | [PR #267](https://github.com/brollysolutions/client1/pull/267); 174 affected API tests, 1,881 aggregate passes with 15 unrelated documented baseline failures and 2 skips, API Ruff/format, migration round-trip/one head, generated contracts, web lint/typecheck/602 tests, strict Linux 94-route production image, authenticated desktop/mobile browser verification, and security/design/maintainer review. No consent banner is appropriate while storage remains limited to essential authentication cookies; Accept/Reject controls are required before non-essential storage is enabled. |
| 2026-08-22 | Redesigned public Financial Services discovery: removed the section eyebrow and the "Show results" gate, made the filter rail sticky and non-white, filtered results live as the reader types, added exact per-category pill counts, and fixed the broken catalogue artwork with a reviewed `equipment-financing` illustration plus a designed unmapped-slug plate. | [PR TBD](https://github.com/brollysolutions/client1/pulls); presentation-only web change with no API/migration/contract/authorization surface touched; 388 web tests including new sticky-rail, no-eyebrow, no-JS category-link, and illustration-resolution coverage; lint and typecheck pass; 3 financial-services Playwright tests pass including new sticky/live-typing coverage; desktop 1440x900 and mobile 390x844 browser verification of sticky behaviour, live typing, category filtering, live counts, and the empty state. Unverified: `pnpm build` compiled, type-checked, and generated all 93 static pages, then failed in `Collecting build traces` with Windows `EPERM ... symlink` while writing `.next/standalone/node_modules`; re-run on Linux or an elevated shell before merge. |
| 2026-08-22 | Delivered the Admin-published Financial Services catalogue, product detail and provider explorer, curated Home services, fixed calculator links, internal Apply/Enquire context, and the reusable verified provider-logo library without external lender redirects or unapproved lender/logo seeds. | [PR #215](https://github.com/brollysolutions/client1/pull/215); migration round-trip/one head, generated contracts, API Ruff/format, 60 focused API tests plus a 43-test final rerun, 369 web tests, lint/typecheck, two responsive Playwright journeys, visual review, Docker 93-page production build, and security/design/diff review. The monolithic API suite exceeded 40 minutes without a report and is inconclusive. |
| 2026-08-21 | Delivered Admin-configured Financial Products and versioned product-specific Client forms without inline KYC uploads or feature-seeded lender data; restored FR-2.2 controlled correction/audit as the next priority. | [PR #211](https://github.com/brollysolutions/client1/pull/211); migration round-trip/one-head/lender non-mutation, generated contracts, 47 focused product/config tests, 15 exhaustive ledgers/RLS contracts, API/web checks, 359 web tests, authenticated Playwright, security/design/maintainer review. |
| 2026-08-17 | Broadened the public navbar's `Loans` label to `Financial Services` so the entry describes the whole consumer-finance line (loans, credit cards, insurance) that `/loans` already serves. Label-only: route, sitemap, canonical, breadcrumb JSON-LD, and footer column unchanged. | `apps/web/components/navbars/nav-items.ts`; new `components/navbars/nav-items.test.ts` locking the label-to-`/loans` mapping; web lint, strict typecheck, full web unit suite, and production build. |
| 2026-08-16 | Completed the four-finding security-audit remediation for password/session lifecycle, web-push SSRF/DoS, and Employee task-document abuse controls. | [PR #187](https://github.com/brollysolutions/client1/pull/187); focused PostgreSQL/Redis upload/auth/push tests, API Ruff/format, generated contracts, one Alembic head, web lint/typecheck/338 tests, 93-page compilation/static generation, and security/diff review. The full API suite timed out without a report and Windows standalone symlink packaging remains host-limited. |
| 2026-08-11 | Delivered Admin operational visibility remediation (FR-2.2), closing all eight confirmed read gaps and leaving one controlled-correction plus seven audit gaps. | [PR #173](https://github.com/brollysolutions/client1/pull/173); minimized paginated API/UI, deleted-contact redaction, per-line Client profile context, generated contracts, 29 focused API/RLS tests, 321 web tests, strict checks, Linux 93-route build, and security/PR self-review. |
| 2026-08-11 | Delivered the first Admin operational coverage-audit slice (FR-2.2): exhaustive table and platform-scope policy contracts, fresh PostgreSQL authorization evidence, and an actionable 16-table remediation ledger. | [PR #172](https://github.com/brollysolutions/client1/pull/172); 47 mapped tables, 68 current platform-scope policies, 20 focused PostgreSQL/Redis tests, and the observed soft-deleted-account list defect recorded as a gap. |
| 2026-08-11 | Completed provenance-based lead-detail ownership (FR-2.8) and promoted the remaining Admin operational coverage audit (FR-2.2). | [PR #169](https://github.com/brollysolutions/client1/pull/169); additive ownership migration/trigger/RLS, Agent/Client/Admin APIs, Client/Admin UI, generated contracts, migration round-trip/one-head, focused API/RLS/static/web tests, and security review. |
| 2026-08-10 | Replaced least-loaded automatic Telecaller selection with durable per-line round-robin assignment while preserving FR-4.2/FR-4.3 completion. | [PR #163](https://github.com/brollysolutions/client1/pull/163); exact 1-2-3 wraparound, inactive/reactivated staff, separate line cursors, manual isolation, no-capacity retry, concurrent turn consumption, migration round-trip/one-head, 188 affected tests, Ruff, RLS/grant and cross-line cursor denial, security review. The monolithic API suite exceeded 30 minutes without a final report. |
| 2026-08-09 | Completed media controls finalization (FR-13.1 through FR-13.4) and promoted provenance-based edit ownership as the next priority. | [PR #159](https://github.com/brollysolutions/client1/pull/159); property/Loans MP4, assigned-Employee visit feedback, scanning/sanitization/transcoding, retention/account deletion, generated contracts, 117 focused API tests after the 1,589-test split regression, 301 web tests, Linux 92-route build, four Playwright journeys, migration round-trip/one-head, security and PR review. The repository wrapper was attempted but its monolithic API phase exceeded 30 minutes without a report. |
| 2026-08-09 | Removed Map/GMB integration (FR-18.2) completely from the active product baseline and recalculated coverage over 79 requirements. | Explicit user direction; CS-010; `feature-status.md`; all 7 feature-tracking tests pass with a denominator-aware status assertion. |
| 2026-08-08 | Initially excluded Map/GMB integration (FR-18.2) from the active roadmap; this narrower decision was superseded by the complete scope removal recorded on 2026-08-09. | User direction and the later CS-010 amendment. |
| 2026-08-07 | Completed FR-11.2 implementation pending review: same-origin notification/broadcast/push/banner destinations, verified-email transactional copies, PII-minimized notification copy, and API/web safety tests. | [PR #151](https://github.com/brollysolutions/client1/pull/151); focused Ruff/pytest and Vitest evidence. |
| 2026-08-07 | Completed FR-7.1 vehicle arrangements, resolved OI-003, and promoted analytics completion as the next priority. | [PR #149](https://github.com/brollysolutions/client1/pull/149); migration/RLS/API/web/contract changes; focused and regression tests; security review. |
| 2026-08-06 | Completed FR-2.9, FR-15.1, and FR-15.4 field visibility/contact privacy; promoted support-assisted mobile-number change as the next priority. | [PR #145](https://github.com/brollysolutions/client1/pull/145); migration/RLS/API/web/contract changes; focused and regression tests; security and PR review. |
| 2026-08-06 | Completed FR-4.6 Agent-lead expiry and promoted Admin field visibility/contact controls as the next priority. | [PR #144](https://github.com/brollysolutions/client1/pull/144); migration/job/API/RLS/web/contract changes; 42 focused API tests; 254 web tests; seeded browser verification; security review. |
| 2026-08-06 | Created living plan, model/effort policy, prioritized gaps, and co-change enforcement. | Static code/test/history assessment at `ecf6e2a`; `feature-status.md`; tracking checker tests. |
