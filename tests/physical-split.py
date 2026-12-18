"""Replay the real mapper and copy matcher using the two trimmed local inputs."""
from pathlib import Path
import tempfile, subprocess, sys
root=Path(__file__).resolve().parents[1]
src=root/'arm9/source/native'
chunk=(src/'launch.c').read_text().split('static bool read_checked_chunk',1)[1].split('#include "b7-verify.inc"',1)[0]
harness=r"""
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "rom-map.h"
#include "b7-repair.h"
#include <errno.h>
#include "b7-cache.h"
#include "b7-auto.h"
enum {BANK_CHUNK=16384, ORIGINAL=0x10000000, FIX=0x1e000000,
      PREFIX=0x02fc4000, SUFFIX=0x02f44000, AT=0x3f4000, TRANSITION=0x3000, LBA=0x8520};
static unsigned char *rom;
static int damage, nrio_bus_fault;
static uint32_t nrio_cached_logical_page;

static bool physical_sector(void *ctx,uint32_t sector,uint32_t *out) {
    if(sector>=0x80000 && (sector-0x80000)/32==2 && sector%32>=24){
        *out=FIX+(sector-0x80000)*512+0x80000;
        return true;
    }
    if(sector>=0x80000) *out=FIX+(sector-0x80000)*512;
    else if(sector>=LBA && sector<LBA+32)
        *out=((sector-LBA)<24?PREFIX:SUFFIX)+(sector-LBA)*512;
    else *out=ORIGINAL+(sector-LBA)*512+AT;
    return true;
}
static bool equal_pending_pages(void *ctx,uint32_t from,uint32_t to,uint32_t n){
    return false;
}
static bool DLDI_ReadSectors(uint32_t lba,unsigned count,void *buf){
    assert(lba==LBA && count==32);
    for(unsigned i=0;i<count;i++){
        uint32_t a; physical_sector(NULL,lba+i,&a);
        uint32_t delta=a-(i<24?PREFIX:SUFFIX);
        assert(delta==i*512);
        memcpy((unsigned char*)buf+delta,rom+AT+delta,512);
    }
    return damage!=3;
}
static bool read_slot_page(void *ctx,uint32_t address,uint32_t *out,uint32_t *spare){
    memset(spare,0,64);
    if (address<FIX) {
        assert(address>=ORIGINAL);
        memcpy(out,rom+address-ORIGINAL,2048);
        return true;
    }
    assert(address<FIX+4*BANK_CHUNK && (address-FIX)/BANK_CHUNK!=2);
    unsigned pos=address-FIX;
    memcpy(out,rom+AT+pos%BANK_CHUNK,2048);
    memset(spare,0,64);
    if(damage==1) out[511]^=1;
    if(damage==2) spare[12]=3;
    return damage!=4;
}
static int nrio_check_sector(uint8_t *data,const uint8_t *spare){return *spare;}
static bool read_checked_chunk"""+chunk+r"""
#include "b7-verify.inc"
int main(int argc,char **argv){
    FILE *f=fopen(argv[1],"rb");assert(f);
    fseek(f,0,SEEK_END);unsigned bytes=ftell(f);rewind(f);
    assert(bytes>AT+BANK_CHUNK && bytes<=0x10000000 && !(bytes%BANK_CHUNK));
    rom=malloc(bytes);assert(rom && fread(rom,1,bytes,f)==bytes);fclose(f);
    uint32_t map[16384], logical[16384];
    for(damage=0;damage<6;damage++){
        uint32_t fix[]={0x80000,0x80020,0x80040,0x80060};
        struct xulu_native_map m={.entries=bytes/BANK_CHUNK},pool={.entries=damage==5?0:4};
        for(unsigned i=0;i<m.entries;i++) map[i]=logical[i]=LBA-AT/512+i*32;
        assert(b7_discover(map,&m,physical_sector,equal_pending_pages)==NRIO_LAUNCH_CHAIN_OK);
        assert(map[AT/BANK_CHUNK]==UINT32_MAX);
        struct b7_plan plan={.logical=logical};
        struct b7_key key={.magic=B7_MAGIC,.chunks=m.entries};
        bool refresh=false;
        bool ok=verify_repairs(map,fix,&pool,key,true,&refresh,false,&plan,NULL);
        if(damage==3 || damage==4){assert(!ok);continue;}
        assert(ok);
        if(damage){
            assert(plan.count==1 && !memcmp(plan.data,rom+AT,BANK_CHUNK));
            free(plan.data);
            continue;
        }
        assert(!plan.count);
        for(unsigned i=0;i<m.entries;i++)assert(map[i]==(i*BANK_CHUNK==AT?FIX:ORIGINAL+i*BANK_CHUNK));
        printf("PASS %u entries, split padding ignored, one redirect, other entries unchanged\n",m.entries);
    }
    puts("PASS wrong data, ECC error, logical read fault, raw read fault, missing pool");
}
"""
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'probe.c'
    p.write_text(harness)
    subprocess.run(['cc','-O2','-std=c11','-I',src,p,src/'rom-map.c',src/'launch-check.c','-o',p.with_suffix('')],check=True)
    assert len(sys.argv)>1
    for path in sys.argv[1:]:subprocess.run([p.with_suffix(''),path],check=True)
