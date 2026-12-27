# Native retail launch

The direct launcher follows the stock XMenu 2.56 sequence. It builds a
table from the ROM's FAT chain and the linked NRIO driver's physical translation,
prepares the save through the ordinary stock SRAM window, and activates the
verified table on ARM9. The ARM7 loader reloads the table from physical NAND
and reads the header and executables through it. The running game uses B7 at
the same `0xB11802FE` timing used by stock XMenu.

## Launching from DSi mode

Run `make dsi` to build `xulumenu.dsi`, then start it from Unlaunch on
the DSi SD card with the N-Card inserted. Select a DS or DSi-enhanced
game on the N-Card and press **A**. Saves use the stock SRAM window and
write back to the N-Card when the DSi browser next opens. The DS path
loads both executables from mapped NAND on ARM7. DSi-enhanced games
use four staged binaries and a B7 sample check.

## Which mode can run this title?

| Header | DS boot from the N-Card | DSi browser with the N-Card inserted |
| --- | --- | --- |
| NDS (0) | DS | DS |
| DSi-E (2) | DS | DSi by default, or DS via **X** for compatible games |
| DSI (3) | Unsupported for retail games | Experimental 4 Mbit retail layouts only |

The native enhanced path requires a DSi-mode host with extended RAM
available to ARM7 and a compatible memory-bank configuration. XuluMenu
checks the ARM9 and ARM7 bank registers against the title's header.
The loader stages ARM9, ARM7, ARM9i and ARM7i in a fixed RAM window.
A DSi console booted through the N-Card's DS entry still uses the DS
column. The same applies to a DS or DS Lite.

A DSi-exclusive retail game needs a DSi-capable system running in DSi
mode. Unit 3 requires the cartridge title category, matching game ID,
four valid segments and the native 4 Mbit adapter. The compatible
cartridge path has only been exercised with synthetic unit 3 metadata.
Forced DS mode is unavailable. The DS browser's standard loader prompt is
for possible DS-compatible homebrew. DSiWare is outside this retail path.

## Retail ROM size limit

Run `python3 tools/rom-map-audit.py game.nds` to compare a file and its
declared used data with the 16,384-entry B7 table. This check reads
only the header by default. Add `--files` to inspect the union of NitroFS
file ranges without double counting duplicate or overlapping files. It
does not rewrite the game or validate the FAT chain.
The local IREO and IRDO images need 17,980 and 17,948 entries respectively
for their declared data. Even after excluding the gaps, executables and
padding, the unique file ranges occupy 287,122,946 and 286,783,454 bytes
respectively. Both exceed the 268,435,456-byte map. Each sample has 90
file entries extending above the boundary.


Each 64 KiB table contains 16,384 four-byte addresses. Each address covers
16 KiB for a total of 256 MiB. [Dual-map games](dual-map.md) use a second
table and switch inside the SDK read path. The same per-table bounds apply
to both. Earlier pending saves can still be written back on browser startup.

## NAND map publication

The 1 MiB map window at `0x300000–0x3FFFFF` has eight slots spaced
128 KiB apart. XuluMenu checks for a matching page-rounded map before
erasing anything. Every address and the last page's zero padding must
match. A changed physical address can require a new map even for the
same title.

On a miss the launcher prefers a separate blank erase block. It checks
every main and spare page before preferring that block. With 256 KiB
blocks two slots share each erase, so only four independent blocks are
available. The original slot order is the fallback when no blank block
remains. Reuse does not require a persistent usage counter. Read errors
during selection stop publication.

For writes, the existing publisher checks capacity and separation from
the FTL and retains its erase, program and readback checks. A marked
block is eligible for reclamation only if it passes the old map layout
checks. A lone bad-block marker still prevents erasure.

## Verification

The hardware-tested development build launched retail games directly on
the project carts. Only XuluDisk includes the three recovery payloads. Retest the final candidate on hardware before publishing it
as a stable release.

The commands below assume a completed `make split` build, Python with Unicorn installed,
and local reference ROMs. The ROMs are only read.

```sh
sh tests/run-host-tests.sh
python3 tests/boot-routing.py --split
python3 tests/twl-packaging.py xulumenu.dsi arm9/xulumenu-twl.elf arm7/xulumenu-twl.elf
python3 tests/native-twl-handoff.py bootloader/load.elf data/load.bin enhanced-game.nds
python3 tests/native-browser-init.py arm9/xulumenu-twl.elf xmenu.dat
python3 tests/native-save-stripe.py arm9/xulumenu-twl.elf xmenu.dat
python3 tests/recovery-payloads.py arm9/xulu-bridge.elf XuluDisk.nds
python3 tests/native-map-program-bus.py stock-xmenu.dat arm9/xulumenu-twl.elf xmenu.dat
python3 tests/native-retail-boot.py bootloader/load.elf data/load.bin game.nds stock-xmenu.dat
```

- The stock comparison checks the exact erase and program transfers, and
  compares all 1,152 ARM7 table-read frames and timing values. The ARM7 test
  also injects a single-bit error and verifies the final executable bytes.
- The recovery test stages each original payload from the built application
  and checks that a malformed compressed stream stops before reset.
- On hardware, test an existing save and a fresh save by switching between
  two games and rebooting. Verify one homebrew launch. Test recovery and USB only on XuluDisk. For a normal cart test, keep `xmenu.dat`
  in place and check that no higher-priority test override is active. There is no need to format or recopy a working ROM.

## Stock map boundary replay

Run `python3 tests/stock-map-loop.py PATH_TO_STOCK_XMENU` against the
reference XMenu 2.56 file. This runs the original ARM9 loop in memory with
synthetic FAT chains, then follows the size calculation up to the first
allocation. No cartridge command is issued.

| Cluster size | Last complete map | First excess cluster | Rounded bytes requested |
|---|---:|---:|---:|
| 32 KiB | 16,384 entries | 16,386 entries | 67,584 |
| 64 KiB | 16,384 entries | 16,388 entries | 67,584 |

The loop checks its byte count after emitting a cluster. It stops walking
the chain at the first excess cluster even for a 512 MiB input. The extra
entries do not establish that a high-address B7 read is valid. Neither the
128 KiB slot spacing nor a larger NAND capacity demonstrates ASIC support.

A positive hardware test needs an independently verified map spanning the
boundary and different known data on both sides. It must compare reads
at and above 0x10000000 with the high data and the corresponding low
addresses to rule out wrapping. Such a capture was unavailable. Keep the
existing map ceiling and the checks protecting adjacent allocations.

## Check SDK5 startup data offline

Build the read-only checker from the XuluMenu root. It needs a host C compiler.
Pass local backups in the order you want them numbered.

```sh
cc -std=c11 -O2 tools/sdk5-audit.c -o sdk5-audit
./sdk5-audit first.nds second.nds > review.csv
```

The CSV omits file paths. An input error gives a nonzero exit status and a row
for that argument. Check each field before selecting a launch mode.

- **Records** marked `valid` passed the staged segment and ARM7i relocation
  bounds. An invalid relocation may send startup outside RAM. XuluMenu checks
  recognized layouts before native save setup and can offer DS mode if that
  path passes its own checks. A segment failure needs separate investigation.
- **Layout** identifies the ARM7 family. Compact Thumb builds use the same
  relocation checks but lack the native DSi 4 Mbit adapter. Unknown layouts remain
  unclassified. This check cannot determine the save chip.
- **Native size** flags files over 256 MiB. Selected dual-map games run in
  DS mode only, even when their startup records fit.
- **Startup** flags the two specific executable prefixes that also stalled
  in direct emulator boot. A different prefix has no result from this test.

For developer replay, run `python3 tests/sdk5-thumb-io.py GAME.nds` with Unicorn
and a supported compact image. It executes the Thumb dispatcher against simulated
memory and models lock and timer services. The synthetic capacities test
address framing, page splits and verification. They do not identify the
capacity of an individual title or prove that saves persist on the cart.

## Compact DS save replay

The DS adapter currently accepts one VDEE header and ARM7 image. The
header checksum, complete ARM7 checksum, autoload metadata and seven Thumb
call sites must match. The adapter uses the existing N-Card worker and a
20-byte verification buffer below the original status handler. Writes
are read back, with up to three attempts. A repeated mismatch returns
the SDK error. No stock worker or game bytes are stored in the adapter.

Rebuild the generated include with `sh tools/compact-save.sh` and build
both menu targets. In the existing Unicorn lab with trace_banked available,
run the following from the menu root with read-only inputs.

```sh
python3 tests/compact-banks.py STOCK_MENU VDEE_GAME
python3 tests/sdk5-save-review.py
```

The first test compares the host and linked overlays, executes the Thumb
dispatcher on virtual banks, injects readback failures, and verifies both
writeback paths. The second checks the preview with the compiled save
selector. Pass the full set of reviewed images to the second test to also
check header matching. Both tests use disposable working folders.
