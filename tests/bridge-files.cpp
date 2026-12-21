#include "bridge-files.h"
#include <cassert>
#include <fstream>
#include <string>
#include <unistd.h>
using namespace bridge;
static Lite files;
static Canvas screen;
static void put(const char *name,const std::string &data) {
    std::ofstream out(name,std::ios::binary);
    out<<data;
    out.close();
    assert(out);
}
static void select(const char *name) {
    files.move(-files.count);
    for(int i=0;i<files.count;++i) {
        if (!strcmp(files.current().name,name)) return;
        files.move(1);
    }
    assert(false);
}
int main(int argc,char **argv) {
    assert(argc==2);
    std::ifstream input(argv[1],std::ios::binary);
    std::string image((std::istreambuf_iterator<char>(input)),{});
    assert(image.size()>0x4000);
    assert(!mkdir("fat:",0777));
    for (int i=0;i<35;i++) {
        auto dir="fat:/Folder"+std::to_string(i);
        assert(!mkdir(dir.c_str(),0777));
    }
    assert(files.root() && files.count==35 && !files.parent());
    files.move(30);
    assert(!files.open(false) && !files.count);
    assert(files.parent() && files.selected==30 && !strcmp(files.folder,"fat:/"));
    assert(!files.open(false));
    std::string path=files.folder;
    put((path+"tool.NDS").c_str(),image);
    put((path+"stock.dat").c_str(),image);
    put((path+"short.nds").c_str(),image.substr(0,512));
    image[0x15f]^=1;
    put((path+"damaged.nds").c_str(),image);
    image[0x15f]^=1; // Compare the checksum with the intact tool.
    assert(files.scan(0) && files.count==4);
    for(auto f:{"stock.dat","short.nds","damaged.nds"}) {
        select(f);assert(!files.open(false) && !files.confirm);
    }
    select("tool.NDS");
    files.inspect([](unsigned) { return false; });
    assert(!strcmp(files.notice,"Check cancelled"));
    files.inspect(nullptr);
    char crc[32];
    snprintf(crc,sizeof crc,"CRC32  %08lX",crc32(0,(const Bytef*)image.data(),image.size()));
    assert(!strcmp(files.notice,crc));
    assert(!files.open(true) && !files.confirm);
    assert(!files.open(false) && files.confirm);
    files.draw(screen,true);files.draw(screen,false);
    assert(files.parent() && !files.confirm && files.folder==path);
    assert(!files.open(false) && files.open(false));
    assert(files.path==path+"tool.NDS");
    assert(!unlink(files.path) && !files.open(false) && !files.confirm);
    assert(!files.join("../test") && !files.join("sd:/bad") && !files.join(std::string(600,'a').c_str()));
    assert(files.parent() && files.selected==30);
    auto entry=files.current();
    assert(files.join(entry.name));
    std::string gone=files.path;
    assert(!rename(gone.c_str(),"fat:/Moved"));
    assert(!files.open(false) && !strcmp(files.folder,"fat:/") && files.selected==30);
    puts("PASS Lite paging, parent cursor, confirmation, save lock, short, damaged and moved files");
}
