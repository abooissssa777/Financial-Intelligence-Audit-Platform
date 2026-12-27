# Chart of accounts import and templates: test report

Version 1.1.0, 2026-12-27. Every account and figure is fictional.

Besides these, a real company's chart and trial balance exported from Odoo 19 were read. Nothing from them is stored
here. The other layouts were rebuilt from the column names those systems use, not from real exports. The numbering in
Daftra's and Qoyod's published templates was checked against their pages.

| Checked | Result |
| --- | --- |
| Odoo, ERPNext, Zoho Books, QuickBooks (with account numbers), Business Central | columns, tree and classes recognised without changes |
| Arabic local layout: title rows, zero as "no parent", main/sub and debit/credit columns | passed; those columns are not mistaken for the account type |
| Tree from numbering alone (1, 11, 1101 and 1.1.10), or from a level column | passed |
| Code and name in one cell, headings without a code, titles repeated on each page, no titles at all | passed |
| Binary `.xls`, web page and XML named `.xls`, tab-separated text named `.xls` | passed |
| Odoo 19 trial balance: groups above a blank row, two columns titled "Balance" | passed. **Version 1.0.0 took the opening balance as the closing one** |
| Odoo's Group column | gives selling and administrative expenses where Odoo's own type only says "Expenses" |
| A class in the file that contradicts the name, such as a loss allowance under liabilities | reported, changed only when confirmed |
| Equity kept under a liabilities heading | stays equity |
| One confirmed answer settles its group, never overrides the file for a whole group, and is in the audit log | passed |
| Accumulated depreciation, credit loss allowance, sales returns | marked contra; their usual side no longer raises a warning |
| Chart template, Arabic and English: filled in, imported, posted | no errors or warnings; empty lines are not added |
| Trial balance template: lists the 22 posting accounts, only the closing columns filled | passed; blank opening and movement are left out |
| 20,000 accounts: reading and classes | about 2 s, without the database |

In the browser: templates downloaded from both places, a chart imported from `.xls`, groups confirmed, a trial balance
posted on it, an unclassified English CSV; no page errors, no sideways overflow at 390 px.

## Known limits

- An account needs a code. Charts without any codes (QuickBooks with numbers switched off) are refused with a message.
- A tree spread over several columns, one per level, is not read. The template covers such cases.
- `.xlsb` and `.ods` are not read.
