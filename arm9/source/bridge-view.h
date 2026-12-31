#pragma once
#include "ui-font.h"
#include <stdio.h>
#include <string.h>
#include "native/compact-stdio.h"

// The bridge renders only when a key or a boot step changes. Both screens
// share one scratch bitmap. No fonts or graphics are read from the card.
namespace bridge {
using Pixel=uint16_t;
constexpr Pixel rgb(int r,int g,int b) { return 0x8000|r|(g<<5)|(b<<10); }
constexpr Pixel bg=ui::diskBackground, card=rgb(3,3,4), rule=rgb(6,6,7),
    highlight=rgb(2,7,9),
    ink=rgb(30,31,31), muted=rgb(20,21,23), cyan=rgb(7,27,30),
    lime=rgb(12,29,21), amber=rgb(31,24,10), coral=rgb(31,14,12);
constexpr int rows=7, pages=6;
enum Page { Trace, System, Files, Saves, Tools, Messages };
enum Action { Launch, Browse, USB, Diagnostics, SaveStatus, Storage, Format, Stock, ActionCount };
struct Choice { const char *title,*first,*second,*hint; };
constexpr Choice choices[]={
    {"Boot XMenu/XuluMenu","XuluMenu starts directly.","Stock XMenu uses uDisk.","Checks the root xmenu.dat"},
    {"Browse files","Browse the N-Card and check","DS homebrew before launch.","B returns to recovery"},
    {"Enter USB mode","Connect to a computer with","a D12 or D14 Slot-2 adapter.","Eject on the PC before removal"},
    {"Run diagnostics","Check the three built-in tools,","storage, files and saves.","Read only   /   Six steps"},
    {"Check save status","Inspect saves and read SRAM","twice without writing.","Not a battery retention test"},
    {"View storage and boot","Check free space, startup files","and the menu checksum.","L / R to switch reports"},
    {"Format N-Card","Quick or Full format.","Erases all games and saves.","A  Format options"},
    {"Boot stock uDisk","Boot once without installing.","Check saves before handoff.","A  Options and format menu"}
};
struct Row {
    const char *key;
    char value[64];
    Pixel color;
};
enum class Severity { Clear, Notice, Warning, Error };
struct Finding {
    Severity level;
    const char *reason;
};
struct Report {
    Row data[pages][rows];
    int page, step;
    bool verbose, busy, failed, saveBlocked;
    const char *reason;
    unsigned scanStage; // Zero outside diagnostics. Mount and settings share a stage.
    int selected, slide;
    bool details, confirm, preview;
    Finding findings[pages];
    bool warning;
    bool rescue, unchecked, sramFault, formatMenu;

    enum FormatState { Closed, Options, Review, Progress, Success, Stopped } formatState;
    bool fullFormat;
    unsigned clusterKiB, fatBits;
    char formatInfo[44];
    bool startup;
    int firstLine;

    void flag(int p,Severity level,const char *why) {
        if (level>findings[p].level) findings[p]={level,why};
    }
    void summarize(bool full) {
        // Quick reports keep the page requested by the user. A full scan
        // prioritizes errors over warnings, and save issues on ties.
        int target=full?Files:selected==SaveStatus?Saves:System;
        int worst=target;
        if (full) {
            worst=Saves;
            const int checks[]={Tools,Files,System};
            for (int p:checks)
                if (findings[p].level>findings[worst].level) worst=p;
            if (findings[worst].level!=Severity::Clear) target=worst;
        } else if (target==System && findings[Files].level>findings[System].level) {
            worst=Files;
        }
        page=target;
        const auto &result=findings[worst];
        failed=result.level==Severity::Error;
        warning=result.level==Severity::Warning || result.level==Severity::Notice;
        reason=result.reason?result.reason:full?"Scan complete":"Check complete";
    }
    void set(int p,int i,const char *key,const char *value,Pixel color=ink) {
        Row &row=data[p][i];
        row.key=key;
        size_t n=0;
        while (n+1<sizeof(row.value) && value[n]) { row.value[n]=value[n]; ++n; }
        row.value[n]=0;
        row.color=color;
    }
    void append(int p,const char *key,const char *value,Pixel color) {
        auto &list=data[p];
        int n=0;
        while (n<rows && list[n].key) ++n;
        if (n==rows) {
            memmove(list,list+1,(rows-1)*sizeof(Row));
            --n;
        }
        set(p,n,key,value,color);
    }
    void start(const char *label) {
        ++step;
        append(Trace,label,"Running",cyan);
    }
    void finish(const char *value,Pixel color=lime) {
        int i=step<rows?step-1:rows-1;
        set(Trace,i,data[Trace][i].key,value,color);
    }
};
// Split at word boundaries, falling back to a glyph boundary for long paths.
inline const char *takeLine(const char *s,char (&line)[64],int width) {
    const char *end=s,*space=nullptr;
    int used=0;
    while (*end) {
        const char *next=end;
        int w=ui::glyph(ui::next(next))[0];
        if (used+w>width || next-s>=int(sizeof line)) break;
        if (*end==' ') space=end;
        used+=w;
        end=next;
    }
    if (*end && *end!=' ' && space && space>s) end=space;
    memcpy(line,s,end-s);
    line[end-s]=0;
    while (*end==' ') ++end;
    return end;
}

struct Canvas {
    Pixel pixels[256*192];
    void box(int x,int y,int w,int h,Pixel color,int radius=0) {
        for (int j=0;j<h;++j) {
            int edge=j<h-1-j?j:h-1-j;
            int d=edge<radius?radius-edge:0;
            int cut=d>=5?4:d>=3?2:d?1:0;
            for(int i=cut;i<w-cut;++i) pixels[(y+j)*256+x+i]=color;
        }
    }
    void text(int x,int y,int w,const char *s,Pixel color,ui::Align a=ui::Left) {
        ui::label(pixels,x,y,w,s,color,a);
    }
    void center(int y,const char *s,Pixel color) { text(5,y,246,s,color,ui::Center); }
    void base() {
        box(0,0,256,192,bg);
        box(0,0,256,2,cyan);
    }
    void brand() {
        // Compact redraw of the floppy for the 16 pixel title bar.
        static constexpr char icon[] =
#include "xuludisk-small.inc"
        ;
        static_assert(sizeof(icon)==16*16+1);
        for (int i=0;i<256;++i) {
            char v=icon[i];
            if (v!='.') pixels[(6+i/16)*256+10+i%16]=
                v=='E'?rgb(11,12,14):v=='W'?ink:v=='S'?rgb(23,25,27):v=='B'?rgb(5,5,6):rgb(1,1,1);
        }
        text(32,6,118,"XuluDisk v0.6.3",ink);
    }
    static constexpr Pixel paper=rgb(30,30,31), black=rgb(2,3,4);
    // Return the total line count even for rows outside the visible window.
    int reportLines(const Report &r,bool draw) {
        int n=0;
        auto line=[&](const char *label,const char *value,Pixel color) {
            const int pos=n++-r.firstLine;
            if (!draw || pos<0 || pos>=rows) return;
            const int y=52+pos*19;
            if (pos) box(16,y-2,224,1,rule);
            if (label) {
                const int w=ui::measure(label);
                text(16,y,w,label,muted);
                text(16+w+6,y,218-w,value,color,ui::Right);
            } else text(16,y,224,value,color);
        };
        for (const Row &row:r.data[r.page]) {
            if (!row.key) break;
            if (r.page!=Messages && ui::measure(row.key)+ui::measure(row.value)<=218) {
                line(row.key,row.value,row.color);
                continue;
            }
            char part[64];
            if (r.page!=Messages)
                for (auto key=row.key;*key;) {
                    key=takeLine(key,part,224);
                    line(nullptr,part,muted);
                }
            for (const char *value=row.value;*value;) {
                value=takeLine(value,part,224);
                line(nullptr,part,row.color);
            }
        }
        return n;
    }
    void startupPage(const Report &r,bool lower) {
        const Pixel blue=rgb(2,10,18), line=rgb(23,26,29);
        box(0,0,256,192,paper);
        // Leave space for live save messages from the console overlay.
        if (lower) {
            box(14,151,228,1,line);
            center(161,"Keep power connected",blue);
            return;
        }
        text(13,10,142,"XuluDisk",blue);
        text(140,10,103,"Starting",blue,ui::Right);
        box(13,33,230,1,line);
        for (int i=0;i<rows;i++) {
            const Row &row=r.data[Trace][i];
            if (!row.key) break;
            int y=42+i*20;
            const int width=ui::measure(row.key);
            text(13,y,width<224?width:224,row.key,black);
            if (width<224) text(19+width,y,224-width,row.value,row.color==cyan?blue:black,ui::Right);
        }
    }
    void top(const Report &r) {
        base();
        brand();
        text(139,6,106,r.verbose?"Y  Verbose on":"Y  Verbose off",r.verbose?lime:muted,ui::Right);
        if (r.formatState) {
            center(35,"Format N-Card",cyan);
            box(8,58,240,124,card,6);
            center(69,r.fullFormat?"Full Format":"Quick Format",ink);
            center(91,r.fatBits==12?"FAT12 64 KiB (recommended)":
                      r.fatBits==32?"FAT32 16 KiB (experimental)":
                      r.clusterKiB==64?"FAT16 64 KiB (recommended)":
                      r.clusterKiB==32?"FAT16 32 KiB":"FAT16 16 KiB",r.clusterKiB==64?lime:amber);
            center(119,r.clusterKiB!=64?"Stock boot untested":
                       r.fullFormat?"Tests each usable block.":"Skips the full block test.",muted);
            center(145,"Erases games, saves and menu!",coral);
            return;
        }
        if (!r.details && !r.busy) {
            const Choice &item=choices[r.selected];
            text(12,30,170,r.confirm?"Confirm action":"Recovery",cyan);
            text(170,30,74,r.preview?"Preview":"N-Card",muted,ui::Right);
            box(8,51,240,132,card,6);
            center(64,r.formatMenu && r.confirm?"Stock format menu":item.title,ink);
            box(23,88,210,1,rule);
            if (r.confirm && (r.formatMenu || r.rescue)) {
                center(98,r.formatMenu?"Opening the menu only.":"Stock takes control.",ink);
                center(118,"Back up games and saves.",muted);
                center(151,r.preview?"Preview only":"B  Stay in XuluDisk",cyan);
                return;
            }
            center(98,item.first,muted);
            center(116,item.second,muted);
            const char *hint=item.hint;
            if (r.confirm && r.selected!=USB) hint=r.preview?"Preview only":"No firmware installation";
            else if (r.preview && r.selected==Format) hint="Preview only   /   No format";
            else if (r.preview && r.selected==USB) hint="DSi has no Slot-2";
            else if (r.preview && (r.selected==Launch || r.selected==Stock)) hint="Preview only   /   No launch";
            else if (r.sramFault && (r.selected==Format || r.selected==Stock || r.selected==USB || r.selected==Launch)) hint="Check SRAM before reboot";
            else if (r.saveBlocked && (r.selected==Format || r.selected==Stock || r.selected==USB)) hint="Locked after save failure";
            if (!r.confirm && r.failed && r.reason && !strcmp(r.reason,"N-Card filesystem did not mount"))
                hint="Run Check Cart in nrioTool";
            center(151,hint,(r.confirm||r.saveBlocked)?amber:cyan);
            return;
        }
        const char *titles[]={"Boot trace","System","Boot files","Save checks","Built-in tools","Loader messages"};
        text(12,29,178,titles[r.page],cyan);
        for (int i=0;i<pages;++i) {
            auto level=r.findings[i].level;
            Pixel dot=level==Severity::Error?coral:level==Severity::Clear?rule:amber;
            box(179+i*11,35,8,4,i==r.page?cyan:dot,1);
        }
        box(8,49,240,136,card,6);
        auto &list=r.data[r.page];
        if (r.page==Trace && r.step==1 && !r.busy) {
            box(16,73,224,1,rule);
            center(84,"Recovery is ready",ink);
            center(106,"No filesystem needed for uDisk.",muted);
            center(133,"X   Check files and saves",cyan);
            center(152,"Hold X on boot for a live trace.",muted);
        }
        if (!list[0].key) {
            center(100,r.page==Messages?"No loader messages":"No scan yet",ink);
            center(119,r.page==Messages?"This log stays in RAM.":"Press X to run diagnostics.",muted);
        }
        int total=reportLines(r,true);
        if (total>rows && r.details) {
            box(249,52,3,130,rule);
            int size=130*rows/total;
            box(249,52+(130-size)*r.firstLine/(total-rows),3,size,cyan);
        }
    }
    void bottom(const Report &r) {
        base();
        if (r.formatState) {
            box(8,14,240,164,card,6);
            if (r.formatState==Report::Options) {
                center(26,"XuluDisk format options",cyan);
                center(54,r.fullFormat?"Up / Down     < Full >":"Up / Down     < Quick >",ink);
                center(79,r.fatBits==12?"< FAT12 64 KiB >":r.fatBits==32?"< FAT32 16 KiB >":r.clusterKiB==16?"< FAT16 16 KiB >":r.clusterKiB==32?"< FAT16 32 KiB >":"< FAT16 64 KiB >",ink);
                center(111,r.unchecked?"Cannot check pending saves.":"Back up all cart files first.",amber);
                center(145,"A  Review     B  Cancel",cyan);
            } else if (r.formatState==Report::Review) {
                center(24,"Erase ALL N-Card files?",coral);
                center(50,"This cannot be undone.",ink);
                center(72,r.unchecked?"FAT unreadable. Saves at risk.":"Restore files via USB or SD.",r.unchecked?amber:muted);
                center(94,"Keep power connected.",amber);
                center(123,"Release buttons, then hold",ink);
                center(146,"L + R + A  Erase     B  Cancel",cyan);
            } else {
                bool working=r.formatState==Report::Progress, ok=r.formatState==Report::Success;
                center(31,working?"Formatting...":ok?"Format complete":"Format stopped",working?cyan:ok?lime:coral);
                center(64,r.reason,ink);
                center(87,r.formatInfo,muted);
                if (!working) center(117,ok?"Restore menu and files.":"Check cart with nrioTool.",ink);
                center(148,working?"Do not turn off power.":"Power off the console.",amber);
            }
            return;
        }
        if (r.scanStage) {
            center(13,"Diagnostics",ink);
            box(15,43,226,104,card,6);
            box(73,55,20,17,cyan,4);
            text(73,55,20,"X",bg,ui::Center);
            text(102,55,100,"Scanning...",cyan);
            center(83,r.reason,ink);
            for (unsigned i=0;i<6;++i)
                box(28+i*34,108,30,6,i+1<r.scanStage?lime:i+1==r.scanStage?cyan:rule,2);
            char step[]="Step 1 of 6";
            step[5]='0'+r.scanStage;
            center(121,step,muted);
            center(163,"Keep power connected",amber);
            return;
        }
        if (r.busy) {
            center(65,"Working",ink);
            center(89,r.reason,cyan);
            center(156,"Keep power connected",amber);
            return;
        }
        if (r.confirm) {
            box(8,20,240,152,card,6);
            if (r.formatMenu) {
                center(30,"Open stock format menu?",amber);
                center(55,r.rescue?"Save status unknown.":"Back up files first.",coral);
                center(78,"Quick and Full erase files.",ink);
                center(101,"Cancel is selected first.",muted);
                center(137,r.preview?"Y  End preview    B  Back":"Y  Open menu    B  Back",cyan);
            } else if (r.selected==USB && !r.rescue) {
                center(35,"Enter USB mode",amber);
                center(70,"PC will have write access.",ink);
                center(93,"Eject before disconnecting.",muted);
                center(137,"A  Enter USB      B  Cancel",cyan);
            } else if (r.rescue) {
                center(29,r.selected==USB?"USB via stock uDisk":"Stock rescue",amber);
                center(52,"Save status unknown.",coral);
                center(72,"Unsaved progress may be lost.",ink);
                center(92,r.selected==USB?"PC access may write files.":"Stock may offer a format.",ink);
                center(112,"Formatting erases files.",amber);
                center(143,"X  Boot once      B  Cancel",cyan);
            } else {
                center(29,"Stock uDisk 1.45",amber);
                center(55,"Stock startup rules apply.",ink);
                center(78,"Formatting erases files.",amber);
                center(99,"X  Stock format menu",cyan);
                if (r.unchecked) center(119,"Y  Rescue without FAT check",muted);
                center(147,r.preview?"B  Back":r.unchecked?"A  Check & boot    B  Back":"A  Boot once      B  Cancel",cyan);
            }
            return;
        }
        const Pixel status=r.failed?coral:r.warning?amber:cyan;
        char first[64];
        const char *second=takeLine(r.reason?r.reason:"",first,240);
        text(8,4,240,first,status);
        if (*second) text(8,20,240,second,status);
        const int pitch=*second?16:18;
        const int start=*second?39:23;
        box(6,start-1,244,pitch*ActionCount+2,card,5);
        int y=start+pitch*r.selected+r.slide*pitch/18;
        box(9,y,238,pitch,cyan,3);
        box(10,y+1,236,pitch-2,highlight,2);
        for (int i=0;i<ActionCount;++i) {
            int row=start+(pitch-16)/2+pitch*i;
            bool locked=((i==Format || i==Stock || i==USB) && (r.saveBlocked || r.sramFault)) || (i==Launch && r.sramFault);
            bool disabled=locked || (r.preview && (i==Format || i==USB || i==Stock || i==Launch));
            text(18,row,153,choices[i].title,disabled?muted:ink);
            if (disabled) {
                text(171,row,66,locked?"Locked":i==USB?"No Slot-2":"Preview",locked?amber:muted,ui::Right);
            } else {
                Pixel accent=i==r.selected?cyan:muted;
                if (i==Diagnostics) text(183,row,35,"X",accent,ui::Right);
                if (i==Stock) text(183,row,35,"1.45",accent,ui::Right);
                for (int d=0;d<=4;++d) {
                    box(228+d,row+4+d,2,1,accent);
                    box(228+d,row+12-d,2,1,accent);
                }
            }
        }
        center(171,r.details ? (reportLines(r,false)>rows ?
            "Left/Right Scroll   L/R Page   B Back":"A Select    B Back    L/R Page") :
            "A Select    X Scan    L/R Reports",muted);
    }
};
}
