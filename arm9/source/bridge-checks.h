#pragma once
#include "bridge-view.h"
#include <errno.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <zlib.h>
extern "C" {
#include "native/save-record.h"
}

namespace bridge {
constexpr const char *bootFiles[]={"fat:/boot.nds","fat:/udisk.nds","fat:/autorun1.nds",
                                  "fat:/autorun2.nds","fat:/autorun3.nds"};
enum class FileMenu { Missing, Stock, Xulu, Invalid, ReadError };
inline FileMenu identifyMenu(const char *path="fat:/xmenu.dat") {
    struct stat st;
    if (stat(path,&st)) return errno==ENOENT ? FileMenu::Missing : FileMenu::ReadError;
    if (!S_ISREG(st.st_mode) || st.st_size<0x214) return FileMenu::Invalid;
    FILE *file=fopen(path,"rb");
    if (!file) return FileMenu::ReadError;
    uint32_t header[0x214/4];
    bool read=fread(header,1,sizeof(header),file)==sizeof(header);
    if (fclose(file) || !read) return FileMenu::ReadError;
    if (memcmp(header,"XULUMENU",8)) return FileMenu::Stock;
    if (memcmp(header+3,"XUFM01\2",7) || header[0x210/4]!=(uint32_t)st.st_size)
        return FileMenu::Invalid;
    const unsigned fields[]={0x20,0x30,0x1c0,0x1d0};
    for (unsigned i:fields) {
        const uint32_t *section=header+i/4;
        if (section[0]<0x4000 || section[0]>=header[0x210/4] || !section[3] ||
            section[3]>header[0x210/4]-section[0]) return FileMenu::Invalid;
    }
    return FileMenu::Xulu;
}

inline const char *kind(FileMenu menu) {
    switch (menu) {
        case FileMenu::Xulu: return "XuluMenu";
        case FileMenu::Stock: return "Other / stock";
        case FileMenu::Missing: return "Missing";
        case FileMenu::ReadError: return "Read error";
        default: return "Invalid";
    }
}

inline void sizeRow(Report &r,int page,int row,const char *label,const char *path,bool optionalBackup=false) {
    struct stat st;
    if (stat(path,&st)) {
        bool absent=errno==ENOENT;
        if (!absent) r.flag(page,Severity::Error,page==Saves?"Save file read error":"Boot file read error");
        else if (page==Saves && !optionalBackup) r.flag(page,Severity::Warning,"Check save files");
        r.set(page,row,label,absent?"Absent":"Stat failed",absent?(page==Saves && !optionalBackup?amber:muted):coral);
    } else if (!S_ISREG(st.st_mode) || st.st_size<=0) {
        if (optionalBackup) r.flag(page,Severity::Warning,"Check XMENU.BAK");
        else r.flag(page,Severity::Error,page==Saves?"Invalid save file":"Invalid boot file");
        r.set(page,row,label,"Invalid",coral);
    }
    else {
        char value[32];
        snprintf(value,sizeof(value),"%lu B",(unsigned long)st.st_size);
        r.set(page,row,label,value);
    }
}

inline bool readCrc(FILE *f,unsigned offset,unsigned bytes,uint32_t &crc) {
    static unsigned char buffer[2048];
    if (fseek(f,offset,SEEK_SET)) return false;
    crc=0;
    while (bytes) {
        unsigned n=bytes<sizeof(buffer)?bytes:sizeof(buffer);
        if (fread(buffer,1,n,f)!=n) return false;
        crc=crc32(crc,buffer,n);
        bytes-=n;
    }
    return true;
}

// Stock uDisk loads compact menus. Validate their layout independently
// of the skin, release, padding, or full-file CRC used in diagnostics.
inline bool stockLayout(const uint32_t *h, uint32_t bytes) {
    const auto *data=reinterpret_cast<const uint8_t *>(h);
    uint16_t crc=0xffff;
    for (unsigned i=0;i<0x15e;++i) {
        crc^=data[i];
        for (unsigned j=0;j<8;++j)
            crc=(crc>>1)^((crc&1)?0xa001:0);
    }
    if (crc!=(data[0x15e]|(data[0x15f]<<8)) || h[0]!=0xea00002e ||
        h[3]!=0x23232323 || data[0x12] || h[0x84/4]!=512) return false;
    const uint32_t used=h[0x80/4];
    if (used>bytes || used<512 || h[8]!=512 || !h[11] || !h[15] ||
        h[12]>=used || h[12]%512 || h[12]<h[8] || h[11]>h[12]-h[8] ||
        h[15]>used-h[12]) return false;
    return h[9]==0x02000000 && h[10]==h[9] &&
           h[13]==0x037f8000 && h[14]==h[13] && h[15]<=0x18000;
}

inline __attribute__((noinline)) const char *stockMenuCheck(const char *path) {
    struct stat st;
    for (unsigned i=2;i<5;++i) {
        if (!stat(bootFiles[i],&st)) return "Autorun has priority";
        if (errno!=ENOENT) return "Autorun read error";
    }
    if (stat(path,&st) || !S_ISREG(st.st_mode)) return "Menu read error";
    if (st.st_size<0x214 || st.st_size>0x200000) return "Bad menu size";
    FILE *f=fopen(path,"rb");
    if (!f) return "Menu open failed";
    static uint32_t buffer[512];
    const char *error=nullptr;
    unsigned remaining=st.st_size;
    while (remaining) {
        unsigned n=remaining<sizeof buffer ? remaining : sizeof buffer;
        if (fread(buffer,1,n,f)!=n) { error="Menu read error"; break; }
        if (remaining==(unsigned)st.st_size && !stockLayout(buffer,remaining)) {
            error="Bad menu layout";
            break;
        }
        remaining-=n;
    }
    if (!error && (fgetc(f)!=EOF || ferror(f))) error="Menu read error";
    if (fclose(f)) error="Menu read error";
    return error;
}

// Optional backup check for stock restoration. No NAND commands,
// save writeback, cleanup of empty journals or configuration changes here.
inline void resources(Report &r) {
    FILE *f=fopen("fat:/DSYSTEM/XMENU.BAK","rb");
    if (!f) {
        bool absent=errno==ENOENT;
        if (!absent) r.flag(Saves,Severity::Error,"Check XMENU.BAK");
        r.set(Saves,1,"Stock backup",absent?"No backup":"Open failed",absent?amber:coral);
        return;
    }
    uint32_t sum;
    bool ok=readCrc(f,0x4559c,0x314,sum) && sum==0x39f3fd0c &&
            readCrc(f,0x88e50,0x1f4,sum) && sum==0xa6926f0e &&
            readCrc(f,0x891d8,0x1960,sum) && sum==0x8c36de51;
    if (fclose(f)) ok=false;
    if (!ok) r.flag(Saves,Severity::Warning,"Check XMENU.BAK");
    r.set(Saves,1,"Stock backup",ok?"3 CRCs OK":"Check failed",ok?lime:amber);
}

inline bool journal(Report &r) {
    r.data[Saves][5]={};
    static uint8_t data[XULU_SAVE_RECORD_BYTES];
    static char name[XULU_SAVE_PATH_BYTES];
    struct stat st;
    const char *transactions[]={"fat:/DSYSTEM/LASTSAVE.SDB.xulu-new",
                                "fat:/DSYSTEM/LASTSAVE.SDB.xulu-old"};
    for (auto path:transactions) {
        if (!stat(path,&st) || errno!=ENOENT) {
            r.flag(Saves,Severity::Error,"Check save journal");
            r.set(Saves,4,"LASTSAVE.SDB","Check journal",coral);
            return false;
        }
    }
    const char *status="Absent";
    Pixel color=muted;
    FILE *f=fopen("fat:/DSYSTEM/LASTSAVE.SDB","rb");
    if (f) {
        size_t n=fread(data,1,sizeof(data),f);
        bool ok=!ferror(f);
        if (fclose(f)) ok=false;
        bool banked=false;
        size_t i=0;
        while (i<n && !data[i]) ++i;
        if (!ok) { status="Read error"; color=coral; }
        else if ((n==0 || n==512) && i==n) status="Clear";
        else if (xulu_parse_record(data,n,name,&banked)) {
            status=banked?"Banked pending":"Pending";
            color=amber;
            const char *leaf=strrchr(name,'/');
            r.set(Saves,5,"Save file",leaf?leaf+1:name);
        } else { status="Unrecognized"; color=coral; }
    } else if (errno!=ENOENT) { status="Open failed"; color=coral; }
    if (color==coral) r.flag(Saves,Severity::Error,"Check save journal");
    if (color==amber) r.flag(Saves,Severity::Notice,"Save pending");
    r.set(Saves,4,"LASTSAVE.SDB",status,color);
    return color==muted;
}

inline void scanFiles(Report &r) {
    r.findings[Files]={};
    r.findings[Saves]={};
    journal(r);
    for(int i=0;i<5;++i) sizeRow(r,Files,i,bootFiles[i]+5,bootFiles[i]);
    auto menu=identifyMenu();
    if (menu==FileMenu::ReadError || menu==FileMenu::Invalid)
        r.flag(Files,Severity::Error,"Check xmenu.dat");
    else if (menu==FileMenu::Missing) r.flag(Files,Severity::Warning,"Missing xmenu.dat");
    r.set(Files,5,"xmenu.dat",kind(menu),menu==FileMenu::Xulu?lime:
          menu==FileMenu::Stock?muted:menu==FileMenu::Missing?amber:coral);
    struct stat st;
    uint32_t sum;
    bool ok=false;
    if (!stat("fat:/xmenu.dat",&st) && S_ISREG(st.st_mode) && st.st_size>0 && st.st_size<=0x200000) {
        FILE *f=fopen("fat:/xmenu.dat","rb");
        if (f) {
            ok=readCrc(f,0,st.st_size,sum);
            if (fclose(f)) ok=false;
        }
    }
    char value[32];
    snprintf(value,sizeof(value),"%08lX",(unsigned long)(ok?sum:0));
    if (!ok && (menu==FileMenu::Stock || menu==FileMenu::Xulu))
        r.flag(Files,Severity::Warning,"Menu CRC unavailable");
    r.set(Files,6,"Menu CRC32",ok?value:"Unavailable",ok?ink:amber);
    sizeRow(r,Saves,0,"XMENU.BAK","fat:/DSYSTEM/XMENU.BAK",true);
    resources(r);
    sizeRow(r,Saves,2,"SAVETYPE.SDB","fat:/DSYSTEM/SAVETYPE.SDB");
    sizeRow(r,Saves,3,"SYSTEM.SDB","fat:/DSYSTEM/SYSTEM.SDB");
}
}
