/* From nrioTool arm9/source/udisk/payload.c via tools/sync-disk-format.py */
#include "updater.h"

typedef uint32_t u32;
typedef uint8_t u8;
#include "nand_ecc.h"

/* ARM9 0x020033B8, with the aligned 512-byte input used by the updater. */
void udisk_payload_ecc(const uint8_t sector[UDISK_SECTOR_BYTES], uint8_t ecc[3])
{
    uint32_t all = 0, word_bits[3] = {0}, row = 0;
    bool odd = false;
    for (unsigned group = 0; group < 16; ++group) {
        uint32_t parity = 0;
        for (unsigned word_index = 0; word_index < 8; ++word_index) {
            uint32_t word = (uint32_t)sector[0] | ((uint32_t)sector[1] << 8) |
                            ((uint32_t)sector[2] << 16) | ((uint32_t)sector[3] << 24);
            sector += 4;
            parity ^= word;
            for (unsigned bit = 0; bit < 3; ++bit)
                if (word_index & (1u << bit)) word_bits[bit] ^= word;
        }
        all ^= parity;
        if (odd_parity(parity)) {
            row ^= group;
            odd = !odd;
        }
    }
    finish_ecc(ecc, all, word_bits[0], word_bits[1], word_bits[2], row, odd);
}
