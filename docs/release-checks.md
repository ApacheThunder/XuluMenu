# XuluMenu release checks

Record the XuluMenu, nrioTool and N-Card emulator commit IDs and the checksums of the tested packages. Run the following in a clean workspace. Keep games, save data, keys, console profiles and cart captures outside the release directories.

## Software

1. Build XuluMenu with `make`. Run `make release-firmware` and `python3 tests/release-firmware.py` in a full checkout. The historical firmware build must match the reviewed checksum. A normal `make split` produces a development image.
2. Build nrioTool against the verified firmware as described in its manual. Verify both launcher files and the packed data against the standalone checkout. Use the same selection for nrioTool verification and packaging. The default uses the development firmware. Add `--firmware historical` to both commands for the reviewed image.
3. In the emulator repository, run `python3 tools/ncard/compatibility.py INPUT.json NEW_OUTPUT` with private test inputs for library, recovery and bank migration. Inspect each group and the paired cold-boot profile report. Retain the input revisions and results with the candidate.
4. Exercise fresh setup, stock installation, previous-version upgrade, repeat installation and rollback on disposable FAT images. Test both regular and 4 Mbit writes, interruption, low battery, and cold restart. Confirm both save files and previous backups. See the [dual-map replay](../dual/REPLAY.md).
5. Generate the SD and Windows kits using nrioTool's packaging scripts. Verify each SHA256SUMS after extraction, compare the two launchers in NitroFS with the standalone builds and confirm the docs, licenses and notices are present. Never include private test fixtures or recovery folders.

### Regional save replay

Run `python3 tests/region-saves.py STOCK_XMENU LIBRARY library.csv` using the same folder and linked matrix created by the lab. This checks ARM7 storage, shared and separate saves, and native staging on both 64-page and 128-page blocks. Images with invalid ARM7i records must fail staging before bank restoration. Read the final list of untested regions. A successful storage replay does not establish native gameplay.

### ARM9 display startup

After building the menu and firmware, run `python3 tests/display-init.py` with Unicorn and devkitARM tools available. For nrioTool, pass its ARM9 ELF and matching NDS as the two arguments. This checks CPU writes and DMA ranges during display initialization. It cannot reproduce 3DS screen timing.

On a 3DS, try several cold starts with the updated `xmenu.dat` and unchanged firmware. Check the last rows of both screens in the browser. Compare with the installed XuluDisk recovery screen (hold **L + R** at power-on) and direct DSi launch where available. Record the first affected screen and whether closing and reopening the lid clears the artifact.

## Physical validation

Use a backed-up test cart with stable power. Start with the read-only checks. Stop at the first unexpected result and keep the old files, pending journal and diagnostic report. Never simulate a power failure on physical hardware.

| Check | Pass condition |
| --- | --- |
| Inventory | Record console, cart model, flash ID, firmware, launch route and confirmed backups. |
| Read-only timing | Run MapTiming.dsi from console SD with existing distinct maps. Photograph the complete result and record which cart image it matches. If no pair is present skip the measurement. Never erase a map to create a test pair. |
| Existing installation | Boot the prior working menu, clear pending saves normally, then use Check Cart. A repeat file installation preserves the stock backup and existing saves. |
| DS and DSi | Boot through xmenu.dat and xulumenu.dsi separately. Confirm the selected game and launch mode. Test the incomplete-image warning and cancel before confirming DS once. |
| Save cycle | Make identifiable progress, wait for completion, cold boot and load it. Repeat after another game. Check ordinary EEPROM and Flash, then a known working banked title. Check DS → DSi → DS progress, then enable Separate saves and confirm independent progress. |
| Dual maps and data overlays | Check a complete supported game with saves, then a data-only overlay with and without the per-game opt-out. Confirm unchanged source files and stable reads. |
| Optional USB | On DS or DS Lite with the correct Slot-2 writer, use a disposable test file and compare the copied bytes after safe ejection. Cancel computer format prompts. |
| Optional firmware | Only on a separate recovery-capable test cart, verify the approved image, recovery route, backup and rollback. A file-menu update alone does not require flashing. |

Keep physical retail NAND saves out of the support claim. The lab models that hardware in software. A successful virtual boot does not establish physical switch latency or adapter compatibility. EeviCart verified linear B7 lookup on one DS-Linker. Other NAND profiles still need measurements.

## Sign-off

Only tag the exact tested commits. Publish matching source, checksums, installation and rollback instructions, the list of tested hardware and any limitations. Label the scope of emulator-only results. If a binary changes after testing, repeat the affected checks.
