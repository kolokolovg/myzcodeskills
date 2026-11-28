# Реверс Python-байткода (.pyc, marshal)

Python-«бинарники» (`.pyc`, marshalled code, обфусцированные скрипты) требуют
приёмов, отличных от нативных бинарников. Здесь — типовые паттерны из CTF и
реальной обфускации.

## Критично: версия Python имеет значение

### Синтаксические маркеры

- f-строки с вложенными кавычками (`f"...{f"inner"}..."`) — Python **3.12+**
- Walrus (`:=`) — 3.8+
- `match` — 3.10+

### Формат marshal

Marshal-байткод **зависит от версии**. Нужна та же версия Python, что создала
байткод:

```bash
# Версия из заголовка .pyc (байты 0-4)
python3 -c "import struct; print(struct.unpack('<H', open('file.pyc', 'rb').read()[0:2])[0])"

# Частичные соответствия:
# 3430 = Python 3.8
# 3450 = Python 3.10
# 3531 = Python 3.12
```

**`marshal.loads()` падает → скорее всего, не та версия Python.**

## Типовые слои обфускации

### Паттерн: compress → marshal → encode

```
Layer 1: видимый скрипт
  └── zlib.decompress → marshalled code object
      └── base85/base64.decode → zlib.decompress → marshal.loads
          └── ещё один code object с реальной логикой
```

### Шаблон извлечения

```python
import marshal
import zlib
import base64

# Слой 1: zlib + marshal
compressed_data = bytes.fromhex('...')  # или из файла
decompressed = zlib.decompress(compressed_data)
code1 = marshal.loads(decompressed)

# Инспекция code object
print("Constants:", code1.co_consts)
print("Names:", code1.co_names)
print("Bytecode:", code1.co_code.hex())

# Слой 2: часто спрятан в константах
for const in code1.co_consts:
    if isinstance(const, bytes):
        try:
            decoded = base64.b85decode(const)
            decompressed2 = zlib.decompress(decoded)
            code2 = marshal.loads(decompressed2)
            print("Found nested code object!")
        except:
            pass
```

## Стратегия декомпиляции

### Иерархия инструментов

1. **uncompyle6** — Python 2.7–3.8
2. **decompyle3** — Python 3.7–3.9
3. **pycdc** — шире поддержка, местами неполный
4. **pycdas** — дизассемблер (fallback, когда декомпиляторы падают)

### Когда декомпиляторы падают

Частые провалы: Python 3.12+ async, сложные generator expressions, тяжёлая
обфускация. **Всегда сверяйся с дизассембликом:**

```bash
pycdas extracted_code.pyc

# или через dis
python3 -c "
import marshal, dis
with open('code.marshal', 'rb') as f:
    code = marshal.load(f)
dis.dis(code)
"
```

### Пример спрятанной константы

Декомпилятор выдаёт:
```python
result = bytes([c ^ i for i, c in enumerate(data)])
```

Реальный байткод (pycdas):
```
LOAD_FAST     2: c
LOAD_FAST     1: i
LOAD_CONST    0: 42    # <-- СКРЫТЫЙ OFFSET!
BINARY_OP     0 (+)
BINARY_OP     12 (^)
```

Настоящая логика:
```python
result = bytes([c ^ (i + 42) for i, c in enumerate(data)])
```

**Магические числа вроде 42 — часто ключ ко всей задаче.**

## Типовые паттерны шифрования

### XOR с индексом

```python
decrypted = bytes([c ^ i for i, c in enumerate(encrypted)])            # простой
decrypted = bytes([c ^ (i + offset) for i, c in enumerate(encrypted)])  # со смещением
decrypted = bytes([c ^ key[i % len(key)] for i, c in enumerate(encrypted)])  # ротация ключа
```

### ARC4 (RC4)

```python
from arc4 import ARC4
cipher = ARC4(key_bytes)
plaintext = cipher.decrypt(ciphertext)
```

### Характерные зависимости

Обфусцированный Python часто импортирует необычные пакеты: `emoji` (трюки
кодирования), `cowsay`/`pyjokes`/`art` (red herrings), `arc4` (шифрование).

```bash
pip install emoji cowsay pyjokes arc4 art
```

## Анализ темы

Названия задач/малвари часто намекают на решение:

| Тема | Вероятный смысл |
|------|-----------------|
| "Chimera" | несколько склеенных частей |
| "Alchemy/Khem" | трансформация |
| "Transmutation" | кодирование/декодирование |
| "Catalyst" | ключ или триггер |
| "Golden" | ответ/флаг |

## Воркфлоу

1. Определи версию Python (синтаксис или заголовок marshal)
2. Подними соответствующее окружение Python
3. Установи зависимости, которые скрипт импортирует
4. Снимай слои: decompress → unmarshal → decode → повторять
5. Пробуй декомпиляцию (pycdc/uncompyle6)
6. Декомпиляция неполная → дизассемблик pycdas
7. Ищи магические константы в байткоде
8. Сверь темы-подсказки о ключах/паролях
9. Проверь типовые паттерны: XOR, ARC4, base64-варианты

## Инструменты

- **pycdc/pycdas**: https://github.com/zrax/pycdc
- **uncompyle6**: `pip install uncompyle6`
- **decompyle3**: `pip install decompyle3`
- **dis**: встроенный дизассемблер Python

## Реальный пример: Flare-On 12, задача 2

Многослойная обфускация со спрятанным XOR-offset:

```python
# Слой 1: project_chimera.py
sequencer_code = zlib.decompress(encrypted_sequencer_data)
code1 = marshal.loads(sequencer_code)

# Слой 2: catalyst (из констант code1)
compressed = base64.b85decode(encoded_catalyst_strand)
marshalled = zlib.decompress(compressed)
catalyst_code = marshal.loads(marshalled)

# Ключевое: pycdc показал c ^ i, но pycdas вскрыл c ^ (i + 42)
SIGNATURE = bytes.fromhex('6d1b40491d416f6540075a465b424c0d4e0a0c53')
username = bytes([sig[i] ^ (i + 42) for i in range(len(sig))])
# G0ld3n_Tr4nsmut4t10n

# Финальная расшифровка
from arc4 import ARC4
ENCRYPTED = bytes.fromhex('7232622d0d9ef21f70183582cffc9014f14fad235df3e2c04cd0c1650ceaecae1162a78caa21a19dc290')
flag = ARC4(username).decrypt(ENCRYPTED)
```

**Урок:** если декомпиляция выглядит полной, но расшифровка падает — всегда
сверяйся с сырым дизассембликом байткода.
