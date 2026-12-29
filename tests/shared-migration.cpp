#include "share-save.h"
#include <cassert>
#include <fstream>
#include <string>
using namespace saves;
using std::string;
static const char *game="fat:/Black 2.nds";
static const char *ds="fat:/Black 2.SAV";
static const char *dsi="fat:/Black 2.dsi.SAV";
static Pick choice;
static int fault;
static unsigned prompts;
static void put(const char *name,const string &content) {
    std::ofstream out(name,std::ios::binary); out<<content; out.close(); assert(out);
}
static string get(const char *name) {
    std::ifstream in(name,std::ios::binary); assert(in);
    return {std::istreambuf_iterator<char>(in),{}};
}
extern "C" int __real_rename(const char *,const char *);
extern "C" int __wrap_rename(const char *a,const char *b) {
    if (fault==1 && !strcmp(b,ds) && strstr(a,".xulu-new")) { errno=EIO; return -1; }
    return __real_rename(a,b);
}
extern "C" int __real_fsync(int);
extern "C" int __wrap_fsync(int fd) {
    if (fault==2) {errno=EIO;return -1;}
    return __real_fsync(fd);
}
static Pick ask(const char *rom,const struct stat *prior,const struct stat &,bool equal) {
    assert(!strcmp(rom,game));
    ++prompts;
    if (fault==3) put(journal,"other");
    if (fault==4) put(dsi,"changed");
    if (equal) assert(prior);
    return choice;
}
int main() {
    assert(!mkdir("fat:",0777) && !mkdir("fat:/dsystem",0777));
    uint8_t h[0x160]={};
    h[18]=2;memcpy(h+12,"IREO",4);
    put(game,"x");assert(!truncate(game,0x20000000));
    const string old(524288,'D'), newer(524288,'T');
    bool cancelled;
    auto run=[&](unsigned type=4){return share(game,h,type,ask,1797700000,cancelled);};
    assert(!run() && !prompts);
    put(ds,old);assert(!run() && !prompts);
    put(dsi,newer);choice=Pick::Cancel;
    assert(!run() && cancelled && get(ds)==old && get(dsi)==newer);
    assert(absent(base));
    choice=Pick::DSi;
    put(journal,"pending"); assert(run() && !unlink(journal));
    put("fat:/Black 2.dsi.nds","alias");assert(run() && !unlink("fat:/Black 2.dsi.nds"));
    put("fat:/Black 2.SAV.xulu-old","interrupted");assert(run() && !unlink("fat:/Black 2.SAV.xulu-old"));
    put(dsi,"short"); assert(run() && get(ds)==old);put(dsi,newer);
    for (fault=1;fault<=4;fault++) {
        assert(run());
        if (fault==3) assert(!unlink(journal));
        if (fault==4) put(dsi,newer);
        assert(get(ds)==old && get(dsi)==newer);
    }
    fault=0;
    assert(!run() && get(ds)==newer && absent(dsi));
    Library before{},native{},shared{};
    assert(before.init(game,h,false,4) && native.init(game,h,true,4) && shared.init(game,h,true,4,true));
    assert(!strcmp(before.live,shared.live) && !strcmp(before.folder,shared.folder));
    Item items[16];
    for (auto lib:{&before,&native}) {
        int count=lib->list(items,16);
        assert(count>0);
        auto path=string(lib->folder)+"/"+items[0].leaf;
        assert(get(path.c_str())==(lib==&before?old:newer));
    }
    unsigned prior=prompts;
    assert(!run() && prompts==prior);
    put(dsi,old);choice=Pick::DS;assert(!run() && get(ds)==newer && absent(dsi));
    put(dsi,newer);assert(!run() && get(ds)==newer && absent(dsi));
    assert(!unlink(ds));put(dsi,newer);choice=Pick::DSi;
    assert(!run() && get(ds)==newer && absent(dsi));
    h[18]=3;assert(run());h[18]=2;h[0x96]=1;assert(run());h[0x96]=0;
    put(dsi,"ordinary");assert(!run(2) && get(ds)=="ordinary" && absent(dsi));
    puts("PASS conflict choice, two verified backups, cancel, changed files, failed rename, sync failure, aliases, DSi-only exclusion and shared library");
}
