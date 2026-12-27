# Financial statements test report

Versions 1.2.0 and 1.3.0, run on 2026-12-27. Every figure and name in the committed tests is fictional.

## Automated tests

All 146 backend tests pass (`backend/tests/test_statements.py`, `test_charts.py` and the earlier ones).

| Checked | Result |
| --- | --- |
| A small company worked out by hand: net profit 168, total assets 1,420, cash flows ending at cash of 180 | passed |
| Disposal of a machine, a new lease, zakat and dividends appear in cash flows only for the cash paid or received | passed |
| An amount on any of the statement lines keeps the position balanced and enters the cash flows exactly once | passed |
| The 22-account company: net profit 577,234.55; both sides of the position equal in both columns | passed |
| Statements stay closed until each account with a balance has a confirmed line; an auditor cannot change one | passed |
| Lines confirmed during the chart import, or written in the template, leave nothing to link after approval | passed |
| Unclear accounts are listed apart; a name with no clue follows its group or its neighbours | passed |
| Accounts without balances block nothing and are not counted as unclassified | passed |
| Partner ledger as Odoo exports it: reconciled, split by sign, tax authority on its own line, replaced with a reason | passed |
| A partner list that disagrees with the trial balance is reported and not used | passed |
| Partner templates (Arabic, English) filled and imported back | passed |
| Quarter from two trial balances, same quarter last year, both comparative dates; a missing month is named | passed |
| Explanations: checked, shown in the figures, cancelled but kept | passed |
| Excel file in both languages carries the same totals | passed |
| Existing books move to the new version and back with their lines intact | passed |

The screens were used in a browser in Arabic and English. The installed Windows program maps the accounts and opens the
statements in every build (`desktop/try_installed.py`).

## Limits

- The 31 December comparative comes from the opening balances, so it has no customer and supplier split until their
  balances at that date are imported.
- Quarters and months need a trial balance from the start of the year to the end of each one.
- The direct cash flow method and the notes that need individual entries wait for the general ledger.
- The current part of leases and loans is entered by the user; the program does not work it out from a payment schedule.
- Advances paid to asset suppliers, and interest added to a loan balance without being paid, are not separated in the cash flows.

## Version 1.5.0

All 164 backend tests pass, run on 2026-12-27. Amounts owed, loans and current parts in these tests are made up.

| Checked | Result |
| --- | --- |
| 200 of assets bought with 80 owed at the end and 15 at the start: 135 paid; suppliers corrected by the same 65 | passed |
| Sale of 55 with 25 not collected: 30 received; the change in cash is the same with and without the answers | passed |
| Loan of 500 that becomes 720 with 400 in cash and 100 paid straight to a seller: 280 repaid, no asset purchase in cash | passed |
| Current part of a lease set, changed, repeated, and refused when larger than the liability | passed |
| One date without the other changes nothing and is still asked for; a new answer keeps the old on record | passed |
| The items behind every row of every statement add up to it, with and without movements, and for part of a year | passed |
| Excel detail sheets in both languages: each line's items add up to its figure and agree with the statement | passed |
| Clearing one company empties every table it has, leaves another company untouched, and restores the write protection | passed |
| Clearing everything returns to the first run; when the backup fails nothing is cleared | passed |

## Version 1.7.0: the Excel file as an auditor's working file

All 227 backend tests pass, run on 2026-12-27. The company, partner lists and answers in the automated tests are made up. This file replaces the detail
sheets of 1.5.0.

| Checked | Result |
| --- | --- |
| Stored results taken away and the file recalculated by LibreOffice: every formula gives the program's figure, in both languages, with partner lists, answers of every kind and dividends | passed |
| The same for a quarter, a half year, and a month without the trial balance before it, with both comparative dates | passed |
| A different auditor's adjustment on each of the 22 accounts: all checks between the statements still agree, and cash moves by the adjustment to cash | passed |
| Other comprehensive income, a reserve, capitalised profit, and last year's profit not closed yet | passed |
| Names of statement lines are unique in both languages, as the formulas find accounts by them | passed |
| A partner name or reason that starts with "=" stays text | passed |
| Real half-year files, on a local copy that was deleted afterwards: about 4,800 formulas, no difference, all nine checks agree | passed |

Limits: an account's line is changed in the program, not in the file. An adjustment is for the current period only. The file
has no audit tests, sampling or opinion, and names the notes it cannot fill (such as receivable ageing and the zakat base).
