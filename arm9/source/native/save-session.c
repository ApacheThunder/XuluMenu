#include "save-session.h"

#include <string.h>

static bool check_buffers(const struct xulu_save_io *io, const uint8_t *a,
                          const uint8_t *b, size_t bytes)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    uintptr_t distance = x < y ? y - x : x - y;
    return io && io->pending && a && b && distance >= bytes &&
           bytes && bytes <= XULU_SAVE_MAX;
}

enum xulu_save_result xulu_save_begin(const struct xulu_save_io *io,
    uint8_t *saved, uint8_t *verify, size_t bytes)
{
    if (!check_buffers(io, saved, verify, bytes) || !io->read_save ||
        !io->write_sram || !io->read_sram || !io->mark_pending)
        return XULU_SAVE_INVALID;

    bool pending;
    if (!io->pending(io->context, &pending)) return XULU_SAVE_READ_FAILED;
    // Do not overwrite SRAM if it still owns an earlier game's save.
    if (pending) return XULU_SAVE_PENDING;
    if (!io->read_save(io->context, saved, bytes)) return XULU_SAVE_READ_FAILED;

    // After writeback, or when retrying the same title, SRAM may already
    // contain the exact save we need. Only program it if it differs.
    if (io->read_sram(io->context, verify, bytes) && !memcmp(verify, saved, bytes))
        return io->mark_pending(io->context) ? XULU_SAVE_OK : XULU_SAVE_COMMIT_FAILED;

    enum xulu_save_result last = XULU_SAVE_UPLOAD_FAILED;
    for (unsigned i = 0; i < XULU_SAVE_VERIFY_TRIES; ++i) {
        // Retry mismatched stripes using the ordinary SRAM write protocol.
        // An incomplete I/O transaction invalidates the previous snapshot.
        bool sent = last == XULU_SAVE_VERIFY_FAILED && io->retry_changed
            ? io->retry_changed(io->context, saved, verify, bytes)
            : io->write_sram(io->context, saved, bytes);
        if (!sent) {
            last = XULU_SAVE_UPLOAD_FAILED;
            continue;
        }
        if (!io->read_sram(io->context, verify, bytes)) {
            last = XULU_SAVE_READBACK_FAILED;
            continue;
        }
        if (memcmp(verify, saved, bytes)) {
            last = XULU_SAVE_VERIFY_FAILED;
            continue;
        }
        return io->mark_pending(io->context) ? XULU_SAVE_OK : XULU_SAVE_COMMIT_FAILED;
    }
    return last;
}

enum xulu_save_result xulu_save_finish(const struct xulu_save_io *io,
    uint8_t *first, uint8_t *second, size_t bytes)
{
    if (!check_buffers(io, first, second, bytes) || !io->read_sram ||
        !io->publish_save || !io->clear_pending) return XULU_SAVE_INVALID;

    bool pending;
    if (!io->pending(io->context, &pending)) return XULU_SAVE_READ_FAILED;
    if (!pending) return XULU_SAVE_OK;
    if (!io->read_sram(io->context, first, bytes) ||
        !io->read_sram(io->context, second, bytes)) return XULU_SAVE_READ_FAILED;
    if (memcmp(first, second, bytes)) return XULU_SAVE_VERIFY_FAILED;
    // Keep the journal until the file was checked and replaced successfully.
    if (!io->publish_save(io->context, first, bytes) || !io->clear_pending(io->context))
        return XULU_SAVE_COMMIT_FAILED;
    return XULU_SAVE_OK;
}
