#pragma once
/* Emulator-only IRAI staging hook. Nothing here enables physical save I/O. */
#ifdef XULU_SDK5_SIMULATION
#include "../../../common/twl-native-boot.h"
#include "sdk5-data.h"

static bool sdk5_stage_fixture(struct xulu_twl_staging *s,
                               const struct xulu_twl_segment *arm)
{
    // IRAI rev 0 ends at 0x0c45d400. Also accept the verified copy
    // rounded up to the next 128 KiB boundary with only FF padding removed.
    if ((s->size != 0x10000000 &&
         (s->size != 0x0c460000 || xulu_twl_word(s->header+0x210) != 0x0c45d400)) ||
        xulu_twl_word(s->header+12) != 0x49415249 ||
        s->header[30] || xulu_twl_checksum(s->header,0x1e0) != 0xe932dde0 ||
        arm->target != 0x02380000 || arm->length != 0x28f84 ||
        arm->staging != XULU_TWL_STAGE_DATA+0x6f864)
        return false;

    uint8_t *image=(uint8_t *)arm->staging;
    if (xulu_twl_checksum(image,arm->length) != 0xc5798938) return false;
    uint8_t *wram=image+0x644;
    for (unsigned i=0;i<sizeof(redirects)/sizeof(redirects[0]);++i)
        if (xulu_twl_word(wram+redirects[i][0])!=redirects[i][1]) return false;

    for (unsigned i=0;i<sizeof(adapter);++i) wram[0xee40+i]=adapter[i];
    for (unsigned i=0;i<sizeof(redirects)/sizeof(redirects[0]);++i)
        *(uint32_t *)(wram+redirects[i][0])=redirects[i][2];
    return xulu_twl_checksum(image,arm->length)==EXPECTED_ARM7;
}
#endif
