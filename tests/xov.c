// Host replay of the launcher's real XOV parser with synthetic sector addresses.
#ifndef XULU_MENU
#define XULU_MENU
#endif
#include "../arm9/source/native/rom-map.h"
#include "../arm9/source/native/b7-cache.h"
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <sys/stat.h>
#include <assert.h>
#include <zlib.h>
enum {BANK_CHUNK=16384, BASE=0x200000};
static FILE *rom, *side;
static unsigned calls,cut;
static bool sector(void *d,uint32_t lba,uint8_t *out)
{
    (void)d;
    if (++calls==cut) return false;
    FILE *f=lba>=BASE?side:rom;
    if(lba>=BASE)lba-=BASE;
    return f && !fseek(f,lba*512L,SEEK_SET) && fread(out,1,512,f)==512;
}
enum nrio_launch_chain_result xulu_collect_rom_lbas(nrio_launch_read fn,void *d,
    uint32_t first,uint32_t size,uint32_t *list,uint32_t capacity,struct xulu_native_map *part)
{
    (void)fn;(void)d;(void)first;
    part->entries=(size/BANK_CHUNK+3)&~3u;
    assert(part->entries<=capacity);
    for(unsigned i=0;i<part->entries;i++)list[i]=BASE+32*i;
    return NRIO_LAUNCH_CHAIN_OK;
}
#include "../arm9/source/native/b7-overlay.inc"
#ifdef TEST_AUTO_XOV
static bool xulu_write_fix(const char *name,const uint8_t *data,unsigned bytes)
{
    assert(!strncmp(name,"fat:/DSYSTEM/",13) && strlen(name)==25);
    return !getenv("XOV_FAULT") && fwrite(data,1,bytes,stdout)==bytes;
}
#include "b7-apfix.inc"
#endif
int main(int argc,char **argv)
{
    struct xov_policy policy={getenv("TEST_WORKER")?3:0, getenv("TEST_NATIVE")!=NULL};
#ifdef TEST_AUTO_XOV
    if (argc==2) {
        struct stat st;
        char cache[32]={0};
        assert(!stat(argv[1],&st));
        if (!ap_prepare(argv[1],st.st_size,cache,policy)) return 1;
        if (ar_selected.count)
            assert(fwrite(ar_selected.line,8,ar_selected.count,stdout)==ar_selected.count);
        return 0;
    }
#endif
    assert(argc==4);
    rom=fopen(argv[1],"rb");side=fopen(argv[2],"rb");
    uint32_t h[128],map[32768],chain=42;
    assert(rom && fread(h,1,512,rom)==512 && !fseek(rom,0,SEEK_END));
    unsigned bytes=ftell(rom);
    for(unsigned i=0;i<32768;i++)map[i]=32*i;
    cut=atoi(argv[3]);
    bool ok=xov_apply(argv[1],sector,NULL,h,bytes,map,&chain,policy);
    for(unsigned i=0;i<32768;i++)if(map[i]!=32*i) {
        assert(ok);
        printf("%u=%u ",i,(map[i]-BASE)/32);
    }
    if(!ok)assert(chain==42);
    return ok?0:1;
}
