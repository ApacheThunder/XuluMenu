#ifdef XULU_BRIDGE
#include <nds.h>
#include <fat.h>
#include <sys/iosupport.h>
#include <unistd.h>
#include "browser-state.h"
#include "native/launch.h"
#include "nds_loader_arm9.h"
#include "nrio_detect.h"
#include "twl-launch.h"
#include "bridge-checks.h"
#include "bridge-files.h"
extern "C" {
#include "bridge-sram.h"
#ifndef XULU_DISK_PREVIEW
#include "format/disk-format.h"
#include "format/format-check.h"
#include "../nrio-driver/dldi/iointerface.h"
#endif
}

void InitGUI(bool);
namespace ui { void connectConsole(); }
namespace bridge {
static Report report{};
static Canvas frame;
static bool graphics, ready, mounted;
#ifndef XULU_DISK_PREVIEW
static bool probed;
static nrio_usb_type_t usb;
#endif
static Pixel *upper;
static char message[64];
static unsigned used;
static bool capture, escape;

// Preserve the actual save handler's output separately from boot decisions.
bool logText(const char *data,size_t size) {
    if (!capture) return graphics;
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
    return report.verbose && graphics;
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
    bool light=report.startup && report.verbose && report.busy;
    ui::consoleInk(light?Canvas::black:ink,light?Canvas::paper:bg,bg);
    if (light) frame.startupPage(report,false);
    else frame.top(report);
    send(frame,upper);
    if (light) frame.startupPage(report,true);
    else frame.bottom(report);
    send(frame,BG_GFX_SUB+16384);
}

static void start(const char *label,bool force=false) {
    report.start(label);
    report.reason=label;
    report.warning=false;
    report.page=Trace;
    report.failed=false;
    report.busy=true;
    if (report.verbose || force) bridgeDisplay();
}

#ifndef XULU_DISK_PREVIEW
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

#endif
static bool mount(bool show,bool settings=true) {
#ifdef XULU_DISK_PREVIEW
    if (!mounted) {
        start("N-Card read only",show);
        ready=mounted=isDSiMode() && xulu_mount_twl_cart();
        report.finish(ready?"Mounted":"Failed",ready?lime:coral);
        report.set(System,2,"N-Card setup",ready?"Ready":"Failed",ready?lime:coral);
        report.set(System,3,"Filesystem",mounted?"Mounted":"Failed",mounted?lime:coral);
    }
#else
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
#endif
    if (!mounted || !ready) return false;
    if (!settings) return true;
    start("Read settings",show);
    browser::readState();
    // Only normal startup uses the preference. Never override a recovery
    // session's Y toggle, or force settings reads on B and USB shortcuts.
    if (!show && browser::prefs.value[browser::BootVerbose]) report.verbose=true;
    bool automatic=browser::prefs.value[browser::AutoXMenu];
    report.finish(automatic?"Auto XMenu on":"Auto XMenu off");
    report.set(System,4,"Auto XMenu",automatic?"On":"Off");
    return true;
}

static void diagnostic(bool full) {
    // Keep the previous tool results on a quick check. Never show a prior
    // filesystem scan as current if a subsequent mount fails.
    report.findings[System]={};
    for (int i=4;i<rows;++i) report.data[System][i]={};
    for (int p=Files;p<=Saves;++p) {
        report.findings[p]={};
        for (auto &row:report.data[p]) row={};
    }
    bool good=true;
    if (full) {
        report.findings[Tools]={};
        const char *tools[]={"Stock uDisk","Stage 2","USB loader"};
        for (int i=0;i<3;++i) {
            report.scanStage=i+1;
            start(tools[i],true);
            // Give the first pressed state time to register even on a warm scan.
            if (!i) for (int frame=0;frame<8;++frame) swiWaitForVBlank();
            const int size=checkSRLbinary(i);
            char result[24];
            if (size>0) snprintf(result,sizeof(result),"%d B",size);
            else { strcpy(result,size==-2?"No memory":"Invalid"); good=false; }
            report.set(Tools,i,tools[i],result,size>0?lime:coral);
            report.finish(size>0?"Unpacked":result,size>0?lime:coral);
        }
        if (!good) report.flag(Tools,Severity::Error,"Check built-in tools");
        report.set(Tools,3,"Stream checks",good?"3 passed":"Incomplete",good?lime:coral);
        report.scanStage=4;
    }
    if (!mount(true)) {
        report.reason=mounted?"N-Card setup failed":"FAT mount failed";
        report.page=System;
        report.flag(System,Severity::Error,report.reason);
        report.failed=true;
        return;
    }
    if (full) report.scanStage=5;
    start("Storage space",true);
    struct statvfs fs={};
    bool known=statvfs("fat:/",&fs)==0;
    uint64_t unit=fs.f_frsize?fs.f_frsize:fs.f_bsize;
    if (known && unit && fs.f_blocks && fs.f_bavail<=fs.f_blocks) {
        char size[28];
        snprintf(size,sizeof(size),"%lu MiB",(unsigned long)(unit*fs.f_blocks>>20));
        report.set(System,5,"Capacity",size);
        snprintf(size,sizeof(size),"%lu MiB",(unsigned long)(unit*fs.f_bavail>>20));
        report.set(System,6,"Free",size);
        report.finish(size);
    } else {
        report.flag(System,Severity::Warning,"Space unavailable");
        report.set(System,5,"Capacity","Unavailable",amber);
        report.set(System,6,"Free","Unavailable",amber);
        report.finish("Unavailable",amber);
    }
    if (full) report.scanStage=6;
    start("Files and saves",true);
    scanFiles(report);
    report.finish("Scanned",cyan);
    if (full || report.selected==SaveStatus) {
        start("Read SRAM twice",true);
        uint32_t crc=0;
        const auto status=bridge_sram_sample(&crc);
        const char *result=status==SAMPLE_MATCH?"Match":status==SAMPLE_UNIFORM?"Uniform":
                           status==SAMPLE_CHANGED?"Unstable":"Read error";
        const Pixel color=status==SAMPLE_MATCH?lime:status==SAMPLE_UNIFORM?amber:coral;
        if (!report.data[Saves][5].key) report.set(Saves,5,"Save file","--",muted);
        char digest[12];
        snprintf(digest,sizeof digest,"%08lX",(unsigned long)crc);
        report.set(Saves,6,"SRAM x2 CRC32",status==SAMPLE_MATCH?digest:result,color);
        report.finish(result,color);
        if (status==SAMPLE_ERROR || status==SAMPLE_CHANGED) {
            report.sramFault=true;
        }
    }
    if (report.sramFault) report.flag(Saves,Severity::Error,"Check SRAM");
    if (report.saveBlocked) report.flag(Saves,Severity::Error,"Save writeback failed");
    report.summarize(full);
}

#ifndef XULU_DISK_PREVIEW
static void handoff(const char *target,int payload) {
    start(target?target:payload==1?"Stage 2":payload==2?"USB mode":"Stock uDisk");
    int rc=target ? int(runNdsFile(target,0,nullptr)) : runSRLbinary(payload);
    char value[24];
    snprintf(value,sizeof(value),"Returned %d",rc);
    report.finish(value,coral);
    report.failed=true;
    report.reason=target?"File launch failed":"Built-in loader failed";
}
// A save warning is distinct from a failed FAT mount. Never offer
// the unchecked route after we have seen an unsafe journal.
static bool allowStock() {
    if (report.saveBlocked || !mounted || !ready) return false;
    if (report.sramFault) {
        report.failed=true;
        report.reason="Check SRAM";
        return false;
    }
    if (journal(report)) return true;
    report.reason="Check pending save";
    report.failed=true;
    report.set(Saves,0,"Stock boot","Locked",coral);
    report.set(Saves,1,"Pending save","Use XuluMenu",amber);
    report.set(Saves,2,"Read errors","Use nrioTool",amber);
    report.set(Saves,3,"Firmware","Unchanged");
    report.page=Saves;
    report.details=true;
    return false;
}

static void requestStock() {
    if (report.saveBlocked || report.sramFault || (mounted && !ready)) {
        report.failed=true;
        report.reason=report.saveBlocked?"Save writeback locked":report.sramFault?"Check SRAM":"N-Card setup failed";
        return;
    }
    if (mounted && !allowStock()) return;
    report.details=false;
    report.formatMenu=false;
    report.unchecked=!mounted;
    report.rescue=false;
    report.confirm=true;
}

static const char *formatStage(udisk_native_format_stage stage) {
    static const char *const labels[]={"Checking layout","Reading bad blocks","Erasing data",
        "Writing filesystem","Writing block map","Complete","Testing blocks","Saving bad blocks"};
    return labels[stage];
}

static void formatProgress(void *,udisk_native_format_stage stage,uint32_t done,uint32_t total) {
    report.reason=formatStage(stage);
    report.formatInfo[0]=0;
    if (total) snprintf(report.formatInfo,sizeof report.formatInfo,"%lu / %lu blocks",
                        (unsigned long)done,(unsigned long)total);
    bridgeDisplay();
}

static disk_plan plan;
static bool released;

static void runFormat() {
    report.confirm=false;
    report.formatState=Report::Closed;
    if (report.saveBlocked || report.sramFault || (mounted ? !allowStock() : !report.unchecked)) return;
    // No filesystem calls, launches or remounts once the driver is detached.
    // The formatter, UI, fonts and progress buffers all live in RAM.
    report.formatState=Report::Progress;
    formatProgress(nullptr,UDISK_FORMAT_CHECK,0,0);
    if (mounted) fatUnmount("fat:");
    mounted=ready=false;
    udisk_native_format_report result{};
    if (FindDevice("fat:/")>=0) {
        report.formatState=Report::Stopped;
        report.reason="Cannot unmount N-Card";
        strcpy(report.formatInfo,"No format writes made.");
    } else if (disk_run(&plan,report.fullFormat,report.clusterKiB,formatProgress,&result)) {
        // Rebuild the logical map after the raw writer. Do not remount FAT.
        report.reason="Checking FAT readback";
        report.formatInfo[0]=0;
        bridgeDisplay();
        static uint8_t boot[512] __attribute__((aligned(4)));
        bool read=DLDI_Startup() && DLDI_ReadSectors(0,1,boot);
        DLDI_Shutdown();
        unsigned actual=read?nrio_cluster_kib(boot):0;
        if (read && nrio_format_matches_kib(boot,result.sectors,report.clusterKiB)) {
            report.formatState=Report::Success;
            report.reason=report.clusterKiB==16?"Verified 16 KiB clusters":report.clusterKiB==32?"Verified 32 KiB clusters":"Verified 64 KiB clusters";
            snprintf(report.formatInfo,sizeof report.formatInfo,"%lu blocks skipped",(unsigned long)result.bad_blocks);
        } else {
            report.formatState=Report::Stopped;
            report.reason=read?"FAT readback mismatch":"Cannot reread FAT";
            if (actual) snprintf(report.formatInfo,sizeof report.formatInfo,"Cart reports %u KiB",actual);
            else strcpy(report.formatInfo,"Data was written.");
        }
    } else {
        report.formatState=Report::Stopped;
        report.reason=formatStage(result.stage);
        if (result.stage==UDISK_FORMAT_CHECK) strcpy(report.formatInfo,"No format writes made.");
        else snprintf(report.formatInfo,sizeof report.formatInfo,"Page %08lX",(unsigned long)result.page);
    }
    bridgeDisplay();
    for (;;) swiWaitForVBlank();
}

static void confirmStock(unsigned key) {
    if (report.saveBlocked) { report.confirm=false; return; }
    if (report.formatMenu) {
        if (key!=KEY_Y) return;
        report.confirm=false;
        if (mounted ? allowStock() : report.rescue) handoff(nullptr,3);
        return;
    }
    if (report.rescue) {
        if (key!=KEY_X || mounted) return;
        report.confirm=false;
        handoff(nullptr,0);
        return;
    }
    if (key==KEY_Y && report.unchecked && !mounted) {
        report.rescue=true;
        return;
    }
    const bool format=key==KEY_X;
    if (!format && key!=KEY_A) return;
    report.confirm=false;
    if (!mounted && !mount(true,false)) {
        report.reason=mounted?"N-Card setup failed":"FAT mount failed";
        report.failed=true;
        if (!mounted) {
            report.busy=false;
            report.details=false;
            report.confirm=report.rescue=true;
            report.formatMenu=format;
        }
        return;
    }
    if (!allowStock()) return;
    if (format) {
        report.unchecked=false;
        report.confirm=report.formatMenu=true;
        return;
    }
    handoff(nullptr,0);
}

static void fileBoot() {
    if (!mount(true,false)) {
        report.reason=mounted?"N-Card setup failed":"FAT mount failed";
        report.failed=true;
        return;
    }
    start("Check xmenu.dat",true);
    FileMenu menu=identifyMenu("/xmenu.dat");
    report.finish(kind(menu),menu==FileMenu::Xulu?lime:amber);
    if (menu==FileMenu::Xulu) handoff("/xmenu.dat",0);
    else if (menu==FileMenu::Stock) {
        const char *error=stockMenuCheck("/xmenu.dat");
        if (error) { report.reason=error; report.failed=true; }
        else if (allowStock()) handoff(nullptr,4);
    } else {
        report.reason=menu==FileMenu::ReadError?"Menu read error":
                      menu==FileMenu::Missing?"Missing xmenu.dat":"Invalid xmenu.dat";
        report.failed=true;
    }
}

static bool finishSave() {
    if (report.saveBlocked) return false;
    if (!graphics && !report.verbose) ui::connectConsole();
    start("Save writeback");
    used=0;
    escape=false;
    for (auto &row:report.data[Messages]) row={};
    capture=true;
    bool saved=xulu_finish_pending_native_save();
    logText("\n",1);
    capture=false;
    report.finish(saved?"Ready":"Stopped",saved?lime:coral);
    if (!saved) {
        report.saveBlocked=true;
        report.failed=true;
        report.reason="Save writeback failed";
        if (!report.data[Messages][0].key)
            report.append(Messages,"","Keep the cart and save files.",coral);
        report.page=Messages;
        report.details=true;
    }
    return saved;
}

// USB gives the host write access. Never consume or discard a pending
// save just to expose the disk, including during automatic USB startup.
static void usbBoot(bool manual=false) {
    if (!probed) probe();
    if (!usb.board_type) {
        report.failed=true;
        report.reason="No USB adapter";
        return;
    }
    if (report.sramFault) {
        report.failed=true;
        report.reason="Check SRAM";
        return;
    }
    if (report.saveBlocked || !mount(true,false) || !journal(report)) {
        report.failed=true;
        report.page=Saves;
        report.reason=mounted && ready?"Check pending save":"USB needs readable FAT";
        // Never grant direct PC writes without a readable, idle journal.
        // The explicit adapter route can offer the stock rescue handoff.
        if (manual && !mounted && !report.saveBlocked) {
            report.details=false;
            report.confirm=report.rescue=true;
        }
        return;
    }
    handoff(nullptr,2);
}
#endif

extern "C" __attribute__((noinline)) void bridgeFiles() {
    report.startup=false;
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
            k=keysDown()&(KEY_A|KEY_B|KEY_SELECT);
            k|=keysDownRepeat()&(KEY_UP|KEY_DOWN|KEY_L|KEY_R);
        } while (!k);
        if (k&KEY_B) {
            if (!files.parent()) return;
        } else if (k&KEY_SELECT) {
            files.inspect([](unsigned percent) {
                scanKeys();
                if (keysHeld()&KEY_B) return false;
                frame.base();
                frame.center(52,"Calculating CRC32",ink);
                frame.box(28,88,200,6,rule,2);
                if (percent) frame.box(28,88,percent*2,6,cyan,2);
                frame.center(119,"Hold B to cancel",muted);
                send(frame,BG_GFX_SUB+16384);
                return true;
            });
        } else if (!files.confirm && (k&(KEY_UP|KEY_DOWN|KEY_L|KEY_R))) {
            files.move(k&KEY_UP?-1:k&KEY_DOWN?1:k&KEY_L?-Lite::pageSize:Lite::pageSize);
        } else if ((k&KEY_A) && files.open(report.saveBlocked || report.sramFault)) {
#ifdef XULU_DISK_PREVIEW
            files.confirm=false;
            files.notice="Preview only";
#else
            if (finishSave()) {
                start("Start homebrew",true);
                const char *arg=files.path;
                int rc=runNdsFile(arg,1,&arg);
                report.finish("Stopped",coral);
                report.reason=rc==RUN_NDS_LOADER_FAILED?"Loader unpack failed":"Homebrew launch failed";
                report.failed=true;
            }
            return;
#endif
        }
    }
}

[[noreturn]] static void recover() {
    report.startup=false;
    for (;;) {
        // X/Y arrive from ARM7. The two display transfers wait for VBlank,
        // giving ARM7 time to start sampling before the first key scan.
        report.busy=false;
        fifoSendValue32(FIFO_USER_02,1);
        bridgeDisplay();
        unsigned k;
        do {
            swiWaitForVBlank();
            scanKeys();
            k=keysDown();
            if (report.details && !report.confirm) k|=keysDownRepeat()&(KEY_LEFT|KEY_RIGHT);
#ifndef XULU_DISK_PREVIEW
            if (report.formatState==Report::Review && !(keysHeld()&(KEY_L|KEY_R|KEY_A))) released=true;
#endif
        } while (!(k&(KEY_L|KEY_R|KEY_A|KEY_B|KEY_X|KEY_Y|KEY_DOWN|KEY_UP|
                    ((report.formatState || (report.details && !report.confirm)) ? KEY_LEFT|KEY_RIGHT : 0))));
        fifoSendValue32(FIFO_USER_02,0);
        if (report.confirm) {
            if (k&KEY_B) { report.confirm=false; report.formatState=Report::Closed; continue; }
            if (keysHeld()&(KEY_START|KEY_SELECT)) continue;
#ifndef XULU_DISK_PREVIEW
            if (report.formatState==Report::Options) {
                if (k==KEY_UP || k==KEY_DOWN) report.fullFormat=!report.fullFormat;
                if (k==KEY_LEFT || k==KEY_RIGHT) {
                    unsigned kib=report.clusterKiB;
                    do {
                        kib=k==KEY_LEFT ? (kib==16?64:kib/2) : (kib==64?16:kib*2);
                    } while (!udisk_format_type(plan.sectors,kib));
                    report.clusterKiB=kib;
                    report.fatBits=udisk_format_type(plan.sectors,kib);
                }
                if (k==KEY_A) {
                    released=false;
                    disk_plan verify{};
                    if (disk_plan_read(&verify) && !memcmp(&plan,&verify,sizeof plan)) report.formatState=Report::Review;
                    else {
                        report.formatState=Report::Closed;
                        report.confirm=false;
                        report.reason="Check boot maps";
                        report.failed=true;
                    }
                }
            } else if (report.formatState==Report::Review) {
                if (released && (k&KEY_A) && keysHeld()==(KEY_L|KEY_R|KEY_A)) runFormat();
            } else if (report.selected==USB && !report.rescue) {
                if (k!=KEY_A) continue;
                report.confirm=false;
                probed=false;
                usbBoot(true);
            } else confirmStock(k);
#else
            if (k==KEY_X && !report.formatMenu) report.formatMenu=true;
            else if (k==KEY_Y && report.formatMenu) {
                report.confirm=false;
                report.reason="Preview only";
            }
#endif
            continue;
        }
        if (report.details && (k==KEY_LEFT || k==KEY_RIGHT)) {
            int next=report.firstLine+(k==KEY_LEFT?-1:1);
            if (next>=0 && next+rows<=frame.reportLines(report,false)) report.firstLine=next;
            continue;
        }
        report.firstLine=0;
        if (k&KEY_B) {
            report.details=false;
            report.reason=report.preview?"Read-only preview":"Recovery";
            report.warning=false;
            report.failed=false;
        } else if (k&(KEY_L|KEY_R)) {
            report.details=true;
            report.page=(report.page+(k&KEY_L?pages-1:1))%pages;
        } else if (k&(KEY_UP|KEY_DOWN)) {
            report.details=false;
            int delta=k&KEY_UP?-1:1;
            int next=report.selected+delta;
            report.selected=(next+ActionCount)%ActionCount;
            if (next>=0 && next<ActionCount) {
                for (int offset=12;offset>0;offset-=6) {
                    report.slide=-delta*offset;
                    bridgeDisplay();
                }
                report.slide=0;
            }
        } else if (k&KEY_Y) {
            report.verbose=!report.verbose;
        } else if ((k&KEY_X) || report.selected==Diagnostics ||
                   report.selected==SaveStatus || report.selected==Storage) {
            report.details=true;
            diagnostic((k&KEY_X) || report.selected==Diagnostics);
            report.scanStage=0;
        } else if (report.selected==Browse) {
            report.failed=false;
            bridgeFiles();
            if (report.saveBlocked) { report.failed=true; report.reason="Save writeback failed"; }
            else if (!report.failed) report.reason=report.preview?"Read-only preview":"Recovery";
#ifdef XULU_DISK_PREVIEW
        } else if (report.selected==Stock) {
            report.details=report.formatMenu=false;
            report.confirm=true;
        } else {
            report.failed=false;
            report.reason=report.selected==Format?"Format disabled":report.selected==USB?"DSi has no Slot-2":"Launch disabled";
#else
        } else if (report.selected==Launch && !report.sramFault) {
            fileBoot();
        } else if (report.saveBlocked || report.sramFault) {
            report.failed=true;
            report.reason=report.sramFault?"Check SRAM":"Save writeback locked";
        } else {
            if (report.selected==USB) {
                probe();
                if (!usb.board_type) {
                    report.failed=true;
                    report.reason="No USB adapter";
                    continue;
                }
                report.rescue=report.formatMenu=false;
                report.details=false;
                report.confirm=true;
            } else if (report.selected==Format) {
                // The raw formatter can rebuild a missing FAT map. If a filesystem
                // mounts, its pending-save checks still take precedence.
                mount(true,false);
                if (mounted && !allowStock()) continue;
                if (!disk_plan_read(&plan)) {
                    report.failed=true;
                    report.reason="Check boot maps";
                    continue;
                }
                report.unchecked=!mounted;
                report.details=report.rescue=report.formatMenu=false;
                report.fullFormat=false;
                report.clusterKiB=64;
                report.fatBits=udisk_format_type(plan.sectors,64);
                report.formatState=Report::Options;
                report.confirm=true;
            } else requestStock();
#endif
        }
    }
}
}

int RecoveryPrompt(bool mountFailed) {
    using namespace bridge;
#ifdef XULU_DISK_PREVIEW
    report.preview=true;
    report.reason="Read-only preview";
#else
    report.reason=mountFailed?"N-Card filesystem did not mount":"L + R held at startup";
    report.failed=mountFailed;
#endif
    if (!mountFailed) {
        report.start(report.preview?"DSi preview":"Recovery keys");
        report.finish(report.preview?"Read only":"L + R",cyan);
        report.set(System,0,"Slot-2 USB",report.preview?"No Slot-2":"Not probed",muted);
        report.set(System,1,"Chip ID / rev","--",muted);
        report.set(System,2,"N-Card setup","Not attempted",muted);
        report.set(System,3,"Filesystem","Not mounted",muted);
    }
    recover();
}

int bridgeBoot() {
#ifdef XULU_DISK_PREVIEW
    return RecoveryPrompt(false);
#else
    using namespace bridge;
    // Allow a held X to request verbose boot on the first scan.
    fifoSendValue32(FIFO_USER_02,1);
    swiWaitForVBlank();
    swiWaitForVBlank();
    scanKeys();
    const u32 held=keysHeld();
    fifoSendValue32(FIFO_USER_02,0);
    report.verbose=(held&KEY_X)!=0;
    if ((held&(KEY_L|KEY_R))==(KEY_L|KEY_R)) {
        const u32 stage=KEY_A|KEY_B|KEY_UP;
        if ((held&stage)!=stage) return RecoveryPrompt(false);
        handoff(nullptr,1);
        recover();
    }
    report.startup=true;
    probe();
    if (!(held&(KEY_B|KEY_SELECT)) && usb.board_type) {
        usbBoot();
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
    // Only a missing override allows the next route. Never launch a
    // lower-priority file because the cart could not answer a lookup.
    const char *winner="None";
    for (unsigned i=0;i<sizeof(bootFiles)/sizeof(*bootFiles);++i) {
        const char *path=bootFiles[i]+4;
        struct stat st;
        if (stat(path,&st)) {
            if (errno==ENOENT) continue;
            report.reason="Boot file read error";
        } else if (!S_ISREG(st.st_mode) || st.st_size<=0) {
            report.reason="Invalid boot file";
        } else {
            winner=path+1;
            if (i<2) target=path;
            else stock=true;
            break;
        }
        report.finish(path+1,coral);
        report.failed=true;
        recover();
    }
    report.finish(winner,cyan);
    bool fileMenu=false, fallback=false;
    if (!target && !stock) {
        start("Check xmenu.dat");
        FileMenu menu=identifyMenu("/xmenu.dat");
        if (menu==FileMenu::ReadError) {
            report.finish(kind(menu),coral);
            report.reason="Cannot read xmenu.dat";
            report.failed=true;
            recover();
        }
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
#endif
}
#endif
