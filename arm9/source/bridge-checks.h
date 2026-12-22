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

inline void sizeRow(Report &r,int page,int row,const char *label,const char *path) {
    struct stat st;
    if (stat(path,&st)) {
        bool absent=errno==ENOENT;
        if (!absent) r.flag(page,Severity::Error,page==Saves?"Save file read error":"Boot file read error");
        else if (page==Saves) r.flag(page,Severity::Warning,"Check save files");
        r.set(page,row,label,absent?"Absent":"Stat failed",absent?(page==Saves?amber:muted):coral);
    } else if (!S_ISREG(st.st_mode) || st.st_size<=0) {
        r.flag(page,Severity::Error,page==Saves?"Invalid save file":"Invalid boot file");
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

// Stock boot honors numbered overrides. Never present another program
// as XMenu just because it has a non-Xulu header.
inline const char *stockMenuCheck(const char *path) {
    struct stat st;
    for (unsigned i=2;i<5;++i) {
        if (!stat(bootFiles[i],&st)) return "Autorun has priority";
        if (errno!=ENOENT) return "Autorun read error";
    }
    if (stat(path,&st) || !S_ISREG(st.st_mode)) return "Menu read error";
    if (st.st_size!=0xc0000 && st.st_size!=0x100000 && st.st_size!=0x140000) return "Unknown xmenu.dat";
    FILE *f=fopen(path,"rb");
    if (!f) return "Menu open failed";
    uint32_t crc=0;
    bool ok=readCrc(f,0,st.st_size,crc) && fgetc(f)==EOF && !ferror(f);
    if (fclose(f) || !ok) return "Menu read error";
    // Whole-file matches for manual handoff to stock uDisk only.
    // Older menus may lack the resources needed for 4 Mbit saves.
    static constexpr struct { unsigned bytes, crc; } menus[] = {
        {0x140000,0xd766d235}, // bundled stock XMenu
        {0x100000,0x0eb6af26}, // DSLinker_v1.39_v2.39.rar
        {0x100000,0xc23c762d}, // DSLinker_v1.45_v2.53_method2.rar
        {0x100000,0xb20bc417}, // DSLinker_xMenu_v2.55.zip
        {0x100000,0xc56409db}, // DS_Fire_Link_XMenu_v2.43.zip
        {0x100000,0xe5cad68b}, // MK5_v1.39_v2.42.zip
        {0x100000,0xdaf93007}, // NCard_v1.33beta.zip
        {0x100000,0x39e1f72b}, // NCard_v1.41.zip
        {0x100000,0x9b546d3c}, // NCard_v1.42_v2.47.zip
        {0x100000,0x80addc78}, // NCard_v1.43_v2.49.zip
        {0x100000,0x0b20bf6f}, // NCard_v1.44_v2.50_v23.zip
        {0x100000,0x8ac5f538}, // NCard_v1.45_v2.52_v24.zip
        {0x100000,0xcb9dcb03}, // NCard_v1.45_v2.53_v25.zip
        {0x100000,0xbf1c41c5}, // NCard_xMenu_v2.54_v26.zip
        {0x100000,0x721c4854}, // NCard_xMenu_v2.55_v27.zip
        {0x140000,0xc0065d02}, // DS_Fire_Link_XMenu_v2.54.zip
        {0x140000,0xeb9a248c}, // DS_Fire_Link_v1.45_v2.55.rar
        {0x140000,0x218465ab}, // MK5_v1.45_v2.52.zip
        {0x140000,0xeca3109a}, // MK5_v1.45_v2.53.zip
        {0x140000,0xd3743a04}, // MK5_v1.45_v2.54.zip
        {0x140000,0x1dc78c29}, // MK5_v1.45_v2.56.zip
        {0x140000,0x403fb6be}, // Ultra_FlashPass_EX_v1.45_XMenu_v2.52.zip
        {0xc0000,0x1699663c}, // DSLinker_OS_stable_139_242.rar
        {0xc0000,0x829bd09a}, // DSLinker_v1.40_v2.43_method2.rar
    };
    for (const auto &menu:menus)
        if ((unsigned)st.st_size==menu.bytes && crc==menu.crc) return nullptr;
    return "Unknown xmenu.dat";
}

// Compare only the resources consumed by bank_try_patch. No NAND commands,
// save writeback, cleanup of empty journals or configuration changes here.
inline void resources(Report &r) {
    FILE *f=fopen("fat:/DSYSTEM/XMENU.BAK","rb");
    if (!f) {
        bool absent=errno==ENOENT;
        r.flag(Saves,absent?Severity::Warning:Severity::Error,"Check XMENU.BAK");
        r.set(Saves,1,"4 Mbit resources",absent?"No backup":"Open failed",absent?amber:coral);
        return;
    }
    uint32_t sum;
    bool ok=readCrc(f,0x4559c,0x314,sum) && sum==0x39f3fd0c &&
            readCrc(f,0x88e50,0x1f4,sum) && sum==0xa6926f0e &&
            readCrc(f,0x891d8,0x1960,sum) && sum==0x8c36de51;
    if (fclose(f)) ok=false;
    if (!ok) r.flag(Saves,Severity::Error,"Check XMENU.BAK");
    r.set(Saves,1,"4 Mbit resources",ok?"3 CRCs OK":"Check failed",ok?lime:coral);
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
    sizeRow(r,Saves,0,"XMENU.BAK","fat:/DSYSTEM/XMENU.BAK");
    resources(r);
    sizeRow(r,Saves,2,"SAVETYPE.SDB","fat:/DSYSTEM/SAVETYPE.SDB");
    sizeRow(r,Saves,3,"SYSTEM.SDB","fat:/DSYSTEM/SYSTEM.SDB");
}
}
