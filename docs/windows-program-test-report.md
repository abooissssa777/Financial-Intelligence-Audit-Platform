# Windows program test report

Version 1.0.0, commit b3de246, run on 2026-12-26, and version 1.1.0, run 52073311408, on 2026-12-27 by `.github/workflows/windows.yml` on Windows Server 2025. The
installer was installed silently and the installed window was driven with `desktop/try_installed.py`. All figures are
fictional: the 22-account company from the phase 1 report.

| Checked on the installed program | Result |
| --- | --- |
| First run: name, company, password, recovery code | passed; ready 12 s after opening, 3 to 5 s later on |
| Import the chart and the trial balance, exclude 6 repeated rows, submit, approve; closing 16,414,743.05 | passed |
| Profile and temporary folders under an Arabic name | passed |
| 1.1.0: a chart in the old `.xls` format, classes confirmed on screen, both Excel templates produced | passed |
| Every port listens on 127.0.0.1 only; other Windows users have no access to the books | passed |
| Opening it twice keeps one window | passed |
| Program killed, opened again: still signed in, nothing lost | passed |
| Daily backup restored into an empty database: same lines and totals | passed |
| Installing again over it, and uninstalling, keep the books | passed |
| Forgotten password: recovery code sets a new one | passed |

Found and fixed: signing out left the signed-in screen up. The hosted version had the same fault.

## Not tested

- Updating from 1.0.0 to 1.1.0 with existing books: the installer test updates 1.1.0 over itself.
- Windows 10 and 11 themselves, or a computer without the WebView2 component.
- The SmartScreen warning, the installer's own pages, and downloading the original file through the Save window.
- A real company's trial balance.
