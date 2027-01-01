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

static void w(uint8_t *buf,unsigned i,uint32_t v) { memcpy(buf+i,&v,4); }

static void extended_profile(void) {
    static uint8_t image[512+0x2af18];
    uint8_t *a=image+512;
    const uint32_t stub[]={0xe59f1078,0xe59f0078,0xe5810000,0xe59f1074,0xe4910004};
    const uint32_t irq[]={0x02380600,0x02fffdf6,0x0380fffc,0x037fbdb0};
    const uint32_t desc[]={0x023aaef8,0x023aaf18,0x02380670};
    const uint32_t reloc[]={0x037f8000,0x11fb4,0x03809950,0x2a40,
                            0x02fe0000,0x188d4,0x02ff8514,0x2944};
    w(image,40,0x02000000); w(image,48,512); w(image,52,0x02380000);
    w(image,56,0x02380000); w(image,60,0x2af18);
    memcpy(a+0x120,stub,sizeof stub); memcpy(a+0x198,irq,sizeof irq);
    memcpy(a+0x600,desc,sizeof desc); memcpy(a+0x2aef8,reloc,sizeof reloc);
    struct ar_list list={0};
    put(rom,image,sizeof image);
    assert(!profile(rom,&list));
    ar_native=1;
    assert(profile(rom,&list) && list.site==0x1a4 && list.original==irq[3]);
    put(rom,image,sizeof image-1);
    assert(!profile(rom,&list));
    a[0x198]^=4;
    put(rom,image,sizeof image);
    assert(!profile(rom,&list));
    a[0x198]^=4;
    w(a,0x2af14,0x3000);
    put(rom,image,sizeof image);
    assert(!profile(rom,&list));
    ar_native=0;
}

int main(int argc,char **argv) {
    assert(!mkdir("fat:",0700) && !mkdir("fat:/DSYSTEM",0700));
    extended_profile();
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
    uint32_t runtime[]={0x52001234,42,0x02001238,11,0xd2000000,0};
    const uint8_t *payload=(const uint8_t *)runtime;
    ar_native=0;
    assert(ar_runtime_data(rom,payload,sizeof runtime) && ar_selected.count==3);
    assert(!ar_runtime_data(rom,payload,sizeof runtime) && ar_selected.count==3);
    ar_selected.count=0;
    assert(!ar_runtime_data(rom,payload,sizeof runtime-1));
    assert(!ar_runtime_data(rom,payload,sizeof runtime-8));
    assert(!ar_runtime_data(rom,payload+8,sizeof runtime-8));
    ar_native=1;
    assert(!ar_runtime_data(rom,payload,sizeof runtime));
    ar_native=0;
    const uint32_t invalid[]={0xe2001000,0x04000000,0x02380000,0x02000001,0xd6000000};
    for (unsigned i=0;i<sizeof invalid/sizeof *invalid;i++) {
        runtime[2]=invalid[i];
        assert(!ar_runtime_data(rom,payload,sizeof runtime) && !ar_selected.count);
    }
    puts("PASS conditional runtime records, termination, user priority and range checks");
    if (getenv("TEST_RUNTIME_PACK")) {
        for (int i=1; i<argc; i++) {
            uint8_t data[1024];
            FILE *in=fopen(argv[i],"rb");
            assert(in);
            size_t n=fread(data,1,sizeof data,in);
            assert(feof(in) && !ferror(in) && !fclose(in));
            ar_selected.count=0;
            assert(ar_runtime_data(rom,data,n) && ar_selected.count==4);
        }
        puts("PASS exact conditional records against synthetic SDK layout");
        return 0;
    }
    static struct ar_catalog c;
    assert(ar_catalog_open(rom,&c) && !ar_prepare(rom) && !ar_selected.count);
    // A stale sidecar must not override the shared database.
    put("test.cht","bad",3);
    put("test.dsi.cht","bad",3);
    b[18]=2;
    put(rom,b,sizeof b);
    const char *other="other.nds";
    uint8_t b2[sizeof b];
    memcpy(b2,b,sizeof b);
    memcpy(b2+12,"NEXT",4);
    put(other,b2,sizeof b2);
    uint8_t buf[512]={0};
    memcpy(buf,"R4 CheatCode",12);
    w(buf,256,word(b+12)); w(buf,260,~(uint32_t)crc32(0,b,512)); w(buf,264,288);
    memcpy(buf+288,"Test",5); w(buf,296,3);
    w(buf,332,0x11000002); memcpy(buf+336,"Group",6);
    for (unsigned p=344;p<384;p+=20) {
        w(buf,p,0x01000004); buf[p+4]='A'+(p-344)/20;
        w(buf,p+8,2); w(buf,p+12,0x22001000); w(buf,p+16,12);
    }
    // Two records, a terminating index row, and independent selections.
    memmove(buf+304,buf+288,96);
    w(buf,264,304);
    w(buf,272,word(b2+12)); w(buf,276,~(uint32_t)crc32(0,b2,512)); w(buf,280,400);
    memset(buf+288,0,16);
    memcpy(buf+400,buf+304,96);
    buf[400+60]='C';
    put(db,buf,sizeof buf);
    assert(!ar_catalog_open(rom,&c) && c.count==2 && !ar_total(&c));
    ar_toggle(&c,0); ar_toggle(&c,1);
    assert(!c.item[0].enabled && c.item[1].enabled && !strcmp(c.item[1].group,"Group"));
    assert(!ar_save_choices(rom,&c) && !writing && !ar_prepare(rom) && ar_selected.count==2);
    assert(!ar_catalog_open(other,&c) && !ar_total(&c) && c.item[0].title[0]=='C');
    ar_toggle(&c,0);
    assert(!ar_save_choices(other,&c));
    assert(!ar_catalog_open(rom,&c) && !c.item[0].enabled && c.item[1].enabled);
    ar_native=1;
    assert(!ar_catalog_open(rom,&c) && !ar_total(&c));
    ar_toggle(&c,0);
    assert(!ar_save_choices(rom,&c) && !ar_prepare(rom) && ar_selected.count==2);
    assert(!ar_catalog_open(other,&c) && !ar_total(&c));
    assert(!ar_catalog_open(rom,&c) && c.item[0].enabled && !c.item[1].enabled);
    ar_native=0;
    assert(!ar_catalog_open(rom,&c) && !c.item[0].enabled && c.item[1].enabled);
    ar_toggle(&c,1);
    assert(!ar_save_choices(rom,&c) && !ar_prepare(rom) && !ar_selected.count);
    assert(!ar_catalog_open(other,&c) && c.item[0].enabled);
    uint8_t check[sizeof buf];
    FILE *f=fopen(db,"rb");
    assert(f && fread(check,1,sizeof check,f)==sizeof check && fgetc(f)==EOF && !fclose(f));
    assert(!memcmp(buf,check,sizeof buf));
    const char *alias="fat:/DSYSTEM/usercheat.dat";
    assert(!rename(db,alias));
    put(db,"bad",3);
    assert(!ar_catalog_open(other,&c) && c.item[0].enabled);
    b2[30]=1; put(other,b2,sizeof b2);
    assert(ar_catalog_open(other,&c) && !ar_prepare(other) && !ar_selected.count);
    b2[30]=0; b2[512+180]=0; put(other,b2,sizeof b2);
    assert(ar_prepare(other) && !ar_selected.count);
    memcpy(b2+512+180,stub,sizeof stub); put(other,b2,sizeof b2);
    buf[460]='D'; put(alias,buf,sizeof buf);
    assert(!ar_catalog_open(other,&c) && !ar_total(&c));
    assert(ar_prepare(other) && !ar_selected.count);
    w(buf,400+68,0x04000000); put(alias,buf,sizeof buf);
    assert(!ar_catalog_open(other,&c) && !c.item[0].supported);
    assert(c.item[0].reason && strstr(c.item[0].reason,"RAM") && c.item[0].folder==1);
    assert(!c.item[1].reason && c.item[1].folder==1);
    ar_toggle(&c,0);
    assert(!c.item[0].enabled);
    for (unsigned i=0;i<96;i++) { memset(&c,0,sizeof c); assert(!record(buf+304,i,&c)); }
    buf[260]^=1; put(alias,buf,sizeof buf);
    assert(ar_catalog_open(rom,&c));
    puts("PASS both R4 names, title and mode isolation, read-only database, exclusive groups, edits, revisions and bad records");
    for(int k=1;k<argc;k++) {
        assert(profile(argv[k],&ar_selected));
        printf("PASS startup %s, literal %x\n",argv[k],ar_selected.site);
    }
}
