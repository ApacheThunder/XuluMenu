#include "../arm9/source/startup-review.h"
#include <assert.h>

int main(int argc, char **argv)
{
    const uint8_t ride[]="VPFV", mario[]="V2GV";
    assert(!xulu_startup_review("missing.nds",ride));
    uint8_t image[0x4800]={0};
    memcpy(image+12,ride,4);
    image[18]=2;
    image[0x21]=0x40;
    image[0x25]=0x48;
    image[0x27]=2;
    image[0x29]=0x40;
    image[0x2b]=2;
    FILE *out=fopen("alternate.nds","wbx");
    assert(out && fwrite(image,1,sizeof image,out)==sizeof image && !fclose(out));
    assert(!xulu_startup_review("alternate.nds",ride));
    assert(!xulu_startup_review("alternate.nds",mario));
    assert(argc==1 || argc==3);
    if (argc==3) {
        assert(xulu_startup_review(argv[1],ride));
        assert(xulu_startup_review(argv[2],mario));
        assert(!xulu_startup_review(argv[2],ride));
        assert(!xulu_startup_review(argv[1],mario));
    }
    puts("PASS startup review distinguishes copies and leaves unrelated files alone");
}
