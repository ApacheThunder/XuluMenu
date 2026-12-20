// Host-only save picker exercise in a disposable filesystem.
#include "save-library.h"
#include <cassert>

int main(int argc,char **argv) {
    assert(argc==2);
    char ds[BW_NAME_BYTES],dsi[BW_NAME_BYTES],path[BW_NAME_BYTES];
    snprintf(path,sizeof path,"fat:/%s",argv[1]);
    assert(bw_save_name(ds,argv[1],".SAV") && bw_save_name(dsi,path,".dsi.SAV"));
    uint8_t header[0x160]={};
    FILE *f=fopen(argv[1],"rb");
    assert(f && fread(header,1,sizeof(header),f)==sizeof(header) && !fclose(f));
    saves::Library lib{};
    assert(lib.init(path,header,true,4));
    assert(!strcmp(lib.live,dsi));
    time_t now=1797700000;
    saves::Image original;
    assert(original.load(ds));
    assert(lib.archive(original,now));
    saves::Item items[64];
    assert(lib.list(items,64)>0);
    assert(!lib.restore(items[0],now+1));
    assert(original.matches(lib.live));
    assert(lib.list(items,64)>=2);
    puts("PASS native backup restore and safety archive");
}
