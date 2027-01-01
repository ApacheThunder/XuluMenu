// Exercise the same browser event loops against a temporary directory.
#include <cassert>
#include <sys/stat.h>
#include <unistd.h>
#include <cstdio>
#define XULU_IRAI_MENU 1
#define XULU_MENU 1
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
static Pixel startupInk, startupPaper, spinner;
void xulu_spinner_colors(const uint16_t *colors){spinner=colors[0];}
void ui::clearConsole(){}
void ui::consoleInk(uint16_t fg,uint16_t,uint16_t paper){startupInk=fg;startupPaper=paper;}
static int queries;
static XuluNdsKind mockKind=XULU_NDS_RETAIL;
XuluNdsKind xuluNdsKind(const char *){ ++queries; return mockKind; }
static unsigned dsiSaveType=2;
extern "C" unsigned xulu_launch_selector(const char *,const uint8_t *){
    return dsiHost && mockKind==XULU_NDS_TWL_ENHANCED?dsiSaveType:4;
}
extern "C" unsigned xulu_save_type(const uint8_t *){return dsiSaveType;}

uint32_t ar_native;
static unsigned arSaved, arWrites;
const char *ar_catalog_open(const char *,ar_catalog *c) {
    memset(c,0,sizeof *c);
    c->count=8;
    for (unsigned i=0;i<c->count;i++) {
        auto &item=c->item[i];
        item.enabled=(arSaved>>i)&1;
        item.supported=i!=2;
        strcpy(item.title,i==6?"Bonus":"Sample code");
        if (i>=4) {item.folder=5; strcpy(item.group,"Items");}
        if (i==7) strcpy(item.note,"hidden");
        if (i==2) item.reason="Unsupported C-type command";
    }
    return nullptr;
}
void ar_toggle(ar_catalog *c,unsigned i) {
    assert(i<c->count);
    if (c->item[i].supported) c->item[i].enabled=!c->item[i].enabled;
}
unsigned ar_total(const ar_catalog *c) {
    unsigned count=0;
    for (unsigned i=0;i<c->count;i++) count+=c->item[i].enabled;
    return count;
}
const char *ar_save_choices(const char *,const ar_catalog *c) {
    ++arWrites;
    arSaved=0;
    for (unsigned i=0;i<c->count;i++) if (c->item[i].enabled) arSaved|=1u<<i;
    return nullptr;
}

static void file(const char *name,unsigned bytes) {
    FILE *f=fopen(name,"wb");
    assert(f && !ftruncate(fileno(f),bytes) && !fclose(f));
}

static void wallpaper(const char *name,unsigned color) {
    unsigned char header[54]={'B','M'};
    header[10]=54; header[14]=40; header[19]=1; header[22]=192;
    header[26]=1; header[28]=16;
    FILE *out=fopen(name,"wb");
    assert(out && fwrite(header,1,sizeof header,out)==sizeof header);
    for(int i=0;i<pixels;++i) { fputc(color&255,out); fputc(color>>8,out); }
    assert(!fclose(out));
}

int main(){
    assert(!mkdir("fat:",0777) && !mkdir("fat:/DSYSTEM",0777));
    assert(!mkdir("fat:/DSYSTEM/THEMES",0777) && !mkdir("fat:/DSYSTEM/THEMES/Sea",0777));
    FILE *ini=fopen("fat:/DSYSTEM/THEMES/Sea/GLOBAL.INI","wb");
    assert(ini);fputs("[MSGCOLOR]\nR=7\n[WAITICO]\nR1=13\n",ini);fclose(ini);
    file("test.nds",4096);file("test.SAV",524288);
    wallpaper("fat:/DSYSTEM/THEMES/Sea/C_FILE.BMP",0x7c00);
    wallpaper("fat:/DSYSTEM/THEMES/Sea/DESKTOP.BMP",0x03e0);
    strcpy(prefs.theme,"Sea");
    iconTitleInit();
    startupConsole();
    assert(!startup && !view && !inputOn);
    assert(upperMock[0]==rgb(31,0,0) && touchScreen[0]==rgb(0,31,0));
    assert((startupInk&31)==7 && startupPaper==touchScreen[0] && (spinner&31)==13);
    file("fat:/DSYSTEM/THEMES/Sea/DESKTOP.BMP",8);
    iconTitleInit();
    startupConsole();
    assert(!startup && upperMock[0]==rgb(31,0,0) && !touchScreen[0]);
    iconTitleInit(true);
    assert(!startup && !upperMock[0]);
    prefs={};
    iconTitleInit();
    startupConsole();
    assert(!startup && !upperMock[0] && !touchScreen[0] && prefs.firstTheme);
    puts("PASS themed startup, partial skin, mount error and missing default");
    FILE *legacy=fopen("fat:/DSYSTEM/GLOBAL.INI","wb");
    assert(legacy); fputs("[MSGCOLOR]\nR=1\n",legacy); fclose(legacy);
    prefs.theme[0]=0;
    iconTitleInit();
    startupConsole();
    assert((startupInk&31)==1);
    strcpy(prefs.theme,".");
    iconTitleInit();
    assert(!startup);
    startupConsole();
    assert(!upperMock[0] && !touchScreen[0]);
    prefs={};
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
    events={KEY_SELECT};
    events.insert(events.end(),400,0);
    events.push_back(KEY_B); events.push_back(KEY_B);
    browserSettings();
    assert(events.empty() && !strcmp(prefs.theme,"."));
    puts("PASS multilingual preview, marquee and settings return");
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
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_B};
    browserSettings();
    assert(!prefs.value[SaveDetails] && !view->profile);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_START};
    browserSettings();
    assert(prefs.value[SaveDetails] && view->profile);
    browserShow(0,1,names,4096,false);
    for(int i=0;i<15;++i) browserFrame();
    assert(!strcmp(view->saveSize,"512 KiB") && !strcmp(view->profile,"Flash 4 Mbit"));
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_LEFT,KEY_START};
    browserSettings();
    assert(!prefs.value[SaveDetails] && !view->profile);
    dsiHost=true;
    view->entries[0].unit=2;
    mockKind=XULU_NDS_HOMEBREW;
    assert(browserLaunchMode(names[0]) && !forcedDS.count);
    mockKind=XULU_NDS_TWL_ONLY;
    events={KEY_A,KEY_B};
    assert(!browserLaunchMode(names[0]) && events.empty());
    mockKind=XULU_NDS_RETAIL;
    events={KEY_Y,KEY_A,KEY_B,KEY_B};
    assert(!browserLaunchMode(names[0]) && !arWrites && !arSaved && events.empty());
    events={KEY_Y,KEY_A,KEY_RIGHT,KEY_A,KEY_UP,KEY_UP,KEY_UP,KEY_A,KEY_START,KEY_B};
    assert(!browserLaunchMode(names[0]) && arSaved==33 && arWrites==1 && events.empty());
    events={KEY_Y,KEY_SELECT,KEY_START,KEY_B};
    assert(!browserLaunchMode(names[0]) && !arSaved && arWrites==2 && events.empty());
    // X opens folders, row 5 is the first group. Preserve the original item index.
    events={KEY_Y,KEY_X,KEY_UP,KEY_A,KEY_A,KEY_START,KEY_B};
    assert(!browserLaunchMode(names[0]) && arSaved==16 && events.empty());
    // Y opens search. Type B to select Bonus and keep the other folder selection.
    events={KEY_Y,KEY_Y,KEY_RIGHT,KEY_A,KEY_START,KEY_A,KEY_START,KEY_B};
    assert(!browserLaunchMode(names[0]) && arSaved==80 && events.empty());
    // Z has no matches. B clears the filter. Canceling search and picker discards edits.
    events={KEY_Y,KEY_Y,KEY_DOWN,KEY_DOWN,KEY_RIGHT,KEY_RIGHT,KEY_RIGHT,KEY_RIGHT,KEY_RIGHT,KEY_A,
            KEY_START,KEY_A,KEY_B,KEY_Y,KEY_X,KEY_B,KEY_B};
    assert(!browserLaunchMode(names[0]) && arSaved==80 && events.empty());
    events={KEY_Y,KEY_X,KEY_DOWN,KEY_DOWN,KEY_A,KEY_A,KEY_A,KEY_START,KEY_B};
    assert(!browserLaunchMode(names[0]) && !arSaved && events.empty());
    static ar_catalog probe;
    assert(!ar_catalog_open(names[0],&probe));
    CheatView filter;
    strcpy(filter.query,"iTeMs"); filter.refresh(probe);
    assert(filter.count==4 && filter.rows[0]==4);
    strcpy(filter.query,"HIDDEN"); filter.refresh(probe);
    assert(filter.count==1 && filter.rows[0]==7);
    filter.query[0]=0; filter.filter=CheatView::Available; filter.refresh(probe);
    assert(filter.count==7 && filter.rows[2]==3);
    puts("PASS AR folder, title/group/note search, no matches, enabled and supported filters");
    puts("PASS AR picker, disabled lines, paging, cancellation, saving, all off");
    events={KEY_RIGHT,KEY_A};
    assert(browserLaunchMode(names[0]) && verboseGames.count==1 && !forcedDS.count);
    events={KEY_START,KEY_B};
    assert(!browserLaunchMode(names[0]) && verboseGames.count==1);
    events={KEY_START,KEY_A};
    assert(browserLaunchMode(names[0]) && verboseGames.count==0);
    assert(!gameWarning(0x10000000,false,false,false,4));
    assert(gameWarning(0x10000001,false,false,false,4));
    assert(gameWarning(1024,false,false,true,4));
    Banner dualGame{};
    dualGame.unit=2;
    for(const char *id : {"IREO","IRDO","IREF","IRDF","IREI","IRDI"}) {
        memcpy(dualGame.gameCode,id,4);
        assert(dualCandidate(dualGame,0x12000000) && dualCandidate(dualGame,0x20000000));
        assert(!dualCandidate(dualGame,0x10000000) && !dualCandidate(dualGame,0x20000001));
    }
    dualGame.revision=1;
    assert(!dualCandidate(dualGame,0x20000000));
    dualGame.revision=0;
    memcpy(dualGame.gameCode,"ZZZZ",4);
    assert(!dualCandidate(dualGame,0x20000000));
    puts("PASS dual-map launch candidates and size boundaries");
    Banner whiteGame{};
    whiteGame.unit=2;
    memcpy(whiteGame.gameCode,"IRAI",4);
    assert(nativeBW("IRAI.nds",whiteGame,0x10000000));
    assert(nativeBW("irai.NDS",whiteGame,0xc460000));
    assert(nativeBW("Other.nds",whiteGame,0xc460000));
    assert(!nativeBW("IRAI.nds",whiteGame,4096));
    whiteGame.revision=1;
    assert(nativeBW("IRAI.nds",whiteGame,0xc470000));
    whiteGame.revision=0;
    whiteGame.gameCode[3]='O';
    assert(nativeBW("White.nds",whiteGame,0x10000000));
    whiteGame.gameCode[2]='B';
    assert(nativeBW("Black.nds",whiteGame,0x10000000));
    whiteGame.gameCode[2]='E';
    assert(!nativeBW("IRAI.nds",whiteGame,0x10000000));
    assert(!strcmp(gameWarning(0xc460000,false,false,true,4,true,"White.nds"),"Save in DS mode first"));
    file("White.SAV",524288);
    assert(!gameWarning(0xc460000,false,false,true,4,true,"White.nds"));
    assert(!unlink("White.SAV"));
    events={KEY_A};
    assert(!strcmp(bankOverride("VDEE.nds",false,true),"4 Mbit override enabled"));
    assert(!access("VDEE.4MB",F_OK));
    assert(!gameWarning(0x10000000,false,false,false,4,false,"VDEE.nds"));
    assert(gameWarning(0x10000000,false,false,true,4,false,"VDEE.nds"));
    events={KEY_A};
    assert(!strcmp(bankOverride("VDEE.nds",true,true),"Using database save type"));
    assert(access("VDEE.4MB",F_OK));
    events={KEY_B};
    assert(!bankOverride("White.nds",false,false) && access("White.4MB",F_OK));
    events={KEY_A};
    assert(!strcmp(bankOverride("White.nds",false,false),"4 Mbit override enabled"));
    assert(!access("White.4MB",F_OK));
    events={KEY_A};
    assert(!strcmp(bankOverride("White.nds",true,false),"Using database save type"));
    assert(access("White.4MB",F_OK));
    file("White.4MB",10);
    events={KEY_A};
    assert(!strcmp(bankOverride("White.nds",true,false),"Check .4MB file"));
    assert(!unlink("White.4MB"));
    puts("PASS native 4 Mbit selector, cancel, enable, disable, preserve nonempty marker");
    assert(gameWarning(0xc460000,false,false,true,4,false));
    assert(gameWarning(0xc460000,false,false,true,2,true));
    puts("PASS native White profile, filename, size, revision and selector");
    view->entries[0].nand=true;
    for (int key:{int(KEY_B),int(KEY_A|KEY_B),int(KEY_A)}) {
        events={key};
        assert(browserLaunchReview(names[0])==(key==KEY_A));
    }
    view->entries[0].nand=false;
    file("test.FX2",16384);
    assert(!strcmp(repairFiles("test.nds"),"FX2 only"));
    file("test.FIX",65536);
    assert(!strcmp(repairFiles("test.nds"),"FIX + FX2"));
    assert(!unlink("test.FIX") && !unlink("test.FX2"));
    puts("PASS game info, repair presence, NAND warning and defaults");
    mockKind=XULU_NDS_TWL_ENHANCED;
    browserShow(0,1,names,4096,false);
    assert(view->modeHint && strstr(view->modeHint,"A DSi"));
    events={KEY_LEFT,KEY_A|KEY_B};
    assert(!browserLaunchMode(names[0]) && !forcedDS.count);
    events={KEY_RIGHT,KEY_A};
    assert(!strcmp(browserLaunchMode(names[0]),"Game settings saved") && forceDS(names[0]) && !forceDS("other.nds"));
    forcedDS={};
    readState();
    assert(forceDS(names[0]));
    browserShow(0,1,names,4096,false);
    assert(view->modeHint && strstr(view->modeHint,"A DS "));
    assert(view->dsOverrides==1 && view->lower[(rowTop+21)*width+240]==gold);
    const char *pair[]={"test.nds","other.nds"};
    view->count=2;
    view->entries[1].reset(false);
    view->entries[1].unit=2;
    browserShow(1,2,pair,4096,false);
    assert(view->dsOverrides==1 && strstr(view->modeHint,"A DSi"));
    assert(view->lower[(rowTop+21)*width+240]==gold);
    assert(view->lower[(rowTop+rowStep+21)*width+240]!=gold);
    view->count=1;
    browserShow(0,1,names,4096,false);
    prefs.value[SaveDetails]=1;
    showSave();
    assert(!strcmp(view->saveSize,"512 KiB"));
    events={KEY_LEFT,KEY_A};
    assert(!strcmp(browserLaunchMode(names[0]),"Game defaults restored") && !forceDS(names[0]));
    browserShow(0,1,names,4096,false);
    assert(!view->dsOverrides && strstr(view->modeHint,"A DSi"));
    assert(view->lower[(rowTop+21)*width+240]!=gold);
    showSave();
    assert(!strcmp(view->saveSize,"512 KiB"));
    prefs.value[SeparateDSiSaves]=1; showSave();
    assert(!strcmp(view->saveSize,"None"));
    prefs.value[SeparateDSiSaves]=0;
    prefs.value[SaveDetails]=0;
    mockKind=XULU_NDS_RETAIL;
    dsiHost=false;
    view->entries[0].unit=0;
    browserShow(0,1,names,4096,false);
    puts("PASS enhanced mode cancel, persistence, reset, preview and retail isolation");
    puts("PASS default-off save lookup, preview, cancel, enable and disable");
    assert(prefs.value[AutoXMenu]);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_LEFT,KEY_B};
    browserSettings();
    assert(prefs.value[AutoXMenu]);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_LEFT,KEY_START};
    browserSettings();
    assert(!prefs.value[AutoXMenu]);
    assert(!prefs.value[BootVerbose]);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_B};
    browserSettings();
    assert(!prefs.value[BootVerbose]);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_START};
    browserSettings();
    assert(prefs.value[BootVerbose] && !prefs.value[AutoXMenu]);
    assert(ui::measure("Check game data")<=109);
    assert(!prefs.value[CheckGameData]);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_B};
    browserSettings();
    assert(!prefs.value[CheckGameData]);
    events={KEY_UP,KEY_UP,KEY_UP,KEY_RIGHT,KEY_START};
    browserSettings();
    assert(prefs.value[CheckGameData] && prefs.value[BootVerbose]);
    prefs={}; readState();
    assert(prefs.value[CheckGameData]);
    assert(!prefs.value[SeparateDSiSaves] && ui::measure("Separate saves")<=109);
    events={KEY_UP,KEY_UP,KEY_RIGHT,KEY_B}; browserSettings();
    assert(!prefs.value[SeparateDSiSaves]);
    events={KEY_UP,KEY_UP,KEY_RIGHT,KEY_START}; browserSettings();
    prefs={}; readState();
    assert(prefs.value[SeparateDSiSaves] && prefs.value[CheckGameData]);
    puts("PASS default shared saves, separate option, cancel and persistence");
    puts("PASS check game data default, cancel, change and reload");
    puts("PASS verbose boot default, cancel, save and independent Auto XMenu");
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
    bool gba=false;
    events={KEY_X};
    assert(!browserLibrary(choice,&gba) && gba);
    events={KEY_RIGHT,KEY_X};
    assert(!browserLibrary(choice,&gba) && gba);
    events={KEY_B};
    assert(!browserLibrary(choice,&gba) && !gba);
    assert(view->battery==11 && !charging());
    auto sample=[](unsigned value) {
        mockBattery=value;
        for (int i=0;i<10;++i) browserFrame();
    };
    sample(0x8f);
    assert(charging() && upperMock[7*256+82]==browser::rgb(31,27,5));
    sample(0x0f); sample(0xff); sample(0x0f);
    assert(charging());
    sample(0x8f); sample(0x0f); sample(0x0f); sample(0x0f);
    assert(!charging() && view->battery==15);
    sample(0x8f); sample(0xff); sample(0xff); sample(0xff);
    assert(!view->battery);
    sample(0x0b);
    assert(view->battery==11);
    puts("PASS unplug, replug, noisy full charge and invalid battery readings");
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
    // Run the actual X shortcut through the browser and return to it.
    // The animated banner survives even when the DSi executables do not.
    static unsigned char dump[0xe000];
    auto putWord=[](unsigned at,unsigned v){ memcpy(dump+at,&v,4); };
    auto publish=[](){
        FILE *f=fopen("test.nds","wb");
        assert(f && fwrite(dump,1,sizeof dump,f)==sizeof dump && !fclose(f));
    };
    putWord(0x84,0x4000);
    putWord(0x68,0x8000);
    putWord(0x8000,0x103);
    putWord(0x20,0x4000); putWord(0x24,0x02004000);
    putWord(0x28,0x02004000); putWord(0x2c,0x1000);
    putWord(0x30,0x5000); putWord(0x34,0x02380000);
    putWord(0x38,0x02380000); putWord(0x3c,0x1000);
    putWord(0x1c0,0xa000); putWord(0x1cc,0x2000);
    putWord(0x1d0,0xc000); putWord(0x1dc,0x2000);
    dump[18]=2;
    dump[0xbfff]=1; dump[0xdfff]=2;
    publish();
    assert(!dsi_review_file("test.nds").arm9i && !dsi_review_file("test.nds").arm7i);
    assert(dsi_review_file("not-present.nds").arm7i==DSI_IO);
    mockKind=XULU_NDS_TWL_ENHANCED;
    dsiHost=true;
    bool fallback=false;
    // Use sparse files so the complete enhanced title reaches the real dual-map picker.
    memcpy(dump+12,"IRDO",4);
    publish();
    assert(!truncate("test.nds",0x20000000));
    events={KEY_A};
    assert(browseForFile({".nds"},selected,&fallback)=="test.nds" && !fallback && events.empty());
    if (const char *sample=getenv("IRDO_SAMPLE")) {
        FILE *src=fopen(sample,"rb"),*dst=fopen("test.nds","r+b");
        uint8_t body[16384];
        assert(src && dst && !fseek(src,0xd95c000,SEEK_SET) && fread(body,1,sizeof body,src)==sizeof body);
        assert(!fseek(dst,0xd95c000,SEEK_SET) && fwrite(body,1,sizeof body,dst)==sizeof body);
        assert(!fclose(src) && !fclose(dst) && winterMismatch("test.nds"));
        events={KEY_A,KEY_B,KEY_A,KEY_A};
        assert(browseForFile({".nds"},selected,&fallback)=="test.nds" && !fallback && events.empty());
        assert(!forceDS("test.nds"));
        if (const char *overlay=getenv("IRDO_OVERLAY")) {
            FILE *ref=fopen(overlay,"rb"),*side=fopen("test.XOV","wb");
            assert(ref && side);
            for (int i=0;i<2;i++) {
                assert(fread(body,1,sizeof body,ref)==sizeof body);
                assert(fwrite(body,1,sizeof body,side)==sizeof body);
            }
            assert(!fclose(ref) && !fclose(side));
            assert(!winterMismatch("test.nds"));
            assert(!truncate("test.XOV",16384) && winterMismatch("test.nds"));
            assert(!unlink("test.XOV"));
            puts("PASS verified winter chunk and truncated overlay handling");
        }
        puts("PASS winter mismatch warning, cancel and continue");
    }
    memcpy(dump+12,"IRDF",4);
    publish();
    assert(!truncate("test.nds",0x12000000));
    events={KEY_A};
    assert(browseForFile({".nds"},selected,&fallback)=="test.nds" && !fallback && events.empty());
    memset(dump+12,0,4);
    puts("PASS IRDO normal launch and IRDF isolation");
    // Empty ARM9i, repeated ARM7i, both missing, short tail and overflow.
    dump[0xbfff]=0;
    publish();
    assert(dsi_review_file("test.nds").arm9i==DSI_BLANK);
    assert(dsi_review_file("test.nds").arm7i==DSI_PRESENT);
    events={KEY_A,KEY_B,KEY_A,KEY_A|KEY_B,KEY_A,KEY_A};
    assert(browseForFile({".nds"},selected,&fallback)=="test.nds" && fallback && events.empty());
    assert(!forceDS("test.nds"));
    dump[0xbfff]=1;
    memset(dump+0xc000,0xff,0x2000);
    publish();
    assert(dsi_review_file("test.nds").arm7i==DSI_BLANK);
    dump[0xc000]=dump[0xd000]=7;
    publish();
    assert(dsi_review_file("test.nds").arm7i==DSI_REPEAT);
    assert(!truncate("test.nds",sizeof dump-1));
    assert(dsi_review_file("test.nds").arm7i==DSI_MISSING);
    putWord(0x1dc,0xffffffffu);
    putWord(0x1cc,0);
    publish();
    auto missing=dsi_review_file("test.nds");
    assert(missing.arm9i==DSI_MISSING && missing.arm7i==DSI_MISSING && missing.ntr);
    events={KEY_A};
    assert(browserLaunchReview("test.nds",&fallback,false) && fallback);
    mockKind=XULU_NDS_TWL_ONLY;
    dump[18]=3;
    publish();
    events={KEY_A};
    assert(!browserLaunchReview("test.nds",&fallback,false) && !fallback);
    mockKind=XULU_NDS_TWL_ENHANCED;
    dump[18]=2;
    putWord(0x2c,0xffffffffu);
    publish();
    events={KEY_A};
    assert(!browserLaunchReview("test.nds",&fallback,false) && !fallback);
    putWord(0x2c,0x1000);
    putWord(0x1cc,0x2000); putWord(0x1dc,0x2000);
    dump[0xdfff]=2;
    publish();
    puts("PASS incomplete DSi prompts, DS once, cancellation, bounds and DSi-only refusal");
    FILE *game;
    mockKind=XULU_NDS_TWL_ENHANCED;
    dsiHost=true;
    events={KEY_X,KEY_RIGHT,KEY_A,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && forceDS("test.nds") && events.empty());
    events={KEY_X,KEY_LEFT,KEY_A,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && !forceDS("test.nds") && events.empty());
    dsiSaveType=4;
    bool once=false;
    events={KEY_A,KEY_B,KEY_A,KEY_A|KEY_B,KEY_A,KEY_A};
    assert(browseForFile({".nds"},selected,&once)=="test.nds" && once && events.empty());
    assert(!forceDS("test.nds"));
    dsiSaveType=2;
    events={KEY_A};
    assert(browseForFile({".nds"},selected,&once)=="test.nds" && !once && events.empty());
    puts("PASS DS once, B and chord cancel, unchanged setting and next launch");
    mockKind=XULU_NDS_RETAIL;
    dsiHost=false;
    puts("PASS X shortcut, mode selection and subsequent A open");
    assert(browserInit());
    saves::Item samples[7]={};
    for (auto &sample:samples) strcpy(sample.leaf,"20080223-183453-00-12345678.SAV");
    for (int selectedRow=0;selectedRow<=7;++selectedRow) {
        drawSavePicker("Saves   ADAE   DS","Pokémon Diamond","BADAE.SAV",samples,7,selectedRow);
        for (int x=8;x<248;++x) assert(view->lower[56*width+x]==browser::rgb(8,20,27));
        assert(view->lower[44*width+5]==navy);
        for (int row=0;row<=5;++row) {
            const int y=60+row*19;
            bool picked=row==(selectedRow>5?5:selectedRow);
            for (int x:{4,251}) assert(view->lower[y*width+x]==(picked?browser::rgb(8,27,31):navy));
        }
    }
    browserClose();
    puts("PASS fixed save details, divider and one picker through scrolling");
    // Mirror the host working directory under the mock fat: volume.
    Path full;
    assert(absoluteName("test.nds",full));
    std::string live=std::string("fat:")+full;
    live.replace(live.size()-4,4,".SAV");
    for(size_t i=5;i<live.size();++i) if(live[i]=='/')
        assert(!mkdir(live.substr(0,i).c_str(),0777) || errno==EEXIST);
    file(live.c_str(),524288);
    game=fopen("test.nds","r+b");
    assert(game && !fseek(game,12,SEEK_SET) && fwrite("TEST",1,4,game)==4 && !fclose(game));
    events={KEY_R,KEY_A,KEY_A,KEY_B,KEY_B,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && events.empty());
    assert(!access("fat:/DSYSTEM/BACKUPS",F_OK));
    game=fopen(live.c_str(),"r+b");
    assert(game && fputc(1,game)==1 && !fclose(game));
    events={KEY_R,KEY_DOWN,KEY_A,KEY_A|KEY_B,KEY_B,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && events.empty());
    game=fopen(live.c_str(),"rb");
    assert(game && fgetc(game)==1 && !fclose(game));
    events={KEY_R,KEY_DOWN,KEY_A,KEY_A,KEY_B,KEY_A};
    assert(browseForFile({".nds"},selected)=="test.nds" && events.empty());
    game=fopen(live.c_str(),"rb");
    assert(game && fgetc(game)==0 && !fclose(game));
    puts("PASS R shoulder, create, cancel with A+B, confirm restore, return to browser");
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
