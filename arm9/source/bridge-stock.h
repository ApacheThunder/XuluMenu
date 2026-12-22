#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <zlib.h>

// Modify only the unpacked, known uDisk 1.45 RAM copy. ARM9 begins at
// file offset 0x200. Offsets below are relative to that CPU image.
static inline uint32_t bridge_jump(unsigned from,unsigned to) {
    return 0xea000000u | (((to-from-8u)>>2)&0xffffffu);
}

static inline bool bridge_stock_prepare(uint8_t *image,unsigned size,int mode) {
    if ((mode!=0 && mode!=3 && mode!=4) || size!=595984 ||
        crc32(0,image,size)!=0xdb50bedbu) return false;
    uint32_t *arm=(uint32_t *)(image+0x200);
    // Neither adapter path should dispatch a legacy format key chord.
    // Explicit menu requests also skip the USB/launch chooser.
    arm[0x1cfc/4]=bridge_jump(0x1cfc,mode?0x1f18:0x1f0c);
    arm[0x22ec/4]=bridge_jump(0x22ec,mode?0x2500:0x24f4);
    // Preserve the stock initialization and status check. Only an
    // explicit format-menu request forces the menu on a healthy volume.
    if (mode==3) {
        arm[0x153c/4]=0xe1a00000; // nop
        arm[0x1548/4]=0xe59f7380; // load the status pointer unconditionally
        arm[0x154c/4]=0xe1a00000;
    }
    // Reuse the now unreachable shortcut dispatcher. Wait until A,
    // Up and Down are all released before displaying Cancel at index 0.
    arm[0x1610/4]=bridge_jump(0x1610,0x23cc);
    arm[0x23cc/4]=0xe1d433b0; // ldrh r3,[r4,#0x30] (active low)
    arm[0x23d0/4]=0xe20330c1; // and r3,r3,#0xc1
    arm[0x23d4/4]=0xe35300c1; // cmp r3,#0xc1
    arm[0x23d8/4]=0x1afffffb; // bne 0x23cc
    arm[0x23dc/4]=0xe3a05000; // mov r5,#0
    arm[0x23e0/4]=bridge_jump(0x23e0,0x1618);
    return true;
}
