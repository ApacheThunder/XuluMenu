// Check actual boot sectors and the complete chain with a sparse logical disk.
#include "native/rom-map.h"
#include "format/runtime.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>

static uint8_t prefix[2200][512], work[UDISK_FORMAT_WORKSPACE_BYTES];
static uint32_t map[XULU_MAP_MAX];
static unsigned le(const uint8_t *p) { return p[0] + p[1]*256u; }
static bool store(void *ctx, uint32_t lba, uint32_t n, const uint8_t *data) {
    (void)ctx;
    assert(lba+n<=2200);
    memcpy(prefix[lba],data,n*512);
    return true;
}
static bool load(void *ctx, uint32_t lba, uint8_t *data) {
    (void)ctx;
    if (lba>=2200) return false;
    memcpy(data,prefix[lba],512);
    return true;
}
int main(void) {
    const struct udisk_format_io io={NULL,store};
    for (unsigned mb=128;mb<=2048;mb*=2) for (unsigned kib=64;kib>=16;kib/=2) {
        unsigned bits=udisk_format_type(mb*2048,kib);
        if (!bits) { assert(mb==128 && kib==32); continue; }
        assert(bits!=12 || kib==64);
        for (unsigned pages=64;pages<=128;pages*=2) {
            unsigned sec=62*((mb*512/pages/64-1)*pages*4-pages);
            unsigned first=0;
            memset(prefix,0,sizeof prefix);
            if (kib==64) assert(udisk_format_volume(&io,sec,work));
            else assert(udisk_format_aligned(kib*2,&io,sec,work,&first));
            uint8_t *b=prefix[0];
            unsigned res=le(b+14),len=le(b+(bits==32?36:22));
            unsigned data=res+2*len+(le(b+17)+15)/16;
            assert(!(data%32) && (!first || data==first));
            assert(!memcmp(prefix[res],prefix[res+len],len*512));
            if (mb<1024) continue;
            // Place a 512 MiB file entirely above cluster 65535 on FAT32.
            unsigned begin=bits==32 ? 70000 : 3;
            unsigned count=512*1024/kib;
            assert(begin+count-2 <= (sec-data)/(2*kib));
            for (unsigned i=0;i<count;i++) {
                unsigned cluster=begin+i, pos=cluster*(bits/8);
                unsigned value=i+1==count?0x0fffffff:cluster+1;
                assert(pos/512<len);
                for (unsigned copy=0;copy<2;copy++)
                    for (unsigned j=0;j<bits/8;j++)
                        prefix[res+copy*len+pos/512][pos%512+j]=value>>(8*j);
            }
            struct xulu_native_map result;
            assert(xulu_collect_rom_lbas(load,NULL,begin,0x20000000,map,XULU_MAP_MAX,&result)==NRIO_LAUNCH_CHAIN_OK);
            assert(result.chain.fat_bits==bits && result.entries==32768);
            for (unsigned i=0;i<32768;i++) assert(map[i]==data+(begin-2)*kib*2+i*32);
            printf("PASS %u MiB, %u pages, FAT%u %u KiB, 512 MiB map\n",mb,pages,bits,kib);
        }
    }
}
