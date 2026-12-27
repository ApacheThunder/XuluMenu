# Cartridge NAND saves

**Use N-Card Lab 20 with a persistent virtual cart.** Physical N-Cards lack a verified save path for these titles. Keep any existing save files backed up. Do not use a `.4MB` marker to try to enable NAND saving. The marker selects a 4 Mbit (512 KiB) banked save.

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

## Physical limitations

The stock N-Card has a 256 KiB SRAM window. XuluMenu's banked path uses two
256 KiB backing areas. The existing driver can read the N-Card's own NAND,
but retail NAND-save software expects the cartridge to implement a separate
command protocol during gameplay. It needs a selectable address window,
buffered writes, commit and discard behavior, status, and title-specific
initialization. A larger file alone cannot provide this behavior.
See [the melonDS NAND cartridge model](https://github.com/melonDS-emu/melonDS/blob/master/src/NDSCart/CartRetailNAND.cpp).

## Virtual cartridge

Lab 20 stores retail NAND pages in changes.ncs separately from SRAM and the card filesystem. Keep the entire cart folder together. Older builds may reject journals containing these pages. Back up the folder with the emulator closed before upgrading. Do not delete the journal to resolve an error.

The launcher checks the header and the active cartridge ID before handing off the game. The virtual profiles also include UORE (16 MiB), UORJ (16 MiB) and AXBJ (8 MiB). All six profiles passed synthetic protocol tests. UXBP retained a stage name after the tutorial and UORP retained setup across emulator restarts. Other profiles need full gameplay testing. The final 128 KiB are reserved for the virtual identity.

Run `python3 tools/nand_save_audit.py game.nds` for a header check. It cannot verify gameplay. See LAB20.md in the Windows kit for offline export and import.
