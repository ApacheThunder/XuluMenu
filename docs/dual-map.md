# Experimental dual maps for large DS games

A normal N-Card game table covers 256 MiB. This build supports selected Black 2 and White 2 images up to 512 MiB by switching between two normal tables. The DSi SD launcher can run complete supported dumps in native mode. DS and DSi mode use the same `.SAV` by default. See [Shared saves](browser-plus.md#shared-saves). Incomplete enhanced dumps require confirmation for a one-time DS launch and must still pass the DS layout checks. The feature does not require a firmware update.

## Before testing

1. Back up saves and finish any pending writeback with your current menu. Keep your working launcher available. Use a backed-up test card. This build can erase and republish game tables and write saves.
2. Use a copy that retains all required data. The loader checks the header, ARM9 revision, ARM7 layout and tail before preparing this game's save. Game Info shows the candidate route. Final validation happens at launch.
3. Use Flash 4 Mbit with a verified bank pair. A standalone launch still uses the N-Card for game and save storage.
4. Try the game first with cheats off. Save, let the write finish, restart the same menu, then verify Continue loads the same place. Keep power connected during mapping and save writes.
5. For codes, use DSYSTEM/usercheat.dat or DSYSTEM/usrcheat.dat. Highlight the game, press X then Y, toggle one mode-appropriate code with A and press Start. DS and native selections are separate. No .cht files are required.

If mapping fails, preserve the game and save, photograph the message and power off. Do not format the card or erase map blocks manually. Never force a launch after a bank verification error.

## Coverage

Native IREO reached gameplay and reloaded an Aspertia City save in the emulator. **English White 2 (IRDO, revision 0)** previously stalled after rival naming on 1 GiB and 2 GiB virtual carts. Later native DSi runs with the complete image saved in Aspertia City and reloaded the bedroom on a 1 GiB virtual cart with both the default and DS-Linker controller settings. The cause of the earlier stall remains unknown. Choose DS mode if it recurs.

For a complete image the DSi browser offers **A** for DS once, **X** for experimental DSi or **B** to go back before save setup. Set **DS** in Game Info to skip the prompt. With Separate saves enabled, DS mode uses the DS file. Incomplete DSi images retain the existing missing-data warning and DS fallback.

French and Italian Black 2 and White 2 (IREF, IRDF, IREI and IRDI) each saved in the starting bedroom and reloaded the same player and location after a cold restart. All four exported volumes passed filesystem checks and retained a separate rollback file. See the [native replay procedure](../dual/REPLAY.md). The launcher verifies both tables and selects the lower table again after upper-bank staging. Native cartridge timing remains unmeasured.

The six revision-zero game IDs are IREO, IRDO, IREF, IRDF, IREI and IRDI. Seven additional header and ARM9 combinations share these layouts. A matching ID alone does not qualify a file. A changed 12-byte title is accepted if the header checksum is valid and the normalized header and both executable checks match a tested layout. NAND-save games and unknown large layouts are outside this feature.

English Black 2 saved and reloaded in the N-Card emulator with an instrumented Action Replay test. It also reloaded through the DS menu with just one usable 256 KiB map block. English White 2 and trimmed French Black 2 and Italian White 2 reached the introduction. These are early-game tests. Additional revision variants have only passed file checks.

A physical N-Card passed switching, armed DMA and interrupt testing. MapProbe11 reported a pass on all four high entries with the two tables in the same erase block. The game itself, simultaneous ARM7 save traffic and individual cheat codes still need physical validation. Additional game read sites were observed outside the common SDK handler.

## Implementation and testing

The ARM9 mapper uses retired startup code. The ARM7 cheat engine reserves a separate page before the SDK clears its heap. The interpreter rejects direct and computed writes into mapper state, the command hook and runtime. If the controller goes idle without a reply, the mapper retries the entire selection once with card DMA suspended. A stuck controller, a second missing reply or an out-of-range ROM address stops ARM9 before it can return stale data. The main display may show red for a timeout, amber for a missing reply or magenta for an invalid address. The mapper leaves ARM7 alone and cannot save progress or resume the game. Allow any save activity to finish before restarting.

The launch test rejects simulated aliases at the seven shifted bases observed by MapProbe9 on card 2555D5EC. This checks the launcher against those samples. It establishes no general alignment rule. For instrumentation, read the current issue and select_word addresses with `arm-none-eabi-nm data/dual.elf`. Old benchmark addresses and emulator timings do not establish physical switch latency.

The launcher prefers distinct map blocks. When just one validated 256 KiB block is available, both tables use its standard slots 128 KiB apart. It reads back both before handoff. An interrupted publication can require rebuilding the map. It is not atomic.

The first 32 KiB of the upper bank uses the last two entries of its window. Full images require three identical final chunks. Shorter images must leave at least three full unused chunks and pass the shared padding checks. Seven mapped reads check both tables against the actual NAND data before starting the game.

For local inspection, run `python3 dual/profile_check.py game.nds` with ndspy installed. Compile `dual/validate.c` with zlib for the loader's file checks. Use `dual/run-tests.sh` from a fixture directory with the N-Card emulator checkout as its argument. Use only disposable test images with `dual/guest-run.sh`. Its scripted inputs assume a fresh English Black 2 save, no cheats and the game already selected.


Moon Black 2 beta 4.2 saved and reloaded in the starting bedroom in native
DSi emulation. The exported shared save changed in both halves, retained a
rollback file and passed a filesystem check. The ARM9 file keeps bytes beyond the SDK compressed end.
The host checker uses that end for decompression and the complete stored
image for revision checks. Run `python3 dual/test-entry.py` after building
to exercise all six command sites and rejection of altered signatures.
