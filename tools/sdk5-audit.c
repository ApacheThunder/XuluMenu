// Read-only host tool. Uses the launcher's actual layout and startup checks.
#include "../arm9/source/native/sdk5-layout.h"
#include "../arm9/source/startup-review.h"
#include <stdio.h>
#include "../dual/profiles.h"
#include "../arm9/source/dsi-content.h"

static bool read_at(FILE *f,uint32_t offset,void *out,size_t bytes)
{
    return !fseek(f,offset,SEEK_SET) && fread(out,1,bytes,f)==bytes;
}

static bool check(FILE *f,const char *path,unsigned input)
{
    static uint8_t arm[0x3c000],extra[0x80000];
    struct xulu_twl_staging s={0};
    struct xulu_twl_segment images[4];
    if (!read_at(f,0,s.header,sizeof s.header) || fseek(f,0,SEEK_END)) return false;
    long bytes=ftell(f);
    if (bytes<4096 || (unsigned long)bytes>UINT32_MAX) return false;
    s.size=bytes;
    uint8_t *h=s.header;
    // Keep untrusted titles and paths out of spreadsheets.
    for (unsigned i=12;i<16;i++)
        if (!((h[i]>='A' && h[i]<='Z') || (h[i]>='0' && h[i]<='9'))) return false;
    const char *pages="unchecked";
    const char *layout="unknown",*result="unrecognized";
    if (h[18]!=2 && !xulu_twl_only_cart(h)) result="outside-scope";
    else if (h[150] || h[151]) result="nand-save";
    else if (!xulu_twl_layout(&s,images,true)) result="segment-bounds";
    else if (images[1].length>sizeof arm || images[3].length>sizeof extra) result="audit-size-limit";
    else {
        unsigned n=images[1].length;
        if (!read_at(f,images[1].offset,arm,n) ||
            !read_at(f,images[3].offset,extra,images[3].length)) return false;
        bool compact=sdk5_compact_startup(arm,n);
        bool bank=sdk5_layout_for(arm,n)!=NULL;
        if (compact || bank) {
            pages=sdk5_repeated_pages(extra,images[3].length)?"repeated-4K":"varied";
            layout=compact?"compact":"standard";
            result=sdk5_startup_safe(arm,n,images+3,extra)?"valid":"invalid-relocation";
        }
    }
    const char *state[]={"present","missing","blank","repeated-4K","read-error"};
    struct dsi_review parts=dsi_review_file(path);
    bool twl=h[18]==2 || h[18]==3;
    printf("%u,%.4s,%u,%04X,%s,%s,%s,%s,%s,%s,%s\n",input,h+12,h[30],h[350]+256u*h[351],
           layout,result,s.size<=0x10000000u?"within-limit":
           s.size<=0x20000000u && h[18]==2 && h[20]==12 && !h[30] &&
           dual_lookup(xulu_twl_word(h+12))?"dual-candidate":"over-limit",
           xulu_startup_review(path,h+12)?"menu-reached":"no-match",pages,
           twl?state[parts.arm9i]:"unchecked",twl?state[parts.arm7i]:"unchecked");
    return true;
}

int main(int argc,char **argv)
{
    if (argc<2) {
        fprintf(stderr,"Usage: sdk5-audit GAME [GAME ...]\n");
        return 2;
    }
    puts("input,code,revision,header_crc,layout,records,native_size,startup,arm7i_pages,arm9i_data,arm7i_data");
    int status=0;
    for (int i=1;i<argc;i++) {
        FILE *f=fopen(argv[i],"rb");
        bool ok=f && check(f,argv[i],i);
        if (f && fclose(f)) status=1;
        if (!ok) {
            fprintf(stderr,"Input %d could not be read or has an invalid header\n",i);
            printf("%d,,,,unknown,input-error,,,unchecked,unchecked,unchecked\n",i);
            status=1;
        }
    }
    return status || ferror(stdout);
}
