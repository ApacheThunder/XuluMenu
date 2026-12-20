#pragma once
#include <cassert>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <deque>
#define iprintf printf
enum { KEY_UP=1,KEY_DOWN=2,KEY_LEFT=4,KEY_RIGHT=8,KEY_A=16,KEY_B=32,KEY_START=64,
       KEY_SELECT=128,KEY_Y=256,KEY_TOUCH=512,KEY_X=1024,KEY_R=2048 };
enum { LZ77, LZ77Vram, MODE_4_2D, VRAM_A_MAIN_BG, VRAM_B_MAIN_SPRITE,
       VRAM_C_LCD, VRAM_D_LCD, BgType_Bmp16, BgSize_B16_256x256, FIFO_USER_02 };
struct touchPosition { int px,py; };
static uint16_t BG_GFX_SUB[65536], upperMock[49152];
static std::deque<int> events;
static int key;
static bool inputOn;
static int level;
inline void scanKeys() { assert(!events.empty()); key=events.front(); events.pop_front(); }
inline int keysDownRepeat() { return key; }
inline int keysDown() { return key; }
inline int keysHeld() { return key; }
inline void touchRead(touchPosition *p) { p->py=key>>12; }
inline void swiWaitForVBlank(){}
inline void videoSetMode(int){}
inline void vramSetPrimaryBanks(int,int,int,int){}
inline int bgInit(int,int,int,int,int){return 0;}
inline void bgUpdate(){}
inline uint16_t *bgGetGfxPtr(int){ return upperMock; }
inline void DC_FlushRange(const void *,unsigned){}
inline void dmaCopyWords(int,const void *p,void *q,unsigned n){ memcpy(q,p,n); }
inline void decompress(const unsigned *,uint16_t *p,int){ memset(p,0,98304); }
static unsigned mockBattery=139;
inline unsigned getBatteryLevel() {return mockBattery;}
void fifoSendValue32(int,int enabled);
static bool dsiHost;
inline bool isDSiMode(){return dsiHost;}
