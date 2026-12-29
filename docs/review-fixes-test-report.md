# 1.10.0: fixes from the review of 1.9.2

All companies and figures used are fictional.

| Fix | How it was checked |
| --- | --- |
| Zakat opens when accounts without a balance have no line | `test_zakat_and_analysis_with_an_account_that_has_no_line` |
| Debtors and bank guarantees are no longer proposed as cash; animals are proposed as biological assets | 21 names in `test_debtors_guarantees_and_animals` |
| Opposite balances inside a line are named and can be shown apart | totals of both sides grow by the same amount, profit and cash stay |
| Fair value of animals, share of associates, finance costs paid, transactions without cash | worked by hand, and every line still takes part in the cash flows once |
| Whoever prepared the statements cannot approve them where the company asks for that | `test_who_prepared_the_statements_cannot_approve_them` |
| The Excel file carries all of it | every formula recalculated by LibreOffice, Arabic and English |
| Menu on short screens, dashboard on a phone, statement of up to 47 rows on one page, zakat PDF | in a browser and as PDF |

318 backend tests pass. A company with a simulated journal, whose cash is known, still agrees over four periods.

Statements approved in an earlier version keep their figures. The page may say that the books give something else now, because the cash flows have new rows.
