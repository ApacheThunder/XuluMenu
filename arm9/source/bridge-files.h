#pragma once
#include "bridge-view.h"
#include <dirent.h>
#include <zlib.h>
#include <errno.h>
#include <strings.h>
#include <sys/stat.h>

namespace bridge {
// The bridge only keeps one page in RAM. Read the directory in filesystem
// order, and stat just the visible rows, even on a large ROM collection.
struct Lite {
    static constexpr int pageSize=6;
    struct Entry {
        char name[256];
        unsigned long bytes;
        bool folder, valid;
    };
    Entry items[pageSize];
    char folder[512], path[512];
    int selected, count, depth;
    // A component and its slash use at least two bytes of folder[].
    uint16_t parentIndex[sizeof(folder)/2];
    const char *notice;
    bool confirm;

    char checksum[32];
    // SELECT calculates a streaming checksum on demand. Never hash the
    // library during browsing. The callback can cancel between chunks.
    void inspect(bool (*progress)(unsigned)) {
        if (!count || confirm) return;
        Entry &item=current();
        if (!item.valid || item.folder || !join(item.name)) {
            notice="Select a file";
            return;
        }
        FILE *f=fopen(path,"rb");
        if (!f) { notice="Cannot open file"; return; }
        static unsigned char buffer[8192];
        unsigned long left=item.bytes;
        uint32_t crc=0;
        unsigned previous=101;
        notice=nullptr;
        while (left) {
            unsigned percent=(uint64_t)(item.bytes-left)*100/item.bytes;
            if (previous!=percent && progress && !progress(percent)) {
                notice="Check cancelled";
                break;
            }
            previous=percent;
            unsigned n=left>sizeof buffer?sizeof buffer:left;
            if (fread(buffer,1,n,f)!=n) { notice="Read failed"; break; }
            crc=crc32(crc,buffer,n);
            left-=n;
        }
        if (!notice && (fgetc(f)!=EOF || ferror(f))) notice="File changed or unreadable";
        if (fclose(f)) notice="Read failed";
        if (!notice) {
            snprintf(checksum,sizeof checksum,"CRC32  %08lX",(unsigned long)crc);
            notice=checksum;
        }
    }

    static bool homebrew(const char *file,unsigned long bytes) {
        const char *ext=strrchr(file,'.');
        if (!ext || strcasecmp(ext,".nds") || bytes<512) return false;
        FILE *f=fopen(file,"rb");
        if (!f) return false;
        uint32_t words[88];
        bool ok=fread(words,1,sizeof(words),f)==sizeof(words);
        if (fclose(f) || !ok) return false;
        const auto h=reinterpret_cast<const unsigned char*>(words);
        if (h[18]!=0 && h[18]!=2) return false;
        // Require positive markers. Damaged retail headers must not fall
        // through to the generic homebrew loader.
        if (memcmp(h+12,"####",4) && memcmp(h+12,"PASS",4) &&
            memcmp(h+16,"00",2) && memcmp(h+12,"XUFM",4) &&
            (memcmp(h,"GODMODE9N",9) || memcmp(h+12,"HGMN",4))) return false;
        unsigned crc=0xffff;
        for (unsigned i=0;i<0x15e;++i) {
            crc^=h[i];
            for (int j=0;j<8;++j) crc=(crc>>1)^((crc&1)?0xa001:0);
        }
        if (crc!=(words[87]>>16)) return false;
        for (int i=8;i<=12;i+=4) {
            unsigned offset=words[i],entry=words[i+1]&~1u,dest=words[i+2],size=words[i+3];
            if (offset<512 || offset>=bytes || !size || size>bytes-offset ||
                entry<dest || entry-dest>=size) return false;
            bool ram=dest>=0x02000000 && dest<0x02400000 && size<=0x02400000-dest;
            bool wram=i==12 && dest>=0x037f8000 && dest<0x03810000 && size<=0x03810000-dest;
            if (!ram && !wram) return false;
        }
        return true;
    }
    bool join(const char *name) {
        size_t a=strlen(folder),b=strlen(name);
        if (a+b>=sizeof(path) || strpbrk(name,":/\\")) return false;
        memcpy(path,folder,a);
        memcpy(path+a,name,b+1);
        return true;
    }
    Entry &current() { return items[selected%pageSize]; }
    bool scan(int index) {
        DIR *dir=opendir(folder);
        if (!dir) { notice="Cannot open folder";return false; }
        confirm=false;
        notice=nullptr;
        int base=index/pageSize*pageSize;
        count=0;
        for (;;) {
            errno=0;
            auto e=readdir(dir);
            if (!e) {
                if (errno && errno!=ENOENT) notice="Read error";
                break;
            }
            if (e->d_name[0]=='.') continue;
            int row=count++-base;
            if (row<0 || row>=pageSize) continue;
            Entry &item=items[row];
            item={};
            size_t n=strlen(e->d_name);
            if (n>=sizeof(item.name)) { strcpy(item.name,"Name too long"); continue; }
            memcpy(item.name,e->d_name,n+1);
            struct stat st;
            if (!join(item.name) || stat(path,&st)) continue;
            item.folder=S_ISDIR(st.st_mode);
            item.valid=item.folder || S_ISREG(st.st_mode);
            item.bytes=st.st_size;
        }
        if (closedir(dir)) notice="Read error";
        if (notice) count=0;
        if (count && base>=count) {
            // The folder changed since the last scan.
            count=selected=0;
            return scan(0);
        }
        selected=index<count?index:(count?count-1:0);
        return true;
    }
    bool root() {
        strcpy(folder,"fat:/");
        depth=selected=count=0;confirm=false;
        return scan(0);
    }
    void move(int delta) {
        if (!count) return;
        int next=selected+delta;
        if (next<0) next=0;
        if (next>=count) next=count-1;
        confirm=false;notice=nullptr;
        if (next/pageSize!=selected/pageSize) scan(next);
        else selected=next;
    }
    bool parent() {
        if (confirm) { confirm=false;notice=nullptr;return true; }
        size_t len=strlen(folder);
        if (len<=5) return false;
        size_t cut=len-1;
        while (cut>5 && folder[cut-1]!='/') --cut;
        char first=folder[cut];
        folder[cut]=0;
        if (scan(parentIndex[depth-1])) --depth;
        else folder[cut]=first;
        return true;
    }
    // Return true only on a second A press, after rechecking the file.
    bool open(bool blocked) {
        if (!count) return false;
        auto &entry=current();
        if (!entry.valid || !join(entry.name)) { notice="Cannot read";return false; }
        if (entry.folder) {
            size_t old=strlen(folder),n=strlen(path);
            if (n+1>=sizeof(folder)) { notice="Path too long";return false; }
            strcpy(folder,path);folder[n]='/';folder[n+1]=0;
            int saved=selected;
            if (!scan(0)) folder[old]=0;
            else parentIndex[depth++]=saved;
            return false;
        }
        struct stat st;
        if (blocked || stat(path,&st) || !S_ISREG(st.st_mode) || uint64_t(st.st_size)!=entry.bytes ||
            !homebrew(path,entry.bytes)) {
            confirm=false;
            notice=blocked?"Save locked":"Not supported";
            return false;
        }
        if (confirm) return true;
#ifdef XULU_DISK_PREVIEW
        notice="DS homebrew header OK";
#else
        confirm=true;notice="Launch app?";
#endif
        return false;
    }

    void draw(Canvas &c,bool top) {
        c.base();
        if (top) {
            c.brand();
            c.text(12,29,232,"File details",cyan);
            c.box(8,49,240,136,card,6);
            auto &entry=current();
            c.center(61,count?entry.name:"No files",ink);
            char info[32];
            if (count && entry.valid && !entry.folder)
                snprintf(info,sizeof(info),"%lu bytes",entry.bytes);
            else strcpy(info,!count?"Empty":entry.valid?"Directory":"Unavailable");
            c.center(84,info,muted);
            c.box(20,111,216,1,rule);
            c.center(122,notice?notice:"File browser",notice==checksum?lime:notice&&!confirm?amber:cyan);
            c.center(148,confirm?"A   Launch      B   Cancel":count && !entry.folder?"SELECT   CRC32":"DS homebrew only",ink);
        } else {
            char counter[32];
            snprintf(counter,sizeof(counter),"%d / %d",count?selected+1:0,count);
            c.text(10,6,147,folder,cyan);
            c.text(158,6,87,counter,muted,ui::Right);
            c.box(6,28,244,136,card,6);
            if (!count) c.center(86,"B   Go back",muted);
            int base=selected/pageSize*pageSize;
            for (int i=0;i<pageSize && base+i<count;++i) {
                auto &item=items[i];
                int y=31+22*i;
                if (selected==base+i) {
                    c.box(9,y,238,20,cyan,3);
                    c.box(10,y+1,236,18,highlight,2);
                }
                if (item.folder) {
                    c.box(15,y+5,7,4,amber);c.box(15,y+7,14,9,amber,1);
                } else {
                    c.box(17,y+4,10,13,muted,1);
                    c.box(19,y+8,6,1,card);c.box(19,y+11,5,1,card);
                }
                c.text(35,y+2,205,item.name,item.valid?ink:coral);
            }
            c.center(170,confirm?"A  Launch      B  Cancel":
                     depth?"A  Open     B  Back     L / R  Page":"A  Open    B  Recovery    L / R  Page",muted);
        }
    }
};
}
