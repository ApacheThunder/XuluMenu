#include <cassert>
#include <cstdio>
#include <cstring>
#include <unistd.h>
#include "args.h"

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
    puts("PASS absolute, volume-qualified and relative launch paths");
}
