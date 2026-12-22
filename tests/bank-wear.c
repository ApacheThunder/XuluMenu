// Run bank_restore in RAM with captured save images. No cartridge access.
#include "bank-fixture.c"
static unsigned programmed[2], erased_blocks[2];
static bool count_erase(uint32_t at)
{
    ++erased_blocks[index_for(at)];
    return erase(at);
}
static bool count_program(uint32_t at,const uint8_t *buf,const uint8_t *meta)
{
    ++programmed[index_for(at)];
    return program(at,buf,meta);
}
static void load(const char *path, uint8_t *dst, unsigned bytes)
{
    FILE *f=fopen(path,"rb");
    assert(f && fread(dst,1,bytes,f)==bytes && fgetc(f)==EOF && !ferror(f) && !fclose(f));
}
static unsigned samples;
static bool unstable(uint32_t at,uint8_t *bytes,uint8_t *meta)
{
    if (!read_page(at,bytes,meta)) return false;
    if (at==address[1] && ++samples==3) bytes[12]^=1;
    return true;
}
static bool bad_program(uint32_t at,const uint8_t *bytes,const uint8_t *meta)
{
    if (!program(at,bytes,meta)) return false;
    if (at==address[1]) spare[1][0][4]^=1;
    return true;
}
static void check_recovery(struct bank_device d, struct bank_pair *pair,
                           const uint8_t *target,uint8_t *check)
{
    set_half(0,target);
    set_half(1,target+BANK_BYTES);
    unsigned prior=changes();
    for(unsigned copy=4;copy<=12;copy+=4) {
        spare[1][6][copy]^=1;
        assert(bank_read(&d,pair,1,check)==BANK_INVALID);
        assert(bank_read_save(&d,pair,1,check)==BANK_DATA);
        assert(!memcmp(check,target+BANK_BYTES,BANK_BYTES));
        assert(bank_restore(&d,pair,target,check) && changes()==prior);
        spare[1][6][copy]^=1;
    }
    corrupt();
    assert(!bank_restore(&d,pair,target,check) && changes()==prior);
    corrupt();
    data[1][17]^=1;
    assert(!bank_restore(&d,pair,target,check) && changes()==prior);
    data[1][17]^=1;
    spare[1][0][0]^=1;
    assert(bank_read_save(&d,pair,1,check)==BANK_INVALID);
    spare[1][0][0]^=1;
    weak_copy();
    samples=0;
    d.read=unstable;
    assert(!bank_restore(&d,pair,target,check) && changes()==prior && samples==3);
    d.read=read_page;
    set_half(1,NULL);
    d.program=bad_program;
    assert(!bank_restore(&d,pair,target,check));
    assert(bank_read(&d,pair,1,check)==BANK_INVALID);
    puts("PASS stable ECC votes, no redundant writes, unstable reads and strict program checks");
}
int main(int argc,char **argv)
{
    assert(argc==3);
    static uint8_t old[BANK_SAVE_BYTES], target[BANK_SAVE_BYTES], check[BANK_SAVE_BYTES];
    load(argv[1],old,sizeof old);
    load(argv[2],target,sizeof target);
    address[0]=0x400000;
    address[1]=0x440000;
    for (unsigned n=64;n<=128;n*=2) {
        initialize(n);
        struct bank_device d;
        assert(bank_open(&d));
        d.erase=count_erase;
        d.program=count_program;
        struct bank_pair pair={{address[0],address[1]},n};
        check_recovery(d,&pair,target,check);
        initialize(n);
        for (unsigned scenario=0;scenario<3;++scenario) {
            set_half(0,scenario==1 ? old : target);
            set_half(1,scenario==2 ? NULL : scenario==1 ? old+BANK_BYTES : target+BANK_BYTES);
            memset(programmed,0,sizeof programmed);
            memset(erased_blocks,0,sizeof erased_blocks);
            assert(bank_restore(&d,&pair,target,check));
            assert(!memcmp(data,target,sizeof target));
            unsigned before=changes();
            assert(bank_restore(&d,&pair,target,check) && changes()==before);
            if (!scenario) assert(!before);
            if (scenario==2) assert(!erased_blocks[0] && !erased_blocks[1] &&
                                    !programmed[0] && programmed[1]==128);
            printf("%u pages/block %s: low %u erase %u program, high %u erase %u program, repeat 0\n",
                n,scenario==0?"unchanged":scenario==1?"changed":"high erased",
                erased_blocks[0],programmed[0],erased_blocks[1],programmed[1]);
        }
    }
}
