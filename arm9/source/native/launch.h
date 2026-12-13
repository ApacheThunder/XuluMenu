#ifndef XULU_NATIVE_LAUNCH_H
#define XULU_NATIVE_LAUNCH_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif
bool xulu_stock_browser_init(void);
bool xulu_finish_pending_native_save(void);
bool xulu_prepare_retail_save(const char *path, unsigned save_type);
bool xulu_select_twl_rom_map(const char *path, uint32_t bytes, unsigned save_type,
                             bool enhanced, uint32_t *selected);
void xulu_launch_homebrew(const char *path, int argc, const char **argv);
void xulu_launch_native_game(const char *path);
#ifdef __cplusplus
}
#endif

#endif
