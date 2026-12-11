#---------------------------------------------------------------------------------
.SUFFIXES:
#---------------------------------------------------------------------------------
ifeq ($(strip $(DEVKITARM)),)
$(error "Please set DEVKITARM in your environment. export DEVKITARM=<path to>devkitARM")
endif

export TARGET := xulumenu
export TOPDIR := $(CURDIR)
PYTHON ?= python3
COMPACT ?= 0
ifeq ($(COMPACT),1)
UDISK_PACK := --external
COMPANION := nrio-udisk.nds
endif
.DELETE_ON_ERROR:
RECOVERY_BIN := $(addprefix data/recovery_,$(addsuffix .bin,udisk stage2 nriousb))

include $(DEVKITARM)/ds_rules

.PHONY: data bootloader udiskloader clean FORCE

#---------------------------------------------------------------------------------
# main targets
#---------------------------------------------------------------------------------
all: $(TARGET).nds $(COMPANION)

#---------------------------------------------------------------------------------
checkarm7:
	$(MAKE) -C arm7

#---------------------------------------------------------------------------------
checkarm9:
	$(MAKE) -C arm9

#---------------------------------------------------------------------------------
$(TARGET).nds : arm7/$(TARGET).elf arm9/$(TARGET).elf nrio.dldi
	@ndstool	-c $@ -7 arm7/$(TARGET).elf -9 arm9/$(TARGET).elf \
	-h 0x200 -t nrio-banner.bin
	@dlditool nrio.dldi $@
ifeq ($(COMPACT),1)
	@test "$$(wc -c < "$@")" -le 524288 || { echo "Compact firmware exceeds four uDisk allocations." >&2; exit 1; }
endif

data:
	@mkdir -p data

# Track the profile so switching it never reuses the other packed uDisk.
data/.udisk-profile: FORCE | data
	@printf '%s\n' '$(COMPACT)' > "$@.tmp"
	@cmp -s "$@.tmp" "$@" || mv "$@.tmp" "$@"
	@rm -f "$@.tmp"

data/recovery_udisk.bin: arm9/binaries/udisk.srl tools/pack-recovery.py data/.udisk-profile | data
	$(PYTHON) tools/pack-recovery.py $(UDISK_PACK) "$<" "$@"

nrio-udisk.nds: arm9/binaries/udisk.srl tools/pack-recovery.py
	$(PYTHON) tools/pack-recovery.py --raw "$<" "$@"

data/recovery_%.bin: arm9/binaries/%.srl tools/pack-recovery.py | data
	$(PYTHON) tools/pack-recovery.py "$<" "$@"

bootloader: data
	$(MAKE) -C bootloader LOADBIN=$(TOPDIR)/data/load.bin

udiskloader: data
	$(MAKE) -C udiskloader LOADBIN=$(TOPDIR)/data/udiskloader.bin

#---------------------------------------------------------------------------------
arm7/$(TARGET).elf:
	$(MAKE) -C arm7

#---------------------------------------------------------------------------------
arm9/$(TARGET).elf: bootloader udiskloader $(RECOVERY_BIN)
	$(MAKE) -C arm9

#---------------------------------------------------------------------------------
clean:
	$(MAKE) -C arm9 clean
	$(MAKE) -C arm7 clean
	$(MAKE) -C bootloader clean
	$(MAKE) -C udiskloader clean
	rm -rf data
	rm -f $(TARGET).nds nrio-udisk.nds
