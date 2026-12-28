# Test report: the program in the browser (1.8.0)

Run on 2026-12-27 by `.github/workflows/programs.yml`, which installs each setup file and works through the program with
`desktop/try_installed.py`. All figures are fictional: the 22-account company from the phase 1 report.

| Checked on the installed program | Windows Server 2025, Edge | macOS 26 Intel, Safari's engine |
| --- | --- | --- |
| Its icon opens the computer's own browser; a waiting page turns into the program | passed, 15 s the first time, 4 to 5 s later | passed, 12 s, then 5 to 6 s |
| First run, chart and trial balance import, approval, statements, dashboard | passed | passed |
| Listens on 127.0.0.1 only; books readable by this account (and administrators) | passed | passed |
| Opening it twice joins the first; same address after a crash; books intact | passed | passed |
| Installing over it keeps the books | passed, closes the running copy itself | passed, after closing it |
| Backup, statements PDF, dashboard PDF and HTML as downloads | passed | passed, PDF through Chrome |
| Clearing, restoring a chosen file and a kept copy | passed | passed |
| *Close the program*, and closing by uninstall (Windows) or Quit (Mac), stop the database in order | passed | passed |

The backend's 228 tests passed.

The Apple chip program is built on an Intel Mac (`desktop/both_chips.py`), because GitHub had no Apple chip machine free for
hours. Its 264 program files were checked: all are for the Apple chip and signed, and only PostgreSQL's unused Perl, Python
and Tcl languages need anything from outside. The workflow's `apple-chip` job runs it once a machine is free.

Not tested when this was written: running the Apple chip program; opening books on it that the Intel program made; Windows 10 and
11 themselves; the warnings for unsigned programs; a Mac without Chrome, Edge, Brave or Chromium, where PDF goes through the
print window; an update from 1.7.0 with its window open, where the installer asks for it to be closed.
