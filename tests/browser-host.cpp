// Exercise the same browser event loops against a temporary directory.
#include <cassert>
#include <sys/stat.h>
#include <unistd.h>
#include <cstdio>
#include "../arm9/source/iconTitle.cpp"
#include "../arm9/source/file_browse.cpp"

decltype(hbmenu_bannerBitmap) hbmenu_bannerBitmap={};
decltype(consolebgBitmap) consolebgBitmap={};
static int opens;
bool argsNdsPath(const std::string &name,std::string &path) { ++opens;path=name;return true; }
void menuVolume(unsigned n){level=n;}
void fifoSendValue32(int,int enabled) {
    if (!enabled && view) assert(view->step==Frame::duration);
    inputOn=enabled;
}
static int moves;
void menuCue(MenuCue cue){
    if (cue==MENU_SELECT && view) {
        assert(view->step==Frame::duration);
        ++moves;
    }
}
void xulu_spinner_colors(const uint16_t*){}
void ui::clearConsole(){}
void ui::consoleInk(uint16_t,uint16_t,uint16_t){}
static int queries;
XuluNdsKind xuluNdsKind(const char *){ ++queries; return XULU_NDS_RETAIL; }
extern "C" unsigned xulu_launch_selector(const char *,const uint8_t *){return 4;}
extern "C" unsigned xulu_save_type(const uint8_t *){return 2;}

static void file(const char *name,unsigned bytes) {
    FILE *f=fopen(name,"wb");
    assert(f && !ftruncate(fileno(f),bytes) && !fclose(f));
}

int main(){
    assert(!mkdir("fat:",0777) && !mkdir("fat:/DSYSTEM",0777));
    assert(!mkdir("fat:/DSYSTEM/THEMES",0777) && !mkdir("fat:/DSYSTEM/THEMES/Sea",0777));
    FILE *ini=fopen("fat:/DSYSTEM/THEMES/Sea/GLOBAL.INI","wb");
    assert(ini);fputs("[MSGCOLOR]\nR=7\n",ini);fclose(ini);
    file("test.nds",4096);file("test.SAV",524288);
    iconTitleInit();
    FILE *legacy=fopen("fat:/DSYSTEM/GLOBAL.INI","wb");
    assert(legacy); fputs("[MSGCOLOR]\nR=1\n",legacy); fclose(legacy);
    assert(!rename("fat:/DSYSTEM/THEMES/Sea","fat:/DSYSTEM/THEMES/Default"));
    assert(browserInit() && inputOn);
    assert(!strcmp(prefs.theme,"Default") && (view->skin.colors[Message]&31)==7);
    browserClose();
    assert(!rename("fat:/DSYSTEM/THEMES/Default","fat:/DSYSTEM/THEMES/Sea"));
    prefs={};
    assert(browserInit() && inputOn);
    assert(!strcmp(prefs.theme,".") && !missingTheme && !view->skin.legacy);
    assert(loadSkin("") && (view->skin.colors[Message]&31)==1);
    assert(loadSkin(prefs.theme) && !view->skin.legacy);
    puts("PASS first boot Default, built-in fallback and explicit DSYSTEM skin");
    const char *names[]={"test.nds"};
    const bool dirs[]={false};
    browserPage(1,names,dirs); browserPage(1,names,dirs);
    assert(opens==1);
    browserShow(0,1,names,4096,false);
    // A missing target must not empty the list or move the working folder.
    std::vector<DirEntry> listing;
    assert(getDirectoryContents(listing,{".nds"}));
    auto oldSize=listing.size();
    Path before,after;
    assert(getcwd(before,sizeof(before)) && oldSize);
    assert(!getDirectoryContents(listing,{".nds"},"vanished"));
    assert(getcwd(after,sizeof(after)) && !strcmp(before,after) && listing.size()==oldSize);
    static Pixel original[pixels];
    memcpy(original,touchScreen,sizeof(original));
    browserShow(0,1,names,4096,false,"Unable to open directory");
    constexpr unsigned footer=pixels-Frame::words;
    assert(!memcmp(original,touchScreen,footer*sizeof(Pixel)));
    assert(memcmp(original+footer,touchScreen+footer,sizeof(view->savedFooter)));
    for(unsigned i=1;i<Frame::noticeDuration;++i) browserFrame();
    assert(view->noticeFrames==1 && memcmp(original,touchScreen,sizeof(original)));
    browserFrame();
    assert(!view->noticeFrames && !memcmp(original,touchScreen,sizeof(original)));
    view->notice("First notice");
    view->notice("Second notice");
    for(unsigned i=0;i<Frame::noticeDuration;++i) browserFrame();
    assert(!memcmp(original,touchScreen,sizeof(original)));
    browserShow(0,1,names,4096,false,"Failed");
    browserShow(0,1,names,4096,false);
    assert(!view->noticeFrames && !memcmp(original,touchScreen,sizeof(original)));
    drawMenu("Settings","Normal hints",nullptr);
    memcpy(original,view->lower,sizeof(original));
    drawMenu("Settings","Normal hints","Open temp failed (5)");
    events.assign(Frame::noticeDuration,0); events.push_back(KEY_B);
    assert(input()==KEY_B && !memcmp(original,touchScreen,sizeof(original)));
    puts("PASS missing directory, footer-only notice, expiry, replacement, navigation and overlay restoration");
    browserShow(0,1,names,4096,false);
    for(int i=0;i<15;++i) browserFrame();
    assert(!prefs.value[SaveDetails] && !view->profile && !queries);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_B};
    browserSettings();
    assert(!prefs.value[SaveDetails] && !view->profile);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_START};
    browserSettings();
    assert(prefs.value[SaveDetails] && view->profile);
    browserShow(0,1,names,4096,false);
    for(int i=0;i<15;++i) browserFrame();
    assert(!strcmp(view->saveSize,"512 KiB") && !strcmp(view->profile,"Flash 4 Mbit"));
    events={KEY_UP,KEY_UP,KEY_UP,KEY_LEFT,KEY_START};
    browserSettings();
    assert(!prefs.value[SaveDetails] && !view->profile);
    puts("PASS default-off save lookup, preview, cancel, enable and disable");
    assert(prefs.value[AutoXMenu]);
    events={KEY_UP,KEY_UP,KEY_LEFT,KEY_B};
    browserSettings();
    assert(prefs.value[AutoXMenu]);
    events={KEY_UP,KEY_UP,KEY_LEFT,KEY_START};
    browserSettings();
    assert(!prefs.value[AutoXMenu]);
    puts("PASS Auto XMenu default, cancel and save");
    // The level stays at 11 while only bit 7 changes.
    auto charging=[] { return upperMock[5*256+77]==browser::rgb(8,31,16); };
    assert(charging());
    mockBattery=11;
    for (int i=0;i<30;++i) browserFrame();
    assert(view->battery==11 && !charging() && upperMock[7*256+82]!=navy);
    mockBattery=139;
    events.assign(30,0); events.push_back(KEY_B);
    browserSettings();
    assert(view->battery==139 && charging());
    mockBattery=11;
    events.assign(30,0); events.push_back(KEY_B);
    Path choice;
    assert(!browserLibrary(choice));
    assert(view->battery==11 && !charging());
    puts("PASS unplug, replug and unplug in browser, settings and library");
    events={KEY_RIGHT,KEY_B};
    browserSettings();
    assert(level==4 && prefs.value[Volume]==4);
    // A second backdrop is optional, including in a custom theme.
    uint8_t header[54]={};
    header[0]='B'; header[1]='M'; header[10]=54; header[14]=40;
    header[19]=1; header[22]=192; header[26]=1; header[28]=24;
    FILE *alt=fopen("fat:/DSYSTEM/THEMES/Sea/DESKTOP2.BMP","wb");
    assert(alt && fwrite(header,1,54,alt)==54);
    for (int i=0;i<pixels;++i) { fputc(0,alt); fputc(255,alt); fputc(0,alt); }
    assert(!fclose(alt));
    events={KEY_UP,KEY_RIGHT,KEY_A,KEY_RIGHT,KEY_B,KEY_START};
    browserSettings();
    assert(!strcmp(prefs.theme,"Sea") && (view->skin.colors[Message]&31)==7);
    assert(!access("fat:/DSYSTEM/XULU.INI",F_OK));
    assert(view->skin.alternate && view->skin.alternate[0]==browser::rgb(0,31,0));
    assert(view->skin.desktop==view->skin.bottom);
    view->skin.flip();
    events={KEY_UP,KEY_LEFT,KEY_B};
    browserSettings();
    assert(view->skin.alternate && view->skin.desktop==view->skin.alternate);
    puts("PASS alternate preview and cancel after switching to built-in");
    browserClose();
    assert(!inputOn);
    std::string selected="test.nds";
    events={KEY_Y,KEY_SELECT,KEY_A,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && favorites.count==1);
    assert(recent.count==1);
    events={KEY_SELECT,KEY_RIGHT,KEY_A,KEY_Y,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && favorites.count==0);
    assert(mkdir("Games",0777)==0);
    file("Games/first.nds",4096); file("Games/second.nds",4096);
    selected="Games";
    // '..' occupies row 1, followed by first and second.
    events={KEY_A,KEY_DOWN,KEY_DOWN,0,KEY_B,KEY_A,KEY_A};
    assert(browseForFile({".nds"},selected)=="second.nds");
    int tap=KEY_TOUCH|(75<<12);
    events={tap,0,tap,0};
    assert(browseForFile({".nds"},selected)=="first.nds");
    assert(events.empty() && !inputOn);
    // Rapid input cannot retarget a moving picker. Repeats are coalesced.
    file("third.nds",4096);
    file("fourth.nds",4096);
    moves=0;
    events={KEY_DOWN,KEY_DOWN,KEY_DOWN,0,0,KEY_A};
    assert(browseForFile({".nds"},selected)=="second.nds" && moves==2);
    // The most recent direction wins if input reverses before landing.
    moves=0;
    events={KEY_DOWN,KEY_DOWN,KEY_UP,0,0,KEY_A};
    assert(browseForFile({".nds"},selected)=="second.nds" && moves==2);
    // A interrupts the buffered direction. A held repeat on the next
    // settled frame can still move into the next page.
    moves=0;
    events={KEY_DOWN,KEY_DOWN,KEY_A};
    assert(browseForFile({".nds"},selected)=="third.nds" && moves==1);
    // Simulate the repeat cadence delivered by libnds while holding Up.
    moves=0;
    events={KEY_UP,0,0,KEY_UP,0,0,KEY_UP,0,0,KEY_A};
    assert(browseForFile({".nds"},selected)=="first.nds" && moves==3);
    // A immediately after navigation must complete the move before close.
    events={KEY_DOWN,KEY_A};
    assert(browseForFile({".nds"},selected)=="fourth.nds");
    selected="first.nds";
    // Drag two consecutive frames without a gap between touch events.
    events={KEY_TOUCH|(130<<12),KEY_TOUCH|(105<<12),KEY_TOUCH|(80<<12),0,KEY_A};
    assert(browseForFile({".nds"},selected)=="second.nds");
    selected="first.nds";
    prefs.value[Motion]=0;
    moves=0;
    events={KEY_DOWN,KEY_DOWN,KEY_A};
    assert(browseForFile({".nds"},selected)=="second.nds" && moves==2);
    puts("PASS rapid D-pad, direction reversal, page crossing, held repeat, motion off, early A and rapid drag");
    puts("PASS browser controls, cache hits, metadata, settings cancel, theme preview/save, library, folder memory, touch");
}
