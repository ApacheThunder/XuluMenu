# Hardware and game checks

The [game database](compatibility.csv) records individual runs. Filter on
the four-character game code and decimal revision, then compare the build
and boot route. A successful launch alone says nothing about save persistence.
Unknown fields stay explicit. Historical failures need a new run before
they can be assigned to a current build.

See [cartridge NAND saves](nand-saves.md) for storage requirements and unsupported save paths.

## Local regression results

The 3fba1df library scan checked 2,363 entries. The linked launcher check
passed for 2,157. The other 206 were non-retail or had invalid headers.
These are header and route checks. Only individual game runs appear in
the game database.

Both US HeartGold revisions tested reached the bedroom. Revision 0
responded to movement after the character shrank. Disgaea reached its
load menu with a simulated raw read error. A new game reached the
Awakening dialogue with the DS-Linker timing profile.
The earlier physical RC11 failures still need console retests.
The European Phineas and Ferb Ride Again reached the main menu with the
updated melonDS ARM9 replacement BIOS. The US version needs a separate
retest.

### Runtime record checks

Eight of the 18 supported runtime records matched the local library.
All eight reached visible game screens on virtual DS carts. No save
persistence or late-game behavior was checked in these runs.

| Game codes | Last screen reviewed |
| --- | --- |
| BJCP | Tracking cinematic |
| BEBD, BEBP, BEEP, YEEP | Player name entry |
| YKWE | Spring Breeze selection |
| B3UE, B3UP | Language selection |

CLJP reached file selection with the unsupported record skipped. BKIP
header B6A3 reached the train intro without the 8FC0 patch. In that
run the trace missed a sustained handoff. Several name and language
screens also showed an unchanged bus while waiting for input. Check
the captured screen before diagnosing a hang.

## Hardware matrix

| Console and cartridge | Firmware and entry | Observed result | Still open |
| --- | --- | --- | --- |
| DSi, 2 GiB DS-Linker | Migrated from 1.23O to XuluDisk 0.6.3, root xmenu.dat | Recovery and normal boot worked. After Guided Setup finished a pending save and prepared game maps, Mario Kart DS (AMCP revision 0) launched and retained progress after reboot. | Other DS-Linker revisions and banked saves |
| DSi, 2 GB N-Card | Legacy XuluMenu uDisk, root xmenu.dat | Diamond kept progress across a cold boot and a switch to Zelda and back | More titles and capacities |
| Same cart | Legacy XuluMenu uDisk, root boot.nds override | Diamond launched but lost progress on reboot | Autoboot Compact moved the journal before menu startup in replay |
| Same cart | DSi SD, nrioTool snapshot test | Diamond’s fresh 512 KiB export matched the lower NAND bank plus SRAM byte for byte | Restore to a live cart untested |
| Same cart | DSi SD, Italian White revision 0 | DS and native DSi saves persisted. Both native save halves matched the export after switching to Diamond and back | Interrupted native save recovery tested in simulation only |
| DSi, 2 GB N-Card | XuluDisk → Boot stock uDisk 1.45 | Temporary stock boot opened XuluMenu through the root xmenu.dat | Save persistence on this route and physical USB operation |
| Other N-Card capacities, DS and DS Lite | File menu | Untested in this series | Boot, save and recovery |
| DSi, 2 GB N-Card | XuluDisk 0.4, root xmenu.dat | Normal and verbose cold boot, L + R recovery and DS homebrew launch from the B shortcut passed. Italian White revision 0 loaded restored DS progress and retained a new save across power-off. | Slot-2 USB on DS or DS Lite and firmware rollback |
| DSi, 2 GB N-Card | XuluDisk 0.4, root xmenu.dat per test plan | Tetris DS (ATRP) and Mario Kart DS (AMCP), both revision 0, booted and kept progress after reboot with standard EEPROM and 2 Mbit Flash respectively | Other revisions and capacities |
| DSi, 2 GB N-Card | XuluDisk 0.4.1 | Owner confirmed installation and the new Boot XMenu/XuluMenu label in recovery | Physical USB, stock format entry and rollback remain unverified |
| DSi, 2 GB N-Card | XuluDisk 0.5 | Owner confirmed the upgrade from 0.4.1, L + R recovery boot, Check save status and launching XuluMenu from recovery. SRAM reading unspecified. | Automatic startup and physical rollback |

## SDK5 banked saves

For games already configured for 4 Mbit saves, DS mode checks the ARM7
executable independently of the game ID, filename and revision. The known
SDK5 image is 0x28F84 bytes with CRC32 6960D3CB. The loader uses the ARM7
offset from the ROM header and checks the startup table and each dispatcher
call before applying the patch. A missing stock resource or invalid bank
registration still stops launch. If you see **Unsupported save layout**,
press **B** to protect your progress.

Black, White, Black 2 and White 2 samples with that image passed the
simulated DS dispatcher and bank tests. Selected 512 MiB Black 2 and White 2 images
can use [experimental dual maps](dual-map.md) in DS mode. An ARM7 match alone does
not establish game compatibility.

The experimental native adapter recognizes nine ARM7 fingerprints.
Eight normalize the SDK release byte. The longer startup layout uses
an exact fingerprint and a different relocation table and IRQ site. It verifies the seven call sites, the
staged ARM7i records and heap boundaries before bank writes. Local tests
used ARM7 images from V2GV, VACV, VBVV, VSOE, VCDV and VPYP plus a
synthetic unit 3 header. These exercise a forced 512 KiB fixture. They do not establish
those titles’ required save capacities, physical boot or in-game persistence.
The replay uses the two registered bank geometries, verifies worker fetch
and reuse, and checks cross-bank reads and writes. Run
`python3 tests/twl-banked.py /path/to/stock-xmenu.dat /path/to/game.nds`
from a split build with the selector-4 replay modules on PYTHONPATH.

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

### Archived ExpressCard and MK5 GIGA volumes

The stock DSGBAFLS FAT16 images with 3,978,944 sectors and two 121-sector
FATs describe 108 more entries than the tables can hold. XuluMenu and
nrioTool also handle other mirrored FAT16 layouts where each table
falls short by less than one sector. They limit reads to addressable
entries and compare both copies of each FAT sector used by the chain. A missing mirror, disagreement or invalid link
still stops mapping. This changes neither formatting nor allocation.
Keep backups and avoid filling a volume with inconsistent geometry.

Run `python3 tests/archive-fat.py image1.img image2.img` against extracted
stock images to replay root and first DSYSTEM cluster file chains and
first-match save selectors. These checks do not exercise physical boot,
spare bytes or save persistence.

## B7 capacity check

Run `python3 tools/rom-map-audit.py game.nds` to compare the file and the
declared data extent against the 16,384-entry map. Use
`python3 tools/rom-map-audit.py game.nds --fit-copy smaller.nds` to create
a separate verified copy when the tail is unused FF padding. The command
keeps the complete final 16 KiB chunk, all declared DS and DSi data, and
any additional non-FF data. It refuses an existing destination, an incomplete
input or a NAND-save header. Never replace the original during testing.

The tool cannot shrink required game data. For example, the tested Black 2
and White 2 images need more than one normal table. The launcher
validates both tables independently on the supported dual-map route.

## Startup review

The European Ride Again sample (VPFV) reached language selection. The US
sample (VPFE) reached the main menu on both a fresh virtual cart and the
imported DSFlash2 image with external DSi BIOS and firmware enabled.
With the built-in BIOS, the same imported image stopped at ARM9 address
`0240547C`. Use your configured DSi system files in the N-Card lab or
select DS mode once. The V2GV sample has also passed later startup tests.
These results do not verify physical save retention.

## SDK5 memory checks

The earlier dispatchers using r4 have different erase targets. The larger
static data area in those profiles and in the extended startup profile
requires a separate worker address. The tests execute the heap initializer,
check descriptor registers on rejected erases, verify the relocated worker
and repeat cross-bank operations. A code-list reservation must also leave
the game's static allocation intact.

On a known layout with out-of-range ARM7i relocation records, the DSi
launcher stops before preparing a new save. Compatible enhanced titles
offer **A** for a single DS launch or **B** to go back. Enhanced games share `.SAV` by default. **Separate saves** selects
independent DS and DSi progress. Cheat selections remain mode-specific.
The stored mode stays unchanged.
The VBVS default now uses 512-byte EEPROM, with the cart database taking
priority as usual.
