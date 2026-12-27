@ Native VDEE services for the Thumb dispatcher. No game bytes.
.syntax unified
.cpu arm7tdmi
.thumb
.equ worker,0x02fd4000
@ The six calls that used the old address encoder are now redirected.
@ This leaves 104 bytes before the SDK status initializer.
fetch:
    ldr r0,=worker
    ldr r1,=0x811c9dc5
    ldr r2,=0x01000193
    ldr r3,=worker+8192
hash:
    ldrb r4,[r0]
    eors r1,r4
    muls r1,r2
    adds r0,#1
    cmp r0,r3
    blo hash
    ldr r2,expected
    cmp r1,r2
    bne halt
    @ Only use the offset list after validating the entire 8 KiB.
    subs r0,#32
    ldr r1,=worker
    ldr r4,=worker-0x027fce00
relocate:
    ldrh r2,[r0]
    cmp r2,#0
    beq ready
    ldr r3,[r1,r2]
    adds r3,r4
    str r3,[r1,r2]
    adds r0,#2
    b relocate
ready:
    str r2,[r1,#24]
    movs r2,#2
    str r2,[r1,#28]
    ldr r1,=worker-0x300
    ldr r0,=0x55aa9988
    str r0,[r1]
    ldr r2,=0x03803dd7
    bx r2
halt:
    b halt
.ltorg
.org 100
expected: .word 0

@ The compact SDK calls only Thumb entries at shim +0x30 and up.
@ Replace the arena-1 call after clearing, leaving arena 0 unchanged.
.org 104
reserve:
    push {r3-r7,lr}
    ldr r4,flag
    cmp r1,r4
stop:
    bhi stop
    movs r5,#0
    str r5,[r4]
    ldr r1,=0x02fd7000
    ldr r7,=0x037fd537
    ldr r4,installer
    cmp r4,#0
    beq resume
    ldr r5,vram
    ldrb r5,[r5]
    lsls r5,#30
    bpl resume
    ldr r5,[r4,#4]
    cmp r4,r5
    bne resume
    bx r4
resume:
    bx r7
.ltorg
.org 104+0x44
installer: .word 0
vram: .word 0x04000240
.org 104+0xa8
flag: .word worker-0x300
