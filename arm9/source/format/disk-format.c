#include "disk-format.h"
#include "raw_nand.h"
// Share preflight and verification across all format options.
#include "format-native.inc"

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

// Both installed boot routes must end before the first metadata erase.
// Check the entire six-allocation secondary slot, including image padding.
static bool route_check(uint32_t table, uint32_t limit, uint32_t *fingerprint)
{
    uint8_t map[512], header[512];
    if (!nand_read_main(table/512,1,map)) return false;
    uint32_t first=le32(map);
    if (first < 0x20000 || first%0x4000 || first >= limit ||
        !nand_read_main(first/512,1,header)) return false;
    uint32_t size=le32(header+0x80);
    if (size < 512 || size > 0xc0000) return false;
    unsigned count=table==0x40000 ? 48 : (size+0x3fff)/0x4000;
    uint32_t prior=0, hash=2166136261u;
    for (unsigned i=0; i<count; ++i) {
        uint32_t at=le32(map+4*i);
        if (at<=prior || at%0x4000 || at>limit-0x4000) return false;
        prior=at;
        hash=(hash^at)*16777619u;
    }
    for (unsigned i=0;i<sizeof(header);++i) hash=(hash^header[i])*16777619u;
    *fingerprint=hash;
    return true;
}

bool disk_plan_read(struct disk_plan *plan)
{
    struct nand_geometry chip;
    struct udisk_ftl_metadata meta;
    uint8_t header[512];
    if (!nand_probe(&chip) || (chip.pages_per_block!=64 && chip.pages_per_block!=128) ||
        !udisk_ftl_metadata_ranges(chip.pages_per_block*64*PAGE,chip.pages_per_block*PAGE,&meta) ||
        !nand_read_main(2,1,header) || memcmp(header,"DSGB",4) || memcmp(header+12,"DSGB",4))
        return false;
    *plan=(struct disk_plan){chip.id,chip.sectors,chip.pages_per_block,meta.bad_block_begin/PAGE,{0,0}};
    return route_check(0x8000,meta.bad_block_begin,&plan->route[0]) &&
           route_check(0x40000,meta.bad_block_begin,&plan->route[1]);
}

static bool allowed(const struct disk_plan *p,uint32_t row)
{
    return row>=p->first_page && row<p->sectors/4;
}

static bool read_record(void *ctx,uint32_t row,uint8_t *buf)
{
    return row<((struct disk_plan *)ctx)->sectors/4 && nand_read_main(row*4,4,buf) &&
           nand_load_page(row,true) && nand_read_spare(buf+PAGE);
}

static bool erase_record(void *ctx,uint32_t row)
{
    const struct disk_plan *p=ctx;
    return allowed(p,row) && row%p->pages==0 && nand_erase_block(row);
}

static bool write_record(void *ctx,uint32_t row,const uint8_t *buf)
{
    return allowed(ctx,row) && nand_program_page(row,buf);
}

bool disk_run(const struct disk_plan *expected,bool full,unsigned kib,
              disk_progress callback,struct udisk_native_format_report *result)
{
    struct disk_plan current;
    *result=(struct udisk_native_format_report){.stage=UDISK_FORMAT_CHECK};
    if (kib!=64 && kib!=32 && (kib!=16 || expected->sectors>0x200000)) return false;
    if (!disk_plan_read(&current) || memcmp(expected,&current,sizeof current)) return false;
    if (!full) current.first_page+=0x100000/PAGE; // Quick preserves the bad-block bitmap.
    const struct udisk_native_format_io io={&current,read_record,erase_record,write_record,callback};
    uint32_t data_lba;
    return format(&io,current.sectors,current.pages,result,full,kib*2,kib==64?NULL:&data_lba);
}
