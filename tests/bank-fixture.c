// RAM-only backend. Compiled as a host library by banked-replay.py.
#include "native/banked.c"
#include "native/save-files.h"
#include <assert.h>
static unsigned pages, writes;
static uint8_t data[2][BANK_BYTES] __attribute__((aligned(4)));
static uint8_t spare[2][128][64];
static uint8_t sram[BANK_BYTES];
static unsigned address[2] = {0x480000, 0x500000};
static unsigned index_for(uint32_t a)
{
    assert((a & 2047) == 0);
    for (unsigned i = 0; i < 2; i++)
        if (a - address[i] < BANK_BYTES)
            return i;
    assert(0);
    return 0;
}
static bool read_page(uint32_t a, uint8_t *buf, uint8_t *meta)
{
    unsigned i = index_for(a), offset = a - address[i];
    memcpy(buf, data[i] + offset, 2048);
    memcpy(meta, spare[i][offset / 2048], 64);
    return true;
}
static bool erase(uint32_t a)
{
    unsigned i = index_for(a), off = a - address[i];
    assert(off % (pages * 2048) == 0);
    memset(data[i] + off, 255, pages * 2048);
    memset(spare[i][off / 2048], 255, pages * 64);
    writes++;
    return true;
}
static bool program(uint32_t a, const uint8_t *buf, const uint8_t *meta)
{
    unsigned i = index_for(a), off = a - address[i];
    assert(erased(data[i] + off, 2048) && erased(spare[i][off / 2048], 64));
    memcpy(data[i] + off, buf, 2048);
    memcpy(spare[i][off / 2048], meta, 64);
    writes++;
    return true;
}
bool bank_open(struct bank_device *dev)
{
    *dev = (struct bank_device){pages,     pages << 17, (pages << 17) - 0x100000,
                                read_page, erase,       program};
    return true;
}
void set_half(unsigned i, const uint8_t *contents)
{
    assert(i < 2);
    if (!contents) {
        memset(data[i], 255, BANK_BYTES);
        memset(spare[i], 255, sizeof(spare[i]));
    } else {
        memcpy(data[i], contents, BANK_BYTES);
        for (unsigned p = 0; p < 128; p++)
            metadata(spare[i][p], data[i] + 2048 * p);
    }
}
void weak_copy(void) { spare[1][6][8] ^= 1; }
void corrupt(void) { weak_copy(); spare[1][6][4] ^= 1; }
void initialize(unsigned count)
{
    pages = count;
    memset(sram, 0xff, BANK_BYTES);
    set_half(0, sram);
    set_half(1, sram);
    writes = 0;
}
void fetch(uint8_t *out) { memcpy(out, data, sizeof(data)); }
unsigned changes(void) { return writes; }
static bool transfer(void *ctx, enum xulu_sram_operation op, const uint8_t frame[8],
                     uint32_t timing, uint32_t *words, unsigned count)
{
    (void)ctx;
    (void)timing;
    if (frame[0] == 0xc1 && op == XULU_SRAM_REPLY) {
        words[0] = 0xffffff00;
        return true;
    }
    assert(op == XULU_SRAM_READ && count == 128 && frame[0] == 0);
    unsigned addr =
        ((unsigned)frame[1] << 24) | ((unsigned)frame[2] << 16) | (frame[3] << 8) | frame[4];
    assert(addr >= 0x08000000 && addr <= 0x0807fe00);
    const uint8_t *b = sram + ((addr - 0x08000000) / 2);
    for (unsigned i = 0; i < 128; i++)
        words[i] = 0xff00ff00u | b[i * 2] | ((unsigned)b[i * 2 + 1] << 16);
    return true;
}
int stage(const uint8_t *active)
{
    struct xulu_sram_bus bus = {NULL, transfer, NULL};
    if (active)
        memcpy(sram, active, BANK_BYTES);
    return xulu_stage_native_save(active ? NULL : "fat:/test.nds", &bus, active ? 0 : 4);
}

static unsigned prompts;
static bool allow_unpatched;
void choose_unpatched(int allow) { allow_unpatched = allow != 0; }
unsigned prompt_count(void) { return prompts; }
bool xulu_confirm_unpatched(void)
{
    ++prompts;
    return allow_unpatched;
}

int stage_route(void)
{
    struct xulu_sram_bus bus = {NULL, transfer, NULL};
    unsigned overlay = 0xffff;
    enum xulu_stage_result result=xulu_stage_launch_save("fat:/test.nds", &bus, 4, false, &overlay);
    if (result==XULU_STAGE_CANCELLED) return -2;
    if (result!=XULU_STAGE_READY) return -1;
    return overlay ? 1 : 0;
}

int stage_city(void)
{
    struct xulu_sram_bus bus = {NULL, transfer, NULL};
    unsigned overlay = 0;
    return xulu_stage_launch_save("fat:/BANKTEST/BYC2P.NDS", &bus, 4, false, &overlay)==XULU_STAGE_READY
           && overlay != 0;
}
