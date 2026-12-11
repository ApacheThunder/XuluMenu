# Linked NRIO driver

This snapshot of the portable C NRIO driver was adapted from
[DLDI REA Decomp at `a72ea45`](https://github.com/nextcode4u/DLDI-REA-Decomp/tree/a72ea45/n-card/blocksds/source)
for nrioTool and reused here. It has no external checkout dependency. The
standalone DLDI header and division shim are omitted because this code is
linked directly into ARM9 and devkitARM supplies the runtime.

The file browser still uses its regular DLDI. The native map preview starts
this separate driver instance on ARM9, reads FAT sectors, and asks the FTL
for their physical NAND addresses. It does not call the linked write
callback or activate a ROM map. The driver state is zero-initialized DTCM
storage. The linker checks the remaining stack margin.
