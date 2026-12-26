#include <assert.h>
#include <sys/stat.h>
#include "../arm9/source/cheats.c"

static bool writing;
bool xulu_browser_writes(bool value) {
    bool old=writing;
    writing=value;
    return old;
}
static const char *rom="test.nds";
static const char *db="fat:/DSYSTEM/usrcheat.dat";
static void put(const char *name,const void *data,unsigned bytes) {
    FILE *f=fopen(name,"wb");
    assert(f && fwrite(data,1,bytes,f)==bytes && !fclose(f));
}
static void test_text(const char *text) { put("test.cht",text,strlen(text)); }
static void w(uint8_t *buf,unsigned i,uint32_t v) { memcpy(buf+i,&v,4); }

int main(int argc,char **argv) {
    assert(!mkdir("fat:",0700) && !mkdir("fat:/DSYSTEM",0700));
    uint8_t b[1536]={0};
    memcpy(b+12,"TEST",4);
    w(b,40,0x02000000); w(b,44,256);
    w(b,48,512); w(b,52,0x02380000); w(b,56,0x02380000); w(b,60,1024);
    const uint32_t stub[]={0xe59f1034,0xe59f0034,0xe5810000,0xe59f1030,0xe59fe030,0xe12fff11};
    memcpy(b+512+180,stub,sizeof stub);
    w(b,512+236,0x02380198); w(b,512+240,0x0380fffc); w(b,512+244,0x037f8004);
    w(b,512+408,0x023803f4); w(b,512+412,0x02380400); w(b,512+416,0x02380200);
    w(b,512+1012,0x037f8000); w(b,512+1016,500);
    put(rom,b,sizeof b);
    static struct ar_catalog c;
    assert(ar_catalog_open(rom,&c) && !ar_prepare(rom) && !ar_selected.count);
    test_text("\xef\xbb\xbf// Imported text\r\n[Test]\n02000000 00000001 // word\n");
    assert(!ar_catalog_open(rom,&c) && c.count==1 && c.item[0].supported);
    test_text("[bad]\n02000000 00000001 /oops\n");
    assert(ar_catalog_open(rom,&c));
    test_text("[Button]\r\n94000130 FFFE0000\n02001000 00000003\nD2000000 00000000\n[unsupported]\nC2000000 00000000\n");
    assert(!ar_catalog_open(rom,&c) && c.count==2 && !ar_total(&c));
    ar_toggle(&c,0); ar_toggle(&c,1);
    assert(c.item[0].enabled && !c.item[1].supported && !c.item[1].enabled);
    assert(!ar_save_choices(rom,&c) && !writing && !ar_prepare(rom));
    assert(ar_selected.count==4 && ar_selected.site==244 && ar_selected.original==0x037f8004);
    assert(!ar_catalog_open(rom,&c) && c.item[0].enabled);
    ar_native=1;
    assert(!ar_prepare(rom) && !ar_selected.count);
    assert(ar_catalog_open(rom,&c));
    put("test.dsi.cht","[Native]\nD2000000 00000000\n",sizeof("[Native]\nD2000000 00000000\n")-1);
    assert(!ar_catalog_open(rom,&c) && c.count==1 && !ar_total(&c));
    ar_toggle(&c,0);
    assert(!ar_save_choices(rom,&c) && !ar_prepare(rom) && ar_selected.count==2);
    ar_native=0;
    assert(!ar_prepare(rom) && ar_selected.count==4);
    b[30]=1; put(rom,b,sizeof b);
    assert(!ar_prepare(rom) && !ar_selected.count);
    b[30]=0; b[512+180]=0; put(rom,b,sizeof b);
    assert(ar_prepare(rom) && !ar_selected.count);
    memcpy(b+512+180,stub,sizeof stub); put(rom,b,sizeof b);
    test_text("[bad]\n02000000 1234567g\n");
    assert(ar_catalog_open(rom,&c));
    test_text("[unsafe]\n04000000 00000001\n");
    assert(!ar_catalog_open(rom,&c) && !c.item[0].supported && !ar_total(&c));
    assert(ar_prepare(rom) && !ar_selected.count);
    assert(!remove("test.cht"));
    uint8_t buf[512]={0};
    memcpy(buf,"R4 CheatCode",12);
    w(buf,256,word(b+12)); w(buf,260,~(uint32_t)crc32(0,b,512)); w(buf,264,288);
    memcpy(buf+288,"Test",5); w(buf,296,3);
    w(buf,332,0x11000002); memcpy(buf+336,"Group",6);
    for (unsigned p=344;p<384;p+=20) {
        w(buf,p,0x01000004); buf[p+4]='A'+(p-344)/20;
        w(buf,p+8,2); w(buf,p+12,0x22001000); w(buf,p+16,12);
    }
    put(db,buf,sizeof buf);
    assert(!ar_catalog_open(rom,&c) && c.count==2 && !ar_total(&c));
    ar_toggle(&c,0); ar_toggle(&c,1);
    assert(!c.item[0].enabled && c.item[1].enabled && !strcmp(c.item[1].group,"Group"));
    assert(!ar_save_choices(rom,&c) && !ar_prepare(rom) && ar_selected.count==2);
    ar_toggle(&c,1);
    assert(!ar_save_choices(rom,&c) && !ar_prepare(rom) && !ar_selected.count);
    for (unsigned i=0;i<96;i++) { memset(&c,0,sizeof c); assert(!record(buf+288,i,&c)); }
    buf[260]^=1;
    put(db,buf,sizeof buf);
    assert(ar_catalog_open(rom,&c));
    puts("PASS text, R4 IDs, exclusive groups, disabled defaults, save/reload, changed revision, truncated records");
    for(int k=1;k<argc;k++) {
        assert(profile(argv[k],&ar_selected));
        printf("PASS startup %s, literal %x\n",argv[k],ar_selected.site);
    }
}
