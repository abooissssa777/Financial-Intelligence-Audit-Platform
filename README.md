# Financial Intelligence & Audit Platform

Bilingual (Arabic and English) platform that turns accounting data into validated, traceable figures.
**Built**: database, sign-in and roles, Excel/CSV import, chart of accounts and trial balance validation, account mapping,
financial statements and their approval, financial analysis, a dashboard, and the zakat and doubtful debts calculations. The Odoo link, budgets, audit tests and the AI analyst come in later phases.

## On one computer, Windows or Mac

A setup file installs it like any other program: no Docker, no commands. Its icon opens the program in the computer's own
browser at http://127.0.0.1:47613/. Each person who installs it has their own books on their own computer; nothing is
shared or sent anywhere, and no other device can reach it. *Save a backup* and *Restore* move books between computers,
also between Windows and Mac.

| | Windows | Mac |
| --- | --- | --- |
| Setup file | `FinPlatform-Setup-x.y.z.exe` | `FinPlatform-x.y.z-Mac-Apple-M.dmg` or `-Intel.dmg`; drag into Applications |
| Needs | 10 (1809 or later) or 11, 64-bit; administrator approval to install | macOS 13 or later |
| Not signed, so the first time | "Windows protected your PC": More info, then Run anyway | open it once, then System Settings, Privacy & Security, Open Anyway |
| Books | `C:\ProgramData\FinPlatform\<account id>` | `~/Library/Application Support/FinPlatform` |
| PDF files | made by the program | made by Chrome, Edge, Brave or Chromium if installed, otherwise the print window |

- Closing the page leaves the program running, ready for the next visit. *Close the program* in the side menu, Quit in the
  Mac's Dock, or shutting down ends it. While it is closed its address does not answer: open it from its icon.
- The books are readable by that computer account and administrators. Updating or uninstalling leaves them in place. The
  Windows installer closes a running copy by itself.
- A copy is taken on the first opening of each day, in `backups` in the same folder; the newest 14 stay. They protect
  against mistakes, not against losing the disk. *Administration* downloads another copy, to keep on a USB drive for example.
- *Administration*, or the first screen on a new computer, brings back a saved file or one of the kept copies. The current
  books are first saved as `before-restore-<time>.dump`. The file is read in a separate database by a role with no other
  rights, only its rows are taken, and the books are replaced last in one step (`backend/app/backup.py`). Copies of earlier
  versions are upgraded; one from a newer version is refused.
- *Administration* can clear one company or return the program to its first run. It asks for the password and first saves
  `before-reset-<time>.dump` in `backups`, which the daily clean-up leaves alone. Without that copy nothing is cleared.
  A hosted server has no such button.
- The build is `.github/workflows/programs.yml`. It installs the results on Windows and on both kinds of Mac, works through
  them in Edge and in Safari's engine with `desktop/try_installed.py`, and keeps them as the run's artifacts. Before a new version, raise `VERSION` there.

## On a server, for several people

Needs Docker.

```sh
cp .env.example .env      # set POSTGRES_PASSWORD; for a local trial over http also set FIN_COOKIE_SECURE=false
docker compose up -d --build
docker compose exec api python -m app.cli create-admin --email you@example.com --name "Your name"
```

Open http://localhost:8080. Then: **Administration** → add a company → add users and give each a role.
One person working alone needs the *Financial manager* role and the company setting
"Someone other than the preparer must approve imports" turned off.

The compose file serves plain HTTP on this machine only. Put an HTTPS proxy in front before others use it, and
take database backups (`docker compose exec db pg_dump -U fin -Fc fin > backup.dump`).

## How a trial balance gets in

1. **Upload** xlsx, xls, csv, or the web-page and XML files many systems name `.xls`. The file is stored byte for byte with its SHA-256.
2. **Map columns.** The header is detected and columns are suggested; the user confirms them.
3. **Review.** The engine reports errors (which block) and warnings (which inform). Corrections and exclusions need a
   reason and never touch the source cell.
4. **Approve.** A financial manager posts it. Posted figures cannot be edited; replacing a period needs explicit
   authorization and keeps the earlier version. *Undo approval* asks for a reason, takes the balances out of every report,
   keeps them as history and opens a draft with the same rows, to correct or cancel.

## How a chart of accounts gets in

The same four steps, with any system's export. Titles and cells are both used to recognise columns; the tree comes from a
parent code, a parent name, a level column or the numbering itself, and every such reading is shown on its row.

Each account has a type and, except equity, a statement section (current or non-current, cost of sales, selling, administrative, and so
on), plus a contra mark for accounts that reduce their section. Exact wording in the file is read as it is. Anything less
is a suggestion that the user confirms for a whole group or for one account; until then the account stays "to classify".

Both imports offer an Excel template to download. The chart template (`importing/templates.py`) carries the main groups
and sub-groups with empty lines under each; the trial balance template lists the company's own accounts.

Every posted amount links back to its file, sheet, row and cell.

| Role | Can |
| --- | --- |
| Accountant | import, correct, submit, maintain the chart of accounts |
| Financial manager | the above, plus approve, manage periods, read the audit log |
| Internal auditor | read everything, change nothing |
| Executive | read posted trial balances and the chart of accounts |
| System administrator | manage companies and users; no access to the books without a company role |

## How the statements are made

1. **Confirm the line of each account**, while the chart is imported or later in *Accounts to statements*. The name, class,
   group and neighbouring codes give a suggestion. Clear groups are confirmed in one click and unclear accounts are listed
   apart. The Excel template carries the line itself. Nothing is used until a person confirms it, and statements stay
   closed while an account with a balance has no line. Accounts without balances need none.
2. **Import the customer and supplier balances** (optional): a partner ledger or the template. The total must equal the
   control account in the trial balance. Customers in credit are then shown with liabilities and suppliers in debit with
   assets, never offset.
3. **Choose the period**: year, half, quarter, month or year to date. Flows of a period inside the year are the
   difference between two year-to-date trial balances, so both must be posted.
4. **Settle the points listed above the statements**, such as a movement in retained earnings nobody explained. An
   explanation has a reason and an author, changes presentation only, and is cancelled rather than deleted.

5. **Answer what balances cannot say**, in *Assets, loans and leases*: amounts owed to asset suppliers and by buyers of
   assets at both ends of the period, loan money received, assets a loan paid for directly, and the part of leases and
   loans due within a year. Nothing is assumed: until answered, the statements stay a draft and say what is missing. Zero
   means none. Answers move amounts between operating, investing and financing or between current and non-current, never
   the change in cash. IAS 7.43 transactions are listed under the cash flows.

The Excel file (`audit_file.py`) is laid out as an auditor's working file. One sheet holds the trial balance with the
statement line of every account, and it is the only place with account figures: statements and notes are live formulas over
it. Amounts that no account shows by itself (customers in credit, suppliers in debit, current parts, the user's answers) stand
in "Presentation entries", which the formulas also read. The auditor's two adjustment columns ship empty; what is typed there
reaches every statement. Each line has a numbered note with its accounts, their movement and a check, the first sheet lists
the checks between totals, and notes that a trial balance cannot fill are named with what they need. It holds no audit tests,
sampling or opinion. Tests recalculate the file with LibreOffice and compare every formula with the program's figure.

The *Change %* column compares the first two columns by the rule of the analysis page (`row_change`): none from zero or across a
change of sign, and an expense that grows is positive. It is worked out when shown, so approved figures stay as kept. The Excel
file does not have it.

On screen each statement is a sheet of A4 in the middle of the page (`.a4` in `index.css`); changes in equity lies on its
side, as in the PDF. A statement longer than a page makes the sheet longer, and on a phone the sheet takes the width there is.

Financial position compares with the previous year end (IAS 34) or, by choice, the same date last year; the others with
the same period last year. Every figure opens to its accounts and the source row in the file. Cash flows use the indirect
method and must end at the cash balance. The rules are in `backend/app/engine/statements.py`, the lines in `lines.py`,
the results in [docs/statements-test-report.md](docs/statements-test-report.md).

### Balances and transactions that need a word

- An account whose balance is on the other side of its line is not offset in silence (IAS 1): the statements name the line, the amount and the date, and one step shows it on the side it belongs to. Suppliers and customers with an imported list are split by name instead.
- Living animals are biological assets (IAS 41), with a row in profit or loss for changes in their fair value, which is not a cash flow. Feed, meat and buildings are not. Livestock already confirmed as inventory is pointed out and can be moved in one step.
- Finance costs paid and the share of results of associates have their own rows. Interest recorded and not paid yet is a question under "Assets, loans and leases"; left empty, all of it is shown as paid.
- A transaction without cash, such as a merger against an investment, is recorded as an explanation between two lines. It leaves the cash flows and is disclosed below them (IAS 7.43).

### Approval

Where a company requires a separate approver, that holds for the statements too: whoever prepared an import, an explanation or an answer behind them cannot approve them.

A financial manager approves the statements of a period. The figures and both Excel files are then kept as they stand,
with the approver's name and the date (`backend/app/approvals.py`). Errors stop it; other open points have to be accepted
by hand and are recorded. Trial balances and lists behind approved statements cannot be undone or replaced until that
approval is undone, which asks for a reason. If accounts, answers or explanations change afterwards, the page keeps showing the
approved figures and says that the books have moved on. The dashboard and the analysis always read the books, and say so.

## Zakat and doubtful debts

Both are calculations only and post nothing. Each downloads as Excel, with live formulas, and as PDF, with every step explained.

- **Zakat** (`engine/zakat.py`) follows the collection regulation of Ministerial Resolution 1007 (1445H) for years starting from
  2024. Each row of the financial position gets a proposed treatment with its article; items the books cannot settle get
  none. Nothing is calculated until a person confirms every row, the profit adjustments and the partners. If an amount changes,
  its row has to be confirmed again. Non-Saudi partners are left out by their share; income tax is not calculated.
- **Doubtful debts** (`engine/doubtful.py`) needs the *Customer ageing* import: any system's aged receivable report, or the
  template. Its total must equal the customers in the trial balance. Rates are typed from experience, or worked out
  from ageings of consecutive months (roll rates, times a loss after default and a forward-looking adjustment the user enters).
  Single customers can have a rate of their own. The result is compared with the allowance in the books, and the ageing
  fills its note in the statements' Excel file.

Results are in [docs/approvals-zakat-doubtful-test-report.md](docs/approvals-zakat-doubtful-test-report.md).

## How the analysis is made

The dashboard and the analysis page read the same posted balances as the statements, and compare with the same period last
year. `backend/app/engine/analysis.py` holds every formula, its reading, its risk and its limits in both languages.

- **Ratios**: each shows the formula as applied, both periods, the amounts it is made of (each opens to its accounts and
  source rows), what to watch and what the data cannot say. One that has no meaning is not calculated, with the reason.
- **Method**, chosen on the page: averages of the start and end of the period or closing balances, and whether returns and
  turnovers of part of a year are put on a yearly basis (H1 x 2). Days outstanding use the days of the period itself.
- **Status** compares the company with itself: a change over 10% is an improvement or a decline, and a crossed limit (a loss,
  current liabilities above current assets) needs attention. There is no industry benchmark.
- **Debt to equity** and the **debt ratio** use total liabilities; borrowings to equity uses loans and leases only.
- **Months** appear only when their own trial balances are posted. They are never estimated from a longer period.

Results are in [docs/analysis-test-report.md](docs/analysis-test-report.md).

## Files to download, and the company's identity

- **Statements**: Excel or PDF. **Dashboard**: PDF, or one HTML file that opens in any browser without a connection, with tabs,
  figures behind each chart and the formula behind each ratio. It asks whether to name customers and suppliers.
- Files are drawn by the same components as the screen (`frontend/src/report.tsx`), so the figures are the same. The installed
  program prints them to PDF out of sight; on a server the browser's print window does it.
- **Dashboard cards** can be moved by dragging or with arrows. The order is kept per user and company, and its files follow it.
- *Company identity* holds a logo and two colours per company, first taken from the logo. `backend/app/engine/colours.py`
  darkens them where text needs it and picks chart colours that colour-blind readers can tell apart. Green, amber and red for
  good, warning and bad do not change.

## Layout

```
backend/app/engine/      pure calculation and validation, exact decimals, no database and no AI
backend/app/importing/   file reading, column suggestions, import workflow
backend/app/routers/     HTTP API (docs at /api/docs)
backend/alembic/         schema and the triggers that make history append-only
desktop/                 installed program: launcher, what differs on Windows and Mac, installer and the test that uses the installed copy
frontend/src/            React, TypeScript, Tailwind; all wording in messages.ts
docs/                    test report
```

## Develop

```sh
cd backend && python -m venv .venv && .venv/bin/pip install -e '.[dev]'
export FIN_DATABASE_URL=postgresql+psycopg://user:pass@localhost/fin FIN_COOKIE_SECURE=false
.venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --reload
FIN_TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost/fin_test .venv/bin/pytest   # erases that database

cd frontend && npm ci && npm run dev
```
