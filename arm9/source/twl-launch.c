#include "twl-launch.h"
#include "twl-modcrypt.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <fat.h>
#include <limits.h>
#include <nds.h>
#include <unistd.h>

#include "../nrio-driver/dldi/iointerface.h"
#include "../../common/twl-launch-ipc.h"
#include "../../common/twl-native-boot.h"
#include "native/launch.h"
#include "native/save-type.h"
#include "nds_loader_arm9.h"

static bool save_writes_enabled;

static bool write_twl_save_sectors(sec_t sector, sec_t count, const void *buffer)
{
    return save_writes_enabled && DLDI_WriteSectors(sector, count, buffer);
}

bool xulu_mount_twl_cart(void)
{
    // Use the linked driver. Keep one mount for both browsing and saves
    // so the save path sees the same cart initialization as in DS mode.
    static const DISC_INTERFACE cart = {
        .ioType = 'N' | ('R' << 8) | ('I' << 16) | ('O' << 24),
        .features = FEATURE_MEDIUM_CANREAD | FEATURE_MEDIUM_CANWRITE | FEATURE_SLOT_NDS,
        .startup = DLDI_Startup,
        .isInserted = DLDI_IsInserted,
        .readSectors = DLDI_ReadSectors,
        .writeSectors = write_twl_save_sectors,
        .clearStatus = DLDI_ClearStatus,
        .shutdown = DLDI_Shutdown,
    };
    (void)xulu_stock_browser_init();
    sysSetCardOwner(BUS_OWNER_ARM9);
    return fatMountSimple("fat", &cart) && chdir("fat:/") == 0;
}

static bool prepare_twl_save(const char *path, unsigned save_type)
{
    char cwd[PATH_MAX];
    if (!getcwd(cwd, sizeof(cwd))) {
        puts("Could not resolve N-Card folder.");
        return false;
    }
    // The browser returns a filename relative to the selected folder.
    // The stock save journal needs a path rooted on the N-Card.
    char absolute[PATH_MAX];
    const size_t length = strlen(cwd);
    const char *separator = length && cwd[length - 1] == '/' ? "" : "/";
    const int written = snprintf(absolute, sizeof(absolute), "%s%s%s", cwd, separator, path);
    if (written < 0 || (size_t)written >= sizeof(absolute)) {
        puts("Game save path is too long.");
        return false;
    }
    save_writes_enabled = true;
    const bool saved = xulu_prepare_retail_save(absolute, save_type);
    save_writes_enabled = false;
    return saved;
}

static uint32_t read_le32(const uint8_t *field)
{
    return field[0] | (uint32_t)field[1] << 8 |
           (uint32_t)field[2] << 16 | (uint32_t)field[3] << 24;
}

static bool read_twl_arm7(struct xulu_twl_layout_mailbox *snapshot)
{
    // Publish a fresh request in one aligned cache line. ARM7 writes
    // the status word after the data. Invalidate ARM9's cached copy
    // before checking the reply, including the very first poll.
    volatile struct xulu_twl_layout_mailbox *mailbox = XULU_TWL_LAYOUT;
    mailbox->ready = 0;
    mailbox->request = XULU_TWL_LAYOUT_REQUEST;
    DC_FlushRange((const void *)mailbox, sizeof(*mailbox));
    bool replied = false;
    for (unsigned frame = 0; frame < 60; ++frame) {
        swiWaitForVBlank();
        DC_InvalidateRange((const void *)mailbox, sizeof(*mailbox));
        if (mailbox->ready == XULU_TWL_LAYOUT_READY) {
            replied = true;
            break;
        }
    }

    if (replied) {
        for (unsigned i = 0; i < 3; ++i) snapshot->mbk[i] = mailbox->mbk[i];
        snapshot->scfg_ext = mailbox->scfg_ext;
        snapshot->dsi_mode = mailbox->dsi_mode;
    }
    mailbox->request = 0;
    DC_FlushRange((const void *)mailbox, sizeof(*mailbox));
    return replied;
}

static bool read_twl_stage(const char *path, struct xulu_twl_staging *stage, bool enhanced)
{
    FILE *rom = fopen(path, "rb");
    if (!rom) return false;
    stage->magic = 0;
    bool ok = !fseek(rom, 0, SEEK_END);
    const long size = ok ? ftell(rom) : -1;
    ok = size >= 0x1000 && (uint64_t)size <= UINT32_MAX &&
         !fseek(rom, 0, SEEK_SET) && fread(stage->header, 1, sizeof(stage->header), rom) == sizeof(stage->header);
    stage->size = ok ? (uint32_t)size : 0;

    struct xulu_twl_segment images[4];
    struct xulu_twl_modcrypt crypto;
    ok = ok && xulu_twl_layout(stage, images, enhanced) &&
         (!enhanced || xulu_twl_modcrypt_init(&crypto, stage->header, stage->size));
    if (ok) {
        stage->sample_offset = enhanced ? images[2].offset & ~511u : 0x8000;
        ok = stage->sample_offset >= 0x8000 &&
             stage->sample_offset <= stage->size - sizeof(stage->raw_sample) &&
             !fseek(rom, stage->sample_offset, SEEK_SET) &&
             fread(stage->raw_sample, 1, sizeof(stage->raw_sample), rom) == sizeof(stage->raw_sample);
    }
    const unsigned count = enhanced ? 4 : 2;
    for (unsigned i = 0; ok && i < count; ++i) {
        const struct xulu_twl_segment *image = &images[i];
        uint8_t *target = (uint8_t *)image->staging;
        ok = !fseek(rom, image->offset, SEEK_SET) &&
             fread(target, 1, image->length, rom) == image->length;
        if (ok) {
            if (enhanced) xulu_twl_modcrypt_apply(&crypto, image->offset, target, image->length);
            stage->hashes[i] = xulu_twl_checksum(target, image->length);
            DC_FlushRange(target, image->length);
        }
    }
    if (fclose(rom)) ok = false;
    return ok;
}

void xulu_launch_twl(const char *path, bool enhanced)
{
    struct xulu_twl_layout_mailbox arm7;
    if (!read_twl_arm7(&arm7) || !arm7.dsi_mode || !(arm7.scfg_ext & BIT(15))) {
        puts("ARM7 DSi RAM is unavailable.");
        return;
    }
    struct xulu_twl_staging *stage = (struct xulu_twl_staging *)XULU_TWL_STAGE_BASE;
    if (!read_twl_stage(path, stage, enhanced)) {
        puts("Could not stage game.");
        return;
    }
    const uint8_t *header = stage->header;
    if (enhanced) {
        const u32 arm9[] = {REG_MBK6, REG_MBK7, REG_MBK8};
        for (unsigned i = 0; i < 3; ++i) {
            if (arm9[i] != read_le32(header + 0x194 + 4 * i) ||
                arm7.mbk[i] != read_le32(header + 0x1a0 + 4 * i)) {
                puts("Game needs other DSi memory banks.");
                return;
            }
        }
        const volatile u32 *bank = (const volatile u32 *)REG_MBK1;
        for (unsigned i = 0; i < 5; ++i) {
            if (bank[i] != read_le32(header + 0x180 + 4 * i)) {
                puts("Shared DSi memory differs.");
                return;
            }
        }
    }

    const unsigned save_type = xulu_save_type(header + 0x0c);
    if (!prepare_twl_save(path, save_type)) {
        puts("Could not prepare game save.");
        return;
    }

    uint32_t slot;
    if (!xulu_select_twl_rom_map(path, stage->size, save_type, enhanced, &slot)) {
        puts("Could not prepare game map.");
        return;
    }
    stage->magic = XULU_TWL_NATIVE_MAGIC;
    DC_FlushRange(stage, sizeof(*stage));
    runNativeTwlRetail(slot, stage->size, xulu_twl_checksum(header, 0x160), enhanced);
}
