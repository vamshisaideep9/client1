# Feature implementation status

**DASH-03 · Dashboard filter dates · in review** (2026-12-19). The shared parser now rejects dates that roll into another month and year zero. A February 28 earning stays visible when the link contains an impossible February 31 start date. The in-memory regression probe failed 9 of 22 cases before the change and passed all 22 afterward. Four synthetic shared-link checks and 32 dashboard filter tests passed in Edge. Web typecheck and 1,709 unit tests passed. Lint reported three existing warnings. The isolated Next.js build generated 128 pages and exited successfully. Public data used fallbacks. A Windows symlink warning left standalone packaging unverified. Live API flows and full CI were not run locally. [Upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fdashboard-filter-dates) and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fdashboard-filter-dates). Next, check hosted CI and standalone packaging.

**DASH-02 · Shared-device comparisons · in review** (2026-12-19). Reproduced both lists carrying over between accounts. The browser now uses the session subject to identify the owner of local comparisons. API permissions are unchanged. An in-memory Playwright check with synthetic accounts passed 16 assertions, including registration, refresh, account changes, logout and two tabs. Web lint passed with three existing warnings. Typecheck, 1,709 unit tests, the isolated Next.js build and 32 mocked Edge filter tests passed. Public API fetches fell back during the build. Live sessions, standalone packaging and full CI remain unverified locally. A separate check found that `from=2026-02-31` filters out a February 28 earning instead of falling back to the default. Next, validate calendar days in shared filter URLs. [Upstream](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fdashboard-compare-privacy) and [mirror](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fdashboard-compare-privacy).

**DASH-01 · Account Manager payroll opt-in · in review** (2026-12-18). The shared staff editor now requires a separate payroll selection for each new department. The activation preview and request agree, and reopening the editor preserves saved actions. No existing grants were revoked. Web lint passed with three existing loan form warnings. Typecheck and all 1,709 unit tests passed. Six mocked Chromium cases and four local phone-width creation probes passed. Five PostgreSQL-backed API tests passed at the single head `f242a2b3c4ea`, including payroll and cross-line denials. The isolated web build generated 128 pages and exited 0 with a Windows symlink warning. Standalone packaging, the full repository gate and live end-to-end checks remain unverified locally. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fpayroll-grant-opt-in) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fpayroll-grant-opt-in). Next, check shared-device comparison privacy and dashboard filters.

**RQ-01 · Client access during Agent approval · in review** (2026-12-18). The two same-line upgrades retained the account ID and invalidated Client sessions. Both cross-line and both dual-line cases preserved Client login and left approval pending. A second OTP-verified application created a separate Agent login and the original Client could still read both journeys unchanged. The five affected API test files passed on PostgreSQL and Redis, with 93 passing before additional assertions and cases, then 68 passing in the two updated files (97 distinct tests). OTP delivery and upload storage were simulated. API lint, formatting and the OpenAPI comparison passed. Alembic reported one head, `f242a2b3c4ea`. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fagent-approval-client-access) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fagent-approval-client-access). Next, check hosted CI and continue the dashboard audit. Existing mixed-role accounts were left unchanged.

**Agent lead history: round 6 for the introducing Agent — in review** (2026-12-18). Stacked on the hosted CI repair (upstream #482, mirror #180). User decision of 2026-12-18: Agents keep seeing the requested and sanctioned amounts, call outcomes and call notes of their own leads, and also get round 6; this replaces the S10b "label only" rule for Agents. The Agent lead list and detail now carry the progress review flag (`needs_review`, a negative call after disbursal, closure or conversion) as a "Needs review" marker. The Leads list gains a Progress filter, with Needs review, under More filters, kept in the URL as `?progress=`. The lead history shows both the requested and the sanctioned amount next to the S13 final amount, which no longer replaces them. Each loan application lists its S11 disbursements: type (New loan, Balance transfer, or Balance transfer and fresh funds), product, bank, disbursal date, balance-transfer and direct amounts, and each cheque's status, with a returned cheque in red. It also notes "Final loan amount awaiting confirmation" while that is pending. The calls list already labels "Not connected" and "Number does not exist". Existing Agent rules are unchanged. New amounts and the pending flag follow the deal amount rule (null when hidden, with `deal_amount` in `hidden_fields`); type, bank, date and cheque statuses are not amounts and always show; notes stay under `call_notes`. The S11 intake (income, employment, credit history, running loans, the applicant's personal details), the disbursement rate and tenure, documents and KYC never reach an Agent. Additive migration `f242a2b3c4ea` patches the confined SECURITY DEFINER `agent_lead_history` in place from `pg_get_functiondef` (the `d9f1b3c5e7a2` pattern). It adds `final_amount_pending` and a key-by-key projection of `loan_application_details.disbursements` to each application the function already returns. The ownership checks are unchanged (an Agent context, only the introducing Agent's profile and account, the request's line), and `loan_application_details` gets no new policy or grant. Contract regenerated. Checks: on a fresh database, upgrade from f241 to head, downgrade and upgrade again left one head. The function definition after downgrade matched the original byte for byte, and SECURITY DEFINER, owner, search_path and grants were unchanged (`api_user` EXECUTE, no PUBLIC). Ruff and format passed. 13 affected API files passed in the container (485 tests), including new tests for visibility, each Admin rule switching the new items off, another Agent's 404, the confined function refusing other contexts, and intake keys absent. Web lint (0 errors, 3 earlier warnings), typecheck and all 1,709 unit tests passed. In mocked Chromium, the new `agent-lead-round6-history.spec.ts` passed at 1440 and 390 px (6 of 6), along with `referral-lead-details` (8; the S13 Agent assertion now expects both amounts), `agent-money-history` (6) and `lead-eligibility` (4). The release gate and the full API suite run in hosted CI. Next: collect the hosted CI result for this stack, then deploy to dev when the user asks.

**Hosted CI repair: public browser gate, Agent eligibility spec and unzipper — in review** (2026-12-18). Builds on `main` 47b6007b, after round 6 S14 (#481) merged, to make the mirror's hosted CI pass again. Home page duplicate ids: the root `ThemeProvider` forced the public theme from a `useSyncExternalStore` value whose server snapshot was `undefined`, so the theme context changed straight after hydration. React 19.2 holds the streamed `loading.tsx` boundary for up to about 300 ms before revealing it. If hydration finished inside that window, React dropped the streamed server HTML and rendered the page again, leaving two copies of every id until the reveal (the `#loans-heading` strict-mode failure). Public and auth pages now stay on next-themes' `system` default without forcing it; the dashboard scope is unchanged. EMI network idle: `fetchPublicMedia` left a non-OK response body unread, so that request never finished; it now cancels the body before rejecting. Two specs were stale and were updated to match current behaviour: loan heroes offer only "Enquire now" since c2b9fb24, so the catalogue spec uses the provider card's "Apply with this option"; and Agent Eligibility moved into More filters, under Lead history, in 207f44d7. Dependency audit: `exceljs>unzipper` is overridden from 0.10.14 to 0.12.5 for GHSA-2756-j7rr-9464, after a supply-chain review (same maintainer, the diff contains only the path-check fix, no install scripts). unzipper 0.12 requires the uninstalled `@aws-sdk/client-s3` in an S3 helper, so `next.config.ts` resolves `exceljs` to its own browser bundle for Turbopack and webpack; ExcelJS only runs in the browser here. `pnpm audit --prod --audit-level high` exits 0. Six moderate advisories remain, for next 15.5.28, glob via archiver and semver; they were reported but not fixed. Passed: web lint (0 errors, 3 earlier warnings), typecheck, and all 1,702 unit tests, including new theme provider and media fetch tests. Mocked Chromium against `pnpm dev` passed for lead-eligibility (4), agent-lead-intake (12, including in-browser Excel parsing), the brand Excel/CSV exports (4) and the brand public pages (7, with `/` passing on a warm rerun). Under `pnpm dev`, the bulk upload page had returned 500 because of unzipper 0.12.5 before the alias was added. `pnpm build` passed in a clean node:22-alpine container from the tracked files (webpack compile, lint and types, 128 of 128 pages, exit 0). Failed: the brand dashboard tests (6) also fail on `main`, because the sidebar logo has been decorative (`alt=""`) since 8082067c; that spec is not part of CI. Not run locally: the release browser gate and the API suite; the hosted mirror CI is the evidence for those. Next: the Agent lead history round 6 slice, stacked on this PR.

**Round 6 S14 — in review** (2026-12-17). S14 is the last slice of round 6 and builds on upstream #480 and mirror #178. In the attendance request, salary advance, team banner, Client loan application, staff account, team, profile, contact, payout and payment destination forms, a validation error now shows under the input it belongs to. Focus moves to the first one, editing that input clears it, and typed values stay. A form message or toast remains for a lost connection, a server fault, a refused permission, a conflict about the whole record, and any API message whose field the form does not show. The API returns a located 422 for rules that belong to one input. Three answers changed from 409 to 422: a manager who already has a team, a member who is already in a team, and a comp-off date that already has work or leave. Which requests are accepted, who may send them and the generated contract are unchanged. Wrong passwords and taken phone numbers or emails are still not tied to a field by the API. Also fixed: the new banner form's Title input shared an id with its panel heading, so its label and focus went to the heading. No migration; the head stays f241a2b3c4e9. Checks: Ruff and format passed with one Alembic head. All 773 tests in the 59 affected API files ran: 771 passed on the first run. Two attendance tests failed in that split run's file order and passed in the normal order on a fresh database. Web lint (0 errors, 3 earlier warnings), typecheck and all 1,694 unit tests passed. In mocked Chromium, all 8 new field-error tests passed at 390 px, and so did the neighbouring attendance, team, banner, staff account, loan, profile, contact, payroll and Agent specs. Five existing specs were updated. Three tests (registration profile, contact change at 1440 px and staff specialty) timed out once on the loaded machine and passed when rerun. The production build compiled, type-checked and generated all 128 pages, then failed while packaging because this Windows host refuses symlinks, so packaging is unverified. The first hosted run of the full API suite (mirror #179, commit 50cd36ed) gave 3,794 passed and 1 failed: a new test in `test_field_errors.py` read the date when it was loaded, and the run crossed midnight IST. The test now reads the current day when it runs, and that file passes (15 tests). That run stopped before the production-build browser gate. Not run locally: the full API suite to the end, the aggregate CI gate, and live browser flows, including the 2 live tests in `personalization.spec.ts`, which need a running API. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fround6-14-field-errors) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fround6-14-field-errors). Next: merge the stack in order (#477, #478, #479, #480, then this slice), then check the round 5 job hierarchy and multiple loan applications on dev.

**Round 6 S13 — in review** (2026-12-17). S13 builds on upstream #479 and mirror #177. A Client's referral Details dialog now loads `GET /api/v1/referrals/{id}`: the referred person's name and masked mobile, lead reference, product, derived progress, loan status with dates, the final loan amount once the loan is closed and confirmed, and the dated bonus steps. The Agent lead history adds the same final amount on the closed loan it belongs to, hidden by the Admin's existing deal amount rule. Attribution: a converted referral shows exactly the record it converted on and that record's lead; a pending one shows the lead recorded at sign-up, and its loan only while the lead has exactly one application. Every record must belong to the referred account on one business line. Anything ambiguous, voided or deleted shows no lead or loan. The referral list response is unchanged. No migration; the head stays f241a2b3c4e9. Checks: Ruff and format passed with one Alembic head. The 70 API test files that touch referrals, Agents, leads, loans or references ran on a fresh database at head: 1,445 passed, including the 15 added or new tests. Contract regeneration succeeded. Web lint (0 errors, 3 earlier warnings), typecheck and all 1,675 unit tests passed. All 8 new mocked Chromium tests passed at 1440 and 390 px. In the neighbouring specs 9 passed and 1 failed: `lead-eligibility.spec.ts` still looks for the Agent Eligibility filter outside More filters, where 207f44d7 moved it; S13 changes neither file. `pnpm build` compiled and generated all 128 pages, then failed copying standalone symlinks under Windows (EPERM). The full API suite, aggregate CI gate and live browser flows were not run locally. Mirror #177 already fails `verify` (2 public-page browser tests) and `dependency-audit`. Open decision: the Agent history has shown requested and sanctioned amounts, call outcomes and Admin-controlled call notes since CS-022. That is wider than the round 6 rule for referrers and was left unchanged. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-13-referral-lead-details) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-13-referral-lead-details). Next is S14 field errors.

**Round 6 S12 — in review** (2026-12-17). S12 builds on upstream #478 and mirror #176. The assigned Telecaller can enter and correct information on open applications. Managers and Admins see a read-only intake, with Admin reads scoped to the selected reference. Staff can review individual payments, correct returned cheques and confirm the exact total at closure. Commission hints identify the final basis. Web lint, typecheck and all 1,662 unit tests passed. All 11 mocked Chromium telecaller workspace tests passed, including mobile errors, credit-card totals, payment review, returned cheques and confirmation. pnpm build failed copying standalone symlinks under Windows (EPERM). Full repository CI and live browser flows were not run locally. Earlier mirror checks show dependency audit and verify failures pending investigation. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-12-telecaller-loan-info-web) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-12-telecaller-loan-info-web). Next is S13 referral and Agent loan visibility.

**Round 6 S11 — in review** (2026-12-17). S11 builds on upstream #477 and mirror #175. Assigned Telecallers record applicant, employment and debt details while both lead and loan are open. Only the assigned Telecaller edits intake. The current Team Manager and permitted Admins have read access. The broad Admin list omits intake. The existing progression command records individual transfers and direct payments, holds new commission eligibility and fixed referral accrual until closure, and requires deposited replacements and an exact confirmed total. Legacy commission suggestions retain sanctioned and requested fallbacks. Existing commission amounts are untouched. Ruff and format passed with one head f241a2b3c4e9. Fresh PostgreSQL upgrade, downgrade and upgrade passed. The 284-test affected API run passed and 67 tests passed after further tightening Admin reads, including denial, pending commission and deletion checks. Contract regeneration and web typecheck passed. The full API suite, aggregate CI gate and browser checks were not run for this server slice. S10b has a Windows standalone symlink build failure and a mirror dependency audit failure on unzipper. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-11-telecaller-loan-info-api) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-11-telecaller-loan-info-api). Next is the S12 dashboard, which must ship with the API before enabling this workflow.

**Round 6 S10B ? in review** (2026-12-17). Lead progress reflects loan stages, handovers and the last decisive call. Telecallers can log Not connected or Number does not exist. Negative calls prevent conversion until a positive call. Closing still requires all work to be finished. After disbursal or closure, a negative call flags the lead for a Team Manager or Admin. Clients and Agents get only the label on their own records. Fixed focus return on the Telecaller deal dialog. Ruff, formatting, the single f240a2b3c4e8 migration upgrade, downgrade and upgrade, 439 affected API tests and a 216-test rerun after the wording fix passed. Contract regeneration was clean. Web lint, typecheck, 1,659 unit tests and 23 mocked Chromium journeys passed. Windows pnpm build generated 128 pages then failed with EPERM creating standalone symlinks. The full API suite, live browser suite and aggregate CI gate were not run locally. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fround6-10b-lead-progress-call-outcomes) and [Mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fround6-10b-lead-progress-call-outcomes). Next is S11, the loan information API.


**Payout mock-settlement guard (2026-12-16).** Ready for review, not yet merged: upstream [#475](https://github.com/brollysolutions/client1/pull/475), mirror [vamshisaideep9/client1#173](https://github.com/vamshisaideep9/client1/pull/173). This closes the gap left open by the RazorpayX sandbox work: without gateway keys, production approved a UPI or bank payout and the mock producer marked it paid, with a ledger row, while no money moved. Mock settlement now runs only with `ENV=development` (`payments.mock_settlement_allowed`, the rule payment runs already used and now share). Without keys and with any other `ENV`, approving a UPI or bank payout returns a 422, "UPI and bank payouts can't be sent: the payout gateway is not configured.", before anything changes. The payout stays awaiting approval with no checker, approval audit entry or ledger row, and can still be rejected. Commission, referral, cashback and contest prize payouts all go through this approval. A Main Admin's payout is approved as it is created, so a UPI or bank one is now refused before anything is saved, and a commission claim rolls back. If an approved UPI or bank payout still reaches initiation without keys outside development, it moves straight from Approved to Failed ("Not sent: the payout gateway is not configured."), its earning is released once, and it is never left Initiated or marked paid. Cheques, test and live keys, development mock mode, webhooks, the reconcile and drift sweeps and payment runs are unchanged. The status is 422, as for a missing payout cap, because the web client hides 5xx details and the create dialogs read a 409 as a duplicate; no web change was needed. `docs/payments-go-live.md` now describes the guard instead of warning operators not to approve. Evidence (2026-12-16, a `python:3.13` container on PostgreSQL 18 and Redis 8, single head `f238a2b3c4e6`): `ruff check` and `ruff format --check` exit 0. The six payout files (payment environment, payouts API, Admin hierarchy, commission payouts, contest awards, live payouts) gave 165 passed, 0 skipped, exit 0. After the status changed from 409 to 422, the payment environment file and the 13 new or pinned database tests gave 47 passed, exit 0. Mutation check: with the three guard call sites disabled, 8 of the new database tests fail, reproducing the bug as a production approval to `paid` with a `pout_mock_…` id. With only the backstop left in place, the 6 refusal tests still fail and every payout lands Failed instead of paid. The run-release matrix passes on the original `payment_runs.py`. The exported OpenAPI is byte-identical to `packages/contracts`. All 41 API test files that touch payouts, payment runs, payroll, account deletion, RLS, route authorization and the seeders gave 583 passed, 0 failed, exit 0. The full local suite was stopped at 96 passed, 0 failed, because the shared Docker VM was too slow. CI on the mirror PR at 6b4189a8 passed the `Verify` step: the full API suite (3546 passed) and web Vitest (1627 passed across 210 files). Its production-build browser gate failed 3 web e2e specs. The catalogue-cards and EMI-calculator specs fail the same way on #172's run. The `#loans-heading` spec passes there, and the web code is byte-identical (this change touches no web file), so that failure is flaky.

**Feedback round 6 (2026-12-15) — S1–S9 merged upstream on 2026-12-16 (#464–#474); S10 in review.** S10: in loan application forms the date of birth is now optional, work experience is asked in years and months side by side, and business forms ask for the "Type of Ownership". A database migration publishes a new form version of each loan product that needs it, as an Admin save would; applications already sent keep their own form. A date of birth that is given must still mean an age of 18 to 100. "Total Work Experience (Months)" (0 to 11) sits beside the years on Personal Loan, the only loan form with work experience, and is required like the years. Business Loan, OD and DOD, Equipment Financing and Real Estate Project Finance now label the business constitution field "Type of Ownership", and stored answers read as before. Card and insurance forms, and co-applicant and representative dates of birth, are unchanged. Each change is in the audit log as platform automation. When the server refuses a loan application or enquiry, each problem now shows under its field and the first one is focused. The Client, Admin and Telecaller application views read "5 years 6 months", and older applications "5 years". Admins can set a minimum and maximum on whole-number fields and put a field beside the one before it. On a fresh PostgreSQL database at the single Alembic head (`f239a2b3c4e7`), 19 affected API files give 321 passed, and the contract, catalogue and client files 71 more; the migration upgrades, downgrades and upgrades cleanly, and refuses to downgrade once applications use the new versions. Ruff, the migration RLS check and contract regeneration (no drift) pass. Web lint, typecheck and 1,645 unit tests pass. In Chromium, the 4 new journeys pass at 1440 and 360 px, with the related Admin product, loan-per-type and record reference specs. The Windows production build, the full API suite and live-API browser specs were not run. [Upstream #476](https://github.com/brollysolutions/client1/pull/476) and [mirror #174](https://github.com/vamshisaideep9/client1/pull/174). Next priority: S10b, lead progress call outcomes. S9: the field-work chain now has its screens. On My team → Field tasks, the Telecaller's Team Manager approves a request or rejects it with a reason, written in a dialog that checks it under the field. An Officers' Team Manager sees when the request will be assigned automatically and picks an officer from their team, specialists and the least busy first. The Telecaller sees each request's status and any rejection reason on the lead. Everyone in the chain, the officer included, sees the same timeline of who requested, approved or rejected, assigned (or "assigned automatically") and completed it, and when. A notification opens the request it is about. Buttons follow what the server allows; the server still decides. The slice also fixes the dev bulk seeder, which since S8 wrote the new statuses in a shape the database refuses. [Upstream #474](https://github.com/brollysolutions/client1/pull/474) and [mirror #172](https://github.com/vamshisaideep9/client1/pull/172). S8: a Telecaller's field-work request now goes through the hierarchy the client described. The Telecaller's Team Manager approves it or rejects it with a reason. An Officers' Team Manager then picks an officer from their own team, and the officer works it as before. When the officer completes it, the Telecaller, both Team Managers and the officer all see the result with a timeline of who requested, approved or rejected, assigned (or "assigned automatically") and completed it, and when. Each is notified at their step. Notifications and emails never carry the client's details, the notes or the rejection reason. A Telecaller with no Team Manager skips approval. If no Officers' Team Manager can take the request, or none assigns within 24 hours of approval, the scheduler assigns it by the existing round-robin; when no officer is free it keeps waiting and a manager can still pick one. If the Telecaller's Team Manager leaves while a request waits, the scheduler skips approval. A second decision, or assigning before approval, is refused with the reason. An officer outside the manager's team, or a reason under 3 characters or with a phone number or email, is refused under the field. Every step is audited. The database lets each Team Manager read only the requests in their own chain; unrelated managers, Telecallers and officers see nothing. Existing tasks keep their statuses. This slice is the API. The queues, reason dialog and timeline screens are S9; the web only gained labels for the new notification types, audit actions and statuses. On a fresh PostgreSQL database at the single Alembic head (`f238a2b3c4e6`), the 14 new chain tests pass, and the 32 affected task, Telecaller, Employee, team, lead, notification, RLS, contract, route and scheduler files give 406 passed and 0 failed. The migration refuses to downgrade while new-status requests exist, and otherwise downgrades and upgrades cleanly. The migration RLS check and Ruff pass, and regenerating the contracts left no drift. Web lint, typecheck and 1,613 unit tests pass. The full API suite, the Windows production build and browser specs were not run. Deploying needs the double API and scheduler restart that enum migrations need. [Upstream review](https://github.com/brollysolutions/client1/pull/473) and [mirror review](https://github.com/vamshisaideep9/client1/pull/171). Next priority: S9, the field-work chain screens. S7: Team Managers can now run self-funded contests for their own teams, with prizes they give themselves, such as a team lunch. In the contest form, a Team Manager chooses "Self funded by me". A Sub Admin who may also create company contests chooses between "Company funded" and "Self funded by me". Self funded hides every cash prize, budget and estimated-value input, asks for the item each member wins, and offers only the Team Manager's own teams. The server checks every chosen team against its live records and refuses anyone else's team. Each self-funded contest still needs a platform Admin who is not its creator to approve it. The Admin sees "Self-funded by <Team Manager>" in the approval queue and cannot change who funds it or its teams. The same badge appears in contest lists, details, participant pages and the My team panel, and the rules say the company pays nothing. A self-funded contest never reaches payroll, a payslip, a payment run, Payouts, an earnings statement or a payout link. Each of those paths filters it out at its source query, and the database refuses any money on its results. Other Sub Admins and other teams cannot see it. Company contests are unchanged. On fresh PostgreSQL databases at the single Alembic head (`f237a2b3c4e5`), the 9 new self-funded contest tests pass. Across 29 contest, payment-run, payroll, earnings, isolation and contract files, 223 tests pass and 1 fails. That failure is a Team Manager API test that runs into the limit of three Additional Admins once earlier files have seeded Admins. It passes alone and fails the same way on the S6 base. The migration downgrades and upgrades cleanly. Ruff passes, and regenerating the contracts left no drift. Web lint and typecheck pass, as do 1,613 unit tests. In Chromium, 7/7 contest admin and 5/5 participant journeys pass (4 new), and dialog-persistence passes 3/4. The failing case expects a toast that round 5 replaced with an error under the Title field. The Windows production build and the full API suite were not run. [Upstream review](https://github.com/brollysolutions/client1/pull/472) and [mirror review](https://github.com/vamshisaideep9/client1/pull/170). Next priority: S8, the field-work approval chain API. S6: when an Admin reviews a salary payment run, each employee now shows their employee ID, department, product and role beside gross and net salary. On a computer this is a table with the columns Name, Employee ID, Department, Product, Role, Gross, Net Salary and Status; on a phone each employee is a labelled card. A search finds a name or employee ID, and Department, Product and Role filters narrow the list ("Clear filters" resets them). A dual-line employee counts in both departments, as on All staff. The run header keeps the whole run's total, now labelled "Net Salary total for the whole run". The line above the table totals only the employees shown, or only the selected ones while choosing, and says so. While eligible payments load, the page says so; a failed load shows the error with "Try again"; and filters that match nobody offer "Show all employees". Department and product are saved with each salary item when it is saved, like role and team. Items saved earlier read them from the current staff profile. Other payment runs are unchanged, and who can open a run is unchanged. There is no salary run export, so none changed. By the user's decision, the Admin staff overview's payroll sections (statutory details, salary structure, masked payment destination, advances and payslips) now also need payroll access. An Additional Admin needs, for the person's department, the same power the matching payroll page needs; otherwise the section says "You don't have payroll access." in place of the details. Unrestricted Admins are unaffected, and the audit entry still names only the sections shown. On a fresh PostgreSQL database at the single Alembic head, 49 isolation, contract and hierarchy API tests and 110 payroll, payment-run, pay-document, earnings and staff overview API tests pass. Ruff passes, and regenerating the contracts left no drift. Web lint and typecheck pass, as do 1,602 unit tests. In Chromium, the 7 staff overview journeys pass, as do 22 of 23 payment and payroll journeys. The failure, "a staff member requests an advance with a live deduction preview", is in a spec and component this slice does not touch. The contract gains four additive fields, and there is no migration. The Windows production build and the full API suite were not run. [Upstream review](https://github.com/brollysolutions/client1/pull/471) and [mirror review](https://github.com/vamshisaideep9/client1/pull/169). Next priority: S7, self-created contests. S5: an Admin can now see everything about one staff member on one read-only page. "View details" opens it from the account dialog in Users & staff and from each row of the Teams page's All staff tab. The page covers the profile and contacts, team and manager, reporting line, statutory details, current salary structure and bank or UPI destination, this month's attendance, leave balances, salary advances, the latest payslips (each opens its payment run) and open leads or tasks. PAN, Aadhaar and bank account stay masked, and no documents are shown. Each opening is recorded in the audit log, naming who looked at whom but no values. An Additional Admin needs the new "Admin / Staff Overview" power, sees only staff in the departments it grants, and does not see their mobile or email. Anyone else gets "not part of your access", and an unknown or out-of-scope person gets "Staff member not found". The Teams page now also limits an Additional Admin to the teams of their departments in the app, as the database already did. On a fresh PostgreSQL database at the single Alembic head, 97 attendance, 201 staff, team and isolation, and 115 payroll API tests pass. Web lint and typecheck pass, as do 1,588 unit tests and 6/6 new browser tests at 1440 and 390 px. One additive migration (`f236a2b3c4e4`, the audit label). The Windows production build and the full API suite were not run. [Upstream review](https://github.com/brollysolutions/client1/pull/470) and [mirror review](https://github.com/vamshisaideep9/client1/pull/168). Next priority: S6, salary run identity. S4: in Attendance, the team-wise filter (and the Requests tab's Team filter) now reads "Team name · Manager name". On the Teams page, each member and manager shows their department and product, for example "Loans · Home Loan", and each member shows how many open leads (or, for Officers, open tasks) they hold. A new All staff tab lists every staff member with search and filters for product, department, role, team manager and status. The filters run on the server across every page; the tab is a table on a computer and cards on a phone. As decided, leads stay with an employee who changes team: removing someone says "2 open leads stay with them.", adding someone says how many come with them, and a test proves the old manager loses sight of those leads and the new manager gains it. On a fresh PostgreSQL database at the single Alembic head, two API runs passed: 103 tests (staff teams, team manager, the new staff directory, staff metadata, product dashboards, specialty routing and team payroll), then 49 isolation and ledger tests. Ruff passed, and regenerating the contracts left no drift. Web lint and typecheck passed, as did 1,567 unit tests. In Chromium, 19 Teams and attendance journeys passed, including the 4 new All staff ones, plus 30 other journeys that use the staff list. The Windows production build and the full API suite were not run. [Upstream review](https://github.com/brollysolutions/client1/pull/469) and [mirror review](https://github.com/vamshisaideep9/client1/pull/167). Next priority: S5, the Admin employee overview. S3: in the attendance policy, an Admin can now set how many late logins are free each month, then what the next late login, the one after and every later one cost (none, ¼, ½ or 1 day). A sentence previews the rule as it is set, and problems show under the field. The change becomes a new policy version starting tomorrow at the earliest, so days already worked and closed months keep their old rule. Late logins are still counted from the 1st of the month, and payroll pays by the rule in force on each late day. The payslip's attendance calculation states the month's rule. Staff now have an "Attendance policies & rules" panel on their Attendance page. It shows the late-login rule and, when opened, the punch times, sessions, leave allowances and rules, comp-off, work on a holiday ahead and how requests are approved. On PostgreSQL, 78 attendance, 19 new late-rule, 61 payroll and 38 isolation-ledger API tests pass; on the web, 1,553 unit tests pass and 21 attendance, payroll and payslip browser tests pass. One additive migration (`f235a2b3c4e3`); the contract gains the rule. [Upstream review](https://github.com/brollysolutions/client1/pull/467) and [mirror review](https://github.com/vamshisaideep9/client1/pull/165). Next priority: S4, team names with their manager and the All staff view. S2: staff can now ask to work on a holiday or weekly off ahead of the day, from a new "Work on holiday" button in "Leave and regularizations" or by choosing the day in the calendar. The date field says straight away if the date is a working day or already approved. An approved day ahead still shows H or SUN, with "WOH approved" beside it, and becomes WOH once the person logs in and out that day. A comp-off still needs a full shift. Approval still takes a recommendation and a different Admin's decision. While such an approval stands, Admins cannot remove that holiday or stop the yearly holiday; they are told which dates and asked to cancel those approvals first. 78 attendance and 61 payroll API tests pass against PostgreSQL, along with 1,539 web unit tests and 7/7 `attendance-staff` browser tests. No migration and no contract change. [Upstream review](https://github.com/brollysolutions/client1/pull/466) and [mirror review](https://github.com/vamshisaideep9/client1/pull/164). Next priority: S3, the late-login LOP rule and the staff policy panel. S1b: the API's table classification check failed on upstream `main` because round 5's team banner tables were missing from it. Team banners are now recorded as shown on both lines when they have no department, else on their one department, and their uploads follow the banner that uses them. The four classification, Admin coverage and policy-ledger test files pass against PostgreSQL (33 tests). Nothing users see changes. [Upstream review](https://github.com/brollysolutions/client1/pull/465) and [mirror review](https://github.com/vamshisaideep9/client1/pull/163). S1: Login and Logout on the Attendance page and the Home "Attendance today" card are no longer greyed out before 9:15 am or after 6:45 pm IST. Pressing one outside those times sends nothing and shows "Timeout — attendance login opens at 9:15 am and logout closes at 6:45 pm IST." under the button. The window note and the missed-logout hint (request an Attendance Regularization) stay, and the notice clears once the window opens. The server keeps the same window. Its refusal now says "Timeout: attendance login opens at 9:15 am and logout closes at 6:45 pm IST.", so an out-of-date page shows the same words. Web lint and typecheck pass, and 1,532 unit tests pass (11 new). The six attendance API files pass against PostgreSQL (71 tests), and 6/6 `attendance-staff` browser tests pass against `next dev`. No migration, no contract change, and no change to the requirement ledger or completion percentage. [Upstream review](https://github.com/brollysolutions/client1/pull/464) and [mirror review](https://github.com/vamshisaideep9/client1/pull/162). Next priority: S2, work on a future holiday or weekly off.

**RazorpayX sandbox payouts and the go-live checklist.** Ready for review, not yet merged. Commission, referral, cashback, contest prize and salary payouts can now run on RazorpayX test keys on dev.dhanadhara.com, and production needs only four values swapped at go-live. Without keys nothing changes: payouts settle in mock mode. With test or live keys, the reconcile sweep (every 15 minutes) and the daily drift audit no longer ask RazorpayX about mock (`pout_mock_…`) or training (`pout_training_…`) transfers. Before, they sent those ids to RazorpayX, logged the error each time and left the records unchanged. Real RazorpayX ids still reconcile, including ids that only look like a synthetic prefix. Payment runs approved in mock mode, including seeded training runs, are never dispatched with test keys. The dev droplet README explains sandbox mode: the values go in `apps/api/.env.local`, the webhook URL is `/api/v1/payouts/webhook/razorpay`, and the seeders must run first. `docs/payments-go-live.md` splits production into settings made in advance and a go-live day swap of four values, with rollback by blanking the keys. No compose change was needed.

Before the fix, a characterization test reproduced the error-and-skip behaviour for 400 and 404 answers. With the new filters removed, six of the new tests fail; without LIKE escaping, the two reconcile tests fail. After the fix, all 58 targeted tests in the live-payout, payment-environment and webhook modules passed in a PostgreSQL 18 and Redis container run. Ruff check and format passed, and Alembic reports one head (`f225a2b3c4d9`). In the seeder and payout API run, 81 passed and 3 failed. All three failures hit a `sub_admin_supervision_pkey` duplicate while the demo roster is inserted, and the same three fail identically on upstream `main`. Still open: Caddy's allowlist blocks RazorpayX webhooks on dev, so sandbox payouts settle through the reconcile sweep until a path exemption is approved. Production without keys still mock-settles approved standalone online payouts; this predates the change and the go-live doc covers it as an operating rule. The sandbox smoke on dev is pending the user's test keys. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Frazorpay-sandbox-go-live) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Frazorpay-sandbox-go-live).

**Feedback round 5 (2026-12-11) — all 13 slices in review.** A staff member's own attendance (`/dashboard/attendance`) now opens on the current IST month instead of last month. Reviewer, month-close, payroll and analytics views keep their defaults. Web lint, typecheck and 1,378 unit tests pass, plus 6/6 `attendance-staff` browser tests. Contest create and edit now report every rule failure in one 422, each at its request field (dates and times, winners, prizes, budget cap, case and activity targets, unknown banks or loan products, a start that has passed). The form shows each error under its input with focus on the first, and the toast carries only messages without an input. All 74 contest API tests pass against PostgreSQL. Web lint, typecheck and 1,383 unit tests pass, plus 4/4 `contests-admin` browser tests. No contract drift. The My Profile job hierarchy now shows every active level from the Main Admin down to the staff member with names, roles and staff IDs, plus the teams, members and assigned Agents that report to them; Admins see the same as "Your position" on Users & staff, and supervised Sub Admins appear only for the Main Admin or Admins with roster viewing. The new `GET /finance/me/hierarchy` passed 2 new and 23 related PostgreSQL API tests, 1,386 web unit tests and 5/5 browser tests across `my-staff-profile` and `admin-supervision`. No requirement-ledger or completion-percentage change. Attendance corrections are now one Attendance Regularization request: a Missed/wrong punch takes a date and a reason, never times, and two-stage approval marks a scheduled working day present while its recorded login and logout stay unchanged and a late login still needs a late waiver; the other types (late waiver, early exit, on duty, work on holiday, comp-off) sit under the same button, and earlier correction rows can still be decided and undone. Migration `f226a2b3c4da` passed 3 new or updated PostgreSQL API tests (176 of 179 across 20 attendance, payroll and walkthrough files; the 3 failures also fail on the S3 base), 1,389 web unit tests and 12/12 attendance browser tests. A Client can now apply for a different loan product while another application is still processing: one active application per loan type, and a disbursed, closed or rejected loan frees its type. Applying again for the same product shows that application's reference, status and a link instead of the form (the API answers 409 naming the product, before any lead change), and Loan media asks which open application new files belong to. Migration `f227a2b3c4db` passed 13 new or rewritten PostgreSQL API tests and 376 of 376 across 22 loan, lead, referral, commission and document files, a clean downgrade and upgrade round-trip, 1,400 web unit tests and 6/6 browser tests; no contract drift. Every notification about a lead now opens that lead's page, and a task notification opens the task, even when the lead was released, moved or expired; the page then says "This lead is no longer assigned to you." for both a refusal and a missing record, so it never reveals whether the lead exists. A manager's status edit or note now arrives as "Lead updated" instead of a new assignment, so it no longer raises the "new lead assigned" toast. Migration `f228a2b3c4dc` passed 179 PostgreSQL API tests across 17 notification, assignment, team-manager and expiry files, 1,418 web unit tests and 13/13 browser tests; the contract gained the `lead_updated` notification type. A closed lead is now final for everyone: Telecallers, Team Managers and Admins see it read-only and the API answers 409 to any status change, call, task, deal, progress update, note or detail edit, with a database trigger as a backstop. A lead whose latest call was Not interested stays open for follow-up (Close and Convert are disabled with that reason), a converted lead offers only Close, and closing waits until every open loan application and property deal on the lead is finished, naming each reference. Migration `f229a2b3c4dd` passed 14 new PostgreSQL API tests and 607 of 608 across 40 lead, team-manager, deal, loan and RLS files (the one failure also fails on the S6 base), 1,423 web unit tests and 23/23 browser tests; the contract gained the lead `lifecycle` choices. A Team Manager's lead details on My team → Work now show everything the Telecaller sees, read-only: each loan application with its reference, status, bank, terms and full transaction history, card and insurance requests, property enquiries, site visits, property deals and field tasks, with fields the Admin hides from Telecallers hidden here too. Call status lists every call the team logged on the lead, newest first, with the application or request it was about and who called. Tasks and transactions follow the lead: when it moves to another team's Telecaller, the first manager stops seeing them. Migration `f230a2b3c4de` passed 9 new PostgreSQL API tests and 400 of 400 across 28 Telecaller, team-manager, transaction, task and RLS files, a clean downgrade and upgrade round-trip, 1,428 web unit tests and 23/23 browser tests; the contract gained the lead detail lists and the call's caller. A Telecaller's property deal card now has "View full deal", a read-only dialog with the whole deal from start to end: the listing with its cover, price and specs, the client's enquiries and site visits for that listing with each pickup's status and times (never the driver, vehicle or pickup address), every stage the deal passed through with when, which role moved it and the reason, the quoted price and booking amount (still hidden when the Admin hides them), the field tasks on the lead and the calls about the deal, its visits or its enquiry; it opens on a closed lead too and says "This deal is no longer available." once the lead moves to someone else. The database now records each stage change itself, and older deals got their stages rebuilt from the dates already stored. Migration `f231a2b3c4df` passed 9 new PostgreSQL API tests and, before the last of them was added at review, 158 of 158 across 14 deal, site-visit, Telecaller, team-lead, pickup, business-line and RLS files, a clean downgrade and upgrade round-trip, web lint, typecheck and 1,436 web unit tests; two new browser tests are written but were not run here (no dev server); the contract gained the deal detail response. At review the timeline's Admin policy was added to the platform-scope policy ledger test (11 passed) and the table was given its Admin coverage decision. Staff can now ask for a salary advance on My pay: an amount up to one month’s gross pay and a payback period of 1 to 12 months, with a live preview of the monthly salary cut and its start month, one open request or advance at a time, and no request without a salary set up. The department’s Account Manager (or an Admin, never the person asking) approves or rejects it with a note on the salary workspace; an approved advance is paid with the first payroll that is still open and recovered from the month after through the existing advance schedule. Migration `f232a2b3c4e0` passed 3 new and 48 related PostgreSQL API tests, a clean downgrade and upgrade round-trip, web lint, typecheck and 1,446 web unit tests; two browser tests are written but were not run here (no dev server); the contract gained the advance request endpoints. The request table also has its Admin coverage decision. Client and Agent dashboard banners can now play a YouTube video or an uploaded MP4 of up to 60 seconds: the video fills the banner with no text over it, plays once to the end, waits for a press of play when the viewer prefers reduced motion, and can be paused from the keyboard; Agents now see dashboard banners too, and each banner still reaches only the roles it targets. Migration `f233a2b3c4e1` passed 6 new and 300 related PostgreSQL API tests, a downgrade (which clears dashboard banner videos) and upgrade round-trip, web lint, typecheck and 1,457 web unit tests; three browser tests are written but were not run here (no dev server); the contract gained the dashboard banner video fields. The API now supports team banners for staff: the Main Admin can reach all staff and Agents (optionally by role or department), an Additional Admin the Sub Admins they supervise with those Sub Admins' teams and Agents, a Team Manager their team members and a Relationship Manager their assigned Agents, with an image, an MP4 of up to 60 seconds or a YouTube video kept in private storage. Admin banners go live at their start time, Team Manager and RM banners wait for the supervising Admin or the Main Admin (never the creator), and who sees a banner is worked out from the current hierarchy on every read, so a member who leaves a team, or a creator who is deactivated or loses the assignment, stops seeing or serving it at once; Clients get nothing. Migration `f234a2b3c4e2` passed 14 new and 357 related PostgreSQL API tests (one more related failure, an admin coverage entry missing for two S9/S10 tables, fails identically on the S11 base), a downgrade and upgrade round-trip, the migration RLS check, ruff, web typecheck and 39 notification unit tests; the contract gained the team banner endpoints, and the screens come in S13. Team banners now have their screens: creators make and manage image, MP4 or YouTube banners on a new Team banners page, supervising Admins approve or reject Team Manager and RM banners on a new Campaign approvals tab, and staff, Agent and Admin dashboard homes (never Clients) show live banners in a pausable, keyboard-operable carousel that lets a video finish before moving on and stays still under reduced motion or Save-Data. Web lint and typecheck pass and 1,521 web unit tests pass; seven browser tests are written but were not run here and no browser design review was possible (no dev server on this low-memory machine); no API or contract change. Next: browser and design verification of the round 5 specs, then merge review.

**Live lead, field-work and notification updates.** Agent, Telecaller, Employee, Client and management views now pick up assignments, status changes, notes, attachment updates and notification reads while open. A shared foreground timer pauses offline and in hidden tabs. Cross-tab messages carry topic names only. Chromium exercised two separate sessions, a filtered list, reassignment that revoked a detail read, notification read conflicts, keyboard navigation and recovery after a failed read. The loan-row navigation case passed on rerun after an initial timeout. All 1,375 web unit tests passed. All 94 selected PostgreSQL and API checks passed for lead ownership, notifications, task feedback and document access. The Windows build generated 127 pages before standalone packaging failed on symlink permissions. [Upstream review](https://github.com/brollysolutions/client1/pull/450) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148).

**Scheduled media, client profiles and approval details.** Public pages and authenticated dashboards refresh eligible placements when publication changes. The browser removes expired content, including an open player. A website placement keeps its player when another placement using the same source expires. Editors can schedule website media and property covers and gallery items independently. Clients see a named welcome and can save or clear date of birth and marital status in their profile. Admins see the creator, creation and submission times and both schedule boundaries in IST, with version-checked edits for pending banners.

All 1,370 web unit tests, seven Chromium scheduling journeys, the profile and approval browser journeys, web lint and type checking passed. PostgreSQL and Redis covered the public filters, same-slot handoff, submitted edits, profile ownership and publishing of library media. Ruff passed and both migrations applied to a fresh database with one Alembic head. Windows generated all 127 pages and then encountered symlink permissions and insufficient disk space while copying standalone output. The Linux release gate and migration review are next. [Upstream review](https://github.com/brollysolutions/client1/pull/450) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148).

**Delegated Admin powers and Sub Admin supervision.** Main Admin provisions up to three additional Admins, controls each Admin’s action grants, and assigns Sub Admins to supervisors. Supervisors with staff powers can manage their own roster. Existing Sub Admins initially report to Main. Individual transfers and bulk returns revoke outstanding onboarding invitations. New Admins start without operational powers. Existing Admins retain legacy access until Main reviews every legacy Admin and activates the change. PostgreSQL exercises covered reporting scope at the API and database, transfer, invitation revocation, profile suspension, stale edits and cutover. A Chromium phone test covered reviewing a grant. All 1,368 web tests passed. A 57-test PostgreSQL run covered hierarchy, onboarding, identity and document review. Export-only report access opens the departmental download without loading report rows. Windows generated 127 pages before symlink permissions blocked standalone packaging. On feature commit aa5a6146, all 3,338 API tests and the Linux production build passed. Two public financial-services browser checks also failed on an earlier revision. [Feature verification](https://github.com/vamshisaideep9/client1/actions/runs/48069004103) and [earlier browser results](https://github.com/vamshisaideep9/client1/actions/runs/48013566856). [Upstream review](https://github.com/brollysolutions/client1/pull/449) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148). The regression suite now exercises Main Admin reads through a real database identity and keeps campaign authors separate from reviewers. Single and bulk commission payouts enforce the selected department while locking their source records.

**Attendance and payroll explanations, receipts and Agent filters.** Staff can see every monthly code, its dates, allowance, use and loss of pay. Unapproved early exits show SD and credit covered sessions. One approved early exit receives EE each month. The first three unwaived late logins add zero LOP. New payslips preserve the salary calculation at issue, and legacy payslips show the available recorded totals. Payslips and ledger receipts carry permanent identifiers and IST timestamps. Payment transitions notify their recipient in the same transaction. The notification dropdown identifies linked records. Agent Leads and Earnings filters preserve URL state, and resubmission reports the assigned telecaller. PostgreSQL checks covered concurrent approvals, salary corrections, receipt isolation, transaction rollback and telecaller assignment. Chromium covered mobile and desktop filters, the sidebar logo in dark mode, notification links, attendance and payslip printing. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fstaff-my-info) and [mirror review](https://github.com/vamshisaideep9/client1/pull/148).

**Employee My Info and attendance hours.** Staff can view employment and masked payroll details, edit their own personal and nominee information, and submit payment destinations in Payroll. Attendance closes at 18:45 IST and opens at 09:15 IST, with the existing midnight absence and correction process. The same Relationship Manager can access assigned agents and clients in one department. All 20 affected Chromium scenarios passed across the focused run and one corrected locator rerun. All 1,366 web unit tests passed. The profile migration upgraded on PostgreSQL 18. Focused API tests covered the new data and clock behavior. Windows standalone packaging encountered a symlink permission error after compilation and static generation. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fstaff-my-info) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fstaff-my-info).


**Manual November walkthrough.** The attendance fixture supports dedicated local rehearsal and explicit shared hosted-dev operation. The hosted command requires the exact dev HTTPS origin, the droplet database through pgBouncer, mock payments, an existing November attendance policy, and a month without payroll or close history. Readiness and verification use read-only database transactions. Eighteen focused tests passed against PostgreSQL. The synthetic shared-database rehearsal verified 240 Loans and 210 Real Estate dates, preserved a non-roster staff record and left case execution, month close and payment release to the operator. Hosted deployment and execution are pending. [Upstream review](https://github.com/brollysolutions/client1/pull/446) and [mirror review](https://github.com/vamshisaideep9/client1/pull/147).

**Payments navigation, payroll help and referral rules.** The Payments sidebar starts collapsed. Salary and other-payment preparation share a visual style. Opening a batch and returning preserves its department, category and month. The attendance calculation opens from its label or chevron. Help explains attendance close, payroll requests, the assigned preparer, release approval and individual payouts. My pay and payments shows personal payslips and receipts. Eligible recipients can submit their destination during client profile setup or in Settings. Finance must independently verify new or changed details.

The development walkthrough provides a submitted referral batch and a pending Team Manager allowance for both Loans and Real Estate. A Loans Officer has a payslip with a matching settled-transfer receipt. Repeat runs preserve decisions. Referral Rules permits one live rule per department, preserves the previously effective rule on migration and keeps historical bonus references.

Verification includes 54 focused PostgreSQL-backed API tests, a migration rehearsal and a simultaneous activation conflict, 1,365 web unit tests, and Chromium coverage for payment navigation, attendance, referral conflicts, settings, and optional onboarding. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fpayments-navigation-and-help) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fpayments-navigation-and-help).

**Payment preparation · blocked recipients.** Each affected row shows “Blocked” and its reason before the amount breakdown. Missing destination verification includes instructions for the recipient and Finance. Reservations show the run ID. The checkbox references that same explanation for screen readers. Web lint and all four Chromium payment journeys passed, including the blocked rows on phone and desktop. [Review branch](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fpayment-block-reasons).

**Payment draft selection.** A walkthrough Admin can select the pending Loans fee cashback in an editable draft for any month until a run reserves it. The seed creates the closed loan and its refund together, independently of historical loan scenarios that can roll back on the one-active-loan constraint. The review screen identifies blocked payments, explains where to verify a destination and lets the owner remove a stale selection. The regression passed on a freshly migrated PostgreSQL 18 database across two months.

Web lint, type checking, all 1,365 web unit tests and all four Chromium payment-run journeys passed on the compiled app with synthetic payment records. Windows blocked standalone symlink creation during final packaging. [Upstream #443](https://github.com/brollysolutions/client1/pull/443) and [mirror #144](https://github.com/vamshisaideep9/client1/pull/144).

**Role walkthrough data for payments, payroll and round 4.** In progress, not yet shipped. A development-only seed, `seed_role_walkthrough`, creates named logins for every role (an ordinary Admin, an all-assignment Sub Admin and, per department, Account, Team and Relationship Managers, Telecallers, Officers, Agents and Clients) and loads payroll for September to November with every payout outcome, attendance codes and regularizations, salary advances, Team Manager requests, Agent and Client earnings with GST and TDS and dated statements, leads and records in every status, client Relationship Managers and notifications. It goes through the product services as the right person wherever they accept the data; it never changes product code, a guard or an approval rule. Checks on 2026-12-04: Ruff and format pass; the import check passes; 7 tests without a database pass. The PostgreSQL run-twice test skipped because Docker did not respond, so the seed has not yet run against a database and its scenarios are unverified.

**Development Razorpay payout test mode removed.** In progress, not yet shipped. The "Razorpay test payout" dialog on Payouts, the outcome buttons on payment run review, the "Practice a transfer" walkthrough in Payments and every "Demo · No real money" label on payslips, receipts and run review are gone, along with the Admin-only route behind them and the setting that turned it on (also removed from the dev droplet). Without Razorpay keys the system still runs in mock mode, where an approved transfer is recorded with no outside call, and a payment run still cannot be approved in mock mode outside development, so a payslip outside development is always backed by a configured provider. Past runs keep their stored environment record. The payment training data no longer needs the test mode: its transfers settle, fail, reverse and retry through the same webhook handling a real RazorpayX event uses, on clearly synthetic gateway ids, and it still refuses to run outside development or with provider keys. Checks on 2026-12-04: API Ruff and format pass (786 files); one migration head (`c4e8a2d6f0b3`); contracts regenerated (removals only). On the host, 66 tests without a database pass, including 6 new payment-environment checks. In the ten payment test files, 9 pass (including the 2 seed guards); the PostgreSQL-backed tests could not run because Docker did not respond (8 stop at the database connection, 28 skip without Redis), so they are unverified here. Web lint and type checking pass, 1,365 unit tests pass, and 15 Chromium journeys for payment runs, bulk payments, payroll, payslips, TDS and earnings statements pass. Supersedes the 2026-11-15 "Razorpay payout test mode on dev" entry.

**Client feedback round 4 (slice 11: Relationship Managers for Clients).** Shipped for review, awaiting merge. A Relationship Manager now looks after Clients as well as Agents. Each Client has at most one Relationship Manager in each department. A Client gets one automatically the first time they have something in a department (registration, a loan application, a card or insurance enquiry, a property enquiry or site visit, or a property deal): the Relationship Manager of the Agent who introduced them, otherwise the Relationship Manager with the fewest Clients in that department (on a tie, the one who was given a Client longest ago). If the department has no Relationship Manager the Client stays unassigned until one exists; a job every six hours fills these gaps and also moves Clients whose Relationship Manager was removed some other way. Two records arriving at the same moment still give the Client only one Relationship Manager, and a problem here never stops the Client's own request. When the Main Admin takes away someone's Relationship Manager access in a department, or deactivates them, their Clients there move to the Relationship Manager with the fewest Clients, or become unassigned if there is none. A suspended Relationship Manager keeps their Clients. Every assignment and change is in the activity log as "Client Relationship Manager changed", without contact details. In Users, the Main Admin's "Full view" has a Relationship Manager column; "Change" lists the Relationship Managers of that department with how many Clients each has, and can also set "No Relationship Manager", which stops automatic assignment for that Client. Other Sub Admins are refused. The "Agent relationships" page is now "Relationships" with Agents and Clients tabs, and the tab is kept in the link. The Clients tab lists only the Relationship Manager's own Clients with their customer code, department, mobile number, counts and latest status, can be searched by name, code or mobile, and opens a Client's leads, loan applications, property deals, enquiries and referrals read-only (reference, status, product and dates; never KYC, documents, PAN, bank details or form answers), with follow-up notes. A Client who is not theirs reads as not found. Clients see "Your Relationship Manager" (name and staff code, no phone or email) at the bottom of their home page for the department they are in. Nobody can see anything they could not before; the new reads go through database functions that check the assignment and the Relationship Manager's current access. Checks on 2026-12-04: API Ruff and format pass (785 files); exactly one migration head (`c4e8a2d6f0b3`); the migration RLS scan finds the new table protected; regenerated contracts are current. On the host, 22 tests pass (4 new: the least-loaded order and tie-break, which access counts, no private fields in the payloads, and the migration's grants and scope), 24 skip because Redis is unreachable, and 17 existing PostgreSQL policy and department checks fail only because the database host is unreachable; the 11 new PostgreSQL tests (introduced-by-Agent and least-loaded assignment, two first records assigning once, moves on access removal and deactivation, the Main Admin's set, clear and refusals, the Relationship Manager seeing only their own Clients and records, notes, the Client's card and the backfill) could not run because Docker did not respond, so they are unverified. Web lint and typecheck pass and all 181 files / 1,365 unit tests pass (4 new). 29 mocked Chromium journeys pass against a warmed development server: 3 new (a Relationship Manager on a phone switching to Clients, searching, opening a Client and adding a note, kept across a reload; the Main Admin setting a Client's Relationship Manager; a Client's home card on a phone) and 26 existing Relationship Manager, staff and scoped Sub Admin journeys. One existing scoped Sub Admin journey fails because it still expects the Account Manager preview without "Access employee payroll", which an earlier payments change added; this slice does not touch that screen. Hosted CI then applied the migration and ran the PostgreSQL suite: 3,296 tests passed, and 5 of the new tests stopped during setup because a test helper paused Relationship Managers in a way the database forbids (an inactive access row may not keep grants); the helper now clears and restores the grants. No requirement-percentage change. [Upstream #440](https://github.com/brollysolutions/client1/pull/440) and [mirror #141](https://github.com/vamshisaideep9/client1/pull/141).

**Client feedback round 4 (slice 10 of 10: Agent and Client earnings statements and GST).** Shipped for review as [upstream #439](https://github.com/brollysolutions/client1/pull/439) and [mirror #140](https://github.com/vamshisaideep9/client1/pull/140), awaiting merge. Agents and Clients can now read and download an earnings statement for a week (Monday to Sunday), a calendar month or a financial year (1 April to 31 March, shown as "FY 2026-27"). Agents find it at the bottom of Earnings and Clients at the bottom of Referrals; it opens on the current month and has Week, Month and Year buttons with Previous and Next. Earnings sit on the left and deductions on the right (one under the other on a phone). Earnings list each payment that was actually paid in the period, by the date it settled in India: commissions for Agents (with the lead and loan or property reference) and referral rewards for Clients (with the referred number masked, never a lead reference), plus any special contest prize, each group with a subtotal. Deductions are the TDS and GST taken from each payment as recorded when it was authorized. Below come total earnings, total deductions and the net paid in rupees and in words. "Print or save PDF" prints only the statement on A4 using the payslip print style, and "Download CSV" saves a spreadsheet of the same figures, one row per payment, with any cell that could run as a spreadsheet formula made safe. Someone with Agent or Client profiles in both departments can switch department. Finance can open any Agent's or Client's statement for their department from Payments → "Earnings statements" (pick a person); an Agent or Client asking for someone else's statement gets "not found", and other staff or another department's Account Manager are refused. GST: Payment settings now has a "GST per person" section beside the TDS overrides. The Account Manager or an Admin sets a GST percentage with a reason for an Agent or Client (0% unless set; never for themselves), and every change is in the audit log. GST is taken from the Gross Income like TDS, rounded to the paisa, and recorded on the payment when it is authorized, so receipts, statements and the run review show it. Changing a rate never changes a payment that was already authorized or paid; a draft prepared before the change must be refreshed before it can be submitted. The GST base and rate still need the CA's confirmation together with TDS. Checks on 2026-12-04: API Ruff and format pass (778 files); exactly one migration head (`f219d4b6a8c1`); the migration RLS scan passes for the new table; 11 new statement unit tests (period bounds, IST midnight, the April rollover, labels, 422s, GST rounding in paise, receipts with GST, totals and the formula-safe CSV) and 32 touched and contract tests pass on the host (3 database tests there fail only because PostgreSQL is unreachable and 5 RLS tests skip for the same reason); the new PostgreSQL tests (GST recorded at authorization and unchanged after a rate change, Agent and Client statements, paid-only and line filtering, the CSV route and every denial) and the other database tests could not run because Docker did not respond, so they are unverified. Generated contracts are current. Web lint and typecheck pass and all 180 files / 1,361 unit tests pass (9 new: period math and labels, the statement layout, paths, file name and print rule); 17 mocked Chromium journeys pass against a warmed development server: 3 new (an Agent's month, year, CSV download and print view; a Client's referral statement on a phone; Finance setting a GST rate and opening a statement) and 14 existing payment, TDS, earnings and referral journeys. No requirement-percentage change.

**Client feedback round 4 (slice 9 of 10: the new payslip layout).** Shipped for review as [upstream #438](https://github.com/brollysolutions/client1/pull/438) and [mirror #139](https://github.com/vamshisaideep9/client1/pull/139), awaiting merge. Staff payslips on My pay now follow the client's layout. At the top: the Dhanadhara logo on the left, the address "Dhanadhara Sole Proprietorship, APHB Colony, Vikarabad, 501101" in the centre, and "Payslip for the month of November 2026" (for that month) below. The employee details sit in two columns. Left: Emp ID, Emp name, Department, Designation, Gender, DOB, Date of joining, Payable days, LOP and the number of working days in the month. Right: Location, Bank name, Bank A/c no, IFSC code, PAN number, UAN number and PF number. The bank account and PAN only ever appear masked (ABCDE****F), and anything not recorded shows a dash. Earnings are on the left and deductions on the right (one under the other on a phone). Earnings list the base salary, a Special allowance group with house rent, mobile and petrol, the allowance, the performance bonus, the contest prize and any advance. Deductions list Professional Tax, PF, Gratuity, ESI, TDS, GST, Advance Recovery and Income Tax, in that order; lines with nothing in them are left out. Below come Total earnings, Total deductions and the net salary (gross income minus deductions) in rupees and in words, for example "Rupees One Lakh Nineteen Thousand and Eighty Nine and Fifty Paise Only". Agent and Client receipts now write amounts in words the same way. The footer reads "Dhanadhara" and "This is a computer-generated payslip and does not require a signature." Clicking "Basic" on the base salary line opens the attendance calculation for that month; when printed it is plain text. Print or save PDF gives one A4 page with only the payslip, black text on white with table borders. The payslip's own heading and footer used to disappear in print because of a site-wide print rule; that is fixed for payslips and receipts. The Account Manager's payroll review now lists deductions in the same order. Checks on 2026-12-04: web lint and type checking; all 1,352 web unit tests (9 new: the amount in words from zero and paise up to crores, the line order, and the payslip fields, dashes, masked PAN, totals and net in words); and 15 mocked Chromium journeys against a warmed development server: 3 new payslip journeys (the full layout and the attendance calculation with focus returning to Basic; the print view hiding the app and showing Basic as text; a 390 px phone without sideways scrolling) and 12 existing payroll, payment, TDS and team payroll journeys, two of them updated for the new layout and wording. A Chromium PDF of a full payslip came out as one A4 page. No API or database change, so no PostgreSQL tests apply. No requirement-percentage change.

**Client feedback round 4 (slice 8 of 10: salary components, advances, statutory details and the attendance calculation).** Shipped for review as [upstream #437](https://github.com/brollysolutions/client1/pull/437) and [mirror #138](https://github.com/vamshisaideep9/client1/pull/138), awaiting merge. Payroll now has the pay lines the client asked for. Earnings: the base salary, still reduced for loss of pay; three special allowances (house rent, mobile and petrol), each either part of the salary structure, so it is reduced for loss of pay exactly like the base salary, or entered by the Account Manager for one month; the performance bonus and allowance; the contest prize on its own line; and a salary advance in the month it is paid. Petrol allowance is no longer for Officers only. Deductions: Provident Fund, Gratuity and Professional Tax as before; ESI, set in the salary structure as a percentage or a fixed amount; TDS as a percentage; GST as a percentage; income tax entered for the month, separate from TDS; and advance recovery. ESI and GST start at zero and the business sets them: no legal rate is built in, and the accountant should confirm both. ESI, TDS and GST are worked out on gross pay without the advance, because an advance is a loan rather than income. An Account Manager can record a salary advance for someone in their department: the amount, the payroll month that pays it, the month recovery starts and a fixed monthly recovery (the last one is only what is left). The advance appears as an "Advance" earning in that month's payslip. From the start month, each month's payroll takes the recovery, never more than is still owed. The balance only goes down when that month's payroll is approved, and each month is recovered once, so preparing a draft again never takes it twice. An advance can be cancelled until it is paid, but not while that month's payroll is waiting for approval. Staff see their own advances. Account Managers can also enter each person's statutory details for payslips: PAN, UAN, PF number, date of birth, gender and work location. The PAN is stored encrypted with the same protection as bank details and is only ever shown masked (ABCDE****F), including to the person. Every change is logged with only the names of the fields changed, never the values. Nobody can edit their own details, and an Account Manager from another department cannot see or change them. Payslip data now carries these details plus working days, payable days, loss-of-pay days and paid days; the new payslip layout is slice 9. A "View attendance calculation" link on the base salary line (in payroll review, and on the staff member's own payslip) shows each day's attendance codes and loss of pay, the day counts and the formula behind the base salary and allowances. Only the person, their department's payroll Account Manager or an Admin can open it; anyone else is told it is not available. Checks on 2026-12-04: API Ruff and format; one migration head; the migration RLS scan finds no unprotected table; regenerated contracts; 47 payroll calculation tests and 19 coverage and route-authorization tests that run without a database; web lint and type checking; all 1,343 web unit tests (10 new); and 10 mocked Chromium journeys: the new advance journey and the 9 existing payroll, payment, TDS and team payroll journeys. The new advance journey timed out on its first run while the development server was still compiling, then passed on the warm server. The PostgreSQL-backed tests (the advance lifecycle and single recovery, PAN encryption and masking, the audit entries without values, the access denials and RLS, the attendance calculation matching the payroll item, the new payslip fields, and the existing payroll approval flows) could not run because the local Docker engine was unresponsive. They run in the mirror PR's hosted CI. Hosted CI then applied the migration and ran the PostgreSQL suite: 3,268 tests passed; three test-only problems (a security ledger missing the new advances rule, and a test reading May's payslip instead of June's) are corrected. No requirement-percentage change.

**Client feedback round 4 (slice 7 of 10: attendance screens for codes, comp-off and loss of pay).** Shipped for review, awaiting merge. The attendance screens now use the codes the server works out, so every screen shows the same one. CO now reads "Comp-off", EE "Early exit" (the old SD "Short day" is gone) and the new AL "Auto logout" marks a login the system closed at midnight; it counts as absent. Every code has its own colour, and no two look alike: P green, HD orange, LT yellow, EE violet, A red, AL pink-purple (fuchsia), H blue, SUN grey, OD teal, WOH indigo and CO lime. Leave types (CL, SL, loss of pay and any other) are shown as outlined badges in other colours, so they never look like a day code. Text on every badge is easy to read in light and dark mode. Admins and reviewers can filter the daily list, the monthly grid and the CSV export by one or more codes (for example AL and EE); the choice stays in the page link, so reloading or sharing it keeps the filter. The older status filter is still there under More filters. Staff can filter their own month by code too. Staff can now click or tap any date in their calendar (or reach it with the keyboard) to ask for something about that day, and they are only offered what fits it: comp-off only for a holiday or weekly off whose work has already been approved, with an optional day off within 30 days (by default the next working day); work on a holiday for past or current days off; corrections and late or early-exit waivers for past or current days; leave for today or later; and on duty for any working day. When the server refuses a request its reason is shown in the form. The leave form groups leave into "Paid leave", with the days left, and "LOP (unpaid)", and explains that loss of pay uses no balance and is taken from salary. Auto logouts also appear in the staff month summary and in a new column of the monthly close totals. The Attendance page and the Home attendance card now keep laptop and phone in step: a login or logout on one device shows on the other within 30 seconds while the screen is open, and straight away when the person comes back to the tab. Nobody can see or request anything they could not before; the server still decides every request. Checks on 2026-12-04: web lint and type checking, all 1,333 web unit tests (24 new: colour uniqueness and contrast, legend labels, the requests offered per day, leave grouping and the sync timing), and 9 mocked Chromium attendance journeys (filtering by AL and EE kept across a reload and sent to the export, a date opening its requests, comp-off only for an eligible day with the server's refusal shown, Paid leave and LOP groups, and a focus refetch showing another device's login). These journeys exposed and fixed a sideways scroll on phones when the grid showed codes in its last columns. No requirement-percentage change. Review: [upstream #436](https://github.com/brollysolutions/client1/pull/436) and [mirror #137](https://github.com/vamshisaideep9/client1/pull/137).

**Client feedback round 4 (slice 6 of 10: attendance codes, comp-off and loss of pay, server side).** Shipped for review, awaiting merge. The server now works out each attendance day's code, so every screen and export can show the same one: P present, HD half day, LT late login, EE early exit, A absent, AL auto logout, H holiday, SUN weekly off, OD on duty, WOH work on holiday and CO comp-off, plus a badge for each type of leave on the day. AL marks a day where someone logged in but never logged out, so the system closed it at midnight; it still counts as an absence with a full day's loss of pay, and the monthly totals now also count these auto logouts. Attendance lists and exports can be filtered by one or more codes or leave badges, without showing anyone a reviewer could not already see. A comp-off can now be asked for only after work on that holiday has been approved; the staff member picks the day off (a working day within 30 days, by default the next one), and once approved the holiday shows CO and the day off is paid. Cancelling the comp-off puts the holiday back to WOH. Staff can also ask for loss-of-pay (unpaid) leave, even when their paid leave has run out: it is never checked against a leave balance, still needs the usual two-step approval, and each day of it is deducted from salary. Admins cannot set a quota for it. A leave type set up as "annual" now shows as ANN instead of AL, so it is not mistaken for an auto logout. The screens that use all this come in slice 7; until then the Attendance page simply does not list the loss-of-pay row among leave balances. No requirement-percentage change. Checks on 2026-12-04: API Ruff and format, one migration head (no new migration), regenerated contracts, 46 new code, badge and request-rule tests, 35 existing attendance and payroll tests that run without a database, web lint and type checking, and all 1,309 web unit tests. The PostgreSQL-backed journeys (auto logout codes, filters and export, the comp-off flow with two-stage approval and denials, and loss-of-pay leave with the payroll deduction) could not run because the local Docker engine was unresponsive; they run in the mirror PR's hosted CI. Review: [upstream #435](https://github.com/brollysolutions/client1/pull/435) and [mirror #136](https://github.com/vamshisaideep9/client1/pull/136).

**Client feedback round 4 (slice 5 of 10: loan, deal and enquiry references).** Shipped for review, awaiting merge. Every loan application, property deal and credit-card or insurance enquiry now has a short reference that never changes, like the lead reference: LN-00000123 for a loan application, RE-00000123 for a property deal, and CC-00000123 or IN-00000123 for a credit-card or insurance enquiry. Existing records were numbered in the order they were created. Card and insurance enquiries share one numbering, so the two prefixes never reuse a number. The reference shows on the Admin loan and deal lists (with a copy button in the details), the client's own loans list, loan page and enquiry confirmation, the Telecaller's requests, the Agent's lead history, earnings and transactions, commissions, payout groups, payouts and fee cashbacks, and the Admin enquiry records. Payouts and payout groups now show the loan or deal reference instead of a long internal id. The Admin loan and deal lists, the client's lists and the Agent's earnings can be searched by reference (for example "ln-123" or "LN 123"). Nobody sees a record they could not see before: a client sees only their own references, and searching by another client's reference finds nothing. Not covered: Officer tasks (they are not linked to a loan or deal), the Sub-admin finance overview (its rows carry no loan or deal), loan transaction history and loan documents. Checks on 2026-12-03/04: API Ruff and format, one migration head, regenerated contracts, 32 reference unit tests, web lint and type checking, all 1,309 web unit tests, and mocked Chromium journeys for the Admin loan and deal lists and the client's loan pages (3 passed). The wider rerun of the existing mocked specs that touch these screens was stopped when the machine ran out of memory and is unverified. The PostgreSQL-backed API tests (numbering order, immutability, grants, per-role references, search and the cross-client denial) could not run because the local Docker engine was unresponsive; they run in the mirror PR's hosted CI. Hosted CI then applied the migration and ran the PostgreSQL suite: 3,195 tests passed and one new test failed only because it used the wrong address for the Admin enquiry list; the test is corrected. No requirement-percentage change. Review: [upstream #434](https://github.com/brollysolutions/client1/pull/434) and [mirror #135](https://github.com/vamshisaideep9/client1/pull/135).

**Client feedback round 4 (slice 4 of 10: notifications open their record).** Shipped for review, awaiting merge. Clicking a notification now opens the exact record it is about instead of a list. A Telecaller or Agent goes straight to the lead's page, an Officer to the task's page, a client to the loan application, and a support update opens that ticket. Lead links for an Admin open Lead assignments with that lead's details showing, and for a Team Manager open My team's Work tab with the lead or task details showing; no automatic notification sends them such a link yet, but the pages are ready for one. This works the same from the bell, the Notifications page, browser push notifications and the Telecaller and Officer home pages, whose notification lists can now be clicked. If the person no longer holds the record (for example a lead moved to a colleague), the notification opens their list instead, and a link to work a Team Manager can no longer reach closes with a short "not available" note. The client's property-deal notification used to lead to a page that did not exist; it now opens their Site Visits page, because clients have no property-deal page yet. Vehicle pickups, site visits, payouts, referrals, attendance, loan documents and campaign notifications keep opening their lists because those records have no page of their own. Nobody can open anything they could not open before: each page still reads the record through that person's own access. Older notifications keep their previous list links. Checks on 2026-12-03: API Ruff and format, one migration head, 28 new link tests, web lint and type checking, 1,273 of 1,274 unit tests (one unrelated timing test timed out under load in each full run and passed when rerun alone), and 12 mocked Chromium journeys for the new links and My team. The PostgreSQL-backed API assertions could not run because the local Docker engine was unresponsive. No requirement-percentage change. Review: [upstream #433](https://github.com/brollysolutions/client1/pull/433) and [mirror #134](https://github.com/vamshisaideep9/client1/pull/134).

**Client feedback round 4 (slice 3 of 10: lead list filters).** Shipped for review, awaiting merge. Lead lists now filter by Resubmitted, Expired (the Agent's window ended) and Reassigned leads, by several financial products at once, and by the lead's Officer, with Telecaller and Officer choices on the Admin, Team and Agent lists and several team members at once on My team. A lead counts as reassigned when an Admin moves it to another Telecaller, when a resubmitted lead returns to its last Telecaller, or when a Team Manager moves it; earlier moves were counted from the audit log. Every lead list keeps its filters, sort order, tab and page in the link, so opening a lead and pressing Back, reloading, or sharing the link shows the same list; the Back link only ever returns to that list. Admin and Team rows also show resubmissions, an ended Agent window, reassignments and the Officer. Nobody sees leads they could not see before; the Officer's name and staff code appear only on leads the person already reaches. Checks on 2026-12-03: API Ruff and format, one migration head, regenerated contracts unchanged, web lint and type checking, 1,251 unit tests, and 134 mocked Chromium journeys across 20 lead, task, team and dashboard specs, including the new filter, Back link and Admin server-filter journeys. The 8 PostgreSQL-backed API tests for the reassignment counts, Officer reach and Admin filters could not run because the local Docker engine was unresponsive; they run in the mirror review's hosted CI. Hosted CI then ran the PostgreSQL suite: 3,120 tests passed and two of the new tests failed only because they used a made-up Admin account; they now use a real one. No requirement-percentage change. Shipped for review, awaiting merge: [upstream #432](https://github.com/brollysolutions/client1/pull/432) and [mirror #133](https://github.com/vamshisaideep9/client1/pull/133).

**Client feedback round 4 (slice 2 of 10: choose several values in analytics filters).** Shipped for review, awaiting merge: [upstream #431](https://github.com/brollysolutions/client1/pull/431) and [mirror #132](https://github.com/vamshisaideep9/client1/pull/132). Every list filter in Admin Analytics, My analytics and team analytics now lets you tick several values at once, for example the Personal loan and Home loan products together with the Disbursed and Approved loan statuses. Values within one filter are alternatives, and different filters still all apply together. The Agents picker works the same way. The filter button shows the one value picked or how many are picked, a chip such as "Product: Personal loan +1" removes the whole filter, and links and exports carry every value. Older links with a single value still open as before. Each filter accepts up to 50 values. The department, property city, amounts and the Sub Admin content filters still take one value, and the product dashboards have only a period filter. Who can see which analytics is unchanged. No requirement-percentage change.

**Client feedback round 4 (slice 1 of 10: analytics tabs and departments).** Shipped for review, awaiting merge: [upstream #430](https://github.com/brollysolutions/client1/pull/430) and [mirror #131](https://github.com/vamshisaideep9/client1/pull/131). Choosing a department in Admin Analytics and the Activity log no longer fails: the redundant "Both departments" choice is gone where "All" already covers it, and "All" sends no department filter. Sub Admin banners, offers and referral rules keep "Both departments" because those items can be shared by both. Each Analytics tab now keeps its own filters, sort order and page when you switch tabs, reload, or come back from another page, and returning to a tab shows its figures straight away instead of reloading them. The Deals tab and its labels now read "Real Estate". No API change and no requirement-percentage change. Review links will be added when it ships.

**Agent and Client TDS (gap-fill slice 4 of 4).** Finance sets a TDS rate for each kind of Agent and Client payment (commission, cashback, referral bonus, Agent contest prize) per department, and a different rate for an individual with a reason. Every such payment now pays the Net Income after TDS, through payment runs and the older single-payment screens alike, and records the Gross Income and TDS. Agents and Clients see Gross Income, TDS and Net Income on their commission and transaction details and on a receipt that states the amount in words. Earlier payments are unchanged and show no TDS. PostgreSQL checks run in hosted CI. Rates are entered by the business and should be confirmed with its accountant. No requirement-percentage change. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fagent-client-tds) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fagent-client-tds).

**Team payroll requests (gap-fill slice 3 of 4).** Team Managers have a Payroll tab on My team showing each member's payroll progress, Gross and Net Salary and transfer state for a month, without being able to change it. They can request a performance bonus, an allowance or, for Officers, a petrol allowance. Account Managers accept (changing the amount with a note if needed) or reject each request, and accepted amounts are filled into that month's payroll automatically. Payroll review can be filtered by team. Requests close once the month's payroll is submitted. No requirement-percentage change. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fteam-payroll-requests) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fteam-payroll-requests).

**Automatic payroll drafts (gap-fill slice 2 of 4).** On the 1st of each month (India time) each department's payroll for the previous month is drafted automatically once attendance is closed, and Account Managers are told it is ready; until then they and the Admins are reminded to close attendance. Closing attendance also prepares the drafts straight away. The first Account Manager to claim a draft owns it, and their own salary moves to another preparer. Account Managers can close or reopen a month only when they handle payroll for every department in it, and cannot reopen it once that month's payroll is submitted or approved. PostgreSQL checks run in hosted CI. No requirement-percentage change. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fpayroll-autodraft) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fpayroll-autodraft).

**Payroll rules (gap-fill slice 1 of 4).** Team Managers, Media, Relationship and Account Managers are now paid through department payroll alongside Officers and Telecallers. Daily pay is the monthly salary divided by the month's working days, so Sundays, holidays and approved leave are paid and a full month equals the salary exactly. Gross Salary adds the contest prize, performance bonus, allowance and an Officer-only petrol allowance. Net Salary subtracts Provident Fund, Gratuity, Professional Tax and a TDS percentage, all pre-filled from the salary structure and changeable with a reason. A negative Net Salary cannot be saved. Payslips follow the standard Indian layout with the designation, masked bank details, working days and the net amount in words. PostgreSQL payroll checks run in the mirror review's hosted CI, where they also confirmed bulk Agent and Client payments still submit unchanged. No requirement-percentage change. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fpayroll-rules) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fpayroll-rules).

**Payments workspace.** The department home groups submissions for review and recent payments. Salary and other payment preparation, settings and practice each open separately. Two Chromium journeys passed, covering an ineligible reviewer, both preparation forms, and transfer practice. Web lint and type checking passed. The unit suite passed 1,186 tests on the first run; the two timeout cases passed on a focused rerun. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afeat%2Fsimplify-admin-payments) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afeat%2Fsimplify-admin-payments).

**Payroll and bulk payments.** Officers and Telecallers receive itemized payslips based on closed attendance, salary components, incentives and deductions. Department-scoped Account Managers share a queue with one owner for each draft. An independent Admin releases the reviewed batch. Settled payments produce recipient receipts. Finance can exercise the transfer lifecycle with the local RazorpayX simulator. The development seed covers both departments, five payment categories, two Account Managers, blocked and zero-net pay, cheque issuance, confirmed failure, retry, settlement and reversal. Seven April 2024 training runs were verified on dev alongside payslip arithmetic, receipt links, the mobile transfer walkthrough and the disabled hosted training managers. [Payment walkthrough](../demo-data.md#walk-through-payroll-and-bulk-payments). [Upstream review](https://github.com/brollysolutions/client1/pull/424) and [mirror review](https://github.com/vamshisaideep9/client1/pull/125).

**Pickup assignment.** Immediate assignment and the scheduler check the vehicle model, registration, driver name and driver number before choosing an Officer. An incomplete pickup stays Arranged in the Admin queue. Admins can also fill missing transport details on an existing Assigned pickup. Ready pickups behind it can still be assigned, and saving the missing details retries assignment. After the hosted dev data repair, all 215 assigned pickups had complete transport details. [Upstream review](https://github.com/brollysolutions/client1/pull/423) and [mirror review](https://github.com/vamshisaideep9/client1/pull/124).

**Vehicle pickup demo data.** Arranged coverage pickups include a synthetic driver name and number before the scheduler assigns an Officer. Eleven existing pickups in the hosted Real Estate demo employee queue received their missing details through the Admin workflow. One previously blocked pickup subsequently reached Completed. The remaining eleven were verified in the hosted employee UI. [Upstream review](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fvehicle-pickup-demo-details) and [mirror review](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fvehicle-pickup-demo-details).

**Attendance controls and review.** Staff use green Login and red Logout on Home and Attendance. Both monthly views explain their codes above the dates, including SD for short days. Daily history expands on demand. Management filters keep secondary choices under More filters. The review dialog reads the next permitted action from the API and accepts an empty note. Recommendations still require an independent Admin decision under the session policy.

Verification covered 20 PostgreSQL-backed attendance tests and six Chromium attendance journeys. The local production build exhausted disk space. The two review branches are tracked in the [upstream pull requests](https://github.com/brollysolutions/client1/pulls?q=head%3Afix%2Fattendance-review-and-punch-controls) and [mirror pull requests](https://github.com/vamshisaideep9/client1/pulls?q=head%3Afix%2Fattendance-review-and-punch-controls-mirror).

**Client feedback round 3 (slice 7 of 7: public banner video).** Video fills the campaign area and keeps playback controls and accessible destination links. Carousel videos advance at completion. Browser verification covered mobile, desktop, reduced motion, last-slide wrap and inactive-slide events. Web lint, typecheck, 1,188 unit tests and four Chromium journeys passed. Local production packaging remains unverified after a disk-space failure. [Upstream #419](https://github.com/brollysolutions/client1/pull/419) and [mirror #119](https://github.com/vamshisaideep9/client1/pull/119).

**Client feedback round 3 (slice 6 of 7: Department labels).** Every
dashboard now says "Department" where it said "Business line" or "Line",
including filters, table columns, forms, analytics ("Leads by department")
and attendance, and "Agent commission rates" is "Agent Commission". The
values stay "Loans" and "Real Estate"; nothing in the API changes.
Web lint, typecheck and the changed browser assertions passed. Full-suite and
standalone packaging gaps are recorded in the implementation plan. [Upstream #418](https://github.com/brollysolutions/client1/pull/418) and [mirror #118](https://github.com/vamshisaideep9/client1/pull/118).

**Client feedback round 3 (slice 5 of 7: attendance web).** The attendance
grid and roster share one filter bar with a From/To range of up to 31 days
(the grid opens on this month so far), department, product, role (such as
"Loan Officers"), team or Sub Admin group, status and leave type. Times read
"Login" and "Logout", an early exit shows as "Short day" (SD) and work on a
holiday as "Work on holiday" (WOH), every badge explains itself and a legend
sits under the grid. Policy durations are entered as hours and minutes, and
holidays can be viewed by year and set to repeat every year.

**Recurring holiday access verification.** The recurring holiday read policy belongs to both exact platform-scope policy inventories. All 11 tests in the policy module passed on PostgreSQL 18, including seven direct API-role visibility cases. The production policy is unchanged. [Upstream #420](https://github.com/brollysolutions/client1/pull/420) and [mirror #120](https://github.com/vamshisaideep9/client1/pull/120).

**Client feedback round 3 (slice 4 of 7: attendance API).** Attendance
reviewers can filter the roster and export by department, product, role,
Sub Admin group (Team, Account and Relationship Managers) and leave type,
without seeing anyone outside their existing reach. Every approved leave
type now has a short badge. Admins can view a whole year of holidays and
make a holiday repeat every year; stopping a repeat never changes past or
closed months, and 29 February repeats only in leap years. Web screens
follow in slice 5.

**Client feedback round 3 (slice 3 of 7: Relationship Manager web).** The
Main Admin sees each approved Agent's Relationship Manager in the Agent
queue and changes it from the Agent's application in one dialog. The access
editor lists a Relationship Manager's Agents by name with Remove buttons. A
Relationship Manager selecting an Agent now sees that Agent's leads
read-only, and Agents see their Relationship Manager on their home page.
Lint, typecheck, unit tests and mocked browser journeys passed (at 390 px
and 1,440 px).

**Client feedback round 3 (slice 2 of 7: Relationship Manager API).** Each
Agent now has at most one Relationship Manager. The Main Admin sets or clears
it from the Agent side, and adding an Agent to a Relationship Manager moves
it away from any other one, under row locks and with an audit entry for each
changed Sub Admin. Editing only Agent lists no longer signs the Sub Admin
out. Only active Agents can be newly assigned or found in the picker. A
Relationship Manager can read their assigned Agent's leads (reference,
status, product and dates, no client contact details). The Agent's home and
the Admin Agent queue show the Relationship Manager. Positive and denial
checks (other Relationship Manager, missing grant, non-Main Admin, other
Agent) passed on PostgreSQL. Web screens follow in slice 3.

**Client feedback round 3 (slice 1 of 7: Agent leads).** An Agent's lead
list and lead page show who is working each lead: the Telecaller and the
Officer (name, role and staff code, never a phone number or email) and the
lead's product. These are always shown, even when the Admin hides staff
names in the lead history. The bulk-upload page lists the products the
Requirement column accepts, grouped as Loans, Credit cards and Insurance (or
property types for Real Estate Agents), from the same catalogue the upload
checks. Agents still cannot read staff or task tables; a confined database
reader returns only their own leads on their own line. Focused PostgreSQL,
unit and browser checks passed. No requirement-percentage change.

**Product specialists (slice 4 of 4: Products area).** Admin has a Products &
staffing page showing which Telecallers and Officers cover each product,
where leads wait unassigned and which products lack a specialist, with
shortcuts to create or assign one. Every product opens one dashboard with
lead and task KPIs, requests by status, a weekly trend and the people
working it. Team Managers get the same dashboard limited to their own Loans
teams, a product index, member specialties and a product filter on team
work. The feature is complete for review; rollout waits for the migration.

**Product specialists (slice 3 of 4: web, creation and specialist home).**
Admin can give a Loans or dual-line Telecaller or Officer one product of any
category when creating the account, from a staffing-page link, or later in the
account dialog. Specialists see their product chip, a "My product" panel and
any other products that reached them by fallback; their lead and task lists
open on "My product", which they can clear. Product filters now match each
lead's stored product, so enquiry-only leads are found.

**Product specialists (slice 2 of 4: API dashboards).** Specialist homes
return the caller's specialty and their own Loans work by product. Platform
Admin gets a product-staffing index with specialists, open and unassigned
leads, open tasks, coverage flags and the staff available to assign. One
per-product dashboard endpoint serves KPIs, requests by status, task timing,
a weekly trend and a staff table: platform-wide for Admin, limited to the
caller's own Loans teams for a Team Manager, and 403 for everyone else. Team
Managers also get a product index, and their team work rows carry the
product. Positive, cross-team, Real Estate-only, other-role and unknown-product
checks pass on PostgreSQL. Web screens follow in slices 3-4.

**Product specialists (slice 1 of 4: API routing).** Admin can give a Loans or
dual-line Telecaller or Officer one active product of any category (loan,
credit card or insurance) as a specialty, at creation or later; Real Estate
staff stay line-only. Leads route to Telecallers, and Loans field tasks to
Officers, specialist first, then unspecialised staff, then anyone on the line,
each pool with its own fair rotation. Every lead now stores its product when
it is unambiguous (`leads.product_id`), set on capture, routing or the first
application or enquiry, and backfilled for existing Loans leads. Telecaller
lead and Officer task reads carry the product and its label. The database
still allows only platform Admin to set a specialty and now rejects inactive
products and Real Estate-only staff. Products with leads or specialists can
no longer be deleted. Focused PostgreSQL routing, pool, backfill and Admin
checks passed with a populated migration round trip. Dashboards follow in
slices 2-4. No requirement-percentage change.

**Lead reference numbers (web, part 2 of 2).** Signed-in staff and Agents
see the reference on lead lists, lead pages and dialogs, commission and
fee-cashback ledgers, payouts, and the Agent's earnings and payment trail.
Lead and money searches accept it in tolerant forms as an exact match. A
"Lead ref" badge on lead pages copies it. No public or client screen shows
it. Lint, typecheck, 1,155 unit tests, 24 browser journeys and the Linux
production build passed.
[Upstream #408](https://github.com/brollysolutions/client1/pull/408)
· [Mirror #108](https://github.com/vamshisaideep9/client1/pull/108)

**Lead reference numbers (API, part 1 of 2).** Every lead has a sequential
`lead_number`, assigned by the database on every creation path and immutable
afterwards. Staff and Agent responses show it as `lead_ref` (`LD-00000123`)
on lead lists and details, commissions, fee cashbacks, payouts, covered
commissions, and the Agent's earnings and transaction sheet. Lead lists
accept an exact reference search inside the caller's existing scope. Public,
chatbot and client responses never carry it, because sequential numbers
reveal lead volume. Existing leads were numbered in creation order by a
batched, resumable migration. PostgreSQL checks cover the public form and
Agent creation paths, tolerant search, cross-Agent, cross-line and
cross-team denial, the money surfaces and the immutability guard; 833
related API tests passed locally and hosted CI passed the full API suite.
[Upstream #407](https://github.com/brollysolutions/client1/pull/407)
· [Mirror #107](https://github.com/vamshisaideep9/client1/pull/107)

**Public-site chatbot.** Visitors can open a floating assistant, answer guided
questions, browse published services or properties, and submit a callback
request. PostgreSQL assigns each saved inquiry a reference. Admin and the
assigned Telecaller can view its preferences through the linked lead. Insurance
choices follow catalogue publication. WhatsApp remains a human contact option.

The migration round trip, 52 focused API tests, two Playwright journeys,
and deterministic contract generation passed. Browser verification also covered
the narrow property contact bar and deferred loading of chat options.

The release follow-up patched the production Python lock and recorded the
existing attendance and scoped Sub Admin access rules in both inventories. The
frozen Python audit reported no vulnerabilities, and the focused API run
passed all 37 checks. The follow-up also records the two public chat routes
and the Admin-only platform policy branch in the security coverage tests.
The rollout target is `dev.dhanadhara.com`.
[Upstream #406](https://github.com/brollysolutions/client1/pull/406)
· [Mirror #106](https://github.com/vamshisaideep9/client1/pull/106)

**Website Content and public catalog.** Main Admin manages publishing and
revision restoration. Assigned Admins and Sub Admins can save and preview
website drafts. Public pages read published copy and FAQs, and the Knowledge
Sharing index reads published articles. Success stories and milestones are
available as editable About sections for client-supplied material.

Financial products retain the catalog controls for providers, forms and
publication, with editable public summaries and descriptions. Insurance
remains private pending the existing business confirmation. Public loan detail
pages retain enquiry, and Contact and the footer offer calling and WhatsApp.
Public property search combines sale, resale, or rent and lease with location,
budget, type, BHK, and area. Existing records and reviewed listing forms are
retained when a property type is retired.

The PostgreSQL migration round trip retained one head. Focused database
verification covered grant, revoke, draft privacy, revision restore, and public
property search. Property type edits are audited, and the catalogue and CMS
tables have entries in the access and business-line inventories. All 1,123 web
unit tests, four Playwright journeys, and the Linux production build passed.
The follow-up passed 37 API checks. Two exhaustive inventory checks reproduce
the same existing omissions on the base branch. The draft PRs track hosted
checks and the existing dependency audit failures.
[Upstream #405](https://github.com/brollysolutions/client1/pull/405)
· [Mirror #105](https://github.com/vamshisaideep9/client1/pull/105)

**Attendance follow-up.** The staff and management calendars show `CL` for
approved casual leave and `SL` for approved sick leave. A scheduled workday
with a missed check-out rolls to `A` at midnight IST. The system records the
closure time and credits zero worked minutes. Approved leave and on-duty
credit still apply. Successful punches play distinct check-in and check-out
chimes on Home and Attendance. The API adds an optional `leave_codes` field.
Twelve PostgreSQL attendance checks, four Playwright journeys and 1,122 web
unit tests passed. Contract regeneration was byte-stable.
[Upstream review branch](https://github.com/brollysolutions/client1/compare/main...feat/attendance-month-close)
· [Mirror #104](https://github.com/vamshisaideep9/client1/pull/104)

**Delivered for review — Officer roles and attendance policy:** Officer
labels, two distinct team types per manager and line, and the session-clock
workflow with midnight checkout, fractional LOP, scoped two-stage approvals,
regularizations, and explicit half-day sessions. Legacy policy and request
versions retain their original behavior. Slice 2 adds Main Admin provisioning
and management of scoped Sub Admin access. Team Manager, Media Sub Admin,
Account Manager, and Relationship Manager grants are evaluated per action and
business line. Legacy Sub Admins keep their current access until explicitly
transitioned. Existing team assignments drive attendance recommendations.
Slice 3 adds employment dates, line holiday calendars, and direct attendance
review outside work teams. The attendance calendar remains shared for dates
with a global holiday. A direct reviewer can reach only records in the assigned
line and uses the existing decision workflow. Slice 4 adds Main Admin
configuration for monthly accrual, carry-forward caps, days off inside a
leave request, and certificate thresholds per leave type. Slice 5 adds monthly
close and revision history in Staff attendance and Analytics.

Slice 1 was merged in [upstream #399](https://github.com/brollysolutions/client1/pull/399).
Slice 2 adds PostgreSQL coverage for pending activation, stale sessions,
cross-line payout and campaign restrictions, and assigned Agent activity.
The migration round trip and single-head check passed. All 1,122 web unit tests
and the desktop activation and mobile delegated-access browser journeys
passed. The remaining implementation is in the draft PR stack.
[Upstream #400](https://github.com/brollysolutions/client1/pull/400) ·
[Upstream #401](https://github.com/brollysolutions/client1/pull/401)

Slice 3's PostgreSQL authorization and calendar scenario and both attendance
browser journeys passed. Employment configuration is opt-in for existing
staff; a missing direct reviewer leaves the existing decision routing in place.

The monthly rules take effect on the first of a month. A qualifying
employment month earns the configured amount. Existing annual leave types
keep their annual balances and response shape. Certificate files are private
to the requesting employee and platform Admin reviewers. Approval fails while the certificate
is missing or expired. Scheduled cleanup retries storage deletion after
the configured retention window. PostgreSQL scenario, policy inventory,
single-head migration round trip, and generated contracts passed.
[Upstream #402](https://github.com/brollysolutions/client1/pull/402)

Slice 5 lets platform Admin close a completed IST month after pending
requests, open shifts, and scheduled rollover are resolved. Reopening requires
a reason and preserves the prior revision. Analytics and audited CSV show
recorded work, leave, sandwich charges, loss of pay, late days and absences by
business line. Focused PostgreSQL verification passed readiness, denied access,
closed-date protection, reopened corrections, and historical export.
[Slice 5 changes](https://github.com/brollysolutions/client1/compare/feat/attendance-leave-policy...feat/attendance-month-close)

**Implemented — Batch 6 attendance management web**

Shared image processing uses Pillow 13.0.0 for the attendance review stack,
including the JPEG and PNG certificate flow in the next slice.

Scoped roster, monthly attendance grid and review inbox are available to
managers. Platform Admin handles approval overrides, policy configuration,
holidays and CSV exports. The staff web slice is the parent branch.

**Implemented — Batch 6 staff web:** Home clock, monthly calendar and totals,
leave balance and requests, correction form, and request history. The API
parent is [upstream #396](https://github.com/brollysolutions/client1/pull/396)
and [mirror #97](https://github.com/vamshisaideep9/client1/pull/97).
Navigation and direct-route tests cover staff access for both business lines.

**Implemented — Batch 6 API:** attendance clock, effective-dated policy,
reviewed leave and corrections, rollover, roster and audited CSV. Focused
checks cover no-policy gating, concurrent check-in, overnight checkout,
current manager reach, preserved original punches and override history.
The platform-scope inventory explicitly covers the policy and holiday
metadata roles.

**Implemented — Batch 5 web:** minute-level contest controls and across-role
schedule display, versioned Admin editing, and Admin item award recording.
The API parent is [upstream #394](https://github.com/brollysolutions/client1/pull/394)
and [mirror #95](https://github.com/vamshisaideep9/client1/pull/95).

**Implemented — Batch 5 API:** minute-level IST contest windows, item awards and
versioned Admin edits. Covered by targeted contest and payout tests against
PostgreSQL with Redis and a migration round-trip. Participant and Admin UI
follows in the next slice. The current editor submits the existing all-day
cash defaults against the regenerated contract.
The hosted API run passed 2,926 cases and identified one stale policy
inventory entry from Batch 4. The inventory now covers that policy.

**Merged upstream — Batch 4: grouped commission payouts and transaction history**
(2026-11-20). API PRs
([upstream #392](https://github.com/brollysolutions/client1/pull/392),
[mirror #93](https://github.com/vamshisaideep9/client1/pull/93)).
Web branch `feat/batch4-commission-payouts-web` is stacked on `c3d09cc3`.

- One claim path handles single and grouped payouts for one Agent and line.
  Payout creation, commission claims and historical membership commit together
  before a standalone transfer can begin.
- Platform Admin can read pending Agent groups and the original covered items.
  Ledger search provides server-side filters, stable ordering, pagination and
  totals. The established ledger visibility applies. Payment trails are scoped
  to the owner and platform Admin. Agent deal data follows existing field rules.
- The migration backfills available live links and retains future membership
  through reversal and retry. Earlier payments whose links were already cleared
  keep the ledger details still available for those payments.
- Admin web groups pending commissions and reviews the selection and amounts
  before raising the payout. The payout review shows covered items. Users can
  search and filter transaction history with server totals and open individual
  payments. Existing Agent history continues to show the source deals.
- Web lint, typecheck and all 1,119 unit tests passed. Six changed and neighboring
  browser journeys passed together on synthetic routes. Additional neighboring
  development checks timed out during low memory. The production build and
  full local API check are still in progress.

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

**Delivered for review — Batch 3 API** (2026-11-20), branch
`feat/staff-specialty-routing-api`, baseline `78567697` after upstream #388/#389
merged. Scope: Admin-managed Telecaller loan specialty and independent routing
pools, task-confined staff name/code projection, own/Admin profile metadata and
dual-line team names. Existing assignments, sticky resubmit, staff profile locks
and contact privacy remain invariants. API/contracts precede the web slice.
Final evidence covers **all 2,920 collected API tests**, with no missing,
duplicate, skipped, errored or failed cases in the retained results. Four isolated
PostgreSQL/Redis groups cover 676/704/768/772 tests. A new bounded-retry test
initially fell outside the oldest 200 leads; its setup now gives the lead
priority and asserts visitation. Its entire file plus all unreached files pass
together (37 tests), retaining unchanged passing files. No single uninterrupted
full-suite pass is claimed. Deprecated 422 constants found earlier are corrected.
Ruff/format (645 files), one head `b7d9f1a3c5e7`, populated migration rollback/
re-upgrade preserving legacy rotation and both contract scripts pass. Compatible
web lint/typecheck, 1,113 units and the 118-page Node 22 build pass. Code/security
review has no outstanding actionable finding. [Upstream #390](https://github.com/brollysolutions/client1/pull/390) and
[mirror #91](https://github.com/vamshisaideep9/client1/pull/91) are open/mergeable
against their respective main branches at the same head. No percentage change.
Next: separate Batch 3 web delivery; Batches 4–6 remain unstarted.
Hosted shared-database verification passed 2,919 tests and found one fixture
assumption about the seeded Personal Loan label being unique. An earlier history
test deliberately duplicates that label, correctly invoking ambiguous fallback.
The public-capture test now uses a unique product. The duplicate-label failure
was reproduced locally; the corrected whole routing file passes all 20 tests
in that same database, with Ruff/format passing and runtime/contracts unchanged.
Final retained local coverage remains complete; hosted verification needs a
fresh run. Secret scan passed, but Python dependency audit failed with 63
advisories in four unchanged locked packages; Node audit was not reached.
No allowlist, bypass or dependency change was made.
Migration rollout must quiesce assignment and update API/single scheduler together.
Downgrade removes optional specialty/new-pool history; legacy all-pool rotation
survives, and application rollback must support the retained audit enum action.

**Merged upstream — Batch 2: Agent leads (web slice)** (2026-11-20; CS-028),
branch `feat/agent-lead-intake-web`, stacked on API `e70b18c3`:
[upstream #388](https://github.com/brollysolutions/client1/pull/388),
[mirror #89](https://github.com/vamshisaideep9/client1/pull/89).
The email/property intake, local spreadsheet workflow, resubmission filters/badges,
approved commission display, proposal/review and editable suggestion are complete;
[Upstream #389](https://github.com/brollysolutions/client1/pull/389) merged as
`78567697`. [Mirror #90](https://github.com/vamshisaideep9/client1/pull/90)
remains open against `main`, refreshed to the merged history and independently
rechecked while continuing Batch 3.
No completion-percentage change.

Web lint/typecheck and 1,113 unit tests (153 files) pass. The Node 22 Alpine
production build generates all 118 pages; all eight font hashes match the prior
artifact. Restacking changes no runtime file relative to verified candidate
`2010d74a` and inherits the final API/contracts unchanged. Fresh post-restack
changed-test lint/typecheck pass. The final combined production-browser run is
**11 passed**, exit 0, 3.1 minutes, using synthetic API mocks. The email-only test
waits for DOM readiness and retains its exact request assertion after an earlier
full-load timeout with the form already rendered. There are 36 distinct passing
new/neighboring journeys across segmented runs, not a final combined 36-test pass.

Security/design review covers hidden-note preservation, formula-safe bounded
spreadsheets, generated contract consumers, mobile result cards and the embedded
commission error/retry without an unrelated product save. Six synthetic screenshots
and evidence are in `apps/web/e2e/review/agent-lead-intake/README.md`.
Hosted CI was unavailable at Batch 2 delivery: the upstream PR had no check runs; all three mirror
Actions jobs are blocked before startup by billing/spending restrictions (verify
had zero steps). GitGuardian was neutral. The next priority at that delivery was
Batch 3 API, now in progress above; Batches 4–6 have not started.

Status: **Derived living implementation ledger**

**Merged upstream — Batch 2: Agent leads (API slice)** (2026-11-20; CS-028;
client-reported), branch `feat/agent-lead-intake-api` built on merged Batch 1.
PR [#388](https://github.com/brollysolutions/client1/pull/388), mirror [#89](https://github.com/vamshisaideep9/client1/pull/89), both against `main`.
Both repository/base/head identities were independently checked; no
requirement-percentage change.

- Final frozen candidate `5c5c4467` passes **2,884 API tests, zero failed,
  errors or skipped**, in 6,276.70 seconds (exit 0), using fresh synthetic
  PostgreSQL data, Redis and `CI=1`. Docker exit, command result and JUnit
  independently agree. API tree: `250ed0078b10be2487c667a1345a4cbb3cbf6336`.
  All 640 API files pass Ruff/format; one Alembic head `a6c8e0f2b4d6`.
- Final policy correction: Sub Admins read approved rates and their own
  workflow rows only; eligible loans/both-line TC/Employee reads are approved-
  only. Any recorded checker differs from its maker. Direct Admin entry has
  no fabricated reviewer/timestamp and records `admin_standalone`; the Agent
  approval date falls back to creation time. Final focused correction: 29
  passed; operational/classification/RLS/route coverage: 28 passed. The populated
  real-trigger downgrade/upgrade leaves all 28 rate rows identical, preserving
  terms, status, version, timestamps and genuine distinct reviews.
- Lead email/deletion, original-backfill compatibility, sticky resubmission,
  bulk intake and rates passed the 189-test targeted gate before the policy
  correction, then the full final suite above. Top-level/nested email share
  one owned key; conflicting input is rejected. The legacy name/null-
  requirement notes-clear respects ownership and preserves email/interests.
  Deletion erases the deleted person's active/historical lead email while
  preserving third-party prospects; its migration up/down/up passes.
- Both contract scripts pass with no drift. The final policy correction only
  changes an operation description; all schemas, paths, auth and request/
  response shapes remain unchanged. Web lint/typecheck, 1,106 unit tests and
  the Node 22 Linux production build (116 pages) pass for the unchanged web
  runtime. Safe script regressions: 102 distinct passes, including Linux
  reruns resolving the three Windows platform skips.
- Earlier full runs are not substituted for the final result: `9a60ded9`
  had 2,865 passes / three stale assertions, now fixed without weakening the
  guards; the superseded follow-up was intentionally interrupted after
  1,144 passes (exit 2) for the original-brief policy correction.
- Review/security: no remaining actionable finding. Historical limit: the
  original backfill attributes known fields by recorded Agent origin, so
  already-claimed pre-ledger rows can retain earlier merged input with that
  descriptor. No per-key acceptance/claim audit proves their authorship; the
  regression verifies the actual backfill and subsequent claims. Current/new
  claims remain isolated. This inherited limit is explicitly disclosed.
- History alignment: Batch 1 merged upstream as `5c785a77`; mirror #88
  was fast-forwarded to that merged history. Rebasing the unpublished API
  branch changed no tracked files (full tree `7637e607` before/after);
  the API and contract fingerprints remain identical to the passing
  candidate. Hosted CI is tracked separately on each PR and is not part
  of the local passing-check claim.
- Next: Batch 2 web. The session stops after Batch 2 as requested; Batches
  3–6 resume in a new session.

- Lead form fields (`requirement.email`, `requirement.property_type`) and
  the per-role requirement allowlist as described in
  `implementation-plan.md` (Batch 2). Role matrix tests in
  `test_agent_lead_requirement_keys.py` (owner Agent, claiming Agent,
  assigned / other Telecaller, Employee, Client, Admin) pass; the
  neighbouring lead suites (Agent, Telecaller, Admin assign / release,
  ownership, Employee, assignment, leads RLS, facets, history, team
  manager) 231 passed.
- Sticky resubmission and resubmit visibility (migration `c2e4a6b8d0f1`,
  up / down / up on the scratch database): new
  `test_agent_lead_sticky_resubmit.py` 9 passed (returns to the last
  Telecaller with the cursor unmoved; falls back when they are inactive or
  deleted; off-line Telecallers never qualify, dual-line ones do; a lead
  the pool already reassigned keeps its Telecaller; expiry, stale repair
  and Admin release record the cleared assignee; the trigger refuses the
  three forged writes; Telecaller and Admin reads show the count). With
  the expiry system test and the Agent, Telecaller, Admin assign / release,
  assignment, requirement-key and leads RLS suites: 165 passed.
- Bulk lead submit (enum migration `d3f5b7c9e1a2`): new
  `test_agent_lead_bulk.py` 25 passed (mobile normalisation table,
  per-line requirement matching and ambiguity, dry run creates and records
  nothing, mixed created / duplicate / invalid / in-file / already
  introduced / own-expired rows with recorded attempts and a counts-only
  audit, a failing row leaves the others committed, wrong-line
  requirements invalid, more than 200 rows / unknown columns 422 without
  using the budget, per-Agent submit and dry-run limits, non-Agents 403);
  with the Agent, refinements, eligibility, requirement-key, sticky and
  audit-log suites 153 passed.
- Per-product commission rates (migration `e4a6c8d0f2b3`, up / down / up on
  the scratch database): new `test_commission_rates_api.py` 19 passed
  (propose → pending with the Admin fan-out, approve with checker name and
  maker notification, supersede, Admin direct entry approved at once with a
  waiting proposal kept, reject needs a note, the maker cannot check even
  with an Admin token, own proposal replaced / another's blocked, withdraw
  by the maker only, staff routes refuse line Admins / Agents / Clients /
  Telecallers / anonymous, input validation and loan products only, loans
  Agent sees approved rates of active products only and a real-estate
  Agent none, absent from public catalogue / loan-type / Client reads,
  suggestion maths table, eligible-deal pre-fill for percent, no-rate and
  property rows) and `test_commission_rates_rls.py` 4 passed (read matrix
  for platform / line Admin, Sub Admin, loans / real-estate Agent,
  Telecaller, Employee, Client and anonymous; maker-only pending inserts;
  maker-only withdrawal, column grant, no delete; CHECK, trigger and
  unique indexes on the bypass session). Ledgers updated (business-line
  classification, Admin coverage, platform-scope policy); with the
  commission, commission RLS / payout, loan configuration, financial
  product, notification, platform-scope, classification, coverage, RLS
  coverage and route-authorization suites: 142 + 42 + 51 passed.
- Contract: `./scripts/generate-openapi.sh` and
  `./scripts/generate-client.sh` (openapi-typescript 7.13.0) regenerated
  `packages/contracts`; the only removed lines are the two extended enums.
  `apps/web` type-only follow-ups for the regenerated schema: label / icon
  entries for the six new audit actions and two notification types, and
  the two test fixtures that build full lead rows. `pnpm typecheck` and
  `pnpm lint` pass; the touched dashboard / Telecaller unit tests 95
  passed.
- Evidence (2026-11-19, `python:3.13.14-slim-trixie` container on
  `client1_default`, scratch database migrated to head): new
  `test_agent_lead_requirement_keys.py` plus `test_agent_api.py` and
  `test_agent_dashboard_refinements.py` 74 passed;
  `test_lead_detail_ownership_api.py`, `test_lead_eligibility.py` and
  `test_lead_auto_assignment.py` 56 passed.

**In review — Batch 1: UI fixes (web)** (2026-11-19; client-reported;
PR [#387](https://github.com/brollysolutions/client1/pull/387), mirror
vamshisaideep9/client1#88), branch `fix/dialog-autoclose-and-mobile-hover` from
`upstream/main` `e4d7c40e`. No requirement-percentage change.
- Upstream #387 merged on 2026-11-20. Mirror #88 remains open and now
  carries the merged main history `5c785a77` after a verified fast-forward.
- Dialog auto-close root causes, mobile hover gating, Telecaller greeting
  and PAN-card name copy as described in `implementation-plan.md`
  (Batch 1: UI fixes).
- Reproduction (Playwright, `pnpm dev` on port 3167, mocked API, Sub Admin
  New contest form with typed values): clicking the form's own error toast
  closed the dialog and lost the input; clicking the overlay closed it; a
  401 followed by a `/auth/refresh` 500 signed the user out to `/`. A 401
  followed by a successful refresh, `visibilitychange` / `focus` events and
  choosing a Select option by touch left the same dialog node mounted.
- Evidence (2026-11-19, this branch): `pnpm lint` and `pnpm typecheck`
  pass; `pnpm test` 1106 passed (150 files; new `components/ui/dialog.test.tsx`
  for `preventOutsideClose`, `isRefreshRejected` cases in `lib/auth.test.ts`,
  `features/telecaller/telecaller-home.test.ts`). Playwright against
  `pnpm dev` (port 3167, mocked API), 49 passed: new
  `dialog-persistence.spec.ts` 4 (overlay and error-toast clicks keep the
  typed contest form, Esc and Close still close it, a read-only detail
  dialog still closes outside, a refresh 503 keeps the page and form, a
  refresh 401 still signs out to `/`; tests 1 and 3 fail with the two fixes
  reverted), `profile-menu-touch.spec.ts` 2 (tap opens and the menu stays
  open at 390 px — fails without the fix; mouse hover still opens it),
  `register-pan-name.spec.ts` 1, `telecaller-home-greeting.spec.ts` 1,
  `settings-by-role.spec.ts` 6 (PAN wording for Clients only), plus
  `contests-admin` 2, `contests-participant` 4, `contact-change` 10,
  `sub-admin-teams` 6, `telecaller-request-workspace` 4,
  `payout-gateway-simulator` 3, `staff-shell-quick-wins` 6.

**In progress — Batch G PR 5: participant contests, home card and team
progress (web)** (2026-11-17; CS-027), branch
`feat/batch-g-contests-participant-web` stacked on G4. Web only; the last
slice of the last batch; no requirement-percentage change.
- Participant page, home card, My team panel and navigation as described in
  `implementation-plan.md` (Batch G5).
- Evidence: `pnpm typecheck` and `pnpm lint` pass; `pnpm test` 1095 passed
  (new `lib/contest-rules.test.ts`: progress rows with the at-most limit
  and money totals, connect rate needing the minimum calls; navigation
  lists updated); Playwright against `pnpm dev` (port 3167, mocked API):
  new `contests-participant.spec.ts` 3 passed (Agent home card, grouped
  list, contest page with progress bars, at-most row, leaderboard with
  hidden names / amounts, 390 px without overflow; team member sees only
  their contribution; managing Sub Admin's team contests with member
  contributions, 390 px without overflow) and `contests-admin.spec.ts` 2
  passed. Design review (light / dark, 1440 / 390 px): unmet progress bars
  were navy on the dark surface (now the link token), the contest page now
  carries the contest's title and dates, and phones show the leaderboard
  before the rules.
- Security review fix (MEDIUM, client-side path traversal): the participant
  page uses `?contest=` only when it is a canonical UUID and otherwise shows
  the list; links encode the id. New Playwright case: `..`,
  `../../admin/users`, an encoded and a suffixed value each show the list
  and request nothing under `/api/v1/my-contests/` or `/api/v1/admin`.
- Final stack evidence (2026-11-17): `pnpm test` 1098 passed (148 files);
  Playwright `contests-participant.spec.ts` 4 passed and
  `contests-admin.spec.ts` 2 passed against `pnpm dev`; `pnpm build` in
  `node:22-alpine` (clean `--frozen-lockfile` install, retried after
  registry network errors) passed, exit 0, 116 static pages. Full API suite
  (python:3.13.14-slim-trixie, fresh database migrated to head, 1 h 21 min,
  API as of `b9d9d892`): 2778 passed, 3 failed — the three failures already
  known on `main` (`test_client_loan_copy_migration::test_single_alembic_head_includes_this_revision`,
  `test_public_banners` / `test_public_properties`
  `::test_response_omits_internal_fields`); no new failure. After the three
  later API review fixes, every contest suite plus ledgers, retention purge
  and payout-link reconcile: 111 passed; migrations `f6b8d0a2c4e7` ↔ head
  round-tripped twice. PRs: upstream #382–#386, mirrors
  vamshisaideep9/client1#83–#87; #382–#385 merged to `main` (`12a1f2cf`),
  which is merged into this branch.

**In progress — Batch G PR 4: Sub Admin contests and Admin contest
approvals (web)** (2026-11-17; CS-027), branch
`feat/batch-g-contests-admin-web` stacked on G3. Web only; consumes the
G1–G3 contracts; no requirement-percentage change.
- Pages, form, review desk and prize actions as described in
  `implementation-plan.md` (Batch G4); `lib/contests-api.ts`,
  `lib/contest-form.ts`, `lib/contest-rules.ts`,
  `features/contests/*`; nav and route rules; form-surface registry
  entries; the contact-change spec's placeholder password replaced.
- Evidence: `pnpm typecheck` and `pnpm lint` pass; `pnpm test` 1093 passed
  after registering the two new form surfaces (new
  `lib/contest-form.test.ts`: reference example in paise, at-most needs
  at-least, threshold needs a target, metrics by audience, team prize
  shape, round trip, rule wording); Playwright against `pnpm dev` (port
  3167, mocked API): new `contests-admin.spec.ts` 2 passed (Sub Admin draft
  with the at-most error, POST body in paise, submit, 1440 / 390 px without
  overflow; Admin approve, team winners with the member-minimum exclusion,
  mark paid), `contact-change.spec.ts` 10 passed.
  `dashboard-navigation.spec.ts` needs a live API (`apiRequestContext` to
  :8000) and was not run here.
- Design review (light and dark, 1440 and 390 px screenshots of the review
  desk, form and rules dialogs): the three contest dialogs were capped by the
  dialog's default `sm:max-w-lg`, which clipped the winners table and dates;
  they now widen at `sm` and up. "1 winners" pluralised. Specs re-run: 2
  passed.
- Security review fix (automated commit review, MEDIUM, client-side path
  traversal): ids that reach API paths come from links (`?contest=`), so
  `lib/contests-api.ts` now accepts only canonical UUIDs (`isContestId`)
  and encodes every id; a crafted id returns a 400-shaped error without any
  request. The Sub Admin and Admin views and the page redirect ignore a
  non-UUID `?contest=`. New `lib/contests-api.test.ts`: 3 passed (guard,
  no request for `..` / `../../admin/users` / encoded / suffixed ids, valid
  paths).

**In progress — Batch G PR 3: contest finalization and prizes (API)**
(2026-11-17; CS-027), branch `feat/batch-g-contests-awards` stacked on G2.
API, regenerated contracts and two web type labels; no migration (the
`contest_reward` labels came with G1); no requirement-percentage change.
- Admin cancel / recalculate / finalize, Agent prize payouts through the
  Payouts maker-checker (`contest_reward`, never approval-free, one per
  result, budget cap), payout hooks and reconciliation, staff mark-paid, and
  the generic payout create refusing contest prizes — see
  `implementation-plan.md` (Batch G3).
- Evidence (same container and scratch database): `ruff` passes; new
  `test_contest_awards_api.py` (top N with a tie at the cut-off, maker and
  Sub Admin refused, recalculate then finalize, winner notifications,
  finalized is terminal; Agent payout created pending approval with the
  result's amount / recipient / key, second request 409, maker cannot
  approve, second Admin approves and the mock settle marks the result paid
  with a `contest_reward` ledger row; rejected payout frees the prize,
  reconciliation idempotent, generic create of `contest_reward` 422; team
  manager / member prizes with the member minimum, staff prize refused for
  Payouts, mark-paid refused for the recipient, audited, second mark 409;
  budget cap drops a crossing tie group; Admin cancels a live contest the
  maker cannot; batch security review: the retention purge of a de-linked paid contest prize payout and its ledger row succeeds and the result keeps its prize; a reference with an account number is 422): 7 passed after the review. Web `pnpm typecheck` passes.

**In progress — Batch G PR 2: contest scoring, lifecycle job and standings
(API)** (2026-11-17; CS-027), branch `feat/batch-g-contests-scoring`
stacked on G1. API, migration `b9e1a3c5d7f0` (security fix) and
regenerated contracts; no requirement-percentage change.
- Scoring, winner rules, lifecycle job, participant pages and Admin
  standings as described in `implementation-plan.md` (Batch G2);
  `services/commissions.py` exposes the commission-eligibility predicates
  it already used, shared with Agent contest credit.
- Batch security review (MEDIUM, credit steering): Telecaller credit also
  needs a call by the current holder on the lead at or before the stage
  time, so a manager reassigning an already-counted lead near the end moves
  no credit (tests: no call, a call after the stage, a call before it).
- Security review fix (MEDIUM, prize manipulation; see the plan): Employee
  credit needs a task completed at or before the case's stage time, task
  activity uses the new database-stamped `tasks.completed_at`, and a team
  managed by the contest's maker takes no part. New tests: a task created
  after the counted stage, an open task, and a task completed before the
  stage (only the last earns credit); on time judged by `completed_at`
  although `updated_at` is later; a request session cannot backdate the
  completion and it never moves once set; the maker's own team is left out.
  Migration downgrade to `a8d0f2b4c6e9` and upgrade to head pass.
- Evidence (same container and scratch database): `ruff` passes; new
  `test_contest_winners.py` (ranking ties, threshold, top N cut-off ties,
  zero results, budget cap groups, team member minimum, at-most and
  connect-rate targets), `test_contest_scoring.py` (Agent loans with true
  amount recomputed live, filters and the at-most rule; sanctioned stage
  excludes rejected cases and applies per-case bounds; Agent real estate by
  category, city and stage with listing-price fallback; eligibility by
  tenure, KYC, line and status; Telecaller credit follows the current
  assignee, calls / connect rate / follow-ups kept; Employee tasks, on-time
  and site visits by completion time and the case-credit rule; completion
  stamping; team union, member contributions and the maker's team left
  out),
  `test_contest_lifecycle.py` (IST midnight boundaries, idempotent go-live
  and end, one notification, snapshot rows, overdue contest in one tick,
  approval on the start day, job registration) and
  `test_my_contests_api.py` (visibility, minimal leaderboard keys, hidden
  names / amounts, team member vs manager views, Admin standings guard):
  25 passed after the fix.

**In progress — Batch G PR 1: contest model, migration, criteria grammar,
authoring and review (API)** (2026-11-17; CS-027), branch
`feat/batch-g-contests-model` from `upstream/main` `9f2c479f` (Batches A–F
merged). API, migration `a8d0f2b4c6e9` and regenerated contracts; no
requirement-percentage change.
- Model and migration as described in `implementation-plan.md` (Batch G1):
  `contests`, `contest_results` (RLS enabled and forced, business-line
  immutability triggers, consistency CHECKs incl. maker ≠ checker; payout links `ON DELETE SET NULL` after the batch security review found that `RESTRICT` would block the 7-year retention purge), five
  loan / deal stage markers stamped once by
  `services/loan_applications.py` / `services/property_deals.py`, enum
  labels for `contest_reward` and the contest audit / notification values.
- `schemas/contests.py`: version-1 grammar (`loans` | `real_estate`,
  `activity`, `eligibility`), definition rules (line- and
  audience-mismatched dimensions refused, at-most needs at-least, connect
  rate needs minimum calls, metric fits audience and criteria, threshold
  needs a target, team prize shape, budget cap ≥ one prize, ≤ 366 days).
- `/api/v1/contests`: Sub Admin create / edit (draft or rejected → draft) /
  submit (start date not passed) / withdraw / cancel / delete (draft);
  Sub Admin and platform Admin list (status, audience, line, search, mine)
  and read; platform Admin approve / reject, refused for the maker's own
  account (403) and for line-scoped Admins.
- Ledgers: classification and Admin coverage add `contests`,
  `contest_results` and `pincodes` (missing since CS-026, which made the
  two "every mapped table" tests fail on `main`); platform-scope policy
  ledger adds both select policies as documented Sub Admin exceptions.
- Evidence (python:3.13.14-slim-trixie on `client1_default`, scratch
  database `app_gcontests` migrated to head, Redis index 13): migration
  downgrade to `f6b8d0a2c4e7` and upgrade to head pass, single head;
  `ruff check` and `ruff format --check` pass; new
  `test_contest_criteria.py`, `test_contest_stage_markers.py`,
  `test_contests_api.py`, `test_contests_rls.py` plus the platform-scope,
  classification, Admin coverage, route-authorization and RLS-coverage
  ledgers: 63 passed; loan / deal progress, loans / deals RLS and
  business-line contract regressions: 88 passed.

**Done — Batch F PR 3 (merged as part of `9f2c479f`): profile pincode, "Use my location" and
campaign place targets (web)** (2026-11-17; CS-026; PR
[#381](https://github.com/brollysolutions/client1/pull/381), mirror
vamshisaideep9/client1#82),
branch `feat/batch-f-location-web` stacked on Batch F PR 2. Web only;
consumes the F1–F2 contracts; no requirement-percentage change.
- Profile (`components/profile/pincode-field.tsx` inside
  `optional-profile-fields.tsx`, so the registration profile step and Client
  Settings): numeric Pincode field; a complete pincode is looked up and its
  place shown ("Area, District, State"; unknown pincodes may still be
  saved); "Use my location" calls `getCurrentPosition` once (low accuracy,
  `maximumAge: 0`), POSTs the position to `/pincodes/nearest` and fills the
  suggested pincode — saved only with the profile; copy says the position is
  not stored; GeoNames CC BY 4.0 credit. `lib/pincodes.ts` holds the
  helpers; `lib/auth.ts` maps `pincode`/`place` and sends `pincode`.
- `Permissions-Policy`: `geolocation=()` → `geolocation=(self)` (same origin
  only; frames still blocked).
- Personalization card: a separate "Offers for your area" checkbox (the
  CS-008 location consent, given through `PUT
  /personalization/location/consent` with no position and withdrawn through
  `DELETE /personalization/location`; disabled while personalized content is
  off); the legacy saved-point notice shows only when a point exists.
- Sub Admin audience (`audience-rule-fields.tsx` + `place-targets.tsx`):
  "Pincodes and cities" for Clients-only audiences — pincode list with
  format check and chips, city picker (`SearchableSelect`, now with
  `disabled`) from `/pincodes/districts`; choosing Agents clears them; the
  rule is version 2 only when they are used; summary counts cities and
  pincodes.
- Privacy notice: pincode and place-name source, one-time device location
  (not stored), area offers only with both personalized content and
  "Offers for your area" on, GeoNames credit; dated
  17 November 2026. Flagged for legal review.
- Evidence: `pnpm lint` and `pnpm typecheck` pass; `pnpm test` 1083 passed
  (145 files, incl. new `lib/pincodes.test.ts` and extended profile,
  audience, auth and security-header tests, two surfaces added to the form
  registry); Playwright against `pnpm dev` (port 3157, mocked API, mocked
  geolocation): new `pincode-location.spec.ts` 6 passed (typed pincode →
  place, unlisted pincode, one-time location fills the pincode with the
  position only in a POST body and nothing saved until Save, then only the
  pincode saved, `Permissions-Policy: geolocation=(self)`, 1440 / 390 px with
  no overflow; malformed pincode refused; "Offers for your area" consent
  PUT/DELETE without a position; Sub Admin pincode/city targets 1280 / 390
  px), and `settings-by-role`, `registration-profile`, `contact-change`,
  `security-headers`, `banner-cta-and-offers`: 22 passed, 2 skipped
  (pre-existing skips). `pnpm build` in `node:22-alpine` (clean
  `--frozen-lockfile` install): passed, exit 0 (114 static pages).

**In progress — Batch F PR 2: audience rules version 2 (API)** (2026-11-17;
CS-026; PR [#380](https://github.com/brollysolutions/client1/pull/380), mirror
vamshisaideep9/client1#81), branch `feat/batch-f-audience-v2-api`
stacked on Batch F PR 1. API, migration `f6b8d0a2c4e7` and regenerated
contracts; no requirement-percentage change.
- Grammar (`schemas/personalization.py`): version 1 or 2; version 2 adds
  `pincodes` and `cities` ({district, state}); both need a Client-only
  audience and fail closed in version 1; storage keeps version 1 for rules
  without them.
- Matching (`services/personalization.py`): circles, pincodes and cities are
  one "where" dimension; the Client's profile pincode gives the pincode, city
  and circle point, ahead of a legacy coarse point, read only while both
  personalized content and the location consent are on; revoking either
  stops all location matching; Agents and staff never match location
  targets.
- Location consent without a point (security review finding on the first
  F2 commit — profile pincode was used with personalization consent alone —
  fixed before ship): migration `f6b8d0a2c4e7` relaxes CHECK
  `location_consistent` (consent needs a consent time; a point is complete or
  absent; downgrade withdraws point-less consent); `PUT
  /personalization/location/consent` (Client only; 409 without personalized
  content or a profile pincode; idempotent; auth event `{"enabled": true}`
  only); `DELETE /personalization/location` still revokes; the 30-day purge
  only touches rows with a point.
- Authoring: banner/offer create and update validate every pincode and city
  against the list (422 naming the unknown ones) and store the list
  spelling. `GET /api/v1/pincodes/districts` (signed in; shared lookup
  budget; private cache) feeds the campaign form's city picker.
- Evidence (python 3.13 container, scratch database): new
  `test_audience_rules_v2.py` (version-1 parse/store/match unchanged,
  version-2 round trip and minimal stored version, 12 invalid rules refused,
  caps, pincode/city/one-dimension/consent matching, end to end: profile
  pincode targets only after consent, another pincode keeps the city but
  loses the pincode and 5 km circle, revoking consent stops it, profile
  pincode beats a valid coarse point, offer and banner authoring refuse
  unknown places and canonicalise cities, district list) with
  `test_pincodes_api.py`: 84 passed. With banner, offer, campaign-media,
  personalization, public-campaign, CMS-activation and coverage modules
  (before the consent fix): 309 passed, 1 failed —
  `test_public_banners.py::test_response_omits_internal_fields` (expects no
  `youtube_video_id` / `video_url`; a known failure on `main`, unrelated).
  Consent fix: `test_audience_rules_v2.py` (now with the both-consent end to
  end, consent endpoint, CHECK and purge cases) with personalization API /
  RLS / rules, account deletion, retention purge and coverage: 110 passed;
  migration `f6b8d0a2c4e7` down (3 point-less consent rows withdrawn) and
  up again clean, one head. The full API suite was started on the stack and stopped
  deliberately (no failure up to 13 %) to free the machine; the plan requires
  it only before the last slice of E and G. Ruff clean; contracts
  regenerated; web `pnpm typecheck` passes.

**In progress — Batch F PR 1: pincode reference data, profile pincode and
lookups (API)** (2026-11-17; CS-026; PR
[#379](https://github.com/brollysolutions/client1/pull/379), mirror
vamshisaideep9/client1#80), branch
`feat/batch-f-pincode-api` stacked on Batch E PR 4. API, migration and
regenerated contracts; no requirement-percentage change.
- Data: `pincodes` seeded by migration `e5a7c9b1d3f6` from
  `apps/api/app/data/pincodes.csv.gz` — GeoNames India postal codes
  (CC BY 4.0, retrieved 2026-11-17, `IN.zip` SHA-256 `9d607ef6…6db5e`),
  normalised to one row per pincode (19,238 rows, all with a centroid;
  212,551 bytes gzip). The Department of Posts file on data.gov.in (GODL)
  could not be downloaded without an API key. Licence, attribution, changes
  and rebuild steps: `apps/api/app/data/SOURCES.md`;
  `scripts/build_pincode_reference.py` reproduces the file byte for byte.
- Profile: `auth_users.pincode` (CHECK, no FK); `/auth/me` adds `pincode`
  and `place` (area, district, state from the list, null if unlisted);
  `PATCH /auth/me` saves/clears it for Client, Agent and Admin; deletion
  clears it.
- Routes: `GET /api/v1/pincodes/{pincode}` (any signed-in role; 404
  unknown, 422 malformed; 120 lookups/hour/account; private cache) and
  `POST /api/v1/pincodes/nearest` (Client, Agent, Admin; India bounding box,
  NaN/Infinity/extra fields refused; nearest centroid within 100 km or 404;
  10/hour/account; no-store). The position is matched against an in-memory
  centroid grid, so it never reaches a query, log, audit row, auth event,
  Redis key or table.
- Evidence (python 3.13 container, scratch database; `alembic upgrade head`
  → `downgrade -1` → `upgrade head` clean): new `test_pincodes_api.py`
  (seed checksum vs SOURCES.md, one valid row per pincode, malformed seed
  rows refused, table seeded, loader idempotent and self-repairing, api_user
  read-only, lookup auth/found/unknown/malformed/roles/budget, nearest equals
  a brute-force Haversine scan on 309 positions, pincode + place only,
  far-off 404, out-of-box/NaN/Infinity/extra fields 422, staff 403,
  Agent/Admin allowed, budget, coordinates absent from logs, auth events,
  audit, Redis and the account, profile save/derive/keep/clear, unlisted
  pincode kept without place, validation, DB CHECK, staff 403) with
  `test_update_me.py`, `test_delete_account.py` (pincode now erased),
  `test_profile_schemas.py`, RLS coverage and route-authorization coverage:
  128 passed; the whole `auth/` directory, personalization API + RLS,
  contact-change self-service + staff, Admin users and `system/`: 463
  passed. Ruff check/format clean; one Alembic head; contracts regenerated
  (additions only); web `pnpm typecheck` passes on them.

**In progress — Batch E PR 4: mandatory email and contact changes (web)**
(2026-11-17; CS-025; PR
[#378](https://github.com/brollysolutions/client1/pull/378), mirror
vamshisaideep9/client1#79), branch `feat/batch-e-contact-change-web` stacked on
Batch E PR 3. Web only; consumes the E1–E3 contracts; no
requirement-percentage change.
- Registration: after the phone code, a "Verify your email" step (email →
  code → the upgraded registration token) when the server requires it; the
  step indicator shows it only then. The optional email field on the profile
  step is gone (PATCH no longer accepts email).
- Blocking step: `/add-email` (auth layout; sign-out available) verifies the
  address on file or, for Clients/Agents/Admins, adds another with password +
  code; staff may only verify the Admin-set address or open a contact-change
  request. `middleware.ts` sends `/dashboard/*` to `/add-email` while the
  non-authoritative `email_required` cookie (set from the tokens and kept in
  step with `/auth/me` by the dashboard guard) is present and covers
  `/add-email` with the login redirect; `DashboardRouteGuard` redirects on
  `me.emailRequired`.
- Settings: "Phone and email" card (`contact-details-card.tsx`): Change
  phone / Change email (`contact-change-dialog.tsx`: password → current code
  → new value → new code; a full navigation to `/login?changed=…`, whose
  notice explains every device was signed out), Add / verify email
  (`add-email-form.tsx`, shared with `/add-email`), resume or cancel an
  unfinished change; staff get "Request a contact change"
  (`staff-contact-request-dialog.tsx`) and a pending notice with Withdraw;
  everyone gets "Lost access to your number? Recover your account" →
  `/change-mobile`. The profile form no longer shows email/mobile inputs;
  staff's read-only profile keeps names. `settingsForRole` adds
  `contactChange: "self" | "request"`.
- Admin: the support-tickets queue section is now "Contact change requests":
  staff requests (`staff-contact-requests.tsx`: current → requested value,
  "changed since" flag, Review with password, Approve and apply or Reject with
  a PII-free reason) above the existing two-Admin "Lost number" reviews; a
  "Contact history" dialog (`contact-history-dialog.tsx`: old → new, method,
  proof category/reference, approver, time; noted as audited) on each staff
  request, in the lost-number review and in the account dialog on Users.
- Privacy notice (`components/help/privacy-content.tsx`, public and
  dashboard): email collected and code-verified; contact change history
  recorded, kept for the life of the account, platform Admins only, erased
  with the account; how to change phone/email. Flagged for legal review.
- Evidence: `pnpm lint` and `pnpm typecheck` pass; `pnpm test` 1076 passed
  (144 files, incl. new `lib/contact-change.test.ts`, extended middleware,
  settings-by-role and auth tests, four forms added to the form-surface
  registry); Playwright against `pnpm dev` (port 3141, mocked API): new
  `contact-change.spec.ts` 10 passed (client phone change 1440 / 390 px,
  Add email without a verified one, staff request 1280 / 390 px, blocking
  add-email step 1440 / 390 px, registration email step, Admin approval and
  contact history 1365 / 390 px; no page overflow), with settings-by-role and
  registration-profile passing; `dashboard-navigation` and `personalization`
  need a live API on :8000 and three `dashboard-refinement` checks fail the
  same way on the E3 base. `pnpm build` passes in `node:22-alpine`. Full API
  suite on the stack: see Batch E PR 3 (no new failure after its two fixes).

**In progress — Batch E PR 3: staff contact-change requests and one-Admin
approval (API)** (2026-11-17; CS-025; PR
[#377](https://github.com/brollysolutions/client1/pull/377), mirror
vamshisaideep9/client1#78), branch `feat/batch-e-staff-requests-api`
stacked on Batch E PR 2. API and regenerated contracts; no migration; no
requirement-percentage change.
- Staff (Telecaller, Employee, Sub Admin incl. managers): `POST
  /auth/contact-change/requests` (field, new value, current password; same
  budgets, login lock, one-change rule and pre-checks as self-service) sends a
  code to the new value; `requests/verify` moves it to `pending_approval` for
  `CONTACT_CHANGE_REQUEST_EXPIRE_DAYS` (7), audits `contact_change_requested`
  and notifies every active Admin; `requests/resend`; withdraw through the
  shared `cancel`. These three admit an account still owing the email step,
  so an employee whose Admin-set address is wrong can fix it through an
  Admin. Clients, Agents and Admins get 403 (they self-serve).
- Admin: `GET /admin/contact-change-requests` (platform Admin; live Admin
  profile re-checked; `private, no-store`) lists pending requests oldest
  first with name, role, field, live current value, requested value and a
  "changed since" flag; `/{id}/approve` (password re-entry sharing the login
  lock) applies it exactly like a self-service change (session version,
  refresh tokens, push, history `admin_approved` with the approver, audit
  `contact_changed` by the Admin, notices; an Admin-set address that was
  never verified is not recorded as a previous email); `/{id}/reject` (password, PII-free reason
  as in the lost-number flow) notifies the requester and audits
  `contact_change_rejected`. The requester's own account can never be
  decided by them (409); expired requests leave the queue.
- Evidence: new `test_contact_change_staff.py` (13: phone change for each
  staff role with one Admin, sessions ended, history with approver, audit
  trail; email request clears the email step for an enforced employee;
  Admin cannot file or decide their own; wrong password and a forged Admin
  token without a live profile refused, Sub Admin cannot see the queue;
  rejection with password and PII-free reason (a number in the reason 422)
  and notice; not reviewable before the code; one active request; another
  staff member cannot verify it; Client 403; wrong password / registered
  number / malformed number; expiry; withdraw; Admins notified). Full API
  suite on the stack (fresh scratch database at `d4f6a8c0e2b4`): 2618 passed,
  5 failed — three pre-existing on main (`test_client_loan_copy_migration`
  pinned head, `test_public_banners` / `test_public_properties` internal
  fields) and two of this batch, both fixed: the platform-scope policy ledger
  (E1) and "Admins notified", which assumed one Admin's row although
  `notify_admins` caps its fan-out at 25 and the suite database held 34; it
  now asserts the call. Rerun: 17 passed.

**In progress — Batch E PR 2: self-service phone/email change and contact
history (API)** (2026-11-17; CS-025; PR
[#376](https://github.com/brollysolutions/client1/pull/376), mirror
vamshisaideep9/client1#77), branch `feat/batch-e-contact-change-api`
stacked on Batch E PR 1. API and regenerated contracts; no migration (E1's
schema); no requirement-percentage change.
- Journey (Client, Agent, Admin; Telecaller / Employee / Sub Admin 403):
  `POST /auth/contact-change/start` (field + password; shares the login
  failure lock; per-account hourly and per-IP budgets; 409 while any change
  or an open lost-number request exists; an email change needs a verified
  email) sends a code to the CURRENT value; `verify-current`; `new-value`
  (E.164 or email, normalized; same value or a number registered elsewhere
  refused before any code; per-target daily cap; resubmission rebinds the
  code); `verify-new` applies in one transaction under the account row lock:
  number/email replaced and marked verified, lead/referral/enquiry/visit/
  application numbers carried over (shared `contact_identity` helpers), an
  unverified copy of the address elsewhere released, session version bumped,
  every refresh token revoked, push subscriptions removed, history row,
  `contact_changed` audit (ids, field, method), auth event and in-app
  notification; after the commit the number caches are cleared and notices
  go to the old and new address (email) or the verified email (phone).
  `resend` (whichever stage is pending), `cancel`, `GET active` (masked).
  Every step re-checks the row's step, expiry and that the current value is
  still the one it started from (otherwise the change is cancelled).
- Lost number: `/change-mobile` (two Admins, proof category) unchanged; its
  completion now writes history with the proof category, PII-free reference
  and checker; the request row still clears both numbers.
- History read: `GET /admin/users/{id}/contact-history` (platform Admin; RLS
  session, so the table policy also applies; `contact_history_viewed` audit
  on every read; `Cache-Control: private, no-store`).
- Evidence (python 3.13 container, scratch database at `d4f6a8c0e2b4`): new
  `test_contact_change_self_service.py` (23: phone change ends every session
  (old access token, refresh cookie and login number dead, live refresh
  tokens 0, version 2), history/audit/auth event hold no values in audit,
  email change notices to old and new, phone notice to the verified email,
  Admin may self-serve, staff 403 ×3, wrong passwords lock login, start
  budget, steps cannot be skipped, current-stage code never verifies the new
  value, another account's change 404 and its code 400, resubmission
  rebinds, expiry, phone and email never together, open lost-number request
  409, email change needs a verified email, same/taken/invalid values,
  verified address elsewhere refused after the code, current value changed
  mid-flow, target cap, history Admin-only and audited, lost-number recovery
  still two Admins and now recorded) passed; with the mobile-change (+ RLS),
  all auth, route-authorization, RLS-coverage, ledger, Admin users/deletion,
  audit, lead RLS and referral-attribution modules: 426 passed, exit 0.
  Ruff clean; one Alembic head; contracts regenerated (additions only); web
  `pnpm typecheck` passes.

**In progress — Batch E PR 1: mandatory email behind a server gate (API)**
(2026-11-17; CS-025; PR
[#375](https://github.com/brollysolutions/client1/pull/375), mirror
vamshisaideep9/client1#76), branch `feat/batch-e-email-required-api` stacked on
Batch D PR 2. API, one migration and regenerated contracts (plus the web
label maps the new notification and audit values require); no
requirement-percentage change.
- Store: migration `d4f6a8c0e2b4` (revises `c7e9a1b3d5f8`) adds
  `contact_change_requests` (kind `self_service` / `email_add` /
  `staff_request`, field, status per kind by CHECK, keyed fingerprint of the
  current value, raw new value only while active by CHECK, one active row per
  account by partial unique index) and `contact_change_history` (field, old,
  new, method, proof category and reference, approver, time). RLS enabled and
  forced on both: requests SELECT for owner or platform Admin; history SELECT
  for platform Admin only; no api_user write grant; confined definer
  `erase_contact_change_data(uuid)` refuses unless the caller is the owner or
  a platform Admin AND the account is already soft-deleted; called in account
  deletion Phase A. Audit values `contact_changed`, `contact_change_requested`,
  `contact_change_rejected`, `contact_history_viewed`; notification values
  `contact_changed`, `contact_change_requested`, `contact_change_rejected`.
  Ledgers: both tables `identity`; Admin coverage minimized (requests) and
  full Admin-only (history).
- Gate: `EMAIL_REQUIRED_ENFORCED` (default off). `CurrentUser.email_required`
  is read from the live row each request; `get_active_user` answers 403 (with
  `X-Email-Required: 1`) while it is set; `get_active_user_allow_email_pending`
  admits `GET /auth/me`, the email add/verify endpoints and `DELETE /auth/me`;
  logout, refresh and change-password never used `get_active_user`.
  `MeResponse`, login/refresh tokens and the registration token response carry
  `email_required`.
- Registration: `POST /auth/register/email/initiate` / `verify` (registration
  token required, code keyed to the mobile and bound to the address's keyed
  fingerprint, per-address daily cap, no existence lookup) upgrade the token;
  set-password refuses without it when enforced and stores the address
  verified (a verified holder elsewhere is refused, an unverified copy is
  released).
- Add email: `POST /auth/email/add` (password; shares the login failure lock
  and a per-account hourly budget), `/resend`, `/verify` (code keyed to the
  change id and stage, bound to the address; returns `/auth/me`). Staff may
  only verify the Admin-set address. `PATCH /auth/me` refuses a different or
  cleared email (422) and accepts the address on file as a no-op.
- Housekeeping: `expire_contact_changes` scheduler job (15 min) expires
  abandoned rows and clears their value.
- Evidence (python 3.13 container, scratch database migrated to
  `d4f6a8c0e2b4`; upgrade → downgrade → upgrade): new
  `auth/test_email_required.py` (26: gate on/off, the endpoints left open,
  logout/refresh/password change never locked out, add-email password,
  budget, single-use code bound to its change and address, resubmission,
  expiry and sweep, one active change, verified/unverified holders, staff
  limits, registration with and without enforcement, history Admin-only RLS,
  no api_user write, erasure refused while live and done with the account,
  DB CHECKs) with the affected auth, mobile-change, deletion, Admin, ledger,
  RLS-coverage, route-authorization, scheduler, notification, audit and
  eligibility modules: 489 passed, 1 failed (`test_email_verify` changed the
  address through PATCH; it now changes it directly) and the three email
  modules rerun 55 passed. Ruff check/format clean; one Alembic head; web
  `pnpm typecheck` and `pnpm lint` pass on the regenerated types. The full
  API suite (run on the stack before the web slice) found the platform-scope
  policy ledger in `test_platform_scope_rls.py` missing the two new
  admin-gated policies; they are now listed (4 passed).

**In progress — Batch D PR 2: lead and referral eligibility (web)**
(2026-11-17; CS-024; PR
[#374](https://github.com/brollysolutions/client1/pull/374), mirror
vamshisaideep9/client1#75), branch `feat/batch-d-eligibility-web` stacked on
Batch D PR 1. Web only; consumes the D1 contracts; no requirement-percentage
change.
- Shared (`features/dashboard`): `eligibility.ts` (Eligible / Not eligible /
  Duplicate labels and tones, the two filter option lists, row and attempt
  matching, the Not eligible split for the hint), `use-eligibility.ts`
  (summary + attempts, each with its own error), `eligibility-ui.tsx` (badge
  with the API's reason label, a one-card three-column summary that stays
  side by side on phones, and the "Not accepted" list with its own
  Eligibility filter, masked number, result, reason and date).
- Agent Leads: summary (Eligible / Not eligible "n leads · m not accepted" /
  Duplicate), tabs "Leads (n)" and "Not accepted (n)", FilterBar with search
  (name or mobile digits), Status, Eligibility and "More filters" Product
  (product, bank, loan status) or Property (category, type, deal status) from
  the row facets — Batch C's option sources and one-application matching,
  without the Telecaller-only Lead group (`leadSignalFilterGroups` gains
  `lead: false`); an Eligibility column with the reason under a Not eligible
  badge; the Registered column moves off phones; resubmitting reloads the
  counts.
- Client Referrals: the same summary, tabs "Referrals (n)" / "Not accepted
  (n)", an Eligibility filter, and an Eligibility column (under the status on
  phones). Fix: the table's screen-reader-only "Details" header could widen
  the page on a phone; the scroll box now contains it.
- Evidence: `pnpm lint`, `pnpm typecheck` pass; `pnpm test` 1063 passed
  (143 files, incl. new `eligibility.test.ts`); Playwright against `pnpm dev`
  (port 3141, mocked API): new `lead-eligibility.spec.ts` (4: Agent 1440 px
  and 390 px dark mode, Client 1440 and 390 px, no page overflow) and the agent
  refinements, agent money, lead-signal, Batch C filters, filter-system,
  dashboard repairs and sub-admin teams specs, 47 passed; `pnpm build`
  passes in `node:22-alpine`.

**In progress — Batch D PR 1: lead and referral eligibility (API)**
(2026-11-17; CS-024; PR
[#373](https://github.com/brollysolutions/client1/pull/373), mirror
vamshisaideep9/client1#74), branch `feat/batch-d-eligibility-api` stacked on
Batch C PR 2. API, one migration and regenerated contracts; no
requirement-percentage change.
- Store: migration `c7e9a1b3d5f8` (revises `f1b3d5a7c9e2`) adds
  `lead_intake_attempts` (actor type `agent` / `referrer`, actor id, owning
  account, last four digits, keyed HMAC-SHA256 fingerprint, line, outcome
  `duplicate` / `not_eligible`, reason code; format checks on every column
  that could otherwise carry free text or a number). RLS enabled and forced:
  SELECT for the owner only (Agent rows also need the request's Agent
  profile; no staff or Admin read policy, and the Admin coverage ledger marks
  the table protected); no api_user INSERT/UPDATE/DELETE; confined definer
  `erase_lead_intake_attempts(uuid)` (owner or platform Admin, 42501
  otherwise), called in account deletion Phase A.
- Recording: `capture_agent_lead` raises `AgentLeadConflict(reason)` and,
  after its own session has rolled back, records the attempt on a separate
  session (registered number, another Agent's / line's / worked lead, unique
  race → duplicate `already_linked`; only the Agent's own expired lead → not
  eligible `own_lead_window_ended`). `attribute_signup` records
  `already_referred` for a later referrer (not for the first referrer
  re-using their own code) and `self_referral`; an unknown code has no owner
  and is not recorded. Best-effort, a repeat within 24 hours stored once; the
  409 detail is unchanged.
- Derived: `services/eligibility.py` holds every reason code and label and
  maps Agent leads (`agent_expired_at` → not eligible `attribution_expired`)
  and referrals (`self_referral`, `referrer_not_client`,
  `below_min_conversion`, `cap_reached`, or `void` → not eligible; the rest
  eligible).
- API: `GET /agent/leads` rows add `eligibility`, `eligibility_reason`,
  `eligibility_reason_label` and `facets` (from `lead_list_signals`' Agent
  branch; ids, labels, enums); `GET /agent/leads/{id}` adds the eligibility
  fields. `GET /referrals` rows add the eligibility fields (the raw
  `accrual_reason` stays Admin-only). New `GET /agent/lead-eligibility`,
  `GET /referrals/eligibility` (eligible / not eligible / duplicate /
  not accepted) and `GET /agent/lead-attempts`, `GET /referrals/attempts`
  (masked `***1234`, reason, label, line, date; `limit` ≤ 500, `offset`).
- Ledgers: `lead_intake_attempts` classified `optional_audit` (line on Agent
  attempts, NULL on referral attempts) and Admin coverage `protected`.
- Evidence (python 3.13 container, scratch database migrated to
  `c7e9a1b3d5f8`): new `test_lead_eligibility.py` (26: every rejection
  branch recorded and kept after the rollback, no raw number in any column,
  a recording failure leaves the 409 unchanged, 24-hour repeat stored once,
  derived mapping, summaries, owner-only RLS for Agents / Clients / staff /
  Admin, no api_user insert, erasure by Admin removal and by self-deletion,
  definer refuses another account) with 23 other affected modules: 325
  passed in total.
  The one remaining failure in the wider contract set,
  `test_client_loan_copy_migration::test_single_alembic_head_includes_this_revision`,
  pins an old head and fails on the base too. Ruff check/format clean; one
  Alembic head; upgrade → downgrade → upgrade on a second scratch database;
  OpenAPI regenerated (4 new paths, 3 new schemas, `AgentLeadRead` and
  `ReferralRead` extended, no removals); web `pnpm typecheck` passes on the
  regenerated types.

**In review — Batch C PR 2: filters by product, property, status,
transactions and earnings (web)** (2026-11-17; CS-023; PR
[#372](https://github.com/brollysolutions/client1/pull/372), mirror
vamshisaideep9/client1#73), branch
`feat/batch-c-filters-web` stacked on Batch C PR 1. Web only; consumes the
C1 contracts; no requirement-percentage change.
- Shared: `product-filter-options.ts` (labels, `mergeOptions`, bank-name
  normalising, rupee parsing), `use-product-catalogue.ts` (`/loans/loan-types`
  lending products + `/loans/banks`, one fetch per page),
  `amount-range-fields.tsx` (Min / Max with an inverted-range note).
- Lead lists (Telecaller, Employee, team work): Product or Property group by
  line; Telecaller and Telecaller-team Money group (Transactions has / none,
  Transaction date From / To, Transaction bank, Transaction amount); one
  application, deal or transaction must match every filter of its group;
  Admin-hidden transaction parts and other-line filters never filter, count
  or chip.
- Analytics: My analytics and team analytics add Product / Property groups,
  Telecaller amount (hidden when the API lists it in `hidden_filters`),
  Agent commission status and commission amount; requests carry only offered
  filters, amounts as plain rupees after a short pause, an inverted range not
  applied. Admin reports: Product and Property on the leads report, amount on
  leads / loans / deals, property type on deals; changing line drops the
  other line's filters.
- Lists: Admin loan applications (Product, Bank, requested amount), Admin
  property deals (quoted price); Agent earnings options from the same sources.
- Logic fixes: team work kept a closed or released status filter applied
  after switching to "Open"; My analytics could request a filter of the
  previous line after a line switch; the Admin leads report kept a hidden
  other-line filter.
- Evidence: `pnpm lint`, `pnpm typecheck` pass; `pnpm test` 1055 passed
  (142 files, incl. new `product-filter-options.test.ts` and the extended
  lead-signal, analytics-range and earnings tests); Playwright against
  `pnpm dev` (port 3121, mocked API): new `batch-c-filters.spec.ts` (5) and
  the filter-system, lead-signal, staff-analytics, admin-analytics, agent
  money, sub-admin-teams and telecaller workspace specs, 38 passed.

**In review — Batch C PR 1: filters by product, property, status,
transactions and earnings (API)** (2026-11-17; CS-023; PR
[#371](https://github.com/brollysolutions/client1/pull/371), mirror
vamshisaideep9/client1#72), branch
`feat/batch-c-filters-api` stacked on Batch B PR 2. API, one migration and
regenerated contracts; no requirement-percentage change.
- Readers: migration `f1b3d5a7c9e2` (revises `e8b0d2f4a6c9`) drops and
  recreates `lead_list_signals(uuid[])` and `team_lead_signals(uuid[])`
  (SECURITY DEFINER, `search_path = pg_catalog, public, pg_temp`, EXECUTE only
  for `api_user`). New columns: `loan_items` (id, product id + label, bank id
  + name, status, requested amount), `deal_items` (id, status, category,
  subtype, quoted price) and a transaction summary (count, banks, min/max,
  first/last date, latest 50 transactions) for the assigned Telecaller, or
  the manager through that Telecaller. New Agent branch: own introduced leads
  on the Agent's line, no referral code, calls or transactions.
- Lists: Telecaller leads (`facets`, `transactions`), Employee tasks
  (`lead_facets`) and team work (`signals.facets`, `signals.transactions`);
  ids, labels and enums only, no application or deal amounts; Telecaller
  rules `loan_transaction.bank_name` / `amount` / `txn_date` null the hidden
  parts and list them in `hidden_fields`.
- Analytics: `/me/analytics` and `/manager/teams/{id}/overview|members/{id}/analytics`
  take `loan_type_id`, `bank_id`, `loan_status`, `deal_status`,
  `property_category`, `property_subtype`, `amount_min/max` (Telecaller:
  requested amount or quoted price; Agent: commission) and Agent
  `commission_status`; one application or deal must match all product
  filters; role, line, loan + property mix, min > max and an amount the
  Admin hides from Telecallers are 422, and responses list `hidden_filters`.
- Admin reports: leads report takes product and property filters (one
  application or deal matching all), loans and deals reports take
  `amount_min/max`, deals take `property_subtype`.
- Logic fixes: team analytics lead source never matched "client" (the
  manager path read `lead_list_signals`, which answers only the lead's own
  staff); the Agent lead-status filter left commission KPIs unfiltered; the
  Admin "Referred by client" missed referrals matched through the lead's
  client account.
- Evidence (python 3.13 container, scratch database migrated to
  `f1b3d5a7c9e2`): new `test_lead_signal_facets.py` (29) and the 16 affected
  modules 273 passed; ruff check/format clean; one Alembic head;
  upgrade → downgrade → upgrade round trip on a second scratch database;
  OpenAPI regenerated (5 new schemas, 12 paths and 6 schemas changed, no
  removals); web `pnpm typecheck` passes on the regenerated types.

**In review — Batch B PR 2: Agent money and lead history (web)**
(2026-11-16; CS-022; PR [#370](https://github.com/brollysolutions/client1/pull/370),
mirror vamshisaideep9/client1#71), branch `feat/agent-dashboard-web`
stacked on Batch B PR 1. Web only; consumes the B1 contracts; no requirement-percentage change.
- Home: Commission summary Total / Pending / Paid; metric card "Commission
  paid · <month>" shows the previous IST month's paid amount.
- Earnings: Total / Pending / Paid / "Paid · <month>" cards; FilterBar
  (search, status, deal type, entered From / To) with More filters Lead /
  Product or Property / Money and removable chips; commission table; detail
  sheet with lead link and "View payment trail".
- Transactions: Agents open a payment-trail sheet per row (payout status,
  method and masked hint, requested/approved/issued/paid/reversed, who
  requested and approved with role, what it paid).
- Lead detail: Applications and deals, Status timeline, Calls (telecaller
  byline), and notes on Admin-hidden fields.
- Settings: cancelled-cheque row (type/size checked client-side, presign →
  storage POST → confirm, Replace / Remove); removing or changing the bank
  account warns that the cheque goes too. Payout dialog: "View cancelled
  cheque".
- Evidence: `pnpm lint`, `pnpm typecheck` pass; `pnpm test` 1030 passed
  (141 files, incl. new `agent-earnings-filters.test.ts`,
  `agent-history-format.test.ts` and cheque validation); Playwright against
  `pnpm dev` (port 3107, mocked API): new `agent-money-history.spec.ts` 6
  passed (1440 / 390 px) and the related agent, settings, filter-system,
  payout simulator and telecaller workspace specs 30 passed in total;
  `pnpm build` passes in `node:22-alpine`.

**In review — Batch B PR 1: Agent commission history, payout trail, lead
history and cancelled cheque (API)** (2026-11-16; CS-022; PR
[#369](https://github.com/brollysolutions/client1/pull/369), mirror
vamshisaideep9/client1#70), branch `feat/agent-dashboard-api` from Batch A
PR 2 with `upstream/main` (Batch A merged) merged in. API, one migration and
regenerated contracts; no requirement-percentage change.
- Reads: `agent_commission_ledger()`, `agent_lead_history(uuid)` and
  `agent_transaction_detail(uuid)` are SECURITY DEFINER functions (migration
  `e8b0d2f4a6c9`) that answer only for the calling Agent's account, profile
  and line and return projected columns; payouts and the audit log stay
  Admin-only, and no RLS-only route gains rows.
- `GET /agent/earnings`: filters `status`, `deal_type`, `product_id`,
  `bank_id`, `property_category`, `amount_min_paise`/`amount_max_paise`,
  `date_from`/`date_to` (IST, entry date), `q`; rows add client name, lead
  id/status, product or property, bank, deal status, deal amount, paid date;
  totals add the previous IST calendar month's paid amount with its dates.
- `GET /agent/transactions/{id}`: owner-only; payout method + masked hint,
  requested/approved/issued/paid/reversed, maker and checker name + role
  (standalone Main Admin approval marked), and the single commission paid.
- `GET /agent/leads/{id}/history`: originating Agent only; applications,
  service enquiries, deals, enquiries, site visits, calls (outcome, interest,
  notes, follow-up, telecaller) and timeline (introduced, assigned, expired,
  resubmitted, manager status/reassign, loan/deal status changes).
- Field rules (Agent, default visible): `lead_history.call_notes`,
  `lead_history.staff_names`, `deal.amount`, `payout.staff_names`; hidden
  values are null and listed in `hidden_fields`; a hidden client name is not
  searchable.
- Cancelled cheque: `POST/PUT/DELETE /agent/payout-details/cheque`,
  `GET /payouts/{agents|recipients}/{id}/cancelled-cheque` (payout
  requesters only, self refused, audited), cleared on bank change or
  payout-details removal, erased with the account, daily
  `purge_agent_cheque_orphans`.
- Evidence (python 3.13 container, scratch database migrated to
  `e8b0d2f4a6c9`): new `test_agent_dashboard_history.py` (13) and
  `test_agent_payout_cheque.py` (9) pass; 25 affected modules 432 passed;
  final re-run of the agent, cheque, earnings, refinements, account-delete
  and commission-payout modules 85 passed; ruff check/format clean; one
  Alembic head; upgrade → downgrade → upgrade round trip on a second scratch
  database; OpenAPI export identical to the committed contract; web
  `pnpm typecheck` passes on the regenerated types.

**Merged — Batch A PR 2: Settings by role, self-service guards, small
fixes** (2026-11-16; CS-021; PR [#368](https://github.com/brollysolutions/client1/pull/368),
mirror vamshisaideep9/client1#69), branch `feat/filters-settings-by-role` stacked
on PR 1. API, one additive data migration, web; no requirement-percentage
change and no contract shape change.
- Settings: `settingsForRole` — Client: editable, personalization, delete;
  Agent and Admin: editable, delete, no personalization card; Telecaller,
  Employee, Sub Admin (managers): read-only "Your details" with "ask an
  Admin", no Save, no personalization, no Danger zone.
- API: `PATCH /auth/me` and `DELETE /auth/me` → 403 for telecaller,
  employee and sub_admin role claims (delete refuses before the password
  check; Main Admin protection unchanged). Personalization preference and
  location endpoints → 403 for every role but client; placements unchanged
  for client/agent/employee/telecaller and read a stored preference only for
  a Client, so Agent-activity banners no longer match (role-only Agent
  banners still do). Migration `d6f8a0b2c4e7` deletes preferences of
  accounts with an active agent or staff profile (owner statement, no RLS,
  grant or function change; downgrade no-op).
- Follow-ups: home table (Lead, Request, Due) five rows tall with an inner
  scroll and "View all follow-ups"; the "Follow-ups due" card and the link
  open `/dashboard/leads?followUp=due` (open leads due now or overdue, the
  same rule as the API home panel), shown as a removable chip.
- Analytics: My analytics, team and member analytics open on the previous
  calendar month; KPI tiles without a scope hint show the period. Agent
  "Commission by status" excludes cancelled.
- Evidence: API affected tests in the python container 367 passed, 1
  failed (`lead_list_signals` missing: the shared dev DB is at `c7e9a1b3d5f7`,
  behind `f3a5c7e9b1d2`; unrelated); ruff clean; one Alembic head; OpenAPI
  export identical to the committed contract; web lint/typecheck, 1016 unit
  tests and the container build pass; Playwright 32 passed (settings by role,
  filter system with follow-ups, staff analytics, team, lead signals,
  listings, admin analytics).

**Merged — Batch A PR 1: one filter system across every dashboard**
(2026-11-16; CS-021), branch `feat/unified-dashboard-filters` from
`upstream/main` `5e8aaf7b`. Web only; no contract, dependency or
requirement-percentage change.
- Naming: an unfiltered select shows its field name (`Status`, `Call status`,
  `Lead interest`, `Lead source`, `Loan status`, `Task type`, `Business
  line`, …); the first option is `All`; accessible names are `Filter by
  <field>`. `FilterBar` takes field names (`statusLabel="Payout status"`,
  `kindLabel="Category"`) on all ~30 surfaces that use it.
- Lead source: `Direct lead` / `Referred by agent` / `Referred by client`
  (one `REFERRER_SOURCE_LABEL`); the referrer line reads "Referred by Agent ·
  AG-…" / "Client · …".
- More filters: first row keeps search, status, business line, type and the
  From / To dates; lead signals, product, property, review and money filters
  move behind "More filters (n)" (popover; bottom sheet under 40rem) with
  grouped sections, removable chips and one "Clear all". The team work
  list's own "Filters (n)" disclosure and the listings' "More filters"
  disclosure now use it.
- Dates: paired inputs show visible From / To; the analytics calendar shows
  "From: … To: …" above the months and tags month captions "(From)" /
  "(To)".
- Order: Telecaller (default sort; a column sort still overrides, Status
  sorts by rank), Agent, team work and Admin assigned leads open on New >
  Assigned > Working > Converted > Closed > Released, then next follow-up.
  Admin and Client loan lists put closed/rejected applications last.
- PR [#367](https://github.com/brollysolutions/client1/pull/367), mirror
  vamshisaideep9/client1#68. Evidence: `pnpm lint`/`typecheck` pass;
  `pnpm test` 1010 passed (138 files); `pnpm build` passes in
  `node:22-alpine`; Playwright against `pnpm dev`: the five updated filter
  specs 20 passed and the new `filter-system.spec.ts` 5 passed (1440/390 px,
  light/dark). Known: the Telecaller leads table (not the bar) still
  overflows at 390 px.

**In review — Banner lifecycle fixes (web slice)** (2026-11-16; PR
[#366](https://github.com/brollysolutions/client1/pull/366), mirror
vamshisaideep9/client1#67), branch
`fix/banner-lifecycle-web` stacked on `fix/banner-lifecycle-api`. Web only;
no dependency or contract change beyond the API slice.
- Workspace: Delete (with a confirm) for draft, pending, rejected and
  approved banners; Archive only for pending, approved and rejected; a live
  banner shows "Live — ask an Admin to remove it." Admin Remove is unchanged.
- Create: the primary action is Submit for approval (`createBanner` then
  `submitBanner`); Save draft stays secondary. A failed submit keeps the
  draft and says why. Server field errors open the step that owns the field,
  YouTube/uploaded video choices count as unsaved work, and Next no longer
  submits the form by reusing its button node.
- Live without reload: `serverFetchJson` takes cache tags and public banner
  reads are tagged `public-banners`. `app/actions/revalidate-public-banners.ts`
  verifies the caller's token with `GET /api/v1/auth/me`, then requires the
  `admin` role claim of that verified token before `revalidateTag`; it runs
  after approve and Remove. `useBannerQueue` polls every 30 s while visible
  and refetches on focus (`queue-refresh.ts`); an open workspace adopts a
  newer copy only with no unsaved edits, action or review note in progress.
- CTA: `lib/banner-cta.ts` (site path via next/link, or strict https as a
  new-tab anchor with "(opens in a new tab)"; YouTube fallback "Watch on
  YouTube") is used by the public mapper, hero, sponsor strip, dashboard
  banner card, CMS previews and both forms; the destination field explains
  both kinds.
- Offers: single-column list; from md the card is artwork (object-cover, 40%)
  beside the copy, stacked on phones; coupon copy, focus and new-tab links
  kept. The CMS offer preview uses the same list.
- Follow-up (not in scope): dashboard-placement banners are still not
  rendered to signed-in users; `PersonalizedPlacements` shows offers only.
  Scheduler-activated (future-dated) banners still wait for the job tick
  plus the 60-second ISR window, and open public pages are not pushed.
- Evidence: `pnpm lint` and `pnpm typecheck` pass; `pnpm test` 989 passed
  (136 files) including `lib/banner-cta.test.ts`, the Server Action role
  tests, `queue-refresh.test.ts` and the offer-card layout tests;
  `pnpm build` passes in a `node:22-alpine` container. Playwright against
  `pnpm dev` with the catalogue fixture: new `banner-cta-and-offers.spec.ts`
  6 passed (https CTA new tab with `window.opener` null, YouTube fallback,
  create-then-submit only on request, offer card stacked at 390 px and
  horizontal at 768/1280 px); the ui-refinement offer test passes;
  `sponsor-highlight.spec.ts` 5 passed with 4 pre-existing failures (it
  expects no button in the ad, but upstream already renders the dismiss
  button). `personalization.spec.ts` was not run (needs the compose API
  container). Design review (Chromium screenshots) found the Next button
  submitting the form on the last step; fixed with distinct button keys.
- After merging the API slice (which now includes `upstream/main` #364), the
  web typecheck failed because #364 added the `client_export_downloaded`
  audit action to the contract without the Admin audit log's label; this
  branch adds "Client list exported" so the exhaustive map compiles again.

**In review — Banner lifecycle fixes (API slice)** (2026-11-16; PR
[#363](https://github.com/brollysolutions/client1/pull/363), mirror
vamshisaideep9/client1#66), branch
`fix/banner-lifecycle-api` from `upstream/main` `8493823`. API, one additive
RLS migration and the regenerated contract; the completion percentage is
unchanged.
- Delete: `DELETE /api/v1/banners/{id}` (Sub Admin only) removes a draft,
  pending, rejected or approved banner in one conditional
  `DELETE ... RETURNING` under RLS. 404 for missing or soft-removed rows; 409
  for live ("Live banners can only be taken down by an Admin."), archived, a
  banner another campaign is set to replace, or a lost race with activation.
  `BANNER_DELETED` audit keeps `from_status`. Migration `c5e7a9b1d3f4`
  recreates `banners_delete` as `sub_admin AND removed_at IS NULL AND status
  IN (draft, pending_approval, rejected, approved)`; downgrade restores the
  draft-only policy. Admins keep the soft Remove; Admin `DELETE` stays 403.
- Archive: a Sub Admin can archive pending, approved or rejected banners;
  live gets the same 409 pointing to Admin Remove.
- Approve: after `APPROVED`, `activate_banner_if_due` (the job's own rules for
  one id: due start, publishable property, category / sponsor slot,
  replacement swap) runs in the same transaction inside a savepoint, so a
  due banner whose slot is free is `live` in the response; otherwise it stays
  approved for the job. Approval audit and notification are unchanged.
- CTA: `deep_link` must be a same-site path or an https URL with a host, no
  userinfo, a valid port and no whitespace/control characters (422
  otherwise; blank clears it). The offers https rule moved to
  `app/core/urls.py` and both offers modules import it unchanged.
- Evidence (`python:3.13` container, fresh database at the single head
  `c5e7a9b1d3f4`; upgrade/downgrade/upgrade checked): ruff check and format
  pass; `test_core_urls`, `test_banners_api`, `test_banners_rls`,
  `system/test_cms_activation`, `test_public_banners`, `test_offers_api`,
  route-authorization coverage and `test_platform_scope_rls` give 190 passed
  and 1 failed, the pre-existing `test_public_banners.py::
  test_response_omits_internal_fields` (stale exact key set without the
  public video fields; fails identically on `upstream/main` `8493823`).
  Full API suite on `09b3093a`: 2447 passed, 6 failed (the 3 known upstream
  failures, one pgbouncer-routing failure that fails identically on
  upstream, and two shared-Redis collisions that pass when re-run alone).
- Merged `upstream/main` `e09659a` (#364) into the branch; its migration
  `a7c9e1b3d5f6` also revised `b2d4f6a8c0e1`, so the unmerged
  `c5e7a9b1d3f4` now revises `a7c9e1b3d5f6` (one head; the full chain
  upgrades, downgrades and re-upgrades on a fresh database).

**In review — API image build fix (Alpine pin bump)** (2026-11-16; upstream PR
pending), branch `fix/api-dockerfile-alpine-pins` from `upstream/main`
`e09659a1`. Bumps the `apps/api/Dockerfile` `apk --upgrade` pins `libcrypto3`
and `libssl3` from `3.5.8-r0` to `3.5.9-r0`: the exact `3.5.8-r0` strings no
longer resolve in the Alpine `v3.23/main` repository (superseded by `3.5.9-r0`),
so every API/scheduler image rebuild failed with `apk add ... exit code 9`.
Forward patch bump (at least as patched as the CVE-reviewed `3.5.8-r0`);
`sqlite-libs=3.53.4-r0` still resolves and is unchanged. No application
behavior change — infra/build only. Unblocks the dev-droplet deploy of the
client-export feature (PR #364). Verification: API image builds on the dev
droplet.

**In review — admin client-roster CSV export** (2026-11-16; upstream PR
[#364](https://github.com/brollysolutions/client1/pull/364); origin mirror
DEFERRED pending fork sync — origin/main is 134
commits behind upstream/main and was not synced, so only the canonical
`brollysolutions/client1` PR is opened for now), branch
`feat/admin-client-export` from `upstream/main` `8493823c`. Adds
`GET /api/v1/admin/reports/clients/export`, a platform-admin-only streaming CSV
of every CLIENT account across both business lines. Columns are exactly
`id, name, phone, created_at, updated_at` (name = `first_name last_name`, phone
= `mobile`, timestamps in IST ISO-8601). `password_hash` is never selected or
emitted — the originally-requested "password" column is deliberately omitted
(one-way hash only; export forbidden by SECURITY.md). A CLIENT is an
`auth_users` row owning at least one `client_profiles` row; multi-line clients
appear once (IN-subquery, no fan-out); soft-deleted (tombstoned) accounts are
excluded. Query/audit logic in `services/reporting.py::export_client_rows`; the
route stays thin and async and reuses the existing `_csv_cell`
formula-injection defense and `_csv_chunks` UTF-8-BOM streaming. CSV only (no
xlsx) to keep the bulk-PII surface minimal.
- Authorization: `deps.require_platform_admin` (server-derived `role='admin'
  AND platform_scope='true'`), identical to the sibling report exports. Client,
  agent, telecaller, employee, sub_admin, or line-scoped admin → 403;
  unauthenticated → 401. The both-lines span is safe because the
  `auth_users_rls`/`client_profiles_rls` admin-bypass predicate requires the
  same scope, so even behind the gate the query cannot leak the other line.
- Security-review decision: unlike the aggregate report exports (unaudited
  counts), this row-level PII download records an `audit_log` entry
  (`CLIENT_EXPORT_DOWNLOADED`, actor pinned to the admin, detail carries only
  counts/format/truncated — no PII). Additive migration `a7c9e1b3d5f6`
  (down_revision `b2d4f6a8c0e1`, upstream's current head) adds the enum label
  (`ALTER TYPE audit_action ADD VALUE`, idempotent, no-op downgrade, ADR-0004
  direct-to-5432 + rolling-restart ordering noted).
- Fresh verification on the rebased (upstream-based) tree: `uv run ruff check .`
  and `uv run ruff format --check .` pass (564 files); `uv run alembic heads`
  reports exactly one head, `a7c9e1b3d5f6`. OpenAPI + typed-client regenerated
  cleanly — the new `/clients/export` path is the only contract diff vs
  `upstream/main`. **UNVERIFIED:** all DB-backed tests (new client-export
  API/service cases plus the existing reporting suite) — host pytest cannot
  reach Postgres (`getaddrinfo failed` on the `postgres`/`pgbouncer`
  hostnames), and the Docker API container mounts a different checkout. Command
  that would run them:
  `docker exec client1-api-1 sh -lc 'cd /app && uv run pytest -q app/tests/test_reporting_api.py app/tests/test_reporting_service.py'`
  (requires this branch mounted and migration `a7c9e1b3d5f6` applied first).
- No web/UI, schema-table, or dependency change. Next: surface the export in the
  admin reporting UI; sync the fork and open the deferred origin mirror PR.

**In review — Sub Admin analytics filters (API slice)** (2026-11-16; PR
[#360](https://github.com/brollysolutions/client1/pull/360), mirror
vamshisaideep9/client1#64),
branch `feat/sub-admin-analytics-filters` from `upstream/main` `70f98fa`.
API and generated contract only; no migration, RLS or table change, so the
completion percentage is unchanged.
- `GET /api/v1/me/analytics` accepts five Sub Admin filters, all `Literal`
  validated: `content_type` (banners|offers), `content_status`
  (draft|pending_approval|approved|live|rejected|archived), `placement` and
  `banner_type` (banners only), `discount_type`
  (percentage|flat|cashback-tie, offers only). `_ROLE_FILTERS["sub_admin"]`
  lists them, so any other role sending one gets 422 and a Sub Admin sending a
  Telecaller/Employee/Agent filter still gets 422.
- `sub_admin_analytics` keeps the `created_by_uuid` and line scope and adds
  the filters as SQL `where` clauses. Offer statuses fold into the shared
  vocabulary (approved = approved + scheduled, live = active, archived =
  archived + expired). A banner-only filter skips the offer query and an
  offer-only filter skips the banner query, so contradictory combinations
  return zeroes rather than errors. KPIs, trend and breakdowns come from the
  narrowed rows.
- Evidence: `test_staff_analytics_api.py` 18 new parametrized filter cases
  (each filter, offer status mapping, combinations, contradictions), a
  KPI/trend/breakdown narrowing test, a cross-Sub-Admin scope regression and 8
  role-gating 422 cases. With `test_team_manager_api.py` and
  `test_team_manager_edits_api.py`: 59 passed in a `python:3.13` container on a
  fresh database migrated to the single head `b2d4f6a8c0e1` (the shared dev
  database is behind head, so tests needing `staff_teams` or
  `lead_list_signals` fail there for that reason only). Ruff check and format
  pass. OpenAPI and TypeScript schema regenerated. Next: the web slice.

**In review — Sub Admin analytics filters and Admin analytics charts (web
slice)** (2026-11-16; PR [#361](https://github.com/brollysolutions/client1/pull/361),
mirror vamshisaideep9/client1#65), branch `feat/sub-admin-analytics-filters-web` stacked
on `feat/sub-admin-analytics-filters`. Web only; no dependency, API or
contract change beyond slice A.
- `/dashboard/insights` for a Sub Admin: Content type, Review status,
  Placement, Banner type and Discount type selects (`filtersForRole` takes
  the current filters; `withFilter` drops filters the new combination no
  longer offers, so picking Offers clears Placement and Banner type). A
  banner-only filter also hides Discount type and the reverse, matching the
  API, so no combination that always returns zeroes is offered; the newest
  choice wins. The Team analytics bar is unchanged in behaviour.
- `/dashboard/analytics`: `ReportCharts` between the tiles and the exports.
  `useReportChart` reads the same filters independently of table sort and
  page (`limit=500`, `offset=0`, `sort_by=bucket_start`, `sort_dir=asc`;
  Agents `sort_by=leads_total`, `limit=10`) with a request-id race guard.
  Leads/Loans/Deals: "<Noun> per week|month" stacked by line (the existing
  lazy `TrendChart`, now with an optional label formatter) and a lazy
  Recharts conversion-rate line (`conversion-chart.tsx`; empty buckets leave
  a gap). Agents: "Top 10 agents by leads" ranked bars and a "Leads by line"
  share bar from `team_summaries`. Every chart has "Show as table"; loading
  skeletons, "No activity in this date range." and error-with-retry states;
  a note when the period has more than 500 rows. Shaping lives in
  `report-chart-data.ts` (bucket starts read as IST calendar dates).
- Evidence: Vitest 915 passed (132 files), including
  `report-chart-data.test.ts` (9) and the Sub Admin filter cases; lint and
  typecheck pass; Playwright `staff-analytics.spec.ts` +
  `admin-analytics-filters.spec.ts` 8 passed against `pnpm dev` (Sub Admin
  filter params on the request and Clear filters; chart request
  `limit=500&sort_by=bucket_start`; Agents chart request; 360 px no
  horizontal scroll). `pnpm build` passes in a `node:22-alpine` container
  (113/113 pages; the host build hits the known Windows symlink `EPERM`).
- Follow-up (same day): banner-only and offer-only filters exclude each other
  in the UI. Re-verified: lint, typecheck, Vitest 915 passed and the two
  Playwright specs 8 passed on the final candidate; the container build above
  ran on the commit before this UI-only follow-up.

**In review — Property listings advanced filters and demo Sub Admin
listings** (2026-11-16; PR [#359](https://github.com/brollysolutions/client1/pull/359),
mirror vamshisaideep9/client1#63), branch `feat/listing-advanced-filters` from
`upstream/main` `b04c78c`. Web plus a development-only seed change; no API,
schema, RLS or contract change, so the completion percentage is unchanged.
- `/dashboard/my-submissions` (Sub Admin, real-estate Agent, Admin) filters
  its own rows in the browser: search, status, category, submitted dates,
  sale/rent and sort, plus a "More filters (n)" disclosure for property type,
  city, BHK, price and area ranges, furnishing, construction, RERA review,
  360° images and documents. State lives in the URL (shareable, survives a
  reload; invalid values fall back to "all"). Status cards are toggle buttons
  that set the status filter; a no-match state offers Clear filters and the
  panel shows "Showing X of Y".
- Sub Admin home: "Awaiting approval" jumps to and focuses the Waiting on
  Admin panel (`MetricCard` in-page `#id` links, `DashboardPanel` `id`/`tabIndex`).
- `seed_demo`: the demo Sub Admin (+919000001003) now has 11 listings
  (pending 5, approved 2, rejected 2, withdrawn 2) covering sale and rent, all
  5 categories and 9 subtypes, Hyderabad/Warangal/Visakhapatnam and every RERA
  review state. Approved rows originate the demo villa and plot (no other
  submission did; there is no uniqueness constraint, so the seed keeps one
  origin per Property). The original four demo submissions are unchanged.
- Evidence: `submission-filters.test.ts` (15) in the web unit suite, 904 tests
  pass; lint and typecheck pass; `e2e/my-submissions-filters.spec.ts` (3) and
  the new Sub Admin home-card test in `dashboard-repairs.spec.ts` pass against
  `pnpm dev` (390 px no horizontal scroll). API: ruff check/format pass;
  `test_seed_helpers.py` + demo-media + `test_seed_bulk.py` 45 passed in a
  `python:3.13` container on a fresh migrated database (one Alembic head,
  `b2d4f6a8c0e1`), including a rolled-back DB test that reruns the seed and
  adds nothing; two real `seed_demo --skip-media` runs on that database gave
  the 11-row spread and 3 distinct approved origins. Dev droplet data needs a
  `seed_demo` rerun after merge.

**In review — per-person test data coverage** (2026-11-16), branch
`chore/bulk-seed-staff-coverage` from `upstream/main` `05e7381`.
Development-only seeder change; no product, schema or contract change.
- 1,806 coverage clients (1,200 Loans, 606 Real Estate) with leads, call logs,
  client referrals, loans, site visits, deals, 1,008 tasks, 564 pickups in all,
  210 commissions and 60 extra Agent listings.
- Evidence: `test_seed_bulk.py` + demo-media 27 passed, including per-person
  minimum tests for every Telecaller, Employee and Agent filter value and the
  DB phase test with the coverage phase. A full seed on a fresh database
  (rows, then media against an S3 emulator) gave 2,057 accounts, 2,096 leads,
  1,615 loan applications, 1,098 tasks; a rerun inserted no rows. Logging in as
  each active Telecaller, Employee and Agent and counting from the real list
  endpoints found at least 5 for every filter value (minimum 5-9). Ruff passes.
  Full API suite: still running when this PR was opened (user chose to ship
  first; a first run hung without output and was restarted in verbose mode);
  the result is posted on the PR. Not yet verified.

**In review — documents viewable inside the dashboard** (2026-11-15), branch
`feat/in-dashboard-document-viewer` stacked on the listing-origins seeder fix.
Web-only plus one pinned dependency; no API, schema, CSP or contract change.
- Root cause of the empty Document verification preview: `<object>` blocked by
  `object-src 'none'` plus an `attachment` signed URL, and URL-extension type
  detection that misread extension-less task documents.
- `DocumentViewer`/`ViewDocumentButton` render images and PDFs in-dashboard;
  bytes-based type detection; 25 MB inline cap; PDF.js 6.4.299 (no eval code
  path in this major) draws canvases only. Six surfaces wired.
- Evidence: `lib/document-sniff.test.ts` (3) in the web unit suite, 889 tests
  pass; typecheck and lint pass; `e2e/document-viewer.spec.ts` 2 passed at 1280
  and 390 px (two-page PDF drawn as two canvases, PNG via blob URL; screenshots
  reviewed); `pnpm audit --prod` no known vulnerabilities. Production build passes in `node:22-alpine` with the PDF.js worker self-hosted.
  Full API suite on the stack tip: 2341 passed, 3 failed (the same three pre-existing upstream failures).

**In review — bulk seeder listing origins** (2026-11-15), branch
`chore/bulk-seed-listing-origins` from `upstream/main` `bf9b7a3`.
Development-only seeder fix; no product, schema or contract change.
- Every one of the 110 bulk listings now has exactly one approved submission
  (6 planned + 104 origin submissions), so all appear under Listing approvals →
  Published and in their authors' own listings; each origin carries a private
  photo and ownership PDF.
- Evidence: `test_seed_bulk.py` + demo-media tests 23 passed (new catalogue test
  and a phase-test assertion of 110 approved, distinct listing links); a full
  `seed_bulk --skip-media` run on a fresh database gave approved 110/110,
  pending 12, rejected 6; ruff check/format pass. The full API suite runs on
  the stacked document-viewer PR, which contains this change.

**In review — bulk development test data** (2026-11-15), branch
`chore/bulk-test-seed` from `upstream/main` `1454770`. Development-only
scripts; no requirement, schema, API, permission or contract change, so the
completion percentage is unchanged.
- `bulk_catalog` (pure plan) and `seed_bulk` (writer) add 251 accounts, 110
  listings, 24 submissions, 290 leads, 145 loan applications, 79 deals, 90
  tasks and every money/support state; `docs/demo-data.md` lists the roster.
  `seed_demo` now shares `add_once`/`put_once` from `seed_helpers`.
- Evidence (fresh, isolated `python:3.13` container on `client1_default`,
  throwaway databases, an in-container S3 emulator for media):
  `test_seed_bulk.py` (9) with the demo-media, seed-helper and roster suites:
  39 passed. A clean `seed_bulk --verify` run wrote 737 media objects and
  logged in 12 sample accounts across every role with non-empty role APIs; a
  rerun inserted no rows or objects; `seed_demo --verify` still passes beside
  it; the Admin payout link-divergence report is empty. `ruff check` and
  `ruff format --check` pass for the whole API. Full API suite on a fresh
  database: 2330 passed, 3 failed; the same three
  (`test_single_alembic_head_includes_this_revision` and the public banner and
  property `test_response_omits_internal_fields`) also fail on unmodified
  `upstream/main`, so they are pre-existing.
- Not verified here: the dev droplet run (needs its Space and the user's
  allowlist confirmation) and browser screenshots.

**In review — manager edits and filters (CS-020)** (2026-11-15), branch
`feat/team-manager-edits-filters` from `upstream/main` `bda242b`: PR 1 (API)
[#350](https://github.com/brollysolutions/client1/pull/350), mirror
vamshisaideep9/client1#54; PR 2 (web) on `feat/team-manager-edits-filters-web`
stacked on it.
- API: migration `b2d4f6a8c0e1` (one head, upgrade → downgrade → upgrade on a
  fresh database). Manager writes only through confined definer functions
  (lead status, task due date / cancel, notes); notes table is SELECT-only to
  `api_user`; `team_lead_signals` returns referral/agent codes, loan statuses
  and last call only for leads the manager reaches; manager views apply the
  Admin's field rules for the member role.
- Web: team Overview (date range, members, role filters, combined report,
  member table) and Work (team-wide filtered list) tabs; member page uses the
  same list and filtered analytics; edit, note, details and move dialogs;
  "Notes from your manager" on Telecaller lead and Employee task pages; phone
  filters fold behind one button.
- Evidence: `test_team_manager_edits_api.py` (7) with the CS-019 team tests
  (19 in all), affected Telecaller/Employee/analytics/lead-signal/contract
  suites (109), field-visibility tests (16). Web: typecheck, lint, unit tests
  (129 files / 886 incl. the new filter logic), Playwright
  `sub-admin-teams.spec.ts` (6) at 1440 and 360 px with screenshots reviewed.
  Full API suite: 2318 passed, 4 failed (3 pre-existing on upstream; 1 was
  leftover data in the reused test database and passes on a fresh one).
  Production `pnpm build` passes in a `node:22-alpine` container. Security
  fix after review: lead notes are reached only through the lead's Telecaller,
  so an Employee-team manager cannot read or add another team's lead notes
  (regression test added). Completion impact: manager tooling complete for
  this phase.

**Superseded 2026-12-04:** the user asked to remove this test mode
completely; see the top entry "Development Razorpay payout test mode removed".
History below is kept as it was.

**In review — Razorpay payout test mode on dev** (2026-11-15), branch
`feat/razorpay-payout-simulator` from `upstream/main` `1454770`. Development-only
behaviour behind `PAYOUT_GATEWAY_SIMULATOR`; additive contract change
(`PayoutRead.simulate_events`, `POST /api/v1/payouts/{id}/simulate-gateway`); no
schema, RLS or live-mode change, so the completion percentage is unchanged.
- API: `gateway_simulator_active`, `simulator_events_for` and
  `simulate_gateway_event` in `services/payments.py`; Admin-only route; settings
  validator refuses the flag outside development.
- Web: `payout-gateway-simulator-dialog.tsx` opens after approval and from a
  "Test outcome" row action; labelled "Test mode", no Razorpay logo.
- Infra: `compose.droplet.yml` enables the flag on the dev droplet.
- Evidence (fresh, isolated `python:3.13` container on `client1_default`):
  `test_payout_gateway_simulator.py` with the payouts API/webhook, config and
  route-authorization suites: 132 passed; `ruff check`/`format --check` pass;
  `test_dev_droplet.py` 10 passed. Web: typecheck, lint, 886 unit tests pass;
  `payout-gateway-simulator.spec.ts` 3 passed at 1280 and 390 px with
  screenshots reviewed. Production `pnpm build` passes in a `node:22-alpine`
  container. Review fix: a chosen outcome claims the payout under its row lock
  (`gateway_status = simulating`) so two contradictory concurrent choices
  cannot both settle; covered by a concurrency test (simulator suite now 10).
  Full API suite on a fresh database after the fix: 2330 passed, 3 failed; the
  same three also fail on unmodified `upstream/main` `1454770` (pre-existing).
- Not verified here: the droplet run (after merge) and live RazorpayX.

**In review — item 9: Sub Admin managers over teams (CS-019)** (2026-11-15),
branch `feat/sub-admin-team-managers` from `upstream/main` `76dced7`: PR 1 (API)
[#348](https://github.com/brollysolutions/client1/pull/348), mirror
vamshisaideep9/client1#52; PR 2 (web) on `feat/sub-admin-team-managers-web`
stacked on it.
- API: migration `e4f6a8c0b2d5` (one head) adds `staff_teams` (one line, one
  member role, partial-unique live team per manager per line) and
  `staff_team_members` (one team per member per line), Main-Admin-only write
  policies, the live `team_manager_reaches()` predicate, SELECT-only manager
  policies (leads, call logs, tasks, the five request tables, a lead behind a
  managed Employee's task, members' staff profiles), names via
  `team_roster_names()` (auth_users stays closed: it holds the password hash,
  email and income), and `team_manager_reassign_lead/_task` definer functions.
  Managers have no UPDATE policy. `/api/v1/admin/teams` (list for platform
  Admins; create, rename, re-manage, archive, add/remove members for the Main
  Admin) and `/api/v1/manager` (own teams, overview, member analytics and
  work, audited lead detail, reassignment inside the team). Eight new audit
  actions; the personal analytics builders gain manager wording.
- Web (stacked PR): Admin `/dashboard/teams`, Sub Admin `/dashboard/team` and
  `/dashboard/team/[teamId]/members/[memberId]`; "My team" appears in the menu
  only when the manager API returns a team. Analytics charts and the calendar
  date-range picker from upstream PR #346 are reused; manager analytics pin
  the team's line, so a dual-line member's other-line work never counts.
- Evidence: `test_staff_teams_api.py` (5) and `test_team_manager_api.py` (7)
  pass on a fresh database after upgrade → downgrade → upgrade (one head, on
  top of `a7c9e1b3d5f2`), together with `test_staff_analytics_api.py` (28 in
  all). They cover
  cross-team, cross-line, non-member, forged-identity, deactivation, removal,
  archive, no direct UPDATE, definer-function refusal and audit rows. Ruff
  clean; contracts regenerated and verified current. Security review found
  and fixed one issue (member auth rows were readable). PR review found and
  fixed one (renaming a team with a deactivated manager returned 500).
  Web: typecheck, lint, unit tests (128 files / 882); Playwright
  `sub-admin-teams.spec.ts` (4) and `staff-analytics.spec.ts` (3) pass against
  `pnpm dev` at 1440 and 360 px with screenshots reviewed.
  `dashboard-navigation.spec.ts` needs a live API on :8000 and was not run.
  Full API suite: 2308 passed, 7 failed; the 4 caused by this branch (ledger
  entries) were fixed and re-run green, and the other 3 pre-exist on
  `upstream/main` (a hardcoded old Alembic head; public banner and property
  field lists missing upstream's new fields). Production `pnpm build` of the
  full stack passes in a `node:22-alpine` container. Completion
  impact: item 9 delivered pending review; routing unchanged by design.

**Implemented — loan application review and agreement stages** (2026-11-15;
[PR #347](https://github.com/brollysolutions/client1/pull/347), mirror vamshisaideep9/client1#51, open for review), branch `feat/loan-status-stages` from `upstream/main`
`e25957f`.

API:
- `LoanStatus` gains `under_review`, `agreement_collected` and
  `agreement_submitted_to_bank`. Migration `a7c9e1b3d5f2` adds them with
  `ALTER TYPE ... ADD VALUE ... AFTER`; the downgrade is a no-op, and api and
  scheduler must be restarted after it.
- The forward-only order is: new, assigned, contacted, docs collected,
  submitted to bank, under review, sanctioned ("Approved"), agreement
  collected, agreement submitted to bank, disbursed, closed. on_hold and
  rejected stay side branches.
- `_TERMS_REQUIRED_STATUSES` adds both agreement stages.
- Client notification text: "approved", plus new stage phrases.
- The 422 says "approved amount and bank".
- The telecaller, admin, reporting and analytics status literals are updated.
- Contracts regenerated.

Web:
- Every status map (progress form, Admin loans, telecaller requests,
  lead-signal filters, the client journey) has the new stages, with
  "Sanctioned" shown as "Approved".
- The client's "Under review" now belongs to the real `under_review` stage;
  `submitted_to_bank` reads "Submitted to bank".
- The amount field reads "Approved amount (₹)".

Evidence (2026-11-15):
- API on the isolated `app_feedback` DB (migrated to `a7c9e1b3d5f2`, one
  head, enum order verified): loan progress/loans/config/telecaller/referral
  conversion/reporting/analytics suites, 195 passed. New tests cover the full
  journey through the new stages, no moving backwards, the "approved"
  notification, and terms required at both agreement stages. ruff is clean.
- Web: lint and typecheck pass; Vitest 128 files / 881 tests pass (new
  `loan-format.test.ts`).
- Playwright (sanction terms, lead filters, telecaller workspace, dashboard
  repairs, staff shell): 25 passed. `loan-media.spec.ts` needs a live API on
  :8000 and was not runnable here.

Security review: terms gating is stricter, disbursal and money flow are
unchanged, and there are no grant or RLS changes. Completion impact: none.

**Implemented — client feedback batch, PR 3: analytics calendar range and
filters** (2026-11-15; [PR #346](https://github.com/brollysolutions/client1/pull/346), mirror vamshisaideep9/client1#50, open for review), branch
`feat/analytics-date-range-filters` stacked on PR 2.

API, `GET /me/analytics`:
- Accepts `date_from`/`date_to`: inclusive IST dates, 422 when only one is
  sent, reversed, in the future, or longer than 366 days. The legacy `days`
  is still accepted.
- The response adds `date_from`, `date_to` and `bucket`. Points are per day up
  to 92 days, then per Monday-start week.
- The effective business line (X-Business-Line, validated against the token)
  is applied explicitly to every query.
- Role filters: `call_status`, `interest`, `loan_status`, `lead_source`
  (Telecaller); `task_type` (Employee); `lead_status` (Agent). A filter for
  another role returns 422.

API, Admin reports:
- `ReportFilters` adds lead source, telecaller, latest call outcome/interest
  (correlated latest-activity subquery), lead status, loan status/type/bank,
  and deal status/property city/category (join on `properties`).
- CSV/XLSX exports carry the same filters.
- New `GET /admin/reports/telecallers` (platform Admin only).
- Contracts regenerated.

Web:
- `components/ui/calendar.tsx` (react-day-picker 10.0.2, styled with tokens,
  no stylesheet).
- `features/analytics/date-range-picker.tsx` and `lib/analytics-range.ts`
  (IST presets, validation, labels).
- `StaffAnalyticsFilterBar` replaces the 7/30/90 toggle; its business-line
  control switches the dashboard line.
- `ReportFilterBar` uses the picker and per-report filters.

Evidence (2026-11-15), API on the isolated `app_feedback` DB:
- `test_staff_analytics_api.py`, `test_reporting_api.py`,
  `test_reporting_service.py`, `test_reporting_rls.py`: 50 passed, including
  new tests for range, weekly bucketing, 422s, role filters, the line switch,
  every report filter, export filters and Telecaller options.
- ruff is clean.

Evidence, web:
- lint and typecheck pass; Vitest 127 files / 879 tests pass (new
  `analytics-range.test.ts`).
- Playwright `staff-analytics.spec.ts` (updated for the picker and filters)
  plus new `admin-analytics-filters.spec.ts`: 5 passed. Screenshots reviewed.
- `pnpm audit --prod`: 0 advisories.
- `pnpm build`: compiled and generated 111/111 pages, then stopped at the
  known Windows standalone symlink EPERM.

Completion impact: none (client feedback).

**Implemented — client feedback batch, PR 2: lead filters and "referred by"**
(2026-11-15; [PR #345](https://github.com/brollysolutions/client1/pull/345), mirror vamshisaideep9/client1#49, open for review), branch `feat/lead-filters-referrer` stacked on
PR 1.

API:
- Migration `f3a5c7e9b1d2` (one head) adds `lead_list_signals(uuid[])`:
  SECURITY DEFINER, `search_path` pinned, EXECUTE only for `api_user`, 1000-id
  cap.
  - It re-checks role (Telecaller/Employee), staff profile, business line and
    assignment (Telecaller assigned, or Employee holding/raising a task).
  - It returns only the client referral code and the latest call's
    disposition/interest. A Telecaller sees only calls they logged; an
    Employee sees the lead's latest call by anyone.
  - No table, grant or policy changes.
- `services/lead_signals.py` gathers that plus the Agent code (`agent_profiles`
  RLS) and loan statuses (`loan_applications` RLS) in three queries per page.
- `TelecallerLeadRead`/detail add `last_interest_level`, `loan_statuses` and
  `referrer`. `EmployeeTaskRead` adds the `lead_*` equivalents (list, detail,
  patch, reopen).
- `status_filter` is an enum (422 on bad input).
- New field-visibility entries: Telecaller/Employee `lead.referrer` ("Referred
  by (ID)", default allow).
- Contracts regenerated.

Web:
- Shared `lead-signal-filters.ts` and `lead-signal-filter-fields.tsx` on the
  Telecaller Leads list and the Employee Tasks list (loan status hidden on Real
  Estate).
- "Referred by" on list rows, the lead detail page and the task detail page
  (plus last call, interest and loan status).

Evidence (2026-11-15), API on an isolated `app_feedback` DB migrated from
scratch:
- `test_lead_list_signals_rls.py`: 11 passed.
- Telecaller, Employee and schema suites: 95 passed, including new
  referrer/interest/loan-status, client-referral, 422 and Admin-hides-referrer
  tests.
- Wider lead/RLS/visibility/system sweep: 282 passed and 2 failed. Both
  failures exist before this branch: `test_single_alembic_head_includes_this_revision`
  pins an old head, and the classification contract lacks
  `agent_payout_details`.
- `alembic downgrade -1` / `upgrade head` round trip passes; ruff is clean.

Evidence, web:
- lint and typecheck pass; Vitest 126 files / 868 tests pass.
- Playwright `lead-signal-filters.spec.ts` (3) plus the existing telecaller and
  staff specs (23) pass against `pnpm dev`. Screenshot reviewed.

Security review: no blocking finding. The deliberate widening is Employees
seeing the latest call outcome/interest enum on leads they hold a task for.

Completion impact: none (client feedback).

**Implemented — client feedback batch, PR 1: ticker, tablet navigation, banner
video length, optional amenities** (2026-11-15; [PR #344](https://github.com/brollysolutions/client1/pull/344), mirror vamshisaideep9/client1#48, open for review), branch
`feat/public-feedback-batch` from `upstream/main` `06b5ae2`.

Web:
- `AnnouncementBanner` renders one static line on `/loans*` and
  `/real-estate*`. On every other page it renders a right-to-left ticker of
  labelled segments, each with its own icon and chip (`TRUST_LINES` gains
  `kind` and `label`).
- The public header shows the links from `md` on a second row (between `md`
  and `xl`). `--site-header-h` is scoped to `.public-site`, so shared property
  rows under the dashboard keep their 4rem offset.
- `AppShell` shows the rail from `md`, collapsed until `lg` (new
  `useMediaQuery`).
- The artwork dialog rejects videos over 60s before upload.
- The project amenities description is optional, and blank is sent as null.

API:
- `BANNER_VIDEO_MAX_DURATION_SECONDS` raised from 30 to 60.
- Video confirm failures return a video-specific 422.
- `ProjectResidenceDetails.amenities_description` is optional, with no
  minimum.
- Contracts regenerated: one field becomes optional.

Evidence (2026-11-15, this worktree):
- Web: lint and typecheck pass; Vitest 125 files / 859 tests pass.
- Playwright against `pnpm dev`:
  - The new `tablet-navigation.spec.ts` passes 10/10. It covers 768, 820 and
    1024 on public and dashboard (collapsed rail, no menu button, no
    horizontal scroll), the phone fallback, ticker right-to-left movement and
    the static single lines. Screenshots were reviewed.
  - In the affected specs (sidebar layout/chrome, service directory, brand,
    property form, dashboard refinement), every failure also fails on an
    untouched `upstream/main` checkout under the same no-API dev setup. The
    branch adds no failure.
- `pnpm build`: compiled, type-checked and generated 111/111 pages, then
  stopped at the known Windows standalone symlink EPERM.
- API:
  - ruff check and format are clean.
  - Targeted suites in Docker: 224 passed and 6 failed. One failure was a new
    test's own fixture, fixed and re-run on the host (schema suite 75 passed).
    The other five are in developer-name, public properties and public
    banners: catalogue caps/fields that share the local DB noted under CS-018.

Not run: the five API failures on `upstream/main` (the Docker engine stopped
mid-session), and the full `mobile-layout.spec.ts` route sweep. Completion
impact: none (client feedback, no SRS requirement change).

**Implemented — property listing form refinements (CS-018)** (2026-11-14; open
for review), branch `feat/property-form-refinements` stacked on PR #342.
- API: `ProjectResidenceDetails` adds `unit_or_plot_area_max_sqft` and
  `uds_area_from`/`uds_area_to`/`uds_area_unit` (ordered-range validation;
  legacy `uds_sqft` still validates), `2_5_bhk`/`3_5_bhk`, and replaces the
  digit ban with a 7+-digit (separator-tolerant) rule. Property media accept
  `image/avif` (sniffed by its `ftyp avif/avis` brand, re-encoded by Pillow);
  360 images accept JPEG/PNG/WebP/AVIF, up to 10 per listing, minimum
  1024 x 512; a failing panorama returns a specific 422. Presign limit 36 → 66
  per hour; media positions up to 21.
- Migration `c7e9a1b3d5f7` (one head): content-type checks on
  `property_submission_media` and `property_media`, position bounds 21/19, and a
  `enforce_max_listing_panoramas` trigger replacing the one-panorama unique
  indexes. Downgrade refuses while incompatible rows exist. No grant/RLS change.
- Web: form fields, labels, ranges, approval dropdown, conditional RERA number,
  common-amenity chips, Description section above media, multi-panorama upload
  with a browser 2:1/size pre-check, AVIF accept lists, display rows
  (`lib/property-details.ts`) and media summaries.
- Evidence: API property/media/sniff suites pass (164) plus new DB constraint
  tests (10th panorama allowed, 11th refused on both tables; AVIF/PNG
  accepted; unknown type refused); the downgrade guard refused correctly with
  test rows present; ruff clean; contracts regenerated. Web: lint, typecheck,
  unit 123 files / 845 tests; new Playwright spec
  `property-form-refinements.spec.ts` passes against `pnpm dev` (screenshot
  reviewed). AVIF encode/decode verified on the dev API's Alpine runtime.
  Locally `test_developer_name_is_published…` fails only because the shared
  local DB holds 270 active apartments against the public 12-per-category cap.
  Not run: a full downgrade/upgrade cycle on a clean database. Completion
  impact: none.

**Implemented — agent listing submit "Input should be greater than 0"**
(2026-11-14; open for review), branch `fix/property-submit-price` from
`upstream/main` `0ae41c0`. Reproduced against the local API: a project listing
with Undivided share 0 returns 422 "Input should be greater than 0" at
`structured_details.project_residence.uds_sqft`, which the web showed only as an
unnamed toast. `lib/property-submit.ts` now rejects an entered UDS that is not a
whole number above 0, checks every whole-number field (unit/built-up/total/plot
area, towers, units, floors, plots, minimum lease) with the same integer parse
used to build the payload, and checks rupee amounts after paise rounding.
`submissionIssuesToFieldErrors` maps API 422 paths (including tagged
`structured_details.<variant>.<field>`) onto form fields, and
`use-submit-property.ts` shows them inline with "Please fix the highlighted
fields." Evidence: the three new validation tests failed before the fix and
pass after; mapping tests added; `pnpm lint`, `pnpm typecheck`, `pnpm test`
(121 files / 831 tests) pass. Not run: a browser walkthrough of the full listing
form (needs real image uploads). Completion impact: none.

**Implemented — "Submitted on" for enquiries and site visits** (2026-11-14;
open for review), branch `fix/request-submitted-labels` from `upstream/main`
`bd49ff2`. Visibility confirmed on the local API before the change: a client's
new enquiry and site visit appear on the assigned Telecaller's lead page and as
the newest rows in Admin Operations; another Real Estate Telecaller gets 404 and
a Real Estate Agent sees neither. Change: `telecaller-request-details.tsx`
("Enquired"/"Scheduled" → "Submitted on", listed before "Visit on") and
`operational-records-view.tsx` (enquiry "Created" and site-visit "Requested" →
"Submitted on", first field; "Preferred slot" → "Visit on"). Evidence: new
unit tests for both Admin records; new Playwright spec
`request-submitted-on.spec.ts` passes against `pnpm dev` with a mocked API
(screenshot reviewed); `pnpm lint`, `pnpm typecheck` and `pnpm test` (121 files /
826 tests) pass. Completion impact: none.

**Implemented — security audit fixes, PR 5/5: agent KYC canonical copies**
(2026-11-14; merged as PR #340, mirror #44 open), branch `security/agent-kyc-canonical-copy`
stacked on PR 4. Audit finding #6 (dev storage: the same presigned policy
accepted an overwrite of a verified PDF with HTML bytes, 201). Submit verifies
size and sniffs the real type (`storage.sniffed_content_type`; JPEG/PNG/WebP/
PDF only, so MP4 bytes are refused), then `media_processing.canonicalize_object`
writes each document once to `agent-applications/canonical/{jti}/{hex}-{doc}`
(ClamAV for PDFs, Pillow re-encode without metadata for images, in the shared
bounded media slot). The row stores only canonical keys; staged uploads are
deleted after commit. Malware or an unusable image returns 422 and removes the
attempted copies and staged uploads; scanner/storage unavailability returns
502, keeps the staged uploads and does not burn the ticket; a lost ticket race
or failed DB write removes the copies. Canonical keys sit outside every
ticket's claimable prefix and inside the orphan-purge prefix. Evidence: intake,
storage-sniff, application RLS, business-line immutability and Admin agent
suites 79 passed (new tests: canonical storage and cleanup, per-document type
pass-through, MP4 refusal, malware, scanner outage with same-ticket retry,
forged canonical key); ruff clean; OpenAPI unchanged. Not run: an end-to-end
upload against real object storage for this branch (dev runs `main`).
Completion impact: none.

**Implemented — security audit fixes, PR 4/5: sanction and disbursal need
terms** (2026-11-14; merged as PR #339, mirror #43 open), branch `fix/loan-sanction-terms-required`
stacked on PR 3. Audit finding #5 (live probe: `new` → `disbursed` with no
terms returned 200). `services/loan_applications.py` raises
`SanctionTermsRequired` (422 "Add the sanctioned amount and bank before marking
the loan sanctioned or disbursed.") when a status change lands on `sanctioned`
or `disbursed` without `amount_sanctioned` and a bank; the Telecaller and Admin
routes map it. Web: `LoanProgressForm` opens the terms block for a forward move
to "submitted to bank" or later, `validateLoanProgressTerms` gains `bankId` and
`requireSanctionTerms`, and the bank select carries an inline error. Evidence:
new parametrized API tests (no terms / amount only / bank only × sanctioned /
disbursed; nothing changes, `disbursed_at` stays NULL), same-update and
saved-terms success paths and the Admin route; they fail 7/7 with the rule
disabled. Loan progress 32 passed; loan progress, referral conversion, loan
config, commission, fee cashback, agent earnings, reporting, telecaller and
payout-link suites 233 passed plus 6 corrected new-test cases; one
`test_reporting_service.py` case failed once in the combined run and passed in
two isolated reruns (order-dependent, untouched). Web: lint, typecheck, unit
121 files / 824 tests; new Playwright spec `loan-sanction-terms.spec.ts` passes
against `pnpm dev` with mocked API (screenshot reviewed). OpenAPI unchanged.
Completion impact: none.

**Implemented — security audit fixes, PR 3/5: payout reject race**
(2026-11-14; merged as PR #338, mirror #42 open), branch `fix/payout-reject-race` stacked on PR 2.
Audit finding #4. `services/payments.py::reject_payout` now loads the payout
with `SELECT … FOR UPDATE`; `approve_payout`'s conditional UPDATE waits on that
lock and returns `PayoutStateError` (409) once the row is rejected, and a
reject after approval sees the advanced status and returns 409. New tests:
`test_concurrent_approve_and_reject_have_exactly_one_winner` (8 racing rounds;
exactly one 200 and one 409, stored status/checker/rejector/ledger match the
winner) and `test_reject_after_approval_conflicts_and_keeps_paid`. Evidence:
with the lock temporarily removed the race test fails (`[200, 200]`); with it,
payout, commission-payout, cashback-payout, referral-admin and payout-RLS
suites pass (110); ruff check/format clean. Completion impact: none.

**Implemented — security audit fixes, PR 2/5: enquiry and site-visit
scoping** (2026-11-14; merged as PR #337, mirror #41 open), branch
`security/re-enquiry-visit-scope` stacked on PR 1. Audit finding #3 (live
probe: a Real Estate Agent token listed 81/81 enquiries and 128/128 site
visits). `GET /enquiries` and `GET /site-visits` filter on
`user_uuid = caller`; migration `b4d6f8a0c2e3` (additive policy replacement,
one head) removes `agent` from both policies' line-staff role list, with the
admin, owner and telecaller/employee/sub_admin branches unchanged. Tests:
`test_enquiries_rls.py` / `test_site_visits_rls.py` now assert an Agent sees
nothing; new parametrized API tests assert Telecaller/Employee/Agent tokens
never see another client's rows. Evidence: migration downgrade/upgrade with
live `pg_policies` inspection each way, `alembic heads` = `b4d6f8a0c2e3`;
enquiry/site-visit API+RLS 52 passed; telecaller, vehicle-arrangement,
property-deal and Admin coverage-contract suites 76 passed; ruff check/format
clean (542 files); exported OpenAPI identical to the committed contract.
Completion impact: none (security hardening).

**Implemented — security audit fixes, PR 1/5: Next.js 15.5.28** (2026-11-14;
merged as PR #336, mirror #40 open), branch `security/nextjs-15-5-patch` from `upstream/main`
`12a2aec`. Audit finding #2: `pnpm audit --prod` reported one critical
(GHSA-2464-fhr4-w9xw, image-optimizer RCE with SVGs) and one high
(GHSA-p3m5-59mp-jv5r, Server Actions DoS) advisory for `next` 15.5.27, patched
in 15.5.28. `next` and `eslint-config-next` now resolve to 15.5.28 (`^15.5.28`
ranges, lockfile pinned); no other package changed. No product behavior or
API contract change. Evidence: `pnpm audit --prod` reports no known
vulnerabilities; `pnpm lint` and `pnpm typecheck` pass; `pnpm test` 121 files /
822 tests pass; `pnpm build` in a clean `node:22-alpine` container (host build hits the known Windows standalone-symlink EPERM) compiles Next.js 15.5.28 and generates 111/111 pages, exit 0. Completion impact: none (security maintenance).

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
`feat/agent-dashboard-refinements` from `upstream/main` `a927f60`. Lead name
required; expiry policy copy, same-Agent Resubmit and 7-day reminder;
encrypted Agent bank/UPI payout details; "Hi <name>" Agent home; 5 MB
image/document upload limits. Decision record: CS-017 in
`current-implementation-state.md`.
- Name: `AgentLeadCreate.name` is required (trimmed, 1-100); an Agent PATCH
  cannot clear it. The introduce form marks it required with an inline error.
- Expiry: migration `f8a0c2e4b6d1` replaces
  `enforce_agent_lead_expiry_immutable` so the expiry columns may be reset only
  when the service sets `app.agent_lead_resubmit`, the originating Agent,
  mobile and line are unchanged, the client is unregistered, the lead is not
  converted/closed, the new deadline is in the future and `resubmit_count`
  advances by one. The cross-Agent no-reset trigger is unchanged.
  `POST /agent/leads/{id}/resubmit` (409 when ineligible) keeps any current
  Telecaller assignment and re-offers an unassigned lead to auto-assignment.
  `AgentLeadRead.resubmittable`. Hourly `remind_agent_lead_expiry` job sends one
  reminder per window with 7 days left when the client hasn't registered.
  Agents see the 30-day policy instead of a day countdown.
- Payout details: migration `a1b3d5f7c9e2` adds `agent_payout_details`
  (AES-256-GCM blobs bound to the Agent profile and field, masked hints,
  owner-only RLS, `erase_agent_payout_details` SECURITY DEFINER for account
  erasure). New setting `PAYOUT_DETAILS_ENCRYPTION_KEY` (base64 32 bytes; dev
  fallback key only when `ENV=development`; elsewhere the feature answers 503).
  `GET/PUT/DELETE /agent/payout-details` return hints only;
  `GET /payouts/recipients/{user}/saved-destination` and
  `/payouts/agents/{profile}/saved-destination` decrypt for a payout maker,
  refuse self, audit every reveal and send `Cache-Control: private, no-store`.
  Settings card for Agents; "Use saved payout details" in the payout and
  commission dialogs. `cryptography` declared explicitly (already locked).
- Uploads: banner/offer images 2→5 MB, campaign images 4→5 MB, provider logos
  1→5 MB; video stays 20 MB.
Evidence (this session): new `test_agent_dashboard_refinements.py` 33 passed;
affected suites (agent, lead ownership, leads RLS, expiry job, scheduler,
banners, loan config, campaign media, payouts, delete account, admin coverage,
RLS coverage, auth leads, auto-assignment, business-line contract, offers)
298 passed, 1 skipped, 6 failed. The same 6 fail identically on unmodified
`upstream/main` `a927f60` (requirement keys outside notes/property_id/
product_slug are rejected with 422); pre-existing, not addressed here.
Migrations upgrade from base, downgrade -2 and upgrade again on a scratch
database; one head. Ruff check/format clean. Web: lint, `tsc`, vitest 822
passed; Playwright `agent-dashboard-refinements.spec.ts` 5 passed (greeting,
required name, policy + resubmit, masked payout details at 360px, not shown
to clients).

**Implemented — staff dashboard feedback batch, PR C: personal analytics**
(2026-11-14; merged as PR #333, mirror #37), branch `feat/staff-analytics`
stacked on PR B (#332). Item 7.
- API: `GET /api/v1/me/analytics?days=` (clamped to 7/30/90; 422 outside
  1-365). Role and every filter come from the session: Telecaller (own calls
  and assigned leads), Employee (own tasks), Agent (leads they introduced,
  own commissions), Sub Admin (banners/offers they created). Clients and
  Admin get 403 (Admin keeps `/dashboard/analytics`). Days are India Standard
  Time; task completion uses `updated_at` of completed tasks (no completion
  timestamp exists). Part-to-whole parts come in a fixed category order so a
  part keeps its color.
- Web: "My analytics" (`/dashboard/insights`, Insights nav for the four
  roles): KPI tiles, a day-by-day stacked bar chart (Recharts, lazy-loaded via
  `next/dynamic`, tooltip, legend, table view), segmented share bars and
  ranked bars with visible labels, and a funnel with step conversion.
- Dependency review: `recharts@3.10.1` (MIT, released 2026-07-25, three
  maintainers, no install scripts) and peer `react-is@19.2.7` (matches the
  installed React), both pinned exactly; 37 packages added to the lock.
  `pnpm audit --prod` reports no advisory in that tree; it does report two
  pre-existing advisories in `next` (GHSA-2464-fhr4-w9xw critical,
  GHSA-p3m5-59mp-jv5r high) that this change does not touch.
- Palette: reference categorical slots 1-4 validated with the dataviz
  validator (all checks pass; two slots under 3:1 on white, so every chart has
  visible labels or a table view).
Evidence (this session): `test_staff_analytics_api.py` 5 passed (own data
only, other people's calls/tasks excluded, range clamp, role gating) plus
telecaller API 37 passed together; full web vitest 811 passed; lint and `tsc`
clean; Playwright 26 passed including the new `staff-analytics.spec.ts`
(figures, chart, legend, table view, period switch, 360px fit, Client
redirect).
Recommended: Opus 5.5 / high.

**Implemented — staff dashboard feedback batch, PR B: per-application lead
workspace** (2026-11-14; PR #332, mirror #36, open for review), branch
`feat/telecaller-application-workspace` stacked on PR A (#331). Items 1, 4 and 6.
- Data: migration `e7a9c1b3d5f8` adds nullable `lead_uuid` to `enquiries`
  and `site_visits` (stamped from `ensure_client_line_lead_for_user`; existing
  rows backfilled to the same client's Real Estate lead live at creation) and
  five nullable request links on `lead_activities` with
  `ck_lead_activities_single_request_link` (at most one). `ON DELETE SET NULL`.
  No grant or policy change.
- Why re-applications mixed: a converted lead is reused by
  `_ensure_client_line_lead` (`status != closed`), so every later application
  lands on the same lead. Kept that model; the lead page now separates work
  per request instead.
- API: Telecaller detail adds `opened_at`, card/insurance requests, property
  enquiries (with the client's message), site visits and `latest_request`;
  `loan_type_name` is now the readable label, not the slug. Calls accept an
  optional `request` (`{kind, id}`) validated against the same lead (422
  otherwise). New `GET /telecaller/leads/{id}/client-history` returns every
  journey of that client on the line assigned to the caller, with the
  caller's own calls. Leads list and home add `latest_request`; Admin
  `GET /admin/leads/{id}/details` adds `requests` (client shape unchanged).
- Web: "Applications & requests" cards, per-request workspace (loan pipeline,
  deal, or details), "About" on the call form, call log scoped to the request
  with a full-screen filtered log, Client history window, applied times on the
  leads list, home and Admin lead dialog.
- Security review: every new read starts from a lead assigned to the caller;
  client history filters own calls explicitly on top of
  `lead_activities_rls`. Pre-existing, not changed here: `enquiries_rls` and
  `site_visits_rls` let any same-line agent, employee, sub admin or telecaller
  read all enquiries/visits (including contact fields) at the database level.
  Recommend a separate tightening change.
Evidence (this session): alembic one head, upgrade/downgrade/upgrade clean on
the dev DB; affected API suites 291 passed, 5 failed — the same 5 fail on
clean `upstream/main` (`test_lead_detail_ownership_api` requirement-key
validation x3, `system/test_cms_activation` x2); telecaller + activity RLS
36 passed after the review fix; full web vitest 806 passed, lint and
`tsc` clean; Playwright (mocked API, dev server) 23 passed including the new
`telecaller-request-workspace.spec.ts` (separate applications, scoped and
full-screen call log, client history, 360px fit).
Recommended: Opus 5.5 / high.

**Implemented — staff dashboard feedback batch, PR A: shell quick wins**
(2026-11-13; merged as PR #331, mirror #35 open), branch
`feat/staff-shell-quick-wins` from `upstream/main`
`5d69cde`. Items 2, 3, 5 and 8 of a 9-item telecaller/staff list.
Requirement coverage unchanged; no migration, RLS or new endpoint.
- Sidebar: `shell-state.ts` no longer fixes operational roles. Every role
  has the collapse toggle; staff default expanded and keep their choice in
  guarded `localStorage`; the Client still starts collapsed each session.
- Add transaction: `telecaller-add-txn-dialog.tsx` replaces the inline
  four-column form (bank defaults to the application's bank, date to today,
  ₹ prefix with exact and compact preview, % suffix, 44px buttons on phones);
  the history table becomes a card list below `sm`.
- Assignment toast: `AssignmentToaster` reads the caller's own notification
  feed (no new API) and shows "N new leads/tasks have been assigned to you"
  with a View action, once per notification per tab, refreshing every 2
  minutes and on tab focus through a new silent `refreshNotifications`.
- Notes: `STAFF_NOTE_MAX_CHARS = 10_000` for call-log notes, field-task notes
  and Employee task notes (was 1,000 characters, about 170 words); the UI
  limit is 1,500 words with a live counter and auto-growing field.
Evidence (this session): telecaller + employee API tests 51 passed in a
`python:3.13` container on the compose network; ruff check/format clean;
OpenAPI diff is the three `maxLength` values only (generated TS unchanged);
full web vitest 802 passed (form-surface registry updated for the new
dialog and note field), `pnpm lint` and `tsc --noEmit` clean, production
build passed in a clean `node:22-alpine` container (the Windows host build
compiles and prerenders 110/110 pages but cannot write the standalone
symlinks: EPERM); Playwright against the dev server: new
`staff-shell-quick-wins.spec.ts` (toast, collapse persistence, dialog at
360/768/1024/1440) plus `sidebar-chrome` and `sidebar-layout` passed.
Recommended: Opus 5.5 / high.

**Implemented — client feedback batch, PR B: Resale filter and Share / Refer
links** (2026-11-13; merged as PR #329), branch `feat/resale-share-refer` stacked on PR A. Web
only, no contract or schema change:
- Resale: "New or resale" filter (from the existing `structured_details.sale_type`;
  rent listings never match), an "Age of property" filter (under 5 / 5 to 10 /
  10+ years) once Resale is chosen, filter chips, and a "Resale" badge on
  dashboard and public property cards.
- Share sends the plain public page, with no referral code.
- Refer sends `/register?ref=CODE&return_to=/dashboard/properties/<id>`.
  Register keeps a visible "Log in" link carrying the code and destination;
  Login keeps them on its "Sign up" link and explains invite codes apply to new
  accounts. An existing number on Register gets a "Log in" action instead of a
  dead end. The latest link opened wins before sign-up; the captured code is
  cleared after registering. `return_to` is still limited to `/dashboard`
  paths by `dashboardReturnTo`; attribution, self-referral and first-claim
  rules stay server-side and unchanged.
Recommended: Opus 5.5 / high (auth redirect and referral attribution).

**Implemented — client feedback batch, PR A: dashboard and browse UI fixes**
(2026-11-13; PR #327, mirror #32, open for review), branch `feat/client-feedback-ui` from `upstream/main`
`6f60cd8`. One of three stacked PRs for an 11-item client list (A: UI fixes,
B: Resale filter + share/refer links, C: site-visit reschedule + party size).
Lease/rent needed no work: `ListingIntent.rent` is already "Rent / Lease";
card badges now say "For rent / lease" consistently. PR A, web only, no
contract or schema change:
- Bookmark/Compare buttons painted over the sticky dashboard header and search
  bar while scrolling (card overlay `z-20` joined the page stacking order);
  the card image now isolates its stacking context, and buttons are 44px.
- Every property subtype (9, grouped Residential / Plots & land / Commercial)
  on the client Real Estate dashboard home (not the public site, per client).
  Follow-up fix (2026-11-13, branch `fix/property-type-cards`): the tiles
  went back to the illustrated ExploreArtCard treatment (per-subtype artwork
  from `PROPERTY_SUBTYPE_ARTWORK`, one-line description, Explore footer)
  after the client found the small menu icons looked worse than the old cards.
- Budget filter: stepped slider to ₹20 Cr+ plus optional digits-only Min/Max
  rupee fields; filter state is now whole rupees (`budgetMin`/`budgetMax`),
  old `priceMin`/`priceMax` lakh links still read.
- Support ticket dialog: compact content-sized panel with status, topic,
  message and a next-step line (resolution note stays staff-only).
- Calculators inside the Client and Telecaller dashboards
  (`/dashboard/calculators`), reusing the public registry and islands.
- Banner position counter ("2/4") on Home, Financial Services and Properties.
Recommended: Opus 5.5 / high.

**Implemented — synthetic demo media for every media surface** (2026-11-13;
merged as PR #326, mirror #31),
branch `feat/demo-media-seed`. Development seed only; requirement coverage
unchanged. New `app.scripts.demo_media` generates JPEG artwork per campaign
surface, property photos and a 4096x2048 seamless equirectangular panorama
with Pillow. A committed 74 KB synthetic MP4 (8 s, muted, H.264 from the
media runtime's pinned FFmpeg 8.0.1) is the banner video. `seed_demo` adds
idempotent, fixed-id rows: 6 artwork assets, 1 banner video asset, 5 LIVE
banners (3 with video, none on the dashboard or the one-slot sponsor
placement), artwork on the pending banner and the active offer, 3 photos plus
1 panorama per demo property, 2 photos plus 1 panorama per pending submission,
and a loan photo (sanitized on confirm) plus a loan video (queued for the
scheduler/media-runtime pipeline). Unit tests check the generated media
against the real artwork-spec, panorama, MP4-sniff and banner-placement rules.
Known product bug found, not fixed here: API containers cannot resolve
`media-runtime`, so `POST` banner-video uploads fail.

**Implemented — Spaces public reads via per-object ACL** (2026-11-13; merged as
PR #325, mirror #30), branch
`fix/spaces-public-object-acl`. On the live dev Space, CORS applied (200) but
`put_bucket_policy` returned 403 for every policy shape, even with a
full-access key; `public-read` object ACLs work with the app's limited key.
New `SPACES_PUBLIC_OBJECT_ACL` (default off; MinIO keeps its bucket policy)
adds a policy-signed `acl=public-read` to presigned POSTs for `public/` keys
and `ACL=public-read` to `copy_object`/`put_object_bytes` for `public/`
destinations; private and look-alike keys never get an ACL.
`configure_storage` skips the bucket policy in this mode and writes its
probes through `storage._public_acl`. Evidence: storage/configure/config tests
101 passed, droplet contract tests 9 passed, API ruff clean. Live droplet
verification is recorded on the PR.

**Implemented — DigitalOcean Spaces object storage for dev and production**
(2026-11-13; merged as PR #324, mirror #29), branch `feat/spaces-object-storage`. Infra, API tooling and docs;
requirement coverage unchanged; no upload-flow, schema, RLS or contract change.
Recommended: Opus 5.5 / high. The dev droplet overlay now requires every
`SPACES_*` value from `.env`, clears dev's `localhost:9000` public endpoint and
passes the Space origin to web as `NEXT_PUBLIC_ASSET_HOST` (credentials reach
only api and scheduler; MinIO stays profile-disabled). New
`app.scripts.configure_storage` applies an exact-origin CORS rule and a
`public/*`-only `s3:GetObject` policy, then probes anonymously: listing,
private and `public`-look-alike objects denied, `public/` readable, untrusted
origin refused; it emits the production evidence booleans. Outside development
`SPACES_PUBLIC_ENDPOINT_URL` must also be https. Dev and production runbooks
document Space creation, limited keys and the full-access fallback for
`--apply`. Verified: boto3 1.43 presigns path-style on the regional endpoint;
targeted API tests 90/90 in a `python:3.13` container on the compose network;
droplet contract tests 9 passed (35 subtests); full API ruff check/format pass
(526 files); rendered droplet compose shows correct env per service and fails
on a missing `SPACES_*`. Full API pytest suite was still running at commit
time with 5 failures in files this change does not touch; result is recorded
on the PR. Live droplet rollout (`configure_storage --apply --verify`, demo
media, browser upload) follows the PR.

**Implemented — loan-page content and insurance unpublish** (2026-11-12; merged as PR #322),
branch `feat/loan-pages-content-insurance-unpublish`, stack 4 of 4 on
`feat/seo-titles-homepage-copy`. API data migration plus web; requirement
coverage unchanged. Recommended: Opus 5.5 / high (xhigh for the migration
review). Additive data-only migration `d4f6a8c0e2b5` (single head) writes the
client-approved Home Loan and Personal Loan summary, description, highlights,
eligibility, documents and FAQ only where the untouched 73f4c2a91d6e seed copy
remains, so Admin edits survive; it unpublishes the four insurance products and
clears `homepage_featured` with them (`ck_loan_types_homepage_featured_is_public`).
No DDL, grant, RLS or contract change. Web: `FINANCIAL_SERVICE_SEO` gives the
16 catalogue slugs their supplied title, description and H1 (label/summary
fallback); `FINANCIAL_SERVICE_SECTIONS` renders the drafted RBI LTV table,
rate factors, borrowing limits and steps for Home and Personal Loan; loan
Service schema is scoped to Hyderabad and Telangana. Evidence: API tests in a
`python:3.13` container on the compose network (the API image's pinned Alpine
packages no longer resolve) 31 passed, 0 skipped, including the TEMP-table
migration test (seed rows updated, Admin-edited rows untouched, idempotent,
insurance unpublished and unfeatured, downgrade restores); API ruff check and
format pass; `alembic heads` = `d4f6a8c0e2b5`; web loan-page and metadata
tests 55/55, typecheck and lint pass.

**Implemented — public titles, H1s, meta and homepage copy** (2026-11-12;
[PR #321](https://github.com/brollysolutions/client1/pull/321), mirror
vamshisaideep9/client1#26), branch `feat/seo-titles-homepage-copy`, stack 3 of 4 on
`feat/client-facts-copy-seo`. Web only; requirement coverage unchanged.
Recommended: Opus 5.5 / high. The supplied titles, H1s and meta descriptions
(sheet v2) are applied to 13 static public pages and 18 calculators;
compound-interest gets a shortened branded title. Calculator pages keep
appending `| Dhanadhara`; every rendered title is unique and at most 60
characters. Home gets a visible H1 intro band, the drafted loans/property bands,
a 4-step "How it works", partner copy and 5 FAQs; insurance wording leaves Home,
`/loans` and the fallback hero; property copy says title documents are
reviewed and recommends the buyer's own lawyer. "Cookie Notice" becomes
"Cookie Policy". Privacy and Terms keep their proper-noun H1s.

**Implemented — client facts and About page** (2026-11-12;
[PR #320](https://github.com/brollysolutions/client1/pull/320), mirror
vamshisaideep9/client1#25), branch
`feat/client-facts-copy-seo`, stack 2 of 4 on `feat/brand-logo-sidebar-trust-lines`.
Web only; requirement coverage unchanged. Recommended: Opus 5.5 / high. Contact
defaults are now the client-confirmed public details (+91 90100 53010,
dhanadhara@gmail.com, Monday to Saturday 10 AM to 6 PM with Sunday closed, APHB
Colony, Vikarabad); env overrides and the production guard remain, and the
guard now pins the retired sample number rather than the default.
`BUSINESS_FACTS` (proprietorship of R Rohini, Udyam UDYAM-TS-28-0042986, 2026,
5 advisors, English/Hindi/Telugu) feeds the footer, a new `/about` page
(sitemap and footer link) and a FinancialService node on Home and About built by
`organizationJsonLd()`; JSON-LD is escaped with `jsonLdScript`. Stacks 3-4:
titles/H1/meta and homepage copy, then loan-page content and insurance unpublish.
Evidence: targeted Vitest 17/17 (site, organization/About, footer, footer links),
typecheck and lint pass; full Vitest on `7652f33` was 751/752, the one failure
being the missing `/about` loading-fallback registration, now added
(loading coverage 20/20).

**Implemented — brand chrome: original logo, caption, white sidebar, trust
lines** (2026-11-12; [PR #319](https://github.com/brollysolutions/client1/pull/319),
mirror vamshisaideep9/client1#24), branch `feat/brand-logo-sidebar-trust-lines` from
`upstream/main` `07cf748`. Web only (plus the email logo height); requirement
coverage unchanged. Recommended: Opus 5.5 / high. Generated lockups carry a
"Wealth & Growth" caption (960x232 horizontal, 960x930 stacked); every white
logo treatment is gone (dark themes still lighten the artwork); the dashboard
rail is #FFFFFF with navy text and the dark theme keeps its navy rail; action
hover no longer aliases the rail token; the footer is light; the trust banner
is a left-to-right ticker showing the lender line on `/loans*`, a property line
on `/real-estate*` and both elsewhere. Evidence (2026-11-12): web lint and
typecheck pass; Vitest 744/745 with one unrelated banner-asset timeout under
load that passes alone (5/5); API brand tests 8/8; production build passes in
a clean worktree with `output: "standalone"` disabled there only (Windows
symlink EPERM); affected e2e against that build surfaced stale navy-rail
assertions and a dark footer/closer colour clash, both fixed.

**Implemented — development seed expansion and lender policy catalogue**
(2026-11-12), branch `feat/dev-seed-roster-lender-policy` from `upstream/main`
`07cf748`; [PR #318](https://github.com/brollysolutions/client1/pull/318) (mirror vamshisaideep9/client1#23), merged as `1cead74`. Development-only seed scripts; requirement coverage unchanged and no
API, schema, permission or contract change. `seed_dev_roster` adds 14 role
accounts (2 Clients; 2 Agents, Telecallers and Employees per line) with
one-time generated passwords and 10 published listings. `seed_lender_policy`
replaces the development provider catalogue with 303 offers from 136 providers
transcribed from the user's `Bank loan policy.xlsx` (as of 2026-08-31),
dry-run by default, preserving credit-card/life-insurance offers and any
provider a loan application references. Evidence: see the change log row in
`implementation-plan.md` dated 2026-11-12.

**Delivered — 2026-11-11 product batch** via
[PR #317](https://github.com/brollysolutions/client1/pull/317), merged as
`07cf748`. Original record:

**Public UI quick wins** (2026-11-11), branch
`feat/public-ui-quick-wins` from `upstream/main` `966c48b`; stack 1 of 6 for
the 2026-11-11 product batch. Web only; requirement coverage unchanged.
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

**Implemented — development droplet deployment overlay** (2026-11-02),
branch `chore/dev-droplet-deployment` from `upstream/main` `16d9e14`;
[PR #309](https://github.com/brollysolutions/client1/pull/309).
`infra/dev-droplet/` runs the existing development stack on one DigitalOcean
droplet: PostgreSQL, Redis and PgBouncer publish no host port; API and web
bind only to `127.0.0.1` behind host Caddy; credentials are freshly
generated by `init-env.sh` (which refuses to overwrite or accept allow-all
ranges) and Compose fails closed when one is missing; both API processes get
the same HTTPS CORS/origin and trusted-proxy settings; every long-running
service restarts after reboot. MinIO is disabled on the droplet (user
decision, 2026-11-03): `minio/minio` and `minio/mc` are no longer published on
Docker Hub or quay.io, so the first droplet `up` failed to pull them. Uploads,
managed media and banner images do not work there; database-backed journeys
do. The local dev stack is unchanged but cannot pull those images on a fresh
machine either. Caddy answers 403 to clients
outside the IP allowlist before any proxying, and the droplet checks out only
`apps/api`, `apps/web`, `apps/media-runtime` and `infra/dev-droplet`. Because
`ENV=development` returns one-time codes in API responses by design, that
allowlist is the host's access boundary and the runbook says so. The only
host is `dev.dhanadhara.com`; the apex and `www` stay reserved for
production. The runbook's sparse checkout runs
`init --cone` before `set`: on the real Ubuntu 22.04 droplet, Git 2.34 kept
non-cone patterns (even with `set --cone`) and dropped the root compose files.

Fresh local evidence: 7 new overlay tests pass, including executing
`init-env.sh`; the three-file stack renders with Docker Compose 5.4.0 to
the intended ports, restart policies and environment, and a missing secret
aborts rendering. Caddy 2.6.2 (Ubuntu 24.04's packaged version) adapts the
Caddyfile with the 403 rule first on both hosts; this caught and fixed a
directive-order bypass where `handle` would have run before the allowlist.
Not verified: a real droplet, DNS, certificate issuance and browser journeys.
No application, API, schema, contract or dependency change; requirement
coverage is unchanged. Development data only — production launch gates remain
NO-GO.
**Implemented — production audit remediation** (2026-10-12),
branch `security/production-audit`; [PR #308](https://github.com/brollysolutions/client1/pull/308).
OTP budgets and consumption are atomic across concurrent verification/resends.
Payout settlement locks the current row and cannot recreate credit after a
reversal. SMTP failures no longer log provider-echoed PII. Browser response-body
failures return the existing unavailable result; server fetch preserves Next's
dynamic-render signals and defaults to localhost only in development. The media
CSP permits private video on the configured storage origin. Published runtime
and development dependency fixes are locked, including Next 15.5.27 and Vitest
4.1.11. Existing roles, RLS, publication filters and financial contracts remain.

Fresh local evidence: lint/typecheck, 714 web tests, production compilation,
11 release Chromium tests, the actual-response CSP probe, 208 infrastructure
tests (one platform skip), API lint/format, fresh migrations, one migration head
and unchanged OpenAPI pass. OTP and payout concurrency regressions were reproduced
before remediation and pass afterward. The linked PR records the full API and
Linux standalone CI results; partial local API runs are not passing evidence.
Windows standalone output needed a local dependency junction after a symlink
permission warning. Python's production/full dependency scans and Node's
production scan are clean. The full Node audit still reports development-only
`braces@3.0.3` (GHSA-vfj7-8cjw-p6xm), used solely by Next's ESLint glob chain;
the suggested 3.0.4 is unpublished and no advisory is suppressed.

Requirement coverage is unchanged. Next priority: require the linked CI gates,
human review and existing production environment/capacity/recovery evidence
before deployment. No live provider or customer-data operations were performed.
The self-contained public HTML stays a separate local deliverable; earlier
upstream #307 and origin #13 are closed unmerged. This task has one upstream PR.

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
`feat/auth-actions-footer`. The collapsed Client rail uses the original
transparent DD symbol in white, centered above the expand control. Expanded
branding and mobile drawers retain their existing layout, with keyboard focus,
role navigation and motion preserved.

Fresh verification: lint, typecheck, all 706 unit tests in 108 files, the env-free
production build and seven targeted Chromium journeys pass. Browser evidence
covers all six roles, 1365/1440px desktop and 320/390/768px mobile layouts,
keyboard focus restoration and reduced motion. Collapsed, expanded and mobile
screenshots were inspected; design/Apple and source review found no change-owned
defects. The existing public-data timeout and Windows standalone tracing build
warnings remain. Other browser engines were not exercised. Requirement coverage
and release status are unchanged.

Reviews: [upstream](https://github.com/brollysolutions/client1/pull/304) and [origin](https://github.com/vamshisaideep9/client1/pull/10).
Next priority: verify real storage uploads and close existing release/performance
evidence gaps.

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

**Implemented (2026-09-12) — upstream sync PR setup; activation pending**, on
`feat/production-environment-evidence`, baseline `f509382`. The destination-only
scheduled/manual workflow reuses the existing `SYNC_PAT`, preserves both Git
histories, stops on conflicts and opens one sync PR at a time. It never merges,
force-pushes or writes protected branches. Fourteen focused tests pass, covering
real merge histories, dirty work, conflicts, duplicate/closed PRs, failures and
retry behavior; full script discovery has 104 passed and one expected Windows
skip. Ruff, Bash syntax, workflow YAML/trigger/credential and diff checks pass.
Application/API/browser suites are not rerun for this workflow-only scope. No dependency,
application, credential, deployment-policy or requirement-coverage change.
Activation is included in destination [PR #4](https://github.com/vamshisaideep9/client1/pull/4).
The tracked setup is reviewed in [upstream PR #298](https://github.com/brollysolutions/client1/pull/298).
The local approval hook rejected the explicitly user-requested merge; the
schedule and PAT's PR-creation access cannot yet be verified on destination
`main`. See the [operator guide](../../.github/UPSTREAM-SYNC.md). Next step:
merge the activation PR, then inspect the first hosted sync run. Existing
application CI/security and launch blockers remain unchanged.

**Implemented (2026-09-12) — frontend delivery fixes; speed budgets remain open**, on
`feat/production-environment-evidence`, baseline `68091c6`, for
[PR #297](https://github.com/brollysolutions/client1/pull/297).
The user confirmed Dhanadhara as the target of the supplied BrollyAI measurement
principles. Responsive artwork stops hidden mobile requests, logos and bundled
banners use sized derivatives, nginx compresses RSC, and calculators load their
own implementation with reserved loading space. Home CTA contrast is corrected.
Source copy, brand, interactions, exports, financial logic and safeguards remain.

Fresh checks: lint/typecheck and 620 unit tests pass; 49 Playwright cases pass,
including all 18 calculators, four widths and six dashboard roles. Script tests
finish with 90 passed / one expected Windows skip. Exact nginx syntax and real
gzip/body-integrity probes pass. Synthetic production build exits 0 with 95/95
routes and the known Windows standalone symlink-copy warning; complete Linux
packaging is unverified locally. The full API/monolithic gate was not rerun for
this frontend/nginx-only increment; earlier branding API evidence below remains
historical. New resource tests join the existing release-browser configuration.

The [audit](frontend-performance-audit-2026-09-12.md) retains eight-route resource
inventories and 18 valid Lighthouse samples per version. Mobile resource transfer
falls Home 524.6→259.2 kB, EMI 611.7→365.0 kB and Real Estate 648.8→370.3 kB;
EMI mobile median LCP changes 4253→3731 ms and CLS 0.225→0. Candidate mobile
performance medians are Home 62, EMI 63 and Real Estate 58: all three routes miss
performance/LCP/TBT budgets. Home/Real Estate timings do not improve, and one desktop EMI run
has 0.144 CLS. Accessibility/metadata findings, CPU warnings, optimizer-cache
limits and the unresolved footer/font shift remain explicit. No field speed,
deployment, production readiness or complete accessibility claim is made.
Coverage stays 100% of 79 requirements. Next performance priority is measured
hydration/layout work; target-host and production-evidence release gates remain.
Application candidate: `bbf613d`. The closed PR #296's branding/mobile changes
are included in #297. Since `origin` is now outside the fork network, the same
commits are mirrored to upstream `fix/frontend-delivery-audit` for review against
`main`; the origin contribution branch remains pushed. No merge or deployment.
PR #297 is **draft/release blocked** after hosted dependency auditing on
`3d30438` reports two critical and one high advisory in existing Next/Sharp
dependencies. Package/lockfiles were not changed by the performance increment.
The hosted secret scan passes and main verification is still running at handoff.
Dependency patching and fresh validation take priority; see the audit for the
advisory links and failed job. The local passing checks do not override this gate.

As of: **2026-09-13**

Evidence baseline: `115fd0f` (`upstream/main`, including merged
[PR #295](https://github.com/brollysolutions/client1/pull/295)). The frozen
release candidate remains merged PR #290 SHA `75e1031`.

**Dhanadhara branding is implemented** on
`feat/production-environment-evidence`, in
[PR #296](https://github.com/brollysolutions/client1/pull/296).
The supplied blue/gold artwork now accompanies a continuous Space Grotesk
wordmark with no tagline across public/auth/dashboard shells, errors, browser
and push icons, social previews, email alternatives and Excel reports.
Calculator Excel downloads use free, on-demand local generation beside compatible
CSV. Original uploads, authorization/RLS and financial calculations are unchanged.

Fresh evidence: web lint/typecheck and 97 files / 617 unit tests pass; API lint
and formatting pass; one Alembic head; production dependency audit has no known
vulnerabilities; seven feature-tracking tests pass. Focused container API checks
pass 32 tests. The broader API run passed 950 tests before being interrupted
to diagnose two unchanged configuration tests: existing container overrides
shadowed the default CORS origin and missing media-processor URL. Both pass
with the test process isolated from those overrides. The continuation from
`test_fee_cashback_api.py` through `test_vehicle_arrangements_rls.py` finished
with 1,031 passed (exit 0), completing the remaining files with the interrupted
boundary file repeated. This is segmented evidence, not a single clean full-suite
run. The final native web build compiles, checks types/lint and
generates 95/95 pages, then fails at Windows standalone symlink creation
(`EPERM`). Playwright was stopped at the user's explicit request, so current
browser/layout and real email-client verification remain unverified. Static
security/UI review found no remaining change-owned blocker. Coverage remains
100% of 79 requirements. Next priority is hosted Linux build verification and
the existing production-evidence release gates.

**Mobile UI across all routes is complete locally** in
[PR #296](https://github.com/brollysolutions/client1/pull/296), on
`feat/production-environment-evidence`.
Landing/public banners omit decorative mobile imagery and use readable,
content-sized layouts. Shared auth forms and all role dashboards now have
roomier touch controls, wrapping headers and records, usable mobile sorting,
scrollable tabs/drawers and viewport-bounded dialogs with restored review-filter
focus. The changes retain the established desktop design and business behavior.

Fresh checks pass web lint/typecheck, 96 unit-test files / 612 tests and seven
feature-tracking tests. Playwright has passing evidence for 109 distinct
scenarios across the full sweep and focused reruns: 98 route cases discovered
from all 77 page modules at 320/390/768/1365px, plus 11 navigation/form/dialog
cases. Follow-up runs corrected a synthetic property image and a menu-test
selector; no application error is accepted by the sweep. Screenshots were
reviewed for public/auth pages, operational pages and all six dashboard roles.
The fixtures cover empty states and selected populated lists/forms/details;
they are not live API/authentication or payment evidence. The native build
compiles, typechecks and generates 94/94 pages before Windows standalone
symlink creation fails with `EPERM`; hosted Linux build verification remains
required. UI, correctness and security reviews found no remaining change-owned
blocker. No schema, contract, authorization/RLS, PII/KYC, money flow or production
configuration changes. Coverage stays at 100% of 79 active requirements and
release readiness remains unchanged. Next priority is the existing operator-run
production evidence and independent approvals.

**Local development web port maintenance is complete locally in
[PR #295](https://github.com/brollysolutions/client1/pull/295):**
the Docker web service now publishes `http://localhost:3001` while retaining
the container listener on 3000. Direct web scripts, Playwright defaults, local
API CORS/public-origin defaults, MinIO browser-upload CORS, demo output, and
developer instructions now share the host origin. Focused API configuration and
notification-link tests, a rendered development Compose configuration, and web
lint/typecheck/unit tests pass. The web build compiles, typechecks, and
generates 94/94 routes before the established Windows standalone-symlink
`EPERM`. Production Compose, nginx upstreams, and all deployed/internal ports
remain unchanged; no API
contract, schema, authorization/RLS, business-line, PII/KYC, money-flow, or
production configuration changed.

**Production-environment evidence tooling is complete locally in
[PR #294](https://github.com/brollysolutions/client1/pull/294); all three
real-environment rows remain open:** the provider-neutral runbook and closed assessor turn privacy-minimized
external observations into a deterministic PASS or NO-GO for `ENV-DNS-01`,
`ENV-SEC-01`, and `ENV-MON-01`. The record binds an independently supplied exact
candidate and frozen environment manifest; requires complete edge, public/private
object-policy, all-service managed-configuration, monitoring/SLO, alert delivery,
log-privacy, and gate-specific approval evidence; and emits a digest only for a
complete pass. Bounded reads, duplicate/unknown/compound-sensitive-field
rejection, opaque identifiers, and value-free output keep credentials, customer
data, alert destinations, and raw operational evidence outside Git.

Fresh evidence passes 11 focused assessor tests and all 86 script tests with one
expected Windows skip; API Ruff/format over 504 files and the single Alembic-head
gate; frozen web install, lint, typecheck, and 95 files / 610 tests. The native
build compiles, typechecks, and generates 94/94 routes before the established
Windows standalone-symlink `EPERM`. The full API run was stopped at 3% after
repeating database-unavailable skips while Docker/WSL was unresponsive, so it is
not claimed as passing. No production system, provider, configuration value,
DNS record, alert route, customer data, payment, deployment, checklist row, or
launch decision was accessed or changed. Named operators and qualified owners
must still execute and approve the procedure against the exact real production
environment; the checked-in example intentionally remains NO-GO.

**The configurable 4-GB production profile is complete locally in
[PR #293](https://github.com/brollysolutions/client1/pull/293):** the approved scope retains PostgreSQL, Redis,
ClamAV, PgBouncer, isolated FFmpeg, API, scheduler, web, and nginx on the
2-vCPU / 4-GB launch host. Overridable container ceilings now total 3,488 MiB;
one API worker plus bounded request, Argon2, database, media, scheduler, ClamAV,
and FFmpeg concurrency preserve nominal host reserve. ClamAV signature updates
are serialized while the scanner is stopped, with tested databases retained
and uploads failing closed. A closed privacy-minimized assessor binds the exact
candidate and rendered Compose configuration and rejects the wrong host,
missing service/workload, restart/OOM, insufficient memory headroom, excessive
swap, weakened control, or absent independent approval. The complete topology
and future larger-host overrides remain documented in the operator runbook.

Fresh evidence passes all 75 repository script tests with one expected Windows
skip, including 10 capacity-assessor tests and the production runtime contract;
API Ruff/format over 504 files; 74 focused host API tests with three
environmental skips; the same affected database-backed slice at 77 passed; one
Alembic head; a clean fully interpolated compact Compose render; updater shell
syntax; web lint/typecheck; and all 95 files / 610 web tests. The native web
build compiles, typechecks, and generates 94/94 routes before the established
Windows standalone-symlink `EPERM`. A correctly contextualized Linux web build
and the full database-backed API suite could not obtain terminal results after
Docker Desktop stopped responding; the latter had reached 44% without failure.
Hosted PR verification remains required. Local ClamAV probes separately reached
healthy state within the 1,408-MiB/no-swap limit and completed a one-shot
database update with `Database test passed`. Security and maintainer review
added a process-wide pre-read media slot and failure-safe scanner restart; no
further change-owned finding remains.

This work does not deploy, remove an upload feature, access production data,
select a provider, or close the capacity blocker. The checked-in example is
intentionally NO-GO; a named operator and different reviewer must still run and
approve the required synthetic workload on the exact droplet.

**Production recovery readiness tooling is complete locally in
[PR #292](https://github.com/brollysolutions/client1/pull/292):** a provider-neutral checker
turns a privacy-minimized production database/object drill record into a
deterministic `PASS` or `NO-GO`. The closed schema calculates RPO, RTO, and
database/object recovery-point skew; binds an independently supplied release
candidate and Alembic head; requires matching database heads,
schema/grant/RLS and table/row/critical-record digests, RLS counts, object
count/bytes/content/type digests, and database-reference summaries; and fails
on missing references,
unproved isolation/encryption/retention/off-host controls, placeholders,
unknown fields, duplicate JSON keys, or sensitive evidence fields. The operator
runbook covers separate identities, coordinated backups, cluster-role
provisioning, isolated restore, cross-store reconciliation, restricted evidence
retention, explicit protection/reconciliation evidence IDs,
provider-job/artifact binding, and exact cleanup. The checked-in example
intentionally fails.

Fresh evidence passes 18 focused assessor tests, all 63 repository script tests
with one expected Windows POSIX-resource skip, API Ruff/format over 504 files,
one Alembic head, web lint/typecheck, and all 95 files / 610 web tests. The
native web build compiles, typechecks, and generates 94/94 routes before the
established Windows standalone-symlink `EPERM`. A corrected isolated Linux API
run migrated a task-only PostgreSQL target to the current head and reached 11%
without a failure before Docker stopped responding; the Linux web build and
full API aggregate therefore have no terminal result and are not claimed as
passes. Hosted PR verification remains required. Security and maintainer review
fixed PASS-only digest emission, compound sensitive-field detection, external
candidate/head and provider-job binding, bounded file reading, and Alembic
placeholder rejection; no further change-owned finding remains.

This engineering slice does not select a backup provider, access production,
create or restore a production backup, approve RPO/RTO targets, or check a
launch box. Row 5 remains open until a named operator runs the procedure against
an approved off-droplet destination and independently reviews the provider
records. Per the user's sequencing decision, approved-provider/live-payout work
is deferred until after recovery, production-environment, and human sign-off
work, but remains mandatory before the final exact-candidate GO/NO-GO decision.

**2 September exact-candidate rehearsal is complete — NO-GO — in
[PR #291](https://github.com/brollysolutions/client1/pull/291):** merged PR #290 is frozen at
`75e1031de0e3a7d16246bda294a0bc3b0757e78f`; the terminal record is
[`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Exact-SHA
[CI 33617891197](https://github.com/brollysolutions/client1/actions/runs/33617891197)
passes 1,950 API tests, 95 files / 610 web tests, the 94-route Linux production
build, four zero-retry standalone browser journeys, and contract drift.
[Security 33617891196](https://github.com/brollysolutions/client1/actions/runs/33617891196)
passes frozen Python/Node audits; because its Gitleaks range reports zero
commits, Gitleaks 8.30.1 separately scans all 539 local-history commits with no
finding. [Sync 33617891389](https://github.com/brollysolutions/client1/actions/runs/33617891389)
passes branch synchronization only, not deployment.

Fresh local evidence completes the 45-test script suite with one expected
Windows skip, API Ruff/format, one Alembic head, web lint/typecheck and all 610
tests, and both production dependency audits. Exact API/web images build from
the frozen SHA; authenticated pulls resolve the six private runtime packages to
their approved immutable `ghcr.io/dhanadhara` digests. Trivy 0.74.0 reports 0
High / 0 Critical / 0 secret findings across all eight artifacts, with fresh
CycloneDX inventories retained outside Git at `D:\release-evidence-75e1031`.
Exact web headers, API health/CORS/auth denial, and a resource-bounded private
media-runtime transcode pass.

A clean streamed database restore matches head `d9f1a3b5c7e0`, tables, RLS
policies, RLS-enabled relations, the pre-provisioned `api_user` cluster role,
and synthetic rows. Its first discarded target proves that global roles are a
restore-runbook prerequisite because database dumps do not contain them. A
216,576-byte object archive restores after source-volume destruction with all
six files matching. All task-created runtime/recovery resources were removed;
no production data, secret, host, provider, payout, registry mutation, or
deployment was accessed.

Launch remains NO-GO. The compact 3,488-MiB candidate still lacks representative
capacity and OS-reserve evidence on the exact 2-vCPU / 4-GB target, while
production recovery/DNS/TLS/secrets/monitoring evidence and all nine qualified
human/environment decisions remain `Open`. The 79-requirement implementation
result stays 100%; no contract, schema, authorization/RLS, business-line,
PII/KYC, money-flow, or cookie decision changed. Next priority is the named
target-host capacity rehearsal, followed by production-environment and canonical
sign-off evidence; engineering should implement only a newly evidenced defect
or approved hardening requirement.

**Merge-result Browserslist audit repair is merged in
[PR #290](https://github.com/brollysolutions/client1/pull/290):** after PR #289 merged at
`a6778a6`, [Security run 33613946967](https://github.com/brollysolutions/client1/actions/runs/33613946967)
failed only its Node production-audit step on two new High Browserslist
advisories. `GHSA-c83g-rgw3-j3cx` permits unbounded cache growth and
`GHSA-73wf-gq98-2v4g` permits malformed statistics to crash the process; both
affect the locked `4.28.4` and are patched in `4.28.7`. The web workspace now
enforces exactly `4.28.7` through its established transitive-override mechanism.
The associated baseline-browser, Can I Use, Chromium-mapping, and Node-release
data move only to versions required by Browserslist's patched manifest.

Fresh frozen installation resolves one Browserslist version and passes the
repository supply-chain policy. The same production audit now reports no known
vulnerability. Web lint, strict typecheck, all 95 files / 610 tests, and all 45
workflow tests with one expected Windows POSIX skip pass. A strict Linux builder
image (`f12ae345008a…`) compiles, typechecks, generates 94/94 routes, completes
standalone tracing, and exports successfully. The native build reaches the same
94/94 route boundary before the established Windows standalone-symlink `EPERM`.
No application/API code, contract, schema, auth/RLS, business-line, PII/KYC,
money flow, runtime package, GHCR object, deployment, or approval changed. The
79-requirement implementation result stays 100%; release stays NO-GO. The exact
candidate rehearsal above includes and verifies the merged repair.

**Approved private registry publication evidence is complete for the six runtime
packages after correcting an invalid anonymous-access test:** the publication
source baseline is
`8c29ad35b5dd901c76dbd0a3304f227b0dca67a0`. Pre-publication scanning stopped
nginx on two High `libexpat` findings before any push; a dedicated nginx wrapper
now pins fixed `libexpat=2.8.4-r0`, retains the reviewed OpenSSL pins, and passes
its structural regression plus `nginx -t`. All six rebuilt `linux/amd64` images
then passed 0 High / 0 Critical / 0 secret scans, were published to
`ghcr.io/dhanadhara`, resolved and re-pulled by immutable OCI-index digest, and
passed the same post-publication gate with CycloneDX inventories. Fresh
authenticated pulls return the six recorded immutable digests. Raw GHCR token
requests with no `Authorization` header return HTTP 401 for every corresponding
pull scope, while the same probe returns HTTP 200 for a known-public control.
The packages therefore exist and deny anonymous pulls; no deletion or
republication is required. The earlier empty-Docker-config probe did not isolate
all local Docker credential state and cannot support a public-visibility
claim. The retained reports contain no secret finding, and no customer data or
production state entered any image or report. The supplied 2-vCPU / 4-GB Ubuntu
24.04 `linux/amd64` droplet still lacks capacity proof against 9.125 GiB of
configured service maxima, with ClamAV alone allowed 4 GiB. The current exact
candidate above incorporates these merges and completes that technical rerun. No
`brollysolutions` package, deployment, provider transfer, live payout,
human/environment approval, or 79-requirement result changed. Release remains
NO-GO.

Correction evidence includes six raw HTTP 401 denials and an HTTP 200
known-public control, six authenticated pulls resolving the recorded immutable
digests, retained report hashes and zero High/Critical/secret findings matching
the publication ledger, matching CycloneDX component counts, and 45 repository
script tests passing with one expected Windows POSIX-resource skip. No package,
application code, generated contract, schema, or authorization behavior changed.

Fresh bounded verification for this runtime-only change passes 11 production
runtime contract tests, 7 feature-tracking tests, 11 migration/RLS tracking
tests, API Ruff/format, one Alembic head, web lint/typecheck, and 95 files / 610
web tests. The native web build compiles, typechecks, and generates 94/94 routes
before the established Windows standalone-symlink `EPERM`. The full repository
wrapper was attempted twice; its host API aggregate reached a repeated
error cluster at 25% and was stopped before a terminal traceback rather than
representing hundreds of identical errors as fresh application evidence. Its
cause is untriaged and the aggregate is not claimed as passing. No API or web
application code changed in this slice.

**Admin financial-service enquiry oversight is complete — [PR #287](https://github.com/brollysolutions/client1/pull/287):**
platform Admin can inspect submitted credit-card and insurance requests in a
read-only Card & insurance tab within Operational records. The paginated API
query selects only enquiry id, public product label/category, immutable status,
form version, and submission time. It never loads or serializes Client, lead, or
profile identifiers; form answers or schema snapshots; provider-offer references
or snapshots; contact data; or applicant financial facts. The response remains
`private, no-store`, generated-contract-backed, and guarded by both the
platform-Admin dependency and request-scoped PostgreSQL RLS. Unauthenticated,
Client, Sub Admin, and line-scoped Admin denials are covered. No mutation,
migration, export, workflow transition, field-policy writer, or Client/staff
read behavior changed.

Fresh evidence passes 12 coverage-contract tests, 10 PostgreSQL-backed
operational/RLS tests, web projection/client tests, API Ruff/format, one Alembic
head, byte-stable generated contracts, 7 feature-tracking and 11 migration/RLS
tracking tests, web lint/typecheck and all 95 files / 610 unit tests, an
authenticated desktop and 390x844 Admin Playwright journey with no horizontal
overflow, and a strict Linux production image that builds and exports all 94
routes. The native Windows build compiles, typechecks, and generates 94/94
routes before the established standalone-symlink `EPERM`.

The full container API run completes 1,946 passes / 4 failures in 1h39m. An
exact four-test rerun makes the transient Docker DNS and IST reporting failures
pass; the two unchanged baselines reproduce: the media-isolation test expects a
different environment configuration, and the long-lived shared catalogue has
286 rows where the test assumes 16. All changed and adjacent Admin/RLS tests are
green. Security, design/accessibility, and final maintainer review find no
remaining change-owned issue. Together with PR #286, this closes the final
FR-2.2 registry visibility gap: all 79 active requirements are Complete, for
100% evidence-based implementation coverage. Launch readiness remains
separately gated by external operator evidence and qualified sign-off.
The six private runtime packages now have approved publication, immutable
re-pull, rescan, inventory, digest-render, and corrected anonymous-denial
evidence. The next engineering step is to freeze and rehearse a new exact
candidate containing merged PRs #286-#288; target-host capacity and the external
provider, production-environment, and qualified-human gates remain separate.

**Admin field-visibility oversight is complete — [PR #286](https://github.com/brollysolutions/client1/pull/286):**
platform Admin can inspect persisted `field_visibility_config` overrides in a
read-only Field visibility tab within Operational records. The paginated API
projection exposes only role, entity, field, visibility mode, and update time;
it omits updater identity and returns `private, no-store`. The existing
platform-Admin dependency and request-scoped PostgreSQL RLS remain authoritative,
with unauthenticated, Client, Sub Admin, and line-scoped Admin denials covered.
The withdrawn configuration editor and PUT route are not restored, and runtime
defaults plus Agent, Telecaller, and Employee field projections are unchanged.

Fresh evidence passes 21 focused PostgreSQL authorization/registry tests, API
Ruff/format, one Alembic head, deterministic OpenAPI/TypeScript generation, web
lint/typecheck and all 95 files / 609 unit tests, a focused authenticated Admin
Playwright journey, and a strict Linux production image that builds and exports
all 94 routes. The native Windows build reaches 94/94 routes before the known
standalone-symlink `EPERM`. The aggregate API run completes with three failures
outside the changed surfaces; a last-failed rerun leaves the existing
media-isolation environment expectation and shared-database catalogue-count
failure while the notification case passes. Security, design/accessibility,
and final diff review find no change-owned issue. The companion minimized
financial-service enquiry delivery now closes the remaining registry read gap.

**1 September exact-candidate rehearsal complete — NO-GO — [PR #285](https://github.com/brollysolutions/client1/pull/285):**
merged PR #284 is frozen exactly at
`9b9e763fa0255114ab2c1d33a66e252dd8c0f8fd`; the terminal record is
[`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Exact-SHA
[CI 33501907655](https://github.com/brollysolutions/client1/actions/runs/33501907655)
passes 1,948 API tests, 94 files / 608 web tests, the 94-route Linux standalone
build, four zero-retry production-browser journeys, and contract drift.
[Security 33501907605](https://github.com/brollysolutions/client1/actions/runs/33501907605)
passes frozen dependency audits; its Gitleaks merge range logged zero scanned
commits, so a separate Gitleaks 8.30.1 run scanned 527 full-history commits with
zero findings. [Sync 33501907627](https://github.com/brollysolutions/client1/actions/runs/33501907627)
passed main-to-`prod` branch synchronization, not a deployment.

Fresh local evidence passes 44 script tests with one expected Windows skip, API
Ruff/format, one Alembic head, web lint/typecheck and 608 tests, both frozen
dependency audits, and zero-finding API-image secret scanning. Eight distinct
exact application/service images build and current Trivy 0.74.0 reports 0 High
/ 0 Critical for all of them; CycloneDX inventories and machine reports remain
outside Git at `D:\release-evidence-9b9e763`. Exact web headers, API
health/CORS/auth denials, and a constrained real media transcode pass. A
451,037-byte database archive and 334-byte cold object archive restore with
matching synthetic source/target evidence. Docker Desktop returned HTTP 500
during concurrent final image/probe work, recovered after one restart, and the
completed exact images/reports/archives survived; invalid setup attempts are
identified and not counted.

Launch remains NO-GO. Local OCI identities are not approved published/re-pulled
registry manifests; no external-provider transfer, live payout, production
recovery/DNS/TLS/secrets/monitoring proof, risk acceptance, or deployment was
authorized. All nine qualified human/environment rows remain `Open`. No
application behavior, endpoint, schema/migration, generated contract,
authorization/RLS/business-line boundary, PII/KYC, cookie decision, dependency,
or formal feature-coverage count changed.

**Hosted catalogue-filter navigation recovery is complete locally - [PR #284](https://github.com/brollysolutions/client1/pull/284) - launch remains NO-GO:**
branch `fix/catalogue-filter-navigation-recovery` starts from merged PR #283
commit `1e4181ee1f7983a4404eb59c712cc08ce25efec9`. Exact-candidate CI run
`33493090662` passed the full repository gate and registration journey, but the
catalogue journey again failed after trusted input: its same-route filtered RSC
request received HTTP 200 headers in 6ms and remained uncommitted until the
test closed. The retained 3.75MB artifact expires 8 September; every preceding
card prefetch completed before the failed request, no marked element was
replaced, and no console/page error occurred. Four consecutive hosted runs
reproduced the navigation defect while repeated local `next start` runs passed.
The repair keeps App Router replacement as the normal in-place path, then after
eight seconds without URL commit performs a same-origin full-document replace
and restores a one-time, 60-second scroll coordinate. Browser storage contains
no query text or other user data. A deterministic browser regression stalls the
filtered RSC request, proves fallback URL/results/scroll recovery, and then
proves clear-filter navigation. Delayed and normal release journeys pass 4/4;
web lint, typecheck, 94 files / 608 tests, and 44 tracking tests with one
expected Windows skip pass. The controlled build compiles and generates 94/94
routes before the known Windows standalone-symlink `EPERM`. API, auth/RLS,
schema/contracts, business-line, PII/data, money, dependencies, deployment,
registry, approval, and release NO-GO boundaries remain unchanged. Merge-result
Linux standalone CI subsequently proved this repair in run `33501907655`; the
new exact-candidate rehearsal above supersedes this row's pending-evidence note.

**Hosted production-browser root-cause repair is complete locally - [PR #283](https://github.com/brollysolutions/client1/pull/283) - launch remains NO-GO:**
merge-result CI run `33486705171` passed full repository verification and then
failed the same two release journeys, this time preserving the complete
diagnostic bundle. Registration's trusted input, click, and submit events all
reached the connected initialized form; the production bundle then attempted
`http://localhost:8000/api/v1/auth/register/initiate`, which its own
`connect-src 'self'` policy correctly blocked. Catalogue search delivered its
trusted input event and began an HTTP 200 RSC request for the filtered URL, but
that request was immediately aborted before history or results committed. The
single `fix/release-gate-root-causes` task now defaults an unconfigured
production browser API base to the documented same-origin nginx path, retaining
explicit CSP-validated API origins and the non-production localhost fallback.
Persistent public-header links keep their semantic click and keyboard behavior
but no longer create a speculative RSC/chunk burst. Focused red/green coverage
and adjacent API/CSP checks pass 15 tests; full web lint, strict typecheck, 93
files / 606 tests, normal and delayed zero-retry release journeys at 4/4 each,
and all 45 script tests with one expected Windows skip pass. The controlled
source build compiles, type-validates, and generates 94/94 routes before the
known Windows standalone symlink `EPERM`; merge-result hosted CI must prove the
exact Linux standalone gate. Filter debounce/transition, server filtering,
failure evidence, API/auth responses, authorization/RLS, schema/contracts,
business-line, data, money, deployment, registry, approvals, and release NO-GO
remain unchanged. Once hosted CI is green, the next engineering priority is a
new exact-candidate frozen-release rehearsal while external and human sign-offs
remain open.

**Hosted release-interaction diagnostics are complete locally - [PR #282](https://github.com/brollysolutions/client1/pull/282) - launch remains NO-GO:**
merge-result CI run `33478724802` passed full repository verification, then
reproduced the same catalogue navigation and registration initiation failures
after PR #281's controls reached their explicit enabled/`aria-busy` boundary.
The runner generated a trace, screenshot, and error context but the workflow
discarded them. Branch `test/release-gate-hosted-diagnostics` now retains that
failure-only bundle for seven days through signature-verified, exact-pinned
`actions/upload-artifact` v7.0.1. Test-only diagnostics distinguish browser
input/click/submit delivery, marked-element replacement, console/page errors,
and sanitized request outcomes while excluding entered values, bodies, headers,
tokens, and response bodies. Fresh evidence passes the red/green upload
contract, full web lint, strict typecheck, 91 files / 602 tests, exact four-test
enumeration, a deliberate complete failure bundle, a delayed fresh-build
registration journey, and all 45 script tests with one expected Windows skip.
The native build compiles, type-validates, and generates 94/94 routes before the
known Windows standalone symlink `EPERM`; Docker remains unavailable for the
isolated catalogue fixture, so merge-result CI must provide the decisive bundle.
Retries, chunk delay, original behavior assertions, and all application,
API/auth, contract, schema/migration, RLS/business-line, PII/KYC, upload,
payout/webhook, cookie, runtime, deployment, registry, and approval boundaries
remain unchanged. This evidence PR does not claim the root fix.

**Residual production-browser interaction readiness is repaired locally - [PR #281](https://github.com/brollysolutions/client1/pull/281) - launch remains NO-GO:**
merge-result CI run `33464102303` passed the repository-wide verification and
browser install, then reproducibly failed the same two of four no-retry
production-artifact journeys. The prior network, focus, and pressed-state probes
proved only partial client ownership: the catalogue's controlled input and the
registration first step could be actionable before their passive initialization
commit completed. The catalogue search and clear controls now stay disabled and
the search form stays `aria-busy` until its client effect runs. Registration
does the same for first-step fields, service-line toggles, referral input, and
submit until saved/new wizard initialization finishes. Delayed release journeys
start at response commit, wait for that explicit enabled boundary, and retain
zero retries and all original behavior assertions.

Fresh final-source evidence passes changed-file ESLint, strict typecheck, all 91
web test files / 602 tests, all 44 repository script tests with one expected
Windows POSIX-resource skip, and `git diff --check`. Strict Linux image
`085d12ec2b28...` compiles, type-validates, generates all 94 routes, and exports.
The immediately preceding exact image passes delayed and normal browser gates at
4/4 each; the final image's post-export browser execution is explicitly not
claimed because Docker's API crashed after C: reached zero free bytes. Design
review removed an attempted component-level no-JavaScript fallback after direct
browser evidence showed the enclosing streamed Suspense payload is itself
hidden without JavaScript; that scope reduction is the sole change after the
passing browser artifact. No API/auth mock response, endpoint, schema,
migration, generated contract, auth/RLS, business-line, PII/KYC, upload,
payout/webhook, cookie, dependency, runtime, deployment, registry, or approval
boundary changes. Fork PRs still expose no hosted checks, so merge-result `main`
CI remains the required final engineering evidence and the exact-candidate
rehearsal remains blocked.

**Production runtime least privilege complete locally — [PR #279](https://github.com/brollysolutions/client1/pull/279) — launch remains NO-GO:**
`security/api-web-runtime-hardening` closes both engineering follow-ups from
the merged PR #278 rehearsal in one change. The Security workflow no longer
suppresses or documents `PYSEC-2026-1325`; `pip-audit==2.10.1` now checks the
frozen production lock without any vulnerability allowlist and reports no
known vulnerabilities. Production API, scheduler, and web services now use an
init, read-only roots, all-capability drops, no-new-privileges, explicit PID
limits, and bounded `noexec,nosuid,nodev` tmpfs mounts. API and scheduler expose
only `/tmp`; fixed UID 100/GID 101 ownership keeps that contract stable across
base-image changes, and the scheduler heartbeat stays there. Web likewise exposes only
`/tmp`, while ISR revalidation and image optimization use the explicit bounded
50 MiB memory cache with disk flushing disabled.

Fresh fail-closed evidence passes 11 production-runtime contracts and all 44
script tests (one expected Windows POSIX-resource skip), both production Compose
renders, API/scheduler import and write-boundary probes, API Ruff/format over
504 files, one Alembic head, production web dependency audit, web lint and
strict typecheck, 91 files / 602 tests, a strict 94-route Linux production
image, and 4/4 production-artifact Playwright journeys with retries disabled.
Repeated stale homepage revalidation under the exact hardened web settings
returns HTTP 200 with no filesystem, prerender-cache, or network errors; root
writes fail while only the declared `/tmp` tmpfs accepts writes. Trivy 0.74.0
reports 0 High/Critical rows for the final API and web images. Apart from the
explicit non-root identity, the API/scheduler application image content is
unchanged from the exact PR #278 candidate; application behavior, endpoint,
schema, migration, generated contract, auth/RLS/business-line boundaries,
PII/KYC, uploads, payouts/webhooks, cookies, dependencies, and release approval
do not change. Registry publication/re-pull, deployment, provider transfer,
production recovery/edge/secrets/monitoring evidence, and all nine human gates
remain open, so this engineering completion does not change the release NO-GO.

**Post-CVE exact-candidate rehearsal complete — NO-GO — [PR #278](https://github.com/brollysolutions/client1/pull/278):** merged
PR #277 is frozen exactly at
`eefc61d06708635f79055fe0187ede4fed3185cf`; the terminal record is
[`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Fresh
Trivy 0.74.0 scans report 0 High / 0 Critical rows across the exact API, web,
direct media worker, PostgreSQL, Redis, ClamAV, PgBouncer, nginx, and Compose
media outputs. Their CycloneDX inventories contain 123, 46, 132, 54, 23, 42,
26, 72, and 132 components respectively. Gitleaks scans all 786 commits with
zero findings, the API image secret scan is empty, production `pnpm audit` is
clean, and the frozen Python lock is clean under `pip-audit==2.10.1` without
the obsolete workflow exception.

The authoritative isolated Linux API run passes 1,948/1,948 tests without
skips or retries; all 504 files pass Ruff/format, Alembic has one
`d9f1a3b5c7e0` head, and generated contracts match. Web lint, strict typecheck,
91 files / 602 tests, the 94-route exact production build, and 4/4 exact-image
Playwright journeys pass. The production API image is healthy against fresh
PostgreSQL/Redis and passes exact-origin CORS plus negative auth probes. The
isolated media worker passes both 640x360 and maximum 1920x1080 H.264/AAC
round-trips under its production constraints. A 1,712,926-byte database backup
restores to the same head, 55-table count, and synthetic digest in 8.872
seconds; a cold object archive restores after source destruction with an
identical six-file manifest in 1.279 seconds. Docker Desktop stalled during the
first object extraction, was restarted, and the already-created backup then
restored successfully; that operational event is retained in the record.

Launch remains NO-GO. The exact GitHub CI, Security, and production-sync runs
executed zero steps because paid capacity is unavailable. No approved registry
publication/re-pull, approved external object transfer, live payout, production
recovery/DNS/TLS/secrets/monitoring evidence, risk acceptance, or qualified
human approval exists. The Security workflow's stale `PYSEC-2026-1325` ignore
must be removed even though the stricter current audit is clean. Production
Compose also does not enforce read-only roots for API/web; a stricter web probe
showed Next cache/ISR requires an explicit writable-path design before that
hardening can be claimed. No formal feature-coverage count, application
behavior, schema, contract, migration, authorization/RLS rule, cookie decision,
or production state changed.

**API and isolated media-runtime High/Critical remediation complete locally — [PR #277](https://github.com/brollysolutions/client1/pull/277) — launch remains NO-GO:**
`security/container-cve-remediation` replaces both vulnerable Debian runtime
footprints with supported digest-pinned Alpine bases and exact fixed OpenSSL,
SQLite, Python, and FFmpeg packages. The API production stage copies only its
frozen virtual environment from a build-only, digest-pinned `uv` stage; it runs
as `app` and contains neither `uv` nor FFmpeg. The unused `python-jose` ECDSA/RSA
chain is replaced with PyJWT while preserving HS256 token claims and exception
behavior through focused valid, expired, wrong-signature, and malformed-token
tests. The isolated worker still has no application dependencies, credentials,
persistent volume, or public port and retains non-root, read-only, capability-
dropped, no-new-privileges, CPU, memory, PID, timeout, address-space, and output-
size controls.

The final local API image is
`sha256:6a95bef6bc2451f1d0376dbde1bc5f779f15cbd6702a4e7cd8c610facce4a25d`
(87,395,581 bytes); current Trivy reports 0 High/Critical rows, its secret scan
reports 0 findings, and the CycloneDX inventory contains 123 components. The
final media image is
`sha256:4aee6affa6fe0a384218f36761e63a9ae3d1fadde83a038213d84e7c3182d064`
(71,072,923 bytes); current Trivy reports 0 High/Critical rows and its inventory
contains 132 components. The machine-readable reports are retained outside the
repository at `D:\release-evidence-cve-d9edc53`; their API vulnerability, API
secret, API SBOM, media vulnerability, and media SBOM SHA-256 values are
`2EBDD9690A6A9EF606008C53FDAC3FEA3AB30E317A150995C51572D0A108DC1F`,
`023692729B5DFD0BE9A27D2BD0580ACAC1E039249FB0F26A71152CA83592683B`,
`C706180047B92572CA6004BC4566EBA6E5A0D7851D2D9A6C0AC8D46A78663D6B`,
`1680FDA3BAECAA8C7463B7634E9237D2E6359622CB9AE5BEA684A7254A94CEB1`,
and `9028D24F51C73514042C63D7E015C3C8C474995A78B7B4A7EECB2F3BC87B35A1`.

Fresh verification passes a dedicated-network, freshly migrated Linux API
aggregate at 1,948/1,948 tests in 1:15:55 without skips or retries; all 504 API
files pass Ruff and format checks; the four direct JWT cases pass; Alembic has
the single `d9f1a3b5c7e0` head; 34 structural/tracking/runtime tests pass with
one expected Windows POSIX-resource skip; both Compose models render; and the
final API runtime completes an HS256 round-trip without Jose/ECDSA, `uv`, or a
native media parser. The final media image becomes healthy and completes real
three-second 640x360 and policy-maximum 1920x1080 H.264/AAC transcodes under the
documented production constraints. The frozen API dependency audit reports no
known vulnerabilities after the existing documented `PYSEC-2026-1325`
exception; the production web audit is clean, and web lint, strict typecheck,
and all 91 files / 602 tests pass. The native Windows web build compiles,
typechecks, and generates 94/94 routes before the known standalone symlink
`EPERM`, so that host command is not claimed as a pass. A broad host auth attempt
was superseded by the clean authoritative Linux aggregate after the host lacked
the Compose-only `redis` DNS name.

No endpoint, schema, migration, generated contract, authorization/RLS rule,
cookie behavior, upload or payout, registry publication, deployment, production
access, advisory acceptance, or human approval changed. Launch remains NO-GO:
merge this remediation, freeze and rehearse that exact commit, publish/re-pull
and scan final registry manifests, obtain external-provider and production
recovery/DNS/TLS/secrets/monitoring evidence, and close all nine qualified human
sign-off rows. Paid GitHub Actions remain unavailable and are recorded as
unverified, not waived. Essential authentication cookies still require no
consent banner; privacy/security review and clear Accept/Reject controls are
required before enabling analytics, advertising, replay, attribution, chat, or
other non-essential storage where consent applies.

**Final exact-candidate rehearsal complete — NO-GO — [PR #276](https://github.com/brollysolutions/client1/pull/276):**
merged PR #275 is frozen exactly at
`fb692260c4793562b49915e740fbac09dd893b6d`; the terminal record is
[`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). The
authoritative dedicated-network Linux aggregate passes 1,944/1,944 API tests in
1:12:07 with no skips or retries. The exact frozen web image passes all four
production-artifact Financial Services and registration journeys in 22.5
seconds with one worker and no retries. Web lint, strict typecheck, 91 files /
602 tests, the 94-route Linux production build, API style/format and one-head
migration checks, current secret/dependency/container scans, exact local
headers/CORS/auth/role/upload/webhook/media probes, and matching timed synthetic
database/object restores all have terminal evidence.

Launch remains NO-GO. GitHub CI, Security, and production-sync runs executed
zero steps because no paid capacity is available. The API image retains 14 high
/ 3 critical Trivy rows and the isolated media image retains 137 high / 7
critical rows, all without a reported fix or acceptance. Final published
registry references, an approved external-provider upload, and production
recovery/DNS/TLS/secrets/monitoring evidence are absent. Every one of the nine
qualified human sign-off rows remains Open. No application behavior, contract,
schema, migration, dependency, authorization/RLS, or formal feature-coverage
count changed. Essential authentication cookies still require no consent
banner; privacy/security review and clear Accept/Reject controls are required
before any non-essential storage is enabled where consent applies.

**Production-artifact Playwright gate repaired - [PR #275](https://github.com/brollysolutions/client1/pull/275):**
CI now installs pinned Chromium and runs four Financial Services/registration
journeys against the standalone Next production server with retries disabled. A
loopback-only fixture serves generated-contract-shaped financial products and a
provider offer through `API_INTERNAL_URL`; the gate fails if the standalone
artifact is absent. This makes the previously missing runtime API explicit
instead of accepting a production page with no catalogue data.

The two stale browser assertions are corrected without changing UI behavior:
the homepage test identifies the Loans, Properties, and calculator bands by
their semantic section ids despite legitimate duplicate campaign copy, and the
provider check accepts any root-relative internal action, including the existing
`/contact` enquiry path, while rejecting absolute and protocol-relative links.
The mocked registration journey now supplies the refresh response used when the
authenticated route-group provider mounts, eliminating its intermittent redirect
to Home.

Fresh evidence: web lint and strict typecheck pass; all 91 files / 602 unit tests
pass; the fixture-backed production server passes 4/4 before the launcher is
tightened; the final fail-closed launcher passes Node syntax checks and enumerates
exactly four tests; and three repeated runs against the exact production image
and 12 live catalogue cards pass 12/12.
The pre-fix image reproduced both financial assertions, while five repeated
registration runs reproduced one 60-second Home redirect and four passes. The
strict pre-change image builds all 94 routes. The post-change image reinstall
passed the frozen 645-entry supply-chain check, then Docker stopped responding
during compilation; it was interrupted, so no post-change image export or final
standalone-gate execution is claimed. Hosted CI remains blocked by billing, so
the new gate has not yet run on GitHub. No application component, API, contract, authorization/RLS, cookie,
upload, payment, schema, migration, dependency, or formal feature-coverage count
changed. Launch remains NO-GO pending a complete exact-candidate rehearsal and
the existing image, registry, recovery, edge, secrets, monitoring, upload, and
human-approval gates.

**API frozen-release baseline repaired - [PR #274](https://github.com/brollysolutions/client1/pull/274):**
the 11 reproducible stale policy, invalid property-UUID fixture, and validation-
order failures identified in PR #273 are corrected, together with the payout
grace-window and automatic Employee-assignment cases that depended on aggregate
order and shared state. Test journeys now create canonical active property UUIDs,
validate request bodies before asserting non-enumerating ownership failures, and
isolate Employee capacity when the intended outcome is the retry pool. The
content-block RLS oracle now matches the merged platform-Admin override while
retaining Sub Admin creator ownership and the typed application lifecycle.

A fresh, directly addressed PostgreSQL database migrated to the single
`d9f1a3b5c7e0` head; all 503 API files pass Ruff and format checks; the complete
Linux aggregate passes 1,944/1,944 tests in 58:09. Maintainer and security review
found no change-owned issue. No endpoint, schema, generated contract, application
authorization, grant, RLS policy, migration, product workflow, dependency, or
formal feature-coverage count changed. Launch remains NO-GO because this removes
only the API baseline blocker: Playwright, hosted billing, image findings and
registry evidence, external recovery/edge/secrets/monitoring evidence, positive
provider upload, and all qualified human approvals remain open. Next priority is
the production-artifact Playwright release gate with reachable catalogue data.

**Exact-candidate rehearsal complete — NO-GO — [PR #273](https://github.com/brollysolutions/client1/pull/273):**
merged PR #272 is frozen at `c37b9d5fb68ea30daa5f4f55dd15f97cf27ce547`;
the current evidence is in
[`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). Exact
Linux API/web/media artifacts, fresh Trivy/SBOM evidence, production-mode
headers/CORS/auth/role/upload-presign/webhook probes, and timed isolated
database/object restores now have terminal local results. The security-focused
API set passes 93/93; web lint/typecheck and 91 files / 602 tests pass; the
strict Linux build produces all 94 routes. The full API aggregate remains red
at 1,931 passes / 13 failures; a fresh-database rerun passes two order-sensitive
cases and reproduces 11 known stale-policy/UUID-fixture/validation-order tests.
Playwright has one pass, one flaky retry, and three failures requiring a current
locator plus reachable production-like catalogue data.

Launch remains blocked. Hosted CI/Security/sync jobs executed zero steps because
of the account billing/spending-limit condition. The exact API image retains 14
high / 3 critical finding rows, and the exact isolated media image retains 137
high / 7 critical rows; no fix is reported and no acceptance exists. The six
service outputs lack final published registry-manifest hashes. The local restore
does not prove production backup controls or RPO, a positive external upload was
not exercised, and real DNS/TLS, secrets, monitoring, incident ownership, and
all nine human/environment register rows remain open. No application behavior
or formal feature-coverage count changes. Essential authentication storage still
needs no consent banner; privacy/security review and clear Accept/Reject controls
are required before enabling non-essential storage where consent applies.

**Runtime-image contract complete locally — [PR #272](https://github.com/brollysolutions/client1/pull/272) — release remains NO-GO:**
`security/runtime-image-pinning` now covers all six production service images
present after merged PR #271. PostgreSQL 18.6, Redis 8.10.1, ClamAV 1.4.6 LTS,
PgBouncer 1.25.2, and nginx 1.30.4 use versioned, upstream-manifest-pinned bases
and exact patched Alpine packages. The media worker uses its existing digest-
pinned Python 3.12 slim base and checked-in Dockerfile. Production Compose no
longer builds or accepts a mutable tag for any of the six: each human-readable
release tag requires a supplied 64-character final registry manifest hash,
including `MEDIA_RUNTIME_IMAGE_SHA256`.

Trivy 0.74.0 reports zero high and zero critical findings in each of the five
existing local service outputs; their CycloneDX inventories contain 54, 23, 42,
26, and 72 components respectively. The exact media-worker output reviewed in
merged PR #271 is
`sha256:2646e443e722b471149ee63359dbad253f36c0f1e06d1fca1c60110907e2d403`;
its 294-component SBOM and scan report 137 high rows, 7 critical rows, 45 unique
advisories across 24 packages, and no reported fix. Isolation contains those
findings but does not remediate, waive, or make them release-acceptable.

A fresh no-cache media rebuild completed as local OCI index `c18d048c4111…`
after Debian supplied newer OpenSSL packages, demonstrating why only the final
published manifest is deployable. Its fresh Trivy run did not complete: the C:
drive reached zero free space while downloading the scanner database and Docker
Desktop stopped responding. The failed invocation produced no evidence file,
and `c18d048c4111…` is explicitly unreviewed and must not be published. The
operator must publish an exact reviewed artifact, record all six registry
hashes, pull and rescan those references, and resolve or specifically accept the
worker findings before the exact-candidate rehearsal.

The prior five-image branch evidence remains: cold-start/health/config/runtime-
user checks; a Linux API aggregate with 1,885 passes, the same 13 unrelated
baseline failures, and zero errors; web lint/typecheck/602 tests and 94-route
Linux production build; one Alembic head; and exact cleanup. The PR #271 worker
evidence remains: 7/7 unit tests, real 1920x1080 H.264/AAC round-trip, five
sequential transcodes with concurrent health probes, and the secretless,
internal, non-root, read-only resource limits. This integration adds negative
contracts for the sixth release build/final reference and preserves the merged
CORS, media, and human-sign-off records. Formal feature coverage is unchanged,
and all other rehearsal and human gates remain open.

Fresh integration evidence runs 34 script/runtime/tracking tests: 33 pass and
one has the expected Windows POSIX-resource skip. Another 54 focused
media/config API tests pass with one Linux-only skip; Ruff and format pass
across all 503 API files, with one Alembic head,
web lint and strict typecheck, and all 91 files / 602 web tests. Both Compose
models render with synthetic configuration; the production render includes all
six final registry references and fails closed when the media digest is absent.
The native web build compiles, typechecks, and generates 94/94 routes before the
established Windows standalone-symlink `EPERM`. The fresh worker scan/SBOM,
runtime smoke, Linux production build, and aggregate repository gate remain
unverified after Docker became unavailable; a skipped gate is not a pass.

**Done - [PR #270](https://github.com/brollysolutions/client1/pull/270) - credentialed browser CORS method/header hardening:**
`security/cors-policy` removes the API's wildcard method and request-header
grants. The explicit browser surface is now `GET`, `POST`, `PUT`, `PATCH`, and
`DELETE`, with `Authorization`, `Content-Type`, and `X-Business-Line` as the
only non-safelisted request headers. `X-Report-Truncated` is explicitly exposed
for the existing report download client. Configured origin matching and
credential support are unchanged, while configuration now fails closed for
wildcard, opaque `null`, userinfo, malformed-port, path/query/fragment, and
non-HTTP(S) entries. An empty origin list remains valid and denies all
cross-origin grants.

The inventory covers the central browser wrapper, refresh-cookie and Bearer
paths, business-line requests, report downloads, and both direct browser
uploads. Those uploads POST multipart form data to object storage rather than
the API and therefore retain their separate provider CORS policy. The secure,
host-only, path-scoped, SameSite-Strict refresh cookie is unchanged. There is no
API route, schema, generated contract, auth/RLS, business-line, upload policy,
dependency, CSRF, or proxy-trust change.

Fresh evidence: all 48 focused CORS/config tests pass on the host, and the
pre-final 42-test set passes inside the Linux API image. Positive cases cover a
production-style HTTPS origin across refresh, Bearer, business-line, JSON
upload-presign, report-download, and every approved method; negative cases
cover arbitrary, opaque `null`, suffix-confusion origins, HEAD/TRACE, and an
invented header. Simple requests and requests without `Origin` retain their
normal application responses. All 503 API files pass Ruff and format checks;
exactly one Alembic head, 11 migration/RLS tracking tests, and 4 production-
runtime tests pass. Web lint, strict typecheck, and all 91 files / 602 tests
pass. The native build compiles, typechecks, and generates 94/94 routes before
the established Windows standalone-symlink `EPERM`; the strict Linux
production image completes the same build, standalone copy, and image export.

The fresh Linux API aggregate completes with 1,911 passes and 13 failures. An
exact rerun of those failures on a newly migrated database makes the payout
grace-window and task-assignment cases pass, confirming order/shared-state
sensitivity; the remaining 11 reproduce stale content-block policy, UUID
property fixture, and validation-order expectations. No CORS/config test fails,
and the changed 48-test set is green after the aggregate. The repository's Bash
wrapper could not execute because this Windows host has no installed WSL
distribution; every available constituent gate above was run directly.
Security and maintainer review found no change-owned issue. Residual evidence
is the real deployed browser, reverse-proxy, and object-storage edge probe
against the exact release candidate. Next priority is the remaining frozen-
release blocker remediation and exact-candidate rerun.

**Rehearsed — NO-GO — [PR #268](https://github.com/brollysolutions/client1/pull/268) — frozen release candidate and launch evidence:**
`chore/frozen-release-rehearsal` freezes merged PR #267 at `3cc6bc0` and records
the full result in
[`release-rehearsal-2026-08-30.md`](release-rehearsal-2026-08-30.md). The work
corrects frozen-lock dependency auditing, five Python dependency findings, a
production API startup failure under its no-home user, and all 13 high/critical
findings in the web runtime. It also adds narrow historical Gitleaks false-
positive handling and production-runtime contract coverage.

The candidate is not launch-ready. Hosted GitHub jobs did not start because of
the account payment/spending-limit condition. The rebuilt API and directly
referenced service images retain unaccepted high/critical findings; pgBouncer's
base is EOL and production tags are not digest-pinned. Docker Desktop then
failed with engine HTTP 500 during the fresh aggregate API run and isolated
production/recovery exercise, leaving the aggregate, runtime CORS/auth/upload/
webhook journeys, and timed restore inconclusive. Real DNS/TLS, secrets,
backups, monitoring, incident ownership, and the named legal/privacy/trademark/
processor decisions remain external human gates. The essential-authentication-
cookie decision remains unchanged: no banner until non-essential storage is
introduced, then equally clear Accept/Reject controls where consent is required.

Fresh completed evidence: all 502 API files pass Ruff/format; exactly one
Alembic head plus 7 feature-tracking, 11 migration/RLS, and 4 production-runtime
tests pass; frozen Python and production Node dependency audits have no
unaccepted finding; a 492-commit Gitleaks run reports no leak and detects its
synthetic canary. Web lint, typecheck, 91 files / 602 tests, strict 94-route
Linux production build, non-root runtime, headers/redirects, and a zero-high/
zero-critical image scan pass. The fresh API aggregate reached 64% before the
engine failure and has no final total, so prior PR evidence is not presented as
a rehearsal pass.

**Done — [PR #271](https://github.com/brollysolutions/client1/pull/271) — `security/media-runtime-isolation` — frozen-release native-media blocker:**
Attacker-controlled MP4 parsing no longer executes in the credentialed API or
scheduler image. A digest-pinned, secretless worker performs FFprobe/FFmpeg
processing as UID/GID 10001 with a read-only root, an owned bounded noexec tmpfs,
all capabilities dropped, no-new-privileges, no volumes or public port, and no
route to the database, Redis, object storage, or other application networks.
Only the scheduler joins the internal `media-control` network. The API shares
and validates the exact production worker origin because its Settings model is
common, but it has neither a worker call path nor membership in that network.

The scheduler still owns the database row lock, object transfer, fail-closed
ClamAV scan, canonical replacement, retryable/private processing state, cleanup,
and retention. Existing authentication, ownership/RLS, private storage,
signature/type/size validation, quotas, idempotency, deletion, and upload API
contracts are unchanged. Missing or unsafe production worker configuration
refuses application startup; worker or scanner unavailability leaves work
private and retryable and removes partial output.

Runtime contracts assert the reviewed base pin and explicit one-CPU, 768 MiB
real-memory, 64-PID, 32-child-process, 185-second child-CPU, 180-second wall,
1.25 GiB child address-space, 20 MiB input/output/file, 128 MiB allocation,
single-thread codec/filter, and 64-descriptor bounds. The higher virtual-address
limit is intentionally distinct from the lower hard container memory cap: real
1080p H.264 encoding failed at 1 GiB virtual space, passed at 1.125 GiB, and
uses 1.25 GiB for bounded headroom while the 768 MiB cgroup cap remains intact.
The final 10-second health budget stayed healthy during intended transcode load.

Fresh evidence: focused API config/transport/storage/retry/scheduler tests pass
61; the hardened Linux worker passes 7/7 unit tests and a real 1920x1080
H.264/AAC round-trip; five sequential transcodes and four concurrent health
probes all return HTTP 200 with 21 ms maximum probe latency. Production-runtime
contracts pass 7, feature tracking 7, migration/RLS tracking 11, Ruff and format
all 503 API files, exactly one Alembic head, regenerated contracts with no diff,
production Compose rendering, web lint/typecheck, and 91 files / 602 tests.
The Linux API aggregate completes 1,899 passes and the same 13 unrelated
baseline failures; the native web build compiles, typechecks, and generates
94/94 pages before the established Windows standalone-symlink `EPERM`.

The exact worker image is
`sha256:2646e443e722b471149ee63359dbad253f36c0f1e06d1fca1c60110907e2d403`
with a 294-component CycloneDX 1.7 SBOM. Its Trivy 0.74.0 scan reports 137 high
rows, 7 critical rows, 45 unique advisory IDs, and 24 affected packages; no row
reported a fixed version. These native/transitive findings are contained by the
boundary, not removed, waived, or asserted unreachable. Container/kernel escape
and worker availability remain residual risks. The API image separately proves
FFmpeg/FFprobe absent but retains 14 high / 3 critical scan rows. Image/PDF
native parsing, ClamAV/service isolation, remaining API/service image findings,
hosted-CI recovery, immutable replacement of other production images,
exact-candidate rehearsal, recovery evidence, and all human/
environment sign-offs remain release blockers and the next priority. This slice
does not change SRS completion counts or the release NO-GO decision. Security
and maintainer review found no remaining change-owned actionable defect. After
integrating merged PRs #269 and #270, the combined config/CORS/media set passes
74 tests with one expected Windows POSIX skip; both seven-test runtime suites,
the tracking/RLS guards, and full 503-file Ruff/format checks pass.

**Human launch sign-off register prepared — approvals remain open — [PR
#269](https://github.com/brollysolutions/client1/pull/269):**
[`launch-signoff-register.md`](launch-signoff-register.md) adds a canonical,
evidence-linked decision register for trademark, legal entity, Terms,
privacy/data inventory, processors, DNS/TLS, secrets, monitoring, and incident
ownership. It defines valid
approver/date/evidence fields and bounded risk-acceptance rules without placing
secrets, private contracts, production exports, customer data, or privileged
legal material in Git. Every gate deliberately remains `Open`; this
documentation is not legal advice, environment proof, or launch approval. The
essential-authentication-cookie decision is unchanged, and non-essential
storage still requires prior privacy/security review and clear Accept/Reject
controls where consent applies. Fresh verification: every changed relative
Markdown link resolves, all 7 feature-tracking tests pass, `git diff --check`
passes, and security/maintainer review found no actionable issue.

**Done - [PR #267](https://github.com/brollysolutions/client1/pull/267) - FR-2.2 Admin controlled-correction and operational audit remediation:**
`codex/20260829-163717-implement` closes the original typed approved-listing
correction gap and all seven named audit families. The correction is a platform-
Admin-only, reason-required staged edit of an approved submission: the current
public catalogue row and approved media remain unchanged until RERA re-review
and approval update that same row. Content authoring/lifecycle, loan progression,
and property-deal progression now append same-transaction business audits;
later merged banner, offer, referral-rule, and automatic-task assignment writers
have explicit registry and regression coverage. Audit detail records operation,
status transitions, changed field names, identifiers, and the required correction
reason without copying customer, financial, or protected field values.

The exhaustive registry identified two newer read-only visibility gaps. The two
read-only Operational records deliveries now close `field_visibility_config`
and `financial_service_enquiries`, so FR-2.2 is Complete. Protected
secrets, locations, private media/documents, immutable ledgers, payouts,
ownership, RLS, and business-line boundaries are unchanged. The frozen-release
rehearsal and human launch sign-offs remain separate next phases.

Fresh evidence: all 502 API files pass Ruff and formatting; the final affected
registry/schema/property/content/loan/deal set passes 174 tests. The Docker
aggregate completes 1,881 passes, 15 failures, and 2 skips in 63m35s; all 15
failures match the unrelated stale/shared-state baseline documented by PR #259,
while the changed families are green in the final focused run. The audit
migration round-trip and exactly one Alembic head pass; generated OpenAPI and
TypeScript contracts are current. Feature tracking (7), migration/RLS tracking
(11), the base-ref co-change guard, and `git diff --check` pass. Web lint,
strict typecheck, and all 91 files / 602 tests pass. The native build compiles,
typechecks, and generates 94/94 routes before the established Windows
standalone-symlink `EPERM`; the strict Linux production image completes through
standalone export and includes the correction route. An authenticated Admin
browser pass covers Published -> Edit -> Open correction plus the 390x844 form,
required reason, retained-media copy, return navigation, no horizontal overflow,
and no changed-page console error. Security, design/accessibility, and final
maintainer review found no remaining change-owned issue.

**Done - [PR #266](https://github.com/brollysolutions/client1/pull/266) - pre-deployment authentication and session assurance:**
`codex/20260829-163717-implement` closes two bounded gaps found while tracing
the password and session lifecycle for the direct pre-deployment request.
Unknown-mobile login now performs one verification against a valid non-secret
Argon2id placeholder and follows the same identifier/IP failure budgets,
nullable-subject security-event persistence, and generic rejection as a known
account with a bad password. Password-reset capabilities now carry a dedicated
ten-minute expiry instead of inheriting the general access-token lifetime.

Signed reset purpose/mobile claims, atomic token single use, neutral account-
state failures, refresh rotation/reuse detection, and password-triggered
access/refresh revocation are preserved. The cookie regression asserts
`HttpOnly`, `Secure`, `SameSite=Strict`, the exact refresh path, and host-only
scope. The adjacent mobile-change test now correctly proves generation 1 -> 2
for mobile replacement and 2 -> 3 for the password reset already in that
scenario. There is no MFA/SSO, identity, role, RLS, migration, dependency, API-
shape, or auth-screen change.

Fresh evidence: both focused regressions failed before implementation and the
final direct service tests pass; the Docker-backed auth directory passed all
267 tests before the final audit/rate-symmetry follow-up, and the adjacent
mobile-change regression passes afterward. All 501 API files pass Ruff and
format checks. The aggregate API run completed with 1,877 passes and 16
failures in 74 minutes; correcting and rerunning the one adjacent stale
assertion leaves the same 15 unrelated stale/shared-state baselines documented
by PR #259. Web lint, strict typecheck, and all 91 files / 601 tests pass. The
native production build compiles, typechecks, and generates all 94 pages before
the established Windows standalone-symlink `EPERM`; the Linux retry became
infrastructure-inconclusive when Docker Desktop's engine stopped responding.
Feature tracking (7), migration/RLS tracking (11), the base-ref co-change gate,
and exactly one Alembic head pass. Security and maintainer review found no
remaining actionable issue.

**Done - shared dashboard interaction foundation:**
`codex/20260829-163717-implement` ([PR #265](https://github.com/brollysolutions/client1/pull/265)) continues the direct pre-deployment request
with a bounded shared-shell and primitive change. It adds dashboard bypass
navigation and makes navigation resizing, press/hover feedback, dialogs,
drawers, menus, and popovers use consistent restrained timing with equivalent
reduced-motion states. It does not redesign individual workflows, add
decorative looping motion, or alter API, authorization, RLS, business-line,
session, payment, upload, dependency, or data behavior.

The dashboard skip link is the first application-owned focus target and moves
focus to the shared main landmark. Shared direct feedback completes in 150ms;
structural shell/dialog/drawer changes complete in 200ms or less. Every changed
spatial animation has a reduced-motion fallback, `transition-all` remains
prohibited, and menu/select/tooltip/accordion/tab state remains perceivable
without animation.

Fresh evidence: the focused interaction contract failed four assertions before
implementation and passes all four afterward; web lint and strict typecheck
pass; all 91 web test files / 601 tests pass. A focused Playwright Client
journey verifies visible skip focus and main-content transfer, computed
`transition-property: none` under reduced motion, the 390px Workspace drawer,
close behavior, and no horizontal overflow. The native build compiles,
typechecks, and generates 94/94 pages before the established Windows
standalone-symlink `EPERM`; the strict Linux production image completes the
same build plus standalone copy and image export. Design/accessibility review
found no actionable issue. The development Compose stack was restored after a
base-only invocation briefly omitted its source-mount override; no tracked
runtime configuration changed.

**Done - pre-deployment launch foundation:**
`codex/20260829-163717-implement` ([PR #264](https://github.com/brollysolutions/client1/pull/264); direct user instruction; no formal
requirement or completion-percentage change) is the first cohesive slice of the
broader pre-launch request. The public shell and campaign preview now use the
single Dhanadhara identity, with the wordmark restored to desktop public chrome.
Strict production-image configuration rejects missing, sample, malformed, or
insecure public origin/contact/API/asset values while local previews retain
explicit sample fallbacks. Privacy, Terms of Use, and the new responsive Cookie
Notice are linked from every public footer and the sitemap. The notice records
the two actual essential authentication cookies plus separate browser storage
and explains why an accept-only banner would not provide meaningful consent.

All web routes receive a centralized CSP, frame/object blocking, MIME-sniffing,
referrer, permissions, opener, origin-agent, and production-only one-year HSTS
baseline. HSTS deliberately excludes subdomains until the operator inventory
proves they are permanently HTTPS. Normal-text brand/action/status tokens meet
WCAG AA on white and cream; broad `transition-all` animations were replaced by
the properties they actually animate, reduced-motion behavior was added to the
affected shared controls, and public pages gained a first-focus skip link. The
tracked pre-deployment checklist covers visual identity, brand promise,
consumer psychology, narrative/claims, market execution, legal/trademark/data,
cookies/consent, application/database/upload/payment security, TLS/secrets,
restore/monitoring/incidents, release sign-off, and post-launch review.

This slice deliberately does not introduce analytics, advertising cookies, a
consent-management vendor, external telemetry, dependencies, auth/RLS/payment
changes, or a page-by-page redesign. Those would widen the privacy, security,
and regression surface beyond a reviewable launch-foundation change. Existing
server-side authorization, secure refresh cookies, reset/session revocation,
rate limits, upload controls, payment-webhook verification, RLS, secret guards,
and audit logging remain unchanged and must continue to pass their existing
gates.

Fresh evidence: web lint and strict typecheck pass; all 90 test files / 597
tests pass, including new identity, strict Docker/Compose wiring, cookie
inventory, header/CSP/HSTS, legal-link, logo, and ten-token contrast gates. A
fresh Next production build compiles, typechecks, and generates 94/94 pages,
then reaches the repository's established Windows standalone-copy symlink
`EPERM`. Desktop and 390px Playwright review returns 200 with no console error
or horizontal overflow, exposes Dhanadhara in the shared header, puts the skip
link first in keyboard focus, shows every cookie field as a mobile card, and
turns off the announcement marquee under reduced motion. Security/design review
fixed the absent public wordmark, hidden mobile table fields, overly broad
transitions, client-side placeholder-bundle path, strict loopback allowance,
sample-value acceptance, and premature HSTS subdomain scope. No actionable
change-owned security or design finding remains. After an initial Docker Desktop
engine HTTP 500/RPC EOF, the controlled retry passed: the strict Linux
production image compiled, typechecked, generated 94/94 pages, completed
standalone tracing/copy, and exported successfully. The pre-existing dev web
container was restored and returned to its healthy startup path afterward.

**Done - [PR #263](https://github.com/brollysolutions/client1/pull/263) - rent/lease listings and external listing links:**
`claude/20260829-133027-rent-for-properties-link-option-while-list` ([PR #263](https://github.com/brollysolutions/client1/pull/263); direct user instruction; no formal requirement or completion-percentage
change) adds a sale-vs-rent axis to the real-estate catalogue and a structured,
host-allowlisted place for author-supplied links out to the property elsewhere.

Before this change the catalogue was sale-only. `properties` and
`property_submissions` had no listing-intent column, `format_inr_display` in
`app/services/property_submissions.py` always produced lakh/crore strings, and
`features/real-estate/property-filter-body.tsx` offered no transaction facet.
Migration `c8d0e2f4a6b9` (off the single head `b7c9d1e3f5a8`) adds the
`re_listing_intent` enum plus `listing_intent`, `security_deposit_paise`,
`minimum_lease_months`, `available_from`, and `listing_links` to both tables, and
a partial index on active rows. It is expand-only: `listing_intent` is NOT NULL
with server default `sale`, which is an exact backfill because every pre-existing
row was a sale listing. No RLS policy or grant changed -- `properties_rls` is a
row-level `FOR SELECT` predicate with no column dimension, and the existing
grants on both tables are table-wide.

`price_paise` is reused as the headline amount (sale price, or monthly rent)
rather than adding a parallel `monthly_rent_paise`, so every existing sort,
filter, and index keeps working; `format_inr_display` branches on intent.
Rent-only fields are rejected on a sale listing in both directions, which is what
stops a draft switched back from Rent to Sale from shipping a stale deposit.
`sale_type` is now optional on the project/commercial/plot detail models and is
required for sale and forbidden for rent.

The link field is a deliberate, narrow carve-out from the property no-links
policy. `_normalize_public_text` in `app/schemas/property_details.py` still
rejects every URL, email, and markdown link in free text, and that test still
passes. `app/schemas/listing_links.py` derives the platform from an exact-match
host allowlist instead of trusting an author-supplied value, so a link cannot
wear a badge for somewhere it does not go, and `lib/listing-links.ts`
re-resolves every stored link at render time so a row saved before an allowlist
change cannot render as trusted. Links reach the public catalogue only through
the existing Admin approval gate, and render with
`target="_blank" rel="noopener noreferrer"`.

Fresh evidence: API Ruff check and format pass; `alembic heads` reports exactly
one head (`c8d0e2f4a6b9`); 61 property schema, submission, and price-display
tests pass, including new coverage for the intent rules, host-allowlist
rejection (non-HTTPS, embedded credentials, suffix-confusion `youtube.com.evil.example`,
shorteners, `javascript:`, protocol-relative), platform-spoofing, the four-link
cap, and the unchanged narrative link ban. Contracts regenerated and committed.
Web lint passes, strict typecheck passes, and all 84 files / 567 unit tests pass,
including the form-surface registry gate for the new
`features/real-estate/listing-links-field.tsx`. `pnpm build` compiles, typechecks,
and generates all 93 pages; the standalone symlink copy step fails with EPERM on
this Windows host, which is an environment limitation of `output: "standalone"`
and unrelated to this change.

**Done - [PR #262](https://github.com/brollysolutions/client1/pull/262) - campaign phone preview withdrawn:**
`claude/20260829-131005-remove-phone-preview-as-of-now` (direct user
instruction; no formal requirement or completion-percentage change) removes the
phone preview added in PR #261. With a single width remaining, the size control
is removed rather than left rendering one option.

`ViewportFrame` now renders at `DESKTOP_VIEWPORT_WIDTH` and takes no viewport
prop; `VIEWPORT_WIDTHS`, `ViewportName`, `viewportLabel` and the `PreviewDevice`
type are removed, as is the device state in the banner wizard, offer form,
banner queue and offer queue. `CampaignPreviewPanel` and `WorkspacePreviewFrame`
state the previewed width as static text. The scaling, centring, `inert`
treatment and production-component parity are unchanged, and the file documents
what restoring a phone preview would take.

Fresh evidence: web lint, strict typecheck, and all 82 files / 523 unit tests
pass; the viewport-contract test now asserts a single width and the absence of a
size switcher. Live browser review on the Docker stack confirms no `Preview
size` group and no phone or desktop control on the banner wizard, the offer
form, or the banner edit workspace, a static `Desktop · 1440px` caption on all
three, and the preview still laying out at 1440 CSS pixels while rendering
scaled to 1258, with no console errors. No API, contract, migration,
authorization, or RLS behaviour changed.

**Done - [PR #261](https://github.com/brollysolutions/client1/pull/261) - campaign authoring follow-up:**
`claude/20260829-122607-the-current-ui-is-good-for-banner` (direct user
instruction; no formal requirement or completion-percentage change) closes six
defects reported against PR #260.

The banner workspace used `DashboardFormPage` without an aside, which caps at
`max-w-5xl`; inside the full-screen dialog that left an empty band down the
right-hand side. A `wide` mode now lets a form that carries its own full-width
content fill the workspace, and both the banner wizard and the offer form use
it -- the offer form's preview moves out of a 20rem aside and above the fields,
where a signed-in dashboard can actually be read.

The preview offered three viewports; the middle one sat between two sizes that
already bracket every breakpoint. It is now desktop and phone only. The phone
preview also rendered unscaled and left-aligned in a panel far wider than the
device: `ViewportFrame` now hugs the scaled content, centres it, and frames the
phone as a device.

Every destructive confirmation used `window.confirm`, which Chrome renders as
browser chrome pinned to the top of the window rather than over the workspace
that asked -- reported as "popping from top of the chrome browser". `useConfirm`
replaces all twelve call sites across the banner, offer, media library, artwork
upload, referral and broadcast views with an in-app dialog carrying real titles,
consequences and destructive styling. Handlers that must stay synchronous
(`onOpenChange`) keep their dialog open and let the confirmation above it
decide. The broadcast gate keeps its exact semantics, recipient count included.

Preview chrome carried the `Logo` component's "Loans & Real Estate" wordmark; it
now carries DhanaDhara. The offer preview rendered a lone `max-w-md` card in an
invented content area, and now renders inside the same `Dashboard highlights`
band and three-column grid `personalized-placements.tsx` uses in production.

The approvals desk opened on every campaign ever created, with nothing marking
the few that needed a decision, under a heading that repeated its own page
title. It now opens filtered to `pending_approval`, carries per-tab outstanding
counts and a workload chip, drops the duplicate heading, and gives reviewers a
preview-led layout where the composition leads and the read-only fields support
it.

Fresh evidence: web lint, strict typecheck, and all 82 files / 524 unit tests
pass, including a new source-scanning guard that fails if `window.confirm`
returns to application code and a viewport-contract test that fails if a third
preview size is reintroduced. Live browser review on the Docker stack confirms
the workspace right-hand gap is now only the dialog's own 46px padding (was
~380px), exactly two device controls labelled Desktop and Phone, the phone
preview centred at 390px inside a device frame, DhanaDhara present and the old
wordmark gone, the offer preview inside the real highlights band, in-app
confirmations on both the wizard and the media library with **zero** native
dialogs captured across the whole run, and the approvals desk reporting
"125 campaigns waiting" with per-tab badges (95 / 30) and a Pending approval
filter. No API, contract, migration, authorization, or RLS behaviour changed.

**Done - [PR #260](https://github.com/brollysolutions/client1/pull/260) - Sub Admin banner and offer authoring redesign:**
`claude/20260829-091848-lets-plan-subadmin-banners-and-offers-righ` (direct user
instruction; no formal requirement or completion-percentage change) rebuilds the
authoring experience PR #259 shipped around a sound data model.

Four defects drove it. The preview clamped `max-width` instead of using the
1440/768/390 viewports its own specification requires, so inside the ~480px
authoring column "Desktop" laid the production carousel out at roughly 480 CSS
pixels and fired mobile breakpoints under a panel labelled "Exact banner
preview". That preview sat inside hand-drawn furniture: an invented nav bar, a
fake Login pill, three grey skeleton blocks and a hardcoded cream that is not the
page background. Public artwork was a text dropdown of "label - version" strings,
and the API returned 422 for any `media_asset_id` outside the dashboard, so
uploading an image for the homepage, sponsor or section carousels was impossible
by design. Dashboard banners and dashboard offers had no bundled artwork at all
while every library thumbnail was force-cropped to 2:1, leaving a 9:5 hero and a
16:9 sponsor visually identical.

A campaign now takes artwork from exactly one source: a governed category
template, or a Media Library asset chosen or uploaded for that campaign alone.
Property promotion still requires a template, because the category decides which
listings a campaign may advertise. `campaign_media_assets.usage_type` splits per
rendered surface (`homepage_banner`, `section_banner`, `sponsor`,
`dashboard_banner`, `dashboard_offer`, `campaign`), upload validates the ratio
against that surface's target within +/-0.08 rather than one 1.45-2.75 band, and
the Media Library and in-form picker group by surface with thumbnails at each
surface's real shape. Fourteen bundled dashboard/offer assets are generated
deterministically from already-licensed campaign WebPs and registered by migration
`b7c9d1e3f5a8`. Banner authoring is a three-step wizard (Where, Artwork, Message)
with a persistent preview; `/dashboard/banners` and `/dashboard/offers` are
separate pages that both reach the Media Library as a destination and as an
in-form picker, and `/dashboard/campaigns` redirects so pre-split notification
links keep resolving.

Two latent defects were found and fixed on the way. Six call sites resolved a
banner/offer `image_key` through `storage.public_asset_url`, which returns None
for the bundled `/banner-templates/...` references the Media Library already
stored -- such campaigns rendered imageless and `validate_offer_for_review`
rejected the offer outright, so bundled artwork could never be submitted. And the
`allow_legacy` escape hatch matched every media-backed public banner, so a PATCH
clearing `media_asset_id` would have left a public banner with no artwork.

Fresh evidence: API Ruff check and format pass; the migration applies cleanly and
Alembic reports the single `b7c9d1e3f5a8` head; OpenAPI and generated TypeScript
contracts were regenerated and contain only the expected `usage_type` enum delta.
Thirteen new API tests cover media-backed public banners at all four public
placements, both artwork sources rejected together, cross-surface artwork
rejected, artwork-less public banners rejected on create and on patch, bundled
`image_url` resolution, and offer submission on bundled artwork. The full
changed-and-adjacent set -- campaign media, banners, offers, public banners,
personalization, banner catalogue, platform-scope RLS, media processing and CMS
activation -- passes 185 tests against the final tree. The aggregate run reached
1,819 passes / 17 failures / 10 skips in 1h39m on the shared stateful database;
none is change-owned. The only campaign-adjacent one,
`test_cms_activation.py::test_legacy_offer_link_does_not_gate_banner_activation`,
passes 23/23 in isolation, and the remaining sixteen are the documented
payout, content-block, catalogue, mobile-change, notification, telecaller,
vehicle-arrangement and employee-assignment baselines that predate this branch. Web lint, strict
typecheck and all 81 files / 521 unit tests pass, including new surface-geometry
and preview-chrome tests and an extended asset-contract test pinning the seeded
artwork by geometry and hash. Live browser verification on the Docker stack
confirms the preview lays out at 1440 CSS pixels and renders scaled to 946, the
mobile toggle switches the real layout width to 390, the library segregates into
six surface sections whose thumbnails measure 1.80/1.78/2.50, the picker swaps
artwork sets with the placement, both authoring pages reach the Media Library,
the legacy `/dashboard/campaigns` links redirect, heading order is h1 then h2, and
390px has no page-level horizontal overflow with no console errors. The Windows
`pnpm build` reaches "Compiled successfully", type validation and 93/93 pages
before the established standalone-symlink `EPERM`, which reproduces identically on
a clean baseline tree. Security review found no reachable issue: client-settable
`image_key` remains pattern-locked to `public/(banners|campaign-media)/<uuid>/`,
`image_ref` is database-constrained and `..`-free, per-placement usage types and
the business-line check gate every attach, and the listing now returns fewer
fields than before. Design review moved the library heading level under the page
h1, moved `aria-invalid` off a wrapper div onto the radiogroup widgets, gave
images explicit intrinsic dimensions, and named the wizard's form controls.

**Done - [PR #259](https://github.com/brollysolutions/client1/pull/259) - Sub
Admin Campaign Studio, campaign Media Library, and Admin approval desk:**
`codex/20260828-222513-banners-and-offers-are-managed-by-subadmin`
(direct user instruction; no formal requirement or completion-percentage
change) moves banner and authenticated-offer authoring
entirely to the shared Sub Admin team. Admin now has a read-only approval desk
with production-matched desktop/tablet/mobile previews, approve, reasoned
change request, and audited soft removal; removed campaigns are excluded from
staff lists, public/personalized serving, activation jobs, and dashboard
counts. Optimistic versions protect team edits, creator identity remains
immutable provenance, reviewed campaigns retain history, and lifecycle
decisions notify the original maker.

The Sub Admin-only Media Library provides scanned/canonicalized JPEG, PNG, and
WebP upload, business-line and placement metadata, alt text, tags, provenance,
archive/restore, live where-used evidence, and permanent deletion only when no
template/banner/offer reference exists. PostgreSQL RLS independently denies
Admin and Client catalogue access. The existing 44 governed template images
are registered without URL changes, historical uploaded references are
backfilled, and three generated wide/text-free WebP starter images are added.
Provider logos, public interface illustrations, listing fallbacks, notification
icons, and private/customer uploads retain their existing purpose-specific
ownership and storage boundaries. Legacy routes redirect into one uncluttered
Campaign Studio or the approval desk, and navigation exposes Media Library only
to Sub Admin.

Fresh evidence: API Ruff and format checks pass; the additive migration
downgrades/upgrades cleanly and Alembic reports the single
`a6b8c0d2e4f7` head; OpenAPI and generated TypeScript contracts were regenerated.
The broad changed/adjacent campaign, serving, scheduler, authorization, and RLS
set passes 171 tests, and the final campaign media/banner/offer rerun passes 59
tests. The aggregate API run produced 1,815 passes and 18 failures; three new
exhaustive classification/policy-ledger failures were fixed and included in the
171-test pass, leaving 15 unrelated stateful/stale payout, content-block,
catalogue, mobile-change, notification, telecaller, and vehicle baselines.
Web lint, strict typecheck, and all 80 files / 511 unit tests pass. Three focused
live-stack Playwright role journeys pass for Sub Admin authoring/library/legacy
redirects and Admin approval/media denial. The Linux production image compiles,
typechecks, generates all 93 pages, and completes standalone tracing. Security
review fixed public-object cleanup on failed media transactions and blank-note
normalization; design review removed redundant campaign chips, associated new
controls, preserved unsaved-upload confirmation, and added picker error/archive
states. Final security, responsive/accessibility, and maintainer review found no
remaining actionable issue. Delivery is linked in PR #259.

**Done — [PR #258](https://github.com/brollysolutions/client1/pull/258) —
invitation, staff access, finance, banner, offer, and responsive-dashboard
overhaul:**
`codex/20260828-165138-1-agent-invite-modify-agent-invite-ui` (
direct user instruction; no formal requirement or completion-percentage change)
moves Agent and staff invitation password creation into the existing auth shell
without changing their public token URLs. Admin staff creation is now a floating
workspace rather than an always-visible card; a one-use setup link is attempted
immediately after creation and remains retryable beside the legacy one-time
password fallback. Staff access and Operational accounts have full-view floating
directories with advanced filters, while the page keeps compact previews.

Sub Admin finance now has a dedicated overview, maker-only payout requests, and
future-rule/referral activity separated from Admin review and settlement.
Referral rules use live/retired language and can be permanently deleted only by
their owner (or platform Admin) after retirement and only when no referral
history references them; the foreign key and race translation preserve used
rules. Admin owns immutable banner-media versioning, and Sub Admin lists/authors
campaigns from approved media. Coupon offers are now image-led partner campaigns
with draft, approval, scheduling, activation, expiry, and archive audit evidence;
they require an HTTPS partner destination, code, artwork, visible terms, and an
explicit Client/Agent/Employee/Telecaller audience. Anonymous offer serving and
public banner coupon badges are removed. Dashboard users copy the code, open the
partner checkout, and enter it before payment; Dhanadhara neither applies nor
tracks redemption without a partner integration.

Shared filter controls use responsive auto-fit layout, shared tables render as
mobile cards below desktop widths, nested controls no longer trigger row opens,
and global horizontal scrollbar chrome is removed without requiring page-level
horizontal scrolling. Duplicate `/dashboard/banners/new` and
`/dashboard/offers/new` pages are gone. The offer artwork orphan sweep now keeps
both banner and offer references, line changes clear stale placement state, and
malformed nullable PATCH fields fail at validation instead of reaching database
constraints.

Fresh evidence: API Ruff and format pass; the two migrations downgrade and
upgrade cleanly and Alembic reports one head; OpenAPI and generated TypeScript
contracts are current; 144 changed/adjacent API, RLS, scheduler, public-serving,
orphan-cleanup, and authorization tests pass. Web lint, strict typecheck, and all
80 unit-test files / 510 tests pass. The isolated Linux Docker production build
compiles, typechecks, generates 90/90 pages, and completes standalone tracing.
Eight focused Playwright scenarios pass for every role's navigation, Admin staff
creation, removed authoring pages, and all three Sub Admin floating workspaces;
manual review covered the changed Admin/Sub Admin pages and invalid invite links
at desktop and 390px mobile widths. The aggregate API run stops on an unrelated
stale content-block RLS assertion whose expected policy predates checked-in
migration `aa12bb34cc56`; the full Playwright command also exhausts its existing
per-IP OTP test budget and contains one unrelated provider-link expectation.
Security, responsive design/accessibility, and maintainer review found no
remaining change-owned defect.

**Done on branch - Admin operational refinements for loan, filters, providers,
staff layout, and Agent setup handoff:**
`codex/20260828-123646-1-problem-with-the-floating-window-of`
([PR #257](https://github.com/brollysolutions/client1/pull/257);
direct user instruction; no requirement or completion-percentage change) makes
the Admin loan-application window a bounded, content-sized wide panel; keeps
Clear filters in the shared control grid instead of allocating a second action
row; and gives Create staff account and Staff access equal desktop columns and
matched panel height.

Financial Providers now completes CRUD with guarded permanent deletion. Admin
may delete only a provider with zero loan-application and zero configured-offer
references; referenced providers remain disable-only. Application and offer
counts are returned in the generated contract and shown in the provider table.
The service locks the provider, rechecks both reference families, maps a final
foreign-key race to `409`, appends `bank_deleted`, and cleans up only canonical
managed logo objects after commit. An additive migration replaces the historical
loan-application `SET NULL` foreign key with `RESTRICT`, grants Admin-only delete
through RLS, and keeps availability rows as disposable cascading configuration.

Agent approval now has the same safer link handoff as staff provisioning. A
new Setup links tab lists approved active Agents still awaiting their first
password, is refreshed whenever opened, and is paginated at ten rows; Admin can
create/copy/share/revoke or replace a seven-day link immediately after approval
or later. The public noindex `/agent-invite/{token}` page reuses the established
password form. Link rows store only SHA-256 token hashes and lifecycle/identity
foreign keys; a partial unique index permits one outstanding link per identity;
Admin-only, column-scoped RLS protects issuance/revocation; anonymous preview
and acceptance have separate IP budgets, rederive approved/profile/account
eligibility, and consume the link atomically with password activation. Unknown,
expired, used, and revoked tokens share one response, and audit details contain
neither token nor applicant PII.

Fresh evidence: API Ruff check/format and the exhaustive operational-coverage,
route-authorization, business-line-classification, and platform-scope contracts
pass. Eighty Docker-backed provider/invite/API/RLS and exhaustive-contract tests pass, covering
unused deletion, application/offer refusal, role denial, link issue/reissue,
revoke/expiry, password-policy non-consumption, acceptance/login, and delayed
candidate removal. Web lint, strict typecheck, and all 80 files / 512 tests pass.
The production build compiled, typechecked, and generated 90/90 pages before
the established Windows standalone-symlink `EPERM`. Live Playwright at 1440px
measured equal 554px staff panels, Clear filters on the same row, and the loan
dialog at 1024x415 instead of 1408x968; the Agent Setup links tab loaded without
console errors and the 390px body had no horizontal page overflow. The aggregate API run completed 1,799 passes / 22 failures in a
stateful shared database; three new exhaustive-contract failures were fixed and
pass in isolation, while the remaining failures are unrelated seeded-count,
suite-order/RLS-state, payout/mobile, notification, telecaller, and vehicle
tests outside this diff. Security, responsive design/accessibility, and
maintainer review found no remaining change-owned issue.

**Done on branch - restore one Alembic head after independent migrations:**
`fix/merge-alembic-heads` addresses the Docker startup failure introduced when
the Lead Details validation migration (`84a5b6c7d8e9`) and staff first-login
invite migration (`b1f7c93ad204`) both landed as children of
`73f4c2a91d6e`. Alembic correctly refuses the ambiguous singular `head`, so the
API exits before binding its port and scheduler/web dependencies cannot start.
The fix is an empty merge revision with both revisions as parents. It does not
change schema, data, grants, RLS, either parent's upgrade/downgrade logic, API
contracts, or requirement completion.

Fresh evidence: host and container `alembic heads` report only
`c2d8e4f6a901`; the live database records that mergepoint. Startup applied the
outstanding staff-invite branch and then the merge revision, while the already
applied loan-transaction branch remained intact. Database inspection confirms
both `staff_invite_links` and the non-empty transaction-history check. The
migration/RLS and Ruff checks pass, and API, scheduler, and web all reach
healthy. Downgrading the merge revision intentionally changes no object and
only re-exposes the two parent heads.

**Done - concise server-fetch timeout diagnostics** on
`codex/20260827-065108-the-lead-details-page-ui-its-kinda` ([PR
#245](https://github.com/brollysolutions/client1/pull/245); direct user-reported
Docker log noise; no requirement or completion-percentage change): the
five-second anonymous server-fetch guard, typed failure result, and fail-soft
homepage behavior are unchanged. Network exceptions are now logged as a
bounded name/message string instead of a raw Node `DOMException`,
so Next.js no longer prints `INDEX_SIZE_ERR` through `DATA_CLONE_ERR` around an
otherwise actionable timeout. The regression failed first against the raw
object and passes with the concise `TimeoutError` diagnostic. ESLint, strict
typecheck, and all 80 web test files / 511 tests pass. The production build
compiled, typechecked, and generated 93/93 pages; its unavailable build-time
API reproduced concise timeout/fetch diagnostics before the unchanged Windows
standalone-symlink `EPERM`. No API, contract, authorization/RLS, data,
dependency, timeout policy, parse-error diagnostics, or rendered UI changed.
**Done - Admin/Sub Admin dashboard overhaul, Phases 1-9:** the work was rebased
and merged one phase at a time through [PR #246](https://github.com/brollysolutions/client1/pull/246),
[#247](https://github.com/brollysolutions/client1/pull/247),
[#248](https://github.com/brollysolutions/client1/pull/248),
[#249](https://github.com/brollysolutions/client1/pull/249),
[#250](https://github.com/brollysolutions/client1/pull/250),
[#251](https://github.com/brollysolutions/client1/pull/251),
[#252](https://github.com/brollysolutions/client1/pull/252),
[#253](https://github.com/brollysolutions/client1/pull/253), and
[#254](https://github.com/brollysolutions/client1/pull/254). Conflict resolution
preserved the newer shared 25-row pagination and Lead Details validation work
that landed after the original overhaul branch diverged. Final cumulative
evidence is strict typecheck plus all 81 web test files / 515 tests; the commit
gates also pass feature tracking, migration/RLS checks, API lint/format, and web
lint. The detailed phase sections below retain their contemporaneous evidence.

**Done - optional public content-block 404 log classification** on
`codex/20260827-065108-the-lead-details-page-ui-its-kinda` ([PR
#244](https://github.com/brollysolutions/client1/pull/244); direct user-reported
operational noise; no requirement or completion-percentage change): PostgreSQL
checkpoint completion and PgBouncer login-attempt entries are normal. The
public API intentionally retains `404` for a missing or
unpublished optional block, while the server-only fetch wrapper now lets this
specific caller declare that status expected without changing its typed failure
result. Unexpected `404`/`500`, network, and parse failures remain logged.
Fresh evidence: the focused 11-test regression and neighboring 44-test public
fetch set pass; ESLint and strict typecheck pass; all 80 web test files / 511
tests pass. Live Docker verification records the API's intentional
`homepage-closing` `404` as INFO, the homepage as `200`, and no matching web
`serverFetchJson.http_error`. The production build compiled, typechecked, and
generated 93/93 pages before the unchanged Windows standalone-symlink `EPERM`;
host-side Docker-only `api` DNS failures continued to fall back and log.

**Done - explicit pagination for growing dashboard lists** on
`codex/20260827-065108-the-lead-details-page-ui-its-kinda` ([PR
#243](https://github.com/brollysolutions/client1/pull/243); direct user instruction;
no requirement or completion-percentage change): the audit confirmed that the
application had no infinite-scroll implementation. A shared accessible 25-row
Previous/Next control now bounds every identified primary growing dashboard
history or work queue that previously rendered its full fetched collection:
Client loan applications, transactions, support tickets, referrals, property
submissions, and loan-media application groups; Agent leads and commission
history; Telecaller leads; Employee tasks and vehicle arrangements; and Admin
commission/cashback/referral/support queues, financial products, document
verification groups, and all report tables. Existing Admin/Sub Admin paginated
surfaces reuse the compatible shared control. Pages clamp safely after a
collection shrinks, and filter/sort changes reset affected views to page one.

No API, generated contract, authorization, RLS, business-line scope, query
ordering, filter semantics, totals, or money-transition behavior changed.
Finite child lists tied to one lead/application, intentionally capped dashboard
previews, fixed configuration matrices, and already server-paginated catalogue
or audit views remain unchanged. Fresh evidence: web lint and typecheck pass;
all 80 Vitest files / 510 tests pass, including four focused helper tests. The
production build compiled, typechecked, and generated 93/93 pages before the
established Windows standalone-symlink `EPERM`; unrelated public API fetches
timed out during static generation and used their existing fallbacks. A
source-level design/accessibility review found no actionable issue. Live
Playwright could reach the local web app but the prior authenticated session had
expired (`/api/v1/auth/refresh` returned 401), and the environment had no
synthetic 26-row role dataset, so interactive Next-page verification remains the
documented residual gap rather than mutating seed data solely for proof.

**Done - Telecaller Lead Details validation and workflow hierarchy** on
`codex/20260827-065108-the-lead-details-page-ui-its-kinda` ([PR
#242](https://github.com/brollysolutions/client1/pull/242);
direct user-reported defect and UI follow-up; no requirement or completion-
percentage change): loan transaction creation now requires a trimmed bank,
positive amount, 0-100% interest rate, and date at both web and FastAPI
boundaries. Numeric precision matches the PostgreSQL columns, extra request
fields are rejected, and an additive migration removes only wholly blank
legacy rows before adding a narrow non-empty check; partial historical rows,
append-only behavior, grants, RLS, assigned-lead authorization, and business-
line isolation are preserved. Field tasks now require trimmed instructions and
future optional due times; call follow-ups, loan progress terms, and property
deal terms have matching inline validation, API issue mapping, and first-invalid
focus. The generated OpenAPI and TypeScript contracts are updated.

The page now puts application/deal work first, collapses submitted application
answers, presents immutable transaction history as a labelled table, groups
status and call logging in a compact desktop rail, and orders those call controls
immediately after the business workflow on mobile. The header exposes visible
Phone and WhatsApp buttons. Fresh evidence: API Ruff/format; 22 schema tests;
three Docker-backed API/database-RLS tests; migration downgrade/upgrade/upgrade
and one Alembic head; web lint/typecheck and 79 files / 506 tests (including seven
new focused validators); production compilation, type validation, and 93/93 page
generation before the established Windows standalone-symlink `EPERM`; and live
desktop/mobile Playwright review. An empty browser submission showed all four
field errors, focused Bank, and emitted no transaction request; the migrated
page retained its meaningful row without the two blank rows. The aggregate API
run reached 19% before the unchanged Admin coverage-contract failure for
`financial_product_provider_offers`, reproduced with `--lf -x`. Security,
design/accessibility, and maintainer review found no change-owned issue.
**In progress - Admin/Sub Admin dashboard overhaul Phase 9: remaining CMS
queues, property submissions, and staff Website content removal** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction;
completion coverage remains 99.4% pending a formal SRS revision): Banners and
offers now use the full-width dashboard shell and the shared `FilterBar`,
`DataTable`, status badge, loading/empty/error states, pagination, and row-open
workspace interaction. Admin can still approve, reject, archive, and inspect
banner records but cannot edit draft/rejected fields; the Admin offers view is
read-only. Sub Admin retains the existing banner/offer authoring actions,
replacement rules, schedules, audience grammar, raster-media validation,
approval lifecycle, and dirty-close protections. Referral and banner authoring
now use the shared form-section hierarchy, as do audience targeting fields.

My property submissions moves from a card list to the shared data table and
opens a centred record dialog containing its state, listing details, reviewer
note, and the existing Edit and irreversible Withdraw actions. Property
submission and subtype-detail forms now use shared form sections without
changing taxonomy, validation, RERA, media, edit, or withdrawal behavior.

The final direct product instruction removes Website content management from
both staff roles. The Admin/Sub Admin navigation and route grants, Sub Admin
home metric/quick action, `/dashboard/content` pages, staff content queue/form,
guide, preview, filter, API client, form-registry entries, and browser/unit
expectations have been removed. Direct navigation now returns 404 for both
roles. This does not delete existing content records or public-site copy:
public content-block rendering and tests remain, and backend content endpoints,
authorization, data, and lifecycle rules are unchanged. Earlier ledger entries
describing the former Sub Admin content workspace remain historical evidence
and are superseded only as to current staff UI availability.

Fresh evidence: `pnpm lint`, `pnpm typecheck`, and all 81 web test files / 515
tests pass. Browser verification covered Admin and Sub Admin at desktop and 390
x 844, including the banner, offer, referral-rule, property-submission, and new
property workspaces; it confirmed Admin read-only fields, the new form-section
hierarchy, both-role content-route 404s, and no submitted mutation. Root/body
overflow is clipped horizontally, and wide nested tables preserve scrolling
while reporting hidden horizontal scrollbar chrome. The normal Docker web
service was restored healthy. The requested `design-review` skill was not
installed, so the responsive review used the repository design primitives
directly and found no remaining change-owned issue. No API contract, migration,
auth, RLS, approval, payout, media, or public-rendering behavior changed.

**In progress - Admin/Sub Admin dashboard overhaul Phase 8: Analytics,
Broadcast, and immutable Audit log** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): all three views now use the
full-width dashboard shell. Analytics replaces its one-off stat tiles with
shared `MetricGrid`/`MetricCard` and composes report dates, line, presets,
weekly/monthly grouping, and multi-Agent selection through the shared filter
container. The generic sortable `ReportTable`, server-side pagination, CSV and
Excel export, Agent team summaries, and `useReport` request-id race guard are
unchanged. No chart was added, so the plan's conditional `dataviz` skill did
not apply.

Broadcast is now a shared dashboard panel without weakening its irreversible
action boundary. Send stays disabled until Preview audience succeeds; changing
audience or business line invalidates that preview; field and same-origin link
validation still runs; and `window.confirm` still names the exact recipient
count and says the action cannot be undone. Browser verification resolved 612
matching Clients, opened the exact-count confirmation, dismissed it, and
confirmed from network history that only the preview endpoint ran—no broadcast
was sent.

Audit log moves from a bespoke card feed onto shared `FilterBar`, `DataTable`,
loading/empty/error states, and pagination. Rows remain keyboard/click
operable and open the existing structured-detail dialog, including nested JSON.
The generated-contract-backed `ACTION_META` map remains exhaustive, retaining
the compile-time failure when a backend action is added without a label/icon.
Actor automation versus deleted-account wording, role labels, record ids,
business line, and timestamps remain visible. The form-surface registry now
correctly classifies the shared filter rather than the Audit wrapper.

Fresh evidence: `pnpm lint`, `pnpm typecheck`, and all 79 web test files / 505
tests pass. Playwright covered Analytics, Broadcast, and Audit log at 1440 px
and 390 x 844; the document and body matched each viewport, mobile Audit's wide
table retained non-zero `scrollLeft` with hidden scrollbar chrome, an Audit
detail payload rendered, and Broadcast Send was disabled before preview. The
only console error was the repository's pre-existing missing favicon; no
changed-route request or runtime error occurred. No API contract, migration,
auth, RLS, report query/export, audit immutability, or notification-delivery
behavior changed.

**In progress - Admin/Sub Admin dashboard overhaul Phase 7: finance ledgers,
payout controls, and referral rules** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): the Payouts, Agent commissions,
Processing-fee cashback, Referral payouts, and Referral bonus rules surfaces
now use the full-width dashboard shell and the shared filter bar, data table,
status badge, loading/empty states, and pagination. Search, status,
business-line, date, and applicable payout-type filters are available without
discarding cancellation reasons, referral ineligibility reasons, checker
identity, or rejection context. The Phase 6 global treatment hides their
nested horizontal scrollbar chrome without making wide finance tables expand
the document.

Commission and cashback were near-line-for-line copies. Their eligible and
ledger tabs now share `MoneyLedgerView`, while the commission, cashback, and
referral destination dialogs are thin domain wrappers over one
`MoneyPayoutDialog`. Domain payload builders, API methods, entry dialogs,
cancellation flows, and server validation remain separate. A pure
`getMoneyPayoutRequestState` helper and three regression cases lock the exact
tri-state rule behind the prior double-click defect: only an unlinked payable
row offers Pay; a payable row with a payout id says Payout raised; terminal
rows stay settled. The main Payouts table still permits Admin review, reports
when the viewer is the maker, and renders Approve only when
`viewer_can_approve`; manual cheque issue, clearance, failure, and reversal are
unchanged.

Referral rules retains the role boundary: Admin sees the configuration and
payout history read-only, while Sub Admin can create and activate/deactivate
rules. The authoring form remains in a full-screen workspace and retains the
dirty-close confirmation. No API contract, migration, auth, RLS, ledger,
payout, settlement, or business-line behavior changed.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 79 web test files /
505 tests pass, including the new payout-state tests and the exhaustive form
surface registry. Playwright checked all five Admin routes at 1440 px and 390 x
844, opened a maker-checker review dialog without mutating it, and checked the
Sub Admin referral-rule authoring workspace at 390 x 844. On every route,
document and body widths matched the viewport; all horizontal utility
scrollers reported hidden bars, and mobile wide-table scrollers retained
programmatic scroll. The only browser errors were the pre-existing missing favicon and the expected refresh
401 created while deliberately clearing the Admin session before the Sub
Admin login; no changed-route request or runtime error occurred.

**In progress - Admin/Sub Admin dashboard overhaul Phase 6: financial-product
catalogue and provider configuration** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): Financial products is now a
filterable, sortable, paginated table rather than a stack of edit cards. Each
row opens one full-screen product workspace with separate Details, Application
form, and Providers tabs. Form edits keep the existing versioned schema
contract. The Details tab carries the editable name/active/visibility/feature/
order controls; the read-only public summary, description, highlights,
eligibility, documents, and FAQs were removed from the workspace, so the
frozen-copy boundary is now expressed by their absence rather than by a
read-only rendering. The catalogue table carries explicit Edit and
Activate/Deactivate row actions; there is still no hard delete, because
historical applications keep the exact form version they were submitted
against.
The top-level surface now has only Product catalogue and Providers & logos;
provider availability and public offers live together inside the selected
product instead of competing as global tabs.

The provider workspace keeps operational assignment and public publication as
separate controls and derives one explicit presentation state: Live on landing
page, Draft offer, Operational only, or Unavailable. Live requires an existing
published offer, a verification date, an active/public product, and an active
provider. Missing availability still defaults to operationally available for
staff, but can never infer public display. A shared pure state helper now powers
both the provider table and catalogue live-count column, with tests that turn
off every publication gate independently. Provider creation/editing and the
raster-only logo/provenance workflow remain intact on the redesigned provider
library table. No API contract, migration, auth, RLS, or public-copy mutation
surface changed.

Per the direct follow-up to remove horizontal scrollbar chrome everywhere,
`globals.css` now suppresses visible horizontal bars for every
`overflow-x-auto`/`overflow-x-scroll` surface while retaining touch, trackpad,
keyboard, and programmatic scrolling. Root overflow is clipped horizontally so
a wide nested table cannot create a document-level bar. Mixed-axis scrollers
retain their vertical bar. Browser evidence at 390 px confirms document and
body widths equal the viewport, the table still accepts `scrollLeft`, and its
horizontal scrollbar is hidden.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 78 web test files /
502 tests pass, including 8 catalogue-state tests and the provider-draft
validation suite. Desktop and 390 x 844 browser passes covered the catalogue,
workspace tabs, provider picker/editor, frozen public copy, independent save
actions, and scrollbar behavior. The requested `apple-design` and
`design-review` skills were not installed in this session, so the responsive
review was performed manually against the repository design primitives and
found no remaining change-owned issue.

**Implemented on branch - Admin/Sub Admin dashboard overhaul Phase 5: secure staff
first-login invite links** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): provisioning retains its existing
one-time temporary-password fallback but now gives Admin the safer primary
handoff: create a seven-day first-login link, Copy link, Share (with clipboard
fallback), and Revoke. Reissuing revokes the outstanding link. The anonymous
`/staff-invite/[token]` page displays only first name and role, reuses the
shared password form and policy, then activates the identity and burns the link
in one transaction; used, revoked, expired, malformed, and unknown tokens all
produce the same public invalid state.

The new `staff_invite_links` table contains no raw token or PII: only a SHA-256
token hash, identity/profile/issuer foreign keys, expiry, and lifecycle
timestamps. Its partial unique index permits one live link per invitee;
Admin-only RLS plus column-scoped `UPDATE (used_at, revoked_at)` prevents a row
from being repointed. Public validation and consumption run on the internal
service session but rederive active-profile and `pending_password_reset`
eligibility from the database, with `SELECT ... FOR UPDATE` serialising
consumption. Preview and accept use separate IP rate-limit counters, and audit
events contain link/profile ids but never the raw token, mobile, email, or
password. An Admin-issued invite is refused once the owner has chosen a
password, so the feature cannot become an account-reset primitive.

Fresh evidence: `pnpm lint`, `pnpm typecheck`, and all 499 web unit tests pass;
API `ruff check` and `ruff format --check` pass. The branch migration was
applied to an isolated `app_test` database and all 8 focused integration tests
pass, covering successful set-password/login, single use, replacement,
revoke/expiry, staff/password-reset eligibility, password-policy rejection
without burning the link, Admin-only issue/revoke, and indistinguishable invalid
tokens. The requested `security-review` skill was not available in this
session; a manual review of token persistence, anonymous exposure, RLS/grants,
rate limiting, audit data, locking, and eligibility rechecks found one UX
acceptance gap (no reusable Share action after creation), fixed it, and found no
remaining change-owned security issue. Final private-window browser verification
remains part of the end-of-track interactive pass.

**Done - Real-estate browse-card redesign** on
`claude/20260825-211218-remove-browse-by-type-section-in-explore` ([PR
#236](https://github.com/brollysolutions/client1/pull/236)): the
user-approved compact card now uses a 16:9 media band, available-only comparison
facts, price, compact bookmark/compare controls, a verified-only RERA corner,
and View details as its sole primary action. Failed approved media falls back to
local subtype artwork. Enquiry, site-visit booking, media, full specifications,
and the RERA number remain on the existing details page. Playwright verified the
desktop/mobile composition and navigation; 72 Vitest files / 454 tests, lint,
and typecheck pass. The build completed compilation, type validation, and 93/93
page generation before the documented Windows standalone-symlink `EPERM`.

**Done - Agent dashboard UI overhaul: demo banner removal, dashboard-primitive
migration, copy-link UX, notification-bell dropdown unread filter, +91 phone
default across application forms** on `claude/20260826-agent-dashboard-ui-overhaul`
([PR #235](https://github.com/brollysolutions/client1/pull/235); branched
fresh from `upstream/main` via a sibling worktree, since the prior task
branch had unrelated uncommitted property-card/docs changes the user asked
to leave untouched; direct user-reported UI/bug-fix batch, no requirement or
completion-percentage change): seven changes across the agent dashboard, no
auth/RLS/payout/migration/contract surface touched.

(1) `apps/api/app/scripts/seed_demo.py`: the "Demo Loans workspace" and "Demo
Real Estate workspace" `LIVE`-status seed banners are deleted outright (the
`banner:pending` `PENDING_APPROVAL` row stays — it feeds the Sub Admin
approval-queue UI, not the agent dashboard). `PersonalizedPlacements`
(`apps/web/features/dashboard/personalized-placements.tsx`) already falls
back to real, role-aware, non-synthetic copy (`fallbackBanner()`) when no live
banner exists, so the agent dashboard now shows that fallback instead of the
two demo cards, with no component change needed.

(2) Leads (`agent-leads-view.tsx`), Earnings (`agent-earnings-view.tsx`), and
Introduce-a-lead (`agent-introduce-lead-form.tsx`) — none of which previously
used the shared `dashboard-ui.tsx` layout primitives Transactions/Agent Home
already use — are migrated onto `DashboardPage`/`DashboardHeader`/
`DashboardPanel`/`DashboardFormPage`/`DashboardFormSection`. Leads' table is
re-homed inside a `DashboardPanel`, reusing Transactions' proven table-shell
classes verbatim rather than extracting a new shared `DataTable` component
(only two structurally-different table call sites exist; not enough to
justify a generic abstraction yet). Earnings drops its local `StatTile`
helper (which duplicated `MetricCard`) for a bespoke 3-column grid reusing
`MetricCard` directly — `MetricGrid` itself is a fixed `sm:2/xl:4` layout and
a 3-card row would leave an uneven cell, so Earnings keeps its own
`grid gap-3 sm:grid-cols-3` wrapper around three `MetricCard`s instead,
documented inline. Its empty state now matches the icon-in-circle
convention Leads/Transactions already use, via `DASHBOARD_ICONS.earnings`
instead of a direct `lucide-react` import. Introduce-a-lead moves onto
`DashboardFormPage`/`DashboardFormSection` (the pattern already established
in `features/sub-admin/offer-form.tsx`). Agent Home's and Leads' duplicated
hand-rolled "Introduce a lead" CTA `<Link>` (raw `bg-brand-cta` classes) is
normalized to `Button asChild` wrapping the same `Link`, preserving the exact
brand-cta color via `className` (not the `Button` `cta` variant, which is a
different token/color) so no visual regression.

(3) `agent-lead-detail-view.tsx`'s `copyRegistrationLink` gains a temporary
in-button "Copied" state: a `copied` boolean flips true on a successful
`navigator.clipboard.writeText`, the button's icon/label swap (`Copy`/`Check`
from `lucide-react`, label text) for ~2s via a cleanup-safe `setTimeout` (ref
cleared on unmount), and the label is wrapped in `aria-live="polite"` so
screen readers get the state change even if they miss the toast. The existing
`sonner` toast is kept alongside it, not replaced. The copied URL itself
(`${window.location.origin}/register`, generic, unpersonalized) is unchanged
— no referral/ref-code work was in scope. Both of this view's hand-rolled
`rounded-2xl border ... p-5` cards are wrapped in `DashboardPanel` in the same
pass (the status pill moves into `DashboardPanel`'s `action` slot).

(4) Notification bell dropdown preview: previously `notification-bell.tsx`
rendered `items.slice(0, PREVIEW_LIMIT)` directly, so after "mark all as
read" the preview kept showing the same (now-read) rows — a real, separate
gap from the one the notification redesign entry below already fixed for the
*full* `/dashboard/notifications` page (that page's Unread/All tab). A new
pure helper `selectUnreadPreview(items, limit)` in `lib/notification-state.ts`
filters to `readAt === null` *before* slicing (not after — a slice-then-filter
would under-fill the preview if a read row occupied one of the first `limit`
slots; a dedicated test locks this down). `notification-bell.tsx` now renders
`selectUnreadPreview(items, PREVIEW_LIMIT)`; since every previewed row is
unread by construction, the per-row `!notification.readAt` conditionals
(unread dot, `bg-muted/40` highlight) simplify to unconditional. A new "You
are all caught up" empty state (reusing the header subtitle's exact existing
copy) is distinct from the true "No notifications yet" state. The shared
`NotificationSnapshot`/`markAllNotificationsReadInSnapshot` mutation model in
`notifications-provider.tsx`/`notification-state.ts` is untouched — it still
flips `readAt` in place rather than removing items, since the full history
page depends on that. `NotificationBell`/`NotificationsProvider` are each
mounted exactly once in `app-shell.tsx`, so this is a single global fix
already applied to every page, per direct user confirmation that only the
dropdown preview (not the full history page) needed to empty out.

(5)-(7) Every remaining user/agent-facing form missing the shared `+91`
`MobileInput` UI (`components/auth/mobile-input.tsx`, already used by
login/register/change-mobile/contact-form/agent-application-form) is
converted: the public "Get a callback" dialog (`lead-dialog.tsx`), the
real-estate Enquire/Book-a-site-visit dialog (`property-action-dialog.tsx`),
the agent "Introduce a lead" form, and the dynamic loan-application `phone`
field type (`financial-product-form.tsx`). The first two already had correct
bare-digits state and `isValidMobile`/`normalizeMobile`/`toE164` usage under
the hood — only the input UI needed swapping. `agent-introduce-lead-form.tsx`
previously kept full E.164 state validated by a local
`MOBILE_PATTERN = /^\+[1-9]\d{6,14}$/` with no digit-normalization at all
(a second, independent paste-with-spaces exposure beyond the one below); it
now holds bare digits and converts with `toE164()` at submit, matching every
other converted form's pattern, since the backend `AgentLeadCreate.mobile`
schema genuinely requires E.164. `financial-product-form.tsx`'s dynamic phone
field is where the actual reported bug lived: it was validated with a raw
regex (`/^[6-9][0-9]{9}$/`) against the *unnormalized* string and capped input
at `maxLength={10}` **characters**, not digits — so pasting `"98765 43210"`
(with a space) truncated to 10 chars including the space and then failed the
anchored regex, a genuine false-negative. `validateProductAnswers` now calls
`isValidMobile()` (which normalizes first), and the field gets its own
`MobileInput`-backed branch ahead of the generic `<Input>` catch-all (which
no longer handles `"phone"` in its `type`/`inputMode`/`maxLength` ternaries).
No `toE164()` conversion was added here — this field is a generic
`answers: Record<string, string>` blob forwarded as-is, not a dedicated
contract field, so bare digits remain correct. Admin-only ops forms
(`user-provisioning-view.tsx`, `vehicle-arrangements-view.tsx`) are
explicitly out of scope per direct user decision — they're internal
free-form E.164 entry tools, not self-service application forms.

New/extended tests: `apps/web/lib/phone.test.ts` (new — `lib/phone.ts` had no
dedicated test file before this change) covers `normalizeMobile`/
`isValidMobile`/`toE164`/`formatMobile` against space-containing and
`+91`-prefixed pasted inputs, the actual crux of the reported bug.
`financial-product-form.test.ts` gains a `productWithPhone` fixture (kept
separate from the existing `product` fixture to avoid coupling unrelated
assertions) and two new cases: a pasted-with-spaces phone value validates,
and a too-short one still correctly errors after normalization.
`notification-state.test.ts` gains a `selectUnreadPreview` describe block:
filters read items, returns `[]` once everything is read, and — the
regression case that actually matters — caps at `limit` *after* filtering
with 6 unread + 1 read item ahead of them, not before.

Fresh evidence: `pnpm lint` (0 errors, 0 warnings — one interim `MetricGrid`
unused-import warning surfaced and was fixed before the final run), `pnpm
typecheck` (clean), and `pnpm test` (72 files, 468 tests, all passing,
including the three new/extended files above) all pass. `pnpm build`
generated all 93 pages successfully, then hit the same pre-existing
Windows-host `output: "standalone"` symlink `EPERM` failure recorded
repeatedly elsewhere in this document (reproduced identically, confirmed
unrelated to this change — the failure is in the post-generation
"Collecting build traces" copy step, after every page had already compiled
and generated). Live interactive browser verification was not performed in
this session (no running dev container); the `apple-design` skill's targeted
review pass and a Playwright/manual click-through of the six changed agent
surfaces plus the bell dropdown's empty/all-caught-up states is the
recommended residual verification step before merge. `apps/api`'s pytest
suite was not re-run for the seed-only change — no test asserts on
`seed_demo.py`'s banner rows directly (confirmed: no reference to the two
removed banner ids exists outside that file), so this is a documentation-only
confirmation rather than a gap. Security and maintainer review were not
separately requested for this direct user-reported UI/bug-fix batch; no API,
contract, migration, or RLS surface changed.

**Apple-design skill review pass** (per direct user request to apply it
across the touched agent dashboard surfaces): reviewed
`agent-home.tsx`/`agent-leads-view.tsx`/`agent-lead-detail-view.tsx`/
`agent-earnings-view.tsx`/`agent-introduce-lead-form.tsx`/`notification-bell.tsx`
against the accessibility, layout, feedback, and entering-data guideline
references. Found and fixed three concrete issues: (1)
`agent-introduce-lead-form.tsx`'s Mobile field had no visual required-field
indicator and no inline per-field error state — unlike its sibling forms
converted in this same PR (`lead-dialog.tsx`/`property-action-dialog.tsx`),
which already show `aria-invalid`/`aria-describedby`-wired inline errors —
now added (asterisk + `sr-only` "(required)" label, a `mobileError` state
wired to `aria-invalid`/`aria-describedby`, cleared on next keystroke). (2)
The notification bell header's "Mark all as read" icon button was `h-8 w-8`
(32px) while the adjacent bell-icon badge span is `h-9 w-9` (36px) — a
same-row sizing inconsistency, also below the desktop-comfortable target
size next to a larger neighbor; both are now `h-9 w-9`. (3) The
copy-registration-link button's "Copy registration link" → "Copied" label
swap had no fixed width, causing a visible layout shift as the button
shrank; added `min-w-[13rem] justify-center` to hold its footprint steady.
Other findings were judged pre-existing, consistent-with-the-rest-of-the-app
patterns not worth a one-off deviation in this PR: status pills across
Leads/Earnings/Transactions convey state by color+text only (no icon/shape
differentiator), matching the badge convention already established and
reviewed elsewhere in the app; the unread dot in the bell dropdown is now
technically redundant (every previewed row is unread by construction) but
harmless and left as reinforcing, not misleading, feedback. Fresh evidence
after these three fixes: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (72
files, 468 tests) all pass unchanged.

**Done - Telecaller leads table and lead detail redesign: `DashboardPanel`
migration, advanced filters, sortable columns, call-history timeline** on
`claude/20260826-155030-switch-to-main-and-pull-changes`
([PR #237](https://github.com/brollysolutions/client1/pull/237); direct user-reported UI
overhaul request — "make it clean and state of the art, add animations, add
advanced filters" for the leads table, "change the entire UI" for the lead
form — no requirement or completion-percentage change): the telecaller leads
table and lead detail page were the two screens the Agent Dashboard Overhaul
(PR #235) deliberately left on the pre-migration hand-rolled layout; this
closes that gap and adds real filtering/sorting on top.

(1) `telecaller-leads-view.tsx` migrates onto `DashboardPage`/
`DashboardHeader`/`DashboardPanel` (the same primitives `agent-leads-view.tsx`
uses) and gains an always-visible filter bar (search by name/mobile, status,
follow-up date-from/to — same `Input`/`Select` grid convention as
`features/admin/assigned-leads-view.tsx`) plus sortable column headers
(Lead/Status/Last disposition/Next follow-up) via new pure
`filterTelecallerLeads`/`sortTelecallerLeads` helpers in
`telecaller-lead-filters.ts` (unit-tested, mirrors
`features/admin/operational-records-filter.ts`'s shape). Default sort is
soonest-follow-up-first with never-called leads sinking to the bottom
regardless of direction (confirmed with the user as the desired default over
leaving the API's implicit order). No `MetricGrid` was added to this page —
`telecaller-home.tsx` already shows the identical assigned/working/converted/
follow-ups-due counts and links here, so a second copy would be pure
duplication. No business-line filter `Select` either: `useLine()`'s
`activeLine` already scopes `GET /api/v1/telecaller/leads` server-side via the
`X-Business-Line` header/RLS for dual-line telecallers, so every row already
shares one line — a redundant in-page filter would be a no-op. Fixed a real
latent bug while touching this: `use-telecaller-leads.ts` didn't refetch when
a dual-line telecaller flipped their active line via the global switcher
while sitting on this page (unlike `telecaller-home.tsx`, which already
re-fetches on `activeLine` change) — now it does. Motion is one restrained
`animate-in fade-in-0 duration-200 motion-reduce:animate-none` on the table
wrapper plus the existing row hover transition; no per-row stagger, since
rows reorder on every filter keystroke and a stagger would re-fire
disruptively.

(2) `telecaller-lead-detail-view.tsx` is rebuilt on `DashboardPage`/
`DashboardBackLink`/`DashboardPanel`/`DashboardFormSection` — one step
further than its sibling `agent-lead-detail-view.tsx`, which still wraps its
`DashboardPanel`s in a raw `max-w-3xl` div with no back-link; this file adds
`DashboardBackLink` since the primitive already exists for exactly this. Two
real bugs fixed in the same pass: the phone number was shown raw
(`{lead.mobile}`) with a hand-rolled `toWaHref()` that only worked because
`lead.mobile` happens to already be bare-digit — now uses `formatMobile()`/
`toE164()` from `lib/phone.ts`, matching `agent-lead-detail-view.tsx`'s
already-correct usage, and the WhatsApp helper moved into `lib/phone.ts`
itself as a shared `toWaHref()` built on `normalizeMobile()`. The "Log a
call" form rendered `follow_up_at` on two different DOM nodes
(`follow_up_at`/`follow_up_at_connected`) depending on the disposition
branch, both bound to the same state — only one was ever mounted, but the
duplication was fragile; now renders once, unconditionally. Call history is
now a CSS-only vertical timeline (`border-l` line + disposition-colored dot
per activity) replacing the flat bordered-card list.
`telecaller-loan-apps-section.tsx`/`telecaller-property-deals-section.tsx`/
`telecaller-tasks-section.tsx` get an outer-wrapper-only swap onto
`DashboardPanel` (no functional change — reviewed, no bugs found worth
bundling in). Shared status/disposition maps that were duplicated verbatim
between the table and detail view are extracted to `telecaller-lead-status.ts`.

New/extended tests: `telecaller-lead-filters.test.ts` (new) covers
search/status/date-range filtering and the follow-up sort's null-handling and
direction behavior. `phone.test.ts` gains `toWaHref` cases (bare and
`+91`-prefixed/spaced input). `isInDateRange` moved from
`features/admin/admin-list-tools.tsx` to a new shared `lib/date-range.ts`
(re-exported from its old location so all existing admin call sites are
unaffected) rather than duplicating the same logic a second time for the
telecaller filter file.

Fresh evidence: `npm run typecheck` (clean), `npm run lint` (clean — caught
and fixed an `aria-sort`-on-`<button>` placement issue, moved to the `<th>`
per ARIA semantics), and `npm run test` (73 files, 477 tests, all passing,
including the two new/extended files above). `npm run build` compiled,
typechecked, and generated all 93 pages successfully, then hit the same
pre-existing Windows-host `output: "standalone"` symlink `EPERM` failure
recorded repeatedly elsewhere in this document (reproduced identically,
confirmed unrelated — the failure is in the post-generation trace-copy step,
after every page had already compiled). Live interactive browser
verification was not possible in this sandbox: Playwright has no network
access at all here (confirmed against `example.com`, not just localhost) — a
standalone dev server was started in this worktree against the already-
running API container as a fallback, and the dev-only idempotent
`seed_demo.py` was re-run once to refresh stale demo credentials while
attempting this, but the browser tool itself could not reach any URL.

**Apple-design skill review pass** (per direct user request to verify with
the skill at the end): reviewed `telecaller-leads-view.tsx`/
`telecaller-lead-detail-view.tsx`/`telecaller-lead-status.ts`/
`telecaller-lead-filters.ts`/the three sub-sections against the
accessibility, color, layout, typography, motion, and entering-data
guideline references, computing contrast ratios from `globals.css`'s actual
token values since no live render was available. Found and fixed three
concrete issues: (1) the sort-header's inactive-state icon used
`text-text-secondary/50` (~2.24:1 against the card background, below the
3:1 non-text-contrast minimum) — bumped to `/70` (~3.3:1). (2) The
sort-header `<button>` had no padding, giving it a ~16px-tall click target
well under the 20pt desktop-minimum control size — the button now fills the
full `<th>` cell (`w-full px-5 py-3`), also making the header click target
consistent with normal sortable-table UX. (3) The lead detail page had no
page-level `<h1>` at all (every `DashboardPanel` title renders as `<h2>`,
and this page — unlike the table — doesn't use `DashboardHeader`), a real
screen-reader heading-navigation gap; added a visually-hidden
`<h1>{lead.name}</h1>`. Other findings were judged systemic/pre-existing,
shared with already-shipped agent screens, and out of this task's scope to
fix unilaterally: `text-warning`/`text-success` on their `/10` tint pill
backgrounds and `text-brand-cta` on white all sit under the 4.5:1
text-contrast minimum (~3.3-4.1:1), but this is inherited design-system
coloring used identically across Leads/Earnings/status pills app-wide — a
candidate for a dedicated design-system-wide contrast pass, not a one-off
deviation here. Security and maintainer review were not separately
requested for this direct user-reported UI redesign; no auth, RLS, payout,
migration, or contract surface changed.

**Done - Clickable-row affordance and Employee task screens brought onto
`DashboardPanel`** on `claude/20260826-155030-switch-to-main-and-pull-changes`
([PR #238](https://github.com/brollysolutions/client1/pull/238); direct
user-reported follow-up to PR #237 — "there is no way a telecaller can know
to click on leads" plus "even same for employees"; no requirement or
completion-percentage change): PR #237 shipped the telecaller leads
table/detail redesign but left rows with only a subtle `hover:bg-muted/50`
tint and a `cursor-pointer` as the sole clickability signal — genuinely too
weak, confirmed by re-inspecting the live app via Playwright MCP (which
regained sandbox network access mid-session, so this pass could
browser-verify where PR #237 could not). Added a trailing chevron
(`ChevronRight`) to every row that slides right on hover
(`group-hover:translate-x-0.5`) and tints `text-brand-cta`, reusing the exact
micro-interaction already established by `DashboardQuickAction` in
`dashboard-ui.tsx` — not a new pattern. Applied to both
`telecaller-leads-view.tsx` and, per the "even same for employees" follow-up,
`employee-tasks-view.tsx` (previously untouched by PR #237, still on the
pre-migration hand-rolled `max-w-5xl` layout). `employee-tasks-view.tsx` and
`employee-task-detail-view.tsx` are migrated onto `DashboardPage`/
`DashboardHeader`/`DashboardBackLink`/`DashboardPanel`, mirroring the
telecaller pattern: a visually-hidden page `<h1>`, the same raw-phone-display
bug fixed (`formatMobile`/`toE164` from `lib/phone.ts`, replacing
`{task.lead_mobile}`/`tel:${task.lead_mobile}`), and the task-type/status/
outcome badges moved into the header panel's `action` slot. The two
sub-panels `employee-task-document-panel.tsx` and
`employee-task-feedback-panel.tsx` get the same outer-wrapper-only
`DashboardPanel` swap already applied to telecaller's three sub-sections in
PR #237 (no functional change); the feedback panel's header — title +
description + upload/photo buttons — maps directly onto `DashboardPanel`'s
`title`/`description`/`action` props. All functional logic (task status
transitions, `ALLOWED_TRANSITIONS`, contact-share-link creation, document
upload/delete) is untouched. A live Playwright pass over the redesigned
telecaller lead-detail page (login as the seeded demo Telecaller, "Charan
Client" lead) found no actual rendering defect — computed styles, a cropped
element screenshot, and checks at 1440px/390px widths all matched the
intended design; an earlier read of a heavily-downscaled full-page screenshot
had been misleading (a nested `bg-muted/25` box briefly looked dark in the
compressed thumbnail but rendered correctly at native resolution, confirmed
via `getComputedStyle`), noted here so a future pass doesn't re-chase the
same non-issue (that live pass was against the code already merged in PR
#237, checked out in the primary repo's running container — not this
session's own worktree). Fresh evidence: `npm run typecheck` (clean), `npm
run lint` (clean), `npm run test` (73 files, 477 tests, unchanged — no new
test surface, this pass is UI-structure/affordance only) all pass. The
chevron/hover affordance and the Employee screen migration themselves were
**not** live-verified in a browser this pass: this worktree's running
`client1-web-1` container bind-mounts the primary checkout
(`D:\dhanadhara\client1\apps\web`), not this worktree, so edits made here
only become visible in that container after this branch merges to `main` and
someone pulls + restarts it there — confirmed by `docker exec client1-web-1
grep ChevronRight ...` returning no match immediately after writing this
change. Verified instead via `getComputedStyle`-level review against the
already-live PR #237 code for the underlying patterns being reused
(`DashboardPanel`, the `DashboardQuickAction` hover-chevron micro-interaction
copied verbatim) plus typecheck/lint/tests. Live browser verification of
this specific change is the recommended follow-up once merged and pulled.
No auth, RLS, payout, migration, or contract surface changed; scope is
`apps/web` only.

**Done - Chevron affordance live-confirmed; Call/WhatsApp actions converted
to icon-only buttons** on `claude/20260826-155030-switch-to-main-and-pull-changes`
([PR #239](https://github.com/brollysolutions/client1/pull/239); direct
user-reported follow-up — "the UI didn't change for the leads, still same"
turned out to be the user's browser tab holding a stale bundle from before
the PR #238 merge/restart (confirmed live via a fresh Playwright navigation
against the running local stack immediately after their report: the chevron
column and per-row `>` were present in the DOM and screenshot, so no code
change was needed there — a hard refresh was the fix); then "Remove call
from web, let it stay on phone, add whatsapp icon and phone icon"; no
requirement or completion-percentage change): `telecaller-lead-detail-view.tsx`'s
Call/WhatsApp actions were full text-labeled `Button`s
(`variant="outline" size="sm"`, icon + "Call"/"WhatsApp" label) — a `tel:`
link only does anything on a device that can actually dial, so presenting it
as a primary labeled web action was the wrong affordance. Both are now
icon-only (`size="icon"`, the same `h-9 w-9` variant already used in eight
other files across the app — `notification-bell.tsx` among them — so this
isn't a new pattern), each with `aria-label`/`title` since there's no longer
visible text for screen readers or a mouse-hover hint. Applied the same
icon-only treatment to `employee-task-detail-view.tsx`'s lone Call button for
consistency (no WhatsApp exists on that screen, so no icon was added there —
out of scope, not requested). Fresh evidence: `npm run typecheck` (clean),
`npm run lint` (clean); `npm run test` unaffected (no logic changed, pure
button markup). Not live-browser-verified this pass, for the same structural
reason as the previous entry — this worktree's running container doesn't yet
have this source change; the `size="icon"` variant being reused verbatim
across eight already-live files is the basis for confidence here. No auth,
RLS, payout, migration, or contract surface changed; scope is `apps/web`
only.

**Done - Telecaller lead-detail header given a hero treatment: avatar,
status-accent border, entrance animation** on
`claude/20260826-155030-switch-to-main-and-pull-changes`
([PR #239](https://github.com/brollysolutions/client1/pull/239); direct user-reported
follow-up — "I was talking UI changes for the lead detail page", clarifying
that the "still same"/"looks broken" reports from a few turns back were about
this page specifically, not the leads table (which PR #238's chevron already
addressed and was confirmed live); no requirement or completion-percentage
change): the structural `DashboardPanel` migration in PR #237 was correct and
matched the design system, but read as too incremental against the original
"change the Entire UI" ask — this pass adds genuine visual distinctiveness
rather than more structure. The header card is no longer a `<DashboardPanel>`
call: it's hand-composed with DashboardPanel's exact classes copied verbatim
(so it stays pixel-consistent with every other panel on the page) because
DashboardPanel's `title` prop is a plain string everywhere else in the app,
and this is the one place that needed more than text there — a `UserAvatar`
(`components/user-avatar.tsx`, the same deterministic letter-tile already
used for the staff sidebar identity, size `lg`) now sits beside the lead's
name. The header card also gains a `border-l-4` status-accent border (new
`statusAccentBorderClass()` in `telecaller-lead-status.ts`: warning/success/
brand-cta/border, mirroring `STATUS_STYLE`'s existing color vocabulary) and,
along with the "Log a call" and "Call history" panels, a restrained
`animate-in fade-in-0 duration-200 motion-reduce:animate-none` entrance
(the same pattern already proven live on the leads table in PR #237/#238).
No functional change — call logging, status transitions, and the business-
line sub-sections are untouched. Fresh evidence: `npm run typecheck`
(clean), `npm run lint` (clean), `npm run test` (73 files, 477 tests,
unchanged) all pass. Not live-browser-verified this pass, for the same
structural reason as the prior two entries — this worktree's running
container doesn't yet have this source change; confidence rests on
`UserAvatar` being an already-proven, already-live component and
`border-l-4`-over-`border` being a standard, widely-documented Tailwind
compositing pattern. No auth, RLS, payout, migration, or contract surface
changed; scope is `apps/web` only.

**Done - Telecaller lead-detail page rebuilt as a two-column layout, dropping
the `max-w-3xl` single-column cap** on
`claude/20260826-155030-switch-to-main-and-pull-changes`
([PR #240](https://github.com/brollysolutions/client1/pull/240); direct user-reported
follow-up after live-verifying the previous hero-treatment entry — "Still
same its not full width"; no requirement or completion-percentage change):
the previous entry's avatar/accent/animation polish landed inside a page
still capped at `max-w-3xl`, so at desktop width most of the page was empty
gray background — a real, valid complaint distinct from "add more visual
flourish." Rather than just widen that single column edge-to-edge (which
would have stretched the "Log a call" form fields uncomfortably wide),
the page now splits into `grid items-start gap-4
xl:grid-cols-[22rem_minmax(0,1fr)]` at the `xl` breakpoint — the exact
grid-template-columns value `DashboardFormPage` already uses for its own
main+aside layout, reused rather than invented. The 22rem sidebar holds the
lead-identity hero card (avatar, contact actions, status toggle); the
flexible main column holds "Log a call" and "Call history" stacked. Below
that grid, the business-line section (`TelecallerLoanAppsSection`/
`TelecallerPropertyDealsSection`) and `TelecallerTasksSection` stay full
width, unchanged — those have their own internal `sm:grid-cols-2`/
`sm:grid-cols-4` layouts that need the full page width to breathe, not a
narrow sidebar. `DashboardPage`'s loading and error branches, previously
their own hand-rolled `max-w-3xl` divs, are now plain `<DashboardPage>` calls
too, so there's no width jump when the real content replaces the skeleton.
Below `xl`, the grid collapses to the original single-column stack (sidebar
first, then Log a call / Call history) since Tailwind's `xl:` prefix only
takes effect at that breakpoint. Fresh evidence: `npm run typecheck`
(clean), `npm run lint` (clean), `npm run test` (73 files, 477 tests,
unchanged) all pass. Not live-browser-verified this pass — same structural
limitation as the three entries before it (this worktree's running container
still doesn't have this specific source change); confidence rests on the
`xl:grid-cols-[22rem_minmax(0,1fr)]` value being copied verbatim from an
already-live layout rather than invented fresh. No auth, RLS, payout,
migration, or contract surface changed; scope is `apps/web` only.

**Done - Real-estate Client dashboard property presentation** on
`claude/20260825-211218-remove-browse-by-type-section-in-explore` (PR #233
update; direct user-reported UI change, no requirement or
completion-percentage change): nine generated local property-subtype artwork
assets now cover every generated-contract subtype. A typed display resolver
keeps approved uploaded imagery first, falls back to subtype art, then uses a
category representative for legacy no-subtype rows; fallback art stays outside
managed media and photo counts. Home’s Browse cards reuse the same visual
family. Explore now suppresses zero-listing category rows; Home preserves
category discovery. Dashboard full/mini cards use a consistent media/content/
footer template, and an accessible folded corner appears only for the existing
server-proven `verified` RERA status, while the registration number remains in
the card content. `pnpm lint`, `pnpm typecheck`, focused property regressions,
and the full `pnpm test` suite pass. `pnpm build` compiled, typechecked, and
generated all 93 pages before the known Windows standalone-symlink `EPERM`
tail; its host static fetches also cannot resolve Docker-only `api`. Focused
Playwright was attempted twice after restarting the local web container, but
local login/API connectivity failed before either run reached the changed
dashboard surfaces. Design, security, and maintainer diff review found no
actionable issue. API, contract, RLS, data, upload authority, and migrations
are unchanged.

**Done - Notification dropdown and page redesign: click-to-open, neutral
icons, unread/type/date/search filters, pagination
([PR TBD](https://github.com/brollysolutions/client1/pulls), on
`claude/20260824-123331-lets-design-notification-panel-and-dropdow`; direct
user-reported UI change, no requirement or completion-percentage change):**
the notification bell dropdown and `/dashboard/notifications` page had four
reported problems, fixed across four files with no backend/API/contract
change. (1) The dropdown was hover-triggered with a custom 180ms close-timer
bridging the `PopoverTrigger` button and `PopoverContent` (a `sideOffset={10}`
gap between them had no hover handler, so a fast mouse movement through that
dead zone re-armed the open timer and the dropdown appeared stuck open).
`notification-bell.tsx` drops `closeTimer`/`showPreview`/`scheduleClose` and
every `onMouseEnter`/`onMouseLeave`/`onFocus` handler entirely; the
already-correct `Popover open={open} onOpenChange={...}` wiring (which already
calls `loadPreview()` on every transition to open) is all that remains, so
Radix's own built-in outside-click/Escape dismissal — never modified — now
governs closing with no custom logic in front of it. (2) Every blue
`brand-cta`/`loans-accent` token (`bg-brand-cta-tint`, `text-brand-cta`,
`bg-loans-soft`, `text-loans-accent`) is replaced with neutral `bg-muted`
circular icon badges and plain `text-text-primary` (near-black) icons/dots,
in both the dropdown and the page's notification rows, per the app's own
`globals.css` ADR-0007 comment that dashboards should stay neutral/navy, not
CTA blue. (3) A compact "Mark all as read" icon button (`CheckCheck`,
`aria-label="Mark all as read"`) was added to the dropdown header itself —
previously only the full page had this control. (4) The page's redundant
stats block ("All updates / Unread / Action links / Read" `MetricGrid`) and
its supporting `listedUnreadCount`/`linkedCount`/`DASHBOARD_ICONS` dead code
are deleted. In its place, a new filter toolbar (Unread/All `Tabs`, a
notification-type `Select` fed by a new `NOTIFICATION_TYPE_LABEL` map added
to `notification-presenter.ts`, a `created_at` date range, and a title/body
search `Input`) filters client-side over the existing ≤100-row capped feed —
reusing `isInDateRange`/`AdminPagination`/`ADMIN_PAGE_SIZE` from
`features/admin/admin-list-tools.tsx` unmodified, per direct user decision to
keep this client-side rather than add backend query-param support (the API's
`GET /api/v1/notifications` has none today, only a hardcoded 100-row cap).
Switching the new Unread tab makes read items disappear from view, which is
what actually resolves the "mark all as read still shows notifications"
report — the mutation itself (`markAllNotificationsReadInSnapshot` in
`lib/notification-state.ts`, optimistic + shared across dropdown and page via
`NotificationsProvider`) was already correct; the gap was purely the absence
of a way to hide already-read items. `e2e/dashboard-navigation.spec.ts`'s one
assertion touching this UI (`.hover()` on the bell button) is updated to
`.click()` to match the new interaction model.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 419 web unit tests
across 66 files pass unchanged (no unit test covers `notification-bell.tsx`
or the notifications page directly; `lib/notification-state.test.ts`, which
covers the untouched mutation helpers, stays green). `pnpm build` compiled,
typechecked, and generated all 93 pages before the same pre-existing
Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this
document. Live interactive browser verification was **not** performed in
this session: the app requires OTP-based registration with no static dev
login credentials available, and standing up a fresh account/session for a
manual click-through was judged out of proportion to this change; the
`client1-web-1` dev container was restarted (to clear stale JSX per this
repo's known caching behavior) but not driven through a browser. This is the
one residual verification gap — a manual or Playwright pass against a logged-in
session confirming the click-to-open/outside-click/Escape behavior and the
neutral color redesign is recommended before merge. `pnpm test:e2e` was not
run this session. Security, design, and maintainer review were not separately
requested for this direct user-reported UI change; no backend, API, RLS,
contract, or migration surface was touched.

**Done - Apply-page product picker removed; "Change product" and
productless entry points now redirect to Explore by category
([PR #226](https://github.com/brollysolutions/client1/pull/226), on
`claude/20260824-113343-so-how-this-thing-works-is-when`; direct
user-reported UI change, no requirement or completion-percentage change):**
follow-up to the picker-hiding work below, once it was live in the browser
and the user asked for the picker to be removed entirely rather than just
hidden, and for "Change product" to leave `/dashboard/apply` for the right
Explore surface instead of resetting local state back onto the same page.
Four files. (1) `apply/page.tsx` deletes the entire "Choose a product"
`DashboardPanel` block (category `fieldset`s, product tiles, empty-state
message, "active loan in progress" note) along with the now-unused
`chooseProduct()` handler and `CATEGORY_LABEL` map — there is no longer any
path in this file that renders a product picker. `changeProduct()` is
rewritten from a local-state reset into a redirect: it looks up
`selectedProduct.category` against `EXPLORE_CATEGORIES`
(`features/dashboard/explore-categories.ts`) and `router.push`es to
`/dashboard/explore/${match.slug}` (`loans`, `insurance`, or `cards` — the
last self-redirects to the sole flagship card product via the existing
`shouldSkipCardsCategoryList`, unchanged from PR #225). A new effect
`router.replace`s to `/dashboard/explore` once product-loading finishes
(`status === "ready"`) with `selectedProduct` still null — covering a
missing `?product=`, a stale/invalid id, and any future caller that forgets
the query param — with the existing loading `Skeleton` shell rendered in the
interim so nothing empty/broken flashes before the redirect lands. `products`,
`getLoanTypes()`, the preselection effect, and `activeApplication`'s
duplicate-loan submit guard are all unchanged; the form panel (including the
"provider option selected" banner) is now the only content the page ever
renders once a product resolves. (2) The two remaining callers that used to
link to `/dashboard/apply` with no product — relying on the now-deleted
picker to let the user choose one there — are repointed straight to
`/dashboard/explore/loans`: Compare Loan Offers' "Apply for a loan" header
button and "Next step" `MetricCard` (`features/loans/loan-offers-view.tsx`),
and "Your loan journey"'s `ApplyCta` link (`features/dashboard/loans-applications.tsx`).
Every other caller of `/dashboard/apply` already passes `?product=<id>` via
`applyHref()` (`features/loans/provider-offer-list.tsx`) and is unaffected.
(3) `e2e/dashboard-navigation.spec.ts`: the loans-workspace smoke loop's bare
`/dashboard/apply` row now visits `/dashboard/apply?product=<id>` (a new
`getLoanTypeId()` helper looks up the seeded "personal-loan" product's id via
the loan-types API, since the picker's display `label` and the query
param's `name` match are different fields and the bare path would otherwise
redirect to Explore before the heading renders); the "Client submits a
product-specific loan form" test no longer clicks a picker tile — it now
navigates `/dashboard/explore/loans` → clicks the "Personal Loan"
`ExploreArtCard` link → clicks the product page's "Apply" link, landing on
the pre-selected form the way a real user now does, then continues its
existing field-filling and submission assertions unchanged.
`features/dashboard/nav-items.test.ts`'s `/dashboard/apply` assertions only
exercise capability/route-rule access logic, not page content, and are
unaffected.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 419 web unit tests
across 66 files pass unchanged (no unit test covers `apply/page.tsx`
directly — its only prior test-file reference besides the e2e spec above is
an unrelated admin toast string in `provider-offers-view.tsx`). `pnpm build`
compiled, typechecked, and generated all 93 pages (including
`/dashboard/apply` and the `/dashboard/explore/*` tree) before the same
pre-existing Windows-host `EPERM` standalone-symlink failure recorded
elsewhere in this table — confirmed unrelated to this change; `output:
"standalone"` in `next.config.ts` triggers a `node_modules` symlink copy this
Windows host's account lacks privilege for, well after all 93 pages had
already generated successfully. `pnpm test:e2e` was not run in this session
(no live dev container/API stack was started); the updated
`dashboard-navigation.spec.ts` assertions above were written and reasoned
through against the actual component/route code but not exercised live in a
browser, which is this change's one residual verification gap.

**Done - Cards category always skips its list, apply-page product picker
hides once selected, full-width application form
([PR #225](https://github.com/brollysolutions/client1/pull/225), on
`claude/20260824-104244-1-cards-and-credit-cards-showing-same`; direct
user-reported UI change, no requirement or completion-percentage change):**
follow-up to the Explore trim below, once the sole-product redirect was live
in the browser and the user asked for it to go further. Three changes. (1)
`explore-categories.ts`'s `shouldRedirectToSoleProduct(categorySlug,
itemCount)` (true only for `("cards", 1)`) is generalized to
`shouldSkipCardsCategoryList(categorySlug, itemCount)` (true for any
`("cards", itemCount > 0)`), per direct user decision that the Credit Cards
line is a single flagship product by design and should never show a list,
not just while the count happens to be exactly one; `explore/[slug]/page.tsx`
calls the renamed predicate the same way. `explore/page.tsx` (the Explore
hub, a server component) additionally fetches
`getPublicFinancialProducts({ category: "credit_card", pageSize: 1 })`
directly alongside its existing `getCatalogueFacets()` call — Next dedupes
the identical in-flight request, so this recovers the sole product's `slug`
(which facets discards, keeping only `.total`) at no extra network cost — and
the "Credit Cards" hub tile links straight to
`/dashboard/explore/cards/${slug}` instead of the category page whenever the
predicate is true. The sidebar's Explore accordion (`app-sidebar.tsx`) is
deliberately left linking to `/dashboard/explore/${slug}`: it is a client
component rendered on every authenticated page, and adding a catalogue fetch
there just to skip an already-invisible server `redirect()` (resolved before
first paint, no list UI ever flashes) was judged not worth an extra request
on every page load — noted as a scoped tradeoff rather than a silent
deviation. (2) On `/dashboard/apply`, the "Choose a product" panel — previously
always rendered above the form, even once a product was already selected via
a `?product=` deep link — now only renders while `!selectedProduct`; a new
`changeProduct()` handler (mirrors the existing `chooseProduct`, resetting
`productId`/`providerOfferId`/`answers`/`answerErrors`/
`submittedEnquiryLabel`) is wired to a "Change product" text button passed
through `DashboardPanel`'s existing `action` prop on the form panel, so a
user who arrived pre-selected (or picked wrong) can still back out. The
"provider option selected" banner, previously dead-rendered inside the
now-conditionally-hidden picker (it required `providerOfferId && selectedProduct`,
which could never both hold once the picker only shows for `!selectedProduct`),
was moved into the form panel where `selectedProduct` is guaranteed. Entry
points with no product in the URL (Compare Loan Offers' "Apply for a loan",
the dashboard loan-summary card) are unaffected — they still land on the
picker until one is chosen, per direct user decision to avoid stranding
those flows. (3) `apply/page.tsx` drops its `max-w-5xl` override on all three
`DashboardPage` returns (loading/error/content), falling back to the shared
`max-w-[1440px]` container every other dashboard page uses;
`financial-product-form.tsx`'s dynamic per-product field grid widens from
`sm:grid-cols-2` to `sm:grid-cols-2 xl:grid-cols-3` (matching the
`xl:grid-cols-3` convention already used for the Explore hub/category card
grids), with the textarea/multi-select full-width override changed from
`sm:col-span-2` to `sm:col-span-2 xl:col-span-3` to still span the full row;
the static 2-field "Registered applicant" grid is left at `sm:grid-cols-2`
since a third column would just leave a permanent gap.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 419 web unit tests
across 66 files pass, including the renamed/regeneralized
`explore-categories.test.ts` predicate cases
(`("cards", 1)`/`("cards", 2)` → true, `("cards", 0)`/`("loans", 1)` →
false) and the pre-existing `financial-product-form.test.ts` (validation
logic untouched). `pnpm build` compiled, typechecked, and generated all 93
pages before the same pre-existing Windows-host `EPERM` standalone-symlink
failure recorded elsewhere in this ledger. `client1-web-1` was restarted to
clear stale JSX before verification. `pnpm exec playwright test
e2e/dashboard-navigation.spec.ts e2e/financial-services.spec.ts` ran against
the restarted container: 11/15 pass, including the cards-catalogue coverage
in `financial-services.spec.ts`. The 4 failures are all pre-existing and
unrelated to this diff: the Admin nav-visibility assertion and the
real-estate "Baner"/"Baner Heights" location-search ambiguity touch files
this change never modified (`nav-items.ts`/scenario config,
`CategoryBrowser`'s location autocomplete); the other two — one of which is
"Client submits a product-specific loan form without inline KYC uploads",
the spec that actually exercises the changed apply-page flow — failed inside
the shared `registerClient` test helper itself with "Too many OTP requests
from this network" (the per-IP hourly OTP cap, `OTP_RATE_LIMIT_PER_IP` in
`apps/api/app/services/otp.py`, already exhausted by this session's earlier
registrations), before ever reaching the modified page; this is an
environmental rate limit, not a regression, but it means that spec's actual
coverage of the apply-page change is a residual, undischarged verification
gap rather than a passing result — a retry was not attempted given the
hourly window was very unlikely to have reset. Security, design, and
maintainer review were not separately requested for this direct
user-reported UI change.

**Done - Explore product-journey trim: cards collapse, copy cleanup, sticky
filters ([PR #224](https://github.com/brollysolutions/client1/pull/224), on
`claude/20260824-092753-1-remove-explore-page-as-we-only`; direct
user-reported UI change, no requirement or completion-percentage change):**
follow-up to the Explore redesign below, once it was live in the browser.
Six changes to `app/(app)/dashboard/explore/[slug]/page.tsx` and
`app/(app)/dashboard/explore/[slug]/[productSlug]/page.tsx`: (1) the "cards"
category page now redirects straight to its one published product instead of
showing a one-item list — `explore-categories.ts` gains a small exported
`shouldRedirectToSoleProduct(categorySlug, itemCount)` pure predicate (true
only for `("cards", 1)`), called from `LoansCategoryProducts` via
`next/navigation`'s `redirect()` right after the catalogue fetch; 0 or >1
items still render the existing empty-state/grid unchanged, so the redirect
self-disables the moment a second card product is published. (2) the product
page's one-line tagline under the `<h1>` (`product.summary`, passed as
`DashboardHeader`'s `description`) is dropped — `DashboardHeader`'s
`description` prop became optional (`dashboard-ui.tsx`, conditionally
rendered like the existing `eyebrow`) rather than touching its shared
paragraph markup, since 31 other call sites across the app still pass and
rely on it. (3) the "Why consider it / General eligibility / Documents to
prepare" 3-card `ProductFacts` grid was deleted outright (function and call
site), per direct user confirmation that only the facts grid goes and the
longer `product.description` paragraph above it stays. (4) the "Questions
about {product}" FAQ `<details>` section was deleted. (5) the standalone
`{product.description}` paragraph between the header and "Compare lenders"
was also deleted — initially kept per the user's first answer describing it
as the "longer description paragraph," but live verification against the
seeded dev database showed it reads "Understand the journey, review
configured providers, and apply or enquire inside Dhanadhara. Provider terms
are informational and subject to review." for every checked demo product,
i.e. exactly the sentence the user had quoted for removal (seed data from
the immutable Alembic migration `73f4c2a91d6e_public_financial_catalogue.py`
under `apps/api/alembic/versions/`, not application code); flagged back to
the user, who confirmed removing it too. (6) the lender-offer search/filter
bar (`features/loans/provider-offer-filters.tsx`) gained `sticky top-14
z-10` on its `<form>`, seated just under the dashboard shell's own `sticky
top-0 z-20 h-14` top bar (`app-shell.tsx`) — mirrors the public site's
`financial-services-filters.tsx` sticky-rail pattern, minus the glass/blur
treatment (`bg-card` is already opaque, so no bleed-through to mask).

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 419 web unit tests
across 66 files pass (up from 418 — `explore-categories.test.ts` gained 4
cases for the new predicate). `pnpm build` compiled, typechecked, and
generated all 93 pages before the same pre-existing Windows-host `EPERM`
standalone-symlink failure recorded elsewhere in this ledger (reproduced
identically on the prior Explore-redesign entry; unrelated to this change).
Live browser verification via Playwright MCP against the restarted
`client1-web-1` container, logged in as the existing seeded Client account
("Diya Client"): `/dashboard/explore/cards` redirects to
`/dashboard/explore/cards/credit-cards` (its sole product) with a 200,
confirming the sole-product collapse; both `/dashboard/explore/cards/credit-
cards` and `/dashboard/explore/loans/personal-loan` render with no tagline
under the `<h1>`, no description paragraph, no facts grid, no FAQ section,
and the filter bar present with the sticky classes applied (re-verified
after a container restart and cold Turbopack recompile, following the
description-paragraph removal requested mid-review). The sticky-while-scrolling behavior itself
was not visually exercised — both checked products have 0 published lender
offers in the seeded dev data, so neither page is tall enough to scroll;
this is a residual manual-verification gap, not a code concern (the CSS
class matches an established, already-shipped sticky pattern in the
codebase). `pnpm test:e2e` was not run — no existing spec visits any Explore
category or product page (confirmed by inspection of
`e2e/dashboard-navigation.spec.ts` before this change), so there was no
existing coverage to protect and none was added given the OTP-registration
rate-limit exhaustion recorded on the entry below. Security, design, and
maintainer review were not separately requested for this direct
user-reported UI change.

**Done - Loans-Client Explore redesign: category catalogue, product detail,
lender offers ([PR #223](https://github.com/brollysolutions/client1/pull/223)
on `claude/20260824-075055-lets-design-explore-page-in-client-dashboa`; direct
user-reported UI change, no requirement or completion-percentage change):**
`/dashboard/explore` on the loans line now works like the public `/loans`
financial-services catalogue, but built for the dashboard: a hub of Loans,
Insurance, and Credit Cards illustration cards
(`features/dashboard/explore-cards.tsx`, `explore-categories.ts`) leads to a
category page listing that category's Admin-published products
(`app/(app)/dashboard/explore/[slug]/page.tsx`), and a new product page
(`app/(app)/dashboard/explore/[slug]/[productSlug]/page.tsx`) shows product
facts (highlights/eligibility/documents/FAQ) plus a searchable, provider-type-
filterable, sortable list of published lender offers
(`features/loans/provider-offer-filters.tsx`,
`features/loans/provider-offer-list.tsx`), each with an Apply action that
deep-links into `/dashboard/apply?product=<id>&offer=<offerId>` (the existing
preselection contract). No lender destination URL or redirect exists, matching
the catalogue's established no-off-platform-redirect invariant. All three
pages read the same anonymous, ISR-cached public financial-products endpoints
the marketing site already uses (`lib/financial-catalog.ts`,
`/api/v1/public/financial-products*`, from PR #215/#211) — **no API, contract,
migration, or RLS change**. `explore/page.tsx` and `explore/[slug]/page.tsx`
became server components for this (that module throws if imported into a
Client Component); the pre-existing client-side real-estate Explore hub was
moved unchanged into a new `ExploreLineSwitch` client component that receives
the server-rendered loans hub as a prop, since a client component cannot
render an async server child directly.

Per direct user decision, every `DashboardHeader` eyebrow across the
Client-visible dashboard surfaces was removed — both lines, plus the two
routes shared with staff (`transactions`, `notifications`) — and the
now-redundant "Financial products" sidebar entry
(`/dashboard/apply`) was dropped from `nav-items.ts` (the route itself stays
reachable as the Apply deep-link target, used by every public and dashboard
Apply/Request-a-quote button). The Explore sidebar accordion's active-state
check changed from an exact match to a prefix match so a loans category stays
highlighted while browsing its product pages. The now-unreferenced
`features/dashboard/coming-soon.tsx` was deleted.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 418 web unit tests
across 66 files pass, including a new `explore-categories.test.ts` (5 tests:
hub order, slug shape, category-to-`ProductCategory` mapping, every
illustration file exists on disk, slug resolution). `pnpm build` compiled,
typechecked, and generated all 93 pages against a live Docker API backend —
so the new loans-line Explore route tree (hub, category, and the new product
page) was exercised with real published-product data during static
generation, not mocked — before hitting the same pre-existing Windows-host
`EPERM` standalone-symlink failure recorded elsewhere in this ledger,
reproduced with the sandbox disabled to confirm it is an OS/environment
limitation rather than a defect in this change.

`pnpm test:e2e -- dashboard-navigation.spec.ts` ran against the restarted
`client1-web-1` container: the Client-role and Client-mobile-drawer scenarios
pass, including this change's updated assertions ("Financial products" no
longer offered; "Explore" present instead). The Admin scenario fails on a
pre-existing, unrelated bug that predates this branch — the Admin
"Financial products" exclusion assertion was never updated when
`admin-loan-config`'s nav label changed to "Financial products" in `a92eec4`,
confirmed by `git log -p` on that line; this test was already broken before
this change and is unrelated to it. The full-workspace Client scenario and two
further Client-registration scenarios could not complete because the shared
dev stack's per-network OTP-initiation rate limit (`OTP_RATE_LIMIT_PER_IP`, a
security control) was exhausted by this and the prior verification run's
repeated test-account registrations; per `SECURITY.md`/`AGENTS.md` this was
not reset or bypassed to force a pass. The one page-content assertion that
failed mid-run (`/dashboard/loan-offers`'s "Compare Loan Offers" heading, on a
cold Turbopack compile) was confirmed by direct source inspection to be
unaffected by this diff — `loan-offers-view.tsx`'s `title="Compare Loan
Offers"` is unchanged; only its `eyebrow` prop was removed. Separately, `curl`
against the running API confirmed real Admin-published loan products flow
through `GET /api/v1/public/financial-products` with the expected shape, and
the dev container's request log shows the new and changed routes compiling
and returning 200. Security, design, and maintainer review were not
separately requested for this direct user-reported UI change.

**Done - Loans client dashboard shell and home decluttering
([PR #222](https://github.com/brollysolutions/client1/pull/222) on
`claude/20260823-211421-loans-client-page-dashbaord-1-side-navbar`;
direct user-reported UI change, no requirement or completion-percentage
change):** the authenticated desktop icon rail (`features/dashboard/app-shell.tsx`)
no longer persists its expanded state to `localStorage` across reloads — it
always starts collapsed, and the in-session expand/collapse toggle is
unchanged. On the loans-Client dashboard home
(`app/(app)/dashboard/page.tsx`'s loans-Client fallthrough branch), the
`<PersonalizedPlacements>` "Dashboard highlights" banner/offers block is
dropped so the page renders `<LoansApplications />` alone; the real-estate
Client and Agent homes keep their `<PersonalizedPlacements>` call unchanged.
`features/dashboard/loans-applications.tsx` also drops the `DashboardHeader`
`eyebrow="Loans workspace"` prop, the four zero-count `MetricGrid` cards (and
their now-orphaned `activeCount`/`attentionCount`/`completedCount`
computations), and the empty-state decorative icon.

`shell-state.ts` is untouched: `isDesktopSidebarExpanded`'s
`role === "client" && clientPreference` check is still correct now that
`clientPreference` (`railOpen`) is simply session-only rather than restored
from storage. Three Playwright specs that asserted the old, persisted-rail /
highlights-present behavior are updated to match: `dashboard-navigation.spec.ts`
inverts its post-reload assertion from `"Collapse sidebar"` to
`"Expand sidebar"` and adds home-page regressions asserting the
`"Dashboard highlights"` region has zero count and that no "Loans workspace" or
"Needs attention" text renders; `personalization.spec.ts` and the shared
`logIn` helper in `loan-media.spec.ts` swap their `"Dashboard highlights"`
visibility gate for the `"Your loan journey"` heading, which renders whether or
not the account has applications yet. `loan-media.spec.ts`'s unrelated "Needs
attention" assertion (the document-verification badge in `documents-view.tsx`)
is untouched.

No route, API, contract, migration, RLS, or operational-role (admin, sub_admin,
telecaller, employee) behavior changed. Because rail persistence was keyed on
`role === "client"` rather than business line, this affects Client accounts on
both lines — there is no line-scoped hook available without introducing a new
inner component, and this was accepted directly by the user.

Fresh evidence: `pnpm lint`, `pnpm typecheck`, and all 413 web unit tests
across 65 files pass, unchanged including `shell-state.test.ts`. `pnpm build`
compiled, typechecked, and generated all 93 pages before the same
pre-existing Windows-host `EPERM` standalone-symlink failure recorded
elsewhere in this document. The `check_feature_tracking.py` co-change guard
passes.

Live browser verification on the restarted `client1-web-1` dev container at
1440px against two demo Client accounts (`client.demo@example.com` and the
referred-journey account) confirmed: the loans line home shows no highlights
banner, no "Loans workspace" eyebrow, no zero-count metric row, and a
populated applications table, with no console errors attributable to this
change; the desktop rail starts collapsed ("Expand sidebar" visible),
expands within the session, and returns to collapsed after a hard reload;
switching the same account to the Real Estate line still renders its
"Dashboard highlights" banner (`Demo Real Estate workspace`) unaffected. The
empty-state icon removal was verified by code inspection only — both seeded
demo Client accounts already have loan applications, so the true empty state
was not directly observed live.

`pnpm test:e2e` ran the three touched specs (plus their sibling tests in the
same files) against the live Docker stack. The Client scenario in
`dashboard-navigation.spec.ts` — carrying the new post-reload rail assertion
and the new highlights/eyebrow/attention-text regressions — passes, as do
the Agent, Telecaller, Employee, and Sub Admin scenarios, the "Sub Admin
retains every authoring route" test, and the "Sub Admin CMS pages open
accessible floating authoring workspaces" test. Both `personalization.spec.ts`
tests pass, including the one asserting the new "Your loan journey"
heading/highlights-absent gate. Two failures are recorded as pre-existing and
unrelated: the Admin scenario in `dashboard-navigation.spec.ts` fails on a
`Financial products` nav-link visibility assertion that shares no code path
with this change (confirmed by rerunning it in isolation), and one
`loan-media.spec.ts` test fails in its own `registerLoansClient` helper on
"Password must not contain your mobile number" — that helper derives both
`password` and `mobile` from `Date.now()` and can coincidentally collide,
unrelated to the one-line `logIn` heading-gate edited here.

No route, API, contract, migration, RLS, or operational-role behavior
changed. Security, design, and maintainer review were not separately
requested for this direct user-reported UI change.

**Done - Property detail page decluttering, contain-fit gallery, and Similar
Properties ([PR #221](https://github.com/brollysolutions/client1/pull/221);
direct user-reported public/dashboard UI change, no requirement or
completion-percentage change):** the shared `PropertyDetailView`
(`apps/web/components/property-detail-view.tsx`), used by both the public
`/real-estate/properties/[propertyId]` page and the authenticated
`/dashboard/properties/[propertyId]` page, gained six page-level changes and a
new recommendation panel.

`PropertyDetailGallery` switches its hero photo from `object-cover` to
`object-contain` with a blurred, scaled, and dimmed backdrop copy of the same
image filling the letterbox bars, so a portrait or odd-aspect upload is never
cropped; round prev/next chevron buttons (rendered only when there is more
than one photo, wrap-around, real `aria-label`s, `min-h-11`/`min-w-11` touch
targets) and `ArrowLeft`/`ArrowRight` keyboard handling were added, reusing
the visual treatment already established in `property-row.tsx`.

The property-type badge pill, the "Admin-approved facts for this listing."
sub-line, and the entire "Listing checks" section are removed from
`property-detail-view.tsx`. The RERA verified/exemption statutory disclosure
that previously lived only inside the deleted "Listing checks" box was moved
into the header pill row (`RERA verified · {number}` matching the phrasing
already used on `property-card.tsx`) so it is not lost. "Property at a
glance" is renamed "Overview".

A new `PropertyDescription` client island
(`apps/web/components/property-description.tsx`) renders the
`about_project`/`about_property` narrative with a word-boundary split into an
always-visible head and an animated tail, using the same
`grid-template-rows` `0fr`/`1fr` + `overflow-hidden` + `inert`/`aria-hidden`
CSS toggle already established at
`agent-application-form.tsx:598-624`; the full text stays in the DOM at all
times (collapsed via CSS, not truncated), so it remains SEO-visible and
screen-reader reachable when expanded. The narrative was extracted from
`PropertyDetailsSummary`'s grid via a new `omitDescription` prop so it is not
printed twice.

A new dependency-free `apps/web/lib/similar-properties.ts` exports
`rankSimilarProperties<T extends SimilarityFacets>()`, scoring candidates on
subtype (50), category (30), locality (25), city (15), price proximity
(0-20), area proximity (0-10), and matching BHK (5), with a category-only
floor (`MIN_SIMILARITY_SCORE = 30`) that guarantees a plot can never appear as
"similar" under an apartment. Every field on `SimilarityFacets` is optional,
so the same generic call runs against both the public `PropertyListing` and
the dashboard `REListing` shapes with zero adapters and zero casts (verified
by a dedicated test asserting this in both directions). `price_display` is
parsed back to lakhs via a regex tied by comment to the exact server format
(`format_inr_display()` in `apps/api/app/services/property_submissions.py`);
`meta` (agent-authored free text) is never parsed for area or BHK. Ranking is
deterministic: ties break on price-gap then original array index, never
`Math.random()`/`Date`, so SSR and client renders agree.

`SimilarPropertiesPanel`/`SimilarPropertyCard`
(`apps/web/components/similar-propert{ies-panel,y-card}.tsx`) render the
ranked results as a single accessible `<ul>` of link-wrapped cards with a
locality/city proximity chip and a Price/Area stat row that collapses to a
single Price column when `area` is absent (the public list shape carries no
`area_sqft`) rather than showing an empty cell. `PropertyDetailView` takes two
new flat props, `similar?: SimilarPropertyCardData[]` and `similarCta?`,
instead of a `ReactNode` slot, so it can omit the section entirely on an empty
array and stay a plain Server Component testable with
`renderToStaticMarkup`. The right rail was restructured into one
`display: contents` (below `lg`) / `sticky` (at `lg`) wrapper holding both the
existing contact card and the new panel, so on mobile the panel lands in
normal document flow after the article instead of being trapped in the
`fixed` mobile action bar, and at `lg` it scrolls with the contact card as one
sticky unit (the `sticky` positioning was moved from the inner `<aside>` onto
the wrapper to avoid a nested-sticky bug). Per direct user follow-up during
review, the contact card's "Connect with Dhanadhara for verified next steps
and a guided visit." blurb is now conditional on the existing `dashboard`
prop and renders only on the public surface; the dashboard's authenticated
action rail (Enquire/Book a visit/Save/Compare) already conveys next steps,
so the line was redundant there. A new `it` block asserts the blurb is
present on a public render and absent on a `dashboard` render.

The public page (`app/(public)/real-estate/properties/[propertyId]/page.tsx`)
parallel-fetches the catalogue via the existing `getPublicListings()`, which
never throws and collapses every failure to `[]`, so a catalogue outage cannot
break or delay the detail render; its CTA links to
`propertySubtypeHref()`/`/real-estate#{category}` (the only query parameter
the public catalogue page actually reads). The dashboard wrapper
(`features/real-estate/dashboard-property-detail.tsx`) reuses the existing
`useProperties()` hook in parallel with, not folded into, the detail-loading
effect, and deliberately ignores its own loading/error state so a slow or
failing catalogue fetch cannot gate or break the primary detail render; its
CTA links to `/dashboard/explore/{category}?city=...` (locality-exact-match
would too often yield a one-result page). A defect found during browser
verification — `propertyDescription()` lived in a `"use client"` file and was
being invoked directly (not rendered as JSX) from the server
`PropertyDetailView`, which React correctly rejects — was fixed by extracting
the pure structured-details logic (`rows`, `label`, `money`,
`propertyDescription`) into a new boundary-neutral `apps/web/lib/property-details.ts`
that both the client dialog and the server detail view import from.

Fresh evidence: three new test files
(`lib/similar-properties.test.ts`, 13 tests, including exclusion-by-id,
subtype-over-category and locality-over-city ranking, the category floor
gate, `options.limit`/default, a comma-less-location false-positive guard,
`parseDisplayPriceLakhs` cases, determinism, no em/en dash in `reason`
strings, and the dual-shape generic-call test;
`components/similar-properties-panel.test.tsx`, 6 tests;
`components/property-description.test.tsx`, 2 tests) plus an expanded
`components/property-detail-view.test.tsx` (1 → 4 `it` blocks, appended
rather than rewritten so it merges cleanly with sibling work, covering the
renamed heading, the relocated RERA copy, the absence of the removed badge
and Listing-checks box, and the Similar Properties section's presence/absence
and single-instance-heading-id guarantee). All 412 web unit tests across 65
files pass; `pnpm lint` and `pnpm typecheck` pass; `pnpm build` compiled,
typechecked, and generated all 93 pages before hitting the same pre-existing
Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this
document.

Live browser verification on the restarted `client1-web-1` dev container at
1440px and 390px confirmed, on the public surface: the gallery's contain-fit
plus blurred backdrop on a non-16:10 illustration, working prev/next
chevrons; the type badge, "Admin-approved facts", and "Listing checks" box
all absent while the RERA number still renders in the header; the "Overview"
heading; the Similar Properties panel rendering with correct locality/city
proximity chips and a working "See more {subtype}"/catalogue CTA when the
subject's category has other members, and correctly rendering nothing when it
does not (the single-listing Plots category); and a live click-through of the
Description See more/See less toggle (verified against a temporarily
lengthened `about_project` value on one existing dev-only seed row, reverted
immediately after). On the authenticated dashboard surface, the same
page-level changes and the panel's silent no-render-on-fetch-failure behavior
were confirmed live via a demo Client account; the panel's populated
dashboard rendering could not be directly observed because the dashboard
catalogue-list fetch (`GET /api/v1/properties`) failed under a local
dev-environment condition that was confirmed, via direct `curl` GET and CORS
preflight checks returning correct `Access-Control-Allow-Origin` headers, to
be a browser/environment-side issue rather than a server misconfiguration,
and that reproduces identically on the pre-existing, unmodified
`/dashboard/explore` page — an environment limitation, not a defect
introduced by this change. `pnpm test:e2e` was not run: no property-detail
Playwright spec exists, and this is a copy/layout/recommendation-panel change
without a new user journey, so none was added.

No backend endpoint, database schema, migration, OpenAPI contract, or RLS
policy changed. Security, design, and diff review were not separately
requested for this direct user-reported UI change; the reviewer should
confirm the RERA-disclosure relocation still satisfies the statutory-display
requirement from the property-detail feature this touches
([PR #216](https://github.com/brollysolutions/client1/pull/216)).

**Done - Financial Services card and detail-page decluttering
([PR TBD](https://github.com/brollysolutions/client1/pulls); direct
user-reported public UI polish, no requirement or completion-percentage
change):** on `/loans`, catalogue cards no longer carry a category tag badge
on the artwork or a "N provider(s) configured" line, and the card body
background changed from opaque white (`bg-surface`) to the section's own
cream background (`var(--nav-bg)`) so cards read as bordered tiles rather than
white panels sitting on the page. The sticky filter bar's aggregate "N
services"/"N matches" total next to the search box is removed — the
per-category pill counts already carry that signal — but the text stays in an
`aria-live` region so assistive tech still hears result changes when filtering.

On the per-service detail page (`/loans/[slug]`), the "N configured providers"
badge above the `<h1>` and both small uppercase eyebrows ("One guided route",
"Provider explorer") are removed. The "Apply inside Dhanadhara"/"Enquire now"
button pair — previously mismatched because Enquire stretched to fill the flex
row while Apply hugged its own text — now sits in an equal-width two-column
grid (`sm:max-w-md`) with both buttons at the same `size="lg"` dimensions.
`LeadDialog` gained an optional `size` prop forwarded to its underlying
`Button` (undefined by default), so only this call site's sizing changed; every
other `LeadDialog` consumer is unaffected. Real Estate's own `TrustStrip`
eyebrow ("Why people trust us") and `ProductPage`'s hero eyebrow support are
untouched — only the Loans page's `TrustStrip` call dropped its `eyebrow` prop.

Fresh evidence: all 388 web unit tests pass, including updated
`financial-services-catalogue.test.tsx` coverage asserting the removed tag
badge, provider-count text, and visible aggregate count; `pnpm lint` and
`pnpm typecheck` pass; all three `e2e/financial-services.spec.ts` Playwright
tests pass. Desktop (1520x900) browser verification on the dev container
(restarted to pick up the change) covered `/loans` (card artwork, sticky bar)
and `/loans/personal-loan` (hero badge/eyebrows removed, button dimensions now
equal) before and after the change, with before/after screenshots. `pnpm
build` compiled, passed lint/type validity, and generated all 93 static pages,
then failed in `Collecting build traces` with the same pre-existing
`EPERM: operation not permitted, symlink` failure documented below for the
prior Financial Services entry — a Windows-host `output: "standalone"`
packaging limitation unrelated to this change, not a regression it introduced.
No API, migration, contract, authorization, or RLS surface changed.

**Done - Financial Services discovery redesign
([PR TBD](https://github.com/brollysolutions/client1/pulls); FR-12.x public
presentation follow-up; completion coverage unchanged):** the public
`/loans` catalogue is now a live discovery surface rather than a submit-gated
form. Results filter as the reader types (300 ms debounce) and when a category
pill is chosen; the "Show results" button and the section eyebrow are removed.
The filter rail is sticky at `top-16` beneath the 64 px site header at `z-30`,
below the header's `z-40` mega-menu, and uses a tinted translucent glass rail
instead of an opaque white panel.

Filtering stays server-authoritative. The client island owns only the input's
local text and the debounce, then rewrites the URL with `router.replace(...,
{ scroll: false })`; `/loans` re-reads `searchParams` and re-fetches the
catalogue API, so deep links, pagination, SEO, and ISR are unchanged. The rail
is a real GET form and the category pills are real links, so filtering still
works with JavaScript disabled. Category pills carry exact per-category counts
from single-row `total` reads, which stay correct past the endpoint's 100-row
page cap; a pill that would return nothing is dimmed and inert rather than a
route into a dead empty state.

Card artwork no longer breaks. `equipment-financing` is Admin-published but is
not a marketing product, so it previously fell through to a bare icon beside
fully illustrated neighbours; it now has a reviewed 4:3 repository SVG in the
existing illustration family, resolved through a catalogue-only map that leaves
`LOAN_PRODUCTS`, the navbar mega-menu, and the locked 11/4/1 band split
untouched. Any still-unmapped slug renders a designed category plate matching
the family's backdrop disc and ground shadow. Illustrations fill the 4:3 plate
edge to edge instead of being letterboxed inside it, and a zero provider count
is no longer rendered as a "0 providers" badge.

Fresh evidence: 388 web unit tests pass, including new coverage for the
button-free sticky rail, the removed eyebrow, no-JS category links, the
`equipment-financing` illustration resolution, and the unmapped-slug plate.
`pnpm lint` and `pnpm typecheck` pass, and all three
`e2e/financial-services.spec.ts` Playwright tests pass, including a new one
asserting the rail pins at the header offset, that typing alone rewrites the
URL and narrows the grid, and that clearing restores it. Desktop (1440x900)
and mobile (390x844) browser verification covered the sticky rail, live
typing, category filtering, live pill counts, the empty state, and the clear
paths. No API, migration, contract, authorization, or RLS surface changed.

Unverified command: `pnpm build` did not complete on this Windows host. It
compiled, passed lint/type validity, collected page data, and generated all
93 static pages, then failed in `Collecting build traces` with repeated
`EPERM: operation not permitted, symlink` while writing
`.next/standalone/node_modules`. Creating symlinks needs Developer Mode or an
elevated shell on Windows, so this is a host limitation in the
`output: "standalone"` packaging step and is independent of this change. The
dev container cannot substitute: it mounts only `apps/web`, so the
`@contracts/*` path alias is unresolvable there and its type stage is invalid.
A Linux or elevated-Windows `pnpm build` should be re-run before merge.

**Done - public property detail and authentication intent handoff
([PR #216](https://github.com/brollysolutions/client1/pull/216); FR-7.1, FR-7.2,
and FR-17.1 follow-up; completion coverage unchanged):** approved property discovery stays
public and curated rather than becoming a registration wall or placing the full
inventory on Home. Public cards now open a full-size, shareable property route
with a managed image gallery, approved panorama, structured subtype facts,
amenities, RERA disclosure, trust copy, responsive action rail, Dhanadhara
contact, and an internal-open action.

The anonymous API uses an explicit active predicate and a separate safe detail
schema. It excludes exact minor-unit price, publication state, timestamps, and
reviewer identity; invalid legacy detail JSON is contained per row. Exact public
detail requests are dynamic/no-store so a deactivated property is not retained
by the five-minute curated-catalogue cache. Inactive and unknown UUIDs remain
indistinguishable 404s. Dynamic JSON-LD escapes stored text, managed asset URLs
retain the existing allowlist, and no owner data, private review evidence, map,
or external redirect is exposed.

Login and registration preserve only a safe local dashboard destination and
return to the exact property. Property-origin registration preselects and locks
Real Estate while still allowing Loans to be added. Existing Loans-only Clients
can view the public-equivalent detail and contact the team, but this slice does
not mutate their service enrollment. Real Estate enquiry and site-visit writes
accept only the property UUID from the browser, resolve current active facts on
the server, and ensure the Real Estate Client line before persisting. Public
contact leads carry the same UUID, retain rate limiting and generic inactive-row
responses, and ignore browser-supplied property facts.

Fresh evidence: generated OpenAPI and TypeScript contracts are current; API
Ruff check/format pass; 49 focused PostgreSQL-backed public-property,
enquiry, site-visit, and lead tests pass; Alembic reports the single head
`73f4c2a91d6e`. Web lint and strict typecheck pass; all 384 tests across 62
files pass, followed by a 25-test post-hardening property/auth/contact rerun.
Desktop and 390 px browser review covers public detail, exact contact identity,
mobile actions, login return, and Real Estate registration intent. The canonical
Docker builder compiles, typechecks, generates all 93 pages, and includes both
dynamic property routes. The full repository wrapper remained in its host-side
API pytest phase until the 30-minute command limit, so it is inconclusive rather
than passing. Security, design, and maintainer reviews found no remaining
actionable defect. Next priority returns to FR-2.2 controlled correction/audit.

**Done - Admin-published Financial Services catalogue, provider offers, and
reusable logo library ([PR #215](https://github.com/brollysolutions/client1/pull/215);
CS-014 public follow-up and FR-6.1-FR-6.4; completion coverage unchanged):**
active explicitly published
Financial Products now drive the public catalogue and service-detail pages;
Admin can curate up to six Home services, manage bounded marketing content,
publish searchable/filterable/sortable/paginated provider offers, and reuse
verified provider identities and managed logos. Whole cards and Explore open
the internal detail page, while Apply and Enquire retain product and optional
offer context entirely inside Dhanadhara. The Home page also exposes the four
fixed calculators and a View all route without claiming that calculators are
Admin-configured.

Publication fails closed across service, provider, offer, verification, and
RLS state. Raster logos use the existing managed-media verification pipeline;
raw SVG upload is rejected and the reviewed repository-SVG manifest remains
empty until exact asset provenance is approved. The supplied lender-name corpus
is retained only as unapproved context and is not seeded, deduplicated into
legal identities, or paired with logos. There is no provider destination URL,
external lender redirect, approval claim, live-rate synchronization, inline
KYC upload, or change to operational lender assignment semantics.

Fresh evidence: migration `73f4c2a91d6e` passes downgrade and re-upgrade and
Alembic reports exactly one head; generated OpenAPI and TypeScript contracts are
current; API Ruff check/format pass; 60 focused catalogue/forms/RLS tests pass,
and the final provider/logo review rerun passes 43 tests. Web lint, strict
non-incremental typecheck, and all 369 tests across 57 files pass. The two-case
responsive Financial Services Playwright journey passes after warming the
development Home route, and visual review covers mobile Home and desktop
service detail. The production-equivalent Docker builder compiles and generates
all 93 pages. The monolithic API suite remained CPU-active without a report at
the 40-minute execution bound and is recorded as inconclusive, not passing.
Security, design, and maintainer reviews found no remaining actionable defect.
Next priority returns to the FR-2.2 controlled-correction/audit follow-up.

**Done — property-specific listing forms, RERA review, and catalogue freshness
([PR #212](https://github.com/brollysolutions/client1/pull/212); FR-7.3 and
FR-6.2-FR-6.4 follow-up; completion coverage unchanged):**
new property intake now uses versioned, subtype-specific schemas while
preserving existing authoring roles, Admin-only approval, last-approved
publication, managed media, and historical rows. Project Residence amenities
require 150–500 words. RERA Registration Number is optional at intake;
applicant applicability claims and Admin verification are distinct, only
reviewed applicable/exempt listings may publish, and a post-publication mismatch
deactivates the catalogue row. Public narratives are bounded plain text with
server-side digit/contact/link rejection. Financial Product and lender
freshness derives from Admin-managed records and availability changes and is
shown on both Admin and Client dashboards. No lender data is seeded, hardcoded,
scraped, or synchronized externally, and no KYC field was added.

Fresh evidence: the additive migration passes fresh-database upgrade,
downgrade, and re-upgrade and Alembic reports one head `a7b8c9d0e1f2`; 183
focused PostgreSQL tests pass with four unrelated sponsor-cap cases explicitly
deselected. The full API suite completed 1,741 passes and 13 failures; three
feature-owned home-queue failures caused by two stale fixtures were fixed and
rerun green, leaving 10 unrelated baseline/shared-state failures. API
Ruff/format, seven feature-
tracking tests, eleven migration/RLS tests, the tracking co-change guard, web
lint/typecheck, all 366 web tests, regenerated contracts, and a Linux production
image containing all 93 pages pass. Connected Playwright author, Admin review,
public disclosure, mobile layout, and freshness journeys pass. The broad browser
suite is 8/17: six failures exhaust the suite's own network OTP limit and three
are stale/cold-route expectations. Security, design, and maintainer review found
no remaining actionable feature defect. Completion remains **99.4%**; next
priority returns to FR-2.2 controlled correction/audit.

**Done — property listing authority, owner CRUD, and managed 360 panorama
([PR #210](https://github.com/brollysolutions/client1/pull/210);
FR-7.3 and FR-13.1 through FR-13.4; completion coverage unchanged):** Clients
can no longer create, read, edit, or withdraw authored property submissions.
Real-estate Agents and Sub Admins manage only their own listings; platform Admins
may author and manage any listing while approval/rejection stays Admin-only.
Edits to approved facts return the submission to review without changing the
last approved public row, reapproval updates that row in place, and withdrawal
soft-deletes the authored listing while deactivating its public catalogue row.

Property MP4 intake and playback are replaced by one optional first-party
equirectangular JPEG/WebP panorama per listing. It uses owner-bound opaque
staging keys, the existing fail-closed scanner and image metadata normalization,
2:1/minimum-dimension/pixel/size validation, private Admin review, immutable
public promotion, signed re-review access, retention cleanup, database quotas,
and an on-demand keyboard/pointer panorama viewer. Existing Loans video is
unchanged; external embeds, 360 video, multi-room tours, review bypasses, and
media replacement during fact edits remain out of scope.

Fresh evidence: the additive migration passes fresh-database
upgrade→downgrade→upgrade and reports one head `e5c6d7e8f9a0`; the accumulated
development database's five legacy property-video test rows are preserved and
correctly trigger the migration's explicit archival precondition. The focused
migrated API/schema/media/RLS suite passes 69 tests, including Client and
cross-line denial, owner/cross-owner CRUD, Sub Admin ownership, Admin authoring
and cross-author management, reapproval, withdrawal, public-copy re-review,
and panorama publication. API Ruff check/format pass; generated OpenAPI and
TypeScript contracts are current. Web lint, strict typecheck, all 357 unit
tests, the focused Client-denial and Sub Admin-authoring browser journeys, and
the Linux production build of all 93 pages pass. The monolithic API command
produced no final report within its 15-minute ceiling and is recorded as
inconclusive. Security, design, and maintainer reviews found no remaining
actionable defect. Completion remains **99.4%**; the next priority remains the
FR-2.2 controlled-correction/audit follow-up.

**Done — manual location search replaces browser current location
([PR #209](https://github.com/brollysolutions/client1/pull/209), following
[PR #208](https://github.com/brollysolutions/client1/pull/208); FR-17.2-adjacent UX; completion coverage unchanged):**
Registration and Profile settings expose one labelled, editable, search-style
Location field for a city or locality. The shared property omnibox and filter
sheet used by dashboard home, Explore, category, and Bookmarks surfaces retain
manual API-backed property-name, locality, city, and PIN search. Browser
geolocation, reverse-geocoding requests and configuration, provider disclosure,
and every current-location capture/refresh control are removed from the web app.
Previously saved personalization coordinates remain removable and continue to
expire through the existing server safeguards, but the current web UI cannot
capture or refresh them.

The authenticated property API remains the sole production source for property
cards, search suggestions, and city/locality/PIN filter choices; the legacy
frontend sample catalogue and its hardcoded locations remain removed. The
redundant catalogue-location selector and the Available properties, Saved
properties, Cities, and Property categories dashboard metrics remain removed.
Operational pickup/address fields, property authoring, audience coordinates,
generic Admin searches, APIs/contracts, schema, auth/RLS, deletion, audit/log
behavior, and dependencies are unchanged.

Fresh evidence: three regression journeys failed first against the old controls.
Web lint, strict typecheck, and all 356 unit tests pass. The authenticated 390px
dashboard property-search/filter-sheet journey and 390px registration journey
pass; the personalization journey also passed before a later verification rerun
hit only the development OTP rate limit. Fresh desktop (1280px) and phone renders
were visually reviewed. The production build compiled, typechecked, and generated
all 93 pages before the known Windows standalone-symlink `EPERM` tail; unrelated
host-side public-data fetches also timed out or could not resolve the Docker-only
`api` name. Security, design, and maintainer review found no remaining actionable
defect. Next priority remains the FR-2.2 controlled-correction/audit follow-up.

**Done — registration/profile Location and Salaried terminology
([PR #207](https://github.com/brollysolutions/client1/pull/207); FR-17.2 and FR-18.1-adjacent profile UX; completion
coverage unchanged):** Postal address is removed from registration, Profile
settings, the API, and generated contracts. The preserved database column is
renamed to `location`; existing `net_salary` rows are migrated to `salaried`.
Users enter a locality or city in the labelled manual search field; the value is
not sent until the form is saved. No browser geolocation or reverse-geocoding
request is made. This profile value is separate from the
consented 30-day personalization signal, creates no location history, is absent
from logs/audit details/tokens/Redis, remains owner/platform-Admin RLS scoped,
and is cleared with account deletion.

Fresh evidence: 53 focused API auth/profile/deletion tests pass; Ruff check and
format pass; migration upgrade→downgrade→upgrade and the single applied head
`e4b5c6d7e8f9` pass; regenerated OpenAPI/TypeScript contracts are byte-stable;
web lint, strict typecheck, and all 375 unit tests pass. The production build
compiled, typechecked, and generated all 93 pages before the known Windows
standalone symlink `EPERM` tail; a Linux builder workaround was inconclusive.
The focused registration browser journey passes at desktop and 390px widths,
and broad Playwright is 11/15 with four unrelated stale-flow failures. The
monolithic API suite produced no report within 13 minutes and is inconclusive.
Next priority remains the FR-2.2 controlled-correction/audit follow-up.

**Done - DhanaDhara DD logo exploration board
([PR #206](https://github.com/brollysolutions/client1/pull/206); brand design
document; completion coverage unchanged):** added one self-contained SVG board
with 12 original DD constructions across three visual families, six wordmark/font
directions, the current palette, a 16-96 px reduction lab, and a client-shortlist
area. The SVG parses with a `0 0 1800 2600` view box, exposes 12 labeled concept
groups and 12 reusable mark symbols, includes title/description metadata, and has
no scripts, inline event handlers, or remote asset references. Playwright renders
at 900 x 1300 and 450 x 650 were visually reviewed; the feature-tracking check
passes. Per the client's revised direction, application pages and runtime branding
remain unchanged, as do routes, APIs, contracts, authorization/RLS, data,
workflows, dependencies, and business-line behavior. Selection, trademark
clearance, and application integration remain follow-up work; the next product
priority remains the FR-2.2 controlled-correction/audit follow-up.

**Done — Starlette HTTP 422 deprecation cleanup
([PR #205](https://github.com/brollysolutions/client1/pull/205); maintenance;
completion coverage unchanged):** all 68 production references across 19 API
route/service modules now use Starlette's current
`HTTP_422_UNPROCESSABLE_CONTENT` name. Both names resolve to numeric 422, so
response codes, payloads, routes, OpenAPI, authorization/RLS, service behavior,
models, migrations, dependencies, and the web app are unchanged. A source-wide
AST regression guard prevents the deprecated identifier from returning.

Fresh evidence: the new guard failed first with all 68 offenders and now
passes; `app.main` imports with `StarletteDeprecationWarning` promoted to an
error; five focused system tests pass; Ruff check and format pass across 457
files; and Alembic reports the single head `d3a9b72c5e41`. The full API suite
was attempted for about 13 minutes but returned no report before clean
termination, so it is recorded as inconclusive rather than passed. Completion
coverage remains 99.4%, and the next priority remains the FR-2.2
controlled-correction/audit follow-up.

**Done — refreshed bundled artwork delivery for governed banners
([PR #204](https://github.com/brollysolutions/client1/pull/204);
FR-12.1-FR-12.3; completion coverage unchanged):** bundled template artwork
now carries its immutable database template version in the served URL, for
example `/banner-templates/financial_services/personal-loan.webp?v=1`. This
forces browsers, CDNs, and Next's image optimizer to request the refreshed
pixels instead of retaining an older response at the stable public path. The
same version-aware URL is returned by the Admin/Sub Admin template library and
the anonymous public-banner API, so existing approved campaigns and newly
authored banners use one delivery rule. Canonical uploaded template objects
remain unchanged because their object keys are already unique.

No artwork, category mapping, banner copy/status, approval workflow, upload
authority, API schema, generated contract, migration, RLS policy, dependency,
or business-line behavior changed. All 32 refreshed Financial Services and
Properties images remain the governed files delivered by the banners.

Fresh evidence: the regression test failed first against the unversioned URL;
the six-test banner catalogue suite and three focused PostgreSQL-backed Docker
API tests pass, as do Ruff check/format over all 456 API files, one Alembic head,
web lint, strict typecheck, the focused 23-test web set, and all 373 web tests.
Live browser checks on `/loans` and `/real-estate` observed versioned section
artwork requests returning HTTP 200. The production build compiled,
typechecked, and generated all 93 pages before the known Windows standalone
symlink `EPERM` tail; host-side builds also cannot resolve the Docker-only
`api` hostname. The broad Docker API suite was attempted but remained active
without a report for about 30 minutes and was terminated cleanly, so it is
recorded as incomplete rather than passed. Design, security, and diff review
found no actionable issue. The work is committed and published in PR #204.
Next priority: return to the highest-ranked incomplete feature.

**Done — Financial Services and Properties campaign-art composition refresh
([PR #203](https://github.com/brollysolutions/client1/pull/203); FR-12.1-FR-12.3;
completion coverage unchanged):** all 32 governed
section-banner templates (16 per placement) have been replaced with distinct,
text-free 1440x576 editorial WEBPs following the supplied composition system:
calm copy space on the left, environmental detail entering the middle, and the
category’s focal subject primarily on the right. Financial scenes now separate
personal, business, vehicle, education, funding, insurance, and card narratives;
property scenes distinguish individual subtypes, occupancy states, single and
plural category campaigns, land uses, offers, commercial property, and general
guidance. Homepage hero and 960x540 sponsor artwork are intentionally unchanged.

CMS artwork guidance now records the middle-flow requirement. The asset contract
also rejects ungoverned files and exact duplicate hashes, protecting both the
closed category catalogue and the no-unused/duplicate-media requirement. The
public visual ledger remains 127 files (81 SVG, 44 WEBP, 2 PNG), with zero exact
duplicate groups; all generated sources were normalized without carried source
metadata and the largest final banner is about 193 KB against the 2 MB limit.
No category, template row, upload authority, API, contract, migration, RLS rule,
or public rendering component changed.

Fresh evidence: dual visual contact-sheet review and final-WEBP inspection pass;
the focused two-test asset contract, web lint, strict typecheck, and all 373 web
tests pass. Branch-specific `/loans` SSR returned 200 from the isolated dev
server; the browser connector rejects non-default port 3001, so responsive
browser screenshots are recorded as unavailable rather than passed. Production
build compiled in 56 seconds, typechecked, and generated all 93 pages before the
known Windows standalone-symlink `EPERM` tail; host-side public fetches also
cannot resolve the Docker-only `api` hostname. Design review found no actionable
issue, and security and final diff reviews found no actionable defect. The work
is committed and published in PR #203. Next priority: return to the
highest-ranked incomplete feature.

**Done — sponsor spotlight, section scroll cue, and Loans category declutter
([PR #202](https://github.com/brollysolutions/client1/pull/202); FR-2.3,
FR-6.1; completion coverage unchanged):** The public
sponsor remains a single, clearly disclosed and non-autoplaying campaign, but
now uses a bordered inset spotlight stage, restrained transform/opacity accent,
and source-faithful sponsor-art composition. The governed 960x540 creative is
contained on phones and occupies exact 16:9 rails at tablet/desktop widths,
rather than being forced into a wider cover crop. No artwork, template,
Sub-Admin authority, API, RLS, migration, or generated contract changed.

Financial Services and Properties section banners now present one functional,
focusable two-chevron cue in their existing gap. It is a real `#page-overview`
anchor with scroll margin and a visible focus ring; the previous permanent-hero
cue is suppressed only when a section banner provides the new cue. All new
motion is transform/opacity-only and static under `prefers-reduced-motion`.
On Loans, only the descriptions below “Loans” and “Cards and insurance”, plus
their 11/5-product pills, were removed; product content and the section-level
supporting copy remain intact.

Fresh evidence: focused sponsor/carousel/product rendering tests and the full
web suite pass (52 files, 372 tests); web lint and strict typecheck pass. The
production build compiled, typechecked, and generated all 93 pages, then
failed in its known Windows standalone-symlink `EPERM` tail; host-side public
fetches also cannot resolve the Docker-only `api` hostname. Design, security,
and final diff review found no actionable issue. The branch is published as
`codex/20260819-113333-701-b-out-418-b-xact-25145`; next priority is the
highest-ranked incomplete feature in the implementation plan.

**Done — governed homepage sponsor themes and public banner presentation
refinement ([PR #201](https://github.com/brollysolutions/client1/pull/201);
FR-2.3, FR-12.1-FR-12.3; completion coverage unchanged):**
`codex/20260819-060544-reconnect-mcps` refines the existing sponsor
slot into the user-selected compact split composition: text-free artwork fills
the left panel and authored campaign copy/CTA occupies the right. The card is
152px on phones, 176px at tablet width, and 208px on desktop, retains the
explicit Sponsored disclosure and session-only dismiss, and is reused exactly
in the CMS preview. Six unique 960x540 WEBPs now cover generic sponsorship,
personal finance, business finance, cards/rewards, insurance/protection, and
verified property. The previous wide variants were replaced in place; the
public media ledger contains 44 governed banner WEBPs and 127 visual files in
total (81 SVG, 44 WEBP, 2 PNG), with zero exact duplicate groups.

Sub Admin authority is deliberately unchanged: authors can select an active
governed theme and write campaign copy, while platform Admins continue to
upload/version artwork and approve campaigns. Migration `d3a9b72c5e41` seeds
the five additional template rows and adds a placement-wide partial unique
index so all six categories still share exactly one LIVE sponsor slot. The
activation job locks that shared live scope and still requires a due
cross-theme replacement to name its incumbent. No endpoint, generated
contract, RLS policy, grant, dependency, personalization rule, or upload
validation changed.

The Financial Services and Properties carousels now use a responsive 224-520px
height with a 16-24px gap before the permanent hero. The newly introduced
section-banner scroll cue was removed after direct user feedback; pre-existing
page behavior outside that cue remains untouched. Production and preview
aspect guidance stays 1440x576 for those banners, while sponsor guidance is
960x540 for its left media panel.

Fresh evidence: migration upgrade, downgrade, and re-upgrade succeeded against
the already-migrated Docker dev database; Alembic reports the single head
`d3a9b72c5e41`. Seven focused Docker API catalog/public/scheduler tests pass,
including cross-theme uniqueness and named replacement. The 18 repository
tracking/migration tests pass; Ruff check/format pass across 456 API files; web
lint, strict typecheck, and all 370 unit tests pass. The production build
compiled, typechecked, and generated all 93 pages before the known Windows
standalone symlink `EPERM` tail; local API-hostname timeouts were handled by the
existing public fallbacks. Browser checks at desktop and phone widths covered
`/`, `/loans`, and `/real-estate`. `./scripts/verify.sh --ci` was attempted
twice, but its broad API phase did not return within the first one-hour command
window and the longer run became detached when user input arrived; neither run
is claimed as passed. Design, security, and final diff review found no
actionable issue. Residual operational note: artwork dimensions remain an Admin
CMS guidance/preview contract rather than a new server-side pixel-dimension
rejection rule.

**Done — cross-line banner and offer authoring no longer 500s (defect fix, no
requirement change):** creating any banner or offer with `business_line: "both"`
returned a 500. `ck_banners_business_line_content_audience` (and its offers
twin) deliberately allow cross-line content rows, but the services forward the
entity's own line into `services/audit_log.py::record`, and
`ck_audit_log_business_line_optional_operational` allows only a concrete line or
NULL — migration `a3b4c5d6e7f8` even asserted zero pre-existing `both` audit
rows. Every existing banner/offer test used a concrete line, so the path was
unexercised until the sponsor-ad work hit it.

Fixed in `record()` rather than at the ~40 call sites: an audit entry's line is
a SCOPE, so a cross-line action is recorded as line-neutral (NULL), which is the
honest value when neither line is true. The alternative is the same ternary
repeated at every caller with a 500 waiting behind whichever one is forgotten.
Operational tables are constrained to a concrete line in the database, so the
normalization cannot mask a mis-scoped operational row, and the Admin read
filter was already typed `Literal["loans", "real_estate"] | None`, so no
read-side change was needed. No schema, contract, RLS or endpoint change.

Fresh evidence: both new tests were confirmed RED against the unfixed code and
green after (a unit test asserting `both` is stored as NULL and a concrete line
is untouched, plus an end-to-end test authoring a cross-line banner through the
real API). Ruff check and format pass across 455 files; 137 audit / banner /
offer / classification-contract tests and a further 36 admin-suite tests that
write audit rows all pass.

**Done — homepage sponsor ad slot (FR-2.3, FR-12.1; extends already-Complete
requirements, so completion coverage is unchanged):** `feat/homepage-ad-strip`
adds a sponsored ad above the Home page hero as a full-bleed leaderboard band:
creative flush to the leading edge, the sponsor's copy beside it, the CTA at the
trailing edge, a "Sponsored" disclosure and a session-only dismiss. The same
pass makes the homepage hero carousel itself full-bleed and full-screen — the
`hero` variant, whose only caller is the homepage, now fills the viewport below
the sticky header instead of rendering a centred peek-coverflow card, with the
peek blur removed, arrows pinned to the container edges (hidden at phone width,
where they sat on the headline) and dots overlaid on the slide rather than
adding a strip beneath it. `/loans` and `/real-estate` are unaffected: they use the
`section` variant. It is a fourth value on
the existing `banner_placement` enum (`homepage_ad`), so Sub Admin authoring,
the Admin approval gate, the activation scheduler, RLS, audit and the governed
artwork catalogue are all inherited: no new table, endpoint, policy, grant or
dependency.

**One sponsor at a time, with the next queued behind it.** The placement seeds
exactly one category key (`sponsor`), which turns
`uq_banners_live_placement_category` into a database guarantee of single
occupancy rather than a convention; the successor uses the existing replacement
flow (`replaces_banner_id`, promoted by `cms_activation` at its `starts_at`,
which refuses to displace a banner the newcomer does not name). The public cap
for this placement is 1 rather than 7, and because nothing rotates the renderer
is a plain component with no carousel, autoplay or arrows.

Privacy posture is unchanged and deliberate: no third-party ad script, no
impression or click beacon, and the dismissal lives in React state only —
`app/(public)/privacy/page.tsx` publishes "We do not use advertising or
tracking cookies", and the announcement bar is the precedent for session-only
dismissal. Ad CTAs stay same-origin; the `isSafeLocalHref` guard was not
touched. Sponsors cannot be linked to a property listing, because
`property_category_matches_campaign` falls through to `False` for this
placement — pinned by a test so it cannot open silently.

The migration adds the enum label inside `op.get_context().autocommit_block()`
before seeding the template row that references it. Without that block it would
pass on a fresh database and fail on every existing one (PostgreSQL forbids
using a label added by the same transaction, except for a type created there,
which is exactly the path CI takes) — so **a green CI run is not evidence for
this migration**. Fresh evidence: applied to the already-migrated dev database,
the label and seed verified, downgrade removed exactly the seeded row,
re-upgrade clean, single head `c2f8a91b4d73`. Ruff check and format pass across
455 files; 69 focused banner API/RLS/catalog tests and 33
route-authorization/RLS-coverage/scheduler tests pass, including new coverage
that a second concurrent live sponsor raises an integrity error while an
approved successor is withheld from visitors, that `?placement=dashboard` still
422s, and that the placement forces no business line. Regenerated contracts
contain only the two expected additions. Web lint, strict typecheck and all 367
unit tests pass. Browser verification at 1440px and 390px covered the image-left/content-right
layout, the disclosure, the dismiss and the hero returning flush beneath it.

Four latent traps were closed while passing through: `CATEGORIES_BY_PLACEMENT`
now fails at import if a placement is missing (it was indexed with `[]`),
`PUBLIC_BANNERS_LIMIT_BY_PLACEMENT` is derived over the enum (a missing entry
was a 500 on an anonymous route), the CMS placement list is a
`Record<Placement, …>` so tsc catches an omission instead of silently hiding a
placement from authors, and the artwork-size test uses an explicit
per-placement map rather than a ternary that dropped new placements into the
wrong size band.

**Done — public offers strip removal and navbar/section polish (public UI, no
requirement change):** on
`claude/20260818-195255-1-remove-liveoffers-entire-section-as-if`, per direct
user instruction the "Live offers / Offers running right now" strip is removed
from `/loans` and `/real-estate`: public promotional offers will be carried by
Sub Admin banner campaigns, so the strip and its supporting modules
(`components/offer-strip.tsx`, `lib/offers.ts`, `lib/public-offers.ts`, plus
their three test files) are deleted with no remaining consumers. The anonymous
`GET /api/v1/public/offers` endpoint and all authenticated Client offer
surfaces are unchanged. The desktop navbar's "Financial Services" and
"Properties" triggers now navigate to their pages on pointer click while the
mega-panel keeps opening on hover; keyboard activation (`event.detail === 0`)
still opens the panel so dropdown items remain keyboard-reachable. The /loans
products heading reads "Explore our financial services" with the eyebrow
removed (the `productsEyebrow` prop is deleted as dead code), and the Credit
Cards feature card drops its "In the spotlight" chip. Fresh evidence: web
ESLint, strict typecheck, and all 361 unit tests pass; the production build
compiles, typechecks, and generates all 93 pages before the known Windows
standalone `EPERM` symlink failure. Live browser checks verified all four
changes on the dev stack; the only console errors are pre-existing local
dev-data artifacts (homepage-closing content-block timeout and three MinIO
test-listing image-proxy 500s).

**Done — /loans "Explore our services" redesign (public UI, no requirement
change):** on `feat/loans-services-redesign`, all 16 product-card
illustrations were redrawn as one cohesive real-color family (shared
halo/shadow/sparkle scaffold; leather browns, note greens, terracotta roofs,
and gold rupee accents), replacing a first all-blue duotone pass the user
rejected mid-review. The section now carries an eyebrow/subheading header,
per-band intro copy with an accent bar and product-count chip, and refined
card hover states. The "Cards and insurance" band shows its four insurance
products in one row with Credit Cards as a full-width spotlight card at sm+
that collapses to a standard stacked product card on phones, per user
feedback; the "Why people trust us" content moved from inside that band to
the section-level `TrustStrip` below the whole grid (`ProductBand.trust`
retired; `ProductPage.productsTrust` and `ProductBand.featureProductId`
added). A real alignment defect was fixed: the Home Loan card's empty legacy
`property-loan` anchor span was a child of the Card's `gap-6` flex column and
pushed that card's illustration 24px below its siblings; anchor spans are now
absolutely positioned. The offers strip already returned `null` with no
matching live offers — behavior confirmed and locked by a new
`components/offer-strip.test.tsx` (the explicit namespace React imports added
to `offer-strip.tsx`/`lead-dialog.tsx` only serve the vitest classic-JSX
setup, matching `hero-carousel.tsx`). No route, API, contract, migration, or
RLS change. A same-PR follow-up brings the same visual language into both
desktop mega-menus: Financial Services dropdown items reuse their product's
spot illustration as a 48x36 tint-tile thumbnail (one art source for menu and
page), and the Properties dropdown gets nine purpose-drawn 96x72 subtype
miniatures under `public/illustrations/menu/properties/` because the catalog
landscape scenes are unreadable at thumbnail size. The `NavChild`/
`FinancialServiceLink` types gain an optional `illustration`; the mega-menu
renderer falls back to the Lucide icon when it is absent, and the mobile
drawer deliberately keeps Lucide icons (illustrations stay lg+ only). Menu
tests now assert every dropdown item's thumbnail exists on disk. Fresh
evidence: web ESLint, strict typecheck, and all 392 unit tests pass; the
production build compiles, typechecks, and generates all 93 pages before the
known Windows standalone `EPERM` symlink failure. Live browser checks at
1440px and 390px against the running dev stack verified band layout,
illustration fidelity and alignment, spotlight/stacked credit-card behavior,
anchors, trust strip placement, the live offers strip, and both mega-menus
rendering all 25 thumbnails; the only console error is the pre-existing
missing `homepage-closing` content block 404 in the local dev database.

**Done — property-backed public banners, property taxonomy, and full-bleed
carousel polish:** `feat/starter-banner-ctas`
([PR #195](https://github.com/brollysolutions/client1/pull/195)) preserves the
completed FR-12 authoring/Admin-approval lifecycle while adding a validated
active-property relationship for public Homepage/Properties campaigns. Public
projection now derives the same-origin enquiry destination, managed media, and
gold RERA VERIFIED badge from the approved listing and suppresses inactive
linked properties. Property intake, public filtering, and the desktop/mobile
navigation share the nine-value taxonomy; the desktop menu presents
Residential, Plots, and Commercial in one three-column row. Properties
campaigns use nine distinct, visually reviewed 1440×576 WebP assets with no
people; legacy listings and broad-category campaign edits remain compatible.
The shared carousel now rotates after five idle seconds without a visible
pause/resume control, keeps reduced-motion and hover/focus safeguards, removes
the Homepage dark scrim, and renders Financial Services/Properties full-bleed,
flush to the header and following hero, with edge chevrons and no dots.

Fresh evidence: the 113-test affected API integration set and 11-test banner
RLS suite are green, followed by a green two-test subtype-cap rerun; Ruff check
and format pass across 454 API files; Alembic is applied at the single head
`a178bb90cc12`; regenerated OpenAPI and TypeScript contracts are byte-identical.
Web lint, strict typecheck, all 386 unit tests, and the Linux production build
(all 93 pages) pass. Live desktop and 390px browser checks verified header/hero
adjacency, full-width sizing, five-second autoplay, controls, the three equal
dropdown columns, and responsive layout; all nine raster assets were inspected
for subtype fidelity and absence of people. The broad Playwright suite passed
9/14; its five failures are pre-existing flows outside this change (login
fixture, unrelated Admin search, referral-rules form assumption, loan-offers
heading, and a loan-media registration password rejected for containing the
mobile number). Security, design, and complete-diff review found and fixed the
only authoring defect (an optional property selection could not be cleared) and
found no remaining actionable issue. Requirement completion is unchanged; the
next priority returns to the FR-2.2 controlled-correction/audit backlog.

**Done — dev-stack `web` cold-start SSR fetch timeouts against `api` (dev
tooling, no requirement change):** `docker-compose.yml`'s `web` service
depended on `api` with the plain list form (`depends_on: - api`), which only
waits for the `api` container process to start, not for its healthcheck to
pass. `api`'s own healthcheck carries a 90s `start_period` specifically
because cold start runs `alembic upgrade head` (90 migrations) before
`uvicorn` binds the port (see the healthcheck `start_period` entry below) —
so on a full cold `docker compose up`, `web`'s Server Components began
firing SSR fetches at `http://api:8000` (`lib/api/server.ts`'s
`serverFetchJson`, 5s `AbortSignal.timeout`) before `api` was reachable at
all. Some raced through while others — e.g. the homepage's
`content-blocks/homepage-closing` lookup — hit the client-side timeout and
logged `serverFetchJson.network_error`, reproduced live in this session's
container logs. `scheduler` already avoided this with a hard `api:
condition: service_healthy` dependency; `web` was the one service still
using the start-only form. Fixed by moving `web`'s `api` dependency to
`condition: service_healthy`, matching `scheduler`. No application code,
route, contract, migration, or RLS change — `docker-compose.yml` only.
Fresh evidence: `docker compose config` validates; a full cold `down` + `up
-d` of the whole stack (`docker-compose.yml` + `docker-compose.dev.yml`, the
documented dev-overlay invocation in `scripts/init-dev.sh`) shows `api`
reach `Healthy` before `web`/`scheduler` begin `Starting` in the compose
event log, and `web`'s logs contain zero `serverFetchJson` timeout/network
errors across the cold boot (`grep -i "timeout\|error\|abort"` on the fresh
container log: no matches). One separate, pre-existing, dev-only artifact is
out of scope for a code fix: `next dev --turbopack`'s on-demand first
compile of a route (observed 65.7s for `/`) can still push a single
first-ever SSR fetch past the 5s timeout while the event loop is busy
compiling; the page still returns `200`, the affected section simply
doesn't render (the module's documented "never throw" contract), the very
next request succeeds in well under a second, and `next build`'s production
output has no on-demand compile step, so this cannot occur outside `next
dev`.

**Done — web `nanoid` audit patch (dependency security, no requirement
change):** CI's `pnpm audit --prod --audit-level high` (`.github/workflows/security.yml`)
failed on a high-severity `nanoid` advisory (GHSA-2v37-7h3g-55p8: custom
generators can loop indefinitely when size is zero; patched `>=3.3.18`),
reached transitively via `next > postcss > nanoid` and
`nuqs > next > postcss > nanoid`. The repo already pins `postcss` directly to
`>=8.5.10` in `apps/web/package.json`, and `postcss@8.5.23`'s own
`nanoid ^3.3.16` range already permitted the patched `3.3.18` — the lockfile
simply hadn't picked it up. `pnpm update nanoid` in `apps/web` bumped the
single deduped `nanoid` resolution `3.3.16` → `3.3.18` in
`apps/web/pnpm-lock.yaml`; pnpm's re-resolution incidentally also picked up
in-range `postcss` `8.5.23` → `8.5.26` and `rollup` `4.62.2` → `4.62.4` (both
transitive, both satisfy their dependents' existing semver ranges — no
`package.json` range changed). No application code, route, or contract
changed. Fresh evidence: `pnpm audit --prod --audit-level high` now reports
no known vulnerabilities; web lint and strict typecheck pass; all 347 unit
tests pass; the production build generates all 93 pages before the known
Windows standalone `EPERM` symlink trace-copy failure (pre-existing, present
before this change, Docker/Linux CI-only path unaffected).

**Done — [PR #190](https://github.com/brollysolutions/client1/pull/190) —
dev-stack api healthcheck start_period widened (dev tooling, no
requirement change):** local `docker compose up` intermittently aborted
`scheduler` mid-startup with `dependency failed to start: container
client1-api-1 is unhealthy`, leaving it stuck in `Created` even though `api`
recovered seconds later. Root cause: `api`'s healthcheck window (20s
`start_period` + 5 retries × 15s `interval` = 95s total grace) was tighter
than the cold-start path — `uv run alembic upgrade head` against 90
migrations, then FastAPI boot — regularly takes; `api` got marked unhealthy
once during that window, and `scheduler` (which has a hard `api: condition:
service_healthy` dependency) evaluates that condition only once during
`docker compose up` and does not retry after the dependency later recovers.
Only `docker-compose.yml`'s `api.healthcheck.start_period` changed, 20s →
90s; `interval`/`timeout`/`retries` (steady-state failure detection) are
unchanged. No application code, route, contract, migration, or RLS change.
Fresh evidence: `docker compose config` validates; a full cold
`down` + `up -d` of the whole stack (`postgres`, `pgbouncer`, `redis`,
`minio`, `clamav`, `api`, `scheduler`, `web`) completed in ~4m41s with every
service, including `scheduler`, reaching `healthy`/`Started` — the prior
failure mode did not reproduce.

**Done — public navbar label broadened (copy change, no requirement change):**
the public header's `Loans` entry is now `Financial Services`. The `/loans` page
already carries the whole consumer-finance line — the five loan products plus
the `credit-cards` and `insurance` cards in `apps/web/lib/products.ts`, both
live anchor targets — so the old label under-described the destination. Only
`apps/web/components/navbars/nav-items.ts` changed; the desktop header and
mobile drawer both read that single config, and active-state matching keys off
`href`, which is unchanged. The route, sitemap entry, canonical URL, breadcrumb
JSON-LD, page metadata, and footer `Loans` column were deliberately left alone:
renaming an indexed public path costs SEO for no user-facing gain. Requirement
completion stays at 99.4%. Fresh evidence: a new
`components/navbars/nav-items.test.ts` (3 assertions, including that the
broadened label still resolves to the live `/loans` route — the drift a later
"consistency" edit would introduce), plus web lint, strict typecheck, and all
347 web unit tests pass after merging the PR #188 coverage gates from `main`.
The production build compiles and generates all 93 pages before the known
Windows standalone `EPERM` symlink failure. No Playwright run: the public header
has no e2e coverage today and this change adds no user journey to cover.

**Done — [PR #188](https://github.com/brollysolutions/client1/pull/188) — executable
coverage gates (engineering hygiene, no requirement change):**
four security invariants that previously depended on someone remembering to
write a per-feature test are now enumerated and enforced. New route
authorization coverage asserts that each of the 232 routes either reaches
`get_current_user` — the only thing that runs `SET LOCAL ROLE api_user` and
turns RLS on — or appears in a 28-entry reviewed public allowlist. New schema
coverage asserts RLS is enabled on all 49 tables, declares the two zero-policy
deny-all cursor tables, and asserts `api_user` holds neither SUPERUSER nor
BYPASSRLS. On the web side, middleware-matcher coverage checks all 53 `(app)`
pages against the real `config.matcher`, and a client-env test rejects
secret-shaped `NEXT_PUBLIC_*` names and server-only env reads inside
`"use client"` modules. `scripts/check_migration_rls.py` fails a staged or
pull-request migration that creates a table without RLS. No route, contract,
migration, policy, or user-visible behavior changed, so requirement completion
stays at 99.4%. Fresh evidence: 8 new API tests pass in the API container
against the live schema, 6 new web tests and all 338 existing web unit tests
pass, 11 new plus 6 existing script unit tests pass, and every new assertion was
mutation-tested red before acceptance. The API integration suite cannot run on
this Windows host at all (the `greenlet` DLL fails to load and the database
hostname is Docker-internal), so API tests were executed inside
`client1-api-1`. The full API suite completed there at **13 failed, 1665
passed** in 38 minutes. Six of those failures pass when their file is run alone
(cross-test ordering and the shared Redis that `conftest.py` documents as never
flushed). The other seven also reproduce alone — a run in which pytest collects
only that one file and never imports the two test files added here, which is
what rules this change out as the cause; they trace to accumulated rows in this
long-lived dev container's database, such as
`test_loan_types_returns_seeded_labels` expecting the seeded `Personal Loan`
label that test-created loan types have displaced. CI provisions a fresh
database, so these are not expected to reproduce there, but that is a
prediction rather than evidence and needs confirming on the pull request.

**Done — [PR #184](https://github.com/brollysolutions/client1/pull/184) — Sub Admin CMS workspace redesign:** the Sub Admin home now presents a 310px matched "Waiting on Admin"/referral-payout row and a filtered full-screen approval workspace. Referral rules, banners, offers, and website content now provide summary metrics, bounded local filters and paging over already-authorized records, full-screen create/edit lifecycle workspaces, and discard confirmation. Banners and offers preview their public and authenticated-dashboard presentations; website content has an escaped plain-text public preview plus a placement/lifecycle guide. Existing API/RLS authorization, business-line isolation, audience grammar, banner approval, offer/content lifecycle, safe-link rules, and Admin-only payout execution remain unchanged, so requirement completion stays at 99.4%. Fresh evidence: lint, strict typecheck, all 337 web unit tests, the existing five-route Sub Admin authoring browser test, and a new live-stack four-workspace/guide Playwright journey pass. The production build compiles, validates types, and generates all 93 pages before the known Windows standalone `EPERM` symlink failure; host-side public fetches cannot resolve the Docker-only `api` hostname. Security and maintainer review found no actionable defect.

## Purpose and authority

This file answers what is implemented and what remains against the 79 active
functional requirements. The supplied SRS v1.2 contains 80 historical
requirements, but CS-010 removes FR-18.2 Map/GMB integration from the product
scope. This ledger is derived from current
code, migrations, tests, recent history, and
[`current-implementation-state.md`](current-implementation-state.md). It does
not rewrite or replace the approved SRS or feature list.

Status meanings:

- **Complete**: the current repository has end-to-end implementation and
  relevant automated evidence for the requirement, subject to normal release
  verification.
- **Partial**: a usable slice exists, but at least one material part of the
  requirement is absent.
- **Not started**: no implementation satisfying the requirement was found.

This is code-coverage status, not a production-readiness or deployment claim.
Manual acceptance testing, infrastructure readiness, operational runbooks, and
live-provider configuration are assessed separately.

## Completion snapshot

| Measure | Result |
| --- | ---: |
| Complete requirements | 79 / 79 (100%) |
| Partial requirements | 0 / 79 (0%) |
| Not-started requirements | 0 / 79 (0%) |
| Weighted implementation coverage | **100.0%** |

Weighted coverage gives each Complete item 1 point and each Partial item 0.5
points: `79 / 79 = 100%`, reported as **100.0%**. The weighting is a planning aid, not
an estimate of calendar time: a single security-sensitive gap can require more
work than several completed UI requirements.

## Current work

**Delivered - dev droplet serves the production web build** via
[#352](https://github.com/brollysolutions/client1/pull/352) (direct user request; infrastructure only, no
requirement or completion-percentage change). The droplet's web container ran
`next dev`, so page-speed results there were not representative. The droplet
overlay now builds the web production image and Caddy compresses responses.
Evidence: `scripts/tests/test_dev_droplet.py` (10 tests) passes; deployed
2026-11-15 at `1454770`; Lighthouse homepage medians (3 runs/device) mobile
perf 83 / LCP 3.2 s (was 33-53 / ~17 s), desktop perf 100 / LCP 0.69 s; full
before/after table on PR #352.

**In progress - Admin and Sub Admin dashboard UI overhaul, phase 4 of 9** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): agent applications and the
operational account directory.

Agent applications moves onto the shared table and the workspace dialog. Its
four KYC documents were a list of download links; they now render as inline
previews, because a photo and an Aadhaar scan are what the decision is actually
made on. The lazy per-open detail fetch is unchanged - presigned URLs expire in
about five minutes, so they cannot be baked into the list. The queue also gains
a status filter: `GET /api/v1/admin/agents` hardcoded `status = pending`, making
the queue a one-way door with no way to look back at what had been decided. The
parameter defaults to `pending`, so omitting it preserves the old behavior, and
takes an explicit `all` member rather than an empty string, which FastAPI
validates against the Literal and rejects.

The operational account directory had exactly one filter: a "Search this page"
box that narrowed only the 25 already-fetched rows, so an account on page three
was unreachable from page one. `GET /api/v1/admin/users` now accepts `search`,
`status`, `role`, `business_line`, `created_from`, `created_to` and
`never_logged_in`, all applied in the query so `total` stays correct for paging.
`role` and `business_line` are EXISTS subqueries against the profile tables, not
joins, so a user holding several profiles is still counted once. Search covers
name, mobile and email only - the columns an Admin has in hand when someone
contacts support - and runs against the stored values, so a soft-deleted account
cannot be found by a mobile that has already been tombstoned. The panel is
rebuilt on the shared table with a sign-in-history filter and real pagination;
its rows stay non-clickable because suspend/reactivate is the only thing to do
with an account here, and a whole-row target would be a lie.

The generated OpenAPI spec and typed client are regenerated for the new query
parameters. No response model, migration, auth, RLS, or business-line behavior
changed.

Evidence: all 499 web unit tests, web lint, and web typecheck pass. 20 agent and
30 admin-user API tests pass against Postgres, including new coverage for the
agent status filter and for server-side user filtering, `total` correctness, and
422 on an invalid status. API Ruff check and format pass.

**In progress - Admin and Sub Admin dashboard UI overhaul, phase 3 of 9** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): listing approvals, support tickets,
and document verification.

Listing approvals moves from `features/real-estate/review-queue-view.tsx` to
`features/admin/listing-approvals-view.tsx`. It was already an Admin console
reaching across for `admin-list-tools` through a relative `../admin/` import; the
submitting half of the same lifecycle stays under `features/real-estate/`. Its
review is the richest in the codebase — a presigned media grid, the 360 panorama
viewer, reviewer documents, the RERA registry sub-review and subtype detail — and
now renders in the full-screen workspace dialog with the media on one side and
the decision controls on the other instead of stacked in a `max-w-3xl` column.
The approve gate is unchanged (RERA settled and every media asset `ready`) but
the reason it is blocked is now stated beside the button rather than hidden in a
`title` attribute. The 5-second media poll and per-asset URL minting are
unchanged.

Support tickets was the only admin queue with no search, no date range and no
pagination. It gains all three plus a category filter — a field the record always
carried and nothing exposed — and now passes `status` to the API. The client
wrapper and the route have always accepted that parameter; the hook simply never
sent it, so the console fetched every ticket ever raised and filtered them in the
browser. The embedded mobile-change queue keeps its own tinted panel: it is a
distinct queue with its own statuses, not a section of the ticket list.

Document verification keeps its boolean model and its mandatory note on
un-verify. The two-level lead-then-subject card nesting becomes one sortable
table with search, review-state, source, business-line and upload-date filters,
and real pagination — `business_line` and `offset` were already supported by the
route, and the client wrapper was discarding the `total` needed to page. The
review itself moves into the workspace dialog, where each document renders inline
(image or PDF, with a download fallback) beside its own note and decision, so the
reviewer decides from the artefact rather than the filename. A verify-all action
covers the common case; there is deliberately no bulk counterpart for
un-verifying, because each one requires its own note.

No API contract, migration, auth, RLS, or business-line behavior changed.

Evidence: all 499 web unit tests, web lint, and web typecheck pass.

**In progress - Admin and Sub Admin dashboard UI overhaul, phase 2 of 9** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change): loan applications, property deals,
and vehicle arrangements rebuilt on the phase-1 primitives.

Three row-interaction models used to coexist across the admin queues, so whether
a row could be clicked was unanswerable by looking. Loan applications and
property deals expanded inline; vehicle arrangements had dead rows with side
buttons. All three now open a floating window, matching the queues that already
did. Loan applications and property deals use the full-screen workspace dialog
because their detail is a progress form plus submitted answers; vehicle
arrangements uses a centred panel that shows the arrangement read-only and
carries the transport form and cancel action, so the row is worth clicking even
when there is nothing to enter.

Each view moves from its own `max-w-5xl` wrapper and bare `<h1>` onto
`DashboardPage`/`DashboardHeader`/`DashboardPanel`, and from a `<ul>` of cards
onto `DataTable` with sortable columns. Filters move into the shared `FilterBar`,
which adds a business-line filter the records always carried but nothing exposed,
and vehicle arrangements gains sortable pickup ordering. Vehicle arrangements
was the one admin queue fetching inline in its component; the extracted
`use-admin-vehicle-arrangements` hook matches every sibling queue. Status pills
move onto `StatusBadge`, and the surfaced-but-unused `driver_mobile`,
`completed_at`, `cancelled_at` and `cancellation_reason` now appear in the detail
panel.

No API contract, migration, auth, RLS, or business-line behavior changed.

Evidence: all 499 web unit tests, web lint, and web typecheck pass. Loan
applications and property deals leave the form-surface registry because their
controls are now the shared filter bar; vehicle arrangements stays as a mutation
surface.

**In progress - Admin and Sub Admin dashboard UI overhaul, phase 1 of 9** on
`claude/20260827-admin-subadmin-ui-foundation` (direct user instruction; no
requirement or completion-percentage change). This phase is the shared
foundation the remaining eight are built on, plus the two app-wide affordance
corrections the user asked for.

Both staff home pages showed their approval queue two or three rows at a time.
That was never a data limit: each panel was pinned to a fixed height inside an
xl-only two-column row. Admin's "Waiting on you" and Sub Admin's "Waiting on
Admin" are the same queue seen from the two ends of one approval, so they now
share one full-width `PendingReviewTable` whose rows are clickable and carry how
long each item has waited, with Operational load promoted above it as a
four-across strip. `admin_home._PENDING_QUEUE_LIMIT` rises 12 to 30 and
`sub_admin._PENDING_APPROVAL_LIMIT` 10 to 30 to match the space now available;
the counts rendered beside the queue were always uncapped and are unchanged.

Eyebrows are removed application-wide. `DashboardHeader` and `DashboardFormPage`
(where the prop was required) no longer accept one, and all 17 call sites plus
the public `ProductPage` hero and `TrustStrip` drop it. The 404 status code and
the broadcast composer's Step 1/Step 2 labels are kept: they share the visual
shape but carry information rather than decorate.

Close (X) controls had drifted into five treatments — an opacity fade, a tinted
fill, an off-token `bg-blue-50`, a bordered pill, and one bare `<button>` with no
styling. `components/ui/close-button.ts` now owns the single treatment: pointer
cursor, no border, no background in any state, and the icon turning
`--color-brand-cta` on hover. Applying it in `dialog.tsx` and `sheet.tsx` covers
roughly 135 call sites; the remaining one-offs were converted individually.

New `features/dashboard` primitives: `DataTable` (the clickable-row table proven
on the telecaller leads list, with controlled sorting and an automatic trailing
chevron), `FilterBar` (promoted from the CMS's `CmsFilterBar`, the most complete
of five near-identical copies), `StatusBadge`, `ListEmptyState`/
`ListLoadingState`/`ListPagination`, `useFilteredPage`, and the workspace dialog
moved out of `features/sub-admin` now that Admin uses it too. A shim keeps the
ten Sub Admin call sites compiling until those surfaces are rebuilt in phase 9.
`lib/format.ts` gains the `formatDate` that six views each kept a private copy
of, plus `formatAge`.

No API contract, migration, auth, RLS, or business-line behavior changed.

Evidence: all 499 web unit tests, web lint, and web typecheck pass; the 18 admin
and sub-admin home API tests pass against a migrated Postgres and cover the
raised queue cap; API Ruff check and format pass. Browser verification is
deferred to the end of the sequence because the running compose stack serves the
main checkout rather than this worktree.

**Done - application-wide form validation consistency** on
`codex/20260826-231901-add-validation-for-all-form-fields-anywher`
([PR #241](https://github.com/brollysolutions/client1/pull/241); direct user
instruction; no requirement or completion-percentage change): all
113 non-primitive input-bearing web surfaces are now explicitly registered as
mutation, filter, calculator, or composite surfaces. The structural Vitest scan
covers standard/native fields plus command-search, searchable-select, slider,
switch, and toggle controls and fails when a future surface lacks a decision.

The implementation adds dependency-free typed text/email/E.164/numeric/date/
PII-free validators, one accessible `FieldError`/required indicator, bounded
filter normalization, first-invalid focus, and allowlisted FastAPI 422 field
issues. The API client caps and sanitizes locations/messages and deliberately
never carries Pydantic's rejected `input`; callers may map only named server
locations to local fields. Profile/registration, support, Admin provisioning,
banks, broadcasts, approvals/rejections, payout creation and manual cheque
actions, provider offers, mobile-change review, vehicle arrangements, employee/
telecaller outcomes, loan/property progress, Sub Admin CMS create/edit forms,
and public/dash filters now expose bounded input and accessible inline errors
instead of silent disabled-submit or toast-only failure. Existing strong auth,
agent application, property submission, uploads, and role workflows were
audited and retained rather than duplicated.

The dynamic Financial Product renderer mirrors the authoritative Pydantic
schema for form topology, canonical `requested_amount`, choice membership,
conditional order, text/array cardinality, PIN/mobile/currency/integer/date/DOB
rules, and travel date ordering. Shared payout-destination validation is reused
by generic, commission, referral, and cashback payout dialogs without changing
the strict rupee-to-paise conversion or idempotency-key lifecycle. Filters and
calculators cap text/numeric ranges and reject NaN without turning optional
exploration controls into required fields. Upload MIME/size/count checks remain
fail-closed on both existing client hooks and the server.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 499 Vitest tests in
78 files pass, including 42 focused validation/API/payout/dynamic/coverage
tests. `pnpm build` compiled, typechecked, and generated 93/93 pages before the
repository's established Windows standalone packaging failure (`EPERM` while
creating `.next/standalone` symlinks). Against a local web server, two mocked
registration/profile/lead Playwright scenarios pass. Three public Financial
Services scenarios could not obtain catalogue data because the Docker-only
`api` hostname was unavailable; the first also encounters the pre-existing
strict-locator duplicate of the page heading. Those failures are environment/
baseline evidence, not changed-path validation regressions.

The repository wrapper passed seven feature-tracking tests, eleven migration/
RLS tests, API Ruff and format checks; `uv run alembic heads` reports the sole
`73f4c2a91d6e` head. The aggregate API suite reached 24% after a long stream of
service-dependent skips, then one existing coverage failure and cascading
fixture errors made it inconclusive. `uv run pytest -q --lf -x` isolates the
unchanged failure: `test_every_mapped_table_has_an_admin_coverage_decision`
reports `financial_product_provider_offers` missing from
`ADMIN_OPERATIONAL_COVERAGE`. No API file changed in this slice.

Security review found no new authorization or data boundary: no API, contract,
migration, auth, RLS, business-line, or dependency change; rejected values and
PII/KYC are not echoed; payout server gates/idempotency and upload validation
remain authoritative. Design/accessibility review fixed scoped error focus,
combobox required semantics, inline CMS edit errors, and invalid multiselect
ARIA; maintainer diff review found no remaining change-owned issue. The next
priority returns to the queued FR-2.2 approved-listing correction and seven
append-only audit-event families.

**Done - [PR #233](https://github.com/brollysolutions/client1/pull/233) - Real-estate
dashboard search-bar redesign: shared animated omnibox, Explore's "Browse by
property type" strip removed, Home's category pills become illustrated cards
(direct user-reported UI change; no requirement or completion-percentage
change):** follow-up to PR #232, filed once it was live in the browser. Three
requests, plus a fourth found mid-review: (1) remove Explore's "Browse by
property type" grid; (2) give Home's quick-search field a nicer, animated
design, reused identically everywhere the property search bar appears; (3)
replace Home's category pill buttons with illustrated cards; (4) the user
noticed Home's search showed no location/property suggestions while Explore's
did, and asked for that gap closed too as part of the same consistency ask.

A new `features/real-estate/search-field-chrome.tsx` is now the single visual/
animation source for every property search field: `SEARCH_FIELD_SHELL_CLASS`
(hover lift, a focus-triggered glow, and a `.search-field-shell` CSS class in
`globals.css` that sweeps a soft diagonal sheen across the field's own
`background-position` while it holds focus -- plain CSS because Tailwind has
no utility for animating that property), `SearchFieldIcon` (a tinted badge
that fills solid and pops on focus-within), and shared clear-button/Search-
button motion classes. Both `PropertySearchBar`'s omnibox (Explore, category
pages, Bookmarks) and Home's quick search now render through this one module
instead of each carrying its own container styling.

A new `features/real-estate/property-suggestions.tsx` extracts the
"what matches this query" derivation (`useSuggestionMatches`) and the grouped
Localities/Cities/PIN codes/Property types/Properties popover
(`SuggestionsList`) that previously lived only inside `PropertySearchBar`, so
`PropertySearchBar` itself is refactored to consume the shared module (no
behavior change there -- same matching, same limits, same groups) and Home's
quick search gains the identical popover for the first time. Home has no
filter state or results grid of its own, so picking a suggestion there hands
off straight to `/dashboard/explore?<facet>=<value>` (`locality=`, `city=`,
`pincode=`, `subtypes=`, or `q=`, matching the exact nuqs keys
`use-property-filters.ts` reads) instead of setting a local filter. This means
Home now calls `useProperties()` again -- solely to build the suggestion
index; `loading`/`error` are deliberately left unread, the same tradeoff
already established for `dashboard-property-detail.tsx`'s parallel catalog
fetch, so a slow or failing fetch only leaves suggestions empty and can never
gate or break Home's own personal-status content. Home still renders no
results grid, filters, or live category counts -- that richness stays on
Explore.

`RE_CATEGORIES` (`lib/real-estate.ts`) gained an `illustration` field, reusing
the existing purpose-drawn per-subtype mega-menu SVGs
(`public/illustrations/menu/properties/*.svg`, already used by
`components/navbars/properties-menu.ts`) rather than commissioning new art --
one representative subtype standing in for a category with more than one
(`gated_community_apartment` for Apartments, `unlocked_space` for Commercial).
Home's category section now renders `ExploreArtCard` (the illustration-led
card already established on the loans-line Explore hub) instead of pill
`<Link>`s, still with no live counts and no active/selected state (pure
navigation, matching the design PR #232 already set for this section).

`CategoryStrip` (Explore's "Browse by property type" grid, plus its test) is
deleted outright rather than left in place unused. Removing it with no
replacement would have silently reintroduced the exact defect PR #231 fixed:
`property-row.tsx` returned `null` for a category with zero listings, so
`houses`/`commercial` (0 active rows each against apartments' hundreds)
vanished from Explore with no trace -- `CategoryStrip` was the workaround that
kept them reachable from outside. Instead, `PropertyRow` itself now renders a
"No listings yet." state with a "Browse {category}" link for a zero-count
category, so every category stays reachable directly from Explore's own
per-category rows with no separate grid above them.
`features/dashboard/explore-line-switch.tsx`'s `RealEstateHub` passes each
category's `/dashboard/explore/{key}` href through for this.

`components/ui/input.tsx`'s `Input` gained explicit `ref` forwarding (React
19's ref-as-prop -- no `forwardRef` wrapper needed, this repo runs React
19.2.7) so Home's new clear button can refocus the field after clearing,
mirroring `PropertySearchBar`'s pre-existing `inputRef` pattern; no other
`Input` consumer passes a ref today, so this is purely additive.

Fresh evidence: `pnpm lint` and `pnpm typecheck` pass; all 447 web unit tests
across 70 files pass (up from 446/69 -- net of deleting `category-strip.tsx`'s
3-test file and adding `lib/real-estate.test.ts`, 2 tests guarding every
`RE_CATEGORIES` illustration file exists on disk, and
`features/real-estate/property-row.test.tsx`, 2 tests locking in the
zero-listing empty-state/reachability behavior). `pnpm build` compiled,
typechecked, and generated all 93 pages before the same pre-existing
Windows-host `EPERM` standalone-symlink failure recorded elsewhere in this
document.

Live browser verification via Playwright MCP against the restarted
`client1-web-1` container, logged in as the seeded demo Client account
("Charan Client"): Home's search field renders the new animated shell and
icon; typing a real seeded locality opens the same grouped suggestion popover
Explore's omnibox shows, and clicking the "Baner" locality suggestion
navigates straight to `/dashboard/explore?locality=Baner` with the "Baner"
filter chip and 5 matching properties already applied -- confirming the
hand-off, not just the visuals. Home's "Browse by property type" section
renders as illustrated `ExploreArtCard`s (Residential Houses, Apartments,
Villas, Plots and Land, Commercial), each linking into its category page.
`/dashboard/explore`'s idle state shows no "Browse by property type" heading
anywhere on the page; its two zero-count categories in the seeded data
(Residential Houses, Commercial) each render their own "No listings yet."
message with a working "Browse {category}" link, confirming reachability
survived the strip's removal. No console errors beyond the pre-existing,
unrelated `next/image` LCP-priority hint and MinIO image-proxy noise already
present before this change.

`pnpm exec playwright test e2e/dashboard-navigation.spec.ts -g "Client can
search locations manually across dashboard property surfaces"` passes (48.7s)
on a warm run. A first attempt, run immediately after a container restart,
failed on the default 5-second `toHaveURL` assertion timeout after clicking
Home's Search button; the saved failure screenshot showed `/dashboard/explore`
already fully rendered with "Wakad Gardens" and "1 property found" -- the
navigation had in fact completed, just slower than the assertion's default
timeout during a cold Turbopack compile of the newly-touched route tree, the
same class of flake already documented elsewhere in this ledger for this exact
spec. The warm re-run confirms this was a timing artifact, not a functional
regression. That spec's locator for Home's field is updated from
`getByRole("textbox", ...)` to `getByRole("combobox", ...)`, since cmdk's
`CommandInput` (now used by Home too, not only Explore) exposes combobox
semantics rather than a plain textbox role -- a locator fix, not a behavior
change. The broader role-scenario suite in the same file was not re-run in
full, to conserve the shared dev stack's per-IP OTP registration quota
(`OTP_RATE_LIMIT_PER_IP`) for future work; none of its other scenarios touch
real-estate Home or Explore. `design-review` was not separately invoked this
pass; the specific design intent behind this change (one consistent animated
search chrome, illustrated category cards, preserved zero-count reachability)
was instead verified directly against the live app as described above. No
API, contract, migration, or RLS surface changed.

**Done - [PR #232](https://github.com/brollysolutions/client1/pull/232) - Real-estate Home/Explore differentiation (direct
user-reported UI change; no requirement or completion-percentage change):**
Home and Explore rendered as near-identical UI for a real-estate client --
same catalog fetch, same search bar, same category-browsing idle state --
because neither page had ever been given a distinct job. PR #223 moved the
real-estate Explore hub "unchanged" when loans Explore was redesigned, and PR
#231 (below) redesigned Home in isolation; neither pass asked what each page
should uniquely do.

Fixed by mirroring the loans line, which already solves this correctly (Home =
personal application-status table, Explore = catalog discovery hub). Rebuilt
`RealEstateHome` (`apps/web/features/real-estate/real-estate-home.tsx`) as a
personal "my property journey" status view: `MetricCard` summaries for
bookmarks/enquiries/site-visits (real, already-RLS-scoped APIs that already
back their own full dashboard pages), a compact quick-search `<form>` that
hands off to `/dashboard/explore?q=...` (same nuqs `q` key Explore already
reads) rather than re-implementing its omnibox/filter engine, and lightweight
category quick-link pills with no live counts. Home no longer fetches the
property catalog at all. Home's former catalog-browsing content
(`CategoryStrip` + one `PropertyRow` carousel per category) moved onto
Explore's idle state (`RealEstateHub` in
`apps/web/features/dashboard/explore-line-switch.tsx`), replacing its
lower-fidelity local `CategoryTile` grid and single arbitrary "Featured
properties" row. Extracted `useEnquiries`/`useSiteVisits` hooks (mirroring
`use-properties.ts`'s shape) out of `enquiries-view.tsx`/`site-visits-view.tsx`
so Home and their existing full-page views share one fetch implementation,
with `useSiteVisits` exposing `setSiteVisits` so the existing cancel-visit
optimistic update keeps working with zero behavior change (JSX in both view
files is otherwise untouched).

Found and fixed a real bug during browser verification, not just a test gap:
`MetricCard` renders `value` inside a `<p>` (`dashboard-ui.tsx`), and the
shared `Skeleton` component renders a `<div>` -- nesting a block element
inside a paragraph is invalid HTML. It broke hydration and, less obviously,
silently broke the quick-search form's click handler entirely (confirmed via
Playwright MCP: React DOM-nesting console errors appeared, then the Search
button stopped triggering navigation on every attempt until fixed). Fixed
with an inline `<span>`-based skeleton local to `real-estate-home.tsx`
instead of reusing the shared block-level one.

Fresh evidence: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (69 files, 446
tests, including new `use-site-visits.test.ts` covering the extracted
`nextUpcomingVisit` pure helper) all pass. Browser-verified end to end via
Playwright MCP against the live local stack after a `docker restart
client1-web-1`: `/dashboard` shows the personal status view with zero
bookmark/enquiry/site-visit counts and correct empty-state hints for a
freshly registered account, with no hydration errors; typing a locality into
the quick search and submitting lands on `/dashboard/explore?q=<value>` with
results already filtered by that query; `/dashboard/explore` independently
shows "Explore properties" with the category strip (live counts from real
seeded data) and per-category carousels, no console errors beyond
pre-existing, unrelated MinIO image-proxy 500s already present before this
change. The extended Playwright spec ("Client can search locations manually
across dashboard property surfaces", `e2e/dashboard-navigation.spec.ts`)
passes in isolation with a fresh OTP quota, covering this flow plus the PR
#231 subtype-facet filtering. The full spec's other failures in that same run
are the pre-existing `OTP_RATE_LIMIT_PER_IP=10` dev-environment exhaustion
already documented against PR #231 (registration itself fails before reaching
any page under test); one blocked test ("Client retains the redesigned Loans
and Real Estate workspaces") was inspected by hand and asserts nothing this
change touches. `pnpm build` was not re-run this pass -- no build-relevant
surface (routing, server components, config) was touched, and the pre-existing
Windows `output: "standalone"` symlink limitation is already documented
against PR #231 with no bearing on this diff. Untested at the unit level:
`use-enquiries.ts` (mechanical extraction, no new logic, same untested
precedent as `use-properties.ts`) and `RealEstateHome` itself (stateful,
context-dependent -- no `jsdom` dependency is installed in this repo to
support hook/DOM rendering tests, and adding one was judged out of scope for
a UI-focused change); both are covered by the e2e flow above instead. Ran
`design-review`: no blocking findings; two minor, deliberately-unfixed notes
(a CTA touch target that intentionally mirrors the existing `ApplyCta`
convention, and a section lacking a landmark `aria-label` while still having
a visible heading) recorded in the PR body.

**Done - [PR #231](https://github.com/brollysolutions/client1/pull/231) - Real-estate
client dashboard home rework (direct user-reported UI change; no requirement or
completion-percentage change):** the real-estate Client home now leads with
search instead of a promotional slot, filters follow the property taxonomy the
platform actually publishes, and every category stays discoverable.

Four defects were reported and confirmed against the running local stack before
any edit. First, the "Demo Real Estate workspace / Synthetic campaign for
checking property journeys / Explore properties" banner is not code: it is a
`seed_demo.py` row surfaced through the generic `PersonalizedPlacements` slot
that the loans Client home already dropped. Second, dashboard search and filters
knew only the five coarse `PropertyCategory` values, while the API, generated
contract, public nav, and per-category submit forms all carry nine
`PropertySubtype` values, and `mapProperty` already wrote `propertySubtype` onto
every `REListing` for the UI to ignore; per-category filtering was a single
`RESIDENTIAL_CATEGORIES` boolean. Third, `property-row.tsx` returns `null` for a
category with no listings, so `houses` and `commercial` (0 active rows each,
against apartments 288, villas 7, plots 1 in the local database) vanished from
the page with no trace. Fourth, `RECategory` was hand-declared in
`lib/real-estate.ts` and re-listed again in `use-property-filters.ts`, so a
backend category addition raised a compile error in `lib/properties.ts` but was
silent in both dashboard copies.

Implemented slice: the placement slot is removed from the real-estate Client
branch of `app/(app)/dashboard/page.tsx` (Agents keep theirs); `RECategory`,
`RESubtype`, `Furnishing`, and `ListingStatus` are now aliases of the generated
contract, and the nuqs parser tuples are built through an inference-based
`exhaustive<U>()` helper in `lib/property-facets.ts` that fails compilation and
names any contract value missing from a tuple; a `subtypes` facet runs through
`PropertyFilters`, `FACET_KEYS`, `filterListings`, the URL query state, the chip
row, and the omnibox; new `lib/property-facet-map.ts` replaces the residential
boolean with a per-category applicability map (plots drop bedrooms, furnishing,
and construction status; commercial drops only bedrooms; multi-select takes the
union) and withholds subtypes that are the sole subtype of their category, so no
two controls in one panel read "Villas" and return different counts; the filter
sheet is regrouped into an accordion whose collapsed triggers still summarise
what they constrain; the search field and its primary action are now one control
with a clear affordance, one-tap category pills, and accessible names on the
search input and sort trigger; and a new `category-strip.tsx` keeps all five
categories linked to Explore, marking empty ones "No listings yet".

Fresh evidence: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (68 files, 442
tests) pass. The exhaustiveness guard was verified by deliberately deleting
`"commercial"` from `RE_CATEGORY_VALUES` and confirming
`tsc` reports the missing member by name, then restoring it. `pnpm build`
compiles and generates all 93 static pages; it then fails only in
`output: "standalone"` trace copying with Windows `EPERM` on `node_modules`
symlinks, an unchanged host limitation with no source involvement. Browser
behaviour was confirmed by the extended Playwright spec at a 390px viewport:
the demo banner is absent from `/dashboard`, the category strip renders the
zero-count categories, and selecting the "Gated community apartments" subtype
writes `subtypes=gated_community_apartment` to the URL and narrows two stubbed
apartments to one. No API, contract, or migration change, so `pytest`, `ruff`,
and `alembic heads` do not apply to this slice.

**Done - [PR #220](https://github.com/brollysolutions/client1/pull/220) -
Comprehensive local demo accounts and workflow data (developer experience; no
requirement or completion-percentage change):** one development-only,
idempotent command now provisions deterministic synthetic accounts for Admin,
Sub Admin, Client, Agent, Telecaller, and Employee workspaces, with both Loans
and Real Estate represented where the role is line-scoped. The dataset covers
lead assignment and history, loan applications, property authoring/review and
transactions, staff tasks, referral/commission/payout/cashback ledgers,
personalization content, support, notifications, audit examples, and three
managed-media paths. It preserves unrelated local rows and an established Main
Admin, refuses non-development environments, stops on identity collisions, and
does not call payment, email, voice, push, or other live providers.

Fresh evidence: `python -m app.scripts.seed_demo` against the live local
Postgres database, rerun for idempotency, and a third run with the new
`--verify` flag that logs into all 11 demo accounts over real HTTP, confirms
each JWT's role/business-line claims, and asserts each role's primary
dashboard API returns non-empty, RLS-scoped data — all 11 passed. All 14
focused `test_seed_helpers.py` cases pass; API Ruff and format pass across 471
files; Alembic reports the single head `73f4c2a91d6e`. Interactive Chromium
sessions (not just headless API calls) confirmed two representative roles end
to end against the local Next dev container: Admin reaches `/dashboard` and
renders "Admin overview" with the seeded pending-approvals queue and banner;
Client reaches `/dashboard` and renders the seeded Personal/Home loan rows,
the seeded offer, and the Loans/Real Estate workspace switcher. The remaining
9 roles were not opened in a browser in this pass — their login, role/line
claims, and RLS-scoped data are covered by the `--verify` run instead. The
full `cd apps/api && uv run pytest -q` regression gate was started and ran to
past 30 minutes without a final report on this Windows host's Docker
container, consistent with the full-suite host timeouts already recorded
elsewhere in this table; it is inconclusive rather than passing or failing,
and no other change in this PR touches an existing production code path — it
adds two new development-only scripts and one new test file. No API contract,
migration, authorization, RLS policy, dependency, or production bootstrap
behavior changed. Completion coverage remains **99.4%**; next priority returns
to FR-2.2 controlled correction/audit.

**Done — [PR #217](https://github.com/brollysolutions/client1/pull/217) —
Homepage information-flow refinement (public UI; no requirement or
completion-percentage change):** the Home page again presents
the established Loans band, followed by the Properties band and then the four
fixed calculators. The calculator band no longer has the planning-tools
eyebrow and now uses the shared cream `bg-background` outer surface; its white
calculator cards and all calculator links remain unchanged. The removed
homepage featured-services grid does not alter the Admin-published `/loans`
catalogue, service detail pages, provider offers, internal application/enquiry
paths, API, contracts, authorization, RLS, or business-line behavior.

Fresh evidence: the focused characterization test failed before the change and
then passed; web lint, strict typecheck, and all 383 web unit tests pass. The
focused 390px Playwright homepage journey passes after refreshing the local web
container, and 390px/1440px Chromium screenshots plus design review found no
actionable accessibility, responsive-layout, interaction, motion, or visual
system issue. `pnpm build` exceeded its 180-second host limit without a final
report, so it is inconclusive rather than passing. Completion coverage remains
**99.4%**; next priority returns to FR-2.2 controlled correction/audit.

**Done — [PR #211](https://github.com/brollysolutions/client1/pull/211) —
CS-014 configurable Financial Products and product-specific
Client forms:** the Admin catalogue is now the authenticated Client catalogue
source. Admin can create, rename, order, activate/deactivate, and publish typed,
allowlisted product forms; each form edit increments its version. Clients see
the published order without a deployment, registered name/mobile remain
server-sourced, submissions are validated against the exact version, and the
record retains an immutable schema snapshot. Loans/funding preserve the loan
lifecycle and one-active-loan invariant, while Credit Cards and Insurance use
separate immutable enquiries with no sanction/disbursal fields. Dynamic answer
PII is RLS-protected, served with no-store headers, and scrubbed on account
deletion. Intake has no inline KYC/document uploads. Lender records and
product availability remain exclusively Admin-managed; this feature seeds no
lender or availability row.

Fresh evidence: migration upgrade→downgrade→upgrade passes with one head
`f6a7b8c9d0e1`, while lender/availability row counts remain unchanged. API
Ruff and format pass across 463 files. Final focused database evidence is 47
financial-product/Admin-config tests plus 15 exhaustive Admin-coverage,
business-line-classification, and platform-RLS contracts. Web lint, strict
typecheck, and all 359 unit tests pass. The authenticated Playwright journey
submits a product-specific loan and reaches its saved answer summary without
an Aadhaar/PAN upload step. The production build compiles, typechecks, and
generates all 93 pages before the known Windows standalone-symlink `EPERM`.
The full isolated API suite completed 1,741 tests in 62m51s: 1,724 passed and
17 failed. Four feature-owned exhaustive-ledger failures were corrected and
rerun green; the remaining 13 are unrelated baseline/shared-state defects in
property fixtures, banner seed assumptions, payout/mobile/assignment state,
and one test deleting the isolated database. The exact repository wrapper was
attempted for ten minutes but did not finish its same monolithic API phase.
Security, responsive design, and maintainer review found no remaining
actionable feature defect. Completion coverage remains **99.4%**; next priority
returns to the FR-2.2 controlled-correction and remaining audit-family follow-up.

**Delivery:** [PR #194](https://github.com/brollysolutions/client1/pull/194). Next priority remains the FR-2.2 controlled-correction and remaining audit-family follow-up.

**Final banner acceptance update (2026-08-18; supersedes the residual-risk sentence in the banner record below):** all three anonymous placements are capped server-side at seven slides and use the shared five-second automatic horizontal carousel with manual arrows, dots, pause behavior, focus/hover pausing, and reduced-motion handling. Financial Services and Properties render at the top of their pages in a shorter 5:2 format; their 1440x576 artwork keeps the left copy area calm and advertises the applicable finance or property category, while Homepage retains its existing hero proportions. Live desktop and 390px mobile browser review verified fit, blend, interaction, and responsive copy without relevant console errors; review records were removed afterward. Anonymous serving and scheduled activation now fail closed for linked Offers with non-empty audience rules. The final focused API/RLS/scheduler/coverage gate passes 106 tests. The monolithic API suite completed with 1,683 passes and eight failures on the long-lived shared stack; the one feature-owned policy-ledger failure is fixed and green in the final focused gate, while the other seven are unrelated pre-existing shared-state failures. Web lint, strict typecheck, and all 376 unit tests pass; compilation, typechecking, and generation of all 93 pages complete before the known Windows standalone symlink `EPERM` packaging failure. Security, design, and diff review found no remaining actionable banner defect.

**Done on `claude/20260817-183438-scheduler-1-info-apscheduler-executors-def` — template-governed public banner campaigns:** the existing Sub Admin banner lifecycle and Admin approval gate now extend into fixed Homepage, Financial Services, and Properties placements. Migration `ee56ff78aa90` adds the `banner_placement` enum, a `banner_templates` catalogue seeded with 29 deterministic `uuid5` rows pointing at reviewed, text-free artwork committed under `apps/web/public/banner-templates/`, five additive `banners` columns, immutability triggers on both published template versions and campaign identity, a partial unique index enforcing one live campaign per placement/category, and a Sub Admin draft-only `banners_delete` grant plus policy. Existing banners backfill to `homepage`, and `personalized` rows to the internal `dashboard` placement, so authenticated personalization behavior is preserved exactly. **FR-12.3's Admin approval gate is unchanged** — Sub Admin still authors and submits; only Admin approves. The anonymous `GET /api/v1/public/banners` gains `?placement=` typed as a narrow three-value literal rather than the raw enum, so the internal `dashboard` placement cannot be served anonymously; verified live (no param → 200, `?placement=bogus` and `?placement=dashboard` → 422). Nine new `audit_action` values give banners a complete append-only trail across router, service, and scheduler transitions, closing one of the seven audit-family gaps tracked under FR-2.2 (now six). `banner_templates` is declared in both the business-line classification ledger (`PLATFORM_CONFIG`, line-neutral shared asset) and the Admin operational coverage registry. Requirement completion is unchanged at 78/79: this extends already-Complete FR-12.x placements rather than closing an open requirement. Fresh evidence: 55 focused banner API/RLS/catalog tests, 39 personalization/scheduler/purge/route-authorization/RLS-coverage tests, and 18 classification/database/Admin-coverage contract tests pass; Ruff check and format pass across 452 API files; one Alembic head, applied to the running stack; regenerated contracts show no drift; web lint, strict typecheck, and all 376 unit tests pass; the build generates all 93 pages before the known Windows standalone `EPERM`. Residual risks: the monolithic API suite was not run, and with no web dev server running and no live approved banner seeded, the rendered public appearance of a template campaign and the `design-review` pass are **unverified**.

**Done on `claude/20260817-125827-which-skill-to-use-to-design-frontend` — Financial Services navbar mega-menu (public UI, not FR-numbered):** the public navbar's "Financial Services" item was a plain link to `/loans`, a page that had grown to 16 consumer-finance products (11 loan types, 4 insurance types, credit cards) with no way to browse them from the navbar itself. This reverses the "dropdown children removed, dedicated pages only" decision from commit `45d9573`; see `.agent-workflow/DECISIONS.md` DEC-20260817-01. A same-branch follow-up (DEC-20260817-02) then applied direct user feedback: the mega-menu's desktop layout is now 2 columns — Loans alone, and Insurance + Credit Cards stacked as two headed sections in one column, replacing an earlier single-item "highlight tile" design for Credit Cards that read as a rendering bug; and `/loans`'s "Why people trust us" content moved from a standalone strip below the whole grid into a wide `ProductBand.trust` tile that sits beside the Credit Cards card, spanning that row's remaining columns. The public `/contact` form's topic selector now reads "Financial Services" instead of "Loans" (display label only; the underlying `LeadTopic`/`business_line` wire value is unchanged at `"loans"`). `lib/products.ts`'s `LOAN_PRODUCTS` grew 7 → 16, each with a `group`/`navLabel`; `/loans` renders them as two labeled bands (`LOAN_PRODUCT_BANDS`) instead of one flat grid, with 9 newly authored SVG illustrations so every card keeps the illustrated band. `property-loan` was retired as a product id and split into `home-loan` (which carries `legacyAnchorId: "property-loan"` so old links still resolve) and `loan-against-property`; `footer-links.ts` was updated to match. `components/ui/navigation-menu.tsx`'s viewport wrapper was recentered so the mega-panel does not clip off-screen at the 1024px `lg` breakpoint. No route, API, contract, migration, or RLS change; requirement completion is unaffected (this is public marketing UI, not an SRS-tracked requirement). Fresh evidence: `pnpm lint`, `pnpm typecheck`, and `pnpm test` (368/368, including new `lib/products.test.ts` and `components/navbars/financial-services-menu.test.ts`, updated `nav-items.test.ts`/`footer-links.test.ts`) pass; `pnpm build` compiles, typechecks, and statically generates all 93 pages before the known pre-existing Windows standalone `EPERM` symlink failure. No browser automation tool was connected this session, so the interactive manual pass (panel layout/clipping at 1024/1280/1440px, keyboard walk, focus return, reduced motion, mobile drawer) is unverified — flagged as a residual risk for follow-up.

**Done — [PR #187](https://github.com/brollysolutions/client1/pull/187) — security-audit remediation:** password recovery now treats suspended/deleted identities like unknown accounts for delivery and refuses a reset-token mutation while holding the user-row lock; password reset and authenticated password change increment `session_version` and revoke refresh tokens atomically. Browser push subscriptions accept only configured HTTPS provider hosts, unsafe legacy rows are pruned without a request, redirects are disabled, and delivery is bounded to ten seconds. Employee task documents now use storage-signed 5 MiB multipart policies, an hourly per-account budget, a single-use owner/task/type-bound confirmation claim, bounded canonical bytes that cannot be replaced through the staging signature, row-locked 12-document quotas, and private no-store responses. Generated contracts and the web multipart client are current; authorization, own-task RLS, private downloads, forced-reset activation, and requirement completion remain unchanged. Fresh evidence: 128 focused API tests and final 39-, 18-, and 1-test security reruns pass; Ruff and formatting pass across 447 API files; Alembic has one head; web lint, strict typecheck, and all 338 tests pass. The production build compiles, typechecks, and generates all 93 pages before the known Windows standalone `EPERM`; host-side public fetches cannot resolve Docker-only `api`. The monolithic API suite reached its 30-minute bound without a final report and is inconclusive. Security review additionally closed confirmation-budget bypass and post-confirm object replacement; no reachable finding remains in this remediation slice.

**Done — [PR #186](https://github.com/brollysolutions/client1/pull/186) — replace Admin home Audit log frequent action:** this UI-only maintenance slice replaces the stale Audit log home action with the existing Lead assignments workspace, matching the prior Admin navigation removal. Routes, APIs, contracts, data, server-side authorization, RLS, and audit history are unchanged. The focused regression, web lint, strict typecheck, and all 338 web unit tests pass. The production build compiled, typechecked, and generated all 93 pages before the known Windows standalone `EPERM` symlink failure. Requirement completion remains 99.4%; next priority is the FR-2.2 controlled-correction/audit follow-up.

**Done — [PR #185](https://github.com/brollysolutions/client1/pull/185) — hide Admin Website content and Audit log navigation:** this UI-only maintenance slice removes those two links from the platform Admin sidebar while preserving their existing Admin-guarded dashboard routes, API clients, contracts, server-side authorization, RLS, audit data, and CMS behavior. Sub Admin retains the Website content link. The focused navigation regression, web lint, strict typecheck, and all 337 web unit tests pass. After rebuilding the local dev services, the live Admin browser scenario passed the two navigation assertions but later encountered an unrelated Operational Records search-control expectation; the production build compiled, typechecked, and generated all 93 pages before the known Windows standalone `EPERM` symlink failure. Requirement completion remains 99.4%; next priority is the FR-2.2 controlled-correction/audit follow-up.

**Done in [PR #183](https://github.com/brollysolutions/client1/pull/183) — remove Admin unassigned-lead queue UI:** the Admin Lead assignments route now retains assigned-lead oversight only; its unassigned-capacity tab and browser data fetch are removed. The Admin-home capacity metric points to Users & staff with explicit add/activate-a-matching-Telecaller guidance. This does not change the internal unassigned-list API, automatic same-line round-robin and bounded retry workflow, Admin route/API/RLS guard, assignment authority, contract, or customer data model. Fresh evidence: focused routing and navigation regressions, lint, strict typecheck, and all 330 web unit tests pass. Production compilation/typecheck/static generation of all 93 routes pass, but Windows standalone packaging cannot create required symlinks (`EPERM`) and the Docker-only `api` hostname is unavailable; an authenticated browser check could not run without a local stack.

**Done in [PR #182](https://github.com/brollysolutions/client1/pull/182) — Admin home review-queue ergonomics:** the Admin-home "Waiting on you" and Operational load panels now retain the same 270px height, with the review preview scrolling inside its panel rather than stretching the dashboard. A keyboard-accessible full-screen dialog filters the already Admin-authorized loaded preview by text, queue kind, business line, and inclusive submitted-date range; it clears filters and has a light-blue-hover close affordance. This is a UI-only read change: the `pending_review` summary contract, Admin-only route/API/RLS guard, and minimized display fields remain unchanged. The unassigned-lead metric continues to mean no active same-line Telecaller capacity; creation and the bounded retry job already assign eligible leads automatically, so no manual Agent/Telecaller assignment button is in scope. Fresh evidence: the focused 2-test regression, web lint, strict typecheck, and full 329-test unit suite pass. Production compilation/typecheck/static generation of all 93 routes pass, but Windows standalone packaging cannot create required symlinks (`EPERM`) and the Docker-only `api` hostname is unavailable; an authenticated browser check could not run without a local stack.

**Delivered in [PR #180](https://github.com/brollysolutions/client1/pull/180) — Admin operations filters and table experience:** Audit now has server-authorized action, line, record-type, and date filtering with generated contracts and explicit page navigation; Operational Records also uses bounded pages rather than append-only loading. Lead assignments, field tasks, loan applications, property deals, vehicle arrangements, listing approvals, agent applications, content pages, and payouts use date-range and contextual filters with bounded UI pages over their existing authorized queue results. The broadcast composer is visually refreshed without changing its server-validated recipient preview, rate limit, same-origin link, or irreversible-send controls. Users & staff now uses equally tall provisioning/access cards, a thin inner Staff Access scrollbar, and a compact paginated operational-account table; account suspension/reactivation requires a reasoned confirmation dialog and still calls the existing audited server mutation. No client-side authorization, scheduling, recipient authority, generic CRUD, RLS, or PII-projection boundary was added. Fresh evidence: API Ruff/format and generated contracts; web lint, strict typecheck, and 327 Vitest tests passed. The local API database suite is blocked by the unavailable native `greenlet` DLL; the Windows production build exceeded the three-minute cap.

**Done in [PR #177](https://github.com/brollysolutions/client1/pull/177) â€” UI-only Settings, Operational Records, filters, and form
navigation:** on `fix/ui-settings-records-navigation`, Client Settings will
retain personal-profile fields while Agent/staff Settings limits the form to
account contact details and relevant existing controls. Operational Records
will remain protected by the existing Admin-only route/API/RLS path but be
removed from the visible sidebar; its existing authorized result set gains only
local search/status filtering. Dashboard form return links will use the
established accessible link behavior with a consistent back affordance. This
slice adds no endpoint, generated contract, data, RLS, or authorization
behavior; it must preserve minimized operational-record projections and safe
route guards. Fresh evidence: 327 web unit tests, lint, strict typecheck, focused
Admin/Employee/Sub Admin Playwright coverage, and `git diff --check`; the local
production build exceeded the five-minute execution cap without a result.

**Delivered in [PR #176](https://github.com/brollysolutions/client1/pull/176)
â€” notification unread-state synchronization (FR-17.1):** on
`security/operational-identity-auto-assignment`, one
dashboard-scoped client source now synchronizes the shared bell, preview, and
notification page. Single-read and mark-all mutations optimistically update the
same snapshot, then refetch the server-authoritative count; an out-of-order
count response cannot overwrite a newer request. Mutation failures restore the
prior snapshot and refetch. The existing owner-only API/RLS boundary and safe
local notification links are unchanged; no producer, endpoint, contract, or
authorization behavior was added. Fresh evidence: three focused state
regressions, 324 web unit tests, lint, strict TypeScript, and all nine live
role/navigation Playwright scenarios. The Windows production build compiled,
typechecked, and generated all 93 pages, but cannot finish standalone output in
this environment because Windows denies the required symlink (`EPERM`).

**Delivered in [PR #175](https://github.com/brollysolutions/client1/pull/175)
— fail-closed operational identity and automatic Employee assignment:** the
`security/operational-identity-auto-assignment` branch now
prevents profile-less identities from receiving Client claims, terminates
deleted/orphaned sessions at the landing page, excludes active staff and Agents
from customer-lead queues, and preserves the normal OTP registration/login path
for Agent-introduced customers. Lead and field-work assignment are service-owned
per-line round robin workflows with durable no-capacity retry, inactive-assignee
repair, system audit events, and dual-line eligibility. Admin assignment routes
and controls are removed in favor of read-only lead/Telecaller/Employee
relationships; Admin still supplies vehicle logistics while Employees complete
their own assigned pickups. The new Employee cursor is RLS-forced, unavailable
to `api_user`, and constrained to active same-line or dual-line Employees. Fresh
focused evidence currently includes 75 auth/session/deletion/lead tests, 20
Admin lead/task tests, 27 lead/Employee/vehicle assignment tests, 12 operational
coverage tests, the Agent-introduced Client login regression, repeated migration
downgrade/upgrade with one head, API Ruff/format across 446 files, web lint,
strict TypeScript, and all 321 Vitest tests. The Windows production build
compiled, typechecked, and generated all 93 pages before the known standalone
symlink `EPERM`; Docker Desktop became unavailable during the Linux packaging
retry, so that command is unverified. The repository verifier spent 50 minutes
in its monolithic API pytest phase without emitting a report and is therefore
inconclusive, not passing. Security and diff review found no remaining reachable
authorization, cross-line, RLS, PII, concurrency, or audit defect. The
79-requirement completion score is unchanged because this work corrects and
hardens already-counted requirements rather than adding scope. The next
recommended UI defect is notification unread-state synchronization using
`gpt-5.6-terra` at High effort.

**Done in [PR #174](https://github.com/brollysolutions/client1/pull/174) — dev-seed Indian mobile-number correctness (maintenance):** one shared helper generates synthetic `+91` mobile numbers
with a ten-digit local number beginning 6–9. The Agent-application and
Telecaller dev seeds plus every affected test generator use it, and a focused
regression test locks the format. Fresh container evidence covers 52 focused
API/RLS tests; public E.164 validation, production intake, authorization, and
RLS are unchanged. The monolithic API suite exceeded the execution-host window
without a report and is therefore inconclusive, not passing.

**Done in [PR #181](https://github.com/brollysolutions/client1/pull/181) — Admin user-list legacy-email resilience (maintenance):** the
platform-Admin list must retain its `private, no-store` response and email
contract when direct local seeding has inserted a reserved-domain address that
the current strict email validator rejects. The targeted fix redacts only
malformed legacy values, rejects them in the development Admin seeder, and is
covered by 16 focused container tests plus full API Ruff/format and one Alembic
head; the monolithic API suite reached the 30-minute local bound without a
final report and is inconclusive. No role, RLS, account-deletion, or production
registration behavior changes.

The **FR-2.2 Admin operational coverage audit** has an exhaustive, test-enforced
baseline across the mapped tables and all current platform-scope RLS policies.
The original visibility-remediation slice closed its eight confirmed read gaps,
and the controlled-correction slice closed one typed approved-listing correction
plus seven append-only audit-event families. Read-only platform-Admin oversight
now closes both newer registry gaps: `field_visibility_config` metadata and a
PII-minimized `financial_service_enquiries` projection. FR-2.2 is Complete.
Payout controls,
private-document access, secret/location minimization, immutable ledgers, and
business-line segregation remain non-negotiable compatibility constraints.

## Delivered implementation

- **Admin financial-service enquiry oversight** (FR-2.2) is delivered locally
  on `feat/admin-financial-enquiry-visibility`
  ([PR #287](https://github.com/brollysolutions/client1/pull/287)). The existing
  Operational records workspace gains a generated-contract-backed Card &
  insurance tab. Its explicit-column query returns only record id, public
  product metadata, immutable status/version, and submission time; applicant
  identifiers, answers, schemas, provider snapshots/references, contact data,
  and financial facts remain outside the query and response. Platform-Admin
  dependencies, request-scoped RLS, `private, no-store`, negative-role tests,
  pagination, and accessible loading/error/empty states remain authoritative.
  No mutation or migration is added.
- **Admin field-visibility oversight** (FR-2.2) is delivered locally in
  [PR #286](https://github.com/brollysolutions/client1/pull/286). The existing
  Operational records workspace gains a paginated Field visibility tab backed
  by a generated-contract, `private, no-store` projection of role/entity/field/
  mode/update-time metadata. Updater identity and all customer/contact values
  are omitted. Platform-Admin dependencies and request-scoped RLS remain the
  access boundary; negative roles are tested. No mutation route, migration,
  default-policy change, or Agent/Telecaller/Employee projection changed.
- **Admin operational visibility remediation** (FR-2.2) is delivered in
  [PR #173](https://github.com/brollysolutions/client1/pull/173). Six dedicated,
  read-only, paginated routes require both the Admin role and platform scope
  before querying through the request's RLS-bound async session. Their explicit
  projections omit authentication IP/user-agent/detail, enquiry and visit
  contacts/messages, pickup locations, call notes, and transaction references.
  Sensitive responses are `private, no-store`. The Admin Operational records
  workspace adds lazy tabs, pagination, refresh/retry, and accessible
  loading/error/empty states; Users & staff now renders Loans/Real Estate
  profile identifiers and every valid profile lifecycle state. Deleted account
  mobile/email tombstones are returned as null while retained profiles remain
  visible as inactive history. Generated OpenAPI/TypeScript contracts are
  current. Fresh evidence passes Ruff and formatting across 440 API files, 29
  focused API/authorization/RLS tests, web ESLint, strict TypeScript, all 321
  Vitest tests, and a Linux production image build packaging all 93 routes.
  Security/self-review added the missing `pending` profile state and no-store
  headers; no reachable finding remains. The Windows host build exceeded its
  command bound without a report, while the canonical Linux build passed. The
  repository-wide verifier likewise reached its 30-minute command bound without
  emitting a report, so that aggregate run is inconclusive.
  FR-2.2 remains Partial because one controlled listing-correction gap and seven
  append-only audit gaps remain.

- **Admin operational coverage contract** (FR-2.2) is partially delivered in
  [PR #172](https://github.com/brollysolutions/client1/pull/172). An explicit
  registry maps all 47 SQLAlchemy tables to FR-2.2 domains and records
  sensitivity, least-data
  Admin view authority, supported workflow/status/configuration commands,
  API/UI paths, RLS and audit expectations, and covered/gap/protected status.
  Structural tests fail on unclassified future tables, unsafe full views of
  secrets/location/storage keys, unbounded mutation claims, or incomplete
  FR-2.2 noun mappings. Sixteen tables are confirmed gaps: eight view gaps, one
  approved-listing correction gap, and seven missing append-only audit-event
  families. Fresh Docker-network PostgreSQL/Redis evidence passes 20 tests for
  the registry, platform-scope policy structure, account suspend/reactivate,
  notification audit, listing publish/hide, safe audit details, session
  invalidation, and Client/line-scoped Admin denial. The audit also found that
  `/admin/users` cannot serialize a page containing a soft-deleted account's
  `deleted.invalid` tombstone email; the contract now marks that view as a gap.
  The platform-scope ledger was repaired to exhaustively match all 68 current
  policies without changing any policy or grant. FR-2.2 remains Partial: this
  evidence slice changes no route, contract, RLS behavior, migration, or UI.
  Full Ruff and formatting checks pass across 436 API files, Alembic reports
  one current head, and security review found no remaining reachable issue
  after requiring session/push-secret tables to have no Admin projection. The
  monolithic API regression reached its 30-minute command bound without a
  pytest report and is inconclusive rather than passing.

- **Admin operational coverage audit — user, notification, and listing slice**
  (FR-2.2) is partially delivered on
  `codex/20260810-161623-ps-d-dhanadhara-client1-docker-compose-f`. Platform
  Admin can now list operational identities and suspend/reactivate eligible
  accounts with a reason, atomic session/profile invalidation, and a safe audit
  record; no caller can change itself or the immutable Main Admin. A separate
  read-only notification-audit projection preserves recipient read state and
  excludes mobile/email. Admin can also publish or hide an approved property
  listing through a reasoned, status-only RLS action without rewriting reviewed
  facts or media. Generated contracts, API focused tests, Web TypeScript, and
  API Ruff pass; the Docker-backed focused suite exceeded its two-minute bound
  before returning a report. FR-2.2 remains Partial until the exhaustive
  user/media/listing/notification/record inventory and database evidence finish.

- **Provenance-based edit ownership** (FR-2.8) is complete in
  [PR #169](https://github.com/brollysolutions/client1/pull/169). Lead names and journey notes now retain immutable
  Agent/Client creator descriptors across capture and OTP binding. Agent edits
  remain available through assignment until Telecaller work starts; Client
  edits remain available until a terminal state; platform Admin corrections
  require an audited reason without transferring ownership. Telecaller notes
  stay in append-only activities. A row-locked shared service, command-specific
  RLS, and a database trigger enforce lifecycle, allowed columns, same-line and
  creator authority and reject ownership-descriptor planting. The new Client
  Settings card and Admin correction dialog use generated types and minimized
  `private, no-store` responses. Fresh evidence includes repeated migration
  downgrade/upgrade with one head, direct SQL denial tests, all 85 affected
  ownership/public-capture/Agent/Telecaller/lead-RLS tests, API Ruff, full web ESLint, strict
  TypeScript, all 320 Vitest tests, and a Linux production image packaging all
  92 pages. The host build also compiled/generated every page before the known
  Windows standalone-symlink `EPERM`. Security review found and remediated
  descriptor planting, stale-row, superuser capture/claim overwrite,
  direct-insert spoofing, response-minimization/cache, and silent-extra risks;
  no finding remains. The
  repository-wide verifier reached its 30-minute bound without a report and is
  inconclusive rather than passing. The sole remaining partial requirement is
  FR-2.2 Admin operational coverage.

- **Admin operational CMS coverage** (FR-2.2) is partially delivered in
  [PR #168](https://github.com/brollysolutions/client1/pull/168). The verified
  coverage inventory found that platform Admin could
  view, but not create or update, shared banners, offers, content blocks, and
  referral-bonus rules. Platform Admin can now author and correct those records
  through the existing typed routes and accessible dashboard forms; regular Sub
  Admin users remain creator-scoped. A new additive RLS migration requires both
  `role=admin` and `platform_scope=true` for the override, while preserving
  immutable business-line triggers, no-delete lifecycle behavior, and existing
  transition validation. Focused API and RLS suites were attempted but skipped
  because the PostgreSQL fixture is unavailable; full API Ruff, migration-head,
  web lint, strict typecheck, and 319 web unit tests pass. The full CI script
  reached its 30-minute cap without a report. The host web build compiled,
  typechecked, and generated all 92 routes but standalone trace export failed
  on Windows symlink `EPERM`; the browser suite's API-dependent tests reset at
  `localhost:8000` (one independent case passed). FR-2.2 remains Partial: the
  next audit must inventory the remaining user, media, listing, notification,
  and record-level Admin update surfaces and add executable database evidence.

- **AWS-inspired multi-role dashboard experience** (FR-2.1 through FR-2.7 and
  FR-17.1) is implemented in
  [PR #167](https://github.com/brollysolutions/client1/pull/167).
  Admin, Sub Admin, Telecaller, Employee, and Agent now receive a permanently
  expanded labeled desktop sidebar without a panel-toggle icon, while Clients
  retain an expand/collapse rail (later changed to always start collapsed per
  session, dropping the remembered preference, by the loans-client home
  decluttering follow-up below) and every role retains the
  mobile drawer. One semantic icon registry drives navigation and home
  shortcuts. Shared page-header, metric, queue, panel, status, and quick-action
  patterns give all six role homes a denser operational hierarchy without
  changing routes, permissions, API schemas, or RLS. The Employee home exposes
  Vehicle arrangements only for the active Real Estate line. Fresh evidence:
  15 focused sidebar/navigation tests, all 319 web unit tests, full lint, strict
  typecheck, a passing Linux production image with all 92 routes, and an
  eight-case live-stack Playwright role/mobile matrix. The native Windows build
  also compiled, typechecked, and generated all routes before the known
  standalone symlink `EPERM`. Coverage remains **98.7%** because this improves
  already-complete role dashboard requirements without closing FR-2.2 or
  FR-2.8. A follow-up on the same PR brings Admin Users & staff plus every Sub
  Admin banner, offer, content-block, property-submission, and referral-rule
  form into the same operational hierarchy. It preserves identity authority,
  one-time credentials, Main Admin limits and session invalidation, managed
  upload/approval boundaries, and payout separation. Fresh follow-up evidence:
  full lint and strict typecheck, all 319 unit tests, all eight live-stack
  Playwright cases with expanded Admin/Sub Admin route assertions, and a Linux
  production image packaging all 92 routes. A second follow-up completes the
  same presentation system across Client loan detail, Explore, application,
  private loan media, bank comparison, loan-officer, transaction, referral,
  notification, enquiry, site-visit, property comparison, assigned-agent,
  bookmark, and listing-submission surfaces. Referral copy feedback now appears
  inside the code tile with a check confirmation and the share action uses a
  WhatsApp glyph. Property search adds an explicit action and structured
  map-pin location picker over existing locality/city/PIN facets, without GPS
  or Map/GMB. The shared shell provides a lazy, safe-link notification preview
  on hover, focus, or click for every dashboard role. Fresh evidence: full
  ESLint, strict TypeScript, all 319 unit tests, and nine live-stack Playwright
  cases covering all six roles and the complete Client route/interaction
  matrix. The exact final-tree native build compiled, passed its internal
  lint/type phase, and generated all 92 routes before the known Windows
  standalone symlink `EPERM`; the Linux image attempt reached 15 minutes
  without a final report after Docker Desktop became unresponsive, so artifact
  export is inconclusive. API ownership, RLS, uploads, payouts, and contracts
  remain unchanged.

- **Delegated payout operations and Admin hierarchy** (FR-2.2, FR-2.3, and
  FR-10.3) are complete in
  [PR #165](https://github.com/brollysolutions/client1/pull/165). One
  migration-backed Main Admin may create at most three additional active Admin
  accounts and grant or revoke the closed `payout_requests` feature for active
  Sub Admins. Grant changes invalidate the target's access and refresh sessions;
  the next normal login receives the persisted feature in a signed claim that
  is enforced by the API and payout RLS. A granted Sub Admin may search
  recipients and create/list payout requests, but approval, rejection,
  reconciliation, and every manual-cheque action remain Admin-only. Main
  Admin-created payouts are the sole approval-free exception and retain caps,
  self-payout denial, idempotency, audit, provider, and ledger controls; payouts
  raised by a Sub Admin or additional Admin still require a different Admin.
  Evidence: migration downgrade/upgrade with one head; 4 hierarchy/grant tests,
  61 payout/API-RLS tests, 94 linked-payout/admin/auth tests, and 35 account-
  deletion tests; generated contracts; and web lint, typecheck, and all 315
  unit tests. The host production build
  compiled, typechecked, and generated all 92 pages before Windows standalone
  symlink creation failed with `EPERM`; the mounted-workspace Linux build timed
  out during output tracing, so artifact packaging remains inconclusive. The
  monolithic 1,620-test API run reached its 30-minute bound at 57% with
  order-sensitive auth/rate-limit failures; the exact affected login/IP-rate
  modules pass independently (23 tests), so the broad run is recorded as
  inconclusive rather than passing.

- **Staff line access and payout workflow corrections** (FR-1.4, FR-2.5,
  FR-2.6, FR-10.3, and FR-11.x) are complete on
  [PR #164](https://github.com/brollysolutions/client1/pull/164). Admin provisioning now offers
  Loans, Real Estate, or Both for Telecallers and Employees. Dual-line staff
  select one concrete line per request; the API validates the selector before
  installing RLS context, while assignment and ownership policies continue to
  isolate records. The Admin sidebar keeps wheel/touch/keyboard scrolling but
  hides the visual track. Pending payouts now expose viewer-specific approval
  eligibility so the maker sees a clear wait-for-another-Admin handoff while a
  different Admin retains the approval action; the server-side maker/checker,
  recipient, cap, idempotency, audit, and ledger controls are unchanged.
  Notification behavior was verification-only and needed no product change.
  Evidence: 50 notification API/RLS/link/push tests, 12 focused dual-line and
  payout integration tests, a clean migration upgrade/downgrade/upgrade cycle,
  Ruff, one Alembic head, generated contracts, web lint/typecheck, and all 313
  web unit tests. The Windows build compiled, typechecked, and generated all 92
  pages before standalone symlink creation failed with host `EPERM`; a separate
  Linux Docker build exceeded its ten-minute reporting window, so artifact
  packaging is inconclusive rather than passing.

- **Role-aware dashboard navigation** (FR-2.1 through FR-2.7 and FR-17.1) is
  complete in [PR #162](https://github.com/brollysolutions/client1/pull/162). A typed
  role/business-line capability catalogue now drives grouped sidebar navigation
  and a shared direct-route UX guard for all 52 checked-in dashboard pages.
  Client Loans/Real Estate features remain line-specific; Agent, Telecaller,
  Employee, Sub Admin, and Admin see only their existing authorized workspaces;
  and unknown or role-ineligible dashboard URLs return to the role home. API
  dependencies, platform scope, service checks, and PostgreSQL RLS remain the
  unchanged security boundary. Evidence: 9 focused navigation/route tests, all
  310 web unit tests, lint, typecheck, a passing canonical Linux production
  build, and 8 live-stack Playwright cases across all six roles plus mobile and
  Sub Admin authoring. Security and diff reviews found no remaining actionable
  issue. Coverage stays **98.7%** because this hardens existing completed role
  requirements without claiming the remaining FR-2.2 or FR-2.8 gaps.

- **Business-line classification hardening** (FR-1.1) is complete in
  [PR #160](https://github.com/brollysolutions/client1/pull/160). An exhaustive
  contract classifies every mapped table and managed-media purpose; operational
  rows now require exactly Loans or Real Estate, while staged referrals,
  platform staff, global content, audit, identity, derived, and configuration
  exceptions are explicit. Database checks, immutable tags, and parent/source
  triggers reject missing, `both`, cross-line, and bypass-session mismatches.
  Login and password recovery no longer manufacture sales leads; public intent,
  payout creation, bonus rules, reports, and web controls require a concrete
  line. Fresh evidence covers all 1,602 current API tests across isolated
  groups with corrected files rerun, ten classification tests, four clean
  installs and a migration round-trip, one Alembic head, Ruff, generated
  contracts, 301 web tests, and a Linux 92-page production build. Count-only
  preflight intentionally blocks the accumulated dev database's 424 ambiguous
  legacy leads; production rollout requires authoritative remediation. The next
  priority is provenance-based edit ownership (FR-2.8).

- **Media controls finalization** (FR-13.1 through FR-13.4) is complete in
  [PR #159](https://github.com/brollysolutions/client1/pull/159). Property and Loans workflows
  now accept bounded MP4 assets with private pending/processing states and
  purpose-specific publication rules; assigned Real Estate Employees can attach
  private sanitized images/PDFs to property-visit feedback for Admin review.
  ClamAV, Pillow, and FFmpeg provide fail-closed scanning, metadata removal,
  and H.264/AAC transcoding. RLS, ready-video database constraints, signed-link
  cache controls, quotas/rate limits, row-locked recovery, 7/90-day retention,
  orphan cleanup, and account-deletion cleanup preserve the lifecycle. Fresh
  evidence includes 117 affected API/RLS/media tests after a 1,589-test full
  API regression, 301 web tests, generated contracts, a migration round-trip
  with one head, a Linux 92-route production build, and four Playwright
  journeys. Security and correctness review findings were remediated. The
  mandated repository wrapper was attempted separately; its monolithic API
  phase reached 30 minutes without a final report, so that wrapper is
  inconclusive rather than passing.

- **Workflow-bound Loans media gallery** (FR-13.1 through FR-13.4) is
  implemented in [PR #157](https://github.com/brollysolutions/client1/pull/157). Clients see
  private image/PDF media grouped by loan application, with image preview,
  forced PDF download, camera capture, and review state. Per-owner presign
  throttling, 5 MiB/12-file caps, owner/application-bound staging keys,
  magic-byte checks, row-locked quota/replay handling, immutable canonical
  copies, no-store signed-link responses, opaque logging, legacy-key
  compatibility, deletion, and dual-namespace orphan cleanup preserve the
  security boundary. Generated contracts, 39 Loans/storage API tests, 23
  RLS/Admin-verification tests, 298 web tests, a seeded browser journey, web
  lint/typecheck, a Linux production build, tracking checks, and the one-head
  migration assertion pass. This bounded slice was subsequently completed by
  the purpose-specific video, visit-feedback, scanner, sanitizer, and retention
  work above; public Loans media, a universal asset library, and new reviewer
  roles remain non-goals.
- **Payment-method completion** (FR-10.3) is implemented in
  [PR #154](https://github.com/brollysolutions/client1/pull/154). UPI VPA and bank
  transfer remain on the provider-scoped RazorpayX path, while cashback,
  referral bonuses, and commissions can use an audited manual-cheque lifecycle.
  Approval, issuance, clearance-only ledger credit, pre-clearance failure, and
  post-clearance compensating reversal are serialized and idempotent. Raw
  destinations and cheque references are not persisted or returned; the
  additive provider/method migration, unchanged Admin-only RLS, generated
  contracts, API/web UI, security review, and database concurrency tests cover
  the completed scope. RuPay/card handling, customer/principal collection, a
  second live provider, and automatic failover remain explicit non-goals.
- **Lead assignment completion** (FR-4.2 and FR-4.3) was established in
  [PR #153](https://github.com/brollysolutions/client1/pull/153) and its automatic
  selection policy is updated in
  [PR #163](https://github.com/brollysolutions/client1/pull/163). Explicit
  Loans/Real Estate registration intent and Agent introductions create
  independent same-line journeys; active Telecallers now receive them through
  separate durable per-line round-robin cursors in stable creation order, with
  a bounded 15-minute retry when capacity is absent. OTP-proven
  registration binds same-mobile Agent leads without putting a lead ID or
  mobile in the shared link. Database uniqueness, fixed-search-path validation,
  row-locked selection, cursor zero-grant/RLS isolation, cross-line database
  validation, account-deletion closure, PII-safe audit/notifications, and
  concurrency coverage protect the workflow. Fresh evidence includes 188
  affected tests, a 25-test focused assignment/classification pass, Ruff across
  423 API files, and a migration round-trip with one Alembic head. The
  monolithic API suite exceeded 30 minutes without a final report and is
  inconclusive rather than passing; no API contract or web change was required.
- **Authenticated banner personalization** (FR-12.1 through FR-12.4 and
  FR-18.1) is implemented in
  [PR #152](https://github.com/brollysolutions/client1/pull/152). A closed
  versioned grammar evaluates consented Client journey,
  Agent activity, and optional coarse-location signals only after server-side
  identity/line validation. Private no-store dashboard placements expose
  display-only banners and Client offers; anonymous responses exclude all
  targeted content. Owner-only RLS, two-decimal latest-location storage,
  30-day purge, immediate revocation/deletion, fail-closed legacy handling,
  deterministic ranking, safe fallbacks, generated contracts, CMS controls,
  and Client/Agent browser journeys are covered by automated evidence.
- **Vehicle arrangements** (FR-7.1, OI-003) are implemented in
  [PR #149](https://github.com/brollysolutions/client1/pull/149). Clients optionally request one
  pickup during site-visit creation; platform Admin arranges transport and
  directly assigns an active real-estate Employee; the assignee completes or
  cancels it; and the owning Client follows a read-only status and safe
  post-assignment driver/vehicle projection. A dedicated row-locked state
  machine, database constraints/trigger, audit, notification, generated
  contracts, role-specific web surfaces, and API/direct-RLS tests preserve
  ownership, assignment, and business-line boundaries.
- **Registration/profile requirement alignment** (FR-3.3, FR-17.2) is
  implemented in [PR #148](https://github.com/brollysolutions/client1/pull/148). Ordinary
  Clients now register with name and an OTP-verified mobile, then may skip or
  save optional email, gender, income, occupation, and location. The same
  fields are editable and clearable in Profile settings, remain owner/Admin RLS
  protected, and are scrubbed during account deletion. Verified-email recovery
  remains explicit and enumeration-safe, while staff/Agent onboarding still
  attaches its mandatory email to a mobile-only identity.
- **Managed property/media submissions** (FR-7.3, FR-13.1 through FR-13.4,
  OI-002) is delivered in [PR #147](https://github.com/brollysolutions/client1/pull/147).
  The approved slice
  adds Client/Lead submission, Admin-only approval, private managed images and
  reviewer PDFs, approved public property images, quotas, content verification,
  owner/business-line RLS, and storage lifecycle cleanup. Videos, general media
  galleries, and feedback attachments remain explicit non-goals for this PR.

## Status by feature area

| Feature area | Complete | Partial | Not started | Coverage notes |
| --- | ---: | ---: | ---: | --- |
| Platform and segregation (FR-1.x) | 5 | 0 | 0 | Every mapped table and managed-media purpose has an explicit classification mode; database checks and provenance triggers enforce concrete operational lines while preserving reviewed global/identity exceptions. |
| Roles and access (FR-2.x) | 9 | 0 | 0 | Six role surfaces, server/RLS guards, Admin-managed field visibility, provenance-based lead-detail ownership, and the exhaustive Admin operational coverage audit are complete. |
| Authentication (FR-3.x) | 5 | 0 | 0 | OTP/password/session flows, dual-line client identity, support-assisted mobile change, and mobile-first registration with optional verified email recovery exist. |
| Leads (FR-4.x) | 6 | 0 | 0 | Explicit per-line intent, deterministic per-line round-robin assignment/retry, OTP account binding, Admin fallback, ownership, fixed Agent expiry, and Agent/Telecaller workflows are implemented. |
| Agent registration (FR-5.x) | 4 | 0 | 0 | OTP-verified application, KYC, Admin review, Agent ID, and owned-lead contact access exist. |
| Loans (FR-6.x) | 6 | 0 | 0 | Public pages/calculators, applications, configurable products/banks, progression, transactions, and fee cashback exist. |
| Real estate (FR-7.x) | 5 | 0 | 0 | Catalog, managed property submissions/media, inquiries, visits, deals, review, Employee work, and dedicated vehicle arrangements are implemented. |
| Commissions (FR-8.x) | 3 | 0 | 0 | Manual Admin entry, Agent earnings, approval, and provider-scoped RazorpayX or audited cheque payouts exist. |
| Referrals (FR-9.x) | 5 | 0 | 0 | Client codes, attribution, conversion accrual, Admin payout, ledger, and Sub Admin rules exist. |
| Payments (FR-10.x) | 4 | 0 | 0 | Property/principal collection remains prohibited; controlled outbound payouts support UPI VPA, bank transfer, and manual cheque with RazorpayX as the sole automated provider. |
| Notifications (FR-11.x) | 3 | 0 | 0 | In-app, web push, Admin major-action, and verified-email transactional notifications now use audited same-origin workflow destinations. |
| Banners/personalization (FR-12.x) | 4 | 0 | 0 | Approved content lifecycle now feeds authenticated, consented, line-validated Client/Agent placements through a closed fail-closed audience grammar; anonymous responses exclude targeted rows. |
| Media/uploads (FR-13.x) | 4 | 0 | 0 | Purpose-bound property image/PDF/panorama and Loans image/PDF/MP4 flows plus assigned-Employee visit feedback enforce scanning, sanitization/transcoding, private/public state, quotas, immutable snapshots, RLS, retention, deletion, and orphan cleanup. |
| Support (FR-14.x) | 4 | 0 | 0 | Central tickets, WhatsApp route, Admin triage/resolution, and structured mobile-change fulfilment exist. |
| Contact privacy (FR-15.x) | 4 | 0 | 0 | Agent-owned and Telecaller-assigned mobile access is locked; Employee raw/deny/provider-neutral invitation modes and least-data projection are enforced server-side. |
| Analytics (FR-16.x) | 3 | 0 | 0 | **Complete** in [PR #156](https://github.com/brollysolutions/client1/pull/156): Linux PostgreSQL/Redis verification passed 30 reporting service/API/RLS tests with one Alembic head; web lint, strict typecheck, 294 unit tests, and the 92-page production build passed. |
| Profile/account (FR-17.x) | 4 | 0 | 0 | Profile/settings, optional demographic/income/location details, transactions/support, deletion, retention, and Admin removal exist. |
| Location (FR-18.x) | 1 | 0 | 0 | Explicit nested opt-in stores only the latest two-decimal point for 30 days and erases it on revocation, personalization disable, or account deletion; CS-010 removes FR-18.2 Map/GMB integration from scope. |
| **Total** | **79** | **0** | **0** | **79 active requirements** |

## Done

The following requirements are complete on the evidence baseline:

- Platform and access: FR-1.1 through FR-1.5 and FR-2.1 through FR-2.9.
  Evidence includes `app/core/deps.py`, profile models, RLS migrations, role
  dashboards, minimized Admin operational projections, field-visibility
  oversight, controlled correction, append-only audits, policy inventories,
  and cross-role/cross-line tests.
- Authentication: FR-3.1 through FR-3.5 as amended by CS-001 and CS-005.
  Evidence includes mobile-first OTP/password/session flows, skippable optional
  email capture, verified-email-only recovery, dual profiles, replacement-number
  OTP intake, platform-Admin maker/checker review, session-generation revocation,
  linked-contact updates, collision rollback, and API/RLS/concurrency tests.
- Lead operations: FR-4.1 through FR-4.6. Evidence includes independent
  per-line journeys, explicit registration intent, deterministic round-robin
  same-line automatic assignment, bounded retry, OTP-proven Agent-lead binding,
  Admin assignment/release fallback, Telecaller follow-up, fixed
  first-attribution deadlines, audit/notifications, Agent history/countdown UI,
  and API/RLS/concurrency tests. Agent expiry was delivered in
  [PR #144](https://github.com/brollysolutions/client1/pull/144); assignment
  completion is in [PR #153](https://github.com/brollysolutions/client1/pull/153).
- Agent lifecycle: FR-5.1 through FR-5.4. Evidence includes public agent
  application intake, restricted uploads, Admin approval/rejection, Agent
  codes, Agent dashboards, and owned-lead visibility tests.
- Loans: FR-6.1 through FR-6.6. Evidence includes public loan/calculator
  routes, application progression, configurable loan types/banks, Telecaller
  transaction entry, documents, and processing-fee cashback. Compare Loan
  Offers (`/dashboard/loan-offers`) was redesigned to resolve real,
  Admin-published provider-offer data (interest rate, tenure, amount,
  processing fee, eligibility) instead of the thin `loan_types`/`banks`
  reference tables it previously read — sourced from the same anonymous
  public financial-products catalogue Explore's product page already used
  (`apps/web/lib/financial-catalog.ts`), via a new client-safe twin
  (`apps/web/lib/financial-catalog-client.ts`) since the page must run
  client-side to react to its localStorage shortlist
  (`apps/web/features/loans/loan-offers-store.tsx`, now keyed on
  `{offerId, productSlug}` rather than bank id). Offers are added to the
  shortlist from a new checkbox on Explore's lender-offer cards
  (`apps/web/features/loans/add-to-compare-button.tsx`, loan-category
  products only), resolved fresh against the catalogue and rendered as a
  side-by-side comparison table
  (`apps/web/features/loans/loan-offers-view.tsx`) mirroring the real-estate
  Bookmarks/Compare pattern. The prior placeholder metric grid (loan-type/bank
  counts inflated by unbounded dev-DB seed data) was removed. Fresh evidence
  ([PR #228](https://github.com/brollysolutions/client1/pull/228)): `pnpm
  lint`, `pnpm typecheck`, and all 421 web unit tests across 66 files pass,
  including 5 new tests for the extracted `resolveShortlistedOffers` pure
  function; `pnpm build` compiles, typechecks, and generates all 93 pages
  before the same pre-existing Windows-host `EPERM` standalone-symlink
  failure recorded elsewhere in this table, confirmed pre-existing here via a
  stash-and-rebuild check; the feature-tracking co-change guard passes. Live
  verification via Playwright MCP against the restarted `client1-web-1`
  container and the seeded demo Client account confirmed the real flow end
  to end: adding a real offer to compare from an Explore product page, the
  Compare page rendering the correct provider/interest-rate/tenure/amount/
  processing-fee/last-verified data and Apply link, removing the offer, and
  the empty state — zero console errors throughout. `pnpm test:e2e --
  dashboard-navigation.spec.ts` ran against the same container (2 passed, 10
  failed in 11.4m); every failure traces to the shared dev stack's
  already-exhausted `OTP_RATE_LIMIT_PER_IP` blocking the shared
  `registerClient`/`logIn` helper before reaching any changed code, the same
  pre-existing infrastructure limitation recorded against PR #223/#225/#226,
  not a regression from this change.
- Real-estate core: FR-7.1 through FR-7.5. Evidence includes dedicated
  site-visit vehicle arrangements with Client request/read, Admin fulfilment,
  direct Employee assignment, audit/notifications, and owner/assignee RLS;
  managed Client/Agent/Sub Admin property submission, Admin-only review,
  private/public
  media lifecycle, property deals, site visits, employee tasks/documents,
  client progress surfaces, and the absence of any property-payment collection
  path. `GET /api/v1/properties` (`apps/api/app/api/v1/properties.py`) is
  hardened against legacy `structured_details` rows that predate a
  since-tightened field requirement (e.g. `project_residence` rows missing
  the now-required `amenities_description`): one such dev-DB row was
  raising an unhandled `pydantic.ValidationError` on every list/detail
  request, 500ing the whole authenticated catalog for every Client/Agent/
  staff user. `_property_data` mirrors `app/api/v1/public_catalog.py`'s
  pre-existing `_public_property_data` fix for the anonymous catalog:
  validate `structured_details` separately and fall back to `null` with a
  logged warning rather than failing the whole row. Covered by a new
  regression test, `test_malformed_legacy_details_do_not_break_dashboard_catalog`
  in `test_properties_api.py`.
- Money programs: FR-8.1 through FR-8.3; FR-9.1 through FR-9.5; FR-10.1,
  FR-10.2, and FR-10.4. Evidence includes manual commission agreements,
  client-only referral attribution, controlled payout creation/approval,
  idempotent settlement, ledger linking, and audit/reconciliation tests.
- Notifications: FR-11.1 through FR-11.3. Evidence includes in-app feeds,
  browser push subscriptions/delivery, Admin major-action notifications and
  broadcasts, same-origin validation at the API, email, web-rendering, and
  service-worker boundaries, plus transactional email copies only to verified
  active addresses when explicitly enabled.
- Support and communication: FR-14.1 through FR-14.4 and FR-15.1 through
  FR-15.4. Evidence includes central support tickets, structured mobile-change
  fulfilment, Admin triage, existing browser WhatsApp links, locked
  Agent/Telecaller mobile rules, Admin-controlled least-data projection, and
  expiring/revocable provider-neutral Employee invitations. No WhatsApp API
  integration is present or planned by this slice.
- Account lifecycle: FR-17.1 through FR-17.4. Evidence includes role-aware
  settings/navigation; optional, editable, and clearable gender/income/
  occupation/location details; transaction and support surfaces;
  password-confirmed self-deletion; Admin deletion; immediate profile-PII scrub;
  de-linking; and seven-year retention purge behavior.
- Media controls: FR-13.1 through FR-13.4. Evidence includes a managed Real
  Estate image/PDF/panorama lifecycle and workflow-bound Loans image/PDF/MP4
  galleries; assigned-
  Employee property-visit feedback attachments; private preview/download and
  approved property publication; camera capture; bounded signed uploads;
  fail-closed ClamAV scanning; Pillow/FFmpeg sanitization and transcoding;
  immutable canonical copies; owner/application/assignment binding; database
  ready-video constraints; RLS, replay, concurrency, rate-limit, retention,
  deletion/account cleanup, and orphan-cleanup tests.
- Personalization: FR-12.1 through FR-12.4 and FR-18.1. Evidence includes the
  versioned audience schema, server-side Client/Agent line proof, consented
  workflow/location matching, private display-only placements, public
  non-leakage, deterministic ranking, owner-only preference RLS, immediate
  revocation/deletion, scheduled retention, API/contract/web tests, and seeded
  Client/Agent Playwright journeys.

## Remaining

| Requirement | Status | Implemented slice | Remaining work |
| --- | --- | --- | --- |
| FR-1.1 | Complete | Every mapped table and managed-media purpose is inventoried; operational rows require one immutable Loans/Real Estate tag, parent/source copies must match, and only reviewed staged/global/identity exceptions remain nullable or allow `both`. | Preserve the exhaustive ledger and migration/negative tests for every future table, relation, content audience, and media purpose. |
| FR-2.2 | Complete | Admin dashboards cover users, leads, tasks, agents, loans, deals, payouts, content, audit, reports, and a paginated Operational records workspace. The exhaustive contract classifies every mapped table and current platform-scope policy. The original eight view gaps are closed with minimized generated contracts, soft-deleted contact redaction, per-line Client profile context, `private, no-store`, accessible UI, and platform-Admin/negative-role PostgreSQL evidence. Read-only Field visibility and Card & insurance tabs safely project persisted policy metadata and submitted workflow metadata without updater, applicant, contact, form-answer, provider-snapshot, or financial-fact data. The approved-property correction is a typed, platform-Admin-only, reason-required staged command that preserves the live listing and approved media until re-review. All seven named operational mutation families have append-only, same-transaction, value-minimized audit coverage: `banners`, `content_blocks`, `loan_applications`, `offers`, `property_deals`, `referral_bonus_config`, and `tasks`. | Preserve protected secrets/location/media, immutable ledgers, command-bound updates, explicit least-data projections, request-scoped RLS, and safe audit details as new tables and workflows are added. |
| FR-2.8 | Complete | Lead name and journey notes carry immutable creator descriptors; Agent and Client edits follow explicit lifecycle cutoffs, Admin corrections preserve ownership and require an audited reason, and Telecaller notes remain append-only activities. Service checks, row locks, command-specific RLS, and a database trigger deny cross-owner, cross-role, cross-line, lifecycle, allowed-column, and descriptor-planting bypasses. | Preserve the ownership initializer/backfill, least-data no-store response, audit-value minimization, and direct SQL denial tests when adding future editable lead-detail paths. |
| FR-4.2 | Complete | Agent-introduced leads are atomically attributed and assigned through a durable, active-only same-line round-robin cursor, queued for bounded retry without capacity, and bound to a same-mobile Client only after OTP-proven registration. | Preserve global Agent ownership, expiry deadlines, generic-link authority boundaries, stable Telecaller order, cursor isolation, and concurrency tests as the workflow evolves. |
| FR-4.3 | Complete | Registration captures explicit one/both-line intent while retaining both Client profiles; each requested journey is independently bound and assigned through its line's separate round-robin cursor without cross-line leakage. | Preserve explicit intent, per-line uniqueness, deterministic assignment ordering, and account-deletion closure. |
| FR-10.3 | Complete | Cashback, referral bonuses, and commissions support UPI VPA and bank transfer through an explicit RazorpayX provider adapter plus an audited manual-cheque lifecycle. Cheque approval does not credit the ledger; issue, clearance, failure, duplicate/concurrent settlement, and compensating reversal are server-controlled, masked, and covered by migrated database tests. | Preserve provider scoping, Admin authorization, caps, raw-destination minimization, row-lock/CAS idempotency, account-deletion retention, and the no-card/no-failover boundary when adding future providers. |
| FR-11.2 | Complete | Every notification producer, Admin broadcast, web push, public banner CTA, and transactional email action uses a same-origin relevant route; verified active email addresses can receive best-effort transactional copies when enabled. | Maintain the producer inventory as future events are added; no marketing or unverified-email delivery is implied. |
| FR-12.1 | Complete | The placement API retains one eligible banner per default, personalized, and action layer through a closed, versioned, fail-closed audience grammar. The user's September 2026 UI direction suppresses all promotional dashboard banners while preserving campaign editing previews and eligible offers. | Maintain schema/version and negative-rule tests when new dimensions are proposed; preserve the approved dashboard presentation exception. |
| FR-12.2 | Complete | The server proves Client line ownership, forces Agents to their active profile line, ranks exact-line/`both` content deterministically, and keeps Agents off customer offers. | Preserve server-side line proof and role separation for future placements. |
| FR-12.3 | Complete | Sub Admin authoring and Admin banner approval validate the closed grammar; only eligible consented users receive personalized rows, with public and cross-role negatives. | Keep approval and anonymous allowlist tests alongside future CMS changes. |
| FR-12.4 | Complete | Existing workflow facts and optional coarse location drive auditable, consented banner/offer placement without clickstream or inferred demographics. | Treat any new signal source as a separately approved privacy/security change. |
| FR-13.1 | Complete | Real Estate has private review/approved public image and panorama media; Loans has a private per-application image/PDF/MP4 gallery with processing and review state. | Preserve purpose-specific publication and keep Loans media private when future gallery work is proposed. |
| FR-13.2 | Complete | Agent KYC, loan/task documents, banners, property submissions, and assigned-Employee property-visit feedback have managed upload flows with applicable browser capture. | Require a separately approved purpose, audience, and retention policy for any new attachment surface. |
| FR-13.3 | Complete | Managed property, Loans, and feedback media enforce size/type/signature limits, fail-closed malware scanning, image metadata normalization, panorama geometry checks, and bounded Loans H.264/AAC transcoding before access/publication. | Preserve fail-closed production scanning and re-review codec/geometry/limit policy before accepting new formats. |
| FR-13.4 | Complete | All completed media purposes enforce quotas/rates, canonical snapshots, processing recovery, 7/90-day retention where applicable, account deletion, and scheduled orphan/lifecycle cleanup. | Add lifecycle, deletion, and orphan evidence alongside every future media purpose. |
| FR-16.1 | Complete | [PR #150](https://github.com/brollysolutions/client1/pull/150) adds formula-safe Excel export alongside the existing CSV export, with the same capped result set and truncation signal. Linux PostgreSQL/Redis verification passed the reporting service/API/RLS suite; the web production build completed. | Maintain bounded exports, formula-safe cell writing, and current verification coverage. |
| FR-16.2 | Complete | Reports filter by business line and a selected multi-Agent list; the list is the ad hoc group filter, with no persistent group/team model added. PostgreSQL-backed service/API/RLS tests passed. | Preserve the server-side platform-Admin guard and the business-line predicates when filters evolve. |
| FR-16.3 | Complete | The Agents report returns and renders Loans/Real Estate business-line team performance summaries, retaining per-Agent sorting and selective views. PostgreSQL-backed aggregate tests passed. | Preserve line-scoped team totals and anti-fan-out aggregate coverage. |
| FR-18.1 | Complete | An explicit nested opt-in stores only the latest server-rounded two-decimal point, omits stale/unavailable matches, purges after 30 days, and erases on revoke/disable/deletion without logging coordinates. | Maintain the retention job and location-free audit contract. |

## Evidence map

Use these areas when re-validating a status change:

- Auth and profiles: `apps/api/app/api/v1/auth.py`,
  `apps/api/app/services/auth_service.py`, profile/user models, auth tests.
- Authorization and segregation: `apps/api/app/core/deps.py`,
  `apps/api/app/db/session.py`, Alembic RLS migrations, `test_*_rls.py`.
- Operational modules: API routes/services/models plus their matching web
  feature, generated contract, and API/web tests.
- Money and retention: payout/referral/commission/cashback/account-deletion
  services, scheduler jobs, migrations, audit tests, and `SECURITY.md`.
- Public/CMS: public catalog service, banner/offer/content/property APIs,
  CMS scheduler jobs, and public rendering tests.

## Mandatory maintenance

Every product-code change under `apps/`, `packages/contracts/`, `infra/`,
`scripts/`, or a root Docker Compose file must update both this file and
[`implementation-plan.md`](implementation-plan.md) in the same commit or PR.

At feature start:

1. Re-check the affected requirement against current code/tests and mark the
   plan item **In progress**.
2. Record the feature branch/PR placeholder, assumptions, and intended
   verification.
3. Tell the user the recommended Codex model and reasoning effort before the
   first implementation edit.

Before shipping:

1. Change only statuses supported by fresh code/test evidence.
2. Recalculate the totals and weighted coverage when a status changes.
3. Link the implemented evidence and PR, move the plan item to **Done** or
   return it to **Planned**, and select the next priority.
4. Never mark a requirement Complete from scaffolding, filenames, or a passing
   unrelated test.
