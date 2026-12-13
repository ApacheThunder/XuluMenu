#ifndef XULU_TWL_LAUNCH_H
#define XULU_TWL_LAUNCH_H

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

bool xulu_mount_twl_cart(void);
void xulu_launch_twl(const char *path, bool enhanced);

#ifdef __cplusplus
}
#endif

#endif
