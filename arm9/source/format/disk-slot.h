#pragma once
// Installed NTR firmware has no DSi hot-swap monitor. Check ARM9 owns Slot-1.
static inline bool nrio_slot1_allowed(void) {
    return !isDSiMode() && !(REG_EXMEMCNT & ARM7_OWNS_CARD);
}
