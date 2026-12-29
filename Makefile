#---------------------------------------------------------------------------------
.SUFFIXES:
#---------------------------------------------------------------------------------
ifeq ($(strip $(DEVKITARM)),)
$(error "Please set DEVKITARM in your environment. export DEVKITARM=<path to>devkitARM")
endif

export TARGET := xulumenu
export TOPDIR := $(CURDIR)
PYTHON ?= python3
RECOVERY_BIN := $(addprefix data/recovery_,$(addsuffix .bin,udisk stage2 nriousb))

include $(DEVKITARM)/ds_rules
-include .xulu-local.mk

.DEFAULT_GOAL := all
.PHONY: all data bootloader udiskloader clean dsi

#---------------------------------------------------------------------------------
# main targets
#---------------------------------------------------------------------------------
all: xmenu.dat xulumenu.dsi XuluDisk.nds

#---------------------------------------------------------------------------------
checkarm7:
	$(MAKE) -C arm7

#---------------------------------------------------------------------------------
checkarm9: arm9/xulumenu-twl.elf

#---------------------------------------------------------------------------------
# The DSi build uses a standard ARM9 entry and includes both TWL segments.
dsi: xulumenu.dsi

xulumenu.dsi: arm7/xulumenu-twl.elf arm9/xulumenu-twl.elf nrio.dldi data/xulumenu-banner.bin Makefile
	@ndstool -c $@ -7 arm7/xulumenu-twl.elf -9 arm9/xulumenu-twl.elf \
		-t data/xulumenu-banner.bin -g XUTW 01 XULUMENU \
		-u 00030004 -z 80040000 -a 00000138 -p 0001
	@dlditool nrio.dldi $@

# Keep the IRAI read-only experiment out of the menu and installer builds.
arm9/irai-preview.elf: bootloader
	$(MAKE) -C arm9 TARGET=irai-preview BUILD=build-irai TWL_BUILD=1 ROLE=MENU

XuluRead.dsi: arm7/xulumenu-twl.elf arm9/irai-preview.elf nrio.dldi data/xulumenu-banner.bin Makefile
	@ndstool -c $@ -7 arm7/xulumenu-twl.elf -9 arm9/irai-preview.elf \
		-t data/xulumenu-banner.bin -g XUTW 01 XULUREAD \
		-u 00030004 -z 80040000 -a 00000138 -p 0001
	@dlditool nrio.dldi $@
arm9/irai-write.elf: bootloader
	$(MAKE) -C arm9 TARGET=irai-write BUILD=build-irai-write TWL_BUILD=1 ROLE=MENU

XuluWrite.dsi: arm7/xulumenu-twl.elf arm9/irai-write.elf nrio.dldi data/xulumenu-banner.bin Makefile
	@ndstool -c $@ -7 arm7/xulumenu-twl.elf -9 arm9/irai-write.elf \
		-t data/xulumenu-banner.bin -g XUTW 01 XULUWRITE \
		-u 00030004 -z 80040000 -a 00000138 -p 0001
	@dlditool nrio.dldi $@

data:
	@mkdir -p data

data/xulumenu-banner.bin: arm9/source/xulumenu-icon.inc tools/build-banner.py | data
	$(PYTHON) tools/build-banner.py XuluMenu "$<" "$@"

# USB is the same raw, integrated NDS image embedded in nrioTool.
data/recovery_nriousb.bin: arm9/binaries/nriousb.srl tools/pack-recovery.py | data
	$(PYTHON) tools/pack-recovery.py --raw "$<" "$@"

data/recovery_%.bin: arm9/binaries/%.srl tools/pack-recovery.py | data
	$(PYTHON) tools/pack-recovery.py "$<" "$@"

bootloader: data
	$(MAKE) -C bootloader LOADBIN=$(TOPDIR)/data/load.bin

udiskloader: data
	$(MAKE) -C udiskloader LOADBIN=$(TOPDIR)/data/udiskloader.bin

#---------------------------------------------------------------------------------
arm7/$(TARGET).elf: arm7/Makefile $(wildcard arm7/source/* arm7/include/* common/*.h)
	$(MAKE) -C arm7

arm7/xulumenu-twl.elf: arm7/Makefile $(wildcard arm7/source/* arm7/include/* arm9/source/slot1/* common/*.h)
	$(MAKE) -C arm7 TARGET=xulumenu-twl BUILD=build-twl TWL_BUILD=1

#---------------------------------------------------------------------------------
# Both launchers use the same browser. Only XuluDisk embeds recovery.
.PHONY: apfix
apfix: | data
	$(PYTHON) tools/build-apfix.py

arm9/xulumenu-twl.elf: bootloader data/dual.bin apfix
	$(MAKE) -C arm9 TARGET=xulumenu-twl BUILD=build-menu TWL_BUILD=1 ROLE=MENU

.PHONY: split
split: all

xmenu.dat: arm9/xulumenu-twl.elf arm7/xulumenu-twl.elf nrio.dldi data/xulumenu-banner.bin Makefile
	@ndstool -c $@ -7 arm7/xulumenu-twl.elf -9 arm9/xulumenu-twl.elf \
		-t data/xulumenu-banner.bin -g XUFM 01 XULUMENU \
		-u 00030000 -z 80040000 -a 00000138 -p 0001
	@dlditool nrio.dldi $@

data/xuludisk-banner.bin: arm9/source/xuludisk-icon.inc tools/build-banner.py | data
	$(PYTHON) tools/build-banner.py XuluDisk "$<" "$@"

XuluDisk.nds: arm9/xulu-bridge.elf arm7/xulumenu.elf nrio.dldi data/xuludisk-banner.bin Makefile tools/firmware/stamp.py
	@ndstool -c $@ -7 arm7/xulumenu.elf -9 arm9/xulu-bridge.elf -h 0x200 -t data/xuludisk-banner.bin
	@dlditool nrio.dldi $@
	@$(PYTHON) tools/firmware/stamp.py $@

arm9/xulu-bridge.elf: bootloader udiskloader $(RECOVERY_BIN)
	$(PYTHON) tools/pack-recovery.py --raw data/load.bin data/bridge_loader.bin
	$(MAKE) -C arm9 TARGET=xulu-bridge BUILD=build-bridge ROLE=BRIDGE

# Read-only SD preview. It uses the DSi Slot-1 driver instead of firmware startup.
XuluDiskTest.dsi: arm7/xulumenu-twl.elf data/xuludisk-banner.bin bootloader udiskloader $(RECOVERY_BIN)
	$(PYTHON) tools/pack-recovery.py --raw data/load.bin data/bridge_loader.bin
	$(MAKE) -C arm9 TARGET=disk-preview BUILD=build-preview ROLE=BRIDGE TWL_BUILD=1 BANK_CHECK=1
	@ndstool -c $@ -7 arm7/xulumenu-twl.elf -9 arm9/disk-preview.elf \
		-t data/xuludisk-banner.bin -g XUTW 01 XULUTEST \
		-u 00030004 -z 80040000 -a 00000138 -p 0001

clean:
	@rm -rf bootloader/build-ar data/arload.bin data/arengine.bin data/arengine.elf
	$(MAKE) -C arm9 TARGET=disk-preview BUILD=build-preview clean
	rm -f XuluDiskTest.dsi
	$(MAKE) -C arm9 TARGET=irai-write BUILD=build-irai-write clean
	$(MAKE) -C arm9 TARGET=irai-preview BUILD=build-irai clean
	rm -f xmenu.dat XuluDisk.nds udisk-bridge.nds
	$(MAKE) -C arm9 TARGET=xulu-menu BUILD=build-menu clean
	$(MAKE) -C arm9 TARGET=xulu-bridge BUILD=build-bridge clean
	$(MAKE) -C arm9 clean
	$(MAKE) -C arm9 TARGET=xulumenu-twl BUILD=build-twl TWL_BUILD=1 clean
	$(MAKE) -C arm7 clean
	$(MAKE) -C arm7 TARGET=xulumenu-twl BUILD=build-twl TWL_BUILD=1 clean
	$(MAKE) -C bootloader clean
	$(MAKE) -C udiskloader clean
	rm -rf data
	rm -f $(TARGET).nds xulumenu.dsi XuluRead.dsi XuluWrite.dsi

include cheats/build.mk
data/dual.bin: dual/engine.s dual/runtime.c dual/link.ld | data
	$(DEVKITARM)/bin/arm-none-eabi-gcc -mcpu=arm946e-s -marm -Os -ffreestanding -nostdlib -Wl,-T,dual/link.ld dual/engine.s dual/runtime.c -o data/dual.elf
	$(DEVKITARM)/bin/arm-none-eabi-nm data/dual.elf | grep '^023fa06c .* target$$'
	$(DEVKITARM)/bin/arm-none-eabi-objcopy -O binary data/dual.elf $@

.PHONY: map-timing
map-timing: bootloader data/dual.bin arm7/xulumenu-twl.elf data/xulumenu-banner.bin
	$(MAKE) -C arm9 TARGET=map-timing BUILD=build-timing TWL_BUILD=1 ROLE=MENU
	@ndstool -c MapTiming.dsi -7 arm7/xulumenu-twl.elf -9 arm9/map-timing.elf -t data/xulumenu-banner.bin -g XUPR 01 MAPTIMING -u 00030004 -z 80040000 -a 00000138 -p 0001

# Keep the historical release separate from development builds of the bridge.
.PHONY: release-firmware _historical-firmware
release-firmware:
	$(MAKE) --no-print-directory _historical-firmware

# Recursive invocation picks up the local SDK overrides used by ARM7 and ARM9.
_historical-firmware:
	$(PYTHON) tools/firmware/rebuild.py data/release/XuluDisk.nds --make "$(MAKE_COMMAND)" --libnds "$(LIBNDS)" --portlibs "$(PORTLIBS)"
