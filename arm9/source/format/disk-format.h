#pragma once
#include "format-native.h"

struct disk_plan {
    uint32_t id, sectors, pages, first_page;
    uint32_t route[2];
};
typedef void (*disk_progress)(void *, enum udisk_native_format_stage, uint32_t, uint32_t);

bool disk_plan_read(struct disk_plan *plan);
bool disk_run(const struct disk_plan *expected, bool full,unsigned kib,
              disk_progress progress_callback, struct udisk_native_format_report *result);
