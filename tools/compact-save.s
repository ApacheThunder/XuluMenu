@ VDEE Thumb dispatcher. r4 points to the SDK descriptor pointer.
@ Reuse the stock Thumb entry points in the first 500 bytes.
.syntax unified
.cpu arm7tdmi
.thumb
.org 0x30
read:
.org 0x3a
write:
.org 0x4e
erase:
.org 0x1f4
block:
    movs r2,#16
    b aligned
sector:
    movs r2,#20
aligned:
    movs r3,r0
    orrs r3,r1
    lsls r3,r2
    bne invalid
    b erase
invalid:
    ldr r3,[r4]
    movs r0,#2
    str r0,[r3]
    bx lr
.org 0x210
checked_write:
    push {r3-r7,lr}
    movs r5,r0
    movs r6,r1
    movs r7,r2
    movs r3,#3
retry:
    str r3,[sp]
    ldr r3,[r4]
    movs r0,#0
    str r0,[r3]
    movs r0,r5
    movs r1,r6
    movs r2,r7
    bl write
    movs r0,r5
    movs r1,r6
    movs r2,r7
    bl verify
    ldr r3,[r4]
    ldr r0,[r3]
    cmp r0,#0
    beq done
    ldr r3,[sp]
    subs r3,#1
    bne retry
done:
    pop {r3-r7,pc}
.org 0x248
verify:
    push {r3-r7,lr}
    movs r5,r0
    movs r6,r1
    movs r7,r2
next:
    cmp r7,#0
    beq done
    movs r2,#20
    cmp r7,r2
    bhi chunk
    movs r2,r7
chunk:
    str r2,[sp]
    movs r0,r5
    adr r1,buffer
    bl read
    ldr r2,[sp]
    adds r5,r2
    subs r7,r2
    adr r0,buffer
compare:
    ldrb r1,[r0]
    ldrb r3,[r6]
    cmp r1,r3
    bne mismatch
    adds r0,#1
    adds r6,#1
    subs r2,#1
    bne compare
    b next
mismatch:
    ldr r3,[r4]
    movs r0,#1
    str r0,[r3]
    b done
.org 0x28c
buffer:
