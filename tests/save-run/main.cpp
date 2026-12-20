// Run the production backup library on disposable files in one new SD folder.
#include <errno.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#ifdef ARM9
#include <nds.h>
#include <fat.h>
static DISC_INTERFACE warm;
static bool started() { return true; }
extern "C" bool xulu_browser_writes(bool enabled) {
    static bool state;
    bool old=state;
    state=enabled;
    return old;
}
#endif

static char root[24];
enum Fault { None, FailPublish, DamageStage };
static Fault fault;
static unsigned hits;

// The test never mounts fat: or Slot-1. Redirect all save-library paths
// and reject anything outside the generated fixture.
struct Local {
    char file[192];
    bool resolve(const char *p) {
        if (!root[0] || strncmp(p,"fat:/",5) || !p[5] ||
            strpbrk(p+5,":\\") || strstr(p,"..") || strlen(p)>148) {
            errno=EINVAL;
            return false;
        }
        snprintf(file,sizeof file,"%s/%s",root,p+5);
        return true;
    }
};
static int testStat(const char *p,struct stat *s) {
    Local f;
    return f.resolve(p)?stat(f.file,s):-1;
}
static FILE *testFile(const char *p,const char *m) {
    Local f;
    return f.resolve(p)?fopen(f.file,m):nullptr;
}
static int testOpen(const char *p,int flags,int mode) {
    Local f;
    return f.resolve(p)?open(f.file,flags,mode):-1;
}
static int testDir(const char *p,int mode) {
    Local f;
    return f.resolve(p)?mkdir(f.file,mode):-1;
}
static DIR *testList(const char *p) {
    Local f;
    return f.resolve(p)?opendir(f.file):nullptr;
}
static int testRemove(const char *p) {
    Local f;
    return f.resolve(p)?unlink(f.file):-1;
}
static int testRename(const char *a,const char *b) {
    Local from,to;
    if (!from.resolve(a) || !to.resolve(b)) return -1;
    if (fault!=None && !strcmp(a,"fat:/Trial.SAV.xulu-new")) {
        ++hits;
        if (fault==FailPublish) {errno=EIO;return -1;}
        FILE *f=fopen(from.file,"r+b");
        if (!f) return -1;
        int c=fgetc(f);
        bool ok=c!=EOF && !fseek(f,0,SEEK_SET) && fputc(c^1,f)!=EOF;
        if (fclose(f) || !ok) return -1;
    }
    return rename(from.file,to.file);
}
#define stat(p,s) testStat(p,s)
#define fopen testFile
#define open testOpen
#define mkdir testDir
#define opendir testList
#define rename testRename
#define unlink testRemove
#include "save-library.h"
#undef stat
#undef fopen
#undef open
#undef mkdir
#undef opendir
#undef rename
#undef unlink

static saves::Library game,other;
static saves::Item slots[12],original,undo;
static const time_t stamp=1797700000;
static uint8_t bytes[8192];
static bool pattern(const char *path,unsigned seed,bool create) {
    FILE *f=testFile(path,create?"wb":"rb");
    if (!f) return false;
    bool ok=true;
    for (unsigned i=0;ok && i<64;++i) {
        if (!create && fread(bytes,1,sizeof bytes,f)!=sizeof bytes) {ok=false;break;}
        for (unsigned j=0;j<sizeof bytes;++j) {
            uint8_t v=(uint8_t)(i*37+j*11+seed);
            if (create) bytes[j]=v;
            else if (bytes[j]!=v) {ok=false;break;}
        }
        if (create) ok=fwrite(bytes,1,sizeof bytes,f)==sizeof bytes;
    }
    if (!create) ok=ok && fgetc(f)==EOF && !ferror(f);
    return !fclose(f) && ok;
}
static bool reopen() {
#ifdef ARM9
    fatUnmount("sd:");
    return fatMountSimple("sd",&warm);
#else
    return true;
#endif
}
#define CHECK(expr) do { if (!(expr)) return #expr; } while (0)
static const char *trial(unsigned n) {
    if (n==1) {
        uint8_t h[0x160]={};
        memcpy(h+12,"TEST",4);
        h[18]=2;
        Local f;
        CHECK(!f.resolve("fat:/../outside") && !f.resolve("cart:/Trial.SAV"));
        CHECK(game.init("fat:/Trial.nds",h,false,4));
        CHECK(other.init("fat:/Trial.nds",h,true,2));
        CHECK(pattern(game.live,1,true) && pattern(other.live,3,true));
        CHECK(!game.backup(stamp));
        CHECK(game.list(slots,12)==1);
        original=slots[0];
        CHECK(pattern(game.live,2,true));
    } else if (n==2) {
        CHECK(!game.restore(original,stamp));
        CHECK(game.list(slots,12)==2 && strcmp(slots[0].leaf,original.leaf)>0);
        undo=slots[0];
        CHECK(reopen());
    } else if (n==3) {
        CHECK(!game.restore(undo,stamp+1));
        CHECK(other.list(slots,12)==0);
    } else if (n==4 || n==5) {
        fault=n==4?FailPublish:DamageStage;
        hits=0;
        const char *error=game.restore(original,stamp+n);
        fault=None;
        CHECK(error && !strcmp(error,"Failed. Original restored") && hits==1);
    } else if (n==6) {
        CHECK(!testDir("fat:/dsystem",0777) || errno==EEXIST);
        FILE *f=testFile(saves::journal,"wb");
        CHECK(f && fputc(1,f)!=EOF && !fclose(f));
        CHECK(game.restore(original,stamp+n) && !game.clean());
        CHECK(!testRemove(saves::journal));
    } else {
        char name[144];
        snprintf(name,sizeof name,"%s/%s",game.folder,original.leaf);
        CHECK(pattern(name,5,true));
        const char *error=game.restore(original,stamp+n);
        CHECK(error && !strcmp(error,"Backup verification failed"));
        CHECK(reopen());
    }
    CHECK(game.clean() && pattern(game.live,n==2?1:2,false));
    CHECK(pattern(other.live,3,false));
    return nullptr;
}
static bool run() {
    for (unsigned i=0; i<1000; ++i) {
        snprintf(root,sizeof root,"sd:/SAVE%03u",i);
        if (!mkdir(root,0777)) break;
        if (errno!=EEXIST || i==999) return false;
    }
    const char *labels[]={"Make backup","Restore and remount","Undo restore",
        "Failed rename","Damaged stage","Pending journal","Corrupt backup"};
    char log[48];
    snprintf(log,sizeof log,"%s/REPORT.TXT",root);
    for (unsigned i=1;i<=7;++i) {
#ifdef ARM9
        consoleClear();
#endif
        printf("SaveRun %u/7\n%s\n%s\nKeep power connected.\n",i,labels[i-1],root);
        fflush(stdout);
        const char *err=trial(i);
        FILE *f=fopen(log,"a");
        if (!f) return false;
        int written=fprintf(f,"%s %u %s %s\n",err?"FAIL":"PASS",i,labels[i-1],err?err:"");
        if (fclose(f) || written<0) return false;
        if (err) {puts(err);return false;}
    }
    return true;
}
int main() {
#ifdef ARM9
    consoleDemoInit();
    puts("SaveRun / SD only\n\n7 automated checks\nNew folder, allow 6 MiB\nNo N-Card required\n\nA Run    B Cancel");
    do {swiWaitForVBlank(); scanKeys();} while (keysHeld()&(KEY_A|KEY_B));
    unsigned k;
    do {swiWaitForVBlank();scanKeys();k=keysDown()&(KEY_A|KEY_B);} while(!k);
    if (k&KEY_B) puts("Cancelled");
    else if (!isDSiMode() || !get_io_dsisd() || !fatMountSimple("sd",get_io_dsisd())) puts("Need DSi SD");
    else {
        warm=*get_io_dsisd();
        warm.startup=started;
        bool ok=run();
        fatUnmount("sd:");
        puts(ok?"PASS 7/7":"STOP");
    }
    puts("Photo, then power off.");
    for (;;) swiWaitForVBlank();
#else
    return run()?0:1;
#endif
}
