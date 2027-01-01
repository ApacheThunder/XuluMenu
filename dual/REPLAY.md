# Native DSi dual-map replay

The `--native` replay below checks the separate DSi file. Enable **Separate saves** for that test. With the default shared setting, add `--shared` alongside `--native` to check the same native timeline against `.SAV`. Run `python3 tests/dual-save-switch.py STOCK_XMENU GAME.nds` for a disposable bank and journal replay of both settings.

Use the N-Card development emulator and your own complete supported game. These checks require a working native DSi profile and a virtual cartridge with 4 Mbit save banks. Keep the unmodified base, original saves and any personal console data separate.

For English White 2 revision zero, test with a winter date as well as a
January date. The affected dump stopped in August and December. The title
alone no longer triggers a mode prompt. If the winter-data warning appears,
**A** continues and **B** cancels. Keep unmodified and overlay runs in
separate virtual carts. Use the same date and compare the saved location.

## First save

1. On a fresh virtual cart, select the game and reach its opening sequence once to warm the map cache. Leave the game selected. Exit and back up the entire virtual cartridge directory. Use a new copy with no player progress for the replay.
2. In Bash run `source dual/native-replay.sh` from the XuluMenu source directory. Start the emulator with its `tools/ncard/dsi.sh CART xulumenu.dsi` launcher. The script supplies frame-based button inputs. It does not start the guest.
3. Check the location and menu visually at frames 23400 and 25800. The replay expects the player in the starting bedroom and the Save option highlighted. Menu timing depends on the dump and cart state. If it misses the prompt, start from the disposable backup or save manually. Never apply this sequence to a personal save.
4. Wait for the in-game save confirmation and return to the room. Verify an increase in the activity log's write counter during the save. After frame 33000, close the guest normally and preserve this journal.

## Cold restart

1. Work on a copy of the saved cart. In a fresh shell run `RELOAD=1 source dual/native-replay.sh` and start the same launcher. Inspect Continue around frame 3600 and the loaded room around frame 6300. Confirm the player and location match.
2. For a synthetic lab image use the emulator's `tools/ncard/export.cpp` utility with the NAND base, chip ID, reopened journal and a new FAT image path. Run `fsck.fat -n VOLUME` on the result.
3. Run `python3 dual/verify-save.py VOLUME --code IRDF --native --story-log STORY --restart-log RESTART` with the actual title code and the two complete activity logs. The verifier checks for a write after frame 23400 and no reinitialization through frame 6300 on restart. This checks for a changed, nonblank 512 KiB .dsi.SAV and a separate rollback file. The original DS check still defaults to IREO.SAV. When starting DS mode without an existing save, perform two separate saves with a full writeback and reload between them before testing rollback. The first save has no predecessor to preserve.

The counters and file checks complement the on-screen confirmation. A changed file alone cannot establish that the game accepted the save. Keep out-of-range B7 reports visible on unmeasured devices. The 2555D5EC emulator profile models the linear lookup observed on a DS-Linker.

## Pokémon Black and White shared saves

For the original games, start with a named trainer. Keep separate copies
of the initial save, the save written in DSi mode and the next save
written in DS mode. Run the following from the menu source directory.

```sh
python3 tests/bw-shared-switch.py GAME.nds initial.SAV after-dsi.SAV after-ds.SAV
```

This host test uses temporary banks at 004C0000 and 00540000. It checks
both active halves, both erase geometries, malformed owner records,
rollback files and a stale save followed by a retry. The input files
stay unchanged. For a console check, switch directly to the other
launcher after the game finishes saving. Confirm the new position in
both directions with **Separate saves** off.
