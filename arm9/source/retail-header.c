#include "retail-header.h"

#include <nds.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>

static bool alnumASCII(unsigned char c)
{
    return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
}

bool isRetailGame(const char *path)
{
    size_t len = strlen(path);
    if (len < 4 || strcasecmp(path + len - 4, ".nds")) return false;

    uint8_t header[0x160] __attribute__((aligned(4)));
    FILE *file = fopen(path, "rb");
    if (!file) return false;
    bool complete = fread(header, 1, sizeof(header), file) == sizeof(header);
    fclose(file);

    // Recognize retail headers even for TWL-only ROMs so the launcher
    // can explain the mode limit instead of treating them as homebrew.
    if (!complete || (header[0x12] != 0 && header[0x12] != 2 && header[0x12] != 3) ||
        !memcmp(header + 0x0c, "PASS", 4) || !memcmp(header + 0x10, "00", 2))
        return false;
    for (unsigned i = 0x0c; i < 0x12; ++i)
        if (!alnumASCII(header[i])) return false;
    return swiCRC16(0xffff, header + 0xc0, 0x9c) == 0xcf56 &&
           swiCRC16(0xffff, header, 0x15e) == (header[0x15e] | header[0x15f] << 8);
}
