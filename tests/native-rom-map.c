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

// RC5 hardware report: six pages in the pending block, two in the old block.
static bool two_runs(void *ctx, uint32_t lba, uint32_t *address)
{
    (void)ctx;
    unsigned sector = lba - 0x8520;
    *address = (sector<24 ? 0x02fc4000 : 0x02f44000) + sector*512;
    return sector < 32;
}
static bool different(void *ctx, uint32_t a, uint32_t b, uint32_t bytes)
{
    (void)ctx;(void)a;(void)b;
    assert(bytes==12288 || bytes==4096);
    return false;
}
static bool replacement(void *ctx, uint32_t lba, uint32_t *address)
{
    assert(lba==0x8520);
    *address=*(uint32_t *)ctx;
    return *address != 0;
}
static void test_split_copy(void)
{
    struct xulu_native_map m={.entries=1};
    uint32_t map=0x8520;
    assert(xulu_resolve_rom_map(two_runs,different,NULL,&map,&m)==NRIO_LAUNCH_CHAIN_INVALID);
    assert(m.failed_lba==0x8538 && m.expected_address==0x02fc7000 && m.failed_address==0x02f47000);
    uint32_t copy=0;
    for(unsigned i=0;i<3;i++){
        m=(struct xulu_native_map){.entries=1};
        map=0x8520;
        copy=i==0?0:i==1?0x2000200:0x2000000;
        int status=xulu_resolve_with_copies(two_runs,different,replacement,&copy,&map,&m);
        if(i<2) assert(status==NRIO_LAUNCH_CHAIN_INVALID && m.failure==XULU_MAP_SPLIT);
        else assert(status==NRIO_LAUNCH_CHAIN_OK && map==copy && m.entries==1);
    }
    puts("Split 6+2 pages reproduced, missing/unaligned copies rejected, verified redirect passed.");
}

// Synthetic FAT16 with 32 KiB clusters and one extra cluster available.
static bool large_sector(void *ctx, uint32_t lba, uint8_t out[512])
{
    memset(out,0,512);
    if (!lba) {
        out[0]=0xeb; out[12]=2; out[13]=64; out[14]=1; out[16]=1;
        out[17]=16; out[22]=62;
        out[34]=9; // 0x90000 sectors
        out[510]=0x55; out[511]=0xaa;
        return true;
    }
    assert(lba<=62);
    for (unsigned i=0;i<256;i++) {
        unsigned cluster=(lba-1)*256+i;
        unsigned next=cluster==*(unsigned *)ctx ? 0xffff : cluster+1;
        out[2*i]=next;
        out[2*i+1]=next>>8;
    }
    return true;
}

static void map_limit(void)
{
    static uint32_t map[XULU_MAP_MAX+1];
    struct xulu_native_map out;
    unsigned end=8193;
    map[XULU_MAP_MAX]=0xa55a;
    for (unsigned bytes=0xfffffff;bytes<=0x10000001;bytes++) {
        int status=xulu_collect_rom_lbas(large_sector,&end,2,bytes,map,XULU_MAP_MAX,&out);
        if (bytes<=0x10000000) {
            assert(status==NRIO_LAUNCH_CHAIN_OK && out.entries==16384);
            assert(map[0]==64 && map[16383]==64+16383*32);
        } else assert(status==NRIO_LAUNCH_CHAIN_INVALID && !out.entries);
    }
    ++end;
    assert(xulu_collect_rom_lbas(large_sector,&end,2,0x10000000,map,XULU_MAP_MAX,&out)
           ==NRIO_LAUNCH_CHAIN_INVALID);
    assert(out.chain.issue==NRIO_CHAIN_LIMIT && map[XULU_MAP_MAX]==0xa55a);
    puts("PASS 256 MiB FAT16 boundary and overlong chain");
}

int main(void)
{
    map_limit();
    test_split_copy();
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
