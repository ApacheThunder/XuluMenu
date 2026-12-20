@ Host replay only. Enter in ARM state in place of the allocator prologue.
.syntax unified
.cpu arm7tdmi
.arm
    cmp r0,#1
    bne original
    ldr ip,=0x02fd3d00
    cmp r1,ip
    ldreq ip,=0x02ffc000
    cmpeq r2,ip
    cmpeq r3,#1
    ldrne pc,=0x022b1000
    mov ip,#0
    str ip,[r1]
    add r1,r1,#0x2300
original:
    push {r3-r7,lr}
    ldr pc,=0x037fde8c
.ltorg
.thumb
@ The fetch thunk saved r0-r4 and lr. Check all pointer literals first.
fix:
    ldr r0,=0x02fd4000
    ldr r1,=0x027fce00
    adr r2,offsets
check:
    ldrh r3,[r2]
    ldr r3,[r0,r3]
    subs r3,r3,r1
    ldrh r4,[r2,#2]
    cmp r3,r4
    bne invalid
    adds r2,#4
    adr r4,finish
    cmp r2,r4
    blo check
    adr r2,offsets
apply:
    ldrh r1,[r2]
    ldrh r3,[r2,#2]
    adds r3,r3,r0
    str r3,[r0,r1]
    adds r2,#4
    cmp r2,r4
    blo apply
    ldr r1,=0x02fd3d00
    ldr r0,=0x55aa9988
    str r0,[r1]
    ldr r2,=0x03806ecf
    bx r2
invalid:
    ldr r2,=0x022b1000
    bx r2
.ltorg
offsets:
