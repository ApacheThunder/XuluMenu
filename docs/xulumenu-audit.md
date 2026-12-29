# XuluMenu launch and browser audit

## User-visible changes

| Area | Change |
| --- | --- |
| Launch progress | Compact mode keeps progress and error guidance visible. Select Verbose under X for detailed map, repair, cache and save checks. |
| DSi save warnings | Eligible enhanced games offer DS mode once. The next launch follows the stored setting. Both modes share progress unless Separate saves is enabled. |
| Homebrew | A small DS program can request a save profile even when too small for a B7 map. Cancelling the save prompt returns to the browser. |
| Launch paths | DS argument files preserve absolute `fat:/` paths. Extension handlers match the dotted suffix. Failed launches wait for acknowledgement. |
| Storage | The map reader can handle a mirrored FAT16 table rounded down by less than a sector. Mismatched mirrors and out-of-range entries still stop mapping. |
| Settings | Common failures explain whether to check free space, write protection or the DSYSTEM backup files. |

## Checks retained

The 256 MiB per-table limit, verified native DSi profiles, trainer identity,
save ownership, bank verification and read stability checks remain active.
A valid DSi save alone does not establish that the current DS save belongs
to the same trainer. Homebrew raw SRAM access still requires confirmation.

The standalone menu and the nrioTool bundle contain the same launcher.
Testing the standalone file does not require a firmware installation.
The old VPFV split was exercised in software only. Its physical test is
deferred. Other titles can be used to test the menu independently.

## Reproduction

Run the browser host suite after building the menu. The linked ARM9
replays in `tests/homebrew-gates.py`, `tests/twl-homebrew.py` and
`tests/dsi-ds-save-order.py` use simulated hardware. They check launch
decisions, save routing and cancellation. They cannot establish timing
or storage behavior on an actual cart.
