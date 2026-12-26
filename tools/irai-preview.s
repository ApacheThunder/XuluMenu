@ Copied to ARM7 WRAM after the IRAI save routines. No game code or save data embedded.
.syntax unified
.cpu arm7tdmi
.ifdef HIGH_WORKER
.set worker,0x02fd8000
.set ar_end,0x02fda000
.else
.set worker,0x02fd4000
.set ar_end,0x02fd7000
.endif
.arm
reserve:
    cmp r0,#1
    bne original
    ldr ip,=(worker-0x300)
    cmp r1,ip
    @ Some SDK revisions end their static allocation one alignment unit
    @ earlier. Reserve the same known free range and skip any leading gap.
    movlo r1,ip
    ldrls ip,=0x02ffc000
    cmpls r2,ip
    cmpeq r3,#1
    bne halt
    mov ip,#0
    str ip,[r1]
    add r1,r1,#0x2300
original:
    push {r3-r7,lr}
    ldr pc,=0x037fde8c
halt:
    b halt
.ltorg
.thumb
@ The fetch routine has saved r0-r4 and lr. Check the complete mapped
@ worker against the freshly generated, bank-specific reference first.
fix:
    ldr r0,=worker
    ldr r1,=0x811c9dc5
    ldr r2,=0x01000193
    ldr r3,=(worker+0x2000)
hash:
    ldrb r4,[r0]
    eors r1,r4
    muls r1,r2
    adds r0,#1
    cmp r0,r3
    blo hash
    ldr r2,expected
    cmp r1,r2
    bne invalid
    ldr r0,=worker
    @ The entire source is checked above. Relocate only the 15 known
    @ pointer words. Each table entry is a byte offset within the worker.
    adr r2,offsets
    ldr r4,=worker-0x027fce00
apply:
    ldrh r1,[r2]
    cmp r1,#0
    beq relocated
    ldr r3,[r0,r1]
    adds r3,r3,r4
    str r3,[r0,r1]
    adds r2,#2
    b apply
relocated:
    ldr r1,active
    ldr r2,window
    str r1,[r0,#28]
    str r2,[r0,#24]
    ldr r1,=(worker-0x300)
    ldr r0,=0x55aa9988
    str r0,[r1]
    ldr r2,=0x03806ecf
    bx r2
invalid:
    b invalid
.ltorg
.balign 4
expected: .word 0
active: .word 0
window: .word 0
offsets:
    .hword 0xb24,0xf54,0x1410,0x1420,0x1698,0x169c,0x16a0,0x16a4
    .hword 0x1934,0x1938,0x193c,0x1940,0x1944,0x194c,0x1950,0
finish:
