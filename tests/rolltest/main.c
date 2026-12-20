// Task 08: exercise production save publication on disposable SD files.
// No Slot-1 backend. The active bank and SRAM are generated in RAM.
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef ARM9
#include <nds.h>
#include <fat.h>
#endif
#include "native/save-record.h"
#include "native/compact-stdio.h"
#include "native/launch-status.h"

#define SAVE "fat:/test.SAV"
#define PREV SAVE ".xulu-4m-bak"
#define RECORD "fat:/dsystem/lastsave.sdb"
#define TABLE "fat:/dsystem/savetype.sdb"
static char root[32], folder[48];
static int fault, hits;
enum { OFF, SHORT, ROLLBACK, BACKUP, GAP, CLEANUP, CLEAR };
static const char *const labels[] = {"",
                                     "Short write",
                                     "Rename rollback",
                                     "Backup rename",
                                     "Missing live file",
                                     "Old file cleanup",
                                     "Journal removal"};

// Redirect even the production code's absolute fat: names. Refuse all
// other paths, including parent traversal and unexpected drive names.
static bool resolve(const char *name, char out[128])
{
    if (!folder[0] || strncmp(folder, "sd:/ROLL", 8) || strncmp(name, "fat:/", 5) ||
        strchr(name + 5, ':') || strchr(name + 5, 92) || strstr(name, "..") || strlen(name) > 70) {
        errno = EINVAL;
        return false;
    }
    snprintf(out, 128, "%s/%s", folder, name + 5);
    return true;
}
static FILE *open_test(const char *name, const char *mode)
{
    char path[128];
    return resolve(name, path) ? fopen(path, mode) : NULL;
}
static int stat_test(const char *name, struct stat *st)
{
    char path[128];
    return resolve(name, path) ? stat(path, st) : -1;
}
static int mkdir_test(const char *name, int mode)
{
    char path[128];
    return resolve(name, path) ? mkdir(path, mode) : -1;
}
static int failed(void)
{
    ++hits;
    errno = EIO;
    return -1;
}
static int rename_test(const char *from, const char *to)
{
    char a[128], b[128];
    if (!resolve(from, a) || !resolve(to, b))
        return -1;
    if ((fault == ROLLBACK || fault == GAP) && !strcmp(from, SAVE ".xulu-new"))
        return failed();
    if (fault == GAP && !strcmp(from, SAVE ".xulu-old"))
        return failed();
    if (fault == BACKUP && !strcmp(from, PREV ".xulu-new"))
        return failed();
    return rename(a, b);
}
static int unlink_test(const char *name)
{
    char path[128];
    if (!resolve(name, path))
        return -1;
    if ((fault == CLEANUP && !strcmp(name, SAVE ".xulu-old")) ||
        (fault == CLEAR && !strcmp(name, RECORD)))
        return failed();
    return unlink(path);
}
static size_t write_test(const void *buf, size_t size, size_t count, FILE *stream)
{
    if (fault == SHORT && count >= 1024) {
        ++hits;
        count /= 2;
    }
    return fwrite(buf, size, count, stream);
}
static int quiet(const char *s)
{
    (void)s;
    return 0;
}
#define fopen open_test
#define stat(p, s) stat_test(p, s)
#define mkdir mkdir_test
#define rename rename_test
#define unlink unlink_test
#define fwrite write_test
#define puts quiet
#undef printf
static int quiet_format(const char *format, ...) { (void)format; return 0; }
#define printf quiet_format
#include "../bank-fixture.c"
#include "native/save-files.c"
#undef printf
#undef puts
#undef fwrite
#undef unlink
#undef rename
#undef mkdir
#undef stat
#undef fopen

// Synthetic overlay metadata only. No ROM or stock payload is needed.
bool bank_verify_worker(void) { return true; }

static unsigned char original[BANK_SAVE_BYTES], updated[BANK_SAVE_BYTES], active_bytes[BANK_BYTES];
static unsigned char owner_record[XULU_SAVE_RECORD_BYTES];
static unsigned char overlay_data[BANK_BYTES];
static char failure[64];
static bool put_test(const char *name, const void *bytes, size_t n)
{
    FILE *f = open_test(name, "wb");
    if (!f)
        return false;
    bool ok = fwrite(bytes, 1, n, f) == n && !fflush(f) && !fsync(fileno(f));
    return !fclose(f) && ok;
}
static bool missing(const char *name)
{
    struct stat st;
    return stat_test(name, &st) != 0 && errno == ENOENT;
}
#ifdef ARM9
// Rebuild the libfat cache, but do not send SDMMC_SD_START again.
// The legacy interface keeps the physical SD device initialized on unmount.
static DISC_INTERFACE warm_sd;
static bool already_started(void) { return true; }
static void status(const char *step)
{
    iprintf("\x1b[5;0H%-30s\n",step);
    fflush(stdout);
    swiWaitForVBlank();
}
#else
static void status(const char *step) { (void)step; }
#endif
static bool remount(void)
{
#ifdef ARM9
    status("Closing SD filesystem");
    fatUnmount("sd:");
    status("Opening fresh FAT cache");
    return fatMountSimple("sd", &warm_sd);
#else
    return true;
#endif
}
#define CHECK(expr, reason)                                                                        \
    do {                                                                                           \
        if (!(expr)) {                                                                             \
            snprintf(failure, sizeof failure, "%s (%d)", reason, errno);                           \
            return false;                                                                          \
        }                                                                                          \
    } while (0)
static bool trial(int test)
{
    int bank = test <= ROLLBACK ? -1 : (test - BACKUP) % 2;
    size_t size = bank < 0 ? BANK_BYTES + 7 : BANK_SAVE_BYTES;
    snprintf(folder, sizeof folder, "%s/T%d", root, test);
    status("Creating test folders");
    CHECK(!mkdir(folder, 0777), "New case folder");
    CHECK(!mkdir_test("fat:/dsystem", 0777), "New metadata folder");
    status("Preparing RAM fixture");
    initialize(128);
    memset(original, 0x31, sizeof original);
    memcpy(updated, original, sizeof original);
    memset(active_bytes, 0x67, sizeof active_bytes);
    memcpy(updated + (bank == 1 ? BANK_BYTES : 0), active_bytes, BANK_BYTES);
    size_t n = bank < 0 ? xulu_stock_save_record("/test.SAV", owner_record)
                        : xulu_bank_record("/test.SAV", owner_record);
    status("Writing original save");
    CHECK(n && put_test(SAVE,original,size),"Seed save");
    status("Writing pending record");
    CHECK(put_test(RECORD,owner_record,n),"Seed journal");
    if (bank >= 0) {
        status("Writing bank metadata");
        uint32_t table[] = {0xfeefab01, address[0], 0xfeefab02, address[1]};
        uint32_t header[] = {0xe012e00e, address[0], address[1], 128};
        memcpy(overlay_data + 0x200, header, sizeof header);
        CHECK(put_test(TABLE, table, sizeof table) &&
                  put_test(BANK_OVERLAY, overlay_data, BANK_BYTES) &&
                  put_test(PREV, original, BANK_BYTES),
              "Seed banks");
        set_half(0, bank == 0 ? NULL : original);
        set_half(1, bank == 1 ? NULL : original + BANK_BYTES);
    }
    status("Injecting one failure");
    hits = 0;
    fault = test;
    bool ok = stage(active_bytes);
    fault = OFF;
    CHECK(!ok && hits == (test == GAP ? 2 : 1), "Fault not reached");
    CHECK(remount(), "First remount");
    status("Checking preserved files");
    CHECK(matches_file(RECORD, owner_record, n, NULL), "Pending record lost");
    if (test == GAP) {
        CHECK(missing(SAVE) && matches_file(SAVE ".xulu-old", original, size, NULL),
              "Old file lost");
    } else if (test == CLEANUP || test == CLEAR) {
        CHECK(matches_file(SAVE, updated, size, NULL), "Published file changed");
        if (test == CLEANUP)
            CHECK(matches_file(SAVE ".xulu-old", original, size, NULL), "Fallback lost");
    } else
        CHECK(matches_file(SAVE, original, size, NULL), "Rollback failed");
    if (test == BACKUP)
        CHECK(matches_file(PREV, original, BANK_BYTES, NULL), "Backup changed");
    status("Retrying writeback");
    CHECK(stage(active_bytes), "Retry failed");
    CHECK(remount(), "Second remount");
    status("Verifying save and backup");
    CHECK(matches_file(SAVE, updated, size, NULL), "Retry data mismatch");
    CHECK(missing(RECORD) && missing(SAVE ".xulu-old") && missing(SAVE ".xulu-new"),
          "Cleanup failed");
    if (bank >= 0)
        CHECK(matches_file(PREV, original, size, NULL), "Backup mismatch");
    status("Checking second startup");
    CHECK(!changes() && stage(active_bytes) && matches_file(SAVE, updated, size, NULL),
          "Repeat changed data");
    return true;
}

static int run(void)
{
    // Never reuse an earlier run even if it ended before the report.

    for (int i = 0; i < 1000; i++) {
        snprintf(root, sizeof root, "sd:/ROLL%03d", i);
        if (!mkdir(root, 0777))
            break;
        if (errno != EEXIST || i == 999) {
            puts("No new SD folder");
            return 1;
        }
    }
    printf("%s\nKeep power connected.\n", root);
    unsigned passed = 0;
    char probe[128];
    strcpy(folder, root);
    if (resolve("fat:/../test.SAV", probe) || resolve("sd:/test.SAV", probe) ||
        resolve("fat:/cart:/test.SAV", probe))
        return 1;
    for (int i = 1; i <= CLEAR; i++) {
#ifdef ARM9
        consoleClear();
        iprintf("RollTrace  %d/6\n%s\n%s\nKeep power connected.\n",i,labels[i],root);
#else
        printf("%d %s...\n", i, labels[i]);
#endif
        if (!trial(i)) {
            printf("STOP %s\n", failure);
            break;
        }
        ++passed;
    }
    char path[64];
    snprintf(path, sizeof path, "%s/REPORT.TXT", root);
    FILE *f = fopen(path, "wb");
    if (!f) {
        puts("Report open failed");
        return 1;
    }
    for (unsigned i = 1; i <= passed; i++)
        fprintf(f, "PASS %s\n", labels[i]);
    fprintf(f, "Result %u/6 %s\n", passed, failure);
    int err = ferror(f);
    if (fclose(f) || err) {
        puts("Report write failed");
        return 1;
    }
    return passed == CLEAR ? 0 : 1;
}

int main(void)
{
#ifdef ARM9
    consoleDemoInit();
    puts("RollTrace / SD only\n\n6 simulated write failures\nDisposable files (~10 MiB)\nNo N-Card "
         "needed\n\nA  Run     B  Cancel");
    do {
        swiWaitForVBlank();
        scanKeys();
    } while (keysHeld() & (KEY_A | KEY_B));
    unsigned buttons;
    do {
        swiWaitForVBlank();
        scanKeys();
        buttons = keysDown() & (KEY_A | KEY_B);
    } while (!buttons);
    if ((buttons & KEY_B) || !isDSiMode() || !get_io_dsisd() ||
        !fatMountSimple("sd", get_io_dsisd())) {
        puts((buttons & KEY_B) ? "Cancelled" : "Need DSi SD");
    } else {
        consoleClear();
        warm_sd=*get_io_dsisd();
        warm_sd.startup=already_started;
        int failed = run();
        fatUnmount("sd:");
        puts(failed ? "Test stopped" : "PASS 6/6");
    }
    puts("Photo, then power off.");
    for (;;)
        swiWaitForVBlank();
#else
    int error = run();
    if (!error)
        puts("PASS 6/6");
    return error;
#endif
}
