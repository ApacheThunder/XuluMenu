// Simulate process loss or a failed operation using disposable host files.
// The in-memory cart holds the same bytes across each simulated reboot.
#include "bank-fixture.c"
#include "native/save-record.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define SAVE "fat:/test.SAV"
#define BACKUP SAVE ".xulu-4m-bak"
#define JOURNAL "fat:/dsystem/lastsave.sdb"
static uint8_t before[BANK_SAVE_BYTES], after[BANK_SAVE_BYTES], window[BANK_BYTES];
static uint8_t record[XULU_SAVE_RECORD_BYTES], other[XULU_SAVE_RECORD_BYTES];
static size_t bytes, length;
static int point, calls;
enum fault { NORMAL, INTERRUPT, FAIL, REPLACE, SHORT_READ, TORN };
static enum fault mode;

static void put(const char *path, const void *buf, size_t n)
{
    FILE *f = fopen(path, "wb");
    assert(f && fwrite(buf, 1, n, f) == n && !fclose(f));
}

static bool equal(const char *path, const void *buf, size_t n)
{
    static uint8_t check[BANK_SAVE_BYTES];
    assert(n <= sizeof check);
    FILE *f = fopen(path, "rb");
    if (!f)
        return false;
    bool ok = fread(check, 1, n, f) == n && !memcmp(check, buf, n) && fgetc(f) == EOF && !ferror(f);
    return !fclose(f) && ok;
}

static int hit(void)
{
    if (mode != INTERRUPT && mode != FAIL)
        return 0;
    if (++calls != point)
        return 0;
    if (mode == INTERRUPT)
        _exit(77);
    errno = EIO;
    return 1;
}
int __real_fsync(int);
int __wrap_fsync(int fd) { return hit() ? -1 : __real_fsync(fd); }
int __real_unlink(const char *);
int __wrap_unlink(const char *p) { return hit() ? -1 : __real_unlink(p); }
size_t __real_fwrite(const void *, size_t, size_t, FILE *);
size_t __wrap_fwrite(const void *buf, size_t s, size_t n, FILE *f)
{
    return __real_fwrite(buf, s, hit() ? n / 2 : n, f);
}
size_t __real_fread(void *, size_t, size_t, FILE *);
size_t __wrap_fread(void *buf, size_t s, size_t n, FILE *f)
{
    if (mode == SHORT_READ && n == length) {
        mode = NORMAL;
        return __real_fread(buf, s, n - 1, f);
    }
    return __real_fread(buf, s, n, f);
}
int __real_rename(const char *, const char *);
int __wrap_rename(const char *a, const char *b)
{
    if (hit())
        return -1;
    int rc = __real_rename(a, b);
    if (!rc && !strcmp(b, SAVE)) {
        if (mode == REPLACE)
            put(JOURNAL, other, length);
        if (mode == TORN)
            put(SAVE, "bad", 3);
    }
    return rc;
}

// The stock worker replay is separate. Here exercise the real erased
// half selection and overlay header check without embedding stock code.
bool __wrap_bank_verify_worker(void) { return true; }
static unsigned geometry;
static void setup(int bank)
{
    static unsigned id;
    char dir[32];
    snprintf(dir, sizeof dir, "trial-%u", id++);
    assert(!mkdir(dir, 0700) && !chdir(dir));
    assert(!mkdir("fat:", 0700) && !mkdir("fat:/dsystem", 0700));
    initialize(geometry);
    memset(before, 0x31, sizeof before);
    memcpy(after, before, sizeof before);
    memset(window, 0x67, sizeof window);
    memcpy(after + (bank == 1 ? BANK_BYTES : 0), window, BANK_BYTES);
    bytes = bank < 0 ? BANK_BYTES + 7 : BANK_SAVE_BYTES;
    size_t (*encode)(const char *, uint8_t *) =
        bank < 0 ? xulu_stock_save_record : xulu_bank_record;
    length = encode("/test.SAV", record);
    assert(length && encode("/next.SAV", other) == length);
    put(SAVE, before, bytes);
    put(JOURNAL, record, length);
    if (bank >= 0) {
        uint32_t table[] = {0xfeefab01, address[0], 0xfeefab02, address[1]};
        put("fat:/dsystem/savetype.sdb", table, sizeof table);
        put(BACKUP, window, sizeof window);
        static uint32_t overlay[BANK_BYTES / 4];
        uint32_t header[] = {0xe012e00e, address[0], address[1], geometry};
        memcpy(overlay + 0x200 / 4, header, sizeof header);
        put(BANK_OVERLAY, overlay, sizeof overlay);
        set_half(0, bank == 0 ? NULL : after);
        set_half(1, bank == 1 ? NULL : after + BANK_BYTES);
    }
}

static void restart_matrix(int bank, enum fault fault)
{
    int step;
    for (step = 1; step < 30; ++step) {
        setup(bank);
        fflush(NULL);
        pid_t pid = fork();
        assert(pid >= 0);
        if (!pid) {
            point = step;
            mode = fault;
            bool ok = stage(window);
            if (calls >= point)
                assert(!ok);
            _exit(ok ? 0 : 77);
        }
        int status;
        assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status));
        bool clean = WEXITSTATUS(status) == 0;
        if (!clean)
            assert(WEXITSTATUS(status) == 77 && equal(JOURNAL, record, length));
        assert(stage(window) && !changes());
        assert(equal(SAVE, after, bytes) && access(JOURNAL, F_OK));
        if (bank >= 0)
            assert(equal(BACKUP, before, bytes));
        assert(stage(window) && equal(SAVE, after, bytes));
        assert(!chdir(".."));
        if (clean)
            break;
    }
    assert(step < 30);
    printf("PASS %u pages, route %d, %d %s and restarts\n", geometry, bank, step - 1,
           fault == FAIL ? "failures" : "interruptions");
}

int main(void)
{
    for (geometry = 64; geometry <= 128; geometry *= 2)
        for (int bank = -1; bank <= 1; ++bank) {
            restart_matrix(bank, INTERRUPT);
            restart_matrix(bank, FAIL);
            setup(bank);
            mode = REPLACE;
            assert(!stage(window) && equal(JOURNAL, other, length));
            mode = NORMAL;
            assert(!chdir(".."));
            setup(bank);
            mode = TORN;
            assert(!stage(window) && equal(JOURNAL, record, length));
            mode = NORMAL;
            assert(!stage(window) && equal(SAVE ".xulu-old", before, bytes));
            if (bank >= 0)
                assert(equal(BACKUP, before, bytes));
            assert(!chdir(".."));
            setup(bank);
            mode = SHORT_READ;
            assert(!stage(window) && mode == NORMAL && equal(JOURNAL, record, length));
            assert(!chdir(".."));
        }
    geometry = 128;
    setup(0);
    uint8_t padded[513] = {0};
    padded[512] = 0x7a;
    put(JOURNAL, padded, sizeof padded);
    assert(!stage(window) && equal(JOURNAL, padded, sizeof padded));
    put(JOURNAL, record, 12);
    assert(!stage(window) && equal(JOURNAL, record, 12));
    assert(!rename(JOURNAL, JOURNAL ".xulu-old"));
    assert(!stage(window) && equal(JOURNAL ".xulu-old", record, 12));
    assert(!chdir(".."));
    setup(-1);
    memset(window, 255, sizeof window);
    assert(!rename(SAVE, SAVE ".xulu-old"));
    assert(stage(window) && equal(SAVE, before, bytes));
    puts("PASS owner replacement, torn publication, short reads, damaged markers and erased SRAM");
}
