@ Emulator-only harness. Called with the four observed main heap arguments.
.syntax unified
.cpu arm7tdmi
.arm
reserve:
    cmp r0,#1
    bne reject
    cmp r3,#1
    bne reject
    ldr ip,=0x02fd3d00
    cmp r1,ip
    bne reject
    ldr ip,=0x02ffc000
    cmp r2,ip
    bne reject
    push {r4-r7}
    mov r4,#0
    str r4,[r1]
    add r5,r1,#32
    adr r6,fix
    adr r7,finish
copy:
    ldr r4,[r6],#4
    str r4,[r5],#4
    cmp r6,r7
    blo copy
    pop {r4-r7}
    ldr r1,=0x02fd6000
    ldr ip,=0x037fde88
    bx ip
reject:
    mov r0,#0
    bx lr
.ltorg

@ Called from the fetch thunk after the complete worker arrives.
@ Validate every expected pointer before changing any. Publish ready last.
fix:
    ldr r0,=0x02fd4000
    ldr r1,=0x027fce00
    adr r2,offsets
check:
    ldmia r2!,{r3,r4}
    ldr ip,[r0,r3]
    sub ip,ip,r1
    cmp ip,r4
    bne invalid
    adr ip,finish
    cmp r2,ip
    blo check
    adr r2,offsets
apply:
    ldmia r2!,{r3,r4}
    add r4,r4,r0
    str r4,[r0,r3]
    cmp r2,ip
    blo apply
    ldr r1,=0x02fd3d00
    ldr r0,=0x55aa9988
    str r0,[r1]
    ldr r2,=0x03806ecf
    bx r2
invalid:
    @ Host test traps this address. Never dispatch a rejected worker.
    ldr r2,=0x022b1000
    bx r2
.ltorg
offsets:
    @ Test fixture appends pairs of worker offsets and expected deltas.
