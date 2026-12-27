// Standalone host checker for the same pre-save checks used on the DS.
#include "validate.h"
int main(int argc,char **argv) {
    int errors=0;
    for(int i=1;i<argc;i++) {
        FILE *f=fopen(argv[i],"rb");
        if(!f)return 2;
        if(fseek(f,0,SEEK_END))return 2;
        long size=ftell(f);
        if(fclose(f) || size<0 || (unsigned long)size>UINT32_MAX)return 2;
        const char *msg=dual_validate(argv[i],(uint32_t)size,NULL);
        printf("%s %s\n",msg?msg:"PASS",argv[i]);
        if(msg)errors++;
    }
    return errors?1:0;
}
