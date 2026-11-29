# Phases 2–3: Static analysis

Understand the structure and logic of the binary without executing it: map
the functions, trace data flows, decompile the critical code.

Two-stage approach:

- **Stage 1 (light):** enumerate functions, strings, imports — fast, broad coverage
- **Stage 2 (deep):** targeted decompilation, CFG — slow, focused

## Stage 1: light analysis (radare2)

### Choosing the analysis depth

| Binary size | Command | Trade-off |
|------------------|---------|------------|
| < 500KB | `aaa` | full analysis, can be slow |
| 500KB – 5MB | `aa; aac` | functions + all call targets |
| > 5MB | `aa` + targeted `af @addr` | fast, manual depth control |

### Session setup

```bash
r2 -q0 -e scr.color=false -e anal.timeout=120 -e anal.maxsize=67108864 binary

# Inside r2 (choose by size):
aa       # basic analysis
aac      # + analysis of all call targets (recommended for most)
```

Critical settings: `anal.timeout=120` (keeps the analysis from running away),
`anal.maxsize=67108864` (64MB maximum function size), `scr.color=false` (clean
output for parsing).

### If axtj is empty for known imports

The import may be called indirectly, or the analysis was too shallow:

```bash
aac                        # deeper
af @0x8048abc              # manually create a function at the call target
axtj @sym.imp.connect      # find references to the import address
```

### Enumerating functions

```bash
aflj            # all functions as JSON
aflj~main       # filter by name: ~main, ~init, ~network, ~send, ~recv
afl~?           # count
```

### Cross-references (xrefs)

```bash
axtj @sym.imp.connect   # who calls this function?
axfj @sym.main          # what does this function call?
axtj @0x12345           # references to the data at the address
```

### Correlating strings and functions

```bash
izj~api.vendor.com   # find the string, note the vaddr
afi @0xVADDR         # which function contains this address

"/j api"             # search the binary
axtj @@hit*          # xrefs to all hits
```

### Imports/exports/symbols

```bash
iij    # imports with addresses
iEj    # exports
isj    # symbols (if not stripped)
```

### Quick disassembly

```bash
pdfj @sym.main    # function disassembly as JSON
pdj 20 @0x8400    # N instructions from the address
afi @sym.main     # function summary
```

## Stage 2: deep analysis

### Checking r2ghidra (before decompilation attempts)

```bash
r2 -qc 'pdg?' - 2>/dev/null | grep -q Usage && echo "r2ghidra OK" || echo "SKIP: r2ghidra not installed"
# if missing: r2pm -ci r2ghidra
```

No r2ghidra → rely on disassembly (`pdf`) and xrefs (`axt/axf`).

### Targeted decompilation (r2ghidra)

```bash
pdgj @sym.target_function   # pseudo-C as JSON
pdgj @sym.main
```

### Ghidra headless (large binaries)

When r2ghidra fails on a complex function — see `ghidra-headless.md`:

```bash
analyzeHeadless /tmp/ghidra_proj proj \
  -import binary \
  -overwrite \
  -processor ARM:LE:32:v7 \
  -postScript ExportDecompilation.java sym.target_function \
  -deleteProject
```

### Control flow analysis

```bash
afbj @sym.main            # basic blocks of the function
agCd @sym.main > callgraph.dot   # call graph (dot)
agfd @sym.main > cfg.dot         # control flow graph (dot)
```

### Recovering data structures

```bash
afvj @sym.main   # local variables
afvd @sym.main   # stack frame layout
adrj             # references to global data
```

## Analysis patterns

### Pattern: tracing network functions

```bash
axtj @sym.imp.socket
axtj @sym.imp.connect
axtj @sym.imp.send
axtj @sym.imp.recv
axtj @sym.imp.SSL_read
axtj @sym.imp.SSL_write

# Call chain
for func in $(aflj | jq -r '.[].name'); do
  axfj @$func | grep -q "socket\|connect" && echo $func
done
```

### Pattern: config file analysis

```bash
axtj @sym.imp.open
axtj @sym.imp.fopen

"/j /etc"
"/j .conf"
"/j .json"
```

### Pattern: identifying cryptography

```bash
axtj @sym.imp.EVP_EncryptInit
axtj @sym.imp.AES_encrypt
axtj @sym.imp.SHA256

# Hardcoded keys: strings of length 16/32 near crypto calls
izj | jq '.strings[] | select(.length == 16 or .length == 32)'
```

## r2 JSON command reference

| Command | Output | Why |
|---------|-------|-------|
| `aflj` | function list | code map |
| `axtj @addr` | xrefs TO the address | who uses this? |
| `axfj @addr` | xrefs FROM the address | what does this call? |
| `pdfj @addr` | disassembly | understand the instructions |
| `pdgj @addr` | decompilation | pseudo-C |
| `afbj @addr` | basic blocks | control flow |
| `izj` | strings | configs, URLs |
| `iij` | imports | external dependencies |
| `iEj` | exports | public interface |
| `afvj @addr` | variables | stack analysis |

Full reference — `r2-commands.md`.

## Output format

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

## Session journal entry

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

### Example entry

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

## Decision points

1. Critical functions identified? → ready for dynamic verification
2. Behavior unclear? → dynamic analysis for runtime observation
3. Cryptography found? → document the key handling
4. Anti-analysis patterns? → consider snippet emulation (Unicorn)

## Next phase

→ `dynamic-analysis.md` to verify the hypotheses by runtime observation
→ `synthesis.md` if the understanding is already sufficient
