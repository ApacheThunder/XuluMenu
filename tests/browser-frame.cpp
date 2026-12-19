#include "../arm9/source/browser-frame.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

using namespace browser;
static Frame frame;
static Pixel top[pixels],bottom[pixels];

static int publish(unsigned dirty) {
    int count=0,last=-1;
    frame.transfer(dirty,[&](bool sub,int at,const Pixel *data,unsigned bytes) {
        assert(at>=last && at*2+bytes<=sizeof(top));
        assert((uintptr_t(data)&3)==0);
        memcpy((sub?bottom:top)+at,data,bytes);
        last=at;
        ++count;
    });
    assert(!memcmp(top,frame.upper,sizeof(top)));
    assert(!memcmp(bottom,frame.lower,sizeof(bottom)));
    return count;
}

static void checkScrollbar(const char *names[],bool legacy) {
    static Frame test;
    test.skin.legacy=legacy;
    const Pixel base=rgb(0,0,0);
    for (auto &p:test.skin.bottom) p=base;
    for (auto &entry:test.entries) entry.reset(true);
    const Pixel track=legacy?shade(base,test.skin.colors[Track],test.skin.colors[Thumb]):test.skin.colors[Track];
    const Pixel thumb=legacy?shade(track,test.skin.colors[Accent]):test.skin.colors[Thumb];
    const int lengths[]={0,1,4,5,6,7,8,9,10,12,100,32000};
    for (int n:lengths) {
        int previous=-1;
        const int steps=n>100?100:n;
        for (int step=0;step<=steps;++step) {
            int index=step==steps?0:step*(n-1)/(steps>1?steps-1:1);
            int remaining=n-index+index%rows;
            test.count=remaining<rows?remaining:rows;
            test.compose("fat:/games",names,index,n,512,1709251200);
            int first=-1,end=-1;
            for (int y=0;y<154;++y) {
                Pixel p=test.lower[(rowTop+y)*width+251];
                if (n<=rows) { assert(p==track); continue; }
                assert(p==thumb || p==track);
                if (p==thumb) {
                    if (first<0) first=y;
                    else assert(y==end);
                    end=y+1;
                }
            }
            if (n<=rows) continue;
            int expected=(154*4+n/2)/n;
            assert(first>=0 && end-first==(expected<5?5:expected));
            if (!index) assert(first==0);
            else assert(first>previous);
            if (index==n-1) assert(end==154);
            const int travel=154-(end-first);
            assert(abs(first*(n-1)-index*travel)<=(n-1)/2);
            previous=first;
        }
    }
}

static void checkMotion(const char *names[],bool themed) {
    static Frame scene;
    scene.skin.legacy=themed;
    const Pixel base=rgb(0,0,0);
    for (auto &p:scene.skin.bottom) p=base;
    for (auto &b:scene.entries) b.reset(true);
    scene.count=4;
    scene.compose("fat:/",names,0,10,0,1709251200);
    auto checkOutline=[&]() {
        Pixel edge=themed?shade(base,ui::blend(scene.skin.colors[Box],white,scene.glow)):ui::blend(scene.skin.colors[Accent],white,scene.glow);
        int y=scene.picker.y;
        for (int dy=0;dy<rowHeight;++dy) {
            const Pixel *line=scene.lower+(y+dy)*width;
            int side=themed?2:3;
            for (int x=0;x<side;++x)
                assert(line[5+x]==edge && line[245-x]==edge);
            if (dy && dy<rowHeight-1)
                assert(line[5+side]!=edge && line[245-side]!=edge);
            assert(line[4]==base && line[246]==base);
        }
    };
    checkOutline();
    int previous=rowTop, thumb=rowTop;
    scene.compose("fat:/",names,1,10,0,scene.now,true);
    for(int i=0;i<Frame::duration;++i) {
        if (i) assert(scene.tick(scene.now));
        assert(scene.picker.y>previous && scene.picker.thumb>thumb);
        previous=scene.picker.y; thumb=scene.picker.thumb;
        checkOutline();
    }
    assert(previous==rowTop+rowStep && thumb==scene.target.thumb);
    assert(scene.tick(scene.now)==0);
    scene.compose("fat:/",names,2,10,0,scene.now,true);
    scene.tick(scene.now);
    previous=scene.picker.y;
    scene.compose("fat:/",names,0,10,0,scene.now,true);
    assert(scene.origin.y==previous && scene.picker.y<previous && scene.picker.y>rowTop);
    for(int i=0;i<Frame::duration;++i) scene.tick(scene.now);
    assert(scene.picker.y==rowTop && scene.picker.thumb==rowTop);
    scene.compose("fat:/new",names,0,3,0,scene.now,false);
    assert(scene.step==Frame::duration && !scene.picker.size);
}

static void titlePanels() {
    static Frame f;
    const char *names[]={"A long scrolling name for a title with a changing number of lines.nds"};
    f.count=1;
    auto &b=f.entries[0];
    for (int n:{3,0,1,2,3}) {
        b.reset(false);
        b.valid=true;
        for (int i=0;i<n;++i) strcpy(b.title[2-i],"Banner");
        f.compose("fat:/",names,0,1,512,1709251200);
        const int topY=titleCenter-(n+1)*8-6, end=2*titleCenter-topY;
        assert(topY>=94 && end<=176 && f.nameY==topY+6);
        assert(f.upper[topY*width+4]==f.skin.colors[Accent]);
        assert(f.upper[(topY-1)*width+4]==f.skin.top[(topY-1)*width+4]);
        assert(f.upper[(end-1)*width+4]!=f.skin.top[(end-1)*width+4]);
        assert(f.upper[end*width+4]==f.skin.top[end*width+4]);
        for(int tick=0;tick<62;++tick) {
            unsigned dirty=f.tick(f.now);
            if (tick>=59) assert(dirty==Frame::span(f.nameY,ui::lineHeight));
        }
    }
    puts("PASS dynamic title height, blank lines, padding and marquee bounds");
}

static void effects() {
    static Frame test;
    const char *titles[]={"First","A deliberately long filename with accents and Pokémon.nds","Third","Fourth"};
    test.count=4;
    test.battery=0x8b;
    for (int i=0;i<pixels;++i) test.skin.top[i]=rgb(9,17,24);
    for (int i=0;i<4;++i) test.entries[i].reset(!i);
    test.compose("fat:/",titles,0,10,0,1709251200);
    const int panelPixel=(test.nameY-titlePadding+2)*width+18;
    Pixel panel=test.upper[panelPixel];
    assert(panel!=test.skin.colors[Head] && panel!=test.skin.top[panelPixel]);
    assert(test.nameY==120);
    test.clockBar(test.now+1);
    Pixel header=test.upper[100];
    test.clockBar(test.now+2);
    assert(test.upper[100]==header && header!=test.skin.colors[Head]);
    const int at=(30+14*2)*width+96+16*2;
    Pixel original=test.upper[at];
    test.compose("fat:/",titles,1,10,0,1709251200,true);
    Pixel mixed=test.upper[at];
    assert(test.glow && mixed!=original);
    for (int i=1;i<Frame::duration;++i) test.tick(test.now);
    assert(!test.glow && test.upper[at]!=mixed && test.upper[at]!=original);
    assert(test.upper[5*width+77]==rgb(8,31,16));
    for (int i=Frame::duration-1;i<59;++i) test.tick(test.now);
    assert(!test.nameOffset);
    for (int i=0;i<12;++i) test.tick(test.now);
    assert(test.nameOffset>0);
    static Pixel caption[width*ui::lineHeight];
    memcpy(caption,test.top+test.nameY*width,sizeof(caption));
    test.moveName(test.nameOffset);
    assert(!memcmp(caption,test.top+test.nameY*width,sizeof(caption)));
    test.compose("fat:/",titles,4,10,0,1709251200,true);
    assert(test.direction==1 && !test.nameOffset);
    for (int i=1;i<Frame::duration;++i) test.tick(test.now);
    assert(!test.direction);
    test.compose("fat:/",titles,3,10,0,1709251200,true);
    assert(test.direction==-1);
    test.motion=false;
    test.compose("fat:/",titles,1,10,0,1709251200,true);
    assert(!test.direction && test.step==Frame::duration);
    for (int i=0;i<120;++i) assert(!test.tick(test.now));
    puts("PASS preview blend, glow, charging, marquee, page slides and reduced motion");
}

static void alternateDesktop() {
    static Frame f;
    auto &skin=f.skin;
    skin.useXMenu();
    constexpr Pixel blue=rgb(0,0,18), green=rgb(0,17,0);
    skin.alternate=static_cast<Pixel *>(malloc(sizeof(skin.bottom)));
    assert(skin.alternate);
    for (int i=0;i<pixels;++i) {
        skin.bottom[i]=blue;
        skin.alternate[i]=green;
    }
    for (auto &b:f.entries) b.reset(true);
    const char *names[]={"a","b","c","d"};
    auto select=[&](int index,Pixel target,int dir) {
        f.count=index>=8?2:4;
        f.compose("fat:/",names,index,10,0,1709251200,true);
        assert(f.direction==dir && skin.desktop[0]==target);
        if (dir) {
            // Sample the unpainted row gap on both sides of the seam.
            int base=(rowTop+rowHeight)*width;
            assert(f.bottom[base+1]!=f.bottom[base+240]);
            assert(f.bottom[base+(dir>0?240:1)]==target);
        }
        for (int i=1;i<Frame::duration;++i) f.tick(f.now);
        assert(f.direction==0);
        assert(f.bottom[90*width]==target);
        assert(f.bottom[(rowTop+3)*width+11]==target);
        assert(f.bottom[0]==shade(target,skin.colors[Head],skin.colors[HeadText]));
        assert(f.bottom[191*width]==shade(target,skin.colors[Foot],skin.colors[FootText]));
        assert(f.bottom[(rowTop+f.active*rowStep)*width+5]==shade(target,skin.colors[Box]));
        assert(f.top[90*width]==skin.top[90*width]);
    };
    select(0,blue,0);
    select(3,blue,0);
    select(4,green,1);
    select(5,green,0);
    select(3,blue,-1);
    select(9,green,1);
    select(0,blue,-1);
    f.motion=false;
    select(4,green,0);
    select(8,blue,0);
    select(0,green,0);
    assert(skin.bottom[0]==blue && skin.alternate[0]==green);
    puts("PASS alternate desktops, seam, backward, wrap, row refresh and motion off");
}

int main(int argc,char **argv) {
    alternateDesktop();
    titlePanels();
    effects();
    const char *names[]={"first","second","third","fourth"};
    checkScrollbar(names,false);
    checkScrollbar(names,true);
    puts("PASS selected-entry scrollbar for both skins, partial pages, wrap and large directories");
    checkMotion(names,false);
    checkMotion(names,true);
    puts("PASS proportional track, closed edges, eased motion, reversal and directory reset");
    frame.freeBytes=1500000;
    for (int i=0;i<pixels;++i) {
        frame.skin.top[i]=0x8000|(i&0x7fff);
        frame.skin.bottom[i]=0x8000|((i*3)&0x7fff);
    }
    for (int i=0;i<rows;++i) frame.entries[i].reset(i==0);
    constexpr unsigned all=Frame::all|(Frame::all<<Frame::strips);
    for (int i=0;i<120;++i) {
        int selected=i%10;
        frame.count=selected<8?4:2;
        static Pixel before[2][pixels];
        memcpy(before[0],top,sizeof(top)); memcpy(before[1],bottom,sizeof(bottom));
        frame.compose("fat:/games",names,selected,10,512,1709251200,i!=0);
        assert(!memcmp(top,before[0],sizeof(top)));
        assert(!memcmp(bottom,before[1],sizeof(bottom)));
        assert(publish(all)==Frame::strips*2);
        for (int t=1;t<Frame::duration;++t) publish(frame.tick(frame.now));
        assert(publish(frame.tick(frame.now))==0);
        static Pixel atRest[pixels];
        memcpy(atRest,frame.lower,sizeof(atRest));
        frame.compose("fat:/games",names,selected,10,512,frame.now);
        assert(!memcmp(atRest,frame.lower,sizeof(atRest)));
        assert(publish(frame.tick(frame.now+1))==1);
    }
    puts("PASS 120 selection changes, page boundaries, wrapping, idle and clock");
    if (argc>1) {
        frame.count=rows;
        for (auto &b:frame.entries) {
            FILE *f=fopen(argv[1],"rb");
            assert(f); b.load(f); fclose(f); assert(b.frame);
        }
        frame.compose("fat:/games",names,1,4,512,1709251200);
        publish(all);
        int updates=0;
        for (int i=0;i<600;++i) {
            int strips=publish(frame.tick(frame.now));
            assert(strips<Frame::strips*2);
            if (strips) ++updates;
        }
        assert(updates>0);
        printf("PASS %d animation updates on four rows and preview\n",updates);
    }
}
