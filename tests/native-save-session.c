#include "native/save-session.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { BYTES = 512 };
struct fake {
    uint8_t save[BYTES], sram[BYTES];
    unsigned uploads, reads, flaky_uploads, publications, erased_reads, failed_reads, blank_after;
    bool pending, unstable, publish_fails, journal_fails;
};

static bool pending(void *ctx, bool *exists)
{
    struct fake *f = ctx;
    *exists = f->pending;
    return true;
}

static bool read_save(void *ctx, void *dest, size_t bytes)
{
    struct fake *f = ctx;
    memcpy(dest, f->save, bytes);
    return true;
}

static bool write_sram(void *ctx, const void *data, size_t bytes)
{
    struct fake *f = ctx;
    ++f->uploads;
    memcpy(f->sram, data, bytes);
    if (f->uploads <= f->flaky_uploads) f->sram[bytes - 1] ^= 1;
    return true;
}

static bool read_sram(void *ctx, void *dest, size_t bytes)
{
    struct fake *f = ctx;
    ++f->reads;
    if (f->failed_reads) {
        --f->failed_reads;
        return false;
    }
    if (f->erased_reads && f->reads > f->blank_after) {
        --f->erased_reads;
        memset(dest, 0xff, bytes);
        return true;
    }
    memcpy(dest, f->sram, bytes);
    if (f->reads & 1u && f->unstable) ((uint8_t *)dest)[bytes - 1] ^= 1;
    return true;
}

static bool mark_pending(void *ctx)
{
    struct fake *f = ctx;
    if (f->journal_fails) return false;
    return f->pending = true;
}

static bool publish(void *ctx, const void *data, size_t bytes)
{
    struct fake *f = ctx;
    assert(f->pending);
    if (f->publish_fails) return false;
    memcpy(f->save, data, bytes);
    ++f->publications;
    return true;
}

static bool clear(void *ctx)
{
    struct fake *f = ctx;
    assert(f->publications);
    f->pending = false;
    return true;
}

int main(void)
{
    struct fake f = {.flaky_uploads = 2};
    struct xulu_save_io io = {&f, pending, read_save, write_sram, read_sram,
                             mark_pending, publish, clear, NULL};
    uint8_t a[BYTES], b[BYTES];
    memset(f.save, 0xff, BYTES);
    f.failed_reads = XULU_SAVE_VERIFY_TRIES;
    assert(xulu_save_begin(&io, a, b, BYTES) == XULU_SAVE_READBACK_FAILED);
    assert(!f.uploads && !f.pending);
    memset(f.save, 0xaa, BYTES);

    assert(xulu_save_begin(&io, a, b, BYTES) == XULU_SAVE_OK);
    assert(f.uploads == 3 && f.pending && !memcmp(f.save, f.sram, BYTES));
    f.sram[0] = 0x12;
    assert(xulu_save_begin(&io, a, b, BYTES) == XULU_SAVE_PENDING && f.sram[0] == 0x12);

    f.unstable = true;
    assert(xulu_save_finish(&io, a, b, BYTES) == XULU_SAVE_VERIFY_FAILED);
    assert(f.pending && f.save[0] == 0xaa && f.publications == 0);
    f.unstable = false;

    f.publish_fails = true;
    assert(xulu_save_finish(&io, a, b, BYTES) == XULU_SAVE_COMMIT_FAILED);
    assert(f.pending && f.save[0] == 0xaa && f.publications == 0);
    f.publish_fails = false;
    f.failed_reads = 1;
    f.erased_reads = 2;
    assert(xulu_save_finish(&io, a, b, BYTES) == XULU_SAVE_OK);
    assert(!f.pending && f.publications == 1 && f.save[0] == 0x12);

    f.journal_fails = true;
    assert(xulu_save_begin(&io, a, b, BYTES) == XULU_SAVE_COMMIT_FAILED && !f.pending);
    assert(f.uploads == 3); // The already-matching SRAM was not written again.
    f.journal_fails = false;
    f.sram[0] ^= 1;
    f.uploads = 0;
    f.flaky_uploads = 3;
    assert(xulu_save_begin(&io, a, b, BYTES) == XULU_SAVE_VERIFY_FAILED && !f.pending);
    assert(xulu_save_finish(&io, a, a + 1, BYTES) == XULU_SAVE_INVALID);

    f.pending = true;
    f.erased_reads = 2 * XULU_SAVE_VERIFY_TRIES;
    const unsigned reads = f.reads;
    assert(xulu_save_finish(&io, a, b, BYTES) == XULU_SAVE_OK);
    assert(f.reads - reads == 2 * XULU_SAVE_VERIFY_TRIES && !f.pending);
    f.pending = true;
    f.erased_reads = 2 * XULU_SAVE_VERIFY_TRIES - 1;
    f.blank_after = f.reads + 1;
    const unsigned published = f.publications;
    assert(xulu_save_finish(&io, a, b, BYTES) == XULU_SAVE_VERIFY_FAILED);
    assert(f.pending && f.publications == published);
    puts("Native save session: restore/readback retries, pending save, atomic publish failures and recovery passed.");
}
