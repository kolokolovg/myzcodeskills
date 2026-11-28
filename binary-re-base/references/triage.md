# Фаза 1: Триаж

Быстрый фингерпринтинг бинарника: секунды, а не минуты. Цель — установить
базовые факты до дорогого анализа. Фаза отвечает на вопрос «ЧТО это», а не «КАК это работает».

Принцип: **собирай факты быстро, анализ — потом.**

## Последовательность триажа

### Шаг 1: идентификация файла

```bash
file binary

# Ожидаемые паттерны:
# ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-armhf.so.3
# ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1
```

Извлеки: архитектуру, разрядность (32/64), endianness (LSB/MSB), тип линковки
(static/dynamic), путь интерпретатора (индикатор libc).

### Шаг 2: структурированные метаданные (rabin2)

```bash
rabin2 -q -j -I binary | jq .

# Ключевые поля:
# .arch     - "arm", "x86", "mips"
# .bits     - 32 or 64
# .endian   - "little" or "big"
# .os       - "linux", "none"
# .machine  - "ARM", "AARCH64"
# .stripped - true/false
# .static   - true/false
```

### Шаг 3: определение ABI

```bash
readelf -p .interp binary 2>/dev/null
rabin2 -I binary | grep interp

# ARM-специфика: float ABI
readelf -A binary | grep "Tag_ABI_VFP_args"
# hard-float: "VFP registers"; soft-float: отсутствует или "compatible"
```

**Интерпретатор → libc:**

| Интерпретатор | Libc | Примечание |
|---------------|------|------------|
| `/lib/ld-linux-armhf.so.3` | glibc | ARM hard-float |
| `/lib/ld-linux.so.3` | glibc | ARM soft-float |
| `/lib/ld-musl-arm.so.1` | musl | ARM 32-bit |
| `/lib/ld-musl-aarch64.so.1` | musl | ARM 64-bit |
| `/lib/ld-uClibc.so.0` | uClibc | Embedded |
| `/lib64/ld-linux-x86-64.so.2` | glibc | x86_64 |

### Шаг 4: зависимости

```bash
rabin2 -q -j -l binary | jq '.libs[]'

# Частые паттерны:
# libcurl.so.* → HTTP-клиент
# libssl.so.*  → TLS/криптография
# libpthread.so.* → многопоточность
# libz.so.*    → сжатие
# libsqlite3.so.* → локальная БД
```

### Шаг 5: точки входа и экспорты

```bash
rabin2 -q -j -e binary | jq .                      # точки входа
rabin2 -q -j -E binary | jq '.exports[] | {name, vaddr}'   # экспорты (для .so)
```

### Шаг 6: быстрый скан строк

```bash
rabin2 -q -j -zz binary | jq '.strings | length'   # сначала количество

rabin2 -q -j -zz binary | jq '
  .strings[] |
  select(.length > 8) |
  select(.string | test("http|ftp|/etc|/var|error|fail|pass|key|token"; "i"))
'
```

### Шаг 7: анализ импортов

```bash
rabin2 -q -j -i binary | jq '.imports[] | {name, lib}'

rabin2 -q -j -i binary | jq '
  .imports | group_by(.lib) |
  map({lib: .[0].lib, functions: [.[].name]})
'
```

## Если артефакт — не ELF, а прошивка/контейнер

Когда `file` показал `data`, `Squashfs`, `cpio`, `UBI` или прошивку целиком —
сначала извлеки содержимое, затем триажь каждый внутренний ELF отдельно.

```bash
# Предпочтительно: unblob (детерминированный, хедлесс)
unblob -e extracted/ firmware.bin

# Классика (v2, есть в репозиториях)
binwalk -e firmware.bin

# Энтропия: найти упакованные/зашифрованные регионы
binwalk -E firmware.bin
```

- Извлечённое дерево: `find extracted/ -type f -exec file {} \; | grep -E 'ELF|compressed|certificate'`
- Каждый ELF → своя запись триажа (шаги 1–7); группу из одного образа
  связывай в журнале сессии общим префиксом.
- Модифицированный squashfs (типично для роутеров) не распакуется штатным
  unsquashfs — нужен `sasquatch` (установка — `tool-setup.md` → «Хедлесс-расширения»).
- Full-system эмуляция извлечённого образа — `dynamic-analysis.md`, Вариант F.

## Маппинг импортов на capabilities

| Паттерн импортов | Capability |
|------------------|-----------|
| `socket`, `connect`, `send` | Network client |
| `bind`, `listen`, `accept` | Network server |
| `open`, `read`, `write` | File I/O |
| `fork`, `exec*`, `system` | Process spawning |
| `pthread_*` | Multi-threading |
| `SSL_*`, `EVP_*` | Cryptography |
| `dlopen`, `dlsym` | Dynamic loading |
| `mmap`, `mprotect` | Memory manipulation |

## Формат выхода триажа

```json
{
  "artifact": {
    "path": "/path/to/binary",
    "sha256": "abc123...",
    "size_bytes": 245760
  },
  "identification": {
    "arch": "arm", "bits": 32, "endian": "little",
    "os": "linux", "stripped": true, "static": false
  },
  "abi": {
    "interpreter": "/lib/ld-musl-arm.so.1",
    "libc": "musl",
    "float_abi": "hard"
  },
  "dependencies": ["libcurl.so.4", "libssl.so.1.1", "libz.so.1"],
  "capabilities_inferred": ["network_client", "tls_encryption", "compression"],
  "strings_of_interest": [
    {"value": "https://api.vendor.com/telemetry", "type": "url"},
    {"value": "/etc/config.json", "type": "path"}
  ],
  "complexity_estimate": {
    "functions": "unknown (stripped)", "strings": 847, "imports": 156
  }
}
```

## Запись в журнал сессии

После триажа допиши в файл сессии (`~/.binary-re/sessions/<hash>.md`):

```
[BINARY-RE:triage] {filename} (sha256: {hash})

Identification:
  Architecture: {arch} {bits}-bit {endian}
  Libc: {glibc|musl|uclibc} ({interpreter_path})
  Stripped: {yes|no}
  Size: {bytes}

FACT: Links against {library} (source: rabin2 -l)
FACT: Contains {N} strings of interest (source: rabin2 -zz)
FACT: Imports {function} from {library} (source: rabin2 -i)

Capabilities inferred:
  - {capability_1} (evidence: {import/string})

HYPOTHESIS: {what binary likely does} (confidence: {0.0-1.0})
QUESTION: {open unknown that needs investigation}

Next phase: {static-analysis|dynamic-analysis}
Sysroot needed: {path or "extract from device"}
```

### Пример записи

```
[BINARY-RE:triage] thermostat_daemon (sha256: a1b2c3d4...)

Identification:
  Architecture: ARM 32-bit LE
  Libc: musl (/lib/ld-musl-arm.so.1)
  Stripped: yes
  Size: 153,600 bytes

FACT: Links against libcurl.so.4 (source: rabin2 -l)
FACT: Links against libssl.so.1.1 (source: rabin2 -l)
FACT: Contains string "api.thermco.com" (source: rabin2 -zz)
FACT: Imports curl_easy_perform (source: rabin2 -i)

Capabilities inferred:
  - HTTP client (evidence: libcurl import)
  - TLS encryption (evidence: libssl import)

HYPOTHESIS: Telemetry client that reports to api.thermco.com (confidence: 0.6)
QUESTION: What data does it collect and transmit?

Next phase: static-analysis
Sysroot needed: musl ARM (extract from device or Alpine)
```

## Точки принятия решений

После триажа определи:

1. **Sysroot** — по arch + libc (см. `arch-adapters.md`)
2. **Инструменты статики** — r2, r2 + r2ghidra, или Ghidra headless
3. **Выполнимость динамики** — QEMU-жизнеспособность для этой архитектуры
4. **Начальные гипотезы** — что бинарник, вероятно, делает

## Следующая фаза

→ `static-analysis.md` для перечисления функций
→ или `dynamic-analysis.md`, если приоритет — наблюдение поведения
