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
    const char *journalPath="fat:/DSYSTEM/LASTSAVE.SDB";
    std::string clear(512,0);
    put(journalPath,clear);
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
        put(journalPath,saved); scanFiles(r);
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
    for(int i=0;i<30;++i) { r.start("Boot step"); r.finish("Done"); }
    for(int i=0;i<pages;++i) {
        r.page=i;
        screen.top(r);
        screen.bottom(r);
    }
    puts("PASS bridge pages, file CRC, preserved empty and pending journals, damaged backup and truncated menu");
}
