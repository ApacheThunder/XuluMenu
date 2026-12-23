// Replay the stock ExpressCard / MK5 GIGA geometry with synthetic FAT links.
#include "native/launch-check.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned mode, visits;
static bool sector(void *context, uint32_t at, uint8_t *b)
{
    (void)context;
    memset(b, 0, 512);
    if (!at) {
        b[0]=0xeb;
        memcpy(b+3,"DSGBAFLS",8);
        if (mode==1) b[3]='X';
        b[12]=2; b[13]=128; b[14]=14; b[16]=2; b[18]=8;
        b[22]=121; b[32]=0xc0; b[33]=0xb6; b[34]=0x3c;
        if (mode==5) b[22]=120;
        memcpy(b+54,"FAT16   ",8);
        if(mode==6) { b[13]=64; memset(b+54,0,8); uint32_t n=384+31000*64; memcpy(b+32,&n,4); }
        if(mode==7) b[16]=1;
        b[510]=0x55; b[511]=0xaa;
        return true;
    }
    assert(at==14 || at==135 || at==134 || at==255);
    if (mode==2 && at==135) return false;
    unsigned next=mode==3 ? 30976 : 30975;
    if (mode==4 && at==135) next=12;
    b[4]=next; b[5]=next>>8;
    b[510]=b[511]=0xff;
    return true;
}
static bool visit(void *context, uint32_t first, uint32_t n)
{
    (void)context;
    assert(n==(mode==6?64:128) && (first==384 || first==384+(30975-2)*n));
    ++visits;
    return true;
}
int main(void)
{
    struct nrio_launch_chain chain;
    const int expected[]={NRIO_LAUNCH_CHAIN_OK,NRIO_LAUNCH_CHAIN_OK,NRIO_LAUNCH_CHAIN_IO,
                          NRIO_LAUNCH_CHAIN_INVALID,NRIO_LAUNCH_CHAIN_INVALID,NRIO_LAUNCH_CHAIN_LAYOUT};
    for (mode=0;mode<6;++mode) {
        visits=0;
        int rc=nrio_walk_launch_chain(sector,NULL,visit,NULL,2,131072,&chain);
        assert(rc==expected[mode]);
        assert(visits==(mode<2 ? 2 : (mode==5 ? 0 : 1)));
    }
    mode=6; visits=0;
    assert(nrio_walk_launch_chain(sector,NULL,visit,NULL,2,65536,&chain)==NRIO_LAUNCH_CHAIN_OK && visits==2);
    mode=7;
    assert(nrio_walk_launch_chain(sector,NULL,visit,NULL,2,1,&chain)==NRIO_LAUNCH_CHAIN_LAYOUT);
    mode=visits=0;
    assert(nrio_walk_launch_chain(sector,NULL,visit,NULL,30976,1,&chain)==NRIO_LAUNCH_CHAIN_INVALID);
    assert(!visits);
    puts("PASS bounded legacy FAT16, mirror failure and disagreement, out-of-table links");
}
