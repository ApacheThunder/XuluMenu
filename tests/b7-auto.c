#include "native/b7-auto.h"
#include "native/b7-repair.h"
#include "native/save-files.h"
#include <assert.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/stat.h>

static unsigned reads;
static int mode;
static bool logical_read(uint32_t lba, void *dst,unsigned bytes)
{
    assert(bytes==NRIO_LAUNCH_CHUNK);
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
    assert(b7_discover(map,&m,3*NRIO_LAUNCH_CHUNK,physical,unequal)==NRIO_LAUNCH_CHAIN_OK);
    assert(map[0]==0x100000 && map[1]==UINT32_MAX && map[2]==0x108000);
    mode=3; memcpy(map,logical,sizeof(map));
    assert(b7_discover(map,&m,3*NRIO_LAUNCH_CHUNK,physical,unequal)!=NRIO_LAUNCH_CHAIN_OK);
    assert(m.failure==XULU_MAP_UNMAPPED && m.failed_entry==1);
    for (unsigned end=0;end<=7*512+1;end++) {
        memcpy(map,logical,sizeof map);
        m=(struct xulu_native_map){.entries=2};
        int rc=b7_discover(map,&m,NRIO_LAUNCH_CHUNK+end,physical,unequal);
        assert((rc==NRIO_LAUNCH_CHAIN_OK)==(end<=7*512));
        if (!end) assert(m.entries==1);
        else if (end<=7*512) assert(map[1]==UINT32_MAX);
        else assert(m.failed_lba==39);
    }
    struct b7_plan p={.logical=logical};
    uint32_t buf[4096]={0};
    memset(buf,32,sizeof buf);
    mode=1;
    assert(!b7_append(&p,1,buf,NRIO_LAUNCH_CHUNK,logical_read) && p.count==0);
    mode=2;
    assert(!b7_append(&p,1,buf,NRIO_LAUNCH_CHUNK,logical_read));
    mode=0;
    memset(buf,32,sizeof buf); // Discard the deliberately corrupted read.
    assert(b7_append(&p,1,buf,NRIO_LAUNCH_CHUNK,logical_read));
    assert(!b7_append(&p,2,buf,NRIO_LAUNCH_CHUNK,logical_read));
    memset(buf,64,sizeof(buf));
    assert(b7_append(&p,2,buf,NRIO_LAUNCH_CHUNK,logical_read));
    assert(b7_pad(&p)==4 && !memcmp(p.data,p.data+32768,32768));
    assert(!xulu_create_fix("save.SAV",p.data,65536));
    assert(xulu_create_fix("game.FIX",p.data,65536));
    assert(!xulu_create_fix("game.FIX",p.data,65536));
    FILE *f=fopen("game.FIX","rb");
    for(unsigned i=0;i<65536;i++)assert(fgetc(f)==p.data[i]);
    assert(fgetc(f)==EOF && !fclose(f));
    f=fopen("other.FIX.xulu-old","wb");assert(f && !fclose(f));
    assert(!xulu_create_fix("other.FIX",p.data,65536) && access("other.FIX",F_OK));
    memset(buf,32,sizeof buf);
    while (p.count<64) assert(b7_append(&p,1,buf,NRIO_LAUNCH_CHUNK,logical_read));
    assert(!b7_append(&p,1,buf,NRIO_LAUNCH_CHUNK,logical_read));
    assert(!mkdir("fat:",0700) && !mkdir("fat:/DSYSTEM",0700));
    assert(!xulu_create_fix(XULU_PAD_PATH,p.data,NRIO_LAUNCH_CHUNK));
    memset(p.data,0xff,NRIO_LAUNCH_CHUNK);
    assert(!xulu_create_fix(XULU_PAD_PATH,p.data,NRIO_LAUNCH_CHUNK-1));
    assert(!xulu_create_fix("other.bin",p.data,NRIO_LAUNCH_CHUNK));
    assert(xulu_create_fix(XULU_PAD_PATH,p.data,NRIO_LAUNCH_CHUNK));
    assert(!xulu_create_fix(XULU_PAD_PATH,p.data,NRIO_LAUNCH_CHUNK));
    assert(!unlink(XULU_PAD_PATH) && !rmdir("fat:/DSYSTEM") && !rmdir("fat:"));
    free(p.data);
    puts("PASS split, unstable reads, mismatch, padding, creation, preserved files and capacity");
}
