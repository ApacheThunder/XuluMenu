#include "native/rom-map.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

struct fixture {
    uint8_t sectors[4][512];
    uint32_t bad_lba;
    uint32_t moved_lba;
    bool unaligned;
    bool unreadable;
};

static bool read_sector(void *context, uint32_t lba, uint8_t out[512])
{
    struct fixture *f = context;
    if (lba >= 4 || f->unreadable) return false;
    memcpy(out, f->sectors[lba], 512);
    return true;
}

static bool lookup(void *context, uint32_t lba, uint32_t *address)
{
    struct fixture *f = context;
    if (lba == f->bad_lba) return false;
    // Data starts at sector 32, with 32-sector clusters. Logical order
    // 2 => 5 exercises fragmentation and an exact partial final chunk.
    if (lba >= 32 && lba < 64) *address = 0x800000 + (lba - 32) * 512;
    else if (lba >= 128 && lba < 160) *address = 0x480000 + (lba - 128) * 512;
    else return false;
    if (f->unaligned) *address += 512;
    if (lba == f->moved_lba) *address += 0x40000;
    return true;
}

int main(void)
{
    struct fixture f = {0};
    uint8_t *boot = f.sectors[0], *fat = f.sectors[1];
    boot[0] = 0xeb;
    boot[12] = 2; // 512 bytes/sector
    boot[13] = 32;
    boot[14] = 1;
    boot[16] = 1;
    boot[17] = 0xe0; // 14 sectors of directory entries
    boot[19] = 0x20;
    boot[20] = 0x10;
    boot[22] = 17; // Data starts at 1+17+14 = 32.
    boot[510] = 0x55;
    boot[511] = 0xaa;
    fat[3] = 5;
    fat[7] = 0xf0;
    fat[8] = 0xff;
    uint32_t map[2];
    struct xulu_native_map out;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_OK);
    assert(out.entries == 2 && out.first_address == 0x800000 && out.last_address == 0x480000);
    assert(map[0] == 0x800000 && map[1] == 0x480000);
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 1, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && !out.entries);
    f.bad_lba = 159;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && !out.entries);
    assert(out.failure == XULU_MAP_UNMAPPED && out.failed_lba == 159 && out.failed_entry == 1);
    f.bad_lba = 0;
    f.moved_lba = 144;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && out.failure == XULU_MAP_SPLIT);
    assert(out.failed_lba == 144 && out.failed_address == 0x4c2000);
    f.moved_lba = 0;
    f.unaligned = true;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && out.failure == XULU_MAP_UNALIGNED);
    assert(out.failed_lba == 32 && out.failed_address == 0x800200);
    f.unaligned = false;
    fat[7] = 0x20;
    fat[8] = 0;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && !out.entries && out.failure == XULU_MAP_NO_FAILURE);
    assert(out.chain.issue == NRIO_CHAIN_LIMIT && out.chain.visited == 2 &&
           out.chain.last_cluster == 5 && out.chain.next_cluster == 2);
    fat[3] = 0xff;
    fat[4] = 0x0f;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && out.chain.issue == NRIO_CHAIN_SHORT);
    assert(out.chain.visited == 1 && out.chain.needed == 2 &&
           out.chain.last_cluster == 2 && out.chain.next_cluster == 0xfff);
    fat[3] = 0;
    fat[4] = 0;
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x41a0, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && out.chain.issue == NRIO_CHAIN_BAD_LINK);
    assert(out.chain.visited == 1 && out.chain.next_cluster == 0 && out.chain.fat_sector == 1);
    assert(xulu_build_rom_map(read_sector, lookup, &f, 2, 0x10000001, map, 2, &out) ==
           NRIO_LAUNCH_CHAIN_INVALID && !out.entries);
    // Same cluster geometry and links as stock-map-loop.py. File length
    // spans two clusters, but stock emits all three allocated clusters.
    memset(f.sectors, 0, sizeof(f.sectors));
    boot[0] = 0xeb;
    boot[12] = 2;
    boot[13] = 128;
    boot[14] = 1;
    boot[16] = 1;
    boot[17] = 0xd0;
    boot[18] = 7; // 2000 root entries occupy 125 sectors.
    boot[19] = 0x80;
    boot[20] = 0x32;
    boot[22] = 2;
    boot[510] = 0x55;
    boot[511] = 0xaa;
    fat[3] = 5;
    fat[7] = 0x70;
    fat[10] = 0xf0;
    fat[11] = 0xff;
    const uint32_t clusters[] = {2, 5, 7};
    uint32_t lbas[12];
    assert(xulu_collect_rom_lbas(read_sector, &f, 2, 0x18000, lbas, 12, &out) ==
           NRIO_LAUNCH_CHAIN_OK);
    assert(out.entries == 12 && out.chain.visited == 3 && out.chain.needed == 2);
    for (unsigned c = 0; c < 3; ++c)
        for (unsigned i = 0; i < 4; ++i)
            assert(lbas[c * 4 + i] == 128 + (clusters[c] - 2) * 128 + i * 32);
    puts("Native map: stock cluster coverage, fragmentation, alignment, missing sectors and chain failures passed.");
}
