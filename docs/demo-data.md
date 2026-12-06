# Local demo data

## Manual November payroll rehearsal

Use this roster with the [ten client cases and expected-pay worksheet](dashboard-manual-test-plan.md#manual-ten-client-walkthrough). You create the accounts and perform every business action. The preparation command supplies the historical attendance before you open the first case.

### Use the existing database on dev.dhanadhara.com

Run the following in your droplet SSH session as `deploy`. Keep the existing database, volumes, users and hostname. Confirm the site's tester IP allowlist and mock OTP delivery before creating the roster. Use fictional records throughout. Keep the agreed rehearsal password confined to these new application logins.

1. Before provisioning, check the existing November state. This command also works on releases that predate the walkthrough module. It prints three booleans.

   ```bash
   cd /opt/dhanadhara
   ./infra/dev-droplet/dc.sh exec -T postgres sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
   BEGIN READ ONLY;
   SELECT current_database() = 'app' AS shared_dev_db,
          EXISTS (SELECT 1 FROM attendance_month_revisions
                  WHERE month = DATE '2026-11-01' AND reopened_at IS NULL) AS november_closed,
          EXISTS (SELECT 1 FROM payment_runs
                  WHERE month = DATE '2026-11-01' AND category = 'salary') AS salary_run_exists;
   ROLLBACK;
   SQL
   ```

   Expect `t | f | f` on the documented shared database. If November is already closed or has salary runs, preserve that history and pause the rehearsal before account setup. Completing payroll in a different open month would require a fixture and worksheet for that period. The hosted readiness check also detects a prior close that was later reopened.

2. Once the reviewed hosted command is in an approved release on the droplet's tracked `main`, follow the [dev droplet update procedure](../infra/dev-droplet/README.md#updating). Check that the working tree is clean, the fetched release is the intended one, and the API exposes both hosted options before creating any accounts.

   ```bash
   git status --short --branch
   git fetch origin main
   git log -1 --oneline FETCH_HEAD
   git grep -n -e '--hosted-dev' -e '--readiness' FETCH_HEAD -- apps/api/app/scripts/manual_walkthrough.py
   ```

   After confirming the approved release and both flags, run the update and readiness check. Wait for the API and scheduler to be healthy.

   ```bash
   git merge --ff-only FETCH_HEAD
   ./infra/dev-droplet/dc.sh config --quiet
   ./infra/dev-droplet/dc.sh restart api scheduler
   ./infra/dev-droplet/dc.sh ps
   walk() { ./infra/dev-droplet/dc.sh exec -T api uv run --no-sync python -m app.scripts.manual_walkthrough --hosted-dev "$@"; }
   walk --readiness
   ```

   The fixture itself has no web or dependency changes. Apply the droplet guide's rebuild steps to any other changes included in the approved release. Readiness checks the configured and connected database, development origin, mock payments and historical policy. A refusal gives the unmet prerequisite. Keep existing payroll runs and shared attendance policy intact.

3. For a fresh run, readiness should report `0/30` identity pairs before registration. A partially completed run can resume after you verify that the reported accounts belong to this exercise. Leave any previous run's accounts and transactions intact. On the hosted site, complete the roster, grants, team setup and lead introductions in steps 1–3 below. Verify both identifiers before activating staff. Use a separate browser profile or sign out when switching roles.

4. After all 15 staff are active, run the following in the same SSH shell. In a new shell, change back to `/opt/dhanadhara` and define `walk` again. Proceed to the first case only after the second command verifies all 450 dates.

   ```bash
   walk
   walk --check
   ```

   Save the 15-row attendance report with your worksheet. Expect 30 dates per login, 240 in Loans and 210 in Real Estate. These are **roster totals**. The Admin dashboard includes other dev staff. Month close applies to the entire database. Coordinate November close with the teams using that month. If other staff or reservations appear in a payment draft, leave the draft untouched and coordinate with its owner. Approve rehearsal payments only after matching every selected recipient, source reference and amount to the worksheet.

### Prepare the local workspace

Use a dedicated development stack with its own PostgreSQL database named `app_manual_walkthrough`, Redis and storage. Point the API, scheduler and attendance command at that same database. Keep the browser on localhost, enable local mock OTP delivery, and use the mock payment configuration with empty Razorpay keys and live batch release off. Use development-only verification codes and synthetic documents. Start with the schema at Alembic head and an existing local Main Admin. In a fresh stack the existing `app.scripts.seed_admin` command bootstraps that separate Main Admin. Run the rehearsal without the comprehensive demo or role-walkthrough seeds because both create case history.

For Compose, choose a new project name and fresh volumes, bind its published ports to loopback and set `POSTGRES_DB=app_manual_walkthrough` before its first startup. In this project's API and scheduler settings use `DATABASE_URL` with the same database name through `pgbouncer:5432`, `ENV=development`, `OTP_EXPOSE_HINT=true` and local mock delivery. Use the same Compose project name for every `exec` command. The standard API startup runs the migrations. Confirm the database target from this stack with `docker compose exec -T postgres psql -U app -d app_manual_walkthrough -c "select current_database()"` when using the default development database user.

1. As Main Admin, create staff accounts from the roster. Use platform scope for Sub Admins and Admin, and department scope for Telecallers and Officers. Complete each first-login password setup with the shared password agreed for this local exercise. Use the same password when registering the Clients and completing Agent onboarding. The roster lists proposed identities. Check the login and displayed role as you activate each one.
2. Approve the four synthetic Agent applications and finish their account setup. Give each Team Manager view, edit and review in their department, each Account Manager view, prepare and payroll, and each Relationship Manager view and follow-up with their department's two Agents. Give ALL these three assignments plus Media Sub Admin view and edit in both departments. Create a Telecaller team and an Officer team per department, managed by its Team Manager. Confirm there is an active published loan product, an active bank and an approved active property listing.
3. Reserve the ten client logins. For **L02, L03, R01, R03 and R05**, sign in as their listed Agent and capture the intended mobile as a lead **before registering that client**. Registration binds the mobile to the existing lead. Use the normal client registration and verification flow for all ten. Select the matching department. Record the lead reference where available. You can do each introduction and signup immediately before its case.
4. After staff activation, run the attendance command below once in the API runtime. It matches the 15 staff profiles using both mobile and email. It creates missing November enrollments, reads the effective session-clock policy and respects department holidays. On an empty policy table it initializes the local November policy with a 09:30–18:30 shift, Sundays off and paid casual leave. Leave the month open for manual review.

```sh
uv run python -m app.scripts.manual_walkthrough
uv run python -m app.scripts.manual_walkthrough --check
```

Run these from `apps/api` or prefix them with `docker compose exec -T api` for a dedicated Compose stack. The check prints CSV with the login suffix, department, recorded dates, attendance codes and loss-of-pay days. Expect 15 people with 30 dates each, 240 staff-days in Loans and 210 in Real Estate. Save the output with your worksheet before month close. A mismatch, an already closed month, or a conflicting saved record stops preparation. Resolve the reported prerequisite before rerunning. The existing cases, payroll decisions and account passwords belong to the operator.

### Login roster

Each row is a distinct fictional account. Use `manual.<last three digits>@example.com` for its email, for example `manual.115@example.com`. On a form with a +91 country selector, enter the last ten digits. Keep the shared local password and one-time setup information off the worksheet.

| ID | Display name | Mobile login | Role and work |
| --- | --- | --- | --- |
| L01 | Asha Rao | +919400000101 | Loans client |
| L02 | Vijay Sen | +919400000102 | Loans client |
| L03 | Neha Das | +919400000103 | Loans client |
| L04 | Arun Shah | +919400000104 | Loans client |
| L05 | Isha Roy | +919400000105 | Loans client |
| R01 | Tara Jain | +919400000106 | Property client |
| R02 | Ravi Dev | +919400000107 | Property client |
| R03 | Maya Pal | +919400000108 | Property client |
| R04 | Anil Soni | +919400000109 | Property client |
| R05 | Diya Saha | +919400000110 | Property client |
| LA1 | Nila Mehta | +919400000111 | Loans Agent · L02 |
| LA2 | Om Batra | +919400000112 | Loans Agent · L03 |
| RA1 | Ira Sethi | +919400000113 | Real Estate Agent · R01, R03 |
| RA2 | Amar Nath | +919400000114 | Real Estate Agent · R05 |
| LT1 | Rina Lal | +919400000115 | Loans Telecaller · L01–03 |
| LT2 | Jay Paul | +919400000116 | Loans Telecaller · L04–05 |
| RT1 | Mira Dey | +919400000117 | Real Estate Telecaller · R01–03 |
| RT2 | Dev Nair | +919400000118 | Real Estate Telecaller · R04–05, R03 handoff |
| LO1 | Uma Dhar | +919400000119 | Loans Officer · L01–03 |
| LO2 | Kiran Raut | +919400000120 | Loans Officer · L04–05 |
| RO1 | Sara Gill | +919400000121 | Real Estate Officer · R01–03 |
| RO2 | Amit Jha | +919400000122 | Real Estate Officer · R04–05 |
| LTM | Vani Kale | +919400000123 | Loans Team Manager |
| LAM | Raj Vora | +919400000124 | Loans Account Manager |
| LRM | Leela Ghosh | +919400000125 | Loans Relationship Manager |
| RTM | Gita Bose | +919400000126 | Real Estate Team Manager |
| RAM | Ajay Seth | +919400000127 | Real Estate Account Manager |
| RRM | Nita Bedi | +919400000128 | Real Estate Relationship Manager |
| ALL | Mohan Dutt | +919400000129 | All assignments, both lines · Loans payroll calendar |
| ADM | Hema Puri | +919400000130 | Platform Admin · independent release |

## Comprehensive demo

The comprehensive demo dataset populates the implemented Admin, Sub Admin,
Client, Agent, Telecaller, and Employee workspaces with deterministic synthetic
records. It is a public development fixture, not a production bootstrap.

Run it from the repository root with the local Docker stack healthy:

```bash
docker compose exec -T api uv run python -m app.scripts.seed_demo --verify
```

The command is idempotent. It reconciles the fixed demo accounts, inserts only
missing rows from its UUID namespace, creates three synthetic media examples
through the existing local managed-upload paths, and then verifies every login
and primary role API. It refuses to run unless `ENV=development`.

Use `--credentials` to print the roster without writing data, or `--skip-media`
when intentionally running without object storage or ClamAV. A media skip is not
proof that upload-backed UI works. The development droplet writes demo media to
its dedicated DigitalOcean Space (`infra/dev-droplet/README.md`, step 4b).

## Credentials

Login: <http://localhost:3001/login>

| Workspace | Mobile | Password | Scope |
| --- | --- | --- | --- |
| Admin | `+919000001001` | `Demo@1234` | Platform |
| Admin (checker) | `+919000001002` | `Demo@1234` | Platform |
| Sub Admin | `+919000001003` | `Demo@1234` | Platform + payout-request preparation |
| Client | `+919000001004` | `Demo@1234` | Loans + Real Estate |
| Client (referred journey) | `+919000001005` | `Demo@1234` | Loans + Real Estate |
| Agent | `+919000001006` | `Demo@1234` | Loans |
| Agent | `+919000001007` | `Demo@1234` | Real Estate |
| Telecaller | `+919000001008` | `Demo@1234` | Loans |
| Telecaller | `+919000001009` | `Demo@1234` | Real Estate |
| Employee | `+919000001010` | `Demo@1234` | Loans |
| Employee | `+919000001011` | `Demo@1234` | Real Estate |

The first Admin becomes Main Admin only when the database has no existing Main
Admin. On an established local volume, the seeder preserves the existing Main
Admin and creates both demo Admins as ordinary platform Admins. This avoids
silently reassigning an unrelated account; use a deliberately fresh local
database when testing Main-Admin-only provisioning controls.

## Populated journeys

The dataset includes representative records for:

- assigned and due leads on both lines, Agent-introduced leads, Telecaller call
  activity, and converted/closed history;
- active, closed, and new loan applications, one transaction-history entry,
  and a sanitized synthetic salary-slip PDF;
- approved catalogue properties, Agent/Sub Admin submissions in pending,
  approved, and rejected states, bookmarks, enquiries, site visits, deals, and
  an assigned vehicle pickup;
- Employee document-collection, background-check, overdue, and property-visit
  tasks, including a confirmed synthetic task PDF and sanitized visit photo;
- pending/paid payouts, fee cashbacks, Agent commissions, referral rules,
  pending/paid referrals, and recipient transaction ledgers without calling a
  payment provider;
- live/pending banners, active/draft offers, published/draft content, support
  tickets, agent applications, per-role notifications, and audit examples.

Existing migration-owned Financial Product forms and configured providers are
reused. The seeder deliberately does not invent lender identities or logos,
create fake KYC references, call email/voice/push/payment providers, or weaken
authorization/RLS. Those boundaries need their real UI flows or separately
approved source material.

## Bulk test data

For volume and edge-case testing, a second, much larger dataset sits beside
the curated demo accounts:

```bash
docker compose exec -T api uv run python -m app.scripts.seed_bulk --verify
```

It is development-only, idempotent and resumable (every row has a fixed
UUIDv5 id in its own namespace and is inserted only when missing), and it
never touches the demo accounts above or any unrelated row. `--credentials`
prints the roster; `--skip-media` writes rows only. Like the demo seeder, a
rerun restores each bulk account's password and planned account status.

The bulk Telecallers and Employees are active staff, so on a shared
environment the normal round-robin also assigns new real leads and tasks to
them.

All bulk accounts use the same password as the demo accounts (`Demo@1234`) on
mobiles `+91 92000 xxxxx`:

| Accounts | Mobiles | Notes |
| --- | --- | --- |
| 2 Admins | `+919200000101`-`102` | Ordinary platform Admins; never Main Admin |
| 9 Sub Admins | `+919200000111`-`119` | 01-05 manage the five teams; 06-07 may prepare payout requests |
| 15 Telecallers | `+919200000131`-`145` | 01-08 Loans, 09-15 Real Estate; 08 suspended; 07 and 15 in no team |
| 15 Employees | `+919200000151`-`165` | 01-08 Loans, 09-15 Real Estate; 15 inactive; 08 in no team |
| 15 Agents | `+919200000171`-`185` | 01-08 Loans, 09-15 Real Estate (with RERA codes); 15 suspended |
| 195 Clients | `+919200010001`-`10195` | 001-085 Loans, 086-170 Real Estate, 171-195 both lines |
| 1,806 coverage clients | `+919200020001`-`21806` | One line each; see "Per-person coverage" below |

The teams are Loans callers A and B, Real Estate callers, Loans field team and
Real Estate field team.

What it covers:

- 110 published listings across all nine property subtypes, sale and rent,
  every RERA applicability, ready and under construction, each passing the
  same `SubmissionFacts` validation as a real submission; 3-6 gallery photos
  each and a 360 panorama on every third; 24 submissions (pending, approved,
  rejected) with photos, panoramas and a PDF.
- Leads in every status (direct, Agent-introduced, expired Agent protection,
  released, unassigned) with call activity and overdue, due and upcoming
  callbacks.
- Loan applications in all 13 statuses across the configured loan products,
  with form answers validated against each product's own form, sanction and
  fee details, transaction history, and loan documents (some verified, some
  with review notes); credit-card enquiries.
- Bookmarks, enquiries, site visits, vehicle pickups and property deals in
  every status.
- Employee tasks of every type in every status, with collected documents and
  visit photos.
- Fee cashbacks, commissions and referrals in every status, and payouts in all
  eight maker/checker and gateway states with matching ledger rows. Gateway
  ids are synthetic; no payment provider is called.
- Support tickets in every status and category, two notifications per staff
  account and per sampled client, and audit examples.
- Account states: suspended and pending-password-reset users; pending,
  suspended and inactive profiles; five profiles per line with no activity at
  all for empty-state screens.

### Per-person coverage

Every active Telecaller, Employee and Agent sees at least five records for
every value of every filter on their own screens, so any filter can be tested
from any account:

- Telecallers: each lead status, each last call outcome (and "not called"),
  each interest level, each referral source (direct, Agent, client), and, on
  Loans, each of the 13 loan statuses. 120 coverage clients per Loans
  Telecaller and 48 per Real Estate Telecaller.
- Employees: each task status and task type, the same lead filters through
  their tasks' leads, and, on Real Estate, assigned, completed and cancelled
  vehicle pickups.
- Agents: each lead status including Expired (45 introduced clients each), each
  commission status, and, on Real Estate, pending, approved and rejected
  listings.

`test_seed_bulk.py` checks these minimums from the plan, and a run against the
API confirmed them for every account.

Not included, on purpose: banners, campaign artwork and videos (use
`seed_demo` for those), and Aadhaar/PAN or other KYC images. Media is written
directly at the upload services' canonical keys, so seeding does not use up
any account's hourly upload quota.

## Reruns and local state

Rerunning is safe and refreshes the known password for the fixed demo accounts.
It does not delete unrelated data or clean a test-polluted database. The command
stops on any collision where a demo mobile, email, or deterministic UUID belongs
to another account rather than taking that identity over.

The output from `--verify` is the authoritative quick check: all eleven accounts
must report a successful login, their expected role and line, and non-empty
representative data from their primary RLS-backed APIs. A skipped or failed
verification is not a passing demo-data setup.

## Walk through payroll and bulk payments

For the full API and scheduler rehearsal, use a local development database with fictional recipients and empty provider credentials (mock mode: no external call, no money moved). Start the API, its dedicated scheduler and the web app. Use a separate environment for RazorpayX Test Mode.

1. Give two synthetic Sub Admins Account Manager **View** and **Prepare** for Loans. Add **Access employee payroll** for the managers responsible for salaries. Use a separate platform Admin for release.
2. Enroll an Officer, a Telecaller and a Sub Admin (for example a Team Manager) in attendance for the department. Close a completed month after resolving attendance exceptions. In **Payments → Payment settings**, enter a salary structure for each person, effective by their employment date in that month, with any standing Provident Fund, Gratuity and Professional Tax in rupees and the TDS percentage. Add a designation for the payslip.
3. Sign in as each employee. Open **My pay and payments**, submit a synthetic payment destination, then have Finance verify it against its approved test records.
4. In **Payments → Prepare salaries**, an Account Manager whose payroll grant covers every department can close the pay month in **Attendance for <month>**; closing prepares an unowned draft per department (the scheduler also does this at 06:00 IST on the 1st). Both managers choose Loans and the same month. The first claim owns the draft (**Claim draft**), and the claimant's own salary moves to another preparer. The other manager sees the same run and its named owner. As Admin, reassign the draft to the second manager with a reason.
5. Optionally, as a Team Manager, open **My team → Payroll**, check the team's payroll progress and request a performance bonus or an Officer's petrol allowance; as an Account Manager, accept or reject it under **Team Manager requests** in Payments → Prepare salaries. The new owner reviews attendance and eligible awards (filter by team if needed). Pay is the monthly salary divided by the month's working days (days minus Sundays), less unpaid days. Enter the performance bonus, allowance or Officer-only petrol allowance, adjust a pre-filled deduction or the TDS rate with a reason, check each Gross Salary and Net Salary, save the selection, and submit. In **Needs your approval**, the independent Admin reviews the recipients, destinations, total and handoff history and releases the run.
6. Watch the individual transfers after the scheduler dispatches them. In mock mode each transfer settles as soon as it is dispatched; the training scenarios below and RazorpayX Test Mode cover failures, retries and reversals. An approved payslip is available before settlement. A payment receipt is available for the settled transfer. Open the recipient document and choose **Print or save PDF**. The payslip shows the designation, masked bank details, working and payable days, earnings with their structure amounts, deductions and the Net Salary in words.
7. Repeat with an earned commission, accrued referral bonus, fee cashback or finalized agent prize using **Prepare other payments**. Verify each source and department. To rehearse TDS, set a rate in **Payment settings → TDS for Agents and Clients** first: the run shows each Gross Income, TDS and Net Income, the transfer pays the Net Income, and the Agent or Client sees the split on the transaction and receipt.

### Load the payment training scenarios

Run the following commands after the standard demo roster exists. The seed runs only with `ENV=development` and rejects configured provider credentials and live batch release. Bank transfers wait under synthetic `pout_training_` gateway ids, and each outcome (settled, failed, reversed, retried) is applied as the matching RazorpayX webhook event through the normal settlement path; the queued transfer stays in flight. Both commands print an inventory of states with no bank details.

```bash
infra/dev-droplet/dc.sh exec -T api uv run python -m app.scripts.seed_payment_scenarios
infra/dev-droplet/dc.sh exec -T api uv run python -m app.scripts.seed_payment_scenarios --verify-only
```

Open **Payments**, choose **April 2024**, then select the department. This fixed training month keeps payroll practice separate from the current attendance close. The first seed refuses a month containing existing employment, attendance, or a close. A fresh development database receives a sample attendance policy if no policy exists. Reruns preserve operator edits.

| Where to look | Scenario |
| --- | --- |
| Loans payroll | Account Manager handoff, Officer settlement with contest prize, performance bonus and petrol allowance, standing PF, Professional Tax and 1% TDS on Officers, Telecaller failure eligible for retry, zero-net payslip, a recipient excluded pending destination verification, and a supplemental arrears correction awaiting approval |
| Real Estate payroll | Mid-month joiner with a failed attempt followed by a settled retry, reversed salary and compensating ledger entry, queued transfer, and cheque awaiting issuance |
| Loans bulk queue | Cashback draft, referral returned for correction, and finalized Agent prize submitted for approval |
| Real Estate bulk queue | Earned Agent commission submitted for approval |
| My pay and payments | Approved original payslip, masked destination and reference, settlement receipt, reversal status, and separation between recipients |

On loopback installations the training accounts use the standard demo password. Hosted training identities receive individual random passwords and inactive staff profiles. The two historical manager identities have suspended logins and pending grants. Existing authorized Finance users can inspect the seeded runs, and an Admin can hand a draft to an active Account Manager. The two training Account Managers have mobiles ending in **8501** and **8502**, starting with `+91900000`. The Loans recipients use endings **8503–8506**, and Real Estate recipients **8507–8510**, in the order shown by their training role names. The ordinary demo Admin checker can approve. The seed creates its own loan cashback and property commission. A previously settled demo payment keeps its original earning record.

### RazorpayX Test Mode

Use a separate development instance and a RazorpayX account authorized for Test Mode. Select Test Mode in RazorpayX and provision only its test credentials, test source account, webhook signing secret and synthetic beneficiaries through the existing server-side configuration. Configure the provider to deliver signed payout events to the existing Razorpay webhook. Set test payout and daily caps. Verify a provider reference, amount, status, settlement and any reversal in both systems. Availability of individual banking rails depends on the test account. [RazorpayX payouts](https://razorpay.com/x/payouts/) · [RazorpayX test experience](https://razorpay.com/blog/business-banking/razorpayx-payouts-experience/)

Finance reconciles a closed shadow month with its approved payroll before authorizing live batch release. Real transfers require explicit server configuration and operational sign-off.

## Role walkthrough

A named login for every role, each with enough data to click through payments,
payroll and the round 4 screens. Run it on a development database that already
has a Main Admin (for example after `seed_demo`):

```bash
docker compose exec -T api uv run python -m app.scripts.seed_role_walkthrough
docker compose exec -T api uv run python -m app.scripts.seed_role_walkthrough --credentials
docker compose exec -T api uv run python -m app.scripts.seed_role_walkthrough --reset-passwords
```

The seed refuses to run unless `ENV=development`, both Razorpay keys are empty
and live batch release is off. It switches off email and push copies of
notifications for its own process, so it calls no SMS, email, push or payment
provider. New accounts get random passwords that pass the password policy; they
are printed once, in the credentials table, and never stored. A rerun prints
"(unchanged)" and keeps them; `--reset-passwords` replaces the passwords of this
roster only. `--credentials` prints the roster without writing anything. Hosted
accounts stay active: unlike the payment training seed, this roster is never
suspended on a non-loopback origin.

Accounts use mobiles `+91 93000 00101` to `+91 93000 00142` and codes starting
with `WT-`; unregistered prospects and referred numbers use `+91 93000 00201` to
`00399`. No other seeder uses that range. The seed stops if any of these mobiles,
emails or codes belongs to another account.

| Who | Count | Grants and what to check |
| --- | --- | --- |
| Admin (`WT-ADM-01`) | 1 | Ordinary platform Admin, never the Main Admin. Approves payment runs, retries transfers, closes attendance, gives final attendance decisions |
| Sub Admin, all assignments (`WT-SA-ALL`) | 1 | Team Manager, Account Manager and Relationship Manager on both departments |
| Account Manager (`WT-AM-LN`, `WT-AM-RE`) | 1 per department | View, Prepare and employee payroll. Salary and other payment runs, payment settings, advances, statutory details, Team Manager requests |
| Team Manager (`WT-TM-…`) | 1 per department | Manages a Telecaller team and an Officer team. Lead filters, tasks, attendance recommendations, team payroll requests |
| Relationship Manager (`WT-RM-…`) | 1 per department | Holds the department's two walkthrough Agents and their Clients. Notes on a Client and an Agent |
| Telecaller, Officer (`WT-TC-…`, `WT-OF-…`) | 2 each per department | Attendance, payslips, receipts, assigned leads and tasks |
| Agent (`WT-AG-…`) | 2 per department | Leads (expired, resubmitted), earnings statements |
| Client (`WT-CL-…`) | 3 per department | Referral statements, Relationship Manager card |

What it loads, and through what:

- **Access and teams.** Every grant goes through the Sub Admin access update as
  the Main Admin; teams and members through the team service as the Admin;
  attendance enrolment from 1 September 2026 (one Telecaller from August, one
  Officer from 14 September) with the department's Team Manager as reviewer.
- **Attendance.** Clock days from September to 3 December are computed by the
  attendance clock functions: P, LT (with the late-login penalty), EE, HD, A, AL,
  SUN, H where a holiday is configured, and approved CL, SL and LOP leave. On
  duty, correction, late waiver, early-exit waiver, work on a weekly off (WOH)
  and comp-off requests are submitted by the employee, recommended by the Team
  Manager and decided by the Admin: approved, rejected and pending, including a
  pending comp-off after an approved WOH. December has pending and approved
  requests. September to November are then closed through the month-close
  service.
- **Payroll.** Salary structures with every earning and deduction, an increment
  from November, ESI as a rate and as an amount, TDS, and GST on one consultant;
  statutory details with an encrypted PAN (one Telecaller left incomplete);
  UPI, bank and cheque destinations, one changed and unverified before
  November. Three salary advances (paid in September and recovered, paid in
  October and partly recovered, paid in November with recovery from January
  2027). Team Manager requests accepted, rejected and pending. A staff contest
  prize. For each department and month the Account Manager claims, saves and
  submits the run and the Admin approves it. Transfers wait on synthetic
  `pout_training_` ids and are settled by RazorpayX webhook events: paid,
  failed, reversed, retried then paid, queued, zero net, cheque and blocked.
  Supplemental runs are left awaiting approval, returned and in draft.
- **Agent and Client money.** Commissions, referral rewards, fee cashbacks and
  Agent contest prizes, with an 18% GST and 5% TDS Agent and a 5% GST Client.
  One approved run per category and department settles them, with one reversed
  and one failed commission. Each settled ledger entry is dated on its planned
  payment day (weeks of November, earlier months and FY 2025-26), so week, month
  and year statements have content.
- **Leads and records.** Leads in every status, with products and LD-, LN-, RE-,
  CC- and IN- references; loan applications and property deals in every status;
  Officer tasks. An Agent introduction is captured (round-robin) and reassigned
  by the Admin, the Team Manager moves a lead, overdue Agent leads are expired by
  the expiry job and one is resubmitted.
- **Relationship Managers.** Assigned from the introducing Agent, assigned to
  the least-loaded Relationship Manager, set by the Main Admin, and explicitly
  cleared; notes on a Client and an Agent.
- **Notifications** come from the real emit paths; the oldest of each account is
  marked read.

Past dates that no service accepts (clock punches, leave already taken,
advances paid in September and October, earnings, leads and client records) are
fixture rows with fixed ids, as in the other seeders. Each scenario runs on its
own; one the database refuses is listed as skipped with its reason and the rest
continue. December payroll is always skipped: payroll needs a closed month.

Side effects on a shared development database: closing September to November
freezes those months for everyone, and the walkthrough's regular payroll for a
month includes only its own staff (others need a supplemental run). The
6-hourly Relationship Manager sweep may assign other Clients to the walkthrough
Relationship Managers, lead capture moves the round-robin cursor, the expiry job
expires any overdue Agent lead, and Admins and finance users receive in-app
notifications.
