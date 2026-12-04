# Local demo data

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
