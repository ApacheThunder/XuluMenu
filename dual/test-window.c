// Exercise the pre-launch reads and inject stale, wrong and missing transfers.
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include "../arm9/source/native/launch-check.h"
#include "../bootloader/source/retail_boot.h"
static uint32_t nrio_cached_logical_page, table[32768], active, pending;
static unsigned calls, fail_at, reads, corrupt_at;
enum { lower=0x300000, upper=0x320000 };
static unsigned alias;
static bool read_slot_page(void *ctx, uint32_t at, uint32_t *data, uint32_t *spare)
{
    (void)ctx; (void)spare;
    assert(nrio_cached_logical_page==UINT32_MAX);
    if (++calls==fail_at) return false;
    for (unsigned i=0;i<512;i++) data[i]=at+i;
    return true;
}
static bool retail_transfer(uint8_t op,uint32_t arg,uint32_t flags,uint32_t *data,unsigned words)
{
    if (++calls==fail_at) return false;
    if (op==0xc1) {
        assert(words==1 && flags==0xaf000000);
        if ((arg>>24)==8) pending=arg&0xffffff;
        if ((arg>>24)==9) active=alias && pending==lower+alias ? lower : pending;
        return true;
    }
    assert(op==0xb7 && flags==XULU_B7_TIMING && words==128);
    assert(arg>=0x8000 && arg<0x10000000);
    const unsigned order[]={2,16383,32766,32767,16386,2,16383};
    unsigned index=arg/16384+(active==upper?16384:0);
    assert(reads<7 && (alias || index==order[reads]));
    for(unsigned i=0;i<128;i++) data[i]=table[index]+i;
    if(++reads==corrupt_at)data[127]^=1;
    return true;
}
#include "preflight.inc"
int main(void)
{
    for(unsigned i=0;i<32768;i++)table[i]=0x1000000+i*16384;
    table[32766]=table[16384];table[32767]=table[16385];
    assert(verify_dual_window(table,lower,upper) && reads==7 && active==lower);
    const unsigned total=calls;
    for(unsigned i=1;i<=total+7;i++){
        calls=reads=0;
        fail_at=i<=total?i:0;
        corrupt_at=i>total?i-total:0;
        assert(!verify_dual_window(table,lower,upper));
    }
    // MapProbe9 (2555D5EC) observed the original low bytes at each
    // shifted base. Test these observations without assuming an alignment.
    const unsigned shifts[]={4,32,256,2048,4096,8192,16384};
    fail_at=corrupt_at=0;
    for(unsigned i=0;i<sizeof shifts/sizeof *shifts;i++) {
        calls=reads=0;
        alias=shifts[i];
        assert(!verify_dual_window(table,lower,lower+alias));
        assert(reads==3 && active==lower);
    }
    printf("PASS map preflight and %u injected failures\n",total+7);
}
