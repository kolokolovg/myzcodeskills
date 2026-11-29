# Phase 4: Dynamic analysis

Observe the real behavior: verify the static hypotheses, catch data that is
only visible during execution.

## Human-in-the-loop — mandatory

**Any execution of the binary — only after explicit human approval.**

Before every run:
1. Confirm that the sandbox configuration is sufficient
2. Verify network isolation, if required
3. Describe what exactly the run will attempt to do
4. Get explicit approval

By default: QEMU + `timeout 60` + environment variables cleared, the network
blocked unless the human allows otherwise.

## Platform matrix

| Host | Target arch | Method | Difficulty |
|------|-------------|-------|-----------|
| Linux x86_64 | ARM32/64, MIPS | native `qemu-user` | low |
| Linux x86_64 | x86-32 | native or `linux32` | low |
| macOS | ARM32/64 | Docker + binfmt | medium |
| macOS | x86-32 | Docker `--platform linux/i386` | medium |
| Windows | any | WSL2 → Linux method | medium |

## Analysis options

| Method | Isolation | Granularity | What for |
|-------|----------|---------------|----------|
| QEMU -strace | high | syscall | initial behavior mapping |
| QEMU + GDB | high | instruction | detailed debugging |
| Docker | high | process | cross-arch on macOS |
| Frida | medium | function | hooks without recompilation |
| On-device | low | whole system | when emulation does not work |
| qemu-system + pexpect | high | whole system | firmware and images; when user-mode is not enough (Option F) |

## Option A: QEMU user-mode with syscall traces

The safest approach — isolation plus syscall logging.

### Preparation

```bash
# Check the sysroot
ls /usr/arm-linux-gnueabihf/lib/libc.so*

# ARM 32-bit
qemu-arm -L /usr/arm-linux-gnueabihf -strace -- ./binary

# ARM 64-bit
qemu-aarch64 -L /usr/aarch64-linux-gnu -strace -- ./binary
```

### Choosing the sysroot

| Binary ABI | Sysroot | QEMU flag |
|---------------|---------|-----------|
| ARM glibc hard-float | `/usr/arm-linux-gnueabihf` | `-L` |
| ARM glibc soft-float | `/usr/arm-linux-gnueabi` | `-L` |
| ARM64 glibc | `/usr/aarch64-linux-gnu` | `-L` |
| ARM musl | needs extraction (Alpine/device) | `-L` |

### Environment control

```bash
# Set variables
qemu-arm -L /sysroot -E HOME=/tmp -E USER=nobody -E LD_DEBUG=bindings -- ./binary

# Remove the dangerous ones
qemu-arm -L /sysroot -U LD_PRELOAD -- ./binary
```

### Patterns in strace output

```bash
# Network
openat.*socket
connect(.*AF_INET
sendto\|send\|write.*socket
recvfrom\|recv\|read.*socket

# Files
openat.*O_RDONLY.*"/etc
openat.*O_WRONLY
stat\|lstat.*"/

# Processes
execve
fork\|clone
```

## Option B: QEMU + GDB for deep debugging

### Running the binary under GDB

```bash
# QEMU with gdbserver
qemu-arm -g 1234 -L /usr/arm-linux-gnueabihf ./binary &

# Connecting gdb-multiarch
gdb-multiarch -q \
  -ex "set architecture arm" \
  -ex "target remote :1234" \
  -ex "source ~/.gdbinit-gef.py" \
  ./binary
```

### GDB commands for reverse engineering

```gdb
# Breakpoints
break *0x8400              # by address
break main                 # by symbol
break *0x8400 if $r0 == 5  # conditional

# Execution control
continue
stepi
nexti
finish

# Inspection
info registers
x/20i $pc
x/10wx $sp
x/s 0x12345

# Memory
find 0x8000, 0x10000, "pattern"
dump memory /tmp/mem.bin 0x8000 0x9000
```

### GEF extensions

```gdb
gef> vmmap                 # memory layout
gef> checksec              # security features
gef> context               # full state
gef> hexdump qword $sp 10
```

### Batch debugging

```bash
cat > analyze.gdb << 'EOF'
set architecture arm
target remote :1234
break main
continue
info registers
x/20i $pc
continue
quit
EOF

gdb-multiarch -batch -x analyze.gdb ./binary
```

## Option C: Frida (function hooks)

⚠️ **Architectural limitation:** Frida requires native execution and **does
not attach to QEMU-user targets**.

| Scenario | Works? | Alternative |
|----------|-----------|--------------|
| Native binary (x86_64 on x86_64) | ✅ | — |
| Cross-arch under QEMU-user | ❌ | on-device frida-server |
| Docker of the native architecture | ✅ | — |
| Cross-arch Docker (emulation) | ❌ | on-device frida-server |

Installation: `pip install frida-tools`. For cross-arch — frida-server on the
device:

```bash
# On the device: ./frida-server &
# On the host:
frida -H device:27042 -f ./binary -l hook.js --no-pause
```

### Basic hook

```javascript
// hook_connect.js
Interceptor.attach(Module.findExportByName(null, "connect"), {
  onEnter: function(args) {
    console.log("[connect] Called");
    var sockaddr = args[1];
    var family = sockaddr.readU16();
    if (family == 2) { // AF_INET
      var port = sockaddr.add(2).readU16();
      var ip = sockaddr.add(4).readByteArray(4);
      console.log("  Port: " + ((port >> 8) | ((port & 0xff) << 8)));
      console.log("  IP: " + new Uint8Array(ip).join("."));
    }
  },
  onLeave: function(retval) {
    console.log("  Return: " + retval);
  }
});
```

```bash
frida -f ./binary -l hook_connect.js --no-pause
```

### Tracing all calls of a library

```javascript
// trace_libcurl.js
var libcurl = Process.findModuleByName("libcurl.so.4");
if (libcurl) {
  libcurl.enumerateExports().forEach(function(exp) {
    if (exp.type === "function") {
      Interceptor.attach(exp.address, {
        onEnter: function(args) { console.log("[" + exp.name + "] called"); }
      });
    }
  });
}
```

### Memory inspection

```javascript
// dump_memory.js
var base = Module.findBaseAddress("binary");
console.log("Base: " + base);
var data = base.add(0x1000).readByteArray(256);
console.log(hexdump(data, { offset: 0, length: 256 }));
```

## Option D: Docker for cross-architecture (macOS/no QEMU)

One-time binfmt setup:

```bash
docker run --rm --privileged --platform linux/arm64 \
  tonistiigi/binfmt --install arm
```

⚠️ On Colima, mount from `~/`, not from `/tmp` (may fail silently):

```bash
# ARM32
docker run --rm --platform linux/arm/v7 \
  -v ~/code/samples:/work:ro \
  arm32v7/debian:bullseye-slim \
  sh -c '
    ln -sf /lib/ld-linux-armhf.so.3 /lib/ld-linux.so.3 2>/dev/null || true
    apt-get update -qq && apt-get install -qq -y libcap2 libacl1 2>/dev/null
    LD_DEBUG=libs /work/binary args
  '

# ARM64
docker run --rm --platform linux/arm64 -v ~/code/samples:/work:ro \
  arm64v8/debian:bullseye-slim sh -c 'LD_DEBUG=libs /work/binary args'

# x86-32
docker run --rm --platform linux/i386 -v ~/code/samples:/work:ro \
  i386/debian:bullseye-slim sh -c '/work/binary args'
```

### Tracing limitations in Docker/QEMU user-mode

| Method | Works? | Alternative |
|-------|-----------|--------------|
| strace | ❌ (ptrace not implemented) | `LD_DEBUG=files,libs` |
| ltrace | ❌ | direct observation or Frida |
| gdb | ✓ (via QEMU `-g`) | — |

LD_DEBUG options: `libs` (library search/loading), `files` (files at load
time), `symbols` (symbol resolution), `bindings` (binding details), `all`
(everything, verbose).

## Option E: on-device analysis

When emulation does not work, or real-hardware behavior is needed:

```bash
# On the device (SSH/ADB):
gdbserver :1234 ./binary

# On the host (with port forward):
ssh -L 1234:localhost:1234 user@device &
gdb-multiarch -q -ex "target remote localhost:1234" ./binary

# Remote strace (if available):
# on the device: strace -f -o /tmp/trace.log ./binary
# scp user@device:/tmp/trace.log .
```

## Option F: qemu-system + pexpect (full-system, firmware)

When the target is a whole image (firmware, kernel, rootfs) or QEMU
user-mode is not enough: /dev, ioctl, drivers, init scripts are needed.
Control via the serial console through pexpect; fully headless. Running
firmware code as a whole goes through the same HITL gate as a single
binary. Installation — the apt block for qemu-system-* in `tool-setup.md`
("Headless extensions").

### Direct launch (ARM image)

```bash
qemu-system-arm -M virt -m 256M -nographic -no-reboot -serial mon:stdio \
  -kernel zImage -initrd rootfs.cpio \
  -append "console=ttyAMA0 rdinit=/bin/sh"
```

Typical machines: `virt` (general ARM/ARM64), `vexpress-a9` (many older
ARM firmware images), `mps2-*` (Cortex-M). Choose by the firmware's SoC;
`-no-reboot` makes QEMU exit when the guest reboots (convenient for
`poweroff -f`).

### fw_console.py wrapper (harness)

```python
#!/usr/bin/env python3
# fw_console.py — a firmware inspection scenario in qemu-system via pexpect.
# Run: timeout 300 python3 fw_console.py   (log — fw_console.log)
import pexpect

QEMU = ["qemu-system-arm", "-M", "virt", "-m", "256M", "-nographic",
        "-no-reboot", "-serial", "mon:stdio", "-kernel", "zImage",
        "-initrd", "rootfs.cpio",
        "-append", "console=ttyAMA0 rdinit=/bin/sh"]
SCRIPT = ["cat /etc/shadow", "ls /etc/init.d", "ps"]   # inspection scenario

p = pexpect.spawn(QEMU[0], QEMU[1:], timeout=90, encoding="utf-8",
                  codec_errors="replace")
p.logfile_read = open("fw_console.log", "w")           # full console output
p.expect(["# ", "$ ", "login:"])                       # wait for the prompt
for cmd in SCRIPT:
    p.sendline(cmd)
    p.expect_exact(["# ", "$ "], timeout=20)
p.sendline("poweroff -f")
p.expect([pexpect.EOF, pexpect.TIMEOUT], timeout=30)
p.close()
print("Done. Log: fw_console.log")
```

### Patterns

- **U-Boot:** catch the prompt before autoboot: `p.expect("Hit any key")`,
  `p.sendline("")`, then `printenv` — the boot config is often more
  important than the kernel.
- **Networking inside:** `-netdev user,id=n0 -device virtio-net-device,netdev=n0`;
  forwarding to the outside — `hostfwd=tcp::10022-:22`, interception —
  tshark on the host.
- **rootfs from firmware:** extract (binwalk/unblob — see `triage.md`), build
  `find . | cpio -o -H newc | gzip > rootfs.cpio.gz`.
- **Does not boot on a non-standard SoC** → Qiling/Unicorn for targeted
  snippets, on-device, or firmadyne for routers (full emulation, heavy setup).

### Limitations

| Problem | Cause | Workaround |
|----------|---------|-------|
| Kernel does not boot | wrong machine/DTB | pick `-M`, supply your own DTB via `-dtb` |
| No console output | wrong `console=` | try ttyAMA0/ttyS0/earlycon in `-append` |
| Hangs at startup | waits for hardware (NAND/Watchdog) | `rdinit=/bin/sh`, patch init, cut out the drivers |
| pexpect timeout | slow emulation | raise the timeout, check fw_console.log |

## Sandbox configuration

```bash
# Minimal sandbox (nsjail)
nsjail \
  --mode o --chroot /sysroot \
  --user 65534 --group 65534 \
  --disable_clone_newnet \
  --rlimit_as 512 --time_limit 60 \
  -- /binary

# Alternative without nsjail — bubblewrap (headless, no config files)
bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
  --unshare-net -- timeout 60 qemu-arm -L /sysroot -strace ./binary

# Time limit always:
timeout 60 qemu-arm -L /sysroot -strace ./binary
```

### Network sandbox: netns + INetSim + tshark

Observing network behavior without a real network: the binary runs in an
isolated namespace, INetSim answers in place of any services, tshark writes
a dump on the host. All `ip` commands require sudo — compose the whole block
for the user. Installation — `tool-setup.md` → "Headless extensions".

```bash
# 1. One-time netns + veth setup
sudo ip netns add rebox
sudo ip link add veth0 type veth peer name veth1
sudo ip link set veth1 netns rebox
sudo ip addr add 10.99.0.1/24 dev veth0 && sudo ip link set veth0 up
sudo ip netns exec rebox ip addr add 10.99.0.2/24 dev veth1
sudo ip netns exec rebox ip link set veth1 up
sudo ip netns exec rebox ip link set lo up
sudo ip netns exec rebox ip route add default via 10.99.0.1

# 2. DNS inside the namespace → INetSim (iproute2 picks up /etc/netns/<name>/)
sudo mkdir -p /etc/netns/rebox
echo "nameserver 10.99.0.2" | sudo tee /etc/netns/rebox/resolv.conf

# 3. INetSim inside the namespace (answers DNS/HTTP/any ports)
sudo systemctl stop inetsim 2>/dev/null || true
sudo ip netns exec rebox inetsim &

# 4. Capture on the host
sudo tshark -i veth0 -w net.pcap -a duration:120 &

# 5. Run the binary in the isolated network
sudo ip netns exec rebox timeout 60 qemu-arm -L /usr/arm-linux-gnueabihf ./binary

# 6. Analysis: the names/addresses it contacted
tshark -r net.pcap -T fields -e ip.dst -e dns.qry.name | sort -u
```

INetSim logs: `/var/lib/inetsim/log/service.log`. If real internet access is
needed (NAT; only after HITL approval):
`sudo iptables -t nat -A POSTROUTING -s 10.99.0.0/24 -o <uplink> -j MASQUERADE`.

## Anti-analysis: detection and bypass

### Static check (before running)

```bash
strings -a binary | grep -Ei 'ptrace|anti|debugger|seccomp|LD_PRELOAD|/proc/self'
r2 -q -c 'iij' binary | jq '.[].name' | grep -Ei 'ptrace|prctl|seccomp'
```

Indicators: `ptrace(PTRACE_TRACEME)`, `prctl(PR_SET_DUMPABLE, 0)`, seccomp,
`/proc/self/status` checks (TracerPid).

### Bypass

| Pattern | Detection | Bypass |
|---------|--------|-------|
| `ptrace(TRACEME)` | EPERM when attaching a debugger | NOP-patch the call, QEMU |
| `/proc/self/status` | reading TracerPid | QEMU (no /proc emulation) |
| Timing checks | `gettimeofday`/`rdtsc` | GDB single-step, patching |
| Self-checksum | reading its own code | compute the expected sum, patch |

When anti-analysis is detected: prefer QEMU-strace over GDB (fewer detection
vectors) or patch the checks in r2 before running.

## Error recovery

| Error | Cause | Solution |
|--------|---------|---------|
| `Unsupported syscall` | QEMU limitation | Qiling or on-device |
| `Invalid ELF image` | wrong arch/sysroot | verify with `file` |
| `Segfault at 0x0` | missing library | check the `ldd` equivalent |
| QEMU hangs | blocked on I/O | add `timeout`, inspect the strace |
| Anti-debugging | detection code | Frida stalker, QEMU |
| `exec format error` in Docker | binfmt not registered | `tonistiigi/binfmt --install arm` |
| `ld-linux.so.3 not found` | linker path mismatch | symlink in the container |
| `libXXX.so not found` | missing dependency | `apt install` in the container |
| Empty mount in Docker | Colima /tmp | a path under `~/` |
| `ptrace: Operation not permitted` | strace under QEMU | `LD_DEBUG` |

## Output format

```json
{
  "experiment": {
    "id": "exp_001",
    "method": "qemu_strace",
    "command": "qemu-arm -L /usr/arm-linux-gnueabihf -strace ./binary",
    "duration_secs": 12,
    "exit_code": 0
  },
  "syscall_summary": {
    "network": {"socket": 2, "connect": 1, "send": 5, "recv": 3},
    "file": {"openat": 4, "read": 12, "close": 4}
  },
  "network_connections": [
    {"family": "AF_INET", "address": "192.168.1.100", "port": 8443, "protocol": "tcp"}
  ],
  "files_accessed": [
    {"path": "/etc/config.json", "mode": "read"},
    {"path": "/var/log/app.log", "mode": "write"}
  ],
  "hypotheses_tested": [
    {"hypothesis_id": "hyp_001", "result": "confirmed",
     "evidence": "connect() to 192.168.1.100:8443 observed"}
  ]
}
```

## Session journal entry

```
[BINARY-RE:dynamic] {filename} (sha256: {hash})

Execution method: {qemu-strace|qemu-gdb|frida|on-device}
DECISION: Approved execution with {sandbox_config} (rationale: {why_safe})

Runtime observations:
  FACT: Binary reads {path} (source: strace openat)
  FACT: Binary connects to {ip}:{port} (source: strace connect)
  FACT: Binary writes to {path} (source: strace write)
  FACT: Function {addr} receives args {values} at runtime (source: gdb)

HYPOTHESIS UPDATE: {confirmed or refined theory} (confidence: {new_value})
  Confirmed by: {runtime observation}
  Contradicted by: {if any}

QUESTION: {runtime-discovered unknown}
RESOLVED: {question} → {runtime evidence}
```

### Example entry

```
[BINARY-RE:dynamic] thermostat_daemon (sha256: a1b2c3d4...)

Execution method: qemu-strace
DECISION: Approved execution with network-blocked sandbox (rationale: static analysis shows outbound only)

Runtime observations:
  FACT: Binary reads /etc/thermostat.conf at startup (source: strace openat)
  FACT: Binary attempts connect to 93.184.216.34:443 (source: strace connect)
  FACT: Binary writes to /var/log/thermostat.log (source: strace openat O_WRONLY)
  FACT: sleep(30) called between network attempts (source: strace nanosleep)

HYPOTHESIS UPDATE: Telemetry client confirmed - reads config, attempts HTTPS every 30s (confidence: 0.95)
  Confirmed by: connect() to expected IP, sleep(30) timing, config file read

RESOLVED: "Does it actually phone home?" → Yes, connect() to 93.184.216.34:443 observed
```

## Next phase

→ `synthesis.md` to assemble the report
→ additional static analysis if the dynamic run found new functions
→ repeat with other inputs if the behavior varies
