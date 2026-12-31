// Exercise the installed formatter through the raw NAND API on a sparse fake cart.
#include "disk-format.h"
#include "raw_nand.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct nand_geometry chip;
static uint32_t floor_page, spare_page, mutations, data_page;
static bool unsafe, broken, fail_read;
static uint8_t records[1024][PAGE_RECORD_SIZE];
static uint32_t pages[1024], used;

static unsigned find(uint32_t page) {
    unsigned i=0;
    while (i<used && pages[i]!=page) ++i;
    return i;
}

bool nand_probe(struct nand_geometry *out) { *out=chip; return true; }
bool nand_load_page(u32 page,bool spare) { assert(spare); spare_page=page; return true; }
bool nand_read_spare(u8 *buf) {
    unsigned i=find(spare_page);
    if (i<used) memcpy(buf,records[i]+PAGE_SIZE,SPARE_SIZE);
    else memset(buf,255,SPARE_SIZE);
    return true;
}
static void put(u8 *p,u32 n) {
    for (int i=0;i<4;++i) p[i]=n>>(8*i);
}
bool nand_read_main(u32 sector,u32 count,u8 *buf) {
    if (count==1) {
        u32 at=sector*512;
        memset(buf,0,512);
        if (at==1024) {
            if (!broken) memcpy(buf,"DSGB",4);
            memcpy(buf+12,"DSGB",4);
        } else if (at==0x8000 || at==0x40000) {
            for (unsigned i=0;i<48;++i) put(buf+i*4,(at==0x8000?0x20000:0x80000)+i*0x4000);
            if (unsafe && at==0x40000) put(buf+47*4,floor_page*PAGE_SIZE);
        } else {
            assert(at==0x20000 || at==0x80000);
            put(buf+128,at==0x20000?0x17640:0xa4a40);
        }
        return true;
    }
    assert(count==4 && sector%4==0 && sector<chip.sectors);
    if (fail_read) return false;
    unsigned i=find(sector/4);
    if (i<used) memcpy(buf,records[i],PAGE_SIZE);
    else memset(buf,255,PAGE_SIZE);
    return true;
}
bool nand_erase_block(u32 page) {
    assert(page>=floor_page && page<chip.sectors/4 && !(page%chip.pages_per_block));
    ++mutations;
    for (unsigned i=0;i<used;) {
        if (pages[i]-page<chip.pages_per_block) {
            pages[i]=pages[--used];
            if (i!=used) memcpy(records[i],records[used],PAGE_RECORD_SIZE);
        } else ++i;
    }
    return true;
}
bool nand_program_page(u32 page,const u8 *record) {
    assert(page>=floor_page && page<chip.sectors/4 && used<1024 && find(page)==used);
    ++mutations;
    pages[used]=page;
    memcpy(records[used++],record,PAGE_RECORD_SIZE);
    return true;
}
int main(void) {
    for (unsigned n=64;n<=128;n*=2) for (int mode=0;mode<8;++mode) {
        bool full=mode&1; unsigned kib=mode>=6?16:64u>>(mode/2);
        chip=(struct nand_geometry){123,mode>=6?0x400000:n==64?0x80000:0x200000,n};
        data_page=64*n;
        floor_page=data_page-(full?1024:512);
        used=mutations=0;
        struct disk_plan plan;
        struct udisk_native_format_report result;
        broken=true;
        assert(!disk_plan_read(&plan));
        broken=false;
        unsafe=true;
        assert(!disk_plan_read(&plan));
        unsafe=false;
        assert(disk_plan_read(&plan));
        if (n==128) {
            const unsigned keep=chip.sectors;
            chip.sectors=0x40000;
            assert(disk_plan_read(&plan) && !disk_run(&plan,full,32,NULL,&result));
            assert(!mutations);
            chip.sectors=keep;
            assert(disk_plan_read(&plan));
        }
        ++chip.id;
        assert(!disk_run(&plan,full,kib,NULL,&result));
        --chip.id;
        fail_read=true;
        assert(!disk_run(&plan,full,kib,NULL,&result));
        fail_read=false;
        assert(!mutations);
        assert(disk_run(&plan,full,kib,NULL,&result));
        assert(mutations && result.stage==UDISK_FORMAT_COMPLETE && !result.bad_blocks);
        assert(result.tested_blocks==(full?chip.sectors/(4*n)-64:0));
        unsigned boot=find(data_page+62*n/4);
        assert(boot<used && records[boot][510]==0x55 && records[boot][511]==0xaa);
        assert(records[boot][13]==kib*2);
        const uint8_t *b=records[boot];
        unsigned root=b[14]+256*b[15]+2*(b[22]+256*b[23]);
        if (mode>=6) {
            assert(!b[17] && !b[18] && !b[22] && !b[23] && b[44]==2);
            assert(!memcmp(b+82,"FAT32   ",8));
            unsigned span=b[36]+256*b[37];
            root=32+span*2;
            unsigned bk=find(data_page+62*n/4+1);
            assert(bk<used && !memcmp(b,records[bk]+1024,512));
            assert(!memcmp(b+512,records[bk]+1536,512));
            assert(!memcmp(b+512,"RRaA",4) && !memcmp(b+512+484,"rrAa",4));
            assert((result.sectors-root)/32>=65525);
            for (unsigned pos=0; pos<span; pos+=4) {
                unsigned one=find(data_page+62*n/4+(32+pos)/4);
                unsigned two=find(data_page+62*n/4+(32+span+pos)/4);
                assert(one<used && two<used && !memcmp(records[one],records[two],PAGE_SIZE));
                if (!pos) assert(records[one][8]==255 && records[one][12]==0);
            }
        }
        unsigned page=find(data_page+62*n/4+root/4);
        assert(page<used);
        const uint8_t *label=records[page]+512*(root%4);
        assert(!memcmp(label,b+(mode>=6?71:43),11) && label[11]==8 && label[32]==0);
        assert(result.map_address==(data_page-512)*PAGE_SIZE);
        assert(result.bitmap_address==(full?(data_page-1024)*PAGE_SIZE:0));
        printf("PASS %u pages, %s, %u KiB, protected prefix and preflight failures\n",
               n,full?"Full":"Quick",kib);
    }
}
