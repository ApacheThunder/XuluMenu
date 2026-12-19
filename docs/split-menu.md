# File-based XuluMenu prototype

Build with `make split`. Normal `make all dsi` targets are still available.
The optional bridge is a separate development build. Keep the currently
installed uDisk for initial tests.

## Try the menu without changing hidden NAND

1. Back up the cart files and finish any pending save with the known-good menu.
2. For a DSi test, copy the new xmenu.dat to the console SD as Xulu-File.dsi.
   Use a DSi-mode homebrew launcher with the N-Card inserted.
3. For a DS test on an existing XuluMenu uDisk replacement, put the same
   binary on the N-Card as boot.nds. Preserve any existing boot.nds off-card
   before replacing it. Keep the stock xmenu.dat in place.
4. Check that the browser opens once. Start a known DS game, save, reboot
   and confirm progress. Repeat with a known 4 Mbit DS title. Verify a
   second launch and the return to the original game after switching titles.
5. Remove the test boot.nds and restore the previous one if applicable.

Normal save writeback and filesystem updates still occur. These tests do
not install a replacement uDisk or demonstrate long-term NAND endurance.

## Test the stock menu slot separately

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

## Optional bridge

udisk-bridge.nds omits the browser and retail game launcher. It retains
recovery, USB and pending-save protection for legacy launches. It checks
boot.nds, udisk.nds and numbered slots before the menu. Stock uDisk still
handles numbered slots and stock XMenu. Auto XMenu applies to stock XMenu.
A recognized XUFM menu is the browser itself and starts even with Auto
XMenu off. Hold B to skip overrides and try the file browser. Without
a usable menu the bridge stops. L+R still opens recovery before mounting.
The bridge checks file length and section bounds for XUFM, not every byte
of the payload. Verify copies independently.

## Offline checks

Build all four outputs with `make all dsi split`. Run the following from
the repository root with the existing host test prerequisites.

```
python3 tests/boot-routing.py arm9/xulumenu.elf xulumenu.nds --split
python3 tests/bank-arm9.py /path/to/original/xmenu.dat --split
python3 tests/updater-size.py /path/to/nrioTool --bridge
```

The boot simulation runs linked ARM9 entry points with mocked hardware.
It cannot establish that a physical stock loader accepts this DS-enhanced
header or that a save survives a real power cycle.
