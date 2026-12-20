"""Exercise the actual retail slot selection loop against RAM, never a cartridge."""
from pathlib import Path
import subprocess, tempfile, sys, struct
root=Path(__file__).resolve().parents[1]
native=root/'arm9/source/native'
launch=(native/'launch.c').read_text()
loop=launch[launch.index('static uint32_t publish_game_map'):launch.index('static bool retail_transfer')]
harness=r'''
#include "native/retail-map.h"
#define main slot_tests
#include "native-retail-slot.c"
#undef main
static unsigned nrio_pages_per_block, nrio_bus_fault;
static unsigned nrio_nand_data_base=0x1000000, nrio_block_table_address=0xf00000;
static uint64_t nrio_nand_end=0x80000000;
static unsigned erases[8], reads, fail_at;
static bool read_slot_page(void *ctx,uint32_t a,uint32_t *data,uint32_t *spare){
    ++reads;
    if (a==fail_at) return false;
    return read_page(ctx,a,data,spare);
}
static bool erase_slot_block(void *ctx,uint32_t addr){
    ++erases[(addr-BASE)/card.erase_bytes];
    return erase_block(ctx,addr);
}
#define write_slot_page program_page
''' +loop+r'''
static void workload(unsigned titles, unsigned count, char **argv){
    static uint32_t map[16384];
    start(nrio_pages_per_block*2048);
    memset(erases,0,sizeof(erases));
    reads=0;
    for(unsigned i=0;i<count;i++){
        unsigned title=i%titles;
        unsigned entries=atoi(argv[title+1]);
        assert(entries && entries<=16384);
        for(unsigned j=0;j<entries;j++) map[j]=0x1000000+title*0x10000000+j*0x4000;
        uint32_t slot=publish_game_map(map,entries);
        assert(slot && !memcmp(card.data[page_at(slot)],map,entries*4));
    }
    printf("%u pages/block, %u titles, %u launches: %u erases, %u programs, %u reads; erases by block",
        nrio_pages_per_block,titles,count,card.erases,card.writes,reads);
    for(unsigned i=0;i<0x100000/card.erase_bytes;i++) printf(" %u",erases[i]);
    puts("");
    assert(card.erases<=count);
    if (titles<=0x100000/card.erase_bytes) {
        assert(card.erases==titles);
        for(unsigned i=0;i<titles;i++) assert(erases[i]==1);
    }
}
static void safety(void){
    start(nrio_pages_per_block*2048);
    unsigned step=card.erase_bytes;
    unsigned next=step/2048;
    uint32_t map[513];
    for(unsigned i=0;i<513;i++) map[i]=0x1000000+i*0x4000;
    // An earlier blank must never hide an exact match in the last slot.
    unsigned last=PAGES-64;
    memcpy(card.data[last],map,sizeof(map));
    memset(card.data[last+1]+1,0,(WORDS-1)*4);
    assert(publish_game_map(map,513)==0x3e0000);
    assert(!card.erases && !card.writes);
    // Reject a nonzero word in the rounded tail. Skip a seemingly free
    // block with a programmed last page, and another with spare data.
    card.data[last+1][WORDS-1]=1;
    card.data[next-1][WORDS-1]=0;
    card.spare[next+5][7]=0;
    fail_at=BASE+2*step+2048;
    assert(!publish_game_map(map,513) && !card.erases && !card.writes);
    fail_at=0;
    assert(publish_game_map(map,513)==BASE+2*step);
    assert(card.erases==1 && card.writes==2);
    assert(!card.data[next-1][WORDS-1] && !card.spare[next+5][7]);
    assert(card.data[last+1][WORDS-1]==1);
    map[1]++;
    assert(!publish_game_map(map,513) && card.erases==1);
    puts("PASS last slot, rounded tail, adjacent data, spare marker, I/O failure, alignment");
}
int main(int argc,char **argv){
    assert(argc==7);
    for(nrio_pages_per_block=64;nrio_pages_per_block<=128;nrio_pages_per_block*=2){
        safety();
        for(unsigned titles=1;titles<=6;titles+=titles==1?1:2) workload(titles,24,argv);
    }
    return 0;
}
'''
sizes=[3736,4020,4392,4088,7732,4096]
if len(sys.argv)>1:
    # Only the observed ROM map lengths enter the synthetic address model.
    keys=['296CE447','9F831437','EDEBF00B','43CEE342','1E724C32','C2D676CF']
    sizes=[struct.unpack_from('<I',(Path(sys.argv[1])/(key+'.B74')).read_bytes(),20)[0] for key in keys]
print('Map entries',sizes,flush=True)
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'wear.c'
    path.write_text('#include <stdlib.h>\n'+harness)
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-Wno-return-type','-I',root/'tests','-I',native.parent,path,native/'retail-slot.c','-o',path.with_suffix('')],check=True)
    subprocess.run([path.with_suffix(''),*map(str,sizes)],check=True)
