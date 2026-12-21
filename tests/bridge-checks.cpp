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
    assert(argc==3);
    Report r{};
    r.reason="Scan complete";
    assert(!mkdir("fat:",0777) && !mkdir("fat:/DSYSTEM",0777));
    scanFiles(r);
    assert(!strcmp(r.data[Files][5].value,"Missing"));
    auto image=read(argv[1]), stockFile=read(argv[2]);
    put("fat:/xmenu.dat",image);
    put("fat:/DSYSTEM/XMENU.BAK",stockFile);
    assert(identifyMenu()==FileMenu::Xulu);
    put("fat:/boot.nds","");
    assert(!mkdir("fat:/udisk.nds",0777));
    put("fat:/autorun3.nds","test");
    scanFiles(r);
    assert(r.data[Files][0].color==coral && r.data[Files][1].color==coral);
    assert(!strcmp(r.data[Files][2].value,"Absent"));
    assert(!strcmp(r.data[Files][4].value,"4 B"));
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
        assert(!unlink(path.c_str()));
    }
    std::string clear(512,0);
    put(journalPath,clear); assert(journal(r));
    scanFiles(r);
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
        assert(!strcmp(r.data[Saves][4].value,banked?"Banked pending":"Pending"));
        assert(!strcmp(r.data[Saves][5].value,"World.SAV") && read(journalPath)==saved);
    }
    put(journalPath,"bad");
    stockFile[0x891d8]^=1;
    put("fat:/DSYSTEM/XMENU.BAK",stockFile);
    put("fat:/xmenu.dat",image.substr(0,1200));
    scanFiles(r);
    assert(r.data[Saves][1].color==coral && r.data[Saves][4].color==coral);
    assert(!r.data[Saves][5].key && identifyMenu()==FileMenu::Invalid);
    assert(read(journalPath)=="bad" && read("fat:/DSYSTEM/XMENU.BAK")==stockFile);
    assert(r.data[Files][5].color==coral);
    assert(!strcmp(r.data[Files][5].value,"Invalid"));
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
            assert(screen.pixels[(36+20*i)*256+9]==cyan);
            assert(ui::measure(choices[i].title)<=153);
            assert(ui::measure(choices[i].first)<=224 && ui::measure(choices[i].second)<=224);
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
