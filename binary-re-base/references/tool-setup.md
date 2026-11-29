# Tool installation and setup

Ensure that reverse engineering tools are available and configured correctly
for cross-architecture analysis. Use when a command is not found, a tool is
missing, or a new environment is being set up.

## Installation protocol (when a tool is missing)

When the pre-flight check or an analysis phase runs into a missing tool (or
its version is below the minimum) — do not install it right away. Follow the
protocol: it chooses between the system repository and a vendor
release/self-build, and between two installation methods (locally in the
project — without sudo; system-wide — with a command that the user runs).

### Step 1. Determine the need

- which command the phase needs (`r2`, `qemu-arm`, `gdb-multiarch`, `analyzeHeadless`, …)
- the minimum version — from the "Recommended versions" table (at the end of the file)
- whether you can do without it: binutils fallback / static only / skipping the phase

### Step 2. System repository freshness (without sudo)

```bash
apt-cache policy <pkg>      # installed? candidate? from which repository
apt-cache madison <pkg>     # all versions in all the connected repositories
ls -lt /var/lib/apt/lists | head -3   # how fresh the lists are
```

`apt update` and any installation require sudo — **never run them yourself**.
If the lists are obviously stale (older than ~a week), include `sudo apt
update` as a separate line in the command for the user.

If the candidate is old or the package is missing — check other sources:

- backports and connected third-party repositories — already visible in `apt-cache madison`
- `snap info <name>` (radare2 is in snap)
- pip/pipx — for python tools (frida-tools, unicorn, angr, yara-python,
  as well as lief, pwntools, pexpect, flare-floss, ropgadget, pyinstxtractor-ng —
  see "Headless extensions")
- vendor repositories and upstream releases (step 3)

### Step 3. Version in the upstream sources

Assess the candidate's freshness against the latest stable release of the
sources. Open the releases page (WebFetch/internet search):

| Tool | Where to look for releases |
|------------|--------------------|
| radare2 | `github.com/radareorg/radare2/releases` |
| Ghidra | `github.com/NationalSecurityAgency/ghidra/releases` |
| Frida | `github.com/frida/frida/releases` |
| Unicorn | `github.com/unicorn-engine/unicorn/releases` |
| YARA | `github.com/VirusTotal/yara/releases` |
| jq | `github.com/jqlang/jq/releases` |
| unblob | `github.com/onekey-sec/unblob/releases` |
| FLOSS | `github.com/mandiant/flare-floss/releases` |
| LIEF | `github.com/lief-project/LIEF/releases` |
| QEMU | `download.qemu.org` |
| GDB | `ftp.gnu.org/gnu/gdb` |

The decision is made on three versions — the skill minimum / the repository
candidate / the upstream latest:

| Situation | Action |
|----------|----------|
| Candidate ≥ minimum and ~= upstream | install from the repository (option B) |
| Candidate ≥ minimum, but upstream is much newer | the repository is enough; build only if the user wants the new features |
| Candidate < minimum or the package is missing | vendor release or self-build (option A) |
| A feature of a fresh version is needed (e.g., a new QEMU for an arch) | self-build/vendor release |

### Step 4. Offer the user two installation options

The user chooses; do not start installing without their explicit choice.

**Option A — locally into the current project folder `<project>/.tools/`
(without sudo).** Does not touch the system, requires no privileges; PATH is
added for the session.

General build-with-prefix pattern:

```bash
cd <project> && mkdir -p .tools/src && cd .tools/src
git clone --depth 1 https://github.com/<org>/<repo>.git
cd <repo>
./configure --prefix "<project>/.tools"     # r2: sys/install.sh --prefix "<project>/.tools"
make -j"$(nproc)" && make install
```

After the installation, in the current session (keep PATH in mind until the
end of the session):

```bash
export PATH="<project>/.tools/bin:$PATH"
command -v r2    # visibility check
```

Add `.tools/` to the project's `.gitignore` if it is a git repository.

What is realistic to install locally:

| Tool | Local installation |
|------------|---------------------|
| Ghidra | ideal: the tarball from the releases → `.tools/ghidra/`; needs a JDK (17+ for Ghidra 10.x, 21 for 11.x) |
| radare2 | `sys/install.sh --prefix` or `configure --prefix`; r2ghidra then via `r2pm -ci r2ghidra` — installed into the home directory, no sudo needed |
| frida-tools / unicorn / angr / yara-python | local by nature: a venv in `.tools/venv` or `pip install --user` / `pipx` |
| jq | static binary from the releases → `.tools/bin/` |
| qemu-user | the build is heavy with a pile of dependencies — usually not worth it locally; prefer the system |
| gdb-multiarch | heavy build; prefer the system |

**Option B — system-wide: a ready-made command for the user.**
Never run `sudo` yourself and do not try to work around the restrictions —
compose the exact command, show it as a single block and wait until the user
runs it themselves:

```bash
sudo apt update    # only if the lists are stale (step 2)
sudo apt install -y radare2 qemu-user qemu-user-static gdb-multiarch binutils-multiarch jq \
  libc6-armhf-cross libc6-arm64-cross libc6-dev-armhf-cross libc6-dev-arm64-cross
```

Add to the command: what will be installed (a list with the purpose), how
long it will roughly take, what to re-check afterwards. The "Installation"
sections below are ready-made command blocks for this option per platform.

### Step 5. Verification after the installation

- re-run the pre-flight from SKILL.md (or the whole "Verification script" below)
- for option A make sure that `command -v` sees the binaries from
  `.tools/bin`, and pass PATH in the subsequent commands of the session

## Required tools

| Tool | Purpose | Priority |
|------------|-----------|-----------|
| radare2 | static analysis, disassembly | **required** |
| rabin2 | fast triage (included in r2) | **required** |
| qemu-user | cross-arch emulation | **required** |
| gdb-multiarch | cross-arch debugging | **required** |
| Ghidra | decompilation | recommended |
| GEF | GDB extensions | recommended |
| Frida | dynamic instrumentation | optional |
| Unicorn | snippet emulation | optional |
| Angr | symbolic execution | optional |
| tshark + INetSim | network capture and service emulation during dynamic analysis | optional |
| binwalk / unblob | extracting images and filesystems from firmware | optional |
| LIEF | parsing/patching ELF from Python (no text parsing) | optional |
| qemu-system | full-system firmware emulation, when user-mode is not enough | optional |

## Installation

### Ubuntu/Debian (primary option)

```bash
# Core
sudo apt update
sudo apt install -y \
  radare2 \
  qemu-user \
  qemu-user-static \
  gdb-multiarch \
  binutils-multiarch \
  jq                    # required for the JSON parsing in the skill's commands

# ARM sysroots for QEMU
sudo apt install -y \
  libc6-armhf-cross \
  libc6-arm64-cross \
  libc6-dev-armhf-cross \
  libc6-dev-arm64-cross

# Extras
sudo apt install -y file binutils elfutils patchelf

# Headless extensions (optional; see the "Headless extensions" section)
sudo apt install -y tshark tcpdump inetsim binwalk valgrind upx-ucl \
  bubblewrap diffoscope dwarves bpftrace qemu-system-arm qemu-system-misc \
  rr aflplusplus python3-pexpect
```

### Arch Linux

```bash
sudo pacman -S radare2 qemu-user gdb
yay -S arm-linux-gnueabihf-glibc  # from AUR
```

### Windows (WSL2)

`wsl --install -d Ubuntu` in PowerShell (admin), then the Ubuntu option inside
WSL. Tips: copy the binaries into `~` instead of working from `/mnt/c/...`;
restart WSL — `wsl --shutdown`.

### macOS (Homebrew)

```bash
brew install radare2 jq gdb
# Homebrew QEMU may lack qemu-user — check: qemu-arm --version
# If it is missing — use Docker for cross-arch runs
```

Docker for cross-arch on macOS:

```bash
brew install colima docker
colima start
docker run --rm --privileged --platform linux/arm64 \
  tonistiigi/binfmt --install arm

# Checks
docker run --rm --platform linux/arm/v7 arm32v7/debian:bullseye-slim uname -m   # armv7l
docker run --rm --platform linux/arm64 arm64v8/debian:bullseye-slim uname -m    # aarch64
docker run --rm --platform linux/i386 i386/debian:bullseye-slim uname -m        # i686
```

⚠️ On Colima, mount from `~/`, not from `/tmp/`.

## Setting up individual tools

### radare2 + r2ghidra

```bash
r2 -v && rabin2 -v

# Decompiler plugin
r2pm init && r2pm update
r2pm -ci r2ghidra

# Critical check
r2 -qc 'pdg?' - 2>/dev/null | grep -q Usage && echo "r2ghidra OK" || echo "r2ghidra MISSING"
```

Typical r2ghidra problems:

| Symptom | Cause | Fix |
|---------|---------|------|
| `pdg` unknown command | plugin not loaded | `r2pm -ci r2ghidra` |
| The plugin loads but crashes | version mismatch | update r2 and the plugin |
| Decompilation hangs | large function | `pdf` or Ghidra headless |

The `~/.radare2rc` config:

```
e scr.color=false
e anal.timeout=120
e anal.maxsize=67108864
e cfg.json.num=true
```

### Ghidra (headless)

```bash
# Download from https://ghidra-sre.org/, unpack into /opt/ghidra
/opt/ghidra/support/analyzeHeadless --help

# Into PATH
echo 'export PATH=$PATH:/opt/ghidra/support' >> ~/.bashrc
```

For large binaries increase the heap: `MAXMEM=4G` in analyzeHeadless or
`export _JAVA_OPTIONS="-Xmx4g"`.

### GEF

```bash
bash -c "$(curl -fsSL https://gef.blah.cat/sh)"
gdb -q -ex "gef help" -ex "quit"   # check

# Cortex-M support (optional)
git clone https://github.com/hugsy/gef-extras.git ~/.gef-extras
echo 'source ~/.gef-extras/scripts/checksec.py' >> ~/.gdbinit
```

### Frida

```bash
pip install frida-tools
frida --version
# frida-server for devices: https://github.com/frida/frida/releases
```

### Unicorn / Angr / YARA

```bash
pip install unicorn && python -c "from unicorn import *; print('OK')"

python -m venv ~/angr-venv && source ~/angr-venv/bin/activate && pip install angr

sudo apt install yara          # or from the VirusTotal/yara sources
pip install yara-python
```

## Headless extensions (agent utilities)

Non-interactive utilities with machine-readable output — the agent runs them
directly or through self-written wrappers; none of them requires a GUI. The
absence of any of them does not block the analysis: use a fallback and lower
the confidence in the report.

### Availability check (pre-flight)

```bash
for t in tshark tcpdump inetsim binwalk unblob bwrap valgrind upx pahole \
         diffoscope bpftrace qemu-system-arm rr afl-fuzz floss ROPgadget; do
  command -v "$t" >/dev/null 2>&1 && echo "$t: OK" || echo "$t: MISSING"
done
python3 -c "import lief"    2>/dev/null && echo "lief: OK"     || echo "lief: MISSING"
python3 -c "import pexpect" 2>/dev/null && echo "pexpect: OK"  || echo "pexpect: MISSING"
python3 -c "import pwn"     2>/dev/null && echo "pwntools: OK" || echo "pwntools: MISSING"
```

### Installation

The apt packages — in the Ubuntu/Debian block above. The rest:

```bash
pip install lief pexpect pwntools flare-floss ropgadget pyinstxtractor-ng
pipx install unblob                 # if not in apt

# sasquatch: squashfs from firmware (a modified format, typical for
# routers); build.sh installs system-wide — a command for the user
git clone https://github.com/devttys0/sasquatch && cd sasquatch && ./build.sh

# cwe_checker — cargo or docker:
cargo install cwe_checker
docker run --rm -v "$PWD:/input" ghcr.io/fkie-cad/cwe_checker /input/binary
```

### Usage patterns

| Task | Command | Output |
|--------|---------|-------|
| Network dump | `tshark -i veth0 -a duration:60 -w net.pcap` | pcap |
| Dump analysis | `tshark -r net.pcap -T json > net.json` | JSON |
| Selected fields | `tshark -r net.pcap -T fields -e ip.dst -e dns.qry.name \| sort -u` | TSV |
| "Internet" emulation | `inetsim` inside a netns — see `dynamic-analysis.md` | service.log |
| Firmware extraction | `unblob -e extracted/ fw.bin` / `binwalk -e fw.bin` | file tree |
| Image entropy | `binwalk -E fw.bin` | text |
| Hidden strings | `floss --only stacked tight ./binary` | text |
| Dangerous API patterns | `cwe_checker --json cwe.json ./binary` | JSON |
| ROP gadgets | `ROPgadget --binary ./binary --json > gadgets.json` | JSON |
| Version comparison | `diffoscope --json diff.json a b`; quicker — `radiff2 -s a b` | JSON / text |
| Memory/calls | `valgrind --xml=yes --xml-file=vg.xml ./binary` | XML |
| UPX unpacking | `upx -d ./packed -o ./unpacked` | ELF |
| PyInstaller → .pyc | `pyinstxtractor-ng ./app` | *.pyc → `python-bytecode-re.md` |
| Structs from DWARF | `pahole -C <struct_name> ./binary` | text |
| Tracing without ptrace | `sudo bpftrace -f json -e 't:syscalls:sys_enter_openat { @[comm] = count(); }'` | JSON |
| Fuzzing without sources | `afl-fuzz -Q -i in/ -o out/ -- ./binary`; status — `afl-whatsup out/` | crashes/ |
| Record & replay | `rr record ./binary` → replay in gdb | trace |

Notes: `bpftrace` requires root — compose the command for the user;
`afl-fuzz` is a long background run (start it with `timeout`, collect the
status with `afl-whatsup`, analyze the crashes in r2/Ghidra; before a
campaign — an HITL gate).

### Wrapper: LIEF (parsing and patching ELF from Python)

Replaces text parsing of readelf/objdump and a hex editor for edits:

```python
import lief
b = lief.parse("./binary")            # auto format; strictly ELF: lief.ELF.parse
print(b.header.machine, hex(b.header.entrypoint))
print([s.name for s in b.sections])
print([s.name for s in b.imported_symbols][:20])

# Change the interpreter (cross-arch run with a custom sysroot; a patchelf replacement)
b.interpreter = "/usr/arm-linux-gnueabihf/lib/ld-linux-armhf.so.3"
b.write("./binary.patched")
```

### Wrapper: qemu-system + pexpect (full-system)

For firmware and images, when QEMU user-mode is not enough. The harness and
the patterns — `dynamic-analysis.md`, Option F.

## Sysroot setup

### Standard Debian/Ubuntu sysroots

Installed by the `libc6-*-cross` packages:

```bash
ls /usr/arm-linux-gnueabihf/lib/
ls /usr/aarch64-linux-gnu/lib/
```

### Custom sysroot from a device

```bash
mkdir -p ~/sysroots/device
ssh user@device "tar czf - /lib /usr/lib" | tar xzf - -C ~/sysroots/device

# Minimal variant
ssh user@device "tar czf - /lib/ld-* /lib/libc.* /lib/libpthread.* /lib/libdl.*" \
  | tar xzf - -C ~/sysroots/device
```

### musl sysroot

```bash
docker run -it --rm -v ~/sysroots:/out alpine:latest sh -c \
  "apk add musl musl-dev && cp -a /lib /usr /out/alpine-musl"
```

## Verification script

```bash
#!/bin/bash
set -e
echo "=== Binary RE Tool Verification ==="
echo -n "radare2: ";    r2 -v | head -1
echo -n "rabin2: ";     rabin2 -v | head -1
echo -n "qemu-arm: ";   qemu-arm --version | head -1
echo -n "qemu-aarch64: "; qemu-aarch64 --version | head -1
echo -n "gdb-multiarch: "; gdb-multiarch --version | head -1
command -v analyzeHeadless >/dev/null && echo "Ghidra: OK" || echo "Ghidra: not installed (optional)"
command -v frida >/dev/null && echo -n "Frida: " && frida --version || echo "Frida: not installed (optional)"
echo "=== Headless extensions (optional) ==="
for t in tshark inetsim binwalk unblob bwrap valgrind upx pahole diffoscope qemu-system-arm afl-fuzz; do
  command -v $t >/dev/null 2>&1 && echo "$t: OK" || echo "$t: not installed (optional)"
done
echo "=== Sysroots ==="
[ -d /usr/arm-linux-gnueabihf ] && echo "ARM hard-float: OK" || echo "ARM hard-float: MISSING"
[ -d /usr/aarch64-linux-gnu ] && echo "ARM64: OK" || echo "ARM64: MISSING"
echo "=== Verification Complete ==="
```

## Troubleshooting

| Symptom | Cause | Fix |
|---------|---------|------|
| `exec format error` in Docker | binfmt not registered | `tonistiigi/binfmt --install arm` |
| `ld-linux.so.3 not found` | linker path mismatch | `ln -sf /lib/ld-linux-armhf.so.3 /lib/ld-linux.so.3` |
| `libXXX.so not found` | missing dependency | `apt install` in the container (check with `rabin2 -l`) |
| r2 `pdg` unknown | no r2ghidra | `r2pm -ci r2ghidra` |
| Empty xrefs from `axtj` | shallow analysis | `aa; aac` or a manual `af @addr` |
| Empty Docker mount | Colima /tmp | a path under `~/` |
| strace crashes in the container | ptrace not implemented | `LD_DEBUG=files,libs` |
| r2 "Cannot open file" | permissions/format | `ls -la`; `r2 -b 32 binary` |
| QEMU "Invalid ELF image" | wrong architecture | verify with `file binary` |
| GDB "Cannot execute binary" | cross-arch | QEMU as gdbserver: `qemu-arm -g 1234 ./binary &` + `target remote :1234` |
| Ghidra Out of memory | heap | `MAXMEM=4G` / `-analysisTimeoutPerFile 600` |
| No ARM libraries in QEMU | rpath | `qemu-arm -E LD_LIBRARY_PATH=... -L sysroot` or `patchelf --set-rpath` |

## Recommended versions

| Tool | Minimum | Recommended |
|------------|---------|---------------|
| radare2 | 5.8.0 | latest |
| QEMU | 7.0 | 8.0+ |
| GDB | 12.0 | 14.0+ |
| Ghidra | 10.3 | 11.0+ |
| Frida | 16.0 | latest |

## Environment variables

```bash
# in ~/.bashrc / ~/.zshrc
export GHIDRA_HOME=/opt/ghidra
export PATH=$PATH:$GHIDRA_HOME/support
export QEMU_LD_PREFIX=/usr/arm-linux-gnueabihf
alias angr-activate='source ~/angr-venv/bin/activate'
```
