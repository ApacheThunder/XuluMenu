// Run against a disposable journal copy and the guest SYSTEM.SDB overlay.
// The first 32 KiB cannot be read directly through B7.
#include "bus.h"
#include <cstdio>
#include <cstdlib>
int main(int argc,char**argv){
    if(argc!=7) return 2;
    unsigned slots[]={unsigned(strtoul(argv[5],nullptr,0)),unsigned(strtoul(argv[6],nullptr,0))};
    for(auto a:slots) assert(a>=0x300000 && a<0x400000 && !(a%0x20000));
    assert(slots[0]!=slots[1]);
    Bus b;
    b.dev=NCard::Open(argv[1],0x2514d3ec,argv[2]);
    FILE *f=fopen(argv[3],"rb");
    assert(f && b.dev);
    FILE *overlay=fopen(argv[4],"rb");
    assert(overlay);
    assert(!fseek(f,0,SEEK_END));
    auto bytes=ftell(f);
    assert(bytes>0x10000000 && bytes<=0x20000000);
    rewind(f);
    unsigned bad=0,ok=0,different=0;
    Byte replacement[512];
    for(unsigned i=0;i<0x20000000;i+=512){
        if(!(i%0x10000000)){
            b.control(0x07000000);
            b.control(0x08000000|slots[i>>28]);
            b.control(0x09000000);
            b.control(0x0fb40000);
        }
        Byte ref[512];
        memset(ref,0xff,sizeof ref);
        unsigned count=i>=bytes?0:bytes-i<512?bytes-i:512;
        assert(fread(ref,1,count,f)==count);
        if(i<0x8000) continue;
        if(i>=0x348000 && i<0x34c000){
            assert(!fseek(overlay,i-0x338000+0x4000,SEEK_SET));
            assert(fread(replacement,1,sizeof replacement,overlay)==sizeof replacement);
            if(memcmp(replacement,ref,512)) ++different;
            memcpy(ref,replacement,512);
        }
        unsigned a=i&0xfffffff;
        if(i>=0x10000000){
            if(a<0x8000)a+=0xfff8000;
            else if(a>=0xfff8000)a=0xfff4000+(a&0x3fff);
        }
        Byte cmd[]={0xb7,Byte(a>>24),Byte(a>>16),Byte(a>>8),0,0,0,0};
        assert(b.dev->Start(cmd,b.buf,512)==0 && !b.dev->Unknown);
        if(memcmp(b.buf,ref,512)){
            if(bad<20) printf("Different at %08x\n",i);
            ++bad;
        }else ++ok;
    }
    printf("Matched %u sectors, different %u\n",ok,bad);
    printf("ARM7 overlay differences %u\n",different);
    fclose(overlay);
    fclose(f);
    return bad!=0;
}
