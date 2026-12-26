# Phase 1 test report

Run on 2026-12-26 with PostgreSQL 16, Python 3.13 and Chrome. All figures are fictional.

**Not tested yet: a real company's trial balance.** Acceptance criterion 1 stays open until one is imported.

## Dataset

A Saudi trading company, 22 accounts, year ended 31 Dec 2025, laid out as local systems export it: title rows, a merged
two-row Arabic header, five parent accounts repeating their children, and a total row.

| | Debit | Credit |
| --- | ---: | ---: |
| Opening | 8,914,211.05 | 8,914,211.05 |
| Movement | 37,191,273.35 | 37,191,273.35 |
| Closing | 16,414,743.05 | 16,414,743.05 |

## Automated: 74 passed

| Area | What is checked |
| --- | --- |
| Numbers | Arabic and Latin digits, separators, brackets, trailing minus, SAR marks; ambiguous values such as `1.234,56` are reported, not guessed; no floating-point drift |
| Trial balance | debit = credit per group, tolerance, opening + movement = closing, duplicates, total rows, parent accounts, unusual sides, comparison with the previous closing |
| Chart of accounts | unknown types stay unclassified, missing parents, loops, changes need authorization |
| Files | merged headers, leading zeros, uncalculated formulas, CSV in UTF-8, UTF-16 and Windows-1256, damaged and oversized files |
| Workflow | full import, correction with source kept, replacement keeps the old version, closed periods, separate approver |
| Security | company isolation, every role's limits, lockout, forced password change, disabled users |
| History | the database itself refuses to alter audit entries, source files, frozen source rows and posted lines |

## In the browser

Three users (accountant, manager, auditor) completed the whole cycle in Arabic: set up a company, import the chart, import
a trial balance carrying a deliberate 0.50 error, exclude 6 repeated rows, find and correct the error, submit, approve,
and trace the bank balance to cell G8. Switching to English kept typed text. No page errors; no sideways overflow at
390 px wide.

## Size

A 20,000-account file: upload 1.6 s, mapping and validation 15 s, one correction 0.9 s, approval 4 s.

## Known limits

- Trial balances are taken in the company's base currency only.
- Old `.xls` files must be saved as `.xlsx` first. PDF is not read.
- General ledger, budget, ageing and inventory imports are not built yet.
- Encryption at rest and scheduled backups depend on where it is hosted.
