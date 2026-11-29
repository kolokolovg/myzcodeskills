# Architecture specifics

Every architecture has peculiarities that affect analysis. This file covers
per-architecture tool configuration, libc variants, sysroots and emulation
compatibility.

## ARM 32-bit (ARMv7)

### Identification

```bash
file binary
# ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV)

rabin2 -I binary | grep -E "arch|bits|endian"
# arch     arm
# bits     32
# endian   little
```

### Key specifics

- **Thumb mode**: switching between ARM (32-bit instructions) and Thumb (16-bit)
- **Several ABIs**: hard-float (armhf) vs soft-float (armel)
- **Calling convention**: r0–r3 arguments, r0 return value

### Tool configuration

**radare2:** `e asm.arch=arm; e asm.bits=32` (Thumb detection is automatic)

**QEMU:**
```bash
qemu-arm -L /usr/arm-linux-gnueabihf ./binary  # hard-float
qemu-arm -L /usr/arm-linux-gnueabi ./binary    # soft-float
```

**GDB:** `set architecture arm`; for Thumb-only: `set arm fallback-mode thumb`

**Ghidra:** `-processor ARM:LE:32:v7` or `ARM:LE:32:Cortex`

### Float ABI

```bash
readelf -A binary | grep "Tag_ABI_VFP_args"
# "VFP registers" = hard-float; absent/"compatible" = soft-float
```

### Typical problems

| Problem | Cause | Solution |
|----------|---------|---------|
| Mixed ARM/Thumb | mode switches | r2 handles it automatically |
| Wrong float ABI | foreign sysroot | `readelf -A` for the VFP tags |
| Segfault in QEMU | wrong sysroot | verify the interpreter path |

## ARM 64-bit (AArch64)

### Identification

```bash
file binary
# ELF 64-bit LSB pie executable, ARM aarch64
```

### Key specifics

- No Thumb: fixed 32-bit instructions
- Registers x0–x30; arguments x0–x7, return value x0
- 16-byte stack alignment

### Tool configuration

**radare2:** `e asm.arch=arm; e asm.bits=64`
**QEMU:** `qemu-aarch64 -L /usr/aarch64-linux-gnu ./binary`
**GDB:** `set architecture aarch64`
**Ghidra:** `-processor AARCH64:LE:64:v8A`

### Typical problems

| Problem | Cause | Solution |
|----------|---------|---------|
| r2 shows 32-bit | auto-detection failed | `e asm.bits=64` |
| QEMU "illegal instruction" | old kernel/QEMU | update QEMU |

## x86-64

### Identification

```bash
file binary
# ELF 64-bit LSB pie executable, x86-64
```

### Key specifics

- Variable-length instructions
- System V AMD64 ABI (Linux), Microsoft x64 (Windows) — tell them apart
- RIP-relative addressing in PIE

### Tool configuration

**radare2:** `e asm.arch=x86; e asm.bits=64`
**QEMU:** `qemu-x86_64 -L /usr/x86_64-linux-gnu ./binary` (usually not needed on an x86_64 host)
**GDB:** `set architecture i386:x86-64`
**Ghidra:** `-processor x86:LE:64:default`

### Typical problems

| Problem | Cause | Solution |
|----------|---------|---------|
| PLT/GOT resolution | PIE + ASLR | `aaa` in r2 for full resolution |
| Wrong calling convention | different compiler/OS | check the Linux vs Windows ABI |

## MIPS (32-bit)

### Identification

```bash
file binary
# ELF 32-bit LSB executable, MIPS, MIPS32 rel2
```

### Key specifics

- **Delay slots**: the instruction after a branch executes before the jump
- Two ABIs: o32 (common) and n32
- Arguments $a0–$a3, return values $v0–$v1

### Tool configuration

**radare2:** `e asm.arch=mips; e asm.bits=32`
**QEMU:** `qemu-mipsel -L /usr/mipsel-linux-gnu ./binary` (LE) / `qemu-mips` (BE)
**GDB:** `set architecture mips`
**Ghidra:** `-processor MIPS:LE:32:default` / `MIPS:BE:32:default`

### Typical problems

| Problem | Cause | Solution |
|----------|---------|---------|
| Missed branch targets | delay slots | r2 accounts for them, but verify manually |
| Wrong endianness | LE/BE confusion | read the `file` output carefully |

## Libc variants

### glibc

Desktop/server Linux — the most common one.

```bash
readelf -p .interp binary
# /lib/ld-linux-armhf.so.3      (ARM hard-float)
# /lib/ld-linux.so.3            (ARM soft-float)
# /lib64/ld-linux-x86-64.so.2   (x86_64)
```

Sysroots: `/usr/arm-linux-gnueabihf`, `/usr/arm-linux-gnueabi`, `/usr/aarch64-linux-gnu`.

### musl

Alpine and embedded.

```bash
readelf -p .interp binary
# /lib/ld-musl-arm.so.1        (ARM)
# /lib/ld-musl-aarch64.so.1    (ARM64)
# /lib/ld-musl-x86_64.so.1     (x86_64)
```

Sysroot — extract from Alpine/buildroot (there are no standard Debian
packages):

```bash
docker run --rm -v /tmp:/out alpine:latest sh -c "cp -a /lib /out/musl-arm"
```

### uClibc-ng

Deeply embedded systems. `readelf -p .interp` → `/lib/ld-uClibc.so.0`.
Sysroot — from the device or via buildroot.

## Cross-compilation indicators

```bash
strings binary | grep -i "GCC:"
# GCC: (Ubuntu 11.4.0-1ubuntu1~22.04) 11.4.0
# GCC: (Buildroot 2023.02) 12.2.0
```

| Pattern in strings | Likely origin |
|--------------------|--------------------|
| `Buildroot` | embedded buildroot |
| `OpenWrt` | router firmware |
| `Yocto` | Yocto Project |
| `Android` | Android NDK |

## Emulation compatibility matrix

| Architecture | QEMU User | QEMU System | Notes |
|--------------|-----------|-------------|------------|
| ARM 32 | ✅ good | ✅ good | the most compatible |
| ARM 64 | ✅ good | ✅ good | needs a recent QEMU |
| x86_64 | ✅ native | — | usually native |
| MIPS 32 | ⚠️ partial | ✅ good | slow FPU emulation |
| MIPS 64 | ⚠️ limited | ⚠️ limited | little tested |

### Fallback when QEMU user-mode does not work

1. **Qiling Framework** — Python emulation with better syscall support
2. **Unicorn** — CPU-only emulation for snippets
3. **QEMU full system** — booting a whole OS image
4. **On-device** — running on real hardware
