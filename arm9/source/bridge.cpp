#ifdef XULU_BRIDGE
#include <nds.h>
#include <fat.h>
#include <unistd.h>
#include "browser-state.h"
#include "native/launch.h"
#include "nds_loader_arm9.h"
#include "nrio_detect.h"
#include "bridge-checks.h"
#include "bridge-files.h"

void InitGUI(bool);
namespace bridge {
static Report report{};
static Canvas frame;
static bool graphics, probed, ready, mounted;
static nrio_usb_type_t usb;
static Pixel *upper;
static char message[64];
static unsigned used;
static bool capture, escape;

// Preserve the actual save handler's output separately from boot decisions.
void logText(const char *data,size_t size) {
    if (!capture) return;
    for (size_t i=0;i<size;++i) {
        if (data[i]==27) { escape=true; continue; }
        if (escape) {
            if (data[i]=='J' || data[i]=='\n') escape=false;
            continue;
        }
        if (data[i]=='\n' || used==sizeof(message)-1) {
            message[used]=0;
            if (used) report.append(Messages,"",message,ink);
            used=0;
        }
        if (data[i]>=32) message[used++]=data[i];
    }
}

extern "C" __attribute__((noinline)) void bridgeVideo() {
    if (graphics) return;
    InitGUI(true);
    videoSetMode(MODE_4_2D);
    vramSetBankA(VRAM_A_MAIN_BG);
    upper=bgGetGfxPtr(bgInit(3,BgType_Bmp16,BgSize_B16_256x256,0,0));
    graphics=true;
}

static void send(Canvas &frame,Pixel *dest) {
    DC_FlushRange(frame.pixels,sizeof(frame.pixels));
    swiWaitForVBlank();
    dmaCopyWords(3,frame.pixels,dest,sizeof(frame.pixels));
}

extern "C" __attribute__((noinline)) void bridgeDisplay() {
    bridgeVideo();
    ui::clearConsole();
    frame.top(report);
    send(frame,upper);
    frame.bottom(report);
    send(frame,BG_GFX_SUB+16384);
}

static void start(const char *label,bool force=false) {
    report.start(label);
    report.reason=label;
    report.page=Trace;
    report.failed=false;
    report.busy=true;
    if (report.verbose || force) bridgeDisplay();
}

static void probe() {
    start("Slot-2 USB");
    usb=nrio_usb_detect();
    probed=true;
    const char *model=usb.board_type==NRIO_USB_BOARD_TYPE_D12?"D12":
                      usb.board_type==NRIO_USB_BOARD_TYPE_D14?"D14":"Not detected";
    report.finish(model,usb.board_type?lime:muted);
    report.set(System,0,"Slot-2 USB",model);
    char id[24];
    snprintf(id,sizeof(id),"%04X / %02X",usb.chip_id,usb.chip_rev);
    report.set(System,1,"Chip ID / rev",usb.board_type?id:"--");
}

static bool mount(bool show,bool settings=true) {
    if (!probed) probe();
    if (!mounted) {
        start("N-Card setup",show);
        ready=xulu_stock_browser_init();
        report.finish(ready?"Ready":"Failed",ready?lime:coral);
        report.set(System,2,"N-Card setup",ready?"Ready":"Failed",ready?lime:coral);
        start("Mount FAT",show);
        mounted=fatInitDefault();
        report.finish(mounted?"Mounted":"Failed",mounted?lime:coral);
        report.set(System,3,"Filesystem",mounted?"Mounted":"Failed",mounted?lime:coral);
    }
    if (!mounted || !ready) return false;
    if (!settings) return true;
    start("Read settings",show);
    browser::readState();
    bool automatic=browser::prefs.value[browser::AutoXMenu];
    report.finish(automatic?"Auto XMenu on":"Auto XMenu off");
    report.set(System,4,"Auto XMenu",automatic?"On":"Off");
    return true;
}

static void diagnostic() {
    const char *tools[]={"Stock uDisk","Stage 2","USB loader"};
    bool good=true;
    for (int i=0;i<3;++i) {
        start(tools[i],true);
        const int size=checkSRLbinary(i);
        char result[24];
        if (size>0) snprintf(result,sizeof(result),"%d B",size);
        else { strcpy(result,size==-2?"No memory":"Invalid"); good=false; }
        report.set(Tools,i,tools[i],result,size>0?lime:coral);
        report.finish(size>0?"Unpacked":result,size>0?lime:coral);
    }
    report.set(Tools,3,"Stream checks",good?"3 passed":"Incomplete",good?lime:coral);
    if (!mount(true)) {
        report.reason=mounted?"N-Card setup failed":"FAT mount failed";
        report.failed=true;
        return;
    }
    start("Storage space",true);
    struct statvfs fs={};
    if (statvfs("fat:/",&fs)==0 && fs.f_bsize && fs.f_bavail<=fs.f_blocks) {
        char size[28];
        snprintf(size,sizeof(size),"%lu MiB",(unsigned long)((uint64_t)fs.f_bsize*fs.f_blocks>>20));
        report.set(System,5,"Capacity",size);
        snprintf(size,sizeof(size),"%lu MiB",(unsigned long)((uint64_t)fs.f_bsize*fs.f_bavail>>20));
        report.set(System,6,"Free",size);
        report.finish(size);
    } else {
        report.set(System,5,"Capacity","Unavailable",amber);
        report.finish("Unavailable",amber);
    }
    start("Files and saves",true);
    scanFiles(report);
    report.finish("Scanned",cyan);
    report.page=good?Files:Tools;
    report.reason=good?"Scan complete. L / R for details.":"Check built-in tools";
    report.failed=!good;
}

static void handoff(const char *target,int payload) {
    start(target?target:payload==1?"Stage 2":payload==2?"USB mode":"Stock uDisk");
    int rc=target ? int(runNdsFile(target,0,nullptr)) : runSRLbinary(payload);
    char value[24];
    snprintf(value,sizeof(value),"Returned %d",rc);
    report.finish(value,coral);
    report.failed=true;
    report.reason=target?"File launch failed":"Built-in loader failed";
}
static void fileBoot() {
    if (!mount(true)) {
        report.reason=mounted?"N-Card setup failed":"FAT mount failed";
        report.failed=true;
        return;
    }
    start("Check xmenu.dat",true);
    FileMenu menu=identifyMenu("/xmenu.dat");
    report.finish(kind(menu),menu==FileMenu::Xulu?lime:amber);
    if (menu==FileMenu::Xulu) handoff("/xmenu.dat",0);
    else {
        report.reason="Need XuluMenu as xmenu.dat";
        report.failed=true;
    }
}

static bool finishSave() {
    if (report.saveBlocked) return false;
    bridgeVideo();
    start("Save writeback");
    capture=true;
    bool saved=xulu_finish_pending_native_save();
    logText("\n",1);
    capture=false;
    report.finish(saved?"Ready":"Stopped",saved?lime:coral);
    if (!saved) {
        report.saveBlocked=true;
        report.failed=true;
        report.reason="Save writeback failed";
        if (report.data[Messages][0].key) report.page=Messages;
    }
    return saved;
}

extern "C" __attribute__((noinline)) void bridgeFiles() {
    static Lite files{};
    if (!mounted && !mount(true)) {
        report.reason=mounted?"N-Card setup failed":"FAT mount failed";
        report.failed=true;
        return;
    }
    if (!ready) return;
    bridgeVideo();
    ui::clearConsole();
    if (!files.root()) {
        report.failed=true;
        report.reason="Cannot open N-Card root";
        return;
    }
    for (;;) {
        files.draw(frame,true);
        send(frame,upper);
        files.draw(frame,false);
        send(frame,BG_GFX_SUB+16384);
        unsigned k;
        do {
            swiWaitForVBlank();
            scanKeys();
            k=keysDown()&(KEY_A|KEY_B);
            k|=keysDownRepeat()&(KEY_UP|KEY_DOWN|KEY_L|KEY_R);
        } while (!k);
        if (k&KEY_B) {
            if (!files.parent()) return;
        } else if (!files.confirm && (k&(KEY_UP|KEY_DOWN|KEY_L|KEY_R))) {
            files.move(k&KEY_UP?-1:k&KEY_DOWN?1:k&KEY_L?-Lite::pageSize:Lite::pageSize);
        } else if ((k&KEY_A) && files.open(report.saveBlocked)) {
            if (finishSave()) {
                start("Start homebrew",true);
                const char *arg=files.path;
                int rc=runNdsFile(arg,1,&arg);
                report.finish("Stopped",coral);
                report.reason=rc==RUN_NDS_LOADER_FAILED?"Loader unpack failed":"Homebrew launch failed";
                report.failed=true;
            }
            return;
        }
    }
}

[[noreturn]] static void recover() {
    for (;;) {
        report.busy=false;
        bridgeDisplay();
        unsigned k;
        do { swiWaitForVBlank(); scanKeys(); k=keysDown(); }
        while (!(k&(KEY_L|KEY_R|KEY_A|KEY_B|KEY_X|KEY_Y|KEY_DOWN)));
        if (k&(KEY_L|KEY_R)) report.page=(report.page+(k&KEY_L?pages-1:1))%pages;
        else if (k&KEY_DOWN) bridgeFiles();
        else if (k&KEY_Y) report.verbose=!report.verbose;
        else if (k&KEY_X) diagnostic();
        else if (k&KEY_B) fileBoot();
        else if (k&KEY_A && !report.saveBlocked) handoff(nullptr,0);
    }
}
}

int RecoveryPrompt(bool mountFailed) {
    using namespace bridge;
    report.reason=mountFailed?"N-Card filesystem did not mount":"L + R held at startup";
    report.failed=mountFailed;
    if (!mountFailed) {
        report.start("Recovery keys");
        report.finish("L + R",cyan);
        report.set(System,0,"Slot-2 USB","Not probed",muted);
        report.set(System,1,"Chip ID / rev","--",muted);
        report.set(System,2,"N-Card setup","Not attempted",muted);
        report.set(System,3,"Filesystem","Not mounted",muted);
    }
    recover();
}

int bridgeBoot() {
    using namespace bridge;
    scanKeys();
    const u32 held=keysHeld();
    report.verbose=(held&KEY_X)!=0;
    if ((held&(KEY_L|KEY_R))==(KEY_L|KEY_R)) {
        const u32 stage=KEY_A|KEY_B|KEY_UP;
        if ((held&stage)!=stage) return RecoveryPrompt(false);
        handoff(nullptr,1);
        recover();
    }
    probe();
    if (!(held&(KEY_B|KEY_SELECT)) && usb.board_type) {
        handoff(nullptr,2);
        recover();
    }
    // B must work independently of a broken menu, override or INI file.
    const bool browse=held&KEY_B;
    if (!mount(false,!browse)) {
        if (!mounted) return RecoveryPrompt(true);
        report.reason="N-Card setup failed";
        report.failed=true;
        recover();
    }
    if (browse) {
        report.start("Boot shortcut");
        report.finish("B   Files",cyan);
        report.reason="B held at startup";
        bridgeFiles();
        recover();
    }
    const char *target=nullptr;
    bool stock=false;
    start("Boot overrides");
    if (!access("/boot.nds",F_OK)) target="/boot.nds";
    else if (!access("/udisk.nds",F_OK)) target="/udisk.nds";
    else stock=!access("/autorun1.nds",F_OK) || !access("/autorun2.nds",F_OK) ||
               !access("/autorun3.nds",F_OK);
    report.finish(target?target:stock?"Autorun":"None",cyan);
    bool fileMenu=false, fallback=false;
    if (!target && !stock) {
        start("Check xmenu.dat");
        FileMenu menu=identifyMenu("/xmenu.dat");
        fileMenu=menu==FileMenu::Xulu;
        fallback=menu==FileMenu::Missing || menu==FileMenu::Invalid;
        if (fileMenu) target="/xmenu.dat";
        stock=menu==FileMenu::Stock && browser::prefs.value[browser::AutoXMenu];
        report.finish(kind(menu),fileMenu||stock?lime:amber);
    }
    if (!target && !stock) {
        report.reason="Check xmenu.dat or Auto XMenu";
        report.failed=true;
        if (fallback) bridgeFiles();
    } else {
        if (!fileMenu && !finishSave()) recover();
        handoff(target,0);
    }
    recover();
}
#endif
