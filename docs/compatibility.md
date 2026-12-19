# Hardware and game checks

The [game database](compatibility.csv) records individual runs. Filter on
the four-character game code and decimal revision, then compare the build
and boot route. A successful launch alone says nothing about save persistence.
Unknown fields stay explicit. Historical failures need a new run before
they can be assigned to a current build.

## Hardware matrix

| Console and cartridge | Firmware and entry | Observed result | Still open |
| --- | --- | --- | --- |
| DSi, 2 GB N-Card | Legacy XuluMenu uDisk, root xmenu.dat | Diamond kept progress across a cold boot and a switch to Zelda and back | More titles and capacities |
| Same cart | Legacy XuluMenu uDisk, root boot.nds override | Diamond launched but lost progress on reboot | First component to consume the record |
| Same cart | DSi SD, nrioTool snapshot test | Repeated bank and SRAM reads matched. A 512 KiB export matched disk exactly | Capture immediately after a new save |
| Stock uDisk 1.45 | Root xmenu.dat | Untested in this series | Fresh and existing saves |
| Other N-Card capacities, DS and DS Lite | File menu | Untested in this series | Boot, save and recovery |
| XuluDisk preview | Optional firmware | Software checks only | Physical recovery and USB |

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
