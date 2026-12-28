# Test report: approvals, zakat, doubtful debts and the dashboard's order (1.9.0)

Run on 2026-12-28. All companies and figures are fictional: the 22-account trial balance of 2025 from the phase 1 report, and
ageings made up for these tests.

| Checked | How | Result |
| --- | --- | --- |
| Backend | 284 tests in four parts on PostgreSQL 16 | passed |
| Undoing a posted trial balance or list: out of the statements, kept as history, a draft with the same rows, reason in the log, refused while statements rest on it | `test_approvals.py`, and by hand on the screen | passed |
| Approved statements: errors stop them, open points must be accepted, figures and Excel stay the same after the books change, and the page says so | `test_approvals.py`, screen | passed |
| Excel's "We found a problem with some content" | Reproduced: 1.8.0 left selections in panes that no longer exist. `test_excel_views.py` checks every Excel file the program makes | fixed |
| Zakat against the worked examples in the authority's general guideline | `test_zakat_engine.py`, 18 tests | equal |
| Doubtful debts: matrix, credits settling the oldest amounts, roll rates worked by hand | `test_doubtful_engine.py`, 17 tests | equal |
| Formulas in the zakat, doubtful debts and statements files | recalculated with LibreOffice and compared with the program | equal |
| Screens in Arabic and English, PDF files, moving cards by dragging and by the arrows, order kept after reopening | Chromium | passed |

The fictional company: equity 4,936,134.55, liabilities added 1,362,541.00, assets deducted 2,200,000.00, base 4,098,675.55; zakat for
365 days 105,650.89. With 2,000,000 of the assets deducted, 25,000 of expenses not accepted and 40% of the shares not
Saudi, the base is 4,199,808.19 and the zakat 64,954.66.

## Rules and sources

- [Implementing regulation for zakat collection, 1445H](https://www.zatca.gov.sa/ar/RulesRegulations/Taxes/Documents/ZakatRegulation_1445.pdf) (articles are named beside each step)
- [General zakat guideline, 1445H](https://zatca.gov.sa/en/HelpCenter/guidelines/Documents/Zakat-General-Guideline-Zakat-Collection-1445AH.pdf)
- IFRS 9, B5.5.35 (provision matrix)

## Limits

- The guideline does not settle what applies when the minimum is above the maximum. The maximum is used and the page says so.
- Before the year's end the zakat is an estimate for the days so far.
- Which expenses are not accepted, and any part of an asset with another treatment, are entered by the user. This is not a zakat return.
- Not tried yet: a real aged receivable export from Odoo, Microsoft Excel itself (the file structure is checked instead), and a year with a
  real zakat return to compare with.
