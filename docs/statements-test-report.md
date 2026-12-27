# Financial statements test report

Version 1.2.0, run on 2026-12-27. Every figure and name in the committed tests is fictional.

## Automated tests

140 backend tests pass, 32 of them new (`backend/tests/test_statements.py`).

| Checked | Result |
| --- | --- |
| A small company worked out by hand: net profit 168, total assets 1,420, cash flows ending at cash of 180 | passed |
| Disposal of a machine, a new lease, zakat and dividends appear in cash flows only for the cash paid or received | passed |
| An amount on any of the statement lines keeps the position balanced and enters the cash flows exactly once | passed |
| The 22-account company: net profit 577,234.55; both sides of the position equal in both columns | passed |
| Statements stay closed until each account with a balance has a confirmed line; an auditor cannot change one | passed |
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
- The current part of leases and loans is entered as an explanation; the program does not work it out.
