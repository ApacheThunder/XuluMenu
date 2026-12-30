#include <cassert>
#include <cstdio>
#include <algorithm>
#include <sys/stat.h>
#include <cstring>
#include <unistd.h>
#include "args.h"

static void write(const char *file,const std::string &content) {
    FILE *f=fopen(file,"wb");
    assert(f && fwrite(content.data(),1,content.size(),f)==content.size() && !fclose(f));
}

static bool visible(const char *suffix) {
    auto list=argsGetExtensionList();
    return std::find(list.begin(),list.end(),suffix)!=list.end();
}

int main() {
    std::vector<std::string> args;
    FILE *file=fopen("start.argv","wb");
    assert(file && fputs("fat:/tools/app.nds --launch\n",file)>=0 && !fclose(file));
    assert(argsFillArray("start.argv",args));
    assert(args.size()==2 && args[0]=="fat:/tools/app.nds" && args[1]=="--launch");
    assert(argsFillArray("FAT:/tools/app.nds",args) && args[0]=="FAT:/tools/app.nds");
    assert(argsFillArray("/tools/app.nds",args) && args[0]=="/tools/app.nds");
    char cwd[4096];
    assert(getcwd(cwd,sizeof cwd));
    assert(argsFillArray("local.nds",args) && args[0]==std::string(cwd)+"/local.nds");
    assert(!argsGbaShortcut(args) && !visible(".gba"));
    assert(!mkdir("fat:",0700) && !mkdir("fat:/_gba",0700) && !mkdir("fat:/nds",0700));
    write("fat:/_gba/GBARunner3.nds","runner");
    assert(visible(".gba") && argsGbaShortcut(args) && args.size()==1);
    assert(args[0]=="fat:/_gba/GBARunner3.nds");
    const std::string game="fat:/Games/One #2.GBA";
    assert(argsFillArray(game,args) && args.size()==2 && args[1]==game);
    std::string path;
    assert(argsNdsPath(game,path) && path==args[0]);
    write("fat:/nds/gba.ext","  # custom runner\r\n\"My Games/Player.nds\" --play # comment\n");
    assert(argsFillArray(game,args) && args.size()==3 && args[0]=="fat:/nds/My Games/Player.nds");
    assert(args[1]=="--play" && args[2]==game);
    assert(argsGbaShortcut(args) && args.size()==2);
    write("fat:/nds/gba.argv","/Tools/Browser.nds \"fat:/One #2.gba\"");
    assert(argsGbaShortcut(args) && args.size()==2 && args[0]=="fat:/Tools/Browser.nds" &&
           args[1]=="fat:/One #2.gba");
    write("fat:/nds/gba.ext","\"unterminated");
    assert(!argsFillArray(game,args));
    write("fat:/nds/gba.ext","oops.gba");
    assert(!argsFillArray(game,args));
    write("fat:/nds/txt.ext","viewer.nds");
    assert(visible(".txt") && argsFillArray("read me.TXT",args));
    assert(args[0]=="fat:/nds/viewer.nds" && args[1]==std::string(cwd)+"/read me.TXT");
    write("start.argv","fat:/app.nds "+std::string(498,'x'));
    assert(argsFillArray("start.argv",args));
    write("start.argv","fat:/app.nds "+std::string(499,'x'));
    assert(!argsFillArray("start.argv",args));
    puts("PASS automatic GBA runner, overrides, shortcuts, quotes, generic extensions and limits");
    puts("PASS absolute, volume-qualified and relative launch paths");
}
