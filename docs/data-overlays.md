# Data overlays for N-Card Lab 21

## Automatic mode

Run `make` and install the resulting xmenu.dat or xulumenu.dsi as usual. Both contain the compressed nds-bootstrap apfix.pck snapshot. Keep the game on the N-Card. Neither a PC conversion nor a separate pack on the card is required. Leave free space in the N-Card filesystem for DSYSTEM cache files. Back up your cart before testing.

1. A manual Example.XOV beside Example.nds takes precedence. An invalid manual file stops mapping.
2. To disable automatic replacement for this game, place an empty Example.NOAP beside Example.nds. Also move any manual Example.XOV out of the way to use the unmodified data.
3. Otherwise the launcher checks the stored title code and header CRC16. If the entire entry fits the data-overlay rules, it constructs XOV1 directly from affected original chunks. Unsupported entries and unmatched titles follow normal launch without an automatic overlay.
4. Before the map is built the launcher writes or reuses a content-named file such as DSYSTEM/28E66B29.XOV. It verifies the bytes before use and rebuilds the cartridge map through the normal FAT and NAND checks. The original game file stays unchanged.

Each cache uses a 16 KiB index plus 16 KiB per changed chunk, subject to FAT allocation. A changed payload produces a new name. Older cache files may remain. Keep other DSYSTEM files and saves intact. If a cache is incomplete, conflicting, out of space or cannot be published, launch stops. Back up the affected file and its transaction files before recovery, or use the per-game opt-out. The overlay builder skips entire mixed entries and never edits the staged CPUs. RAM availability can limit large overlays.

## Conditional runtime records

A separate DS-mode path accepts exact title and CRC matches from the
bundled pack. It checks the ARM7 layout and accepts only guarded,
fixed-address RAM writes with a complete reset terminator. The interpreter
can read Timer 0 for a halfword condition. Timer writes remain blocked.

A manual XOV, a NOAP marker or selected user codes take priority. Native
DSi mode, banked saves, dual maps, wildcard checksums, inline programs and
computed writes are excluded from automatic runtime records. The original
ROM and the user's code selection stay unchanged. The four YKW records
passed parser tests on a synthetic SDK layout. Gameplay remains unverified.

## Optional manual overlays

Use an original image and a same-size edited copy containing your own data changes. The PC builder produces one .XOV file. Only the original game and its .XOV belong on the N-Card. The launcher uses XOV1 and cannot read apFixOverlays.bin directly.

## Prepare on a PC

Use Python 3.9 or newer. Run these commands in a local folder on the PC. The first command refuses to overwrite an existing file. On POSIX the output directory must support hard links.

    python xov.py build Example.nds Edited.nds Example.XOV
    python xov.py verify Example.nds Example.XOV

Close the emulator and back up the complete cart folder. With a fresh Windows kit, use `Run-NCard.cmd Example.nds Example.XOV` on first setup, or `Run-1GiB.cmd Example.nds Example.XOV` for larger titles. Use 8.3 filenames. For a physical test cart, back up saves before using a new launcher. Put Example.XOV beside Example.nds before building the virtual cart. When updating removable media, copy with a temporary extension, verify the transferred file and rename it to Example.XOV after the transfer finishes. Keep the prior version until the new one works. A partial .XOV stops map preparation. Remove it or restore the previous file. Rename the sidecar to Example.off to disable it. Do not mix two games with the same filename stem in the same folder.

## How it works

The builder compares complete images in 16 KiB chunks. It syncs, closes and rereads the new cache before publishing it. The launcher checks file length, the 512-byte game header, the index checksum, and every source and replacement chunk named by the index. CRC32 detects accidental changes. It does not authenticate a file. Only use trusted edits. Unchanged chunks outside the index are not checksummed during launch. Rebuild after changing either input.

The FAT walk collects addresses before direct NAND access. The launcher applies the index only after every entry checks out. Normal bank staging, split repair and mapping then use those addresses. Game reads use the installed map. Disabling a cache or moving it changes the bank verification key. The launcher can still update saves, repair files and maps as part of normal launch.

XOV1 uses one 16 KiB index followed by 1 to 640 complete replacement chunks, up to 10 MiB of payload. Little-endian fields are the magic XOV1, image size, count and header CRC32 followed by ascending triples of chunk index, original CRC32 and replacement CRC32. The final four bytes hold the CRC32 of the preceding index bytes.

Unsupported edits include length changes, the first 32 KiB, CPU executable regions, the 15-chunk ARM7 worker region, partial final chunks and the three reserved final chunks of a 512 MiB image. DS mode can use the data portion of a chunk that straddles the end of ARM9 or the start of ARM7. Before mapping, the launcher compares the protected bytes with the original ROM. It rejects changes to those bytes even if the CRCs match. A save worker using that same chunk takes priority.

Native DSi mode skips automatic entries that need shared chunks. A manual overlay that needs one will stop launch. Move the sidecar aside or use DS mode. Ordinary data-only chunks still work in either mode.

## Check the published virtual map

Exit the emulator. Read the lower and upper map slots from the trace for the actual launch. These example addresses can vary.

    MapCheck.exe cart Example.XOV 300000
    MapCheck.exe cart Large.XOV 300000 340000

MapCheck reopens an existing journal, selects the supplied maps and compares each mapped 512-byte sector against the cache. Use xov.py verify first to check the source and index. MapCheck checks the installed payload only. A successful comparison cannot guarantee that an edit works in gameplay.

## Import an nds-bootstrap apfix.pck entry

Use Python 3.9 or newer on your PC. Supply a trusted local nds-bootstrap retail apfix.pck and your original game. Start with the read-only check.

    python xov.py check-pck Game.nds apfix.pck
    python xov.py check-pck Game.nds apfix.pck --native

The second command applies the additional native DSi restriction. Use the same flag with `pck` when targeting native DSi only. The active save worker is checked at launch.

If the entry is eligible, build the sidecar and verify it.

    python xov.py pck Game.nds apfix.pck Game.XOV
    python xov.py verify Game.nds Game.XOV

Put Game.XOV alongside Game.nds in the N-Card filesystem. The launcher still uses XOV1. The pack stays on the PC. Keep existing overlays backed up. This command refuses to replace or combine an existing overlay. To update, build in a fresh directory and verify before switching copies. Removing the sidecar restores automatic selection.

The importer matches the four-byte title code and stored header CRC16. It accepts a single ordinary IPS entry with all writes in the region between the end of ARM9 and the start of ARM7. It handles literal and run-length records in order, including overlaps and chunk crossings. The XOV reserved-chunk rules still apply. A match does not establish that a game works.

The offline XOV importer cannot represent runtime actions. Runtime cheats, ARM9-only entries, resizing records, ambiguous matches and mixed entries with any unsupported write are rejected as a whole. No partial overlay is published. The importer checks the packed index and bounds but cannot authenticate the source. Use the generated data/apfix.pck to test the same revision as the build.
