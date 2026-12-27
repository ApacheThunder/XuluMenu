# Historical XuluDisk 0.4.1 recovery review

For current recovery, save protection and format controls, see the [0.6.3 guide](bridge.md). The findings below apply to the earlier build.

**Verdict.** Keep XuluDisk as the on-cart rescue menu. It covers the common
case of a broken startup file and can reach the embedded stock runtime
even if FAT will not mount. It does not provide full stock recovery parity.
The highest priority is protecting pending saves when entering stock uDisk.

Reviewed firmware SHA-256 prefix `5b38b2cee6d2`. The owner confirmed
installation and the new menu on a DSi with a 2 GB N-Card. USB hardware
testing remains deferred. No format, firmware write or physical rollback
was performed for this review.

## What works when something breaks

| Situation | Available in 0.4.1 | Limit or next step |
| --- | --- | --- |
| Bad startup override or missing menu | Hold B at power-on to open the built-in file browser. It skips the settings file, USB autoboot, overrides and xmenu.dat. | Requires readable FAT. The browser can inspect files, calculate CRC32 and start supported homebrew. It cannot rename a bad override or reinstall a missing menu. |
| Mount hangs at startup | Hold both shoulder buttons at power-on. Recovery opens before FAT or the USB probe. Choose Boot stock uDisk for a one-session handoff. | Avoid a new scan if mounting hangs. Stock code takes over and can offer formatting. The handoff does not reinstall firmware. |
| Start the installed menu directly | Boot XMenu/XuluMenu checks the root file and can launch XuluMenu while skipping overrides. | Stock XMenu still needs Boot stock uDisk and its startup rules. The first row's label promises more than it delivers. |
| Numbered autoruns | Stock order is autorun1.nds, autorun2.nds, autorun3.nds, then xmenu.dat. XuluDisk delegates numbered files to stock. | XuluDisk gives boot.nds and udisk.nds higher priority. A broken override stops automatic startup. |
| Save pending, interrupted or unreadable | Check save status reads the journal and shows the save owner when recognizable. USB refuses an unsafe journal. Failed writeback locks USB and stock. | Manual stock boot does not itself check the journal. The save report does not establish that SRAM matches disk. Use XuluMenu for normal writeback and nrioTool for a snapshot if uncertain. |
| USB file transfer | Automatic adapter detection and a confirmed Enter USB mode action support D12 and D14. SELECT skips automatic USB. | Requires readable FAT and a clear or absent journal. The DSi has no Slot-2. Simulated detection and loader staging passed. Enumeration, transfers and safe removal need hardware. |
| Stock format menu | The embedded uDisk contains Cancel, Quick Format and Full Format. | No native format action. XuluDisk ignores stock-boot confirmation with START or SELECT held. A later key press inside stock is timing-dependent and unverified. Do not rely on it. |
| SRAM diagnosis | Save checks inspect metadata, stock resources and the pending record. | The stock runtime has an SRAM CRC diagnostic. For retention across power-off, use nrioTool's SRAM battery check with the same cart and no intervening game launch. |
| Legacy USB update mode | Compatible direct-boot carts retain the Stage 2 shortcut. | Separate from USB file transfer and from primary safe mode. Not tested with a physical writer. |
| Firmware damage before XuluDisk runs | No on-cart menu can recover a failure that prevents that menu from starting. | Use a working primary safe-mode route or independent nrioTool recovery. Keep verified block 0, region and file backups. A block 0 backup does not contain the games and saves. |

## Recommendations in order

1. **Protect saves at the stock handoff.** Distinguish clear, pending,
   failed and unchecked states. A known pending save should offer XuluMenu
   writeback. Keep failed writes locked. Preserve a deliberate, clearly
   warned stock rescue route when FAT cannot be checked. Never require
   another mount just to reach that route. Warn that stock can offer to
   erase the filesystem.
2. **Make the boot destination truthful.** On a readable cart, show whether
   the direct target is XuluMenu, another menu, missing or unreadable.
   For stock XMenu explain that numbered autoruns can take priority.
   Offer a focused next action when a boot file is broken.
3. **Give DS and DS Lite owners an installation-independent recovery guide.**
   Explain the difference between ordinary USB, Stage 2 and stock recovery,
   plus what to do when FAT cannot mount. If adding an explicit stock
   format-menu path, verify that it lands on Cancel without executing a
   format, including when A is held. Test only on disposable media.
4. **Keep destructive maintenance in nrioTool.** Keep raw NAND writes, bank
   provisioning, destructive formats, firmware replacement and save restore
   behind external backups and verification. Do not recreate undocumented
   stock key combinations that can start destructive operations. For a
   future on-cart addition, prioritize a reversible way to disable a bad
   override over a second formatting implementation.

## Evidence and limits

The [NDS Flashcart Index](https://nds.flashcarts.net/card/ncard) describes
the older XuluMenu recovery handoff. The old START + SELECT instructions
do not describe the confirmation guard in XuluDisk 0.4.1.

Compared the decoded embedded uDisk with nrioTool's stock 1.45 reference
(six-allocation CRC32 `3DBEF02E`). Their ARM7 sections and the first
`0xBA00` bytes of ARM9, including the startup and format dispatchers, match.
The complete ARM9 images differ. The comparison covers the shared code
and does not establish full equivalence.

The offline replay ran the stock key dispatcher with 1,024 input states and
eight combinations of format keys and initialization state. It stopped
before device operations. It also reproduced the manual stock handoff
after an unsuccessful USB journal check. This demonstrates a missing gate,
not an observed loss of data. Neither the physical format menu nor actual
formatting was tested.

Reproduce from the XuluMenu tree after building nrioTool and the split
images. The audit characterizes v0.4.1, including the known stock handoff
gap. Change that expectation when the gap is fixed.

```sh
make split XuluDiskTest.dsi
python3 tests/recovery-audit.py /path/to/nrioTool/data/nrio_bundle.bin
python3 tests/boot-routing.py --split
python3 tests/recovery-payloads.py arm9/xulu-bridge.elf XuluDisk.nds
python3 tests/bridge-preview.py
sh tests/bridge-checks.sh /path/to/stock/xmenu.dat
```

Relevant code is in arm9/source/bridge.cpp (bridgeBoot, recover, usbBoot
and fileBoot), bridge-checks.h (journal and identifyMenu), bridge-view.h
(menu and confirmation text), and nds_loader_arm9.c (payload handoff).
