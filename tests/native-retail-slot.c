#include "native/retail-slot.h"
#include "native/retail-map.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { BASE = 0x300000, WORDS = 512, PAGES = 0x100000 / 2048 };
static struct {
    uint32_t data[PAGES][WORDS];
    uint32_t spare[PAGES][16];
    unsigned writes, erases;
    uint32_t erase_bytes, last_erase;
    bool partial_erase, corrupt_readback;
} card;

static unsigned page_at(uint32_t address)
{
    assert(address >= BASE && address < BASE + 0x100000 && !(address % 2048));
    return (address - BASE) / 2048;
}

static bool read_page(void *ctx, uint32_t addr, uint32_t *data, uint32_t *spare)
{
    (void)ctx;
    unsigned i = page_at(addr);
    memcpy(data, card.data[i], 2048);
    memcpy(spare, card.spare[i], 64);
    if (card.corrupt_readback && card.writes) data[0] ^= 1;
    return true;
}

static bool program_page(void *ctx, uint32_t addr, const uint32_t *data)
{
    (void)ctx;
    unsigned i = page_at(addr);
    for (unsigned j = 0; j < WORDS; ++j) assert(card.data[i][j] == UINT32_MAX);
    memcpy(card.data[i], data, 2048);
    ++card.writes;
    return true;
}

static bool erase_block(void *ctx, uint32_t address)
{
    (void)ctx;
    unsigned first = page_at(address & ~(card.erase_bytes - 1));
    unsigned pages = card.erase_bytes / 2048;
    ++card.erases;
    card.last_erase = address;
    memset(card.data[first], 0xff, pages * 2048);
    memset(card.spare[first], 0xff, pages * 64);
    if (card.partial_erase) card.data[page_at(address)][0] = 0;
    return true;
}

static void start(unsigned bytes)
{
    memset(&card, 0, sizeof(card));
    memset(card.data, 0xff, sizeof(card.data));
    memset(card.spare, 0xff, sizeof(card.spare));
    card.erase_bytes = bytes;
}

static enum xulu_slot_result publish(uint32_t slot, const uint32_t *map, uint32_t n)
{
    const struct xulu_slot_io io = {NULL, read_page, program_page, erase_block};
    return xulu_publish_stock_slot(&io, slot, card.erase_bytes, 0x1000000, 0x80000000, map, n);
}

static void stock_map(const uint32_t *map, unsigned count)
{
    const unsigned pages = (count + WORDS - 1) / WORDS;
    memset(card.data, 0, pages * 2048);
    memcpy(card.data, map, count * sizeof(*map));
    memset(card.spare, 0, pages * 64);
    card.spare[0][0] = 4;
}

int main(void)
{
    static uint32_t map[1562];
    for (unsigned i = 0; i < 1562; ++i) map[i] = 0x084b4000 + i * 0x4000;
    for (unsigned size = 0x20000; size <= 0x40000; size *= 2) {
        // A full 256 MiB map can reuse one verified padding address.
        static uint32_t padded[XULU_RETAIL_TABLE_BYTES/4];
        memcpy(padded,map,sizeof map);
        for (unsigned i=1562;i<sizeof padded/4;i++) padded[i]=0x12000000;
        start(size);
        assert(publish(BASE,padded,sizeof padded/4)==XULU_SLOT_OK);
        assert(!memcmp(card.data,padded,sizeof padded));
        assert(publish(BASE,padded,sizeof padded/4)==XULU_SLOT_OK);
        assert(card.erases==1 && card.writes==32);
        const unsigned neighbor = size / 2048;
        start(size);
        card.data[0][0] = 0xdeadbeef; // An older map need not match our own encoding rules.
        card.spare[0][2] = 0x12345678;
        card.data[neighbor][0] = 0xfeedface;
        assert(publish(BASE, map, 1562) == XULU_SLOT_OK);
        assert(card.erases == 1 && card.writes == 4);
        assert(card.data[neighbor][0] == 0xfeedface);
        assert(!memcmp(card.data, map, sizeof(map)) && card.data[3][1562 % 512] == 0);
        card.spare[0][2] = 0x76543210;
        assert(publish(BASE, map, 1562) == XULU_SLOT_OK);
        assert(card.erases == 1 && card.writes == 4); // Match is read only.

        start(size);
        card.spare[1][0] = 0xffffff00;
        assert(publish(BASE, map, 1562) == XULU_SLOT_BAD_BLOCK && !card.erases);
        assert(publish(BASE + size, map, 1562) == XULU_SLOT_OK);
        assert(card.last_erase == BASE + size && card.erases == 1);

        start(size);
        stock_map(map, 1562);
        assert(publish(BASE, map, 1562) == XULU_SLOT_OK && !card.erases);
        card.data[0][0] = map[1561] + 0x4000;
        assert(publish(BASE, map, 1562) == XULU_SLOT_OK);
        assert(card.erases == 1 && card.writes == 4);
        assert(card.spare[0][0] == UINT32_MAX);

        start(size);
        stock_map(map, 1562);
        memset(card.spare[0], 0xff, sizeof(card.spare[0]));
        card.spare[0][0] = 0xffffff00;
        card.data[0][0] = map[1561] + 0x4000;
        assert(publish(BASE, map, 1562) == XULU_SLOT_BAD_BLOCK && !card.erases);

        start(size);
        stock_map(map, 1562);
        card.data[1][4] = 0xdeadbeef;
        assert(publish(BASE, map, 1562) == XULU_SLOT_UNKNOWN_CONTENT && !card.erases);

        start(size);
        card.partial_erase = true;
        assert(publish(BASE, map, 1562) == XULU_SLOT_ERASE_NOT_BLANK && !card.writes);
        start(size);
        card.corrupt_readback = true;
        assert(publish(BASE, map, 1562) == XULU_SLOT_VERIFY_MISMATCH);
        assert(card.erases == 1 && card.writes == 4);
    }
    start(0x40000);
    stock_map(map, 1562);
    card.data[64][0] = 0xdeadbeef;
    assert(publish(BASE, map, 1561) == XULU_SLOT_UNKNOWN_CONTENT && !card.erases);
    start(0x40000);
    assert(publish(BASE + 0x20000, map, 1562) == XULU_SLOT_OK);
    assert(card.last_erase == BASE + 0x20000 && card.erases == 1);
    assert(card.data[0][0] == UINT32_MAX && card.data[64][0] == map[0]);
    map[0] = 0x80000000;
    assert(publish(BASE, map, 1562) == XULU_SLOT_INVALID && card.erases == 1);
    puts("Stock compare/reuse or erase/program/verify passed for both erase geometries.");
    return 0;
}
