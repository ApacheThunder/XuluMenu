// Exercise the actual scan and disk cache against virtual NAND pages.
#include "native/b7-cache.h"
#include "native/b7-repair.h"
#include "native/rom-map.h"
#include <errno.h>
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <sys/stat.h>
#include <unistd.h>
enum { BANK_CHUNK = 16384, ENTRIES = 4392 };
static uint32_t nrio_cached_logical_page;
static unsigned reads, fix_digest = 12;
static bool broken, swapped;
static const unsigned damaged[] = {1243,1435,2687,2688};
static bool read_slot_page(void *ctx, uint32_t address, uint32_t *data, uint32_t *spare)
{
    (void)ctx;
    ++reads;
    unsigned i = address/BANK_CHUNK;
    bool copy = i >= ENTRIES;
    if (copy) i = damaged[i-ENTRIES];
    memset(spare,0,64);
    memset(data,0,2048);
    data[0] = i;
    if (copy && broken) data[0]++;
    if (!copy && address%BANK_CHUNK == 0)
        for (unsigned j=0; j<4; ++j)
            if (i==damaged[j]) spare[0] = 1;
    return true;
}
static int nrio_check_sector(uint8_t *data, const uint8_t *spare)
{
    (void)data;
    return spare[0];
}
#define physical_sector NULL
#define equal_pending_pages NULL
enum nrio_launch_chain_result xulu_resolve_rom_map(xulu_physical_sector p,
    xulu_equal_range q, void *ctx, uint32_t *map, struct xulu_native_map *fix)
{
    (void)p; (void)q; (void)ctx; (void)map;
    fix->digest = fix_digest;
    return NRIO_LAUNCH_CHAIN_OK;
}
#define ROOT "fat:/dsystem"
#ifdef XULU_STANDALONE_TWL
static bool writes;
static bool xulu_browser_writes(bool enabled) {
    bool old = writes;
    writes = enabled;
    return old;
}
#endif
#include "native/b7-auto.h"
static bool read_checked_chunk(uint32_t lba,void *buf,unsigned bytes) {
    assert(bytes==BANK_CHUNK);
    memset(buf,0,16384);
    for (unsigned i=0;i<8;i++) ((uint32_t*)buf)[512*i]=lba;
    return true;
}
#include "native/b7-verify.inc"
static struct b7_key key = {B7_MAGIC, 42, ENTRIES*BANK_CHUNK, 17, 33, ENTRIES, 91, 4, 0, 33, 27};
static bool foreign_file;
static void launch(enum b7_scan force, unsigned checked)
{
    uint32_t map[ENTRIES], copies[4];
    for (unsigned i=0;i<ENTRIES;i++) map[i] = i*BANK_CHUNK;
    if (swapped) { map[0] = BANK_CHUNK; map[1] = 0; }
    for (unsigned i=0;i<4;i++) copies[i] = (ENTRIES+i)*BANK_CHUNK;
    struct xulu_native_map fix = {.entries=4};
    bool refresh = false;
    reads = 0;
    assert(verify_repairs(map,copies,&fix,key,force,&refresh,true,NULL,NULL) == !broken);
    if (broken) return;
    assert(reads == checked*8 + 4*8 + 6);
    for (unsigned i=0;i<4;i++) assert(map[damaged[i]]==copies[i]);
#ifdef XULU_STANDALONE_TWL
    assert(!writes);
#endif
    assert(refresh == (checked != 4 && !foreign_file));
}
int main(void)
{
    // Neither build gets an SD device in this test.
    assert(!mkdir("fat:",0777) && !mkdir(ROOT,0777));
    uint32_t map[ENTRIES], logical[ENTRIES], spare[4];
    for(unsigned i=0;i<ENTRIES;i++) {map[i]=BANK_CHUNK*i;logical[i]=i;}
    assert(b7_scan_mode(true,true,false,false,false)==B7_AUTO);
    assert(b7_scan_mode(true,false,false,false,false)==B7_QUICK);
    assert(b7_scan_mode(true,false,false,false,true)==B7_QUICK);
    assert(b7_scan_mode(true,false,true,false,false)==B7_MANUAL);
    assert(b7_scan_mode(false,false,false,false,false)==B7_SPLITS);
    // A 512 MiB cold start must not scan the full image or create a cache.
    static uint32_t large[B7_MAX_TAGS];
    for (unsigned i=0;i<B7_MAX_TAGS;i++) large[i]=(1024+i)*BANK_CHUNK;
    struct b7_key big={.magic=B7_MAGIC,.header=0xabc,.chunks=B7_MAX_TAGS,.bytes=B7_MAX_BYTES};
    struct xulu_native_map none={0};
    bool changed=false;
    reads=0;
    assert(verify_repairs(large,spare,&none,big,B7_QUICK,&changed,true,NULL,NULL));
    assert(!reads && !changed && access(ROOT "/00000ABC.B74",F_OK));
    // Split mappings still require repair while ordinary weak data goes unscanned.
    map[90]=UINT32_MAX;
    struct b7_plan fast={.logical=logical};
    struct b7_key cold=key; cold.fix_count=0;
    assert(verify_repairs(map,spare,&none,cold,B7_QUICK,&changed,true,&fast,NULL));
    assert(fast.count==1 && !changed && access(ROOT "/0000002A.B74",F_OK));
    free(fast.data);
    reads=0;
    puts("PASS 512 MiB quick launch, split repair, no cache publication, L override");
    map[90]=UINT32_MAX;
    struct b7_plan plan={.logical=logical};
    struct xulu_native_map empty={0};
    struct b7_key initial=key;
    initial.fix_count=0;
    bool refresh=false;
    assert(verify_repairs(map,spare,&empty,initial,false,&refresh,true,&plan,NULL));
    assert(plan.count==5 && !refresh && b7_pad(&plan)==8);
    assert(((uint32_t *)plan.data)[0]==90);
    for(unsigned i=0;i<4;i++)assert(((uint32_t *)plan.data)[4096*(i+1)]==damaged[i]);
    free(plan.data);
    // First scan without a .FIX. Rebuilding the map after the write must
    // recheck all four repairs plus a swapped pair, not all 4392 entries.
    struct b7_cache *carry=NULL;
    struct b7_plan discover={.logical=logical};
    initial.header=777;
    initial.fix_modified=0;
    reads=0;
    for(unsigned i=0;i<ENTRIES;i++) map[i]=i*BANK_CHUNK;
    assert(verify_repairs(map,spare,&empty,initial,false,&refresh,true,&discover,&carry));
    assert(carry && discover.count==4 && reads==ENTRIES*8);
    free(discover.data);
    map[1]=0;map[0]=BANK_CHUNK;
    for (unsigned j=0;j<4;j++) spare[j]=(ENTRIES+j)*BANK_CHUNK;
    struct xulu_native_map pool={.entries=4};
    initial.fix_count=4;
    reads=0;
    assert(verify_repairs(map,spare,&pool,initial,true,&refresh,true,NULL,&carry));
    assert(!carry && reads==6*8+4*8+6);
    for(unsigned j=0;j<4;j++) assert(map[damaged[j]]==spare[j]);
    // A copy index marks four corrections and a partial observation. A
    // changed physical mapping must cause a check even for a clean tag.
    initial.header=778;
    initial.fix_count=0;
    initial.fix_map=b7_hash(NULL,0);
    size_t bytes=sizeof(struct b7_cache)+ENTRIES*4;
    struct b7_cache *seed=calloc(1,bytes);
    seed->key=initial;
    seed->key.overlay=0;
    for(unsigned j=0;j<ENTRIES;j++)seed->tag[j]=b7_tag(j*BANK_CHUNK);
    for(unsigned j=0;j<4;j++)seed->tag[damaged[j]]|=1;
    seed->tag[20]=1;
    seed->checksum=b7_checksum(seed,ENTRIES);
    FILE *seedfile=fopen(ROOT "/0000030A.B74","wb");
    assert(seedfile && fwrite(seed,1,bytes,seedfile)==bytes && !fclose(seedfile));
    free(seed);
    for(unsigned j=2;j<ENTRIES;j++)map[j]=j*BANK_CHUNK;
    discover=(struct b7_plan){.logical=logical};
    reads=0;
    assert(verify_repairs(map,spare,&empty,initial,false,&refresh,true,&discover,&carry));
    assert(reads==7*8 && discover.count==4 && carry);
    free(discover.data);
    initial.rom_map++;
    initial.fix_count=4;
    reads=0;
    assert(verify_repairs(map,spare,&pool,initial,false,&refresh,true,NULL,&carry));
    assert(!carry && reads==ENTRIES*8+4*8+6);
    puts("PASS same-launch reuse, copy index, moved chunks and chain invalidation");

    launch(false,ENTRIES);
    launch(false,4);
    launch(B7_QUICK,4);
    key.rom_map++; launch(false,ENTRIES);
    // FTL moves two overlay chunks and the FIX data while leaving the
    // original FAT chain untouched. Only the moved chunks add work.
    fix_digest++; swapped=true; launch(false,6);
    launch(false,4);
    key.fix_modified++; launch(false,ENTRIES);
    key.modified++; launch(false,ENTRIES);
    key.header++; launch(false,ENTRIES);
    launch(true,ENTRIES);
    launch(false,4);
    FILE *f = fopen(ROOT "/0000002B.B74","r+b");
    assert(f && !fseek(f, -1, SEEK_END));
    int last = fgetc(f);
    assert(last != EOF && !fseek(f,-1,SEEK_END));
    assert(fputc(last ^ 1, f) != EOF && !fclose(f));
    launch(false,ENTRIES);
    broken=true; launch(false,4); broken=false;
    // Never truncate an unrelated file even if it starts with B7_MAGIC.
    struct b7_key foreign=key, recovered;
    foreign.header++;
    foreign_file=true;
    for(unsigned i=0;i<2;i++) {
        size_t len=i ? sizeof foreign : 4;
        f=fopen(ROOT "/0000002B.B74","wb");
        assert(f && fwrite(&foreign,1,len,f)==len && !fclose(f));
        launch(false,ENTRIES);
        f=fopen(ROOT "/0000002B.B74","rb");
        assert(f && fread(&recovered,1,sizeof recovered,f)==len && fgetc(f)==EOF);
        assert(!memcmp(&recovered,&foreign,len) && !fclose(f));
    }
    foreign_file=false;
    // No cache directory: the full verification must still succeed.
    assert(!rename(ROOT,"fat:/offline"));
    launch(false,ENTRIES);
    assert(!rename("fat:/offline",ROOT));
    puts("PASS B7 cache, 4392 to 4 chunks, 6 with two moved, invalidation, manual scan and bad repair");
}
