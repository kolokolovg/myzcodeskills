# Фаза 4: Динамический анализ

Наблюдение реального поведения: проверить гипотезы статики, поймать данные,
видимые только во время исполнения.

## Human-in-the-loop — обязательно

**Весь запуск бинарника — только после явного одобрения человека.**

Перед каждым запуском:
1. Подтверди, что конфигурация песочницы достаточна
2. Проверь сетевую изоляцию, если требуется
3. Опиши, что именно попытается сделать запуск
4. Получи явное одобрение

По умолчанию: QEMU + `timeout 60` + переменные окружения очищены, сеть
заблокирована, если человек не разрешил иное.

## Платформенная матрица

| Хост | Целевая арх | Метод | Сложность |
|------|-------------|-------|-----------|
| Linux x86_64 | ARM32/64, MIPS | нативный `qemu-user` | низкая |
| Linux x86_64 | x86-32 | нативно или `linux32` | низкая |
| macOS | ARM32/64 | Docker + binfmt | средняя |
| macOS | x86-32 | Docker `--platform linux/i386` | средняя |
| Windows | любая | WSL2 → Linux-метод | средняя |

## Варианты анализа

| Метод | Изоляция | Гранулярность | Для чего |
|-------|----------|---------------|----------|
| QEMU -strace | высокая | syscall | первичное картирование поведения |
| QEMU + GDB | высокая | инструкция | детальная отладка |
| Docker | высокая | процесс | кросс-арх на macOS |
| Frida | средняя | функция | хуки без перекомпиляции |
| On-device | низкая | вся система | когда эмуляция не работает |
| qemu-system + pexpect | высокая | вся система | прошивки и образы; user-mode мало (Вариант F) |

## Вариант A: QEMU user-mode со стрейсами syscall

Самый безопасный подход — изоляция плюс журналирование syscall.

### Подготовка

```bash
# Проверь sysroot
ls /usr/arm-linux-gnueabihf/lib/libc.so*

# ARM 32-bit
qemu-arm -L /usr/arm-linux-gnueabihf -strace -- ./binary

# ARM 64-bit
qemu-aarch64 -L /usr/aarch64-linux-gnu -strace -- ./binary
```

### Выбор sysroot

| ABI бинарника | Sysroot | Флаг QEMU |
|---------------|---------|-----------|
| ARM glibc hard-float | `/usr/arm-linux-gnueabihf` | `-L` |
| ARM glibc soft-float | `/usr/arm-linux-gnueabi` | `-L` |
| ARM64 glibc | `/usr/aarch64-linux-gnu` | `-L` |
| ARM musl | нужен extraction (Alpine/устройство) | `-L` |

### Контроль окружения

```bash
# Задать переменные
qemu-arm -L /sysroot -E HOME=/tmp -E USER=nobody -E LD_DEBUG=bindings -- ./binary

# Снять опасные
qemu-arm -L /sysroot -U LD_PRELOAD -- ./binary
```

### Паттерны в strace-выводе

```bash
# Сеть
openat.*socket
connect(.*AF_INET
sendto\|send\|write.*socket
recvfrom\|recv\|read.*socket

# Файлы
openat.*O_RDONLY.*"/etc
openat.*O_WRONLY
stat\|lstat.*"/

# Процессы
execve
fork\|clone
```

## Вариант B: QEMU + GDB для глубокой отладки

### Запуск бинарника под GDB

```bash
# QEMU с gdbserver
qemu-arm -g 1234 -L /usr/arm-linux-gnueabihf ./binary &

# Подключение gdb-multiarch
gdb-multiarch -q \
  -ex "set architecture arm" \
  -ex "target remote :1234" \
  -ex "source ~/.gdbinit-gef.py" \
  ./binary
```

### GDB-команды для реверса

```gdb
# Брейкпоинты
break *0x8400              # по адресу
break main                 # по символу
break *0x8400 if $r0 == 5  # условный

# Управление исполнением
continue
stepi
nexti
finish

# Инспекция
info registers
x/20i $pc
x/10wx $sp
x/s 0x12345

# Память
find 0x8000, 0x10000, "pattern"
dump memory /tmp/mem.bin 0x8000 0x9000
```

### GEF-расширения

```gdb
gef> vmmap                 # layout памяти
gef> checksec              # security features
gef> context               # полное состояние
gef> hexdump qword $sp 10
```

### Батч-отладка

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

## Вариант C: Frida (хуки функций)

⚠️ **Архитектурное ограничение:** Frida требует нативного запуска и **не
аттачится к QEMU-user-таргетам**.

| Сценарий | Работает? | Альтернатива |
|----------|-----------|--------------|
| Нативный бинарник (x86_64 на x86_64) | ✅ | — |
| Кросс-арх под QEMU-user | ❌ | on-device frida-server |
| Docker нативной архитектуры | ✅ | — |
| Docker кросс-арх (эмуляция) | ❌ | on-device frida-server |

Установка: `pip install frida-tools`. Для кросс-арх — frida-server на устройстве:

```bash
# На устройстве: ./frida-server &
# На хосте:
frida -H device:27042 -f ./binary -l hook.js --no-pause
```

### Базовый хук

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

### Трассировка всех вызовов библиотеки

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

### Инспекция памяти

```javascript
// dump_memory.js
var base = Module.findBaseAddress("binary");
console.log("Base: " + base);
var data = base.add(0x1000).readByteArray(256);
console.log(hexdump(data, { offset: 0, length: 256 }));
```

## Вариант D: Docker для кросс-архитектуры (macOS/без QEMU)

Одноразовая настройка binfmt:

```bash
docker run --rm --privileged --platform linux/arm64 \
  tonistiigi/binfmt --install arm
```

⚠️ На Colima маунть из `~/`, не из `/tmp` (могут молча фейлиться):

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

### Ограничения трассировки в Docker/QEMU user-mode

| Метод | Работает? | Альтернатива |
|-------|-----------|--------------|
| strace | ❌ (ptrace не реализован) | `LD_DEBUG=files,libs` |
| ltrace | ❌ | прямое наблюдение или Frida |
| gdb | ✓ (через QEMU `-g`) | — |

LD_DEBUG-опции: `libs` (поиск/загрузка библиотек), `files` (файлы при загрузке),
`symbols` (резолв символов), `bindings` (детали биндинга), `all` (всё, verbose).

## Вариант E: анализ на устройстве

Когда эмуляция не работает или нужно поведение реального железа:

```bash
# На устройстве (SSH/ADB):
gdbserver :1234 ./binary

# На хосте (с port forward):
ssh -L 1234:localhost:1234 user@device &
gdb-multiarch -q -ex "target remote localhost:1234" ./binary

# Remote strace (если доступен):
# на устройстве: strace -f -o /tmp/trace.log ./binary
# scp user@device:/tmp/trace.log .
```

## Вариант F: qemu-system + pexpect (full-system, прошивки)

Когда цель — целый образ (прошивка, ядро, rootfs) или user-mode QEMU
недостаточен: нужны /dev, ioctl, драйверы, init-скрипты. Управление —
серийной консолью через pexpect; полностью хедлесс. Запуск кода прошивки
целиком — тот же HITL-гейт, что и для одиночного бинарника. Установка —
apt-блок qemu-system-* в `tool-setup.md` («Хедлесс-расширения»).

### Прямой запуск (ARM-образ)

```bash
qemu-system-arm -M virt -m 256M -nographic -no-reboot -serial mon:stdio \
  -kernel zImage -initrd rootfs.cpio \
  -append "console=ttyAMA0 rdinit=/bin/sh"
```

Типовые машины: `virt` (general ARM/ARM64), `vexpress-a9` (много старых
ARM-прошивок), `mps2-*` (Cortex-M). Выбор — по SoC прошивки; `-no-reboot`
заставляет QEMU выйти при перезагрузке гостя (удобно для `poweroff -f`).

### Обёртка fw_console.py (harness)

```python
#!/usr/bin/env python3
# fw_console.py — сценарий осмотра прошивки в qemu-system через pexpect.
# Запуск: timeout 300 python3 fw_console.py   (лог — fw_console.log)
import pexpect

QEMU = ["qemu-system-arm", "-M", "virt", "-m", "256M", "-nographic",
        "-no-reboot", "-serial", "mon:stdio", "-kernel", "zImage",
        "-initrd", "rootfs.cpio",
        "-append", "console=ttyAMA0 rdinit=/bin/sh"]
SCRIPT = ["cat /etc/shadow", "ls /etc/init.d", "ps"]   # сценарий осмотра

p = pexpect.spawn(QEMU[0], QEMU[1:], timeout=90, encoding="utf-8",
                  codec_errors="replace")
p.logfile_read = open("fw_console.log", "w")           # весь вывод консоли
p.expect(["# ", "$ ", "login:"])                       # ждём приглашение
for cmd in SCRIPT:
    p.sendline(cmd)
    p.expect_exact(["# ", "$ "], timeout=20)
p.sendline("poweroff -f")
p.expect([pexpect.EOF, pexpect.TIMEOUT], timeout=30)
p.close()
print("Done. Log: fw_console.log")
```

### Паттерны

- **U-Boot:** лови приглашение до autoboot: `p.expect("Hit any key")`,
  `p.sendline("")`, далее `printenv` — конфиг загрузки часто важнее ядра.
- **Сеть внутри:** `-netdev user,id=n0 -device virtio-net-device,netdev=n0`;
  проброс наружу — `hostfwd=tcp::10022-:22`, перехват — tshark на хосте.
- **rootfs из прошивки:** извлечь (binwalk/unblob — см. `triage.md`), собрать
  `find . | cpio -o -H newc | gzip > rootfs.cpio.gz`.
- **Не взлетает на нестандартном SoC** → Qiling/Unicorn точечно, on-device,
  или firmadyne для роутеров (полная эмуляция, тяжёлый сетап).

### Ограничения

| Проблема | Причина | Обход |
|----------|---------|-------|
| Ядро не грузится | не та машина/DTB | подбор `-M`, свой DTB через `-dtb` |
| Нет вывода на консоль | не тот `console=` | перебор ttyAMA0/ttyS0/earlycon в `-append` |
| Виснет на старте | ждёт железо (NAND/Watchdog) | `rdinit=/bin/sh`, патч init, вырезание драйверов |
| pexpect timeout | медленная эмуляция | поднять timeout, смотреть fw_console.log |

## Конфигурация песочницы

```bash
# Минимальная песочница (nsjail)
nsjail \
  --mode o --chroot /sysroot \
  --user 65534 --group 65534 \
  --disable_clone_newnet \
  --rlimit_as 512 --time_limit 60 \
  -- /binary

# Альтернатива без nsjail — bubblewrap (хедлесс, без конфигов)
bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
  --unshare-net -- timeout 60 qemu-arm -L /sysroot -strace ./binary

# Лимит по времени всегда:
timeout 60 qemu-arm -L /sysroot -strace ./binary
```

### Сетевая песочница: netns + INetSim + tshark

Наблюдение сетевого поведения без реальной сети: бинарник работает в
изолированном namespace, INetSim отвечает вместо любых сервисов, tshark
пишет дамп на хосте. Все `ip`-команды требуют sudo — формируй блок для
пользователя целиком. Установка — `tool-setup.md` → «Хедлесс-расширения».

```bash
# 1. Разовая настройка netns + veth
sudo ip netns add rebox
sudo ip link add veth0 type veth peer name veth1
sudo ip link set veth1 netns rebox
sudo ip addr add 10.99.0.1/24 dev veth0 && sudo ip link set veth0 up
sudo ip netns exec rebox ip addr add 10.99.0.2/24 dev veth1
sudo ip netns exec rebox ip link set veth1 up
sudo ip netns exec rebox ip link set lo up
sudo ip netns exec rebox ip route add default via 10.99.0.1

# 2. DNS внутри namespace → INetSim (iproute2 подхватывает /etc/netns/<name>/)
sudo mkdir -p /etc/netns/rebox
echo "nameserver 10.99.0.2" | sudo tee /etc/netns/rebox/resolv.conf

# 3. INetSim внутри namespace (отвечает на DNS/HTTP/любые порты)
sudo systemctl stop inetsim 2>/dev/null || true
sudo ip netns exec rebox inetsim &

# 4. Перехват на хосте
sudo tshark -i veth0 -w net.pcap -a duration:120 &

# 5. Запуск бинарника в изолированной сети
sudo ip netns exec rebox timeout 60 qemu-arm -L /usr/arm-linux-gnueabihf ./binary

# 6. Разбор: имена/адреса, к которым стучался
tshark -r net.pcap -T fields -e ip.dst -e dns.qry.name | sort -u
```

Логи INetSim: `/var/lib/inetsim/log/service.log`. Нужен настоящий интернет
(NAT; только после HITL-одобрения):
`sudo iptables -t nat -A POSTROUTING -s 10.99.0.0/24 -o <uplink> -j MASQUERADE`.

## Anti-analysis: детекция и обход

### Статическая проверка (до запуска)

```bash
strings -a binary | grep -Ei 'ptrace|anti|debugger|seccomp|LD_PRELOAD|/proc/self'
r2 -q -c 'iij' binary | jq '.[].name' | grep -Ei 'ptrace|prctl|seccomp'
```

Индикаторы: `ptrace(PTRACE_TRACEME)`, `prctl(PR_SET_DUMPABLE, 0)`, seccomp,
проверки `/proc/self/status` (TracerPid).

### Обход

| Паттерн | Детект | Обход |
|---------|--------|-------|
| `ptrace(TRACEME)` | EPERM при аттаче отладчика | NOP-патч вызова, QEMU |
| `/proc/self/status` | чтение TracerPid | QEMU (нет эмуляции /proc) |
| Timing checks | `gettimeofday`/`rdtsc` | single-step GDB, патч |
| Self-checksum | чтение своего кода | посчитать ожидаемую сумму, патчить |

При обнаружении anti-analysis: предпочитай QEMU-strace вместо GDB (меньше
векторов детекта) или патчи проверки в r2 до запуска.

## Восстановление после ошибок

| Ошибка | Причина | Решение |
|--------|---------|---------|
| `Unsupported syscall` | ограничение QEMU | Qiling или on-device |
| `Invalid ELF image` | не тот arch/sysroot | сверь `file` |
| `Segfault at 0x0` | нет библиотеки | проверь аналог `ldd` |
| QEMU висит | блокировка на I/O | добавь `timeout`, смотри strace |
| Anti-debugging | код детекта | Frida stalker, QEMU |
| `exec format error` в Docker | binfmt не зарегистрирован | `tonistiigi/binfmt --install arm` |
| `ld-linux.so.3 not found` | несовпадение путей линкера | симлинк в контейнере |
| `libXXX.so not found` | нет зависимости | `apt install` в контейнере |
| Пустой маунт в Docker | Colima /tmp | путь из `~/` |
| `ptrace: Operation not permitted` | strace в QEMU | `LD_DEBUG` |

## Формат выхода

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

## Запись в журнал сессии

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

### Пример записи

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

## Следующая фаза

→ `synthesis.md` для сборки отчёта
→ дополнительная статика, если динамика нашла новые функции
→ повтор с другими входными данными, если поведение варьируется
