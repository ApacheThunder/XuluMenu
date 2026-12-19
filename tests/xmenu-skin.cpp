#include <initializer_list>
#include "../arm9/source/browser-view.h"
#include <cassert>
using namespace browser;
static View view;
static Pixel output[pixels];
int main(int argc,char **argv) {
    assert(argc==2 || argc==3);
    unsigned parts=loadTheme(view.skin,argv[1]);
    if (argc==3) {
        assert(parts==unsigned(atoi(argv[2])));
        assert(view.skin.legacy==((parts&7)!=0));
        assert((view.skin.alternate!=nullptr)==bool(parts&Alternate));
        if (parts&Alternate) {
            assert(view.skin.desktop==view.skin.bottom);
            view.skin.flip();
            fwrite(view.skin.desktop,sizeof(Pixel),pixels,stdout);
        }
        return 0;
    }
    assert(parts==7);
    Skin &s=view.skin;
    assert(s.legacy);
    fwrite(s.colors,sizeof(Pixel),Count,stdout);
    fwrite(s.wait,sizeof(Pixel),9,stdout);
    fwrite(s.top,sizeof(Pixel),pixels,stdout);
    fwrite(s.bottom,sizeof(Pixel),pixels,stdout);
    for (Color k:{Head,Foot,Track}) {
        view.panel(output,s.bottom,0,0,width,16,s.colors[k],s.colors[k+1]);
        fwrite(output,sizeof(Pixel),width*16,stdout);
    }
}
