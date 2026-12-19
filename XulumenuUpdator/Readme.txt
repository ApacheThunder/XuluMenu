Build Update File in nrioTool reads nrioFiles/update.bin and creates
nrioFiles/update_converted.bin. It pads the raw image to a multiple of
0x20000 bytes and appends three ECC bytes per 512-byte sector. Each packed
allocation occupies 0x20300 bytes. Do not edit ECC or the final byte by hand.

ARM9 file offset 0x794 is the write verification retry limit. It is 7 in
arm9.bin and 8 in arm9_bootleg.bin and arm9_dummymkr.bin. Do not change it
to match the payload size. The loop at 0x744 resets the attempt count for
each address. The success path at 0x864 consumes one 0x20000-byte allocation.
After exhausted retries the physical address advances without consuming data.
The bootleg variant starts at 0x40000. The others start at 0x80000. These
are different layouts. A successful offline decode does not establish that
a firmware image can be installed on a particular card.

nrioTool's generator caps the packed file at 2 MiB (15 whole allocations).
The custom uDisk installer takes a raw compact .nds of up to 8 allocations.
The nrioTool bundle builder caps the DS XuluMenu image at 6 allocations.
Use the raw .nds for those installers and the converted payload for NitroFS.

As for NitroFS data structure, file name for update can be anything as long as it has an extension (like NDS or BIN for example).
Though filenames of excessive length may bug out UI. A file with no extension is reserved for UI to use as a "version" string.

Only two files should be packed in NitroFS.
It should contain only update binary and an empty file with filename intended to be displayed in UI as the version number/string.

Do not give this file an extension or add any data.

The included cmd file is setup to allow packing of bin files/NitroFS back into the original SRL (rom file) container for the uDisk updator.
This cmd file relies on twlTool. Ensure it's in your PATH or it will not operate as intended.
