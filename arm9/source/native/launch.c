#include "launch.h"
#include "rom-map.h"
#include "retail-map.h"
#include "retail-slot.h"
#include "save-transport.h"
#include "save-stripe.h"
#include "save-files.h"
#include "../nds_loader_arm9.h"
#include "save-type.h"
#include "../../../common/native-retail-profile.h"

#include <nds.h>
#include <nds/arm9/dldi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "../../nrio-driver/dldi/iointerface.h"
#include "../../nrio-driver/ftl/mapping.h"
#include "../../nrio-driver/ftl/state.h"
#include "../../nrio-driver/card/bus.h"
#include "../../nrio-driver/nand/page.h"

static bool read_sector(void *context, uint32_t lba, uint8_t out[512])
{
    const DISC_INTERFACE *disk = context;
    return disk->readSectors(lba, 1, out);
}

static bool physical_sector(void *ignored, uint32_t lba, uint32_t *address)
{
    (void)ignored;
    return nrio_lookup_mapped_sector(lba, address);
}

static bool read_slot_page(void *context, uint32_t address, uint32_t *data, uint32_t *spare)
{
    (void)context;
    nrio_set_nand_address(address);
    nrio_read_nand_spare(spare);
    for (unsigned i = 0; i < 4 && !nrio_bus_fault; ++i)
        nrio_read_nand_sector(data + i * 128, i);
    return !nrio_bus_fault;
}

static bool write_slot_page(void *context, uint32_t address, const uint32_t *data)
{
    (void)context;
    uint32_t spare[16];
    memset(spare, 0xff, sizeof(spare));
    nrio_set_nand_address(address);
    for (unsigned i = 0; i < 4 && !nrio_bus_fault; ++i)
        nrio_write_nand_sector_raw((const uint8_t *)(data + i * 128), i);
    nrio_finish_nand_write(spare);
    return !nrio_bus_fault;
}

static bool erase_slot_block(void *context, uint32_t block)
{
    (void)context;
    nrio_set_nand_address(block);
    nrio_erase_nand_block();
    return !nrio_bus_fault;
}

static void show_map_failure(enum xulu_slot_result result, uint32_t slot)
{
    const char *reason;
    switch (result) {
        case XULU_SLOT_BAD_BLOCK: reason = "Bad-block mark"; break;
        case XULU_SLOT_INVALID: reason = "Invalid bounds"; break;
        case XULU_SLOT_SCAN_READ: reason = "Read failed"; break;
        case XULU_SLOT_ERASE_COMMAND: reason = "Erase failed"; break;
        case XULU_SLOT_ERASE_READ: reason = "Erase read failed"; break;
        case XULU_SLOT_ERASE_NOT_BLANK: reason = "Erase not blank"; break;
        case XULU_SLOT_PROGRAM: reason = "Program failed"; break;
        case XULU_SLOT_VERIFY_READ: reason = "Verify read failed"; break;
        case XULU_SLOT_VERIFY_MISMATCH: reason = "Verify mismatch"; break;
        default: return;
    }
    printf("%08lX %s\n", (unsigned long)slot, reason);
}

static uint32_t publish_game_map(const uint32_t *map, uint32_t entries)
{
    // The stock launch window is separate from the live FTL and FAT data.
    const uint32_t erase_bytes = nrio_pages_per_block * XULU_MAP_PAGE_BYTES;
    if (nrio_nand_data_base < XULU_RETAIL_END_SLOTS ||
        nrio_block_table_address < XULU_RETAIL_END_SLOTS) {
        puts("Retail window overlaps FTL.");
        return 0;
    }
    const struct xulu_slot_io io = {NULL, read_slot_page, write_slot_page, erase_slot_block};
    for (uint32_t slot = XULU_RETAIL_FIRST_SLOT; slot < XULU_RETAIL_END_SLOTS;
         slot += XULU_RETAIL_SLOT_STEP) {
        enum xulu_slot_result result = xulu_publish_stock_slot(&io, slot, erase_bytes,
            nrio_nand_data_base, nrio_nand_end, map, entries);
        if (result == XULU_SLOT_OK) return slot;
        show_map_failure(result, slot);
        if (result == XULU_SLOT_INVALID || nrio_bus_fault) break;
    }
    return 0;
}
static bool retail_transfer(uint8_t opcode, uint32_t arg, uint32_t flags,
                            uint32_t *data, unsigned words)
{
    if (!nrio_wait_card_idle()) return false;
    REG_AUXSPICNTH = CARD_SPICNTH_ENABLE | CARD_SPICNTH_IRQ;
    REG_CARD_COMMAND[0] = opcode;
    for (unsigned i = 0; i < 4; ++i) REG_CARD_COMMAND[i + 1] = arg >> (24 - i * 8);
    for (unsigned i = 5; i < 8; ++i) REG_CARD_COMMAND[i] = 0;
    REG_ROMCTRL = flags;
    for (unsigned i = 0; i < words; ++i) {
        if (!nrio_wait_card_data()) return false;
        data[i] = REG_CARD_DATA_RD;
    }
    return nrio_wait_card_idle();
}

bool xulu_stock_browser_init(void)
{
    // Stock uDisk ARM9 sends these before filesystem/menu work. This is
    // separate from the EEPROM pair that precedes the SRAM transactions.
    const bool was_arm7 = (REG_EXMEMCNT & ARM7_OWNS_CARD) != 0;
    sysSetCardOwner(BUS_OWNER_ARM9);
    uint32_t reply;
    const bool ok = retail_transfer(0x86, 0, 0xaf000000, &reply, 1) &&
                    retail_transfer(0xc1, 0x0fb40000, 0xaf000000, &reply, 1) &&
                    retail_transfer(0xc1, 0x10cf0000, 0xaf000000, &reply, 1);
    sysSetCardOwner(was_arm7 ? BUS_OWNER_ARM7 : BUS_OWNER_ARM9);
    return ok;
}

struct save_bus_trace {
    u32 window_reply, first_write_reply, first_read_word;
    bool saw_window, saw_write, saw_read;
};

static bool save_transfer(void *context, enum xulu_sram_operation op, const uint8_t frame[8],
                          uint32_t timing, uint32_t *data, unsigned words)
{
    struct save_bus_trace *trace = context;
    if (!nrio_wait_card_idle()) return false;
    // Stock opens the SRAM window with C1, then keeps AUXSPI enabled
    // across the data commands, including the paired 87/7E upload.
    if (frame[0] == 0xc1)
        REG_AUXSPICNTH = CARD_SPICNTH_ENABLE | CARD_SPICNTH_IRQ;
    for (unsigned i = 0; i < 8; ++i) REG_CARD_COMMAND[i] = frame[i];
    REG_ROMCTRL = timing;
    for (unsigned i = 0; i < words; ++i) {
        if (!nrio_wait_card_data()) return false;
        if (op == XULU_SRAM_WRITE) REG_CARD_DATA_RD = data[i];
        else data[i] = REG_CARD_DATA_RD;
    }
    if (!nrio_wait_card_idle()) return false;
    if (trace && frame[0] == 0xc1 && frame[1] == 0x0d &&
        frame[2] == 0 && !trace->saw_window) {
        trace->window_reply = data[0];
        trace->saw_window = true;
    } else if (trace && frame[0] == 0x87 && !trace->saw_write) {
        trace->first_write_reply = data[0];
        trace->saw_write = true;
    } else if (trace && op == XULU_SRAM_READ && !trace->saw_read) {
        trace->first_read_word = data[0];
        trace->saw_read = true;
    }
    return true;
}

static bool save_write_stripe(void *context, const u8 first[8], const u8 rest[8],
                              const u32 fifo[128])
{
    struct save_bus_trace *trace = context;
    u32 reply;
    if (!xulu_card_write_sram_stripe(first, rest, fifo, &reply)) return false;
    if (trace && !trace->saw_write) {
        trace->first_write_reply = reply;
        trace->saw_write = true;
    }
    return true;
}

static bool game_header_hash(const char *path, uint32_t *hash, unsigned *save_type)
{
    uint8_t header[0x160];
    FILE *file = fopen(path, "rb");
    bool ok = file && fread(header, 1, sizeof(header), file) == sizeof(header);
    if (file) fclose(file);
    if (!ok || (header[0x12] != 0 && header[0x12] != 2)) {
        puts("Use a DS or DSi-enhanced ROM.\nDSi-exclusive games need DSi.");
        return false;
    }
    if (isDSiMode()) {
        puts("Boot the cart in DS mode.");
        return false;
    }
    *save_type = xulu_save_type(header + 0x0c);
    *hash = UINT32_C(2166136261);
    for (unsigned i = 0; i < sizeof(header); ++i)
        *hash = (*hash ^ header[i]) * UINT32_C(16777619);
    return true;
}

static bool map_file_stat(const char *path, struct stat *st)
{
    return !stat(path, st) && S_ISREG(st->st_mode) && st->st_ino &&
           st->st_size >= 512 && (uint64_t)st->st_size <= (uint64_t)XULU_MAP_MAX * NRIO_LAUNCH_CHUNK;
}

static uint32_t prepare_b7_map(const char *path, const struct stat *st, bool show_progress)
{
    uint32_t *map = malloc(XULU_MAP_MAX * sizeof(*map));
    if (!map) {
        puts("Not enough memory.");
        return 0;
    }
    uint32_t stock_slot = 0;
    const uint32_t bytes = st->st_size;
    if (show_progress) puts("Reading FAT and physical map...");
    const bool wasArm7 = (REG_EXMEMCNT & ARM7_OWNS_CARD) != 0;
    const DISC_INTERFACE *disk = dldiGetInternal();
    struct xulu_native_map result = {0};
    enum nrio_launch_chain_result status = disk && disk->readSectors
        ? xulu_collect_rom_lbas(read_sector, (void *)disk, st->st_ino, bytes,
                                map, XULU_MAP_MAX, &result)
        : NRIO_LAUNCH_CHAIN_IO;
    if (status == NRIO_LAUNCH_CHAIN_OK) {
        uint32_t lba = map[0];
        uint32_t header[128], sector[128];
        FILE *file = fopen(path, "rb");
        bool ok = file && fread(header, 1, sizeof(header), file) == sizeof(header);
        if (file) fclose(file);
        if (!ok || !disk->readSectors(lba, 1, sector) || memcmp(header, sector, sizeof(header))) {
            puts("FAT start differs from file.");
            goto done;
        }
        sysSetCardOwner(BUS_OWNER_ARM9);
        if (!DLDI_Startup()) {
            puts("Could not start NRIO mapping.");
            goto done;
        }
        if (!DLDI_ReadSectors(lba, 1, sector) || memcmp(header, sector, sizeof(header))) {
            DLDI_Shutdown();
            puts("NRIO read differs from file.");
            goto done;
        }
        status = xulu_resolve_rom_map(physical_sector, NULL, map, &result);
        if (status == NRIO_LAUNCH_CHAIN_OK) {
            nrio_use_stock_map_transfers(true);
            if (show_progress) {
                consoleClear();
                puts("Preparing B7 map...");
            }
            stock_slot = publish_game_map(map, result.entries);
            if (!stock_slot) puts("No usable B7 map slot.");
            nrio_use_stock_map_transfers(false);
        }
        DLDI_Shutdown();
    }
    if (stock_slot) goto done;
    switch (status) {
        case NRIO_LAUNCH_CHAIN_OK:
            printf("Native ROM map OK\n%lu entries\nFirst %08lX  Last %08lX\nFNV-1a %08lX\n",
                   (unsigned long)result.entries, (unsigned long)result.first_address,
                   (unsigned long)result.last_address, (unsigned long)result.digest);
            break;
        case NRIO_LAUNCH_CHAIN_LAYOUT:
            puts("Unsupported FAT layout.");
            break;
        case NRIO_LAUNCH_CHAIN_IO:
            puts("Could not read FAT sectors.");
            break;
        default:
            if (result.failure == XULU_MAP_NO_FAILURE) {
                const struct nrio_launch_chain *c = &result.chain;
                puts(c->issue == NRIO_CHAIN_SHORT ? "FAT chain ended early." :
                     c->issue == NRIO_CHAIN_BAD_LINK ? "Invalid FAT cluster link." :
                     c->issue == NRIO_CHAIN_LIMIT ? "FAT chain exceeds map limit." :
                     "Invalid FAT chain.");
                printf("FAT%u  %lu sectors/cluster\n"
                       "Clusters read %lu/%lu\n"
                       "Start %08lX  Last %08lX\n"
                       "Next %08lX  FAT LBA %08lX\n",
                       c->fat_bits, (unsigned long)c->cluster_sectors,
                       (unsigned long)c->visited, (unsigned long)c->needed,
                       (unsigned long)st->st_ino, (unsigned long)c->last_cluster,
                       (unsigned long)c->next_cluster, (unsigned long)c->fat_sector);
                break;
            }
            puts(result.failure == XULU_MAP_UNMAPPED ? "Sector has no NAND address." :
                 result.failure == XULU_MAP_UNALIGNED ? "NAND not 16 KiB aligned." :
                 "ROM chunk splits across NAND.");
            printf("Entry %lu  LBA %08lX\n",
                   (unsigned long)result.failed_entry, (unsigned long)result.failed_lba);
            if (result.failure != XULU_MAP_UNMAPPED)
                printf("NAND address %08lX\n", (unsigned long)result.failed_address);
            break;
    }
done:
    free(map);
    sysSetCardOwner(wasArm7 ? BUS_OWNER_ARM7 : BUS_OWNER_ARM9);
    return stock_slot;
}

static void launch_prompt(void)
{
    puts("\nA or B Back");
    // Don't treat the key used to select the file as an acknowledgement.
    do { swiWaitForVBlank(); scanKeys(); } while (keysHeld() & (KEY_A | KEY_B));
    do { swiWaitForVBlank(); scanKeys(); } while (!(keysDown() & (KEY_A | KEY_B)));
    do { swiWaitForVBlank(); scanKeys(); } while (keysHeld() & (KEY_A | KEY_B));
}

static bool confirm_launch_without_b7(void)
{
    puts("\nB7 map unavailable.\nA Run without B7   B Back");
    do { swiWaitForVBlank(); scanKeys(); } while (keysHeld() & (KEY_A | KEY_B));
    for (;;) {
        swiWaitForVBlank();
        scanKeys();
        if (keysDown() & KEY_B) return false;
        if (keysDown() & KEY_A) return true;
    }
}

void xulu_launch_homebrew(const char *path, int argc, const char **argv)
{
    struct stat st;
    uint32_t slot = 0;
    const char *device = strchr(path, ':');
    // DS-mode Slot-1 images with a complete sector at 0x8000 can use
    // stock B7, which cannot directly read offsets below 0x8000.
    if (!isDSiMode() && (!device || !strncmp(path, "fat:", 4)) &&
        map_file_stat(path, &st) && st.st_size >= 0x8200) {
        // Save the last retail title before switching away from it.
        // Homebrew never acquires SRAM or creates a save journal.
        const bool was_arm7 = (REG_EXMEMCNT & ARM7_OWNS_CARD) != 0;
        const struct xulu_sram_bus bus = {NULL, save_transfer, save_write_stripe};
        sysSetCardOwner(BUS_OWNER_ARM9);
        const bool saved = xulu_stage_native_save(NULL, &bus, 0);
        sysSetCardOwner(was_arm7 ? BUS_OWNER_ARM7 : BUS_OWNER_ARM9);
        if (!saved) {
            puts("Previous save not written back.");
            launch_prompt();
            return;
        }
        slot = prepare_b7_map(path, &st, false);
        // Don't silently let an updater use a stale mapping.
        if (!slot && !confirm_launch_without_b7()) return;
    }
    const eRunNdsRetCode result = slot ? runNdsFileB7(path, argc, argv, slot)
                                    : runNdsFile(path, argc, argv);
    if (result != RUN_NDS_OK) {
        printf("Start failed. Error %i\n", result);
        launch_prompt();
    }
}

void xulu_launch_native_game(const char *path)
{
    uint32_t stock_slot = 0;
    uint32_t bytes = 0;
    const bool wasArm7 = (REG_EXMEMCNT & ARM7_OWNS_CARD) != 0;
    uint32_t header_hash = 0;
    unsigned save_type = 0;
    if (!game_header_hash(path, &header_hash, &save_type)) goto prompt;
    struct stat st;
    if (!map_file_stat(path, &st)) {
        puts("Cannot map this ROM.");
        goto prompt;
    }
    bytes = st.st_size;
    {
        puts("Preparing game save...");
        const bool restore_arm7 = (REG_EXMEMCNT & ARM7_OWNS_CARD) != 0;
        struct save_bus_trace trace = {0};
        const struct xulu_sram_bus bus = {&trace, save_transfer, save_write_stripe};
        sysSetCardOwner(BUS_OWNER_ARM9);
        const bool ok = xulu_stage_native_save(path, &bus, save_type);
        sysSetCardOwner(restore_arm7 ? BUS_OWNER_ARM7 : BUS_OWNER_ARM9);
        if (!ok) {
            if (trace.saw_window) printf("C1 open %08lX\n", (unsigned long)trace.window_reply);
            if (trace.saw_write) printf("87 reply %08lX\n", (unsigned long)trace.first_write_reply);
            if (trace.saw_read) printf("First FIFO %08lX\n", (unsigned long)trace.first_read_word);
            goto prompt;
        }
    }
    stock_slot = prepare_b7_map(path, &st, true);
    if (stock_slot) {
        // Stock selects the verified map and final save mode on ARM9,
        // then the ARM7 loader reads the table and opens the raw ROM path.
        sysSetCardOwner(BUS_OWNER_ARM9);
        const u32 select[] = {0x07000000, 0x08000000 | stock_slot, 0x09000000};
        u32 reply, pair[2];
        bool ok = true;
        for (unsigned i = 0; i < 3 && ok; ++i)
            ok = retail_transfer(0xc1, select[i], 0xaf000000, &reply, 1);
        if (ok && xulu_native_save_words(save_type, pair))
            for (unsigned i = 0; i < 2 && ok; ++i)
                ok = retail_transfer(0xc1, pair[i], 0xaf000000, &reply, 1);
        if (ok) {
            do { swiWaitForVBlank(); scanKeys(); } while (keysHeld() & KEY_A);
            consoleClear();
            puts("Starting ARM7 bootloader...");
            swiWaitForVBlank();
            runNativeRetail(stock_slot, bytes, header_hash);
        }
        puts("Could not activate retail map.");
    }
    sysSetCardOwner(wasArm7 ? BUS_OWNER_ARM7 : BUS_OWNER_ARM9);
prompt:
    launch_prompt();
}
