# XuluDisk v0.6.3

This experimental build has its own recovery interface. It is separate
from the file-based launcher. Both use the uDisk 1.45 filesystem layout. A working 1.45 cart can run XuluMenu without a firmware update. On older layouts, [back up before updating](../README.md#install). Installing XuluDisk leaves a legacy filesystem in place. Format it in nrioTool only after verifying your backups. Build a development image with `make XuluDisk.nds`.

Current nrioTool accepts local builds with the XULUDISK marker and a valid
per-build checksum. Rebuild older development images with the current Makefile.
Use a trusted build. The checksum detects corruption and the displayed version
can be shared by different builds. The reviewed 0.6.3 SHA-256 starts with `cc2e50b2d88c`.

Use `make release-firmware` in a full checkout to reproduce the reviewed image.
See [rebuild instructions](../tools/firmware/README.md) for prerequisites and verification.

The B shortcut belongs to XuluDisk. Updating only the root `xmenu.dat`
file leaves the installed firmware and its boot shortcuts unchanged.

**Experimental rollback.** The nrioTool stock installer can recognize
XuluDisk v0.6.3 (`cc2e50b2d88c`), v0.6.2 (`38eff86923e5`), v0.6.1 (`ba1cd599742f`), v0.6 (`00aa2a77ebe5`), v0.5.5 (`cc1e3ba849dc`), v0.5.4 (`ad830c8b4195`), v0.5.3 (`c0555480eeae`), v0.5.2 (`035e6b582fe3`), v0.5.1 (`4b4ef64b65fb`), v0.5 (`702f59554020`), v0.4.1 (`5b38b2cee6d2`), v0.4 (`e935e9752c88`, `6a9f7d797d57` and `1fbff4c00e8f`) and two v0.3 builds (`755b432b2978` and
`8d9c0fa251fc`) by their fingerprints on a standard secondary map. The
identifiers shown here are SHA-256 prefixes. **Install stock uDisk 1.45** requires separate
backup storage, a recognized safe-mode route and a match for all six
allocations, including padding. A version label alone cannot qualify a build.
The installer rechecks the primary route, source and backup after confirmation.
**Repair stock uDisk** still refuses this firmware.

Only simulated carts have passed this rollback test. Keep working carts
on their current firmware. **Boot stock uDisk** in XuluDisk recovery runs
the embedded copy for one session and leaves installed firmware in place.

## Shared USB app

Automatic USB startup and **Enter USB mode** use the same integrated
N-Card build as nrioTool. Use a DS or DS Lite with a supported Slot-2
writer. Back up the cart first and cancel any PC format prompt. Eject
the drive on the computer before disconnecting. The USB app exits
after ejection. START is available when disconnected. The stock uDisk
fallback and Stage 2 remain separate.

The raw NDS image at `arm9/binaries/nriousb.srl` has SHA-256
`57a2798a477be8631dd6dc4dbb2147891d6c71ef968bb1e856932ffc09937975`.
The build packs it with zlib. The other two embedded programs use the
original LZ10 inputs. To refresh, run `make nrio` in the updated
nrio-usb-disk source, then `python3 tools/sync-usb.py /path/to/XuluMenu /path/to/nrioTool`
and rebuild both consumers. See [USB notices](../USB-MOUNT-LICENSES.txt).

## Quiet save writeback

Normal stock XMenu startup still checks and finishes pending saves.
Successful writeback stays off-screen by default. A failure stops the
handoff and opens recovery with the captured messages. Leave power on
until the menu appears.

Verbose startup uses dark text on a light background. The recovery menu keeps its dark theme.
Hold **X** during startup for a one-time trace. For persistent output,
enable **Verbose boot** in XuluMenu settings or in nrioTool under
**Utility Menu → XuluMenu → Settings**. Both store `BootVerbose=1` in
`DSYSTEM/XULU.INI`. A missing setting defaults to off. This option is
independent of per-game diagnostics and launch logging. The recovery
screen's **Y** toggle remains temporary.

## Startup controls

| Hold at power-on | Action |
| --- | --- |
| L + R | Enter recovery before checking USB or mounting the card |
| X | Show each step of normal boot before it runs |
| B | Open the built-in file browser directly, skipping USB autoboot, settings, overrides and xmenu.dat |
| SELECT | Skip automatic Slot-2 USB handoff |
| L + R + A + B + Up | Existing stage-2 shortcut for compatible direct-boot carts |

The boot trace names the first override XuluDisk finds. It checks
`boot.nds`, `udisk.nds`, then `autorun1.nds` through `autorun3.nds` in that
order. A numbered file hands control to stock uDisk. A missing override
allows the next check. An empty file, a directory in its place or a
lookup error stops automatic boot and shows the filename in recovery.
An I/O error reading `xmenu.dat` also stops in recovery.

Unexpected startup failures open recovery. If startup stalls with X held,
photograph the last step. On the next boot use L + R to avoid mounting.

## Recovery controls

The [stock comparison](recovery-review.md) describes v0.4.1. Version
0.6.1 has eight recovery actions. The native formatter and the embedded
stock uDisk have separate entries. Both check for pending saves.

Use D-pad Up/Down to highlight an action and A to select. The upper
screen explains each action. L/R shoulder buttons page through reports.
When a report has a scrollbar, use D-pad Left/Right to scroll through its lines.
If you see **N-Card filesystem did not mount**, XuluDisk started but could
not open the files. Run **Check Cart** in nrioTool and verify backups before
considering a format.
B cancels confirmation or returns to the description. Y toggles verbose
output for this session. X starts a full six-step scan from the menu.

| Action | What it does |
| --- | --- |
| Boot XMenu/XuluMenu | Starts XuluMenu directly. Stock XMenu starts through uDisk with one press of A. |
| Browse files | Opens the six-row browser |
| Enter USB mode | Checks for a D12 or D14 adapter and asks for confirmation |
| Run diagnostics | Checks all three embedded tools before checking the card |
| Check save status | Checks the journal and resources, then compares two reads of the active 256 KiB SRAM window |
| View storage and boot | Opens the system report after the same scan |
| Format N-Card | Opens the Quick and Full format options |
| Boot stock uDisk | Requests confirmation before starting the embedded copy for one session |

### Which menu will start?

Select **Boot XMenu/XuluMenu** and press **A** once. XuluMenu starts
directly and handles pending saves. A readable stock-style `xmenu.dat`
starts through the embedded uDisk loader. The separate **Boot stock uDisk**
action retains its confirmation and format options.

The manual route checks the compact header checksum, ARM9 and ARM7
layout, file bounds and readability. Stock menus up to 2 MiB can use
different graphics and padding without a full-file checksum match.
Only use files you trust. These checks cannot establish that every byte
of an unfamiliar program is correct. The full-file CRC remains available
in diagnostics. Installation and restoration use separate checks.

A numbered autorun takes priority in stock uDisk, so the manual XMenu
action stops if one is present. A pending or unreadable save record
also stops the handoff. The remaining recovery shortcuts are unchanged.

### Save protection and rescue

- **A** on the stock options screen checks the save journal before handoff.
  Pending, interrupted and unreadable records block the handoff. Open
  XuluMenu to finish saving or capture a snapshot in nrioTool. A failed
  writeback locks stock and USB for the session.
- If mounting hangs, restart with both shoulder buttons held. Select
  **Boot stock uDisk** without running a scan. **Y** opens a warning
  before any mount attempt. **B** cancels. Only a separate **X** press
  starts stock with unknown save status. This route exists only before
  a successful mount. A failed FAT mount also offers this warning.
  Unsaved progress is at risk. Use independent backups if available.
- Automatic and manual direct USB require readable FAT and a clear or
  absent journal. On a manual FAT mount failure with a detected D12 or
  D14, XuluDisk can offer stock rescue. Stock controls its own USB and
  format behavior. This cannot recover an unreadable filesystem by
  itself. A PC can write files. Decline any PC format prompt and eject
  the drive before unplugging. Slot-2 testing remains deferred.
- Stage 2 remains a legacy startup shortcut on compatible direct-boot
  carts. It is separate from USB storage.

### Format N-Card

**Both modes erase all files on the N-Card, including the installed menu,
games and saves.** Verify an independent backup before formatting. The
native formatter has only been tested on simulated NAND.

1. Hold **L + R** at boot. Select **Format N-Card** and press **A**.
   This opens XuluDisk’s own options. No files are erased at this step.
2. Press Up or Down for Quick or Full. Both erase the data area. Full
   also tests usable blocks and updates the bad-block bitmap. It takes
   longer and adds wear.
3. Press Left or Right to choose a filesystem and cluster size. Stock
   64 KiB is **(recommended)**. FAT12 always uses 64 KiB. FAT16 offers
   16, 32 or 64 KiB where the cluster count allows. On 2 GiB carts,
   16 KiB uses experimental FAT32. Stock uDisk 1.45 boot has passed
   in emulation on this layout. Physical compatibility remains unverified.
   Press **A** to review. **B** cancels before the erase.
4. Only if you intend to erase the cart, release all buttons, then hold
   **L + R** and press **A**. Keep power connected until the result.
5. Wait for the selected cluster size to show as verified.
   XuluDisk restarts the driver and checks the logical boot sector against
   the expected filesystem. A mismatch or read failure stops here.
6. Power off. Restore the menu and files with nrioTool or USB. If the
   format stopped, check the cart with nrioTool before restoring files.

If FAT mounts, XuluDisk requires a clear save journal and unmounts FAT
before formatting. If FAT cannot mount, XuluDisk can rebuild a missing
map but cannot check pending saves. Back up SRAM and any recoverable
files with nrioTool first. If the boot maps fail verification or the map
area contains unrecognized data, stop and review Check Cart.
XuluDisk checks both boot maps and geometry again before writing. It runs from RAM
and only permits writes to the data and applicable FTL metadata regions.
The separate SD preview omits the writer.

Use `python3 tools/sync-disk-format.py /path/to/nrioTool --check` to compare
the imported sources. Run `sh tests/disk-format.sh` for the simulated NAND
tests. The linked input replay is part of `tests/recovery-audit.py`.

### Stock format menu

**Both Quick and Full erase files, including games and saves.** Do not
test formatting on a working cart. Use verified independent backups.
From the **Boot stock uDisk** options, **X** requests the format menu.
If the journal is unsafe on a mounted cart the request stops. If FAT
cannot mount the warning reports unknown save status. **B** backs out.
Only **Y** at the warning opens the stock menu. There is no automatic
format choice. Selecting Cancel returns control to stock startup.

XuluDisk verifies the exact embedded uDisk payload before changing the
temporary RAM copy. Both stock adapter paths skip legacy key combinations.
The explicit format route requests stock's menu. Its initial cursor waits
for A, Up and Down to be released and selects Cancel, including on a failed
filesystem initialization. Never assume that a format is safe because a
menu is visible. The boot and format paths have been simulated only.

## DSi preview

Build `make XuluDiskTest.dsi` for the separate read-only SD preview.
It opens recovery directly. It can read card files and check headers,
checksums, embedded tools and SRAM. Choose **Boot stock uDisk**, then X,
to inspect the warning. B cancels and Y ends the preview. Neither enters
the stock runtime. The preview cannot launch programs, write saves or
probe Slot-2. The unavailable rows explain those limits. Keep the preview
off the firmware installation path.

## Built-in file browser

If FAT mounts and no higher-priority launch wins, a missing or structurally
invalid XuluMenu file opens the built-in browser. An unrecognized menu can still go through
the stock route. Hold B at power-on to bypass both routes. If mounting
fails, XuluDisk opens recovery. L + R still takes priority over B.
B at the root returns to recovery.

- Use D-pad Up/Down to select. The L/R shoulder buttons move six entries at a time.
  SELECT calculates the selected file’s CRC32. Hold B to cancel.
  The top screen shows the selected name and size. The browser keeps one
  page in RAM and lists entries in filesystem order. Hidden dot names are skipped.
- A opens a folder. B returns to its parent. A on a supported DS homebrew
  `.nds` asks for confirmation. Press A again to launch or B to cancel.
- The browser checks the header CRC, executable bounds and homebrew
  markers. Unrecognized software, commercial games and DSi-only applications
  cannot launch here. The checks do not establish trust in an application.
- Navigation has no edit, copy or delete actions. Confirming a launch first
  runs normal pending-save writeback. A failed save check locks further
  homebrew launches for this session. Use the full file menu for games and
  homebrew that requires a retail B7 map.

## Size and reproducibility

XuluDisk compresses the DS loader separately and expands it in RAM
before changing the interrupt or VRAM state. The normal menu still uses
its original loader. XuluDisk startup skips favorites and recent history.
The packer uses Python zlib and optionally tries Zopfli as an additional
candidate. The v0.3 preview used `zopfli==0.2.3.post1`. Build clean when
changing compression tools. The packer checks every stream by decoding it.

## Reports

A full scan opens the page with the highest severity. Errors take
priority over warnings and notices. Save issues win ties. A pending
journal is a notice, while a malformed or unreadable one is an error.
Missing optional boot overrides are normal. Missing save resources
produce a warning. The quick checks stay on their requested page.

The selected page has a cyan dot. Red and amber dots mark other pages
with findings. Use the L/R shoulder buttons to see the individual rows.
Quick checks leave the last built-in tool results in place. Press X for
a fresh check of all three tools.

- **Boot trace** keeps the latest seven stages and their results.
- **System** shows the Slot-2 USB board, chip ID and revision, N-Card
  setup, FAT mount, Auto XMenu, capacity and free space.
- **Boot files** shows override sizes, menu type and a CRC32 for comparison
  with a known copy. The checksum covers files up to 2 MiB. Other / stock
  means the header is not recognized as XuluMenu. It does not certify stock.
- **Save checks** lists XMENU.BAK, SAVETYPE.SDB and SYSTEM.SDB. It checks
  the three stock patch resource CRCs and reads LASTSAVE.SDB for the pending
  save type and filename. Full diagnostics and Check save status also read
  SRAM twice. A CRC32 means both non-uniform samples matched. Uniform
  is inconclusive. Unstable or failed reads lock stock and USB until
  reboot. This does not test retention over power-off or validate progress.
  Use nrioTool for a verified SD baseline.
- **Built-in tools** checks the three compressed payloads in scratch RAM
  before mounting. A successful unpack does not establish hardware compatibility.
- **Loader messages** shows recent save handler output when available.

Reports live in RAM and disappear at power-off. The scan has no file write,
save commit, format or flash step. Launching an application can write data.
If a scan hangs during mount, use L + R again and skip X.

## Offline checks

```sh
make split XuluDiskTest.dsi
python3 tests/bridge-preview.py
python3 tests/recovery-audit.py /path/to/nrioTool/data/nrio_bundle.bin
python3 tests/boot-routing.py --split
sh tests/bridge-checks.sh /path/to/stock/xmenu.dat
python3 tests/bridge-loader.py
python3 tests/recovery-payloads.py arm9/xulu-bridge.elf XuluDisk.nds
python3 tests/updater-size.py /path/to/nrioTool
```

The boot replay runs the linked ARM9 USB probe with simulated Slot-2
registers. It checks D12 and D14 detection, chip IDs, floating bus values
and the SELECT and B shortcuts. The payload replay verifies the staged
bytes before reset. Physical USB timing, enumeration and transfers still
need a console with Slot-2 and the corresponding adapter.

## Size and wear review

The current v0.6.3 build occupies 676,416 raw bytes. Six 128 KiB allocations
leave 110,016 bytes free. The packed update
uses 791,040 bytes including sector metadata. Check each new build with
`python3 tests/updater-size.py /path/to/nrioTool`. The generator tests
round-trip 6, 7, 8, 9 and 15 units and reject a byte beyond 15. That
format limit does not establish how many units a particular cart can
safely use. The current bridge size test enforces a six-unit ceiling.

Keep working firmware installed during routine browser updates. Replacing
the root menu file avoids programming the hidden boot region. The software
tests simulate writes and retries. They cannot establish erase-cycle life
or the remaining endurance of an individual NAND chip.
