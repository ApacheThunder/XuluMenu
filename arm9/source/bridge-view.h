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
struct Row {
    const char *key;
    char value[64];
    Pixel color;
};
struct Report {
    Row data[pages][rows];
    int page, step;
    bool verbose, busy, failed, saveBlocked;
    const char *reason;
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
        text(32,6,118,"XuluDisk",ink);
        text(139,6,106,"v0.3",muted,ui::Right);
    }
    void top(const Report &r) {
        base();
        brand();
        const char *titles[]={"Boot trace","System","Boot files","Save checks","Built-in tools","Loader messages"};
        text(12,29,178,titles[r.page],cyan);
        for (int i=0;i<pages;++i) box(179+i*11,35,8,4,i==r.page?cyan:rule,1);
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
        for (int i=0;i<rows && list[i].key;++i) {
            int y=52+i*19;
            if (i) box(16,y-2,224,1,rule);
            auto &row=list[i];
            if (r.page==Messages) text(16,y,224,row.value,row.color);
            else {
                text(16,y,111,row.key,muted);
                text(129,y,111,row.value,row.color,ui::Right);
            }
        }
    }
    void bottom(const Report &r) {
        base();
        box(16,16,55,1,rule); box(185,16,55,1,rule);
        center(8,r.busy?"Working":"Recovery",ink);
        center(27,r.reason,r.failed?coral:cyan);
        box(15,50,226,100,card,6);
        const char *keys[]={"A","B","X","Y"};
        const char *actions[]={"Boot stock uDisk","Start XuluMenu","Run diagnostics","Verbose boot"};
        for (int i=0;i<4;++i) {
            int y=55+i*24;
            if (i) box(25,y-4,206,1,rule);
            Pixel key=r.busy || (!i && r.saveBlocked)?muted:cyan;
            box(26,y,20,17,key,4);
            text(26,y,20,keys[i],bg,ui::Center);
            text(55,y,163,actions[i],key==muted?muted:ink);
            if (i==3) text(188,y,40,r.verbose?"On":"Off",r.verbose?lime:muted,ui::Right);
        }
        center(153,"L / R   Reports       Down   Files",muted);
        if (r.saveBlocked) center(172,"Save pending. Stock boot locked.",amber);
        else if (r.busy) center(172,"Keep power connected",amber);
        else center(172,"START + SELECT + A   Format menu",amber);
    }
};
}
