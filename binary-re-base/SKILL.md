---
name: binary-re-base
description: "Reverse engineering of ELF binaries, executables and firmware under Linux (ARM64, ARMv7, x86_64, MIPS, RISC-V) and Python bytecode (.pyc/marshal): triage (rabin2), static analysis (radare2, Ghidra headless), dynamic (QEMU, GDB, Frida), report synthesis with verifiable evidences. Use whenever there is a binary without sources and a question about its behavior: \"reverse it\", \"disassemble\", \"decompile\", \"analyze ELF/.so/firmware\", \"what does this binary do\", \"where the key/license is checked\", \"what kind of file is this from a camera/router/IoT\". Triggers both on cross-architecture ELF and on obfuscated Python bytecode."
---

# Binary Reverse Engineering (Linux ELF)

Hypothesis-driven reverse engineering of ELF binaries: the agent drives the
analysis and the tools, the human provides context about the platform and the
suspected purpose. Methodology: facts from tools → hypotheses with confidence →
experiments to verify → synthesis with traceable evidences.

## Launch order (mandatory)

Before running `file`, `strings`, `rabin2` or `r2` on a binary:

1. Read this skill in full (you are already here).
2. Check the journal of previous analyses (see "Session journal") — whether
   this artifact has been analyzed before.
3. Clarify the context with the human: where the binary comes from
   (device/OS/hardware), what is suspected, what the constraints are
   (network isolated, etc.).
4. Start with the triage phase — do not jump straight into static/dynamic.

## Tool check (pre-flight)

Before starting the analysis, check availability:

```bash
rabin2 -v   # triage, required
r2 -v       # static analysis, required
qemu-arm --version        # cross-arch dynamic analysis, required for non-x86
gdb-multiarch --version   # cross-arch debugging
# decompilation (optional):
r2 -qc 'pdg?' - 2>/dev/null | grep -q Usage && echo "r2ghidra OK" || echo "r2ghidra missing"
```

A tool is missing (or its version is below the minimum) → follow the
installation protocol in `references/tool-setup.md`: check the freshness of
the system repository (`apt-cache policy`/`madison`, without sudo) and the
latest upstream release, then offer the user a choice — a local installation
into `<project>/.tools/` (without sudo, a build with a prefix or a vendor
release) or a system-wide installation with a ready-made command. Never run
`sudo` yourself — only compose the command for the user to run.
No r2/Ghidra at all → work via the binutils/LLVM fallback (readelf, objdump,
strings, nm) — remember the limitations: no xrefs, no decompilation, worse
for stripped binaries.

If dynamic tools are unavailable — work with static analysis only and
explicitly lower the confidence in the final report.

## Standard analysis flow

```
1. Triage           → references/triage.md
   └─ architecture, ABI, libc, dependencies, capabilities
2. Static analysis  → references/static-analysis.md
   └─ functions, strings, xrefs, decompilation (r2 + Ghidra)
3. Dynamic analysis → references/dynamic-analysis.md   (if safe; HITL gate!)
   └─ syscalls, network, file access (QEMU/GDB/Frida)
4. Synthesis        → references/synthesis.md
   └─ structured report with evidence and confidence levels
```

Read the reference files as you enter each phase, not all at once.
Specialized reference guides:

| File | When to read |
|------|--------------|
| `references/r2-commands.md` | when working in radare2 — the full command reference |
| `references/ghidra-headless.md` | when decompiling via Ghidra headless + Java export scripts |
| `references/arch-adapters.md` | architecture specifics (Thumb, delay slots, ABI), libc variants, sysroots |
| `references/python-bytecode-re.md` | if the target is .pyc/marshal/obfuscated Python |

## Agent loop

```
0. I/O SANITY  → compare the known inputs/outputs (if any)
1. OBSERVE     → collect facts with tools
2. HYPOTHESIZE → form theories from the facts
3. PLAN        → design experiments to verify them
4. EXECUTE     → run the tools (anything dangerous — through the HITL gate)
5. RECORD      → write the observations down in the journal
6. UPDATE      → confirm/refute the hypotheses
7. LOOP        → until the understanding is sufficient
```

### Step 0: first compare the known I/O (critical)

If the expected inputs/outputs are known (e.g., "the binary corrupts the file
starting at byte N") — compare them BEFORE dissecting the code. This often
reveals the problem category without disassembly:

```bash
# cross-arch via QEMU (after human approval!):
qemu-arm -L /usr/arm-linux-gnueabihf -- ./binary input.txt > actual_output.txt
diff expected_output.txt actual_output.txt
cmp -l expected_output.txt actual_output.txt | head -20
```

Record: `FACT: Output differs at byte {N}, expected "{X}" got "{Y}" (source: diff/cmp)`.

## Knowledge model

During the analysis, maintain structured knowledge:

- **FACT** — a verified observation with its source tool indicated
- **HYPOTHESIS** — a theory with confidence 0.0–1.0 and links to facts
- **QUESTION** — open unknowns that block progress
- **DECISION** — a human-approved choice with a rationale

A hypothesis without facts is speculation; in the report speculation is never
passed off as fact.

## Session journal (persistence across sessions)

Knowledge is persisted in `~/.binary-re/sessions/<sha256-first12>.md` files.
The record format is uniform so the journals are greppable:

```
[BINARY-RE:{phase}] {artifact_name} (sha256: {hash})
FACT: {observation} (source: {tool})
HYPOTHESIS: {theory} (confidence: {0.0-1.0})
QUESTION: {unknown}
DECISION: {choice} (rationale: {why})
```

### Starting a new analysis

```bash
mkdir -p ~/.binary-re/sessions
H=$(sha256sum ./binary | cut -c1-12)
grep -rl "sha256: ${H}" ~/.binary-re/sessions/ 2>/dev/null
```

- A previous analysis was found → show the date and ask: continue or start
  over.
- Not found → create `~/.binary-re/sessions/${H}.md`, write the header
  (artifact, full sha256, date) and start with triage.

### Resuming an interrupted analysis

By artifact name: `grep -rli "thermostat" ~/.binary-re/sessions/`.
Read the file, summarize ("in the previous session we established ARM32/musl,
found the network functions, were about to go dynamic") and continue from the
last phase.

### Searching past analyses

```bash
grep -rn "\[BINARY-RE" ~/.binary-re/sessions/ | grep -i "ARM"        # all ARM analyses
grep -rn "HYPOTHESIS:" ~/.binary-re/sessions/ | grep -i "hardcoded"  # where findings were made
```

After each phase, append records to the session file (the templates are at
the end of each phase reference file).

## Human-in-the-loop gates

**Always ask the human before:**

1. **Running the target binary** — even under QEMU: confirm the sandbox is
   sufficient. The default is QEMU + `timeout` + no network.
2. **Network operations during dynamic analysis** — to rule out phone-home.
3. **Conflicting evidences** — findings that contradict each other.
4. **Privileged operations** — device access, root.
5. **Changing direction** — major pivots of the analysis.

## Quick reference

### Minimal command set

```bash
rabin2 -I binary              # metadata
rabin2 -l binary              # dependencies
rabin2 -zz binary             # strings
r2 -q -c 'aa; aflj' binary    # functions (JSON)
r2 -q -c 'izj' binary         # strings (JSON)
qemu-arm -L /usr/arm-linux-gnueabihf -strace ./binary   # ARM32 dynamic run
```

### r2: prefer JSON output

`aflj`, `izj`, `iij`, `axtj`, `pdfj` — the `j` suffix gives deterministic
parsing, jq filtering and fewer hallucinations than text output.

### Architecture identification

| Indicator | Architecture | QEMU | Ghidra |
|-----------|-------------|------|-------|
| `e_machine=EM_386 (3)` | x86 32-bit | `qemu-i386` | `x86:LE:32:default` |
| `e_machine=EM_ARM (40)` | ARM 32-bit | `qemu-arm` | `ARM:LE:32:v7` |
| `e_machine=EM_AARCH64 (183)` | ARM 64-bit | `qemu-aarch64` | `AARCH64:LE:64:v8A` |
| `e_machine=EM_X86_64 (62)` | x86-64 | native | `x86:LE:64:default` |
| `e_machine=EM_MIPS (8)` | MIPS 32 | `qemu-mipsel` / `qemu-mips` | `MIPS:LE:32:default` / `MIPS:BE:32:default` |
| `e_machine=EM_RISCV (243)` | RISC-V | `qemu-riscv64` / `qemu-riscv32` | `RISCV:LE:64:RV64I` / `RISCV:LE:32:RV32I` |

### Libc identification

| Interpreter | Libc |
|---------------|------|
| `ld-linux-armhf.so.3` | glibc (ARM hard-float) |
| `ld-musl-arm.so.1` | musl |
| `ld-uClibc.so.0` | uClibc |

## Error recovery

| Situation | Action |
|----------|----------|
| Tool not found | installation protocol in `references/tool-setup.md` (repo → upstream → .tools/ or system-wide) |
| Wrong architecture | redo triage, recheck with `file` |
| QEMU fails | Qiling/Unicorn/on-device (`references/dynamic-analysis.md`) |
| Analysis timeout | reduce the scope: `aa` instead of `aaa`, targeted `af @addr` |
| Conflicting evidences | ask the human, document both interpretations |

---

Adaptation for ZCode of the [binary-re](https://github.com/2389-research/binary-re)
skill by 2389-research (MIT); the original's license notice is reproduced in
`LICENSE` next to this file. The original is a Claude Code plugin with 6
skills; here they are merged into a single skill with references. The
original's episodic memory (the episodic-memory plugin) is replaced with the
file journal `~/.binary-re/sessions/`.
