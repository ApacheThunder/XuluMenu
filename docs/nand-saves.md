# Cartridge NAND saves

**XuluMenu cannot currently persist these saves.** Keep any existing save files backed up. Do not use a `.4MB` marker to try to enable NAND saving. The marker selects a 4 Mbit (512 KiB) banked save.

## Storage requirements

| Game | Code | Save image | Relative to 512 KiB | Evidence |
| --- | --- | ---: | ---: | --- |
| Jam with the Band | UXBP | 8 MiB | 16× | Revision 0 header and reference data |
| WarioWare D.I.Y. | UORP | 16 MiB | 32× | Revision 0 header and reference data |
| Face Training | USKV | 64 MiB | 128× | Reference data only, DSi-exclusive |

Both locally checked NAND games have 128 MiB ROM files. Their save sizes differ.
For the two DS headers, the start block at offset 0x96 is 912 for UXBP and
848 for UORP. Using 128 KiB blocks and an exclusive end of 0x07A00000 gives
8 and 16 MiB respectively. The reference uses 512 KiB blocks for DSi-capable
titles. These are logical save-image sizes, not a complete physical NAND dump.
See [Pico Loader's save sizing and initialization](https://github.com/LNH-team/pico-loader/blob/master/arm7/source/loader/CardSaveArranger.cpp)
and the [melonDS title database](https://github.com/melonDS-emu/melonDS/blob/master/src/ROMList.cpp)
with its [size mapping](https://github.com/melonDS-emu/melonDS/blob/master/src/NDSCart/CartRetail.cpp).

## Why the current path falls short

The stock N-Card has a 256 KiB SRAM window. XuluMenu's banked path uses two
256 KiB backing areas. The existing driver can read the N-Card's own NAND,
but retail NAND-save software expects the cartridge to implement a separate
command protocol during gameplay. It needs a selectable address window,
buffered writes, commit and discard behavior, status, and title-specific
initialization. A larger file alone cannot provide this behavior.
See [the melonDS NAND cartridge model](https://github.com/melonDS-emu/melonDS/blob/master/src/NDSCart/CartRetailNAND.cpp).

The compiled XuluMenu selector returned 2 (ordinary EEPROM fallback) for
UXBP and UORP with the built-in defaults and with three captured databases.
An empty marker changed both results to 4. Neither route handles cartridge NAND.
This test measures routing only. It does not establish whether a game will boot.

## Offline check

Run `python3 tools/nand_save_audit.py game.nds` from the project root.
The tool reads 352 header bytes per file. It reports sizes only when a
known game code agrees with the region calculation. An unknown result
does not establish ordinary save compatibility. The regression script
`python3 tests/nand-save-audit.py` runs synthetic checks without ROMs.

## Before enabling writes

Require a dedicated save backend with bounded addressing and verified
initialization. Test interrupted commits, discard, reopening, existing
save preservation and cross-title isolation using disposable images first.
For planning, simultaneous live, staging and rollback copies would consume
24 MiB for UXBP, 48 MiB for UORP or 192 MiB for USKV before filesystem overhead.
USKV also needs a compatible DSi-exclusive launch path.
