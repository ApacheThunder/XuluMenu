#ifndef XULU_NATIVE_LAUNCH_H
#define XULU_NATIVE_LAUNCH_H

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif
bool xulu_stock_browser_init(void);
void xulu_launch_homebrew(const char *path, int argc, const char **argv);
void xulu_launch_native_game(const char *path);
#ifdef __cplusplus
}
#endif

#endif
