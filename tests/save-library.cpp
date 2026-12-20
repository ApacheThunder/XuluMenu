#include "save-library.h"
#include <cassert>
#include <fstream>
#include <string>
using namespace saves;
using std::string;

static string readAll(const string &path) {
    std::ifstream f(path,std::ios::binary);
    assert(f);
    return string(std::istreambuf_iterator<char>(f),{});
}
static void put(const string &path,const string &data) {
    std::ofstream f(path,std::ios::binary);
    f.write(data.data(),data.size()); f.close(); assert(f);
}
static int fault;
static Library game;
static const time_t now=1797700000;
static Item files[64];

extern "C" int __real_rename(const char *,const char *);
extern "C" int __wrap_rename(const char *a,const char *b) {
    if (!strcmp(a,game.stage)) {
        if (fault==1 || fault==3) { errno=EIO; return -1; }
        if (fault==2) assert(!truncate(a,7));
    }
    if (fault==3 && !strcmp(a,game.old)) { errno=EIO;return -1; }
    return __real_rename(a,b);
}
extern "C" int __real_fsync(int);
extern "C" int __wrap_fsync(int fd) {
    if (fault==4) {errno=EIO;return -1;}
    return __real_fsync(fd);
}

int main(int argc,char **argv) {
    assert(!mkdir("fat:",0700) || errno==EEXIST);
    assert(!mkdir("fat:/dsystem",0700) || errno==EEXIST);
    uint8_t h[0x160]={};
    memcpy(h+12,"TEST",4);h[18]=2;
    Library dsi,other;
    assert(game.init("fat:/Game.nds",h,false,2));
    assert(game.backup(now));
    assert(dsi.init("fat:/Game.nds",h,true,2));
    assert(other.init("fat:/Other.nds",h,false,2));
    assert(strcmp(game.folder,dsi.folder) && strcmp(game.folder,other.folder));
    assert(!strcmp(game.live,"fat:/Game.SAV") && !strcmp(dsi.live,"fat:/Game.dsi.SAV"));
    assert(!other.init("fat:/../Game.nds",h,false,2));
    assert(!other.init("fat:/Game.nds",h,true,4));
    string first(262161,'a'),second(262161,'b');
    put(game.live,first);put(dsi.live,"dsi");
    assert(game.backup(0));
    assert(!game.backup(now) && !game.backup(now));
    assert(game.list(files,64)==2 && strcmp(files[0].leaf,files[1].leaf));
    Item selected=files[1];
    const string copy=string(game.folder)+"/"+selected.leaf;
    assert(readAll(copy)==first);
    put(game.live,second);
    assert(!game.restore(selected,now) && readAll(game.live)==first && readAll(dsi.live)=="dsi");
    assert(game.list(files,64)==3 && readAll(string(game.folder)+"/"+files[0].leaf)==second);
    Item rollback=files[0];
    assert(!game.restore(rollback,now+1) && readAll(game.live)==second);
    assert(!dsi.backup(now) && dsi.list(files,64)==1);
    put(string(dsi.folder)+"/"+selected.leaf,first);
    assert(dsi.restore(selected,now+2) && readAll(dsi.live)=="dsi");
    puts("PASS same-second backups, full tail, restore, undo, DS and DSi isolation");
    for (auto path:{journal,"fat:/dsystem/lastsave.sdb.xulu-old","fat:/dsystem/lastsave.sdb.xulu-new",
                    (const char*)game.stage,(const char*)game.old}) {
        put(path,"pending");
        assert(game.backup(now) && game.restore(selected,now) && readAll(path)=="pending");
        assert(!unlink(path));
    }
    put(journal,string(512,0));
    assert(game.clean() && !unlink(journal));
    put(copy,string(first.size(),'z'));
    assert(game.restore(selected,now) && readAll(game.live)==second);
    put(copy,first);
    for (fault=1;fault<=4;fault++) {
        assert(game.restore(selected,now+fault+3));
        if (fault==3) {
            assert(absent(game.live) && readAll(game.old)==second && !game.clean());
            assert(!__real_rename(game.old,game.live) && !unlink(game.stage));
        }
        assert(readAll(game.live)==second && readAll(copy)==first && game.clean());
    }
    fault=0;
    assert(!unlink(game.live) && !game.restore(selected,now) && readAll(game.live)==first);
    puts("PASS pending records, conflict stops, corrupt backup, rename, torn data, failed rollback, sync failure and missing live save");
    for(int i=1;i<argc;i++) {
        memcpy(h+12,i==1?"ADAE":"YC2P",4);
        const string bytes=readAll(argv[i]);
        assert(game.init("fat:/Bank.nds",h,false,4));
        put(game.live,bytes);
        assert(!game.backup(now) && game.list(files,64)==1);
        put(game.live,string(524288,'b'));
        assert(!game.restore(files[0],now+1) && readAll(game.live)==bytes);
        puts(i==1?"PASS Diamond captured image":"PASS SimCity captured image");
    }
}
