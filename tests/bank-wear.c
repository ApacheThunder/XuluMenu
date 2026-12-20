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
