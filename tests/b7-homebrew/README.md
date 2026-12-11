# Homebrew B7 compatibility test

Run `make` here after building XuluMenu, using the same legacy libnds. Copy
`b7-probe.nds` to the N-Card filesystem. Cold boot holding B, highlight
the probe and hold R while pressing A. The probe tries a B7 read of the
known sector at file offset `0x40000`. It reports a pass only if all 512
bytes match. The probe does not write NAND or SRAM.

R+A prepares a verified stock-format map for DS-mode homebrew and commits
any pending retail save without setting up a save for the homebrew. The
normal FAT loader still loads the executable, applies its DLDI patch and
passes argv. After the last FAT read, ARM7 activates the map and compares
B7 with a FAT sample before transferring control. A red loader screen
means activation or this comparison failed and the program did not run.

Ordinary A and filesystem boot overrides are unchanged. This is a hardware
test path. Validate it with the probe before using a firmware updater.

The ARM7 activation replay requires Unicorn and takes the built loader's
ELF and flat binary:

    python3 tests/b7-homebrew/loader.py bootloader/load.elf data/load.bin
