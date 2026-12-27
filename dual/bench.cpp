// Link the real ARM command routine in Unicorn to melonDS's existing N-Card.
// Only use synthetic cartridges produced by the lab's image builder.
#include "bus.h"
#include <cstdio>
#include <cstdlib>
static Bus bus;
extern "C" void begin(const char* base, unsigned first, const char *journal) {
    bus.dev=NCard::Open(base,0x2514d3ec,journal);
    assert(bus.dev);
    for (unsigned bank=0;bank<2;bank++) {
        unsigned slot=bank ? 0x340000 : 0x3c0000;
        for (unsigned page=0;page<32;page++) {
            uint32_t entries[512]; Byte spare[64]; memset(spare,255,sizeof(spare));
            for(unsigned j=0;j<512;j++) {
                unsigned i=page*512+j;
                if (bank && i>=16382) i-=16382;
                unsigned lba=first+32*(i+bank*16384)+62*128;
                unsigned logical=lba/512;
                unsigned raw=64+(logical/62)*64+logical%62;
                entries[j]=raw*0x40000+lba%512*512;
            }
            bus.programRecord(slot/2048+page,(Byte*)entries,spare);
        }
    }
    bus.control(0x07000000);
    bus.control(0x083c0000);
    bus.control(0x09000000);
    bus.control(0x0fb40000);
}
extern "C" int transfer(Byte *cmd,Byte *data,unsigned bytes) {
    int rc=bus.dev->Start(cmd,data,bytes);
    return bus.dev->Unknown?-1:rc;
}
extern "C" unsigned save(unsigned value,bool store) {
    if(store) {bus.spi({6});bus.spi({2,0,0,0x75,Byte(value)});}
    return bus.spi({3,0,0,0x75,0xff});
}

extern "C" unsigned reopen(const char* base,const char* journal) {
    bus.dev.reset();
    bus.dev=NCard::Open(base,0x2514d3ec,journal);
    assert(bus.dev);
    return save(0,false);
}
extern "C" void window(bool active) {
    bus.control(active?0x0d000000:0x0d210000);
}
