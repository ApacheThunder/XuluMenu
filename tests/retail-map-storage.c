#include "../bootloader/source/retail_map.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    struct retail_map map;
    uint32_t sector[128];
    _Static_assert(sizeof(map) == 36 * 1024, "unexpected ARM7 map size");
    memset(&map, 0xff, sizeof(map));
    // Sweep all aligned addresses and all positions in each high-bit word.
    for (unsigned pass = 0; pass < 16; ++pass) {
        for (unsigned i = 0; i < RETAIL_ENTRIES; i += 128) {
            for (unsigned j = 0; j < 128; ++j)
                sector[j] = ((i + j) * 17u + pass * RETAIL_ENTRIES) * MAP_CHUNK;
            retail_map_sector(&map, i, sector);
        }
        for (unsigned i = 0; i < RETAIL_ENTRIES; ++i)
            assert(retail_map_address(&map,i) == (i * 17u + pass * RETAIL_ENTRIES) * MAP_CHUNK);
    }
    for (unsigned j = 0; j < 128; ++j)
        sector[j] = j & 1 ? 0xffffffffu : 0x400001u;
    retail_map_sector(&map, 0, sector);
    for (unsigned j = 0; j < 128; ++j)
        assert(retail_map_address(&map,j) == 0);
    assert(retail_map_address(&map,RETAIL_ENTRIES) == 0);
    assert(retail_map_address(&map,UINT32_MAX) == 0);
    puts("PASS packed ARM7 map, all 16384 slots, high addresses and malformed entries");
}
