#include <nds.h>
#include <stdio.h>

enum { SAMPLE_OFFSET = 0x40000, WAIT = 1 << 22 };

int main(void)
{
    consoleDemoInit();
    puts("XuluMenu homebrew B7 probe");
    sysSetCardOwner(BUS_OWNER_ARM9);
    unsigned budget = WAIT;
    bool ok = true;
    while ((REG_ROMCTRL & CARD_BUSY) && --budget) {}
    if (!budget) ok = false;
    if (ok) {
        REG_AUXSPICNTH = CARD_SPICNTH_ENABLE | CARD_SPICNTH_IRQ;
        REG_CARD_COMMAND[0] = 0xb7;
        for (unsigned i = 0; i < 4; ++i)
            REG_CARD_COMMAND[i + 1] = SAMPLE_OFFSET >> (24 - i * 8);
        for (unsigned i = 5; i < 8; ++i) REG_CARD_COMMAND[i] = 0;
        REG_ROMCTRL = 0xb11802fe;
        for (unsigned i = 0; i < 128; ++i) {
            budget = WAIT;
            while (!(REG_ROMCTRL & CARD_DATA_READY) &&
                   (REG_ROMCTRL & CARD_BUSY) && --budget) {}
            if (!(REG_ROMCTRL & CARD_DATA_READY)) {
                ok = false;
                break;
            }
            if (REG_CARD_DATA_RD != (0x58374c55u ^ (i * 0x1020305u))) ok = false;
        }
    }
    puts(ok ? "PASS: B7 matched this file." : "FAIL: B7 did not match.");
    puts("Read-only probe. Power off.");
    for (;;) swiWaitForVBlank();
}
