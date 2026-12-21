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
| Same cart | Legacy XuluMenu uDisk, root boot.nds override | Diamond launched but lost progress on reboot | Autoboot Compact moved the journal before menu startup in replay |
| Same cart | DSi SD, nrioTool snapshot test | Diamond’s fresh 512 KiB export matched the lower NAND bank plus SRAM byte for byte | Restore to a live cart untested |
| Same cart | DSi SD, Italian White revision 0 | DS and native DSi saves persisted. Both native save halves matched the export after switching to Diamond and back | Interrupted native save recovery tested in simulation only |
| Stock uDisk 1.45 | Root xmenu.dat | Untested in this series | Fresh and existing saves |
| Other N-Card capacities, DS and DS Lite | File menu | Untested in this series | Boot, save and recovery |
| XuluDisk preview | Optional firmware | Software checks only | Physical recovery and USB |

## SDK5 banked saves

For games already configured for 4 Mbit saves, DS mode checks the ARM7
executable independently of the game ID, filename and revision. The known
SDK5 image is 0x28F84 bytes with CRC32 6960D3CB. The loader uses the ARM7
offset from the ROM header and checks the startup table and each dispatcher
call before applying the patch. A missing stock resource or invalid bank
registration still stops launch. If you see **Unsupported save layout**,
press **B** to protect your progress.

Black, White, Black 2 and White 2 samples with that image passed the
simulated DS dispatcher and bank tests. The 512 MiB Black 2 and White 2
images exceed the cart's 256 MiB map limit. Neither sequel has native
DSi save support. An ARM7 match alone does not establish game compatibility.

See [native DSi save profiles](browser-plus.md#native-dsi-banked-saves)
for separate header, edition, language and save requirements.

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
