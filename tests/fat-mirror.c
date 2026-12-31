// Host regression of the same code included in the ARM9 allocation module.
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
typedef uint32_t sec_t;
enum
{
    FS_FAT12,
    FS_FAT16,
    FS_FAT32,
    CLUSTER_FIRST = 2
};
typedef struct
{
    unsigned filesysType, bytesPerSector, rootDirStart, dataStart;
    void *cache;
    struct
    {
        unsigned fatStart, sectorsPerFat, lastCluster;
    } fat;
} PARTITION;
static uint8_t disk[7][512];
static int fault;
static bool _FAT_cache_readLittleEndianValue(void *cache, uint32_t *out, sec_t s, unsigned off, int n)
{
    assert(!cache && n >= 1 && off+n <= 512 && s < 7);
    *out = 0; memcpy(out, disk[s]+off,n);
    return fault != -1;
}
static bool _FAT_cache_writeLittleEndianValue(void *cache, uint32_t v, sec_t s, unsigned off, int n)
{
    assert(!cache && off + n <= 512 && s < 7);
    if (fault == (int)s)
        return false;
    for (int j = 0; j < n; ++j)
        disk[s][off + j] = v >> (j * 8);
    return true;
}
#include "../arm9/libfat-mirror/mirror.inc"
int main(void)
{
    PARTITION p = {FS_FAT12, 512, 5, 5, NULL, {1, 2, 681}};
    memset(disk, 0xa5, sizeof disk);
    assert(_FAT_fat_writeFatEntry(&p, 341, 0xbcd));
    assert(disk[1][511] == 0xd5 && disk[2][0] == 0xbc && !memcmp(disk[1], disk[3], 1024));
    assert(_FAT_fat_writeFatEntry(&p, 340, 0x123));
    assert(disk[1][510] == 0x23 && disk[1][511] == 0xd1 && !memcmp(disk[1], disk[3], 1024));
    fault = -1;
    assert(!_FAT_fat_writeFatEntry(&p, 341, 0));
    fault = 0;
    p.filesysType = FS_FAT16;
    assert(_FAT_fat_writeFatEntry(&p, 511, 0x1234));
    assert(disk[2][510] == 0x34 && disk[2][511] == 0x12 && !memcmp(disk[1], disk[3], 1024));
    fault = 4;
    assert(!_FAT_fat_writeFatEntry(&p, 511, 0));
    assert(disk[2][510] == 0x34);
    fault = 0;
    assert(!_FAT_fat_writeFatEntry(&p, 512, 0x1111));
    assert(!_FAT_fat_writeFatEntry(&p, 1, 0x1111));
    p.rootDirStart = 3;
    assert(_FAT_fat_writeFatEntry(&p, 511, 0));
    assert(disk[4][510] == 0x34);
    p.filesysType = FS_FAT32;
    assert(_FAT_fat_writeFatEntry(&p, 2, 0x0fffffff));
    assert(disk[1][8] == 255 && disk[3][8] == 0xa5);
    memset(disk[0],0,512);
    disk[0][14]=1;disk[0][16]=2;disk[0][36]=2;
    disk[3][11]=0xb0;
    assert(_FAT_fat_writeFatEntry(&p, 2, 0x1234567));
    assert(disk[1][11]==0xa1 && disk[3][11]==0xb1 && disk[3][8]==0x67);
    disk[0][40]=0x80;
    assert(_FAT_fat_writeFatEntry(&p, 2, 0));
    assert(disk[1][8]==0 && disk[3][8]==0x67);
    puts("PASS mirrored FAT12 boundary and neighbors, FAT16 end, one table, FAT32 active table, failed "
         "reads and writes");
}
