#pragma once
#include "native/save-transport.h"
#include <string.h>

enum bridge_sample { SAMPLE_ERROR, SAMPLE_CHANGED, SAMPLE_UNIFORM, SAMPLE_MATCH };
static inline enum bridge_sample bridge_compare_sram(const struct xulu_sram_bus *bus,
                                                      uint8_t *scratch)
{
    if (!scratch || !xulu_sram_select_standard_eeprom(bus) ||
        !xulu_sram_read(bus,scratch) ||
        !xulu_sram_read(bus,scratch+XULU_STOCK_SRAM_BYTES)) return SAMPLE_ERROR;
    if (memcmp(scratch,scratch+XULU_STOCK_SRAM_BYTES,XULU_STOCK_SRAM_BYTES))
        return SAMPLE_CHANGED;
    for (unsigned i=1;i<XULU_STOCK_SRAM_BYTES;++i)
        if (scratch[i]!=scratch[0]) return SAMPLE_MATCH;
    return SAMPLE_UNIFORM;
}

enum bridge_sample bridge_sram_sample(uint32_t *crc);
