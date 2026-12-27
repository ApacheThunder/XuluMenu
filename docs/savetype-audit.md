# Review N-Card save types offline

## Built-in coverage

The sorted table in `arm9/source/native/save-types.inc` contains 1,092
original entries plus 288 annotated fallbacks. Of the additions, 232 use
selector 1 for 512-byte EEPROM and 56 use selector 3 for 256 KiB Flash.
They previously used the generic selector 2. Later updates also added V2GV and VDEE as banked defaults.
VLIP and VT3V use 512-byte EEPROM. Both reached language selection after a save-access error with the generic selector in emulator tests. Existing database entries still take priority.
The 24 disputed selectors and the conflicting AO3P duplicate were excluded.
The launcher still honors valid cart entries and per-file overrides.

The first review used an archived database with SHA256
`b6bf22cdbb230bd065f9d4b0c9651412e5932f3fc39a42f4aee3f709d1b2238c`.
Running the audit again lists these 288 IDs as built-in matches. The
cross-check test verifies all annotated entries against the pinned files.
On-device persistence is unverified. Back up any existing save before
testing an affected title and check progress after a power cycle.

## Offline review

Use a copied database from the same cart. The bank registrations are specific
to that cart. This tool never installs a database or changes the input.
It models the shared lookup before any per-file .4MB override.

Run from the XuluMenu repository with Python 3. Use a new output directory.

```sh
python3 tools/savetype_audit.py SNAP001/SAVETYPE.SDB ROMList.cpp review
python3 tests/savetype-audit.py SNAP001/SAVETYPE.SDB ROMList.cpp
```

The second command needs a C compiler. It builds the actual lookup and tests
all proposed additions in a temporary directory. It does not emulate saving.

The reference for this comparison is the melonDS team's
[ROMList.cpp](https://github.com/melonDS-emu/melonDS/blob/068ef39083b4983819ee4ee25c748ff4be59f049/src/ROMList.cpp)
and [CartRetail.cpp](https://github.com/melonDS-emu/melonDS/blob/068ef39083b4983819ee4ee25c748ff4be59f049/src/NDSCart/CartRetail.cpp)
under [GPL v3 or later](https://www.gnu.org/licenses/gpl-3.0.html).
SaveMemType is an index. Game codes in the source are little-endian integers.

| melonDS index | Storage | N-Card selector | Policy for previously unknown IDs |
| --- | --- | --- | --- |
| 1 | 512 B EEPROM | 1 | Review candidate |
| 2, 3 | 8 or 64 KiB EEPROM | 2 | Already the default |
| 5 | 256 KiB Flash | 3 | Review candidate |
| 6 | 512 KiB Flash | 4 | Needs bank and ARM7 patch checks |
| Other | Includes NAND and unknown | Unmapped | Skip |

In review.csv, cart_rows_in_order lists every original selector. XuluMenu
uses the first valid record, with special handling for AZEJ and AZEK.
Existing records and built-in title profiles take priority. A conflict
requires separate testing. A candidate is a capacity-based suggestion,
without proof of compatibility or save persistence on hardware.

After independent verification, put reviewed four-character candidate IDs
in approved.txt, one per line, and generate a local preview.

```sh
python3 tools/savetype_audit.py SNAP001/SAVETYPE.SDB ROMList.cpp preview --approve approved.txt
```

SAVETYPE.preview retains the original bytes in order and appends reviewed
records only. Keep it off the cart. No compatibility claim is made for a
larger database in stock XMenu. Never share a cart-specific preview.

## Cross-check the review

Place the pinned ROMList.cpp above and these two files in a local references
directory. The tool checks SHA256 before parsing. It generates reports only.

* [Wood R4 1.62 savesize.bin](https://github.com/DS-Homebrew/flashcard-archive/blob/50d8dc288f68648f738e869214eb9dd9981ca813/archive/R4_original_M3_Simply/R4DS_Wood_R4_1.62/__rpg/savesize.bin)
* [Acekard RPG akMenu 4.11 savelist.bin](https://github.com/DS-Homebrew/flashcard-archive/blob/50d8dc288f68648f738e869214eb9dd9981ca813/archive/acekard.com/AceKard_RPG/old/AceKard_RPG_akMenu_4.11/__rpg/savelist.bin)

```sh
python3 tools/savetype_crosscheck.py SNAP001/SAVETYPE.SDB references comparison
python3 -B tests/savetype-crosscheck.py SNAP001/SAVETYPE.SDB references
```

The [SAVE_TYPE definitions](https://github.com/flashcarts/woodrpg/blob/5f631f796cb237684628663677f78c72bb39120d/akmenu4/arm9/source/savemngr.h)
give the capacity labels. The 19-byte Acekard rows match SAVE_INFO.
Wood's 8-byte format is inferred from the archive. Both files are grouped
by game code because the N-Card table has no revision field. Distinct
sizes for a code remain visible. Empty capacity fields mean unavailable
data. A zero represents an explicit no-save entry in the flashcart list.

In each CSV, "both match" means both flashcart lists agree with melonDS
on capacity. "Selector only" means their capacities differ but map to
the same N-Card setting. Only previously unknown 512-byte EEPROM and
256 KiB Flash candidates with both matches reach hardware review.
Shared ancestry is possible. The three lists do not constitute three
independent hardware measurements. The approval list for the separate
preview command remains a manual decision.

## Check a specific N-Card library

Use nrioTool's read-only checks, page 1, then press X for Library.
Copy the verified LIBnnn.CSV from SD and run this in XuluMenu:

```sh
python3 tools/library_review.py LIB000.CSV
```

Rows marked DB+288 are affected by the added defaults in DS mode.
A .4MB marker takes priority over the first valid cart row. The last
column means the same game code and revision has a recorded DS persistence
pass on at least one build. That observation may use another selector or
boot route. A scan does not establish boot or save persistence. The tool
does not infer native DSi behavior.

For an optional capacity comparison, use the same reference folder as
the cross-check above. Run the linked test with the matching menu and
ARM9 ELF, the same cart's archived SAVETYPE.SDB and the verified CSV.

```sh
python3 tools/library_review.py LIB000.CSV --references references
python3 tests/library-selector.py xmenu.dat arm9/xulumenu-twl.elf SNAP001/SAVETYPE.SDB LIB000.CSV
```

The comparison groups by game code. A capacity is consistent when at
least two lists agree, all available records give the same size and
the selector matches. Unlisted games have no evidence in those lists.
The linked test uses Unicorn to run the DS selector against mocked
file operations. Neither test establishes whether a game saves correctly.

The offline audit reads the dual-map title list from `dual/profiles.h`. All
six regional IDs use the same built-in 4 Mbit selector as the launcher.
A valid cart override still takes priority. Reference sizes marked for
review describe a possible mismatch. Preserve the original save and
confirm its capacity before changing a selector.

## SDK5 save review

Use Python 3 and a **copy** of the intended cart's SAVETYPE.SDB. The new checker
recognizes 50 header fingerprints across 49 game IDs. The two available
references (Wood and melonDS) agree on their sizes. The pinned Acekard list
has no matching entries. These are review candidates, and the built-in
default table remains unchanged.

```sh
python3 tools/sdk5_save_review.py --database SAVETYPE.SDB first.nds second.nds
```

The report numbers the input files in argument order. An unknown header
produces no suggestion. An existing cart entry takes priority. The checker
cannot see a marker kept separately on your N-Card. An empty .4MB marker
takes precedence at launch.

For an ordinary candidate you have checked, specify its code and a fresh
output path. This example assumes the scan listed VC2E as a candidate.

```sh
python3 tools/sdk5_save_review.py --database SAVETYPE.SDB --approve VC2E --output test.preview first.nds
```

The tool appends new records to a separate preview. Repeat --approve for
additional codes. The cart database keys by game ID, so a change would apply
to **every revision** with that ID. Keep the original database and saves
backed up. Do not transfer a database between carts. The command does not
install the preview, convert existing saves, or select banked mode.

## Batch compatibility scan

Build the checker in docs/native-retail.md. Then run from XuluMenu.

    python3 tools/library_matrix.py /path/to/library report.csv --audit ./sdk5-audit

The tool recursively tests .nds files in sorted path order. The input
column is the one-based position in that list. The CSV omits paths. It
reports the DS executable ranges, DSi data and startup evidence, effective
selector, adjacent save size and possible conflicts. Its output must be
a new file. No games or database entries are modified.

Use --database with a copy of the intended cart's SAVETYPE.SDB. Without it,
the result models built-ins and file markers only. Add --references with
the three pinned reference lists for capacity review. Reference sizes are
in melonDS, Wood and Acekard order. Blank fields indicate missing evidence.
Use --linked in the developer lab to replay the selector in xmenu.dat and
xulumenu.dsi using the matching ARM9 ELF, Unicorn and arm-none-eabi-nm.
A pass confirms selector agreement, not a successful boot or save. Use
library_review.py on LIBnnn.CSV for mounted-cart evidence. Old six-column
exports remain readable but lack DSi and conflict details.

For a local searchable report, scan the same unchanged folder once
without a database and once with your copied database. Keep the same
reference lists for both runs.

    python3 tools/library_dashboard.py defaults.csv archived.csv review.html

The generated page contains the reviewed IDs and results, runs offline
and starts on cart conflicts. A changed selector alone can be intentional.
The report makes no changes to the database or saves.

## Review capacity conflicts by ID

Use the same reference folder and copied database that produced the scan.
The plan reports one row per ID with a selector discrepancy and counts
all copies. Differing reference values, missing evidence and unmapped sizes
remain in the original matrix. The planner excludes them from proposals.

    python3 tools/save_review_plan.py archived.csv SAVETYPE.SDB references review.csv

A preview requires explicitly selected IDs marked optional preview, a new
report path and a new .preview path. Use --approve ID once for each reviewed
ID and --output choices.preview. No command installs the result. Marker
conflicts, incompatible existing save sizes, current cart rows and banked
save candidates are held back. An ID affects every revision of that game.
Never install a database from another cartridge. Keep backups before testing.
