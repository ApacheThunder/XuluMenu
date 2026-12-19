# XuluDisk v0.3

This experimental build has its own recovery interface. It is separate
from the file-based launcher. A working cart needs no firmware update
for normal XuluMenu use. Build XuluDisk with `make XuluDisk.nds`.

The B shortcut belongs to XuluDisk. Updating only the root `xmenu.dat`
file leaves the installed firmware and its boot shortcuts unchanged.

## Startup controls

| Hold at power-on | Action |
| --- | --- |
| L + R | Enter recovery before checking USB or mounting the card |
| X | Show each step of normal boot before it runs |
| B | Open the built-in file browser directly, skipping USB autoboot, settings, overrides and xmenu.dat |
| SELECT | Skip automatic Slot-2 USB handoff |
| L + R + A + B + Up | Existing stage-2 shortcut for compatible direct-boot carts |

Unexpected startup failures open recovery. If startup stalls with X held,
photograph the last step. On the next boot use L + R to avoid mounting.

## Recovery controls

| Button | Action |
| --- | --- |
| Down | Open the built-in file browser |
| X | Run checks, including a filesystem mount attempt |
| L or R | Page through the top-screen reports |
| Y | Toggle verbose handoff for this session |
| B | Try the XuluMenu file directly, skipping overrides |
| A | Launch built-in stock uDisk, even if FAT is unavailable |

The stock boot action is locked for the session if XuluDisk detected
a failed save writeback. Keep the original save and journal. The separate
START + SELECT + A combination requests stock uDisk's format menu.
Formatting may erase files. It is never part of the scan.

## Built-in file browser

If FAT mounts and no higher-priority launch wins, a missing or structurally
invalid XuluMenu file opens the built-in browser. An unrecognized menu can still go through
the stock route. Hold B at power-on to bypass both routes. If mounting
fails, XuluDisk opens recovery. L + R still takes priority over B.
B at the root returns to recovery.

- Use Up and Down to select and L and R to move six entries at a time.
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

- **Boot trace** keeps the latest seven stages and their results.
- **System** shows the Slot-2 USB board, chip ID and revision, N-Card
  setup, FAT mount, Auto XMenu, capacity and free space.
- **Boot files** shows override sizes, menu type and a CRC32 for comparison
  with a known copy. The checksum covers files up to 2 MiB. Other / stock
  means the header is not recognized as XuluMenu. It does not certify stock.
- **Save checks** lists XMENU.BAK, SAVETYPE.SDB and SYSTEM.SDB. It checks
  the three stock patch resource CRCs and reads LASTSAVE.SDB for the pending
  save type and filename. It does not test physical SRAM or validate game data.
- **Built-in tools** checks the three compressed payloads in scratch RAM
  before mounting. A successful unpack does not establish hardware compatibility.
- **Loader messages** shows recent save handler output when available.

Reports live in RAM and disappear at power-off. The scan has no file write,
save commit, format or flash step. Launching an application can write data.
If a scan hangs during mount, use L + R again and skip X.

## Offline checks

```sh
make split
python3 tests/boot-routing.py --split
sh tests/bridge-checks.sh /path/to/stock/xmenu.dat
python3 tests/bridge-loader.py
python3 tests/recovery-payloads.py arm9/xulu-bridge.elf XuluDisk.nds
python3 tests/updater-size.py /path/to/nrioTool
```

## Size and wear review

The current v0.3 build occupies 656,448 raw bytes. Six 128 KiB allocations
leave 129,984 bytes free. The packed update
uses 791,040 bytes including sector metadata. Check each new build with
`python3 tests/updater-size.py /path/to/nrioTool`. The generator tests
round-trip 6, 7, 8, 9 and 15 units and reject a byte beyond 15. That
format limit does not establish how many units a particular cart can
safely use. The current bridge size test enforces a six-unit ceiling.

Keep working firmware installed during routine browser updates. Replacing
the root menu file avoids programming the hidden boot region. The software
tests simulate writes and retries. They cannot establish erase-cycle life
or the remaining endurance of an individual NAND chip.
