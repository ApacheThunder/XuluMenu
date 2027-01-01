// Run in a temporary directory with the built file menu and stock reference.
#include "bridge-checks.h"
#include <cassert>
#include <unistd.h>
#include <fstream>
#include <string>
using namespace bridge;
static std::string read(const char *path) {
    std::ifstream in(path,std::ios::binary); assert(in);
    return {std::istreambuf_iterator<char>(in),{}};
}
static void put(const char *file,const std::string &data) {
    std::ofstream f(file,std::ios::binary); f<<data; f.close(); assert(f);
}
static Canvas screen;
int main(int argc,char **argv) {
    assert(argc>=3);
    Report r{};
    {
        Report demo{};
        demo.failed=true;
        demo.reason="N-Card filesystem did not mount";
        assert(ui::measure(demo.reason)>144 && ui::measure(demo.reason)<=240);
        screen.bottom(demo);
        static Canvas expected;
        expected.base();
        expected.text(8,4,240,demo.reason,coral);
        assert(!memcmp(screen.pixels,expected.pixels,20*256*sizeof(Pixel)));
        assert(ui::measure("Left/Right Scroll   L/R Page   B Back")<=246);
        demo.details=true;
        demo.page=Messages;
        const char *message="Save read failed at offset 12345678. Check your backup.";
        for (int i=0;i<rows;++i) demo.set(Messages,i,"",message,amber);
        int total=screen.reportLines(demo,false);
        assert(total>rows);
        for (int i=0;i<=total-rows;++i) { demo.firstLine=i; screen.top(demo); screen.bottom(demo); }
        demo.firstLine=0;
        demo.page=System;
        demo.set(System,0,"Filesystem","N-Card filesystem did not mount");
        assert(screen.reportLines(demo,false)==2);
        const char *s="WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW";
        std::string original=s,joined;
        while (*s) {
            char part[64];
            s=takeLine(s,part,224);
            assert(*part && ui::measure(part)<=224);
            joined+=part;
        }
        assert(joined==original);
        puts("PASS complete mount error, wrapping, scrolling and long tokens");
    }
    r.reason="Scan complete";
    auto check=[&](int page,const char *why,Severity level,bool full=true) {
        r.summarize(full);
        if (r.page!=page || strcmp(r.reason,why)) fprintf(stderr,"Expected %s, got %s\n",why,r.reason);
        assert(r.page==page && !strcmp(r.reason,why));
        assert(r.failed==(level==Severity::Error));
        assert(r.warning==(level==Severity::Notice || level==Severity::Warning));
        assert(ui::measure(r.reason)<=240);
    };
    assert(!mkdir("fat:",0777) && !mkdir("fat:/DSYSTEM",0777));
    scanFiles(r);
    assert(!strcmp(r.data[Files][5].value,"Missing"));
    auto image=read(argv[1]), stockFile=read(argv[2]);
    for (int i=3; i<argc; ++i) {
        auto archived=read(argv[i]);
        put("fat:/xmenu.dat",archived);
        if (strstr(argv[i],"/short-")) {
            assert(stockMenuCheck("fat:/xmenu.dat"));
            continue;
        }
        assert(!stockMenuCheck("fat:/xmenu.dat"));
        put("fat:/autorun1.nds","priority");
        assert(stockMenuCheck("fat:/xmenu.dat"));
        assert(!unlink("fat:/autorun1.nds"));
        archived[0x8000]^=1;
        put("fat:/xmenu.dat",archived);
        assert(!stockMenuCheck("fat:/xmenu.dat"));
        archived[0x15e]^=1;
        put("fat:/xmenu.dat",archived);
        assert(stockMenuCheck("fat:/xmenu.dat"));
    }
    if (argc>3) printf("PASS %d archive menus, overrides and changed bytes\n",argc-3);
    put("fat:/xmenu.dat",image);
    put("fat:/DSYSTEM/XMENU.BAK",stockFile);
    assert(identifyMenu()==FileMenu::Xulu);
    put("fat:/DSYSTEM/SYSTEM.SDB","data");
    put("fat:/DSYSTEM/SAVETYPE.SDB","data");
    scanFiles(r);
    check(Files,"Scan complete",Severity::Clear);
    assert(!unlink("fat:/xmenu.dat"));
    scanFiles(r);
    check(Files,"Missing xmenu.dat",Severity::Warning);
    put("fat:/xmenu.dat",stockFile);
    assert(!stockMenuCheck("fat:/xmenu.dat"));
    put("fat:/autorun2.nds","test");
    assert(stockMenuCheck("fat:/xmenu.dat"));
    assert(!unlink("fat:/autorun2.nds"));
    put("fat:/xmenu.dat",stockFile.substr(0,stockFile.size()-1)+char(stockFile.back()^1));
    assert(!stockMenuCheck("fat:/xmenu.dat"));
    put("fat:/xmenu.dat",stockFile+std::string(512,'Z'));
    assert(!stockMenuCheck("fat:/xmenu.dat"));
    // Section overlap and invalid entry points still fail with a valid header CRC.
    for (int offset : {0x24,0x30,0x34,0x3c,0x80}) {
        std::string bad=stockFile;
        memset(&bad[offset],offset==0x30 ? 0 : 0xff,4);
        uint16_t crc=0xffff;
        for (int j=0;j<0x15e;++j) {
            crc^=uint8_t(bad[j]);
            for (int k=0;k<8;++k) crc=(crc>>1)^((crc&1)?0xa001:0);
        }
        bad[0x15e]=char(crc);
        bad[0x15f]=char(crc>>8);
        put("fat:/xmenu.dat",bad);
        assert(stockMenuCheck("fat:/xmenu.dat"));
    }
    put("fat:/xmenu.dat",stockFile.substr(0,0x4000));
    assert(stockMenuCheck("fat:/xmenu.dat"));
    put("fat:/xmenu.dat",stockFile);
    scanFiles(r);
    check(Files,"Scan complete",Severity::Clear);
    put("fat:/xmenu.dat",image);
    put("fat:/boot.nds","");
    assert(!mkdir("fat:/udisk.nds",0777));
    put("fat:/autorun3.nds","test");
    scanFiles(r);
    assert(r.data[Files][0].color==coral && r.data[Files][1].color==coral);
    assert(!strcmp(r.data[Files][2].value,"Absent"));
    assert(!strcmp(r.data[Files][4].value,"4 B"));
    check(Files,"Invalid boot file",Severity::Error);
    assert(!unlink("fat:/boot.nds") && !rmdir("fat:/udisk.nds"));
    assert(!unlink("fat:/autorun3.nds"));
    scanFiles(r);
    assert(!strcmp(r.data[Files][4].value,"Absent"));
    for (auto path:bootFiles) assert(ui::measure(path+5)<=111);
    const char *journalPath="fat:/DSYSTEM/LASTSAVE.SDB";
    assert(journal(r));
    for (auto suffix:{".xulu-new",".xulu-old"}) {
        std::string path=std::string(journalPath)+suffix;
        put(path.c_str(),"transaction");
        assert(!journal(r) && read(path.c_str())=="transaction");
        scanFiles(r);
        check(Saves,"Check save journal",Severity::Error);
        assert(!unlink(path.c_str()));
    }
    std::string clear(512,0);
    put(journalPath,clear); assert(journal(r));
    scanFiles(r);
    check(Files,"Scan complete",Severity::Clear);
    assert(read(journalPath)==clear && !strcmp(r.data[Saves][4].value,"Clear"));
    assert(!strcmp(r.data[Saves][1].value,"3 CRCs OK"));
    char sum[16];
    snprintf(sum,sizeof(sum),"%08lX",(unsigned long)crc32(0,(const Bytef*)image.data(),image.size()));
    assert(!strcmp(sum,r.data[Files][6].value));
    uint8_t record[XULU_SAVE_RECORD_BYTES];
    for (bool banked:{true,false}) {
        auto n=(banked?xulu_bank_record:xulu_stock_save_record)("/TEST/World.SAV",record);
        assert(n>0);
        std::string saved((char*)record,n);
        put(journalPath,saved); assert(!journal(r)); scanFiles(r);
        check(Saves,"Save pending",Severity::Notice);
        assert(!strcmp(r.data[Saves][4].value,banked?"Banked pending":"Pending"));
        assert(!strcmp(r.data[Saves][5].value,"World.SAV") && read(journalPath)==saved);
    }
    put(journalPath,"bad");
    stockFile[0x891d8]^=1;
    put("fat:/DSYSTEM/XMENU.BAK",stockFile);
    put("fat:/xmenu.dat",image.substr(0,1200));
    scanFiles(r);
    assert(r.data[Saves][1].color==amber && r.data[Saves][4].color==coral);
    assert(!r.data[Saves][5].key && identifyMenu()==FileMenu::Invalid);
    assert(read(journalPath)=="bad" && read("fat:/DSYSTEM/XMENU.BAK")==stockFile);
    assert(r.data[Files][5].color==coral);
    assert(!strcmp(r.data[Files][5].value,"Invalid"));
    check(Saves,"Check save journal",Severity::Error);
    put(journalPath,clear);
    scanFiles(r);
    check(Files,"Check xmenu.dat",Severity::Error);
    put("fat:/xmenu.dat",image);
    scanFiles(r);
    check(Saves,"Check XMENU.BAK",Severity::Warning);
    assert(!unlink("fat:/DSYSTEM/XMENU.BAK"));
    scanFiles(r);
    check(Files,"Scan complete",Severity::Clear);
    put("fat:/xmenu.dat",image.substr(0,1200));
    stockFile[0x891d8]^=1;
    put("fat:/DSYSTEM/XMENU.BAK",stockFile);
    scanFiles(r);
    check(Files,"Check xmenu.dat",Severity::Error);
    r.selected=SaveStatus;
    check(Saves,"Check complete",Severity::Clear,false);
    r.selected=Storage;
    check(System,"Check xmenu.dat",Severity::Error,false);
    put("fat:/xmenu.dat",image);
    scanFiles(r);
    r.flag(System,Severity::Warning,"Space unavailable");
    check(System,"Space unavailable",Severity::Warning);
    r.flag(Tools,Severity::Error,"Check built-in tools");
    check(Tools,"Check built-in tools",Severity::Error);
    check(System,"Space unavailable",Severity::Warning,false);
    r.details=true;
    r.page=System;
    screen.top(r);
    assert(screen.pixels[36*256+181+Tools*11]==coral);
    assert(screen.pixels[36*256+181+System*11]==cyan);
    r.findings[Tools]={};
    screen.top(r);
    assert(screen.pixels[36*256+181+Tools*11]==rule);
    puts("PASS scan priorities, pending saves, optional files, quick pages, markers and rescan");
    for(int i=0;i<30;++i) { r.start("Boot step"); r.finish("Done"); }
    for(int i=0;i<pages;++i) {
        r.details=true; r.page=i;
        screen.top(r);
        screen.bottom(r);
    }
    assert(ui::measure("No Slot-2")<=66 && ui::measure("Y  Verbose off")<=92);
    r.details=false;
    for (int i=0;i<ActionCount;++i) {
        r.selected=i;
        for (bool preview:{false,true}) {
            r.preview=preview;
            screen.top(r);screen.bottom(r);
            assert(screen.pixels[(32+18*i)*256+9]==cyan);
            assert(ui::measure(choices[i].title)<=153);
            assert(ui::measure(choices[i].first)<=224 && ui::measure(choices[i].second)<=224);
            assert(ui::measure(choices[i].hint)<=224);
        }
    }
    r.busy=true;
    r.reason="Files and saves";
    for (unsigned stage=1;stage<=6;++stage) {
        r.scanStage=stage;
        screen.bottom(r);
        for (unsigned i=1;i<=6;++i)
            assert(screen.pixels[110*256+32+(i-1)*34]==(i<stage?lime:i==stage?cyan:rule));
    }
    r.scanStage=0;
    r.busy=false;
    screen.bottom(r);
    assert(screen.pixels[110*256+202]!=lime);
    puts("PASS bridge pages, file CRC, preserved empty and pending journals, damaged backup and truncated menu");
}
