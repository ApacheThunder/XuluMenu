#include "../arm9/source/native/b7-repair.h"
#include <assert.h>
#include <stdio.h>
#include "nand/checked_read.h"
static uint32_t original[4096], corrected[4096], workspace[4096];
static bool read_page(void *ctx, uint32_t address, uint32_t *data, uint32_t *spare)
{
    (void)ctx;
    assert(address < 32768 && address % 2048 == 0);
    unsigned pos = (address % 16384) / 4;
    memcpy(data, (address < 16384 ? original : corrected) + pos, 2048);
    memset(spare, 255, 64);
    for (unsigned i = 0; i < 4; ++i)
        for (unsigned j = 1; j <= 3; ++j)
            nrio_fifo_ecc((const u8 *)(corrected + pos + i*128), (u8 *)(spare+i*4+j));
    return true;
}
int main(void)
{
    for (unsigned i = 0; i < 4096; ++i) original[i] = corrected[i] = i * 32917;
    unsigned used = 0, sector;
    uint32_t address = 0, copy = 16384;
    assert(b7_repair_chunk(&address, &copy, 1, &used, workspace, read_page, nrio_check_sector, &sector) == B7_OK);
    assert(!address && !used);
    original[4095] ^= 3;
    assert(b7_repair_chunk(&address, &copy, 1, &used, workspace, read_page, nrio_check_sector, &sector) == B7_SOURCE_ECC);
    assert(sector == 31);
    original[4095] ^= 1;
    assert(b7_repair_chunk(&address, &copy, 0, &used, workspace, read_page, nrio_check_sector, &sector) == B7_NO_MATCH);
    uint32_t bad = 0;
    assert(b7_repair_chunk(&address, &bad, 1, &used, workspace, read_page, nrio_check_sector, &sector) == B7_NO_MATCH);
    assert(!address && !used);
    assert(b7_repair_chunk(&address, &copy, 1, &used, workspace, read_page, nrio_check_sector, &sector) == B7_OK);
    assert(address == copy && used == 1);
    // Earlier corrections can disappear. A later match remains usable.
    uint32_t pool[] = {bad, copy, bad};
    address = used = 0;
    assert(b7_repair_chunk(&address, pool, 3, &used, workspace, read_page,
                           nrio_check_sector, &sector) == B7_OK);
    assert(used == 1 && address == copy && sector == 31);
    puts("PASS raw B7 clean, uncorrectable, missing, mismatched and verified replacement");
}
