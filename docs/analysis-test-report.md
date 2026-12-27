# Financial analysis and dashboard test report

Version 1.4.0, run on 2026-12-27. Every figure and name in the committed tests is fictional.

## Automated tests

All 155 backend tests pass, 9 of them new in `backend/tests/test_analysis.py`.

| Checked | Result |
| --- | --- |
| All 21 ratios against values worked out by hand from the small company of the statements tests | passed |
| The yearly basis doubles half-year returns and turnovers only; days follow the length of the period | passed |
| Averages or closing balances, as chosen; without a start balance the closing one is used and named | passed |
| No revenue, no finance cost, negative equity: not calculated, with the reason | passed |
| A customer split known at one date only stays out of the average and is mentioned | passed |
| Status: 10% either way, crossed limits, measures where neither direction is good | passed |
| The steps from last year's net profit to this year's add up exactly | passed |
| A row that only one period has keeps its place in the comparison | passed |
| Monthly trend shows only months with their own trial balances | passed |
| Partner names are left out for roles that may not read imports; other companies see nothing | passed |
| Excel file in both languages | passed |

The screens were used in a browser in Arabic and English, at desktop and phone widths. The installed Windows program opens
the dashboard, follows net profit to its accounts, and checks a ratio in every build (`desktop/try_installed.py`).

## Limits

- Credit sales and credit purchases are not in a trial balance: revenue and cost of sales stand in for them.
- Averages use two dates, so swings inside the period do not show.
- Department and cost centre filters, budget variances and audit exceptions wait for their own modules.
