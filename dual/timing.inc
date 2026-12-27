// Standalone read-only DSi diagnostic. Does not mount FAT or stage a game.
#include <zlib.h>
#include "../arm9/nrio-driver/ftl/geometry.h"
extern bool dual_bus_init(void);
static uint32_t rows[9][512], refs[2][512], got[128];

static bool read_page(uint32_t at, uint32_t *data)
{
    uint32_t spare[16];
    nrio_set_nand_address(at);
    nrio_read_nand_spare(spare);
    for (unsigned j=0;j<4 && !nrio_bus_fault;j++) nrio_read_nand_sector(data+128*j,j);
    return !nrio_bus_fault;
}

static bool pick_map(uint32_t at)
{
    uint32_t reply;
    const uint32_t args[]={0x07000000,0x08000000|at,0x09000000,0x0fb40000};
    for (unsigned i=0;i<4;i++)
        if (!retail_transfer(0xc1,args[i],0xaf000000,&reply,1)) return false;
    return true;
}

static bool uniform(const uint32_t *p)
{
    for (unsigned i=1;i<128;i++) if (p[i]!=p[0]) return false;
    return true;
}

static bool get_sector(uint32_t at)
{
    return retail_transfer(0xb7,at,XULU_B7_TIMING,got,128);
}

static void report_ticks(const char *name,unsigned *values)
{
    for (unsigned i=1;i<64;i++) {
        unsigned j=i,v=values[i];
        while (j && values[j-1]>v) { values[j]=values[j-1]; j--; }
        values[j]=v;
    }
    iprintf("%s %u %u %u\n",name,values[0],values[32],values[60]);
}

static bool run_timing(uint32_t a,uint32_t b,uint32_t off)
{
    unsigned same[64],select[64],after[64];
    iprintf("%06lX/%06lX +%08lX\n",a,b,off);
    if (!pick_map(a) || !get_sector(off) || memcmp(got,refs[0],512)) return false;
    for (unsigned i=0;i<64;i++) {
        const unsigned next=(i+1)&1;
        for (unsigned pass=0;pass<2;pass++) {
            uint32_t ime=REG_IME;
            REG_IME=0;
            TIMER_DATA(0)=0;
            TIMER_DATA(1)=0;
            TIMER_CR(1)=TIMER_ENABLE|TIMER_CASCADE;
            TIMER_CR(0)=TIMER_ENABLE;
            bool ok=!pass || pick_map(next?b:a);
            unsigned t=TIMER_DATA(0);
            ok=ok && get_sector(off);
            TIMER_CR(0)=0;
            TIMER_CR(1)=0;
            unsigned end=TIMER_DATA(0),wrap=TIMER_DATA(1);
            REG_IME=ime;
            if (!ok || wrap || end<t || memcmp(got,refs[pass?next:i&1],512)) return false;
            if (pass) { select[i]=t; after[i]=end-t; }
            else same[i]=end-t;
        }
    }
    iprintf("64 pairs: min mid p95 ticks\n");
    report_ticks("B7",same);
    report_ticks("C1",select);
    report_ticks("B7+",after);
    return true;
}

static void boundaries(void)
{
    const uint32_t offsets[]={0x10001000,0x20001000,0x20001200,0x20001400,
                              0x20001600,0x2000a000,0x2000d000};
    iprintf("B7 outside map (CRC32)\n");
    for (unsigned i=0;i<sizeof offsets/sizeof *offsets;i++) {
        if (!get_sector(offsets[i])) { iprintf("Timeout\n"); return; }
        memcpy(refs[0],got,512);
        if (!get_sector(offsets[i])) { iprintf("Timeout\n"); return; }
        const char *kind=memcmp(got,refs[0],512)?"diff":!uniform(got)?"data":
                         got[0]==~0u?"FF":!got[0]?"zero":"flat";
        iprintf("%08lX %s %08lX\n",offsets[i],kind,crc32(0,(uint8_t *)got,512));
    }
}

void dual_probe(void)
{
    struct nrio_geometry geo;
    uint32_t id,again;
    iprintf("MapTiming 21  Read only\n");
    if (!dual_bus_init() || !nrio_read_nand_id(&id) || !nrio_read_nand_id(&again) ||
        id!=again || !nrio_decode_geometry(id,&geo)) { iprintf("Check N-Card\n"); return; }
    if ((TIMER_CR(0)|TIMER_CR(1))&TIMER_ENABLE) { iprintf("Timers busy\n"); return; }
    iprintf("ID %08lX\n",id);
    uint32_t slots[9];
    for (unsigned i=0;i<9;i++) {
        slots[i]=i==8?0x40000:0x300000+0x20000*i;
        if (!read_page(slots[i],rows[i])) { iprintf("Map read failed\n"); return; }
    }
    for (unsigned b=1;b<9;b++) for (unsigned a=0;a<b;a++) {
        for (unsigned j=2;j<48;j++) {
            uint32_t x=rows[a][j],y=rows[b][j];
            if ((x|y)&0x3fff || x<geo.reserved_bytes || x/512+32>geo.physical_sectors ||
                y/512+32>geo.physical_sectors || (b==8?(y<0x8000 || y>=0x300000):y<geo.reserved_bytes))
                break;
            if (x==y) continue;
            if (!read_page(x,refs[0]) || !read_page(y,refs[1])) { iprintf("Read failed\n"); return; }
            if (uniform(refs[0]) || uniform(refs[1]) || !memcmp(refs[0],refs[1],512)) continue;
            if (!run_timing(slots[a],slots[b],j*16384)) { iprintf("Timeout, wrap or mismatch\n"); return; }
            boundaries();
            return;
        }
    }
    iprintf("No distinct map pair.\n");
}
