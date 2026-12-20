#pragma once
#include "../../../common/twl-native-boot.h"
#include "banked.h"
#include "save-transport.h"

// Only for an explicitly selected IRAI preview. No journal or bank restore.
bool irai_preview_storage(const char *path, const struct xulu_sram_bus *bus,
                          uint8_t *image, int *active);
bool irai_preview_prepare(const char *path, struct xulu_twl_staging *stage,
                          const struct xulu_twl_segment *arm);
#ifdef XULU_IRAI_WRITE
// A switch needs the newly staged worker and both physical halves restored.
enum { IRAI_RESTORE = -2 };
bool irai_restore_banks(const uint8_t *image);
bool irai_trial_begin(const char *cwd);
#endif
