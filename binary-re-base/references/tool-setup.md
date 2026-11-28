# Установка и настройка инструментов

Обеспечить наличие и корректную настройку инструментов реверса для
кросс-архитектурного анализа. Использовать, когда команда не находится,
инструмент отсутствует или разворачивается новое окружение.

## Протокол установки (когда инструмента нет)

Когда pre-flight или фаза анализа упёрлась в отсутствие инструмента (или его
версия ниже минимальной) — не ставь сразу. Пройди протокол: он выбирает между
репозиторием системы, vendor-релизом/самосборкой и двумя способами установки
(локально в проект — без sudo; системно — командой, которую запускает
пользователь).

### Шаг 1. Определи потребность

- какая команда нужна фазе (`r2`, `qemu-arm`, `gdb-multiarch`, `analyzeHeadless`, …)
- минимальная версия — из таблицы «Рекомендуемые версии» (в конце файла)
- можно ли обойтись без неё: fallback binutils / только статика / отказ от фазы

### Шаг 2. Свежесть системного репозитория (без sudo)

```bash
apt-cache policy <pkg>      # установлена? кандидат? из какого репозитория
apt-cache madison <pkg>     # все версии во всех подключённых репозиториях
ls -lt /var/lib/apt/lists | head -3   # насколько свежи списки
```

`apt update` и любая установка требуют sudo — **не запускай их сам**. Если
списки очевидно несвежие (старше ~недели), включи `sudo apt update` в команду
для пользователя отдельной строкой.

Если кандидат старый или пакета нет — проверь другие источники:

- backports и сторонние подключённые репозитории — уже видны в `apt-cache madison`
- `snap info <name>` (radare2 есть в snap)
- pip/pipx — для python-инструментов (frida-tools, unicorn, angr, yara-python,
  а также lief, pwntools, pexpect, flare-floss, ropgadget, pyinstxtractor-ng —
  см. «Хедлесс-расширения»)
- vendor-репозитории и релизы upstream (шаг 3)

### Шаг 3. Версия в исходниках upstream

Свежесть кандидата оценивай относительно последнего стабильного релиза
исходников. Открой страницу релизов (WebFetch/поиск в интернете):

| Инструмент | Где смотреть релизы |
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

Решение по трём версиям — минимум скилла / кандидат репозитория / upstream latest:

| Ситуация | Действие |
|----------|----------|
| Кандидат ≥ минимума и ~= upstream | ставить из репозитория (вариант B) |
| Кандидат ≥ минимума, но upstream сильно новее | репозитория достаточно; сборку — только если пользователь хочет новые фичи |
| Кандидат < минимума или пакета нет | vendor-релиз или самосборка (вариант A) |
| Нужна фича свежей версии (напр., новый QEMU для арх) | самосборка/vendor-релиз |

### Шаг 4. Предложи пользователю два варианта установки

Пользователь выбирает; не начинай установку без его явного выбора.

**Вариант A — локально в папку текущего проекта `<проект>/.tools/` (без sudo).**
Не трогает систему, не требует прав; PATH добавляется на сессию.

Общий паттерн сборки с префиксом:

```bash
cd <проект> && mkdir -p .tools/src && cd .tools/src
git clone --depth 1 https://github.com/<org>/<repo>.git
cd <repo>
./configure --prefix "<проект>/.tools"     # r2: sys/install.sh --prefix "<проект>/.tools"
make -j"$(nproc)" && make install
```

После установки в текущей сессии (держи PATH в уме до конца сессии):

```bash
export PATH="<проект>/.tools/bin:$PATH"
command -v r2    # проверка видимости
```

Добавь `.tools/` в `.gitignore` проекта, если это git-репозиторий.

Что реалистично ставить локально:

| Инструмент | Локальная установка |
|------------|---------------------|
| Ghidra | идеально: tarball с релизов → `.tools/ghidra/`; нужен JDK (17+ для Ghidra 10.x, 21 для 11.x) |
| radare2 | `sys/install.sh --prefix` или `configure --prefix`; r2ghidra затем через `r2pm -ci r2ghidra` — ставится в домашний каталог, sudo не нужен |
| frida-tools / unicorn / angr / yara-python | по природе локальные: venv в `.tools/venv` или `pip install --user` / `pipx` |
| jq | static binary из релизов → `.tools/bin/` |
| qemu-user | сборка тяжёлая и с кучей зависимостей — локально обычно не оправдана; предпочти систему |
| gdb-multiarch | сборка тяжёлая; предпочти систему |

**Вариант B — системно: готовая команда для пользователя.**

`sudo` никогда не выполняй сам и не пытайся обходить ограничения — сформируй
точную команду, покажи одним блоком и жди, пока пользователь запустит её сам:

```bash
sudo apt update    # только если списки несвежие (шаг 2)
sudo apt install -y radare2 qemu-user qemu-user-static gdb-multiarch binutils-multiarch jq \
  libc6-armhf-cross libc6-arm64-cross libc6-dev-armhf-cross libc6-dev-arm64-cross
```

К команде добавь: что будет установлено (список и назначение), сколько
примерно займёт, что перепроверить после. Разделы «Установка» ниже — готовые
блоки команд для этого варианта по платформам.

### Шаг 5. Верификация после установки

- перезапусти pre-flight из SKILL.md (или весь «Скрипт верификации» ниже)
- для варианта A убедись, что `command -v` видит бинарники из `.tools/bin`,
  и передавай PATH в последующих командах сессии

## Необходимые инструменты

| Инструмент | Назначение | Приоритет |
|------------|-----------|-----------|
| radare2 | статика, дизассемблирование | **обязателен** |
| rabin2 | быстрый триаж (входит в r2) | **обязателен** |
| qemu-user | кросс-арх эмуляция | **обязателен** |
| gdb-multiarch | кросс-арх отладка | **обязателен** |
| Ghidra | декомпиляция | рекомендуется |
| GEF | расширения GDB | рекомендуется |
| Frida | динамическая инструментация | опционален |
| Unicorn | эмуляция сниппетов | опционален |
| Angr | символьное исполнение | опционален |
| tshark + INetSim | сетевой перехват и эмуляция сервисов при динамике | опционален |
| binwalk / unblob | извлечение образов и ФС из прошивок | опционален |
| LIEF | разбор/патчинг ELF из Python (без текстового парсинга) | опционален |
| qemu-system | full-system эмуляция прошивок, когда user-mode мало | опционален |

## Установка

### Ubuntu/Debian (основной вариант)

```bash
# Ядро
sudo apt update
sudo apt install -y \
  radare2 \
  qemu-user \
  qemu-user-static \
  gdb-multiarch \
  binutils-multiarch \
  jq                    # обязателен для JSON-парсинга команд скилла

# ARM sysroot'ы для QEMU
sudo apt install -y \
  libc6-armhf-cross \
  libc6-arm64-cross \
  libc6-dev-armhf-cross \
  libc6-dev-arm64-cross

# Дополнительно
sudo apt install -y file binutils elfutils patchelf

# Хедлесс-расширения (опционально; см. раздел «Хедлесс-расширения»)
sudo apt install -y tshark tcpdump inetsim binwalk valgrind upx-ucl \
  bubblewrap diffoscope dwarves bpftrace qemu-system-arm qemu-system-misc \
  rr aflplusplus python3-pexpect
```

### Arch Linux

```bash
sudo pacman -S radare2 qemu-user gdb
yay -S arm-linux-gnueabihf-glibc  # из AUR
```

### Windows (WSL2)

`wsl --install -d Ubuntu` в PowerShell (админ), далее — Ubuntu-вариант внутри
WSL. Советы: копируй бинарники в `~`, а не работай с `/mnt/c/...`; рестарт
WSL — `wsl --shutdown`.

### macOS (Homebrew)

```bash
brew install radare2 jq gdb
# Homebrew QEMU может не иметь qemu-user — проверь: qemu-arm --version
# Если нет — используй Docker для кросс-арх запуска
```

Docker для кросс-арх на macOS:

```bash
brew install colima docker
colima start
docker run --rm --privileged --platform linux/arm64 \
  tonistiigi/binfmt --install arm

# Проверки
docker run --rm --platform linux/arm/v7 arm32v7/debian:bullseye-slim uname -m   # armv7l
docker run --rm --platform linux/arm64 arm64v8/debian:bullseye-slim uname -m    # aarch64
docker run --rm --platform linux/i386 i386/debian:bullseye-slim uname -m        # i686
```

⚠️ На Colima маунть из `~/`, не из `/tmp/`.

## Настройка отдельных инструментов

### radare2 + r2ghidra

```bash
r2 -v && rabin2 -v

# Плагин декомпиляции
r2pm init && r2pm update
r2pm -ci r2ghidra

# Критичная проверка
r2 -qc 'pdg?' - 2>/dev/null | grep -q Usage && echo "r2ghidra OK" || echo "r2ghidra MISSING"
```

Типичные проблемы r2ghidra:

| Симптом | Причина | Фикс |
|---------|---------|------|
| `pdg` unknown command | плагин не загружен | `r2pm -ci r2ghidra` |
| Плагин грузится, но падает | несовпадение версий | обновить r2 и плагин |
| Декомпиляция висит | большая функция | `pdf` или Ghidra headless |

Конфиг `~/.radare2rc`:

```
e scr.color=false
e anal.timeout=120
e anal.maxsize=67108864
e cfg.json.num=true
```

### Ghidra (headless)

```bash
# Скачать с https://ghidra-sre.org/, распаковать в /opt/ghidra
/opt/ghidra/support/analyzeHeadless --help

# В PATH
echo 'export PATH=$PATH:/opt/ghidra/support' >> ~/.bashrc
```

Для крупных бинарников увеличь heap: `MAXMEM=4G` в analyzeHeadless или
`export _JAVA_OPTIONS="-Xmx4g"`.

### GEF

```bash
bash -c "$(curl -fsSL https://gef.blah.cat/sh)"
gdb -q -ex "gef help" -ex "quit"   # проверка

# Cortex-M поддержка (опционально)
git clone https://github.com/hugsy/gef-extras.git ~/.gef-extras
echo 'source ~/.gef-extras/scripts/checksec.py' >> ~/.gdbinit
```

### Frida

```bash
pip install frida-tools
frida --version
# frida-server для устройств: https://github.com/frida/frida/releases
```

### Unicorn / Angr / YARA

```bash
pip install unicorn && python -c "from unicorn import *; print('OK')"

python -m venv ~/angr-venv && source ~/angr-venv/bin/activate && pip install angr

sudo apt install yara          # или из исходников VirusTotal/yara
pip install yara-python
```

## Хедлесс-расширения (агентные утилиты)

Неинтерактивные утилиты с машинным выводом — агент запускает их напрямую
или через самописные обёртки; ни одна не требует GUI. Отсутствие любой из
них не блокирует анализ: используй fallback и снизь confidence в отчёте.

### Проверка доступности (pre-flight)

```bash
for t in tshark tcpdump inetsim binwalk unblob bwrap valgrind upx pahole \
         diffoscope bpftrace qemu-system-arm rr afl-fuzz floss ROPgadget; do
  command -v "$t" >/dev/null 2>&1 && echo "$t: OK" || echo "$t: MISSING"
done
python3 -c "import lief"    2>/dev/null && echo "lief: OK"     || echo "lief: MISSING"
python3 -c "import pexpect" 2>/dev/null && echo "pexpect: OK"  || echo "pexpect: MISSING"
python3 -c "import pwn"     2>/dev/null && echo "pwntools: OK" || echo "pwntools: MISSING"
```

### Установка

apt-пакеты — в блоке Ubuntu/Debian выше. Остальное:

```bash
pip install lief pexpect pwntools flare-floss ropgadget pyinstxtractor-ng
pipx install unblob                 # если нет в apt

# sasquatch: squashfs из прошивок (модифицированный формат, типично для
# роутеров); build.sh ставит системно — команда для пользователя
git clone https://github.com/devttys0/sasquatch && cd sasquatch && ./build.sh

# cwe_checker — cargo или docker:
cargo install cwe_checker
docker run --rm -v "$PWD:/input" ghcr.io/fkie-cad/cwe_checker /input/binary
```

### Паттерны вызова

| Задача | Команда | Вывод |
|--------|---------|-------|
| Сетевой дамп | `tshark -i veth0 -a duration:60 -w net.pcap` | pcap |
| Разбор дампа | `tshark -r net.pcap -T json > net.json` | JSON |
| Выборочные поля | `tshark -r net.pcap -T fields -e ip.dst -e dns.qry.name \| sort -u` | TSV |
| Эмуляция «интернета» | `inetsim` внутри netns — см. `dynamic-analysis.md` | service.log |
| Извлечение прошивки | `unblob -e extracted/ fw.bin` / `binwalk -e fw.bin` | дерево файлов |
| Энтропия образа | `binwalk -E fw.bin` | текст |
| Скрытые строки | `floss --only stacked tight ./binary` | текст |
| Опасные API-паттерны | `cwe_checker --json cwe.json ./binary` | JSON |
| ROP-гаджеты | `ROPgadget --binary ./binary --json > gadgets.json` | JSON |
| Сравнение версий | `diffoscope --json diff.json a b`; скоре — `radiff2 -s a b` | JSON / текст |
| Память/вызовы | `valgrind --xml=yes --xml-file=vg.xml ./binary` | XML |
| Распаковка UPX | `upx -d ./packed -o ./unpacked` | ELF |
| PyInstaller → .pyc | `pyinstxtractor-ng ./app` | *.pyc → `python-bytecode-re.md` |
| Структуры из DWARF | `pahole -C <struct_name> ./binary` | текст |
| Трассировка без ptrace | `sudo bpftrace -f json -e 't:syscalls:sys_enter_openat { @[comm] = count(); }'` | JSON |
| Фаззинг без исходников | `afl-fuzz -Q -i in/ -o out/ -- ./binary`; статус — `afl-whatsup out/` | crashes/ |
| Record & replay | `rr record ./binary` → реплей в gdb | trace |

Примечания: `bpftrace` требует root — формируй команду для пользователя;
`afl-fuzz` — длительный фоновый запуск (стартуй с `timeout`, статус собирай
`afl-whatsup`, краши разбирай в r2/Ghidra; перед кампанией — HITL-гейт).

### Обёртка: LIEF (разбор и патчинг ELF из Python)

Заменяет текстовый парсинг readelf/objdump и хекс-редактор для правок:

```python
import lief
b = lief.parse("./binary")            # автоформат; строго ELF: lief.ELF.parse
print(b.header.machine, hex(b.header.entrypoint))
print([s.name for s in b.sections])
print([s.name for s in b.imported_symbols][:20])

# Сменить интерпретатор (кросс-арх запуск с кастомным sysroot; замена patchelf)
b.interpreter = "/usr/arm-linux-gnueabihf/lib/ld-linux-armhf.so.3"
b.write("./binary.patched")
```

### Обёртка: qemu-system + pexpect (full-system)

Для прошивок и образов, когда user-mode QEMU недостаточен. Harness и
паттерны — `dynamic-analysis.md`, Вариант F.

## Настройка sysroot

### Стандартные Debian/Ubuntu sysroot'ы

Устанавливаются пакетами `libc6-*-cross`:

```bash
ls /usr/arm-linux-gnueabihf/lib/
ls /usr/aarch64-linux-gnu/lib/
```

### Кастомный sysroot с устройства

```bash
mkdir -p ~/sysroots/device
ssh user@device "tar czf - /lib /usr/lib" | tar xzf - -C ~/sysroots/device

# Минимальный вариант
ssh user@device "tar czf - /lib/ld-* /lib/libc.* /lib/libpthread.* /lib/libdl.*" \
  | tar xzf - -C ~/sysroots/device
```

### musl sysroot

```bash
docker run -it --rm -v ~/sysroots:/out alpine:latest sh -c \
  "apk add musl musl-dev && cp -a /lib /usr /out/alpine-musl"
```

## Скрипт верификации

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
echo "=== Headless-расширения (опционально) ==="
for t in tshark inetsim binwalk unblob bwrap valgrind upx pahole diffoscope qemu-system-arm afl-fuzz; do
  command -v $t >/dev/null 2>&1 && echo "$t: OK" || echo "$t: not installed (optional)"
done
echo "=== Sysroots ==="
[ -d /usr/arm-linux-gnueabihf ] && echo "ARM hard-float: OK" || echo "ARM hard-float: MISSING"
[ -d /usr/aarch64-linux-gnu ] && echo "ARM64: OK" || echo "ARM64: MISSING"
echo "=== Verification Complete ==="
```

## Устранение неполадок

| Симптом | Причина | Фикс |
|---------|---------|------|
| `exec format error` в Docker | binfmt не зарегистрирован | `tonistiigi/binfmt --install arm` |
| `ld-linux.so.3 not found` | несовпадение пути линкера | `ln -sf /lib/ld-linux-armhf.so.3 /lib/ld-linux.so.3` |
| `libXXX.so not found` | нет зависимости | `apt install` в контейнере (сверься с `rabin2 -l`) |
| r2 `pdg` unknown | нет r2ghidra | `r2pm -ci r2ghidra` |
| Пустые xrefs из `axtj` | мелкий анализ | `aa; aac` или ручной `af @addr` |
| Пустой маунт Docker | Colima /tmp | путь из `~/` |
| strace падает в контейнере | ptrace не реализован | `LD_DEBUG=files,libs` |
| r2 «Cannot open file» | права/формат | `ls -la`; `r2 -b 32 binary` |
| QEMU «Invalid ELF image» | не та архитектура | сверь `file binary` |
| GDB «Cannot execute binary» | кросс-арх | QEMU как gdbserver: `qemu-arm -g 1234 ./binary &` + `target remote :1234` |
| Ghidra Out of memory | heap | `MAXMEM=4G` / `-analysisTimeoutPerFile 600` |
| Нет ARM-библиотек в QEMU | rpath | `qemu-arm -E LD_LIBRARY_PATH=... -L sysroot` или `patchelf --set-rpath` |

## Рекомендуемые версии

| Инструмент | Минимум | Рекомендуется |
|------------|---------|---------------|
| radare2 | 5.8.0 | latest |
| QEMU | 7.0 | 8.0+ |
| GDB | 12.0 | 14.0+ |
| Ghidra | 10.3 | 11.0+ |
| Frida | 16.0 | latest |

## Переменные окружения

```bash
# в ~/.bashrc / ~/.zshrc
export GHIDRA_HOME=/opt/ghidra
export PATH=$PATH:$GHIDRA_HOME/support
export QEMU_LD_PREFIX=/usr/arm-linux-gnueabihf
alias angr-activate='source ~/angr-venv/bin/activate'
```
