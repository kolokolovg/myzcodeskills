# Reversing Python bytecode (.pyc, marshal)

Python "binaries" (`.pyc`, marshalled code, obfuscated scripts) require
techniques different from native binaries. This file covers the typical
patterns from CTFs and real-world obfuscation.

## Critical: the Python version matters

### Syntax markers

- f-strings with nested quotes (`f"...{f"inner"}..."`) — Python **3.12+**
- Walrus (`:=`) — 3.8+
- `match` — 3.10+

### Marshal format

Marshal bytecode is **version-dependent**. You need the same Python version
that created the bytecode:

```bash
# Version from the .pyc header (bytes 0-4)
python3 -c "import struct; print(struct.unpack('<H', open('file.pyc', 'rb').read()[0:2])[0])"

# Partial mapping:
# 3430 = Python 3.8
# 3450 = Python 3.10
# 3531 = Python 3.12
```

**`marshal.loads()` crashes → most likely the wrong Python version.**

## Typical obfuscation layers

### Pattern: compress → marshal → encode

```
Layer 1: visible script
  └── zlib.decompress → marshalled code object
      └── base85/base64.decode → zlib.decompress → marshal.loads
          └── another code object with the real logic
```

### Extraction template

```python
import marshal
import zlib
import base64

# Layer 1: zlib + marshal
compressed_data = bytes.fromhex('...')  # or from a file
decompressed = zlib.decompress(compressed_data)
code1 = marshal.loads(decompressed)

# Inspect the code object
print("Constants:", code1.co_consts)
print("Names:", code1.co_names)
print("Bytecode:", code1.co_code.hex())

# Layer 2: often hidden in the constants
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

## Decompilation strategy

### Tool hierarchy

1. **uncompyle6** — Python 2.7–3.8
2. **decompyle3** — Python 3.7–3.9
3. **pycdc** — broader support, incomplete in places
4. **pycdas** — disassembler (the fallback when decompilers fail)

### When decompilers fail

Common failures: Python 3.12+ async, complex generator expressions, heavy
obfuscation. **Always cross-check with the disassembly:**

```bash
pycdas extracted_code.pyc

# or via dis
python3 -c "
import marshal, dis
with open('code.marshal', 'rb') as f:
    code = marshal.load(f)
dis.dis(code)
"
```

### Example of a hidden constant

The decompiler outputs:
```python
result = bytes([c ^ i for i, c in enumerate(data)])
```

The real bytecode (pycdas):
```
LOAD_FAST     2: c
LOAD_FAST     1: i
LOAD_CONST    0: 42    # <-- HIDDEN OFFSET!
BINARY_OP     0 (+)
BINARY_OP     12 (^)
```

The real logic:
```python
result = bytes([c ^ (i + 42) for i, c in enumerate(data)])
```

**Magic numbers like 42 are often the key to the whole task.**

## Typical encryption patterns

### XOR with the index

```python
decrypted = bytes([c ^ i for i, c in enumerate(encrypted)])            # simple
decrypted = bytes([c ^ (i + offset) for i, c in enumerate(encrypted)])  # with an offset
decrypted = bytes([c ^ key[i % len(key)] for i, c in enumerate(encrypted)])  # key rotation
```

### ARC4 (RC4)

```python
from arc4 import ARC4
cipher = ARC4(key_bytes)
plaintext = cipher.decrypt(ciphertext)
```

### Characteristic dependencies

Obfuscated Python often imports unusual packages: `emoji` (encoding tricks),
`cowsay`/`pyjokes`/`art` (red herrings), `arc4` (encryption).

```bash
pip install emoji cowsay pyjokes arc4 art
```

## Theme analysis

Task/malware names often hint at the solution:

| Theme | Likely meaning |
|------|-----------------|
| "Chimera" | several parts glued together |
| "Alchemy/Khem" | transformation |
| "Transmutation" | encoding/decoding |
| "Catalyst" | key or trigger |
| "Golden" | answer/flag |

## Workflow

1. Determine the Python version (syntax or marshal header)
2. Set up the matching Python environment
3. Install the dependencies the script imports
4. Peel the layers: decompress → unmarshal → decode → repeat
5. Try decompilation (pycdc/uncompyle6)
6. Decompilation incomplete → pycdas disassembly
7. Look for magic constants in the bytecode
8. Cross-check the theme hints about keys/passwords
9. Check the typical patterns: XOR, ARC4, base64 variants

## Tools

- **pycdc/pycdas**: https://github.com/zrax/pycdc
- **uncompyle6**: `pip install uncompyle6`
- **decompyle3**: `pip install decompyle3`
- **dis**: built-in Python disassembler

## Real example: Flare-On 12, task 2

Multi-layer obfuscation with a hidden XOR offset:

```python
# Layer 1: project_chimera.py
sequencer_code = zlib.decompress(encrypted_sequencer_data)
code1 = marshal.loads(sequencer_code)

# Layer 2: catalyst (from the code1 constants)
compressed = base64.b85decode(encoded_catalyst_strand)
marshalled = zlib.decompress(compressed)
catalyst_code = marshal.loads(marshalled)

# Key point: pycdc showed c ^ i, but pycdas exposed c ^ (i + 42)
SIGNATURE = bytes.fromhex('6d1b40491d416f6540075a465b424c0d4e0a0c53')
username = bytes([sig[i] ^ (i + 42) for i in range(len(sig))])
# G0ld3n_Tr4nsmut4t10n

# Final decryption
from arc4 import ARC4
ENCRYPTED = bytes.fromhex('7232622d0d9ef21f70183582cffc9014f14fad235df3e2c04cd0c1650ceaecae1162a78caa21a19dc290')
flag = ARC4(username).decrypt(ENCRYPTED)
```

**Lesson:** if the decompilation looks complete but decryption fails —
always cross-check with the raw bytecode disassembly.
