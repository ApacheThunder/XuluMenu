# Hardware and game checks

The [game database](compatibility.csv) records individual runs. Filter on
the four-character game code and decimal revision, then compare the build
and boot route. A successful launch alone says nothing about save persistence.
Unknown fields stay explicit. Historical failures need a new run before
they can be assigned to a current build.

See [cartridge NAND saves](nand-saves.md) for storage requirements and unsupported save paths.

## Hardware matrix

| Console and cartridge | Firmware and entry | Observed result | Still open |
| --- | --- | --- | --- |
| DSi, 2 GB N-Card | Legacy XuluMenu uDisk, root xmenu.dat | Diamond kept progress across a cold boot and a switch to Zelda and back | More titles and capacities |
| Same cart | Legacy XuluMenu uDisk, root boot.nds override | Diamond launched but lost progress on reboot | First component to consume the record |
| Same cart | DSi SD, nrioTool snapshot test | Repeated bank and SRAM reads matched. A 512 KiB export matched disk exactly | Capture immediately after a new save |
| Stock uDisk 1.45 | Root xmenu.dat | Untested in this series | Fresh and existing saves |
| Other N-Card capacities, DS and DS Lite | File menu | Untested in this series | Boot, save and recovery |
| XuluDisk preview | Optional firmware | Software checks only | Physical recovery and USB |

## Pokémon Black Version 2 save warning

**Choose B to return to the browser if you need to keep progress.**
For IREO revision 0 in DS mode, the 4 Mbit path can report
**Unsupported save layout**. A fresh press of **A** permits an unpatched
launch. The menu still prepares the banks and pending save record, but
a game can change SRAM without switching banks. In replay, writeback
then kept the older disk save. Reaching the title screen does not establish
that new progress will persist.

Both local copies had a 0x28F84-byte ARM7 image with CRC32 6960D3CB.
Neither fixed 16-byte sequence used by the startup matcher was present.
The loader therefore cannot locate the working RAM segment and stops
before checking the save dispatcher. This is a layout miss with verified
stock resources. Missing resources or bank records stop preparation without
offering the unpatched launch.

The local replay checks 64- and 128-page geometry. It also tests a canceled
launch, explicit acceptance, stale overlay handling and simulated writeback.
These results cover DS-mode preparation only. Native DSi-enhanced 4 Mbit
saving remains a separate issue.

## Record a result

Use a backed-up game. Record the code at header offset 0x0C and the revision
byte at 0x1E. An unknown revision is a separate observation. Append a row
for each route and build. Use a commit or menu CRC32 to identify the build.
Record execution mode separately from the console model. Mark a title
that stalls after reaching its intro as partial.

For Diamond, note the location and time, save, and wait for confirmation.
Cold boot to the same menu and check Continue. Save again, launch a second
game and return. For SimCity Creator, save a short road in Freeplay,
reopen it, extend it and verify the second save. If any progress is missing,
stop before launching again and follow the [snapshot guide](save-recovery.md).
