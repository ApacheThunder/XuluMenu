#include "native/b7-auto.h"
#include "native/b7-repair.h"
#include "native/save-files.h"
#include <assert.h>
#include <stdio.h>
#include <unistd.h>

static unsigned reads;
static int mode;
static bool logical_read(uint32_t lba, void *dst)
{
    ++reads;
    memset(dst,lba,NRIO_LAUNCH_CHUNK);
    if (mode==1 && reads==2) ((uint8_t *)dst)[2]^=1;
    return mode!=2;
}
static bool physical(void *unused,uint32_t sector,uint32_t *address)
{
    (void)unused;
    *address=0x100000+sector*512;
    if (sector>=56 && sector<64) *address+=0x80000;
    return mode!=3 || sector!=39;
}
static bool unequal(void *unused,uint32_t a,uint32_t b,uint32_t n)
{
    (void)unused;(void)a;(void)b;(void)n;
    return false;
}
int main(void)
{
    uint32_t logical[]={0,32,64},map[]={0,32,64};
    struct xulu_native_map m={.entries=3};
    assert(b7_discover(map,&m,physical,unequal)==NRIO_LAUNCH_CHAIN_OK);
    assert(map[0]==0x100000 && map[1]==UINT32_MAX && map[2]==0x108000);
    mode=3; memcpy(map,logical,sizeof(map));
    assert(b7_discover(map,&m,physical,unequal)!=NRIO_LAUNCH_CHAIN_OK);
    assert(m.failure==XULU_MAP_UNMAPPED && m.failed_entry==1);
    struct b7_plan p={.logical=logical};
    uint32_t buf[4096]={0};
    mode=1;
    assert(!b7_append(&p,1,buf,true,logical_read) && p.count==0);
    mode=2;
    assert(!b7_append(&p,1,buf,true,logical_read));
    mode=0;
    assert(b7_append(&p,1,buf,true,logical_read));
    assert(!b7_append(&p,2,buf,false,logical_read));
    memset(buf,64,sizeof(buf));
    assert(b7_append(&p,2,buf,false,logical_read));
    assert(b7_pad(&p)==4 && !memcmp(p.data,p.data+32768,32768));
    assert(!xulu_create_fix("save.SAV",p.data,65536));
    assert(xulu_create_fix("game.FIX",p.data,65536));
    assert(!xulu_create_fix("game.FIX",p.data,65536));
    FILE *f=fopen("game.FIX","rb");
    for(unsigned i=0;i<65536;i++)assert(fgetc(f)==p.data[i]);
    assert(fgetc(f)==EOF && !fclose(f));
    f=fopen("other.FIX.xulu-old","wb");assert(f && !fclose(f));
    assert(!xulu_create_fix("other.FIX",p.data,65536) && access("other.FIX",F_OK));
    while (p.count<64) assert(b7_append(&p,1,buf,true,logical_read));
    assert(!b7_append(&p,1,buf,true,logical_read));
    free(p.data);
    puts("PASS split, unstable reads, mismatch, padding, creation, preserved files and capacity");
}
