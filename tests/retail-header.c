#include "retail-header.h"
#include "nds.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

uint16_t swiCRC16(uint16_t crc, const void *data, uint32_t size)
{
    const uint8_t *bytes = data;
    for (uint32_t i = 0; i < size; ++i) {
        crc ^= bytes[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xA001 : 0);
    }
    return crc;
}

static enum XuluNdsKind classify(uint8_t *header)
{
    uint16_t crc = swiCRC16(0xffff, header, 0x15e);
    header[0x15e] = crc;
    header[0x15f] = crc >> 8;
    FILE *f = fopen("fixture.nds", "wb");
    assert(f);
    assert(fwrite(header, 1, 0x160, f) == 0x160 && !fclose(f));
    enum XuluNdsKind kind = xuluNdsKind("fixture.nds");
    assert(!remove("fixture.nds"));
    return kind;
}

int main(int argc, char **argv)
{
    uint8_t header[0x160] = {0};
    memcpy(header + 0x0c, "ABCD01", 6);
    // Supply a synthetic logo section with the required CRC to exercise
    // retail routing without using copyrighted logo bytes.
    uint8_t *tail = header + 0x15a;
    unsigned i;
    for (i = 0; i < 65536; ++i) {
        tail[0] = i;
        tail[1] = i >> 8;
        if (swiCRC16(0xffff, header + 0xc0, 0x9c) == 0xcf56) break;
    }
    assert(i < 65536);
    assert(classify(header) == XULU_NDS_RETAIL);
    header[0x12] = 2;
    assert(classify(header) == XULU_NDS_TWL_ENHANCED);
    header[0x12] = 3;
    assert(classify(header) == XULU_NDS_TWL_ONLY);
    memcpy(header, "GODMODE9N", 9);
    memcpy(header + 0x0c, "HGMN", 4);
    assert(classify(header) == XULU_NDS_HOMEBREW);
    memcpy(header + 0x0c, "PASS", 4);
    assert(classify(header) == XULU_NDS_HOMEBREW);
    for (int n = 1; n < argc; ++n)
        assert(xuluNdsKind(argv[n]) == XULU_NDS_HOMEBREW);
    puts("DS retail, TWL warning, and GM9 homebrew header routes passed.");
}
