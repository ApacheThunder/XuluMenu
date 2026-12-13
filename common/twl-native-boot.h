#ifndef XULU_TWL_NATIVE_BOOT_H
#define XULU_TWL_NATIVE_BOOT_H

#include <stdbool.h>
#include <stdint.h>

enum { XULU_NATIVE_DSI = 1, XULU_NATIVE_DS_FROM_DSI = 2 };

enum {
    XULU_TWL_STAGE_BASE = 0x02600000,
    XULU_TWL_STAGE_DATA = 0x02602000,
    XULU_TWL_STAGE_END = 0x02a00000,
    XULU_TWL_RAM_BEGIN = 0x02004000,
    XULU_TWL_RAM_END = 0x02ff4000,
    XULU_TWL_NATIVE_MAGIC = 0x5854574c,
};

struct xulu_twl_staging {
    uint8_t header[0x1000];
    uint8_t raw_sample[512];
    uint32_t size, sample_offset, hashes[4], magic;
};

struct xulu_twl_segment {
    uint32_t offset, entry, target, length, staging;
};

static inline uint32_t xulu_twl_word(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static inline uint32_t xulu_twl_checksum(const uint8_t *bytes, uint32_t length)
{
    uint32_t hash = 2166136261u;
    for (uint32_t i = 0; i < length; ++i)
        hash = (hash ^ bytes[i]) * 16777619u;
    return hash;
}

// The first native handoff targets enhanced cartridge titles whose four
// executable images live in main RAM, with a separate staging window.
static inline bool xulu_twl_layout(const struct xulu_twl_staging *stage,
                                   struct xulu_twl_segment images[4])
{
    static const unsigned fields[] = {0x20, 0x30, 0x1c0, 0x1d0};
    if (stage->header[0x12] != 2 || stage->size < 0x1000) return false;
    uint32_t work = XULU_TWL_STAGE_DATA;
    for (unsigned i = 0; i < 4; ++i) {
        const uint8_t *p = stage->header + fields[i];
        struct xulu_twl_segment image = {xulu_twl_word(p), xulu_twl_word(p + 4),
            xulu_twl_word(p + 8), xulu_twl_word(p + 12), work};
        if (!image.length || image.offset < 0x1000 || image.offset >= stage->size ||
            image.length > stage->size - image.offset || image.target & 3u ||
            image.target < XULU_TWL_RAM_BEGIN || image.target >= XULU_TWL_RAM_END ||
            image.length > XULU_TWL_RAM_END - image.target ||
            image.length > XULU_TWL_STAGE_END - work)
            return false;
        const uint32_t end = image.target + image.length;
        if (image.target < XULU_TWL_STAGE_END && end > XULU_TWL_STAGE_BASE) return false;
        if (i < 2) {
            const uint32_t entry = image.entry & ~1u;
            if (entry < image.target || entry >= end) return false;
        }
        for (unsigned j = 0; j < i; ++j)
            if (image.target < images[j].target + images[j].length && images[j].target < end)
                return false;
        images[i] = image;
        work += (image.length + 3u) & ~3u;
    }
    return true;
}

#endif
