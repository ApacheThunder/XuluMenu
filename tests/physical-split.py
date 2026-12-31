"""Replay the real mapper and copy matcher with banked and ordinary titles."""
from pathlib import Path
import tempfile, subprocess, sys
root=Path(__file__).resolve().parents[1]
src=root/'arm9/source/native'
chunk=(src/'launch.c').read_text().split('static bool read_checked_chunk',1)[1].split('#include "b7-verify.inc"',1)[0]
launch=(src/'launch.c').read_text()
collect=launch[launch.index('static bool collect_repairs'):launch.index('static bool read_checked_chunk')]
prepare=launch[launch.index('static uint32_t prepare_b7_map'):launch.index('static bool activate_retail_map')]
harness=r"""
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "rom-map.h"
#include "b7-repair.h"
#include <errno.h>
#include "b7-cache.h"
#include "b7-auto.h"
enum {BANK_CHUNK=16384, ORIGINAL=0x10000000, FIX=0x1e000000};
static uint32_t PREFIX, SUFFIX, AT, LBA;
static void layout(bool vpfv){
    PREFIX=vpfv?0x27730000:0x02fc4000;
    SUFFIX=vpfv?0x27bb0000:0x02f44000;
    AT=vpfv?0x16f0000:0x3f4000;
    LBA=vpfv?0x12c480:0x8520;
}
static unsigned char *rom;
static int damage, nrio_bus_fault, selective, clean;
static uint32_t whole, trim;
static unsigned logical_reads;
static int bad_chain, extra_padding;
static unsigned boundary=24;
#define XULU_PAD_PATH "XULUPAD.BIN"
enum { PAD=0x1f000000, PAD_LBA=0x220000 };
static unsigned pad_creates,pad_count,pad_start,pad_fault,pad_address=PAD;
static uint32_t nrio_cached_logical_page;
static unsigned ff_reads;
enum { GAME_FF=0x216f8000 };

static bool physical_sector(void *ctx,uint32_t sector,uint32_t *out) {
    if(sector>=PAD_LBA){
        *out=pad_address+(sector-PAD_LBA)*512;
        return !(pad_fault==1 && sector==PAD_LBA+31);
    }
    if(damage==9 && sector>=LBA+28 && sector<LBA+32) return false;
    if(sector>=0x200000 && (sector-0x200000)/32==2 && sector%32>=24){
        *out=FIX+(sector-0x200000)*512+0x200000;
        return true;
    }
    if(sector>=0x200000) *out=FIX+(sector-0x200000)*512;
    else if(!clean && sector>=LBA && sector<LBA+32)
        *out=((sector-LBA)<boundary?PREFIX:SUFFIX)+(sector-LBA)*512;
    else *out=ORIGINAL+(sector-LBA)*512+AT;
    return true;
}
static bool equal_pending_pages(void *ctx,uint32_t from,uint32_t to,uint32_t n){
    return false;
}
static bool DLDI_ReadSectors(uint32_t lba,unsigned count,void *buf){
    if(count==1){ assert(lba==LBA-AT/512); memcpy(buf,rom,512); return true; }
    assert(lba==LBA && count==(trim?(trim+511)/512:32));
    for(unsigned i=0;i<count;i++){
        uint32_t a; physical_sector(NULL,lba+i,&a);
        uint32_t delta=a-(i<boundary?PREFIX:SUFFIX);
        assert(delta==i*512);
        memcpy((unsigned char*)buf+delta,rom+AT+delta,512);
    }
    if(damage==6 && ++logical_reads==2) ((uint8_t*)buf)[0]^=1;
    return damage!=3;
}
static bool read_slot_page(void *ctx,uint32_t address,uint32_t *out,uint32_t *spare){
    memset(spare,0,64);
    if(address>=GAME_FF && address<GAME_FF+BANK_CHUNK){
        ++ff_reads;
        memset(out,255,2048);
        spare[0]=0xaa55aa55;
        if(pad_fault==5 && ff_reads==16) out[511]=0;
        return true;
    }
    if(address>=pad_address && address<pad_address+BANK_CHUNK){
        memset(out,255,2048);
        if(pad_fault!=2) spare[0]=0xaa55aa55;
        if(pad_fault==3 && address==pad_address+14336) out[511]=0;
        if(pad_fault==4) spare[12]=3;
        return true;
    }
    unsigned run=address&~(BANK_CHUNK-1u);
    if(run==PREFIX || run==SUFFIX) {
        unsigned off=address-run;
        memcpy(out,rom+AT+off,2048);
        if(run!=whole && ((run==PREFIX && off==BANK_CHUNK-2048) || (run==SUFFIX && !off))) out[0]^=1;
        if(damage==7) spare[12]=3;
        return damage!=8;
    }
    if (address<FIX) {
        assert(!selective && address>=ORIGINAL);
        memcpy(out,rom+address-ORIGINAL,2048);
        return true;
    }
    assert(address<FIX+4*BANK_CHUNK && (address-FIX)/BANK_CHUNK!=2);
    unsigned pos=address-FIX;
    memcpy(out,rom+AT+pos%BANK_CHUNK,2048);
    if(trim && pos%BANK_CHUNK+2048>trim) {
        unsigned from=pos%BANK_CHUNK<trim?trim-pos%BANK_CHUNK:0;
        memset((uint8_t*)out+from,0xff,2048-from);
    }
    memset(spare,0,64);
    if(damage==1) out[511]^=1;
    if(damage==2) spare[12]=3;
    return damage!=4;
}
static int nrio_check_sector(uint8_t *data,const uint8_t *spare){return *spare==0x55?0:*spare;}
static bool read_checked_chunk"""+chunk+r"""
#include "b7-verify.inc"
#include <sys/stat.h>
#include <unistd.h>
#define iprintf printf
#define REG_EXMEMCNT 0
#define ARM7_OWNS_CARD 1
#define BUS_OWNER_ARM7 1
#define BUS_OWNER_ARM9 0
#define KEY_L 1
#define keysHeld() 0
#define isDSiMode() true
#define sysSetCardOwner(x) ((void)0)
#define nrio_use_stock_map_transfers(x) ((void)0)
#define DLDI_Shutdown() ((void)0)
#define DLDI_Startup() true
#define map_overlay(...) true
#define nrio_current_zone 38
#define nrio_pending_page_count 102
#define nrio_pages_per_block 128
#define nrio_old_physical_block 46
#define nrio_pending_physical_block 28
typedef struct {nrio_launch_read readSectors;} DISC_INTERFACE;
static bool read_linked_nrio(void *,uint32_t,uint8_t *);
static const DISC_INTERFACE *dldiGetInternal(void){
    static const DISC_INTERFACE device={read_linked_nrio};
    return &device;
}
static unsigned writes,published,walks;
static bool read_linked_nrio(void *ctx,uint32_t sector,uint8_t *buf){
    assert(sector==LBA-AT/512);
    memcpy(buf,rom,512);
    return true;
}
#define read_sector read_linked_nrio
static enum nrio_launch_chain_result collect(nrio_launch_read read,void *ctx,uint32_t inode,
    uint32_t size,uint32_t *map,uint32_t capacity,struct xulu_native_map *out){
    if(size==BANK_CHUNK) {
        out->chain.visited=1;
        out->entries=2;
        map[0]=PAD_LBA; map[1]=PAD_LBA+32;
        return NRIO_LAUNCH_CHAIN_OK;
    }
    uint32_t start=size==65536?0x200000:LBA-AT/512;
    if(size!=65536) ++walks;
    if(size==65536 && bad_chain) {bad_chain=0;return NRIO_LAUNCH_CHAIN_INVALID;}
    out->entries=(size+BANK_CHUNK-1)/BANK_CHUNK;
    if(extra_padding && size!=65536) ++out->entries;
    assert(out->entries<=capacity);
    for(unsigned i=0;i<out->entries;i++) map[i]=start+32*i;
    return NRIO_LAUNCH_CHAIN_OK;
}
#define xulu_collect_rom_lbas collect
static bool xulu_write_fix(const char *name,const uint8_t *data,unsigned n){
    if(!strcmp(name,XULU_PAD_PATH)) {
        assert(n==BANK_CHUNK);
        for(unsigned i=0;i<n;i++) assert(data[i]==255);
        ++pad_creates;
        FILE *f=fopen(name,"wbx");
        assert(f && fwrite(data,1,n,f)==n && !fclose(f));
        return true;
    }
    assert(n==65536 && !strcmp(name,writes?"VPFV.FX2":"VPFV.FIX"));
    for(unsigned i=0;i<n;i+=BANK_CHUNK) {
        assert(!memcmp(data+i,rom+AT,trim?trim:BANK_CHUNK));
        if(trim) for(unsigned j=trim;j<BANK_CHUNK;++j) assert(data[i+j]==0xff);
    }
    FILE *f=fopen(name,"wbx");
    assert(f && fwrite(data,1,n,f)==n && !fclose(f));
    ++writes;
    return true;
}
static uint32_t publish_game_map(const uint32_t *map,unsigned entries){
    if(pad_count){
        assert(entries==pad_count);
        for(unsigned i=pad_start;i<entries;++i) assert(map[i]==pad_address);
        entries=pad_start;
    }
    for(unsigned i=0;i<entries;i++)assert(map[i]==(!clean && i*BANK_CHUNK==AT?(whole?whole:FIX):ORIGINAL+i*BANK_CHUNK));
    ++published;
    return 0x300000;
}
#include "b7-padding.inc"
"""+collect+prepare+r"""
int main(int argc,char **argv){
    FILE *f=fopen(argv[1],"rb");assert(f);
    fseek(f,0,SEEK_END);unsigned bytes=ftell(f);rewind(f);
    layout(true);
    assert(bytes>AT+BANK_CHUNK && bytes<=0x10000000 && !(bytes%BANK_CHUNK));
    rom=malloc(bytes);assert(rom && fread(rom,1,bytes,f)==bytes);fclose(f);
    uint32_t map[16384], logical[16384];
    for(selective=0;selective<2;selective++)
    for(damage=0;damage<6;damage++){
        layout(selective);
        uint32_t fix[]={0x200000,0x200020,0x200040,0x200060};
        struct xulu_native_map m={.entries=bytes/BANK_CHUNK},pool={.entries=damage==5?0:4};
        for(unsigned i=0;i<m.entries;i++) map[i]=logical[i]=LBA-AT/512+i*32;
        if(selective) {
            assert(xulu_resolve_rom_map(physical_sector,equal_pending_pages,NULL,map,&m)==NRIO_LAUNCH_CHAIN_INVALID);
            assert(m.failure==XULU_MAP_SPLIT && m.failed_entry==AT/BANK_CHUNK);
            assert(m.failed_lba==0x12c498 && m.expected_address==0x27733000 && m.failed_address==0x27bb3000);
            m.entries=bytes/BANK_CHUNK;
            memcpy(map,logical,m.entries*sizeof(*map));
        }
        assert(b7_discover(map,&m,bytes,physical_sector,equal_pending_pages)==NRIO_LAUNCH_CHAIN_OK);
        assert(map[AT/BANK_CHUNK]==UINT32_MAX);
        struct b7_plan plan={.logical=logical};
        struct b7_key key={.magic=B7_MAGIC,.chunks=m.entries,.bytes=bytes};
        bool refresh=false;
        bool ok=verify_repairs(map,fix,&pool,key,selective?B7_SPLITS:B7_MANUAL,&refresh,selective,&plan,NULL);
        assert(!refresh);
        if(damage==3 || damage==4){assert(!ok);continue;}
        assert(ok);
        if(damage){
            assert(plan.count==1 && !memcmp(plan.data,rom+AT,BANK_CHUNK));
            free(plan.data);
            continue;
        }
        assert(!plan.count);
        for(unsigned i=0;i<m.entries;i++)assert(map[i]==(!clean && i*BANK_CHUNK==AT?(whole?whole:FIX):ORIGINAL+i*BANK_CHUNK));
        printf("PASS %u entries, split padding ignored, one redirect, other entries unchanged\n",m.entries);
    }
    // Reproduce a 3988-chunk banked ROM with no mapping for the last
    // 2 KiB outside EOF. Moving EOF one byte into that page must fail.
    if (bytes>=3988*BANK_CHUNK) {
        selective=0;
        damage=9; boundary=32; trim=28*512;
        AT=3987*BANK_CHUNK; LBA=AT/512+0x800;
        struct xulu_native_map m={.entries=3988},pool={.entries=4};
        for(unsigned i=0;i<3988;i++) map[i]=logical[i]=0x800+32*i;
        assert(b7_discover(map,&m,AT+trim+1,physical_sector,equal_pending_pages)!=NRIO_LAUNCH_CHAIN_OK);
        assert(m.failed_entry==3987 && m.failed_lba==LBA+28);
        m=(struct xulu_native_map){.entries=3988};
        memcpy(map,logical,3988*sizeof(*map));
        assert(b7_discover(map,&m,AT+trim,physical_sector,equal_pending_pages)==NRIO_LAUNCH_CHAIN_OK);
        assert(map[3987]==UINT32_MAX);
        uint32_t fix[]={0x200000,0x200020,0x200040,0x200060};
        struct b7_plan plan={.logical=logical};
        struct b7_key key={.magic=B7_MAGIC,.chunks=3988,.bytes=AT+trim,.overlay=1};
        bool refresh=false;
        assert(verify_repairs(map,fix,&pool,key,B7_MANUAL,&refresh,false,&plan,NULL));
        assert(!plan.count && map[3987]==FIX);
        puts("PASS banked 3988-chunk trimmed ROM, missing padding vs one missing byte");
        trim=0; boundary=24; layout(true);
    }
    // Execute the production mapping loop without a save overlay.
    selective=1;
    struct stat st;
    assert(!symlink(argv[1],"VPFV.NDS") && !stat("VPFV.NDS",&st));
    // A single-window build must fail before walking the FAT, even for retail.
    st.st_size=XULU_ROM_MAX_BYTES+1;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,1,true,false));
    assert(!writes && !published && !walks);
    damage=0;
    extra_padding=1;
    st.st_size=AT;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && !writes);
    extra_padding=0; st.st_size=bytes; published=0;
    puts("PASS split outside actual file does not write a repair");
    // Either pending run can contain a complete clean copy even when the
    // fast spare comparison cannot prove it.
    for(boundary=4;boundary<32;boundary+=4) {
        whole=PREFIX;
        assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && !writes);
        whole=SUFFIX;
        assert(prepare_b7_map("VPFV.NDS",&st,false,0,false,false)==0x300000 && !writes);
    }
    assert(published==14); boundary=24;
    // An otherwise identical run with bad ECC must not be selected.
    damage=7;
    uint32_t chosen=UINT32_MAX;
    uint32_t *checked=malloc(BANK_CHUNK);
    assert(checked && read_checked_chunk(LBA,checked,BANK_CHUNK));
    assert(b7_try_runs(&chosen,LBA,checked,physical_sector)==B7_COPY_ECC);
    assert(chosen==UINT32_MAX);
    free(checked);
    damage=6;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,0,false,false) && published==14 && !writes);
    damage=8;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,0,false,false) && published==14 && !writes);
    whole=0; published=0; boundary=24;
    puts("PASS verified old and new runs without sidecars, unstable logical and raw reads rejected");
    damage=3;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,0,false,false) && !writes && !published);
    damage=0;
    walks=0;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && walks==2 && writes==1 && published==1);
    walks=0;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && walks==1 && writes==1 && published==2);
    damage=4;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,0,false,false) && published==2 && writes==1);
    damage=0;
    assert(!rename("VPFV.FIX","VPFV.FX2"));
    for (boundary=4;boundary<32;boundary+=4) {
        walks=0;
        assert(prepare_b7_map("VPFV.NDS",&st,false,0,false,false)==0x300000 && walks==1 && writes==1);
    }
    assert(!unlink("VPFV.FX2"));
    FILE *other=fopen("VPFV.FIX","wbx");
    assert(other && fputs("keep",other)>=0 && !fclose(other));
    boundary=24;
    walks=0;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && walks==2 && writes==2);
    unsigned prior=published;
    nrio_bus_fault=1;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,0,false,false) && published==prior && writes==2);
    nrio_bus_fault=0;
    assert(!unlink("VPFV.FX2"));
    clean=1;
    walks=0;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && walks==1 && writes==2);
    other=fopen("VPFV.FIX","rb");
    char marker[4];
    assert(other && fread(marker,1,4,other)==4 && !memcmp(marker,"keep",4) && fgetc(other)==EOF && !fclose(other));
    assert(!unlink("VPFV.FIX"));
    puts("PASS all seven split boundaries, FX2 alone, unrelated FIX preserved, bus fault and clean launch");
    clean=0; damage=0;
    FILE *left=fopen("VPFV.FIX.xulu-new","wbx");
    assert(left && fputs("keep",left)>=0 && !fclose(left));
    damage=9; boundary=32;
    trim=28*512+1;
    st.st_size=AT+trim;
    assert(!prepare_b7_map("VPFV.NDS",&st,true,0,false,false) && writes==2);
    trim=12345;
    st.st_size=AT+trim;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && writes==3);
    damage=0; boundary=24;
    assert(!access("VPFV.FX2",F_OK) && access("VPFV.FIX",F_OK));
    assert(!unlink("VPFV.FIX.xulu-new"));
    assert(!link("VPFV.FX2","VPFV.FIX"));
    bad_chain=1;
    assert(prepare_b7_map("VPFV.NDS",&st,true,0,false,false)==0x300000 && writes==3 && !bad_chain);
    assert(!unlink("VPFV.FIX") && !unlink("VPFV.FX2") && !unlink("VPFV.NDS"));
    puts("PASS trimmed tail, erased padding, interrupted FIX, invalid chain and independent FX2");
    // A synthetic 62.3105 MiB file in a 64 MiB cart, including a partial last chunk.
    if(bytes>=3988*BANK_CHUNK){
        AT=3987*BANK_CHUNK; LBA=AT/512+0x800; trim=14336;
        unsigned size=AT+trim;
        rom[20]=9; memcpy(rom+128,&size,4);
        assert(!padding_entries(rom,size-1));
        assert(!padding_entries(rom,64*1024*1024));
        rom[20]=255; assert(!padding_entries(rom,size));
        rom[20]=11; assert(padding_entries(rom,size)==16384);
        rom[20]=9;
        FILE *h=fopen("VPFV.NDS","wbx");
        assert(h && fwrite(rom,1,512,h)==512 && !fclose(h));
        st.st_size=size; damage=9; boundary=32; pad_count=4096; pad_start=3988;
        writes=0; published=0;
        assert(prepare_b7_map("VPFV.NDS",&st,true,0,true,false)==0x300000);
        assert(pad_creates==1 && published==1 && writes==1);
        pad_address+=0x40000;
        assert(prepare_b7_map("VPFV.NDS",&st,false,0,true,false)==0x300000);
        assert(pad_creates==1 && published==2 && writes==1);
        selective=0;
        assert(prepare_b7_map("VPFV.NDS",&st,true,1,true,false)==0x300000);
        assert(pad_creates==1 && published==3 && writes==1);
        uint32_t candidates[]={UINT32_MAX,0,pad_address+1,pad_address};
        assert(!padding_from_game(candidates,3));
        assert(padding_from_game(candidates,4)==pad_address);
        for(pad_fault=1;pad_fault<=4;pad_fault++) {
            assert(!padding_address(PAD_LBA));
            if (pad_fault>1) assert(!padding_from_game(candidates,4));
        }
        // DSFlash2: 32 KiB clusters, 280.9 MiB trimmed file and a
        // 1 KiB final fragment. The last full FF run is before the DSi data.
        enum { complete=0x118ec400/BANK_CHUNK };
        static uint32_t game[complete+1];
        game[complete]=GAME_FF;
        pad_fault=3;
        assert(!padding_address(PAD_LBA));
        assert(!padding_from_game(game,complete) && !ff_reads);
        game[complete-28]=GAME_FF;
        assert(padding_from_game(game,complete)==GAME_FF && ff_reads==16);
        ff_reads=0;pad_fault=5;
        assert(!padding_from_game(game,complete) && ff_reads==16);
        puts("PASS DSFlash2 trimmed dual-map padding, partial tail excluded, unstable FF rejected");
        pad_fault=0;
        st.st_size++;
        assert(!prepare_b7_map("VPFV.NDS",&st,true,0,true,false) && published==3);
        assert(!unlink("VPFV.FIX") && !unlink("VPFV.NDS") && !unlink(XULU_PAD_PATH));
        puts("PASS 108 shared FF entries, trimmed last chunk, moved padding and invalid data rejection");
    }
    free(rom);
    puts("PASS single-pass ordinary map, one repair write, reuse, no publication on I/O error");
    puts("PASS wrong data, ECC error, logical read fault, raw read fault, missing pool");
}
"""
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'probe.c'
    p.write_text(harness)
    subprocess.run(['cc','-O2','-Werror=array-bounds','-std=c11','-D_POSIX_C_SOURCE=200809L','-I',src,p,src/'rom-map.c',src/'launch-check.c','-o',p.with_suffix('')],check=True)
    assert len(sys.argv)>1
    for path in sys.argv[1:]:subprocess.run([p.with_suffix(''),Path(path).resolve()],cwd=t,check=True)
