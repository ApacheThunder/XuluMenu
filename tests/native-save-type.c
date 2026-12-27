#include "native/save-type.h"

#include <assert.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

int main(void)
{
    const uint8_t sudoku[] = {'Y', 'U', 'S', 'E'};
    const uint8_t unlisted[] = {'Z', 'Z', 'Z', 'Z'};
    const uint8_t override[] = {'Y', 'U', 'S', 'E', 2, 0, 0, 0};
    assert(xulu_save_type(sudoku) == 1);
    assert(xulu_save_type((const uint8_t *)"VBVS")==1);
    for (const char *region = "EJKP"; *region; ++region) {
        const uint8_t brain_age[] = {'A', 'N', 'M', *region};
        assert(xulu_save_type(brain_age) == 3);
    }
    assert(xulu_save_type(unlisted) == 2);
    const char *codes[]={"IRBO","IRAO","IRAF","IRAI","IREO","IRDO","V2GV","VDEE"};
    for (unsigned i=0;i<sizeof(codes)/sizeof(*codes);++i)
        assert(xulu_save_type((const uint8_t *)codes[i])==4);
    const uint8_t white_it[] = "IRAI";
    assert(xulu_save_type(white_it) == 4);
    assert(xulu_launch_selector("white.nds", white_it) == 4);
    assert(xulu_launch_selector("sample.nds", unlisted) == 2);
    FILE *marker = fopen("sample.4MB", "wb");
    assert(marker && !fclose(marker));
    assert(xulu_launch_selector("sample.nds", unlisted) == 4);
    assert(xulu_launch_selector("other.nds", unlisted) == 2);
    assert(!unlink("sample.4MB"));
    assert(xulu_save_type((const uint8_t *)"AZEJ")==4);
    assert(xulu_save_type((const uint8_t *)"AZEK")==4);

    assert(mkdir("fat:", 0700) == 0);
    assert(mkdir("fat:/dsystem", 0700) == 0);
    const char *path = "fat:/dsystem/savetype.sdb";
    FILE *file = fopen(path, "wb");
    assert(file);
    assert(fwrite(override, 1, sizeof(override), file) == sizeof(override));
    const uint8_t preferred[] = {'V','B','V','S',2,0,0,0};
    assert(fwrite(preferred,1,sizeof preferred,file)==sizeof preferred);
    assert(fclose(file) == 0);
    assert(xulu_save_type((const uint8_t *)"VBVS")==2);
    assert(xulu_save_type(white_it) == 4);
    file = fopen(path, "ab");
    const uint8_t custom[] = {'I','R','A','I',3,0,0,0};
    assert(file && fwrite(custom,1,sizeof(custom),file)==sizeof(custom));
    assert(fclose(file)==0);
    assert(xulu_save_type(white_it)==3);
    assert(xulu_save_type(sudoku) == 2);
    assert(unlink(path) == 0);
    assert(rmdir("fat:/dsystem") == 0);
    assert(rmdir("fat:") == 0);
    puts("Sudoku and Brain Age 2 save profiles and cart overrides passed.");
}
