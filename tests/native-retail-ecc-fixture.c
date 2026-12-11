/* Host-side ECC fixture for the mocked ARM7 NAND bus. */
#include <stdbool.h>
#include <stdint.h>

typedef uint32_t u32;
typedef uint8_t u8;
#include "../arm9/nrio-driver/card/nand_ecc.h"

void fixture_sector_ecc(const uint32_t data[128], uint8_t ecc[3])
{
    nrio_calculate_sector_ecc(data, ecc);
}
