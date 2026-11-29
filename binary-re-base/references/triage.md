# Phase 1: Triage

Quick fingerprinting of the binary: seconds, not minutes. The goal is to
establish the basic facts before any expensive analysis. This phase answers
the question "WHAT is it", not "HOW does it work".

Principle: **collect facts fast, analyze later.**

## Triage sequence

### Step 1: file identification

```bash
file binary

# Expected patterns:
# ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-armhf.so.3
# ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1
```

Extract: architecture, bitness (32/64), endianness (LSB/MSB), link type
(static/dynamic), interpreter path (a libc indicator).

### Step 2: structured metadata (rabin2)

```bash
rabin2 -q -j -I binary | jq .

# Key fields:
# .arch     - "arm", "x86", "mips"
# .bits     - 32 or 64
# .endian   - "little" or "big"
# .os       - "linux", "none"
# .machine  - "ARM", "AARCH64"
# .stripped - true/false
# .static   - true/false
```

### Step 3: ABI identification

```bash
readelf -p .interp binary 2>/dev/null
rabin2 -I binary | grep interp

# ARM specifics: float ABI
readelf -A binary | grep "Tag_ABI_VFP_args"
# hard-float: "VFP registers"; soft-float: absent or "compatible"
```

**Interpreter → libc:**

| Interpreter | Libc | Note |
|---------------|------|------------|
| `/lib/ld-linux-armhf.so.3` | glibc | ARM hard-float |
| `/lib/ld-linux.so.3` | glibc | ARM soft-float |
| `/lib/ld-musl-arm.so.1` | musl | ARM 32-bit |
| `/lib/ld-musl-aarch64.so.1` | musl | ARM 64-bit |
| `/lib/ld-uClibc.so.0` | uClibc | Embedded |
| `/lib64/ld-linux-x86-64.so.2` | glibc | x86_64 |

### Step 4: dependencies

```bash
rabin2 -q -j -l binary | jq '.libs[]'

# Common patterns:
# libcurl.so.* → HTTP client
# libssl.so.*  → TLS/cryptography
# libpthread.so.* → multi-threading
# libz.so.*    → compression
# libsqlite3.so → local database
```

### Step 5: entry points and exports

```bash
rabin2 -q -j -e binary | jq .                      # entry points
rabin2 -q -j -E binary | jq '.exports[] | {name, vaddr}'   # exports (for .so)
```

### Step 6: quick string scan

```bash
rabin2 -q -j -zz binary | jq '.strings | length'   # count first

rabin2 -q -j -zz binary | jq '
  .strings[] |
  select(.length > 8) |
  select(.string | test("http|ftp|/etc|/var|error|fail|pass|key|token"; "i"))
'
```

### Step 7: import analysis

```bash
rabin2 -q -j -i binary | jq '.imports[] | {name, lib}'

rabin2 -q -j -i binary | jq '
  .imports | group_by(.lib) |
  map({lib: .[0].lib, functions: [.[].name]})
'
```

## When the artifact is not an ELF but a firmware image/container

When `file` reports `data`, `Squashfs`, `cpio`, `UBI` or a whole firmware
image — extract the contents first, then triage each inner ELF separately.

```bash
# Preferred: unblob (deterministic, headless)
unblob -e extracted/ firmware.bin

# Classic (v2, available in repositories)
binwalk -e firmware.bin

# Entropy: locate packed/encrypted regions
binwalk -E firmware.bin
```

- Extracted tree: `find extracted/ -type f -exec file {} \; | grep -E 'ELF|compressed|certificate'`
- Each ELF gets its own triage record (steps 1–7); link a group from the
  same image in the session journal with a common prefix.
- A modified squashfs (typical for routers) will not unpack with the stock
  unsquashfs — you need `sasquatch` (installation: `tool-setup.md` → "Headless
  extensions").
- Full-system emulation of the extracted image — `dynamic-analysis.md`,
  Option F.

## Mapping imports to capabilities

| Import pattern | Capability |
|------------------|-----------|
| `socket`, `connect`, `send` | Network client |
| `bind`, `listen`, `accept` | Network server |
| `open`, `read`, `write` | File I/O |
| `fork`, `exec*`, `system` | Process spawning |
| `pthread_*` | Multi-threading |
| `SSL_*`, `EVP_*` | Cryptography |
| `dlopen`, `dlsym` | Dynamic loading |
| `mmap`, `mprotect` | Memory manipulation |

## Triage output format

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

## Session journal entry

After triage, append to the session file
(`~/.binary-re/sessions/<hash>.md`):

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

### Example entry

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

## Decision points

After triage, determine:

1. **Sysroot** — by arch + libc (see `arch-adapters.md`)
2. **Static analysis tooling** — r2, r2 + r2ghidra, or Ghidra headless
3. **Dynamic feasibility** — whether QEMU is viable for this architecture
4. **Initial hypotheses** — what the binary probably does

## Next phase

→ `static-analysis.md` to enumerate functions
→ or `dynamic-analysis.md` if observing behavior is the priority
