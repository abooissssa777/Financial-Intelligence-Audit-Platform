# Identity, PDF, HTML and backups (1.6.0): test report

All figures and logos in the repository's tests are fictional.

| What | How it was checked |
| --- | --- |
| Backup and restore | Save, change, restore: every table has the same number of rows, the statements periods and identity are the same, posted figures are protected again. A damaged file, a file that is not a backup, one from a newer version and a full disk change nothing. A backup of schema 0002 is upgraded. |
| Backup from someone else | Functions and triggers planted in the file do not arrive in the books, and a system command hidden in it does not run (`tests/test_backup.py`). |
| Colours from a logo | Drawn logos in PNG and JPG, transparent, black only, white only and small; 45 colour choices stay readable (`tests/test_brand.py`). |
| PDF of the statements | On a complete set of statements, all 151 non-zero amounts the program calculated were found in the PDF text. |
| HTML of the dashboard | Opened from disk with no connection, at desktop and phone width: tabs, chart figures and ratio details work, and names appear only when chosen. |
| Installed program | `desktop/try_installed.py` on Windows Server in CI: logo, three files through the Windows save window, saving a backup to an Arabic path, restoring it on a first run and restoring a kept copy. |

Not checked: Windows 10 and 11 desktops, and printing on paper.

## Linking page before the first trial balance

Before a trial balance is approved it is not known which accounts carry balances. The page used to hide every account and say that all were linked. It now shows all of them and says that the trial balance is missing (`test_before_the_first_trial_balance_every_account_is_shown`). Confirmed lines are under "Review or change confirmed lines", open when nothing else is waiting.
