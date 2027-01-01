# B7 verification and copy indexing

Use `nrioTool.nds` to copy a game to the N-Card. Preserve its save,
matching `.4MB` marker if used, and existing repair files beside it.
Launch with **A**.
Hold **L** when pressing **A** to request a full check.

## Check game data

Press **START** in XuluMenu, select **Check game data**, change it with Left or Right and press **START** to save. Both DS and DSi launches use this setting. New setups and settings files without this option default to **Off**. Explicit selections are preserved.

**Off** skips the full data scan for games using banked saves. The launcher still checks the header, filesystem mapping, split chunks and repairs flagged in a matching verification record. It leaves the verification cache unchanged. Damage outside those checks can go unnoticed, including repairs that no longer have a matching record. Turn this on for unreliable carts. Hold **L** while launching with **A** for a one-time full check.

In a 512 MiB White 2 test on the same 1 GiB virtual cart, the first
mapped read was observed about 780 emulated frames after launch selection
with quick checks and 9,840 with the full scan. Sampling was every 60
frames. Both runs verified seven map samples. Actual card speeds vary.

## Split ROM chunks

One B7 entry represents one continuous 16 KiB range. During a pending
NAND update the start can be in the new block and the end in the old
one. XuluMenu first checks whether the missing pages are identical.
If that check is inconclusive it can use an existing verified repair
or compare both physical ranges with the logical file data. Reusing a
whole range requires clean ECC and a second matching read. This check
does not force the NAND driver to finish a pending write.

When neither range matches, the launcher can save the verified chunk
in a new `.FIX` or `.FX2` beside the game. It rebuilds the map after
writing. Leave those files in place. An interrupted transaction or
unusable chain in one slot does not hide a valid second slot. Read
errors still stop the launch.

For both ordinary and banked games, a missing NAND address beyond EOF
can be unused padding. If a trimmed game ends partway through that chunk,
the launcher reads only the sectors containing file bytes and pads the
rest with FF in the repair copy. It checks repeated reads before writing
a new copy. A missing sector containing even one file byte stops launch
and reports the zero-based chunk and logical sector (LBA). The earlier
mapping progress count is only updated every 512 chunks.

Ordinary games only scan chunks needing repair. This partial scan never
creates a full B7 record.

## Shared padding for trimmed retail games

When a retail header reports a larger cartridge and the declared used
data fits in the file, XuluMenu can fill the remaining whole 16 KiB
map entries with one shared address. Each map covers up to 256 MiB. [Dual-map games](dual-map.md)
use two tables and require verified padding. Homebrew uses its original mapping.

The first eligible launch may create `fat:/DSYSTEM/XULUPAD.BIN` on the
N-Card. It contains 16 KiB of FF bytes and occupies one FAT cluster.
Leave it in place. XuluMenu checks the current FAT chain, physical
continuity, page markers, data and ECC before reusing the address.
If the file is unavailable or fails validation, dual-map games can reuse
a complete, aligned 16 KiB chunk of FF bytes from the game. XuluMenu
samples up to 128 mapped chunks, checking the selected chunk twice
including ECC. If no candidate passes, launch stops. An existing
padding file is never overwritten.

A partial last chunk keeps its real file bytes. If its trailing bytes
need padding, XuluMenu can create a verified repair beside the game.
Only complete chunks after EOF share the padding address. The ROM and
save files do not store the padding. This feature has been tested on
simulated storage and still needs a hardware check.

## Where the verification record lives

Both DS and DSi launches use the N-Card's `fat:/dsystem/*.B74` records.
This includes a DS-mode game launched from the DSi browser. No console SD
mount is needed for verification. With checking enabled, the first banked launch may read the full
game. A missing or invalid record triggers a full check. If a record cannot
be saved, the launcher rechecks the mapping before proceeding.

Older records and nrioTool copy hints in `sd:/_xulub7` are left untouched.
They are not required or read by the launcher. Never copy a record between
cartridges as proof of integrity.

## What gets skipped

- A compatible N-Card record must match the header, file size, timestamp, first cluster, FAT chain and checksum. The launcher rebuilds the physical map and checks moved, unobserved and previously corrected chunks.
- With checking enabled and no valid record, the first launch reads the entire mapped game. The pure ECC calculation uses ARM instructions. No cartridge command timings changed.
- When creating .FIX or .FX2, the launcher remembers which chunks passed during this launch. It still rebuilds the map and rechecks repairs and moved chunks. It does not deliberately rescan unchanged clean data. Insufficient memory, a missing cache, or changed source metadata can cause a full scan. A manual scan overrides copy hints. Changes in place that preserve file metadata and physical addresses can evade caching. Force a full scan if in doubt.
- Bank registration is still required. The menu includes its own save resources. Existing .FIX files are preserved. A split or unusable repair candidate is skipped. XuluMenu can add a supplementary .FX2 when needed. Unresolved errors stop launch.

## Validation

The new paths passed software tests. Physical timing and cross-mode reuse still require confirmation. Leave working hidden firmware installed.


## Measuring first-launch verification

The menu ARM9 ECC helper now accumulates four row masks while reading
the same 128 words per sector. It folds each mask once at the end. The
ARM7 loader and XuluDisk retain their previous helper. Cartridge timing,
ECC voting, repairs and cache eligibility are unchanged.

Run `python3 tests/ecc-perf.py old.elf old.dsi new.elf new.dsi --old-arm`
with matched ARM9 ELF and launcher pairs built with devkitARM and Unicorn
available to the test environment. Omit the final flag for a Thumb baseline.
The test counts executed instructions and compares each ECC byte across
all 4,096 single-bit inputs, uniform sectors, a byte pattern and random data.

In ARM9 replay the XuluWear baseline used 767 instructions per sector
and the optimized build used 546. This excludes NAND transfer latency,
screen updates, error correction and all other launch work. End-to-end
timings require the same cart, title and mode with a forced full check
on each build.
