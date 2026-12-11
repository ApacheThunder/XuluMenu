# Uses the same legacy libnds and ARM7 binary as XuluMenu.
LIBNDS ?= $(DEVKITPRO)/libnds
ARM7_ELF ?= ../../arm7/xulumenu.elf
PYTHON ?= python3
CC := $(DEVKITARM)/bin/arm-none-eabi-gcc
ARCH := -march=armv5te -mtune=arm946e-s -mthumb

all: b7-probe.nds

b7-probe.elf: probe.c
	$(CC) $(ARCH) -DARM9 -O2 -Wall -I$(LIBNDS)/include -L$(LIBNDS)/lib -specs=ds_arm9.specs $< -lnds9 -o $@

b7-probe.nds: b7-probe.elf $(ARM7_ELF) add-sample.py
	ndstool -c $@ -9 $< -7 $(ARM7_ELF) -h 0x200
	$(PYTHON) add-sample.py $@

clean:
	rm -f b7-probe.elf b7-probe.nds

.DELETE_ON_ERROR:
.PHONY: all clean
