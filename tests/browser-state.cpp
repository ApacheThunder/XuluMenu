// Run in an empty temporary directory with a mock fat: volume.
#include "browser-state.h"
#include <cassert>
#include <cstdio>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
using namespace browser;

static std::string readFile(const char *name) {
    FILE *f=fopen(name,"rb"); assert(f);
    char data[8192];
    size_t n=fread(data,1,sizeof(data),f);
    assert(feof(f));fclose(f);
    return std::string(data,n);
}
int main(){
    assert(!mkdir("fat:",0777));
    assert(!mkdir("fat:/DSYSTEM",0777));
    readState();
    assert(prefs.firstTheme && !strcmp(prefs.theme,"Default"));
    FILE *custom=fopen("fat:/DSYSTEM/XULU.INI","wb");
    assert(custom); fputs("AutoXMenu=0\n",custom); fclose(custom);
    readState();
    assert(prefs.firstTheme && !strcmp(prefs.theme,"Default"));
    custom=fopen("fat:/DSYSTEM/XULU.INI","wb");
    assert(custom); fputs("Theme=\n",custom); fclose(custom);
    readState();
    assert(!prefs.firstTheme && !prefs.theme[0]);
    prefs={};
    FILE *old=fopen("fat:/DSYSTEM/XULU.INI","wb");
    assert(old); fputs("Volume=4\nTheme=Sea\n",old); fclose(old);
    readState();
    assert(!prefs.value[CheckGameData]);
    assert(!prefs.value[SaveDetails] && !strcmp(prefs.theme,"Sea"));
    assert(!favorites.count && !recent.count && prefs.value[Volume]==4);
    assert(!favorites.push("",false));
    assert(!favorites.push("fat:/bad\nentry",false));
    for (int i=0;i<20;++i) {
        Path path;
        snprintf(path,sizeof(path),"fat:/roms/Title %d.nds",i);
        assert(recent.push(path,true));
        assert(favorites.push(path,false)==(i<16));
    }
    assert(recent.count==16 && recent.find("FAT:/ROMS/Title 19.nds")==0);
    assert(recent.find("fat:/roms/Title 3.nds")==-1);
    assert(recent.push("fat:/roms/Title 10.nds",true));
    assert(recent.count==16 && recent.find("fat:/roms/Title 10.nds")==0);
    assert(favorites.push("fat:/roms/Title 1.nds",false) && favorites.count==15);
    assert(favorites.push("fat:/B/Title=1.nds",false));
    assert(storeState(false));
    // Force a failed staging write. Neither the live list nor the file changes.
    std::string saved=readFile("fat:/DSYSTEM/XULU.LST");
    assert(!mkdir("fat:/DSYSTEM/XULU.LNW",0777));
    assert(!updateLibrary(favorites,0));
    assert(!updateLibrary(forcedDS,-1,"fat:/test.nds") && !forcedDS.count);
    assert(favorites.count==16 && saved==readFile("fat:/DSYSTEM/XULU.LST"));
    assert(updateGame("fat:/a.nds",true,true) && !forcedDS.count && !verboseGames.count);
    assert(!rmdir("fat:/DSYSTEM/XULU.LNW"));
    assert(updateGame("fat:/a.nds",true,true));
    assert(updateGame("fat:/b.nds",false,true));
    forcedDS={};verboseGames={};readState();
    assert(forcedDS.count==1 && verboseGames.count==2);
    traceStart("fat:/a.nds");
    assert(verboseLaunch && access("fat:/DSYSTEM/XULU.LOG",F_OK)!=0);
    traceFinish();
    assert(!verboseLaunch);
    assert(updateGame("fat:/a.nds",false,false));
    verboseGames={};forcedDS={};readState();
    assert(!forcedDS.count && verboseGames.count==1 && verboseGames.find("fat:/b.nds")==0);
    assert(updateGame("fat:/b.nds",false,false));
    puts("PASS atomic override failure, persist, reset and independent console logging");
    assert(prefs.value[AutoXMenu]);
    prefs.value[AutoXMenu]=0;
    strcpy(prefs.theme,"My theme");
    prefs.value[Twelve]=1;
    prefs.value[SaveDetails]=1;
    assert(storeState(true));
    // libfat unlink also accepts empty directories. Never treat one as a backup.
    assert(!remove("fat:/DSYSTEM/XULU.CBK"));
    assert(!mkdir("fat:/DSYSTEM/XULU.CBK",0777));
    const auto oldSettings=readFile("fat:/DSYSTEM/XULU.INI");
    assert(!storeState(true));
    assert(readFile("fat:/DSYSTEM/XULU.INI")==oldSettings);
    assert(!rmdir("fat:/DSYSTEM/XULU.CBK"));
    prefs.value[Volume]=0;
    assert(storeState(true));
    // Simulate interruption after rotating the previous settings.
    assert(!remove("fat:/DSYSTEM/XULU.INI"));
    prefs={};favorites={};recent={};
    readState();
    assert(!prefs.value[AutoXMenu]);
    assert(prefs.value[SaveDetails] && !strcmp(prefs.theme,"My theme") && prefs.value[Twelve] && prefs.value[Volume]==4);
    assert(favorites.count==16 && favorites.find("fat:/B/Title=1.nds")==15);
    assert(recent.count==16 && recent.find("fat:/roms/Title 10.nds")==0);
    assert(storeState(true));
    Path folder;
    const char *leaf=nullptr;
    assert(splitLocation("fat:/test/Apps 4/Title.nds",folder,leaf));
    assert(!strcmp(folder,"/test/Apps 4/") && !strcmp(leaf,"Title.nds"));
    assert(!splitLocation("sd:/test/a.nds",folder,leaf));
    assert(!splitLocation("fat:/test/../test.nds",folder,leaf));
    assert(!splitLocation("fat:/test/",folder,leaf));
    traceStart("test.nds");
    traceText("test",4);traceFinish();
    struct stat st;
    assert(stat("fat:/DSYSTEM/XULU.LOG",&st));
    prefs.value[Logging]=1;
    traceStart("Title.nds");
    traceText("\x1b[2JLoading...",14);
    assert(readFile("fat:/DSYSTEM/XULU.LOG")=="Launch Title.nds\n");
    traceFinish();
    assert(readFile("fat:/DSYSTEM/XULU.LOG")=="Launch Title.nds\nLoading...");
    std::string tail(4096,'x');
    traceStart("Next.nds");
    traceText("discarded",9);
    traceText(tail.data(),tail.size());
    traceFinish();
    assert(readFile("fat:/DSYSTEM/XULU.LOG")=="Launch Next.nds\n"+tail);
    puts("PASS default-off logging, delayed write, replacement and 4 KiB tail");
    TouchGesture pen;
    int index=0;
    bool open=false;
    auto touch=[&](bool down,int y) {
        open=false;
        return pen.update(down,y,index%4,4,12,index,open);
    };
    touch(true,77);touch(false,0); assert(index==1 && !open);
    touch(true,77);touch(false,0); assert(index==1 && open);
    touch(true,150);touch(true,30);touch(false,0);assert(index==6 && !open);
    touch(true,70);touch(true,120);touch(false,0);assert(index==4 && !open);
    touch(true,75);touch(true,84);touch(false,0);assert(!open && index==4);
    touch(true,0);touch(false,0);assert(index==4 && !open);
    puts("PASS state round trip, backup recovery, paths, history, favorites, diagnostic capture and touch");
}
