# Архитектурные особенности

У каждой архитектуры есть особенности, влияющие на анализ. Здесь —
конфигурация инструментов по архитектурам, варианты libc, sysroot'ы и
эмуляционная совместимость.

## ARM 32-bit (ARMv7)

### Идентификация

```bash
file binary
# ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV)

rabin2 -I binary | grep -E "arch|bits|endian"
# arch     arm
# bits     32
# endian   little
```

### Ключевые особенности

- **Thumb mode**: переключение между ARM (32-бит инструкции) и Thumb (16-бит)
- **Несколько ABI**: hard-float (armhf) vs soft-float (armel)
- **Calling convention**: r0–r3 аргументы, r0 возврат

### Конфигурация инструментов

**radare2:** `e asm.arch=arm; e asm.bits=32` (детект Thumb автоматический)

**QEMU:**
```bash
qemu-arm -L /usr/arm-linux-gnueabihf ./binary  # hard-float
qemu-arm -L /usr/arm-linux-gnueabi ./binary    # soft-float
```

**GDB:** `set architecture arm`; для Thumb-only: `set arm fallback-mode thumb`

**Ghidra:** `-processor ARM:LE:32:v7` или `ARM:LE:32:Cortex`

### Float ABI

```bash
readelf -A binary | grep "Tag_ABI_VFP_args"
# "VFP registers" = hard-float; отсутствует/"compatible" = soft-float
```

### Типичные проблемы

| Проблема | Причина | Решение |
|----------|---------|---------|
| Смешанный ARM/Thumb | переключения режимов | r2 обрабатывает сам |
| Не тот float ABI | чужой sysroot | `readelf -A` на VFP-теги |
| Segfault в QEMU | не тот sysroot | сверь путь интерпретатора |

## ARM 64-bit (AArch64)

### Идентификация

```bash
file binary
# ELF 64-bit LSB pie executable, ARM aarch64
```

### Ключевые особенности

- Нет Thumb: фиксированные 32-бит инструкции
- Регистры x0–x30; аргументы x0–x7, возврат x0
- Выравнивание стека 16 байт

### Конфигурация инструментов

**radare2:** `e asm.arch=arm; e asm.bits=64`
**QEMU:** `qemu-aarch64 -L /usr/aarch64-linux-gnu ./binary`
**GDB:** `set architecture aarch64`
**Ghidra:** `-processor AARCH64:LE:64:v8A`

### Типичные проблемы

| Проблема | Причина | Решение |
|----------|---------|---------|
| r2 показывает 32-bit | авто-детект не сработал | `e asm.bits=64` |
| QEMU «illegal instruction» | старое ядро/QEMU | обновить QEMU |

## x86-64

### Идентификация

```bash
file binary
# ELF 64-bit LSB pie executable, x86-64
```

### Ключевые особенности

- Переменная длина инструкций
- System V AMD64 ABI (Linux), Microsoft x64 (Windows) — различай
- RIP-relative адресация в PIE

### Конфигурация инструментов

**radare2:** `e asm.arch=x86; e asm.bits=64`
**QEMU:** `qemu-x86_64 -L /usr/x86_64-linux-gnu ./binary` (на x86_64-хосте обычно не нужен)
**GDB:** `set architecture i386:x86-64`
**Ghidra:** `-processor x86:LE:64:default`

### Типичные проблемы

| Проблема | Причина | Решение |
|----------|---------|---------|
| Резолв PLT/GOT | PIE + ASLR | `aaa` в r2 для полного резолва |
| Неверный calling convention | другой компилятор/ОС | проверить Linux vs Windows ABI |

## MIPS (32-bit)

### Идентификация

```bash
file binary
# ELF 32-bit LSB executable, MIPS, MIPS32 rel2
```

### Ключевые особенности

- **Delay slots**: инструкция после ветвления исполняется до перехода
- Два ABI: o32 (частый) и n32
- Аргументы $a0–$a3, возврат $v0–$v1

### Конфигурация инструментов

**radare2:** `e asm.arch=mips; e asm.bits=32`
**QEMU:** `qemu-mipsel -L /usr/mipsel-linux-gnu ./binary` (LE) / `qemu-mips` (BE)
**GDB:** `set architecture mips`
**Ghidra:** `-processor MIPS:LE:32:default` / `MIPS:BE:32:default`

### Типичные проблемы

| Проблема | Причина | Решение |
|----------|---------|---------|
| Пропущены branch targets | delay slots | r2 учитывает, но проверяй вручную |
| Не тот endianness | LE/BE путаница | внимательно смотри `file` |

## Варианты libc

### glibc

Десктоп/сервер Linux — самый частый.

```bash
readelf -p .interp binary
# /lib/ld-linux-armhf.so.3      (ARM hard-float)
# /lib/ld-linux.so.3            (ARM soft-float)
# /lib64/ld-linux-x86-64.so.2   (x86_64)
```

Sysroot'ы: `/usr/arm-linux-gnueabihf`, `/usr/arm-linux-gnueabi`, `/usr/aarch64-linux-gnu`.

### musl

Alpine и embedded.

```bash
readelf -p .interp binary
# /lib/ld-musl-arm.so.1        (ARM)
# /lib/ld-musl-aarch64.so.1    (ARM64)
# /lib/ld-musl-x86_64.so.1     (x86_64)
```

Sysroot — извлечь из Alpine/buildroot (стандартных Debian-пакетов нет):

```bash
docker run --rm -v /tmp:/out alpine:latest sh -c "cp -a /lib /out/musl-arm"
```

### uClibc-ng

Микро-встроенные системы. `readelf -p .interp` → `/lib/ld-uClibc.so.0`.
Sysroot — с устройства или через buildroot.

## Индикаторы кросс-компиляции

```bash
strings binary | grep -i "GCC:"
# GCC: (Ubuntu 11.4.0-1ubuntu1~22.04) 11.4.0
# GCC: (Buildroot 2023.02) 12.2.0
```

| Паттерн в строках | Вероятный источник |
|--------------------|--------------------|
| `Buildroot` | embedded buildroot |
| `OpenWrt` | прошивка роутера |
| `Yocto` | Yocto Project |
| `Android` | Android NDK |

## Матрица эмуляционной совместимости

| Архитектура | QEMU User | QEMU System | Примечания |
|--------------|-----------|-------------|------------|
| ARM 32 | ✅ хорошо | ✅ хорошо | самая совместимая |
| ARM 64 | ✅ хорошо | ✅ хорошо | нужен свежий QEMU |
| x86_64 | ✅ нативно | — | обычно нативно |
| MIPS 32 | ⚠️ местами | ✅ хорошо | FPU-эмуляция медленная |
| MIPS 64 | ⚠️ ограничено | ⚠️ ограничено | мало протестировано |

### Fallback, когда QEMU user-mode не работает

1. **Qiling Framework** — Python-эмуляция с лучшей поддержкой syscall
2. **Unicorn** — эмуляция только CPU для сниппетов
3. **QEMU full system** — загрузка образа всей ОС
4. **On-device** — запуск на реальном железе
