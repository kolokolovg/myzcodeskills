# Фазы 2–3: Статический анализ

Понять структуру и логику бинарника без исполнения: замапить функции,
проследить потоки данных, декомпилировать критичный код.

Двухступенчатый подход:

- **Стадия 1 (лёгкая):** перечисление функций, строки, импорты — быстро, широкий охват
- **Стадия 2 (глубокая):** точечная декомпиляция, CFG — медленно, сфокусировано

## Стадия 1: лёгкий анализ (radare2)

### Выбор глубины анализа

| Размер бинарника | Команда | Компромисс |
|------------------|---------|------------|
| < 500KB | `aaa` | полный анализ, может быть медленным |
| 500KB – 5MB | `aa; aac` | функции + все call targets |
| > 5MB | `aa` + точечный `af @addr` | быстро, ручной контроль глубины |

### Настройка сессии

```bash
r2 -q0 -e scr.color=false -e anal.timeout=120 -e anal.maxsize=67108864 binary

# Внутри r2 (выбери по размеру):
aa       # базовый анализ
aac      # + анализ всех call targets (рекомендуется для большинства)
```

Критичные настройки: `anal.timeout=120` (не даст анализу убежать), `anal.maxsize=67108864`
(максимум размера функции 64MB), `scr.color=false` (чистый вывод для парсинга).

### Если axtj пустой для известных импортов

Импорт может вызываться косвенно или анализ был мелким:

```bash
aac                        # глубже
af @0x8048abc              # вручную создать функцию у call target
axtj @sym.imp.connect      # поиск ссылок на адрес импорта
```

### Перечисление функций

```bash
aflj            # все функции JSON
aflj~main       # фильтр по имени: ~main, ~init, ~network, ~send, ~recv
afl~?           # количество
```

### Кросс-ссылки (xrefs)

```bash
axtj @sym.imp.connect   # кто вызывает эту функцию?
axfj @sym.main          # что вызывает эта функция?
axtj @0x12345           # ссылки на данные по адресу
```

### Корреляция строк и функций

```bash
izj~api.vendor.com   # найди строку, запомни vaddr
afi @0xVADDR         # какая функция содержит этот адрес

"/j api"             # поиск по бинарнику
axtj @@hit*          # xrefs на все хиты
```

### Импорты/экспорты/символы

```bash
iij    # импорты с адресами
iEj    # экспорты
isj    # символы (если не stripped)
```

### Быстрая дизассембликация

```bash
pdfj @sym.main    # дизассемблик функции JSON
pdj 20 @0x8400    # N инструкций с адреса
afi @sym.main     # сводка по функции
```

## Стадия 2: глубокий анализ

### Проверка r2ghidra (до попыток декомпиляции)

```bash
r2 -qc 'pdg?' - 2>/dev/null | grep -q Usage && echo "r2ghidra OK" || echo "SKIP: r2ghidra not installed"
# если нет: r2pm -ci r2ghidra
```

Нет r2ghidra → опирайся на дизассемблик (`pdf`) и xrefs (`axt/axf`).

### Точечная декомпиляция (r2ghidra)

```bash
pdgj @sym.target_function   # pseudo-C как JSON
pdgj @sym.main
```

### Ghidra headless (крупные бинарники)

Когда r2ghidra не справляется со сложной функцией — см. `ghidra-headless.md`:

```bash
analyzeHeadless /tmp/ghidra_proj proj \
  -import binary \
  -overwrite \
  -processor ARM:LE:32:v7 \
  -postScript ExportDecompilation.java sym.target_function \
  -deleteProject
```

### Анализ control flow

```bash
afbj @sym.main            # базовые блоки функции
agCd @sym.main > callgraph.dot   # call graph (dot)
agfd @sym.main > cfg.dot         # control flow graph (dot)
```

### Восстановление структур данных

```bash
afvj @sym.main   # локальные переменные
afvd @sym.main   # layout стекового фрейма
adrj             # ссылки на глобальные данные
```

## Паттерны анализа

### Паттерн: трассировка сетевых функций

```bash
axtj @sym.imp.socket
axtj @sym.imp.connect
axtj @sym.imp.send
axtj @sym.imp.recv
axtj @sym.imp.SSL_read
axtj @sym.imp.SSL_write

# Цепочка вызовов
for func in $(aflj | jq -r '.[].name'); do
  axfj @$func | grep -q "socket\|connect" && echo $func
done
```

### Паттерн: анализ конфиг-файлов

```bash
axtj @sym.imp.open
axtj @sym.imp.fopen

"/j /etc"
"/j .conf"
"/j .json"
```

### Паттерн: идентификация криптографии

```bash
axtj @sym.imp.EVP_EncryptInit
axtj @sym.imp.AES_encrypt
axtj @sym.imp.SHA256

# Хардкод-ключи: строки длиной 16/32 рядом с крипто-вызовами
izj | jq '.strings[] | select(.length == 16 or .length == 32)'
```

## Справочник r2 JSON-команд

| Команда | Вывод | Зачем |
|---------|-------|-------|
| `aflj` | список функций | карта кода |
| `axtj @addr` | xrefs К адресу | кто это использует? |
| `axfj @addr` | xrefs ОТ адреса | что это вызывает? |
| `pdfj @addr` | дизассемблик | понять инструкции |
| `pdgj @addr` | декомпиляция | pseudo-C |
| `afbj @addr` | базовые блоки | control flow |
| `izj` | строки | конфиги, URL |
| `iij` | импорты | внешние зависимости |
| `iEj` | экспорты | публичный интерфейс |
| `afvj @addr` | переменные | анализ стека |

Полный справочник — `r2-commands.md`.

## Формат выхода

```json
{
  "functions_analyzed": [
    {
      "name": "sub_8400",
      "address": "0x8400",
      "size": 256,
      "calls": ["socket", "connect", "send"],
      "called_by": ["main", "init_network"],
      "strings_referenced": ["api.vendor.com"],
      "hypothesis": "network_initialization"
    }
  ],
  "call_graph": {
    "main": ["init_config", "init_network", "main_loop"],
    "init_network": ["sub_8400", "SSL_CTX_new"]
  },
  "data_flow": [
    {
      "source": "config_file_read",
      "through": ["parse_config", "extract_url"],
      "sink": "connect_to_server"
    }
  ]
}
```

## Запись в журнал сессии

```
[BINARY-RE:static] {filename} (sha256: {hash})

Functions analyzed: {count}
Decompilation performed: {yes|no}

Key functions:
  FACT: Function at {addr} calls {imports} (source: r2 axfj)
  FACT: Function at {addr} references string "{string}" (source: r2 axtj)
  FACT: Function {name} appears to {purpose} (source: decompilation)

Cross-references:
  FACT: {caller} calls {callee} (source: r2 axtj)

HYPOTHESIS UPDATE: {refined theory} (confidence: {new_value})
  Supporting: {fact_ids}
  Contradicting: {fact_ids}

QUESTION: {discovered unknown}
RESOLVED: {question} → {answer}
```

### Пример записи

```
[BINARY-RE:static] thermostat_daemon (sha256: a1b2c3d4...)

Functions analyzed: 47
Decompilation performed: yes (function 0x8400)

Key functions:
  FACT: Function 0x8400 calls curl_easy_perform, curl_easy_setopt (source: r2 axfj)
  FACT: Function 0x8400 references string "api.thermco.com/telemetry" (source: r2 axtj)
  FACT: Function 0x9200 parses JSON using jsmn library (source: decompilation)
  FACT: Function 0x10800 is main loop, calls 0x8400 after sleep(30) (source: r2 pdf)

HYPOTHESIS UPDATE: Telemetry client sending to api.thermco.com every 30 seconds (confidence: 0.85)
  Supporting: URL string, curl imports, sleep(30) in loop
  Contradicting: none

QUESTION: What data fields are included in telemetry payload?
QUESTION: Is there any authentication/API key?
RESOLVED: "What endpoint?" → api.thermco.com/telemetry via HTTPS
```

## Точки принятия решений

1. Критичные функции идентифицированы? → готово к динамической проверке
2. Поведение неясно? → динамика для runtime-наблюдения
3. Найдена криптография? → задокументируй работу с ключами
4. Anti-analysis паттерны? → рассмотреть эмуляцию сниппетов (Unicorn)

## Следующая фаза

→ `dynamic-analysis.md` для проверки гипотез runtime-наблюдением
→ `synthesis.md`, если понимания уже достаточно
