#define main stock_tests
#include "../tests/native-retail-slot.c"
#undef main
static uint32_t pair[32768];
static bool interrupt_second(void *ctx,uint32_t at,const uint32_t *data) {
    if(card.writes==35) return false;
    return program_page(ctx,at,data);
}
int main(void) {
    const struct xulu_slot_io io={NULL,read_page,program_page,erase_block};
    for(unsigned size=0x20000;size<=0x40000;size*=2){
        start(size);
        card.data[0][0]=0xdeadbeef;
        for(unsigned k=0;k<10;k++){
            uint32_t slots[2],again[2];
            for(unsigned j=0;j<32768;j++)pair[j]=0x1000000+(j+k)*0x4000;
            assert(xulu_publish_pair(&io,size,0x1000000,0x80000000,pair,slots)==XULU_SLOT_OK);
            assert(slots[0]!=slots[1] && slots[0]!=BASE && slots[1]!=BASE);
            for(unsigned j=0;j<2;j++)
                assert(!memcmp(card.data[page_at(slots[j])],pair+j*16384,65536));
            unsigned writes=card.writes,erases=card.erases;
            assert(xulu_publish_pair(&io,size,0x1000000,0x80000000,pair,again)==XULU_SLOT_OK);
            assert(!memcmp(again,slots,sizeof slots) && card.writes==writes && card.erases==erases);
            assert(card.data[0][0]==0xdeadbeef);
        }
        start(size);
        for(unsigned i=size;i<0x100000;i+=size)card.spare[i/2048][0]=0xffffff00;
        uint32_t out[2]={1,1};
        if(size==0x40000)card.spare[0][0]=0xffffff00;
        assert(xulu_publish_pair(&io,size,0x1000000,0x80000000,pair,out)==XULU_SLOT_UNKNOWN_CONTENT);
        assert(!out[0]&&!out[1]&&!card.writes&&!card.erases);
        start(size);
        const struct xulu_slot_io broken={NULL,read_page,interrupt_second,erase_block};
        assert(xulu_publish_pair(&broken,size,0x1000000,0x80000000,pair,out)==XULU_SLOT_PROGRAM);
        assert(!out[0] && !out[1] && card.writes==35);
        assert(xulu_publish_pair(&io,size,0x1000000,0x80000000,pair,out)==XULU_SLOT_OK);
        assert(out[0]==BASE && out[1]!=BASE && card.writes==67);
        start(size);
        card.partial_erase=true;
        assert(xulu_publish_pair(&io,size,0x1000000,0x80000000,pair,out)==XULU_SLOT_ERASE_NOT_BLANK);
        assert(!out[0]&&!out[1]&&!card.writes);
    }
    // One game-table block remains. All other blocks have main data
    // and non-erased spare bytes on each page, as in the MapProbe9 report.
    start(0x40000);
    for(unsigned j=128;j<PAGES;j++){
        card.data[j][0]=0x12340000+j;
        card.spare[j][0]=0x1604+j;
    }
    uint32_t slots[2]={0};
    static uint32_t saved[384][WORDS],tags[384][16];
    memcpy(saved,card.data+128,sizeof saved);
    memcpy(tags,card.spare+128,sizeof tags);
    card.data[33][0]=0;
    assert(xulu_publish_pair(&io,0x40000,0x1000000,0x80000000,pair,slots)==XULU_SLOT_UNKNOWN_CONTENT);
    assert(!card.erases);
    card.data[33][0]=UINT32_MAX;
    const struct xulu_slot_io broken={NULL,read_page,interrupt_second,erase_block};
    assert(xulu_publish_pair(&broken,0x40000,0x1000000,0x80000000,pair,slots)==XULU_SLOT_PROGRAM);
    assert(!slots[0] && !slots[1] && card.erases==1 && card.writes==35);
    for(unsigned j=0;j<2;j++){
        assert(xulu_publish_pair(&io,0x40000,0x1000000,0x80000000,pair,slots)==XULU_SLOT_OK);
        assert(slots[0]==BASE && slots[1]==BASE+0x20000);
        assert(card.erases==2 && card.writes==99);
        assert(!memcmp(card.data,pair,65536) && !memcmp(card.data+64,pair+16384,65536));
    }
    card.spare[0][1]=0;
    assert(xulu_publish_pair(&io,0x40000,0x1000000,0x80000000,pair,slots)==XULU_SLOT_UNKNOWN_CONTENT);
    assert(!slots[0]&&!slots[1]&&card.erases==2);
    assert(!memcmp(saved,card.data+128,sizeof saved) && !memcmp(tags,card.spare+128,sizeof tags));
    puts("PASS shared layout, interrupted write, retry, second boot, protected neighbors");
    puts("PASS pair selection, reuse, recycling, protected blocks, exhaustion, interrupted second map, recovery and erase failures");
}
