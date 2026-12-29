# File-based XuluMenu setup

Use the N-Card's root `xmenu.dat` for normal play. Keep working uDisk 1.45 firmware in place. For an older layout, [back up and upgrade first](../README.md#install). Both `make` and `make split` build the two menu files and a development
XuluDisk.nds. Installing the firmware is optional.

## Install with nrioTool

1. Back up the cart files and finish any pending save with a known-good
   menu. If progress is missing, preserve the save memory and pending
   record before launching another title.
2. Launch nrioTool from the DSi SD and choose **Utility Menu → XuluMenu → Install XuluMenu (file)**. Wait for verification.
3. Check the N-Card root. The installer can rename a matching test
   `boot.nds` to `XULU.BOT`. An already-installed result leaves overrides
   alone. Preserve any other launcher before moving it out of the boot
   order. Leave the console SD's boot files alone.
4. On an older XuluMenu uDisk replacement, enable **Auto XMenu**.
   Boot normally and check that the intended menu opens.

For standalone DSi use, launch `xulumenu.dsi` from the console SD with
the N-Card inserted.

## Diamond save writeback

On an N-Card running an older XuluMenu uDisk replacement, launching the
menu as `boot.nds` reproduced a rollback in Pokémon Diamond even when
reopening the same game immediately. Before reboot, the pending record
pointed to Diamond and SRAM held a newer, checksum-valid save. After a
normal boot to the browser, the record was gone while the save file,
backup, banks and SRAM were unchanged. Replaying the pre-boot snapshot
through the current writeback code on a host updated the save correctly.
The installed image matched **Autoboot Compact**. Its 785,984-byte
payload had SHA-256
`57b535ff2c09e9bd2fc5577eac2acd05f01421ff00c5f69aedd8bd0f2b17be49`.
The remaining 448 bytes of the SRL dump were FF padding. The installer
file on the SD was a different build.

This version routes a root `boot.nds` through its homebrew launcher.
Before mapping the file, it checks the journal with an older decoder
that accepts ordinary slash-prefixed paths. The backslash marking a
banked save triggers its unmatched-save recovery. It verifies a 256 KiB
`sram.bin` and moves `LASTSAVE.SDB` into `DSYSTEM/xulu-recovery-NNN/`.
The file menu then finds no active journal and cannot commit the new half.
Preserve those folders. A single SRAM file is only half of a 4 Mbit save.

The linked startup replay confirmed the route. Host replay of the matching
source with two Diamond captures reproduced the missing record and unchanged
disk save for both bank positions. With the record intact, current writeback
produced the expected 512 KiB each time. The hardware snapshots did not
capture the recovery directories. This finding applies to this legacy
build and does not establish that every boot override has this behavior.

With the same working firmware left in place and the menu installed as
`xmenu.dat` without the override, both checks passed on hardware.

- Save in Diamond, power off, reboot and confirm the new location and time.
- Save again, launch Phantom Hourglass, then return to Diamond and confirm
  the newer progress.

## Manual installation

Preserve the original stock xmenu.dat off-card and copy it to
DSYSTEM/XMENU.BAK on the N-Card. Verify that the copy matches before
replacing the root file. Keep any earlier backup intact. The file menu
checks three stock resource CRCs for 4 Mbit DS saves. A missing backup
allows the side-by-side test to use a stock root file. A damaged backup
stops patching. A previous launcher that only reads stock resources from
the root will need the original file restored to use that feature.

Put the new xmenu.dat in the N-Card root. Keep a verified copy of the
previous working menu for rollback. Remove test overrides from the boot
order and enable Auto XMenu on an existing full XuluMenu uDisk install.
Stock uDisk checks numbered autoruns before xmenu.dat. Confirm a cold
boot on the actual card. If it fails, restore the original root file using
nrioTool from the console SD. Do not reflash to diagnose a file launch.
After successful validation, routine updates replace only xmenu.dat.

## Optional XuluDisk firmware

See [XuluDisk controls and reports](bridge.md) for the recovery screen.

XuluDisk.nds omits the full browser and retail game launcher. It retains
recovery, USB and pending-save protection for legacy launches. It checks
boot.nds, udisk.nds and numbered slots before the menu. Stock uDisk still
handles numbered slots and stock XMenu. Auto XMenu applies to stock XMenu.
A recognized XUFM menu is the browser itself and starts even with Auto
XMenu off. Hold B at startup to open the built-in file browser directly,
even with a valid XuluMenu installed. L+R opens recovery before mounting.
XuluDisk checks file length and section bounds for XUFM, not every byte
of the payload. Verify copies independently.

## Offline checks

Build all three outputs with `make split`. Run the following from
the repository root with the existing host test prerequisites.

```
python3 tests/boot-routing.py --split
python3 tests/bank-arm9.py /path/to/original/xmenu.dat --split
python3 tests/updater-size.py /path/to/nrioTool
```

The boot simulation runs linked ARM9 entry points with mocked hardware.
It cannot establish that a physical stock loader accepts this DS-enhanced
header or that a save survives a real power cycle.
