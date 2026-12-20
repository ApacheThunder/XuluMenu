# SaveRun

Start SaveRun.nds in DSi mode from the console SD. Allow 6 MiB free.
Press **A** to run all seven stages or **B** to cancel before starting.
Keep power connected until the result appears. The test injects failures
itself. No N-Card or user save is needed.

SaveRun creates the first unused directory from `sd:/SAVE000` through
`sd:/SAVE999`. It redirects the menu's save-library operations into that
folder. The folder contains generated 512 KiB DS and DSi files, test
backups and `REPORT.TXT`. The final test deliberately damages a generated
backup. Keep these files separate from actual game saves.

The stages check backup creation, verified restore after remount, undo
using the automatic safety backup, rollback after a failed rename,
rollback after a damaged staged write, refusal with a pending journal,
and refusal of a corrupted backup. Each checks both the DS and DSi files.

Run `bash tests/save-run/build.sh --host` for a disposable host test.
With the project toolchain set up, omit `--host` to build SaveRun.nds.
On Linux with mount privileges, run
`unshare -m --propagation private bash tests/save-run/fat.sh` for a
separate two-run FAT32 test with filesystem checks and read-only remount.
The SD test does not exercise the N-Card's physical NAND or game startup.
