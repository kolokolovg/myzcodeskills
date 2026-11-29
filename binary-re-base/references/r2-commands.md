# radare2 command reference (optimized for LLMs)

Most r2 commands are built on patterns: the base is `afl` (analyze function
list); JSON output — the `j` suffix (`aflj`); quiet — the `q` suffix (`aflq`);
at an address — `@` (`afl @addr`).

**Always prefer the `j` suffix** — deterministic parsing, jq filtering,
fewer hallucinations, stable across r2 versions.

## Analysis commands

### Initialization

| Command | Purpose | When |
|---------|-----------|-------|
| `aa` | basic analysis of everything | by default |
| `aaa` | + auto-names | small binaries (<500KB) |
| `aaaa` | full analysis | only very small ones |
| `aac` | function call analysis | after `aa`, more references |
| `aar` | data reference analysis | data references |

Best principle: start with `aa`, add as needed.

### Function analysis

| Command | Output | Description |
|---------|-------|----------|
| `afl` | text | list of all functions |
| `aflj` | JSON | functions as a JSON array |
| `afll` | text | detailed list |
| `afi @addr` | text | function information |
| `afij @addr` | JSON | the same as JSON |
| `afn name @addr` | — | rename a function |
| `afs @addr` | text | function signature |

### Cross-references

| Command | Output | Description |
|---------|-------|----------|
| `axt @addr` | text | xrefs TO the address (who uses it?) |
| `axtj @addr` | JSON | xrefs TO as JSON |
| `axf @addr` | text | xrefs FROM the address (whom does it call?) |
| `axfj @addr` | JSON | xrefs FROM as JSON |

### Variables and arguments

| Command | Output | Description |
|---------|-------|----------|
| `afv @addr` | text | function variables |
| `afvj @addr` | JSON | variables as JSON |
| `afvn old new` | — | rename a variable |
| `afvt var type` | — | set a variable type |

## Information commands

### Binary metadata

| Command | Output | Description |
|---------|-------|----------|
| `i` / `ij` | text/JSON | file summary |
| `iI` / `iIj` | text/JSON | binary information |
| `ie` / `iej` | text/JSON | entry points |
| `iM` | text | main address |

### Imports and exports

| Command | Output | Description |
|---------|-------|----------|
| `ii` / `iij` | text/JSON | imports |
| `iE` / `iEj` | text/JSON | exports |
| `il` / `ilj` | text/JSON | libraries |

### Symbols and sections

| Command | Output | Description |
|---------|-------|----------|
| `is` / `isj` | text/JSON | symbols |
| `iS` / `iSj` | text/JSON | sections |

### Strings

| Command | Output | Description |
|---------|-------|----------|
| `iz` / `izj` | text/JSON | strings in data sections |
| `izz` / `izzj` | text/JSON | all strings (including code) |

## Disassembly

| Command | Output | Description |
|---------|-------|----------|
| `pd N` / `pdj N` | text/JSON | N instructions |
| `pdf @addr` / `pdfj @addr` | text/JSON | function disassembly |
| `pdr @addr` | text | recursive disassembly |

### Decompilation (r2ghidra)

| Command | Output | Description |
|---------|-------|----------|
| `pdg @addr` | text | function decompilation (pseudo-C) |
| `pdgj @addr` | JSON | decompilation as JSON |
| `pdga @addr` | text | decompilation + assembly |

### Printing data

| Command | Output | Description |
|---------|-------|----------|
| `px N` / `pxj N` | hex/JSON | N bytes |
| `ps @addr` / `psj @addr` | text/JSON | string at the address |

## Search

| Command | Description |
|---------|----------|
| `/ string` | string search |
| `/j string` | search with JSON output |
| `/x AABB` / `/xj AABB` | hex byte search |
| `/R opcode` / `/Rj opcode` | ROP gadget search |
| `iz~pattern` | string filter |

## Navigation (seek)

| Command | Description |
|---------|----------|
| `s addr` | go to an address |
| `s sym.main` | go to a symbol |
| `s+N` / `s-N` | forward/back N bytes |
| `sr reg` | go to a register value |

## Graphs

| Command | Output | Description |
|---------|-------|----------|
| `agf` | ASCII | function graph |
| `agfd @addr` | DOT | function graph (dot) |
| `agC` / `agCd` | ASCII/DOT | call graph |
| `VV` | visual | visual graph mode |

## Configuration

```bash
e anal.timeout=120       # analysis timeout, sec
e anal.maxsize=67108864  # max function size (64MB)
e scr.color=false        # no colors (for parsing)
e cfg.json.num=true      # numbers in JSON

# Architecture, if auto-detection failed:
e asm.arch=arm
e asm.bits=32

e?anal              # list of analysis settings
```

## Iteration and scripting

| Syntax | Description |
|-----------|----------|
| `cmd @addr` | execute at an address |
| `cmd @@=addr1 addr2` | at several addresses |
| `cmd @@f` | over all functions |
| `cmd @@s:string` | over all string matches |
| `cmd @@hit*` | over all search hits |
| `cmd1;cmd2` | sequentially |
| `cmd1 && cmd2` | the second one if the first succeeds |
| `.cmd` | interpret the output as commands |
| `!shell_cmd` | shell command |

## JSON output examples

### Function list

```json
[
  {
    "offset": 33792, "name": "main", "size": 256,
    "cc": 5, "nbbs": 8, "edges": 10, "ebbs": 2
  }
]
```

### Cross-references

```json
[
  {
    "from": 33812, "type": "CALL",
    "opcode": "bl sym.imp.printf", "fcn_name": "main"
  }
]
```

### Strings

```json
{
  "strings": [
    {
      "vaddr": 36864, "paddr": 4096, "ordinal": 1, "size": 12,
      "length": 11, "section": ".rodata", "type": "ascii",
      "string": "Hello World"
    }
  ]
}
```

## Typical workflows

### Find the key functions

```bash
aa
aflj | jq 'length'
aflj | jq '.[] | select(.name | contains("main"))'
axtj @sym.imp.connect     # who calls connect()?
```

### Trace the use of a string

```bash
izj | jq '.strings[] | select(.string | contains("password"))'
# note the vaddr
axtj @0xVADDR
```

### Dissect a specific function

```bash
s sym.target_function
pdf        # disassembly
pdg        # decompilation
afv        # local variables
axf        # whom it calls
```

## Batch mode

```bash
r2 -q -c 'aflj' binary                      # one command
r2 -q -c 'aa; aflj; izj' binary             # several
r2 -q -e anal.timeout=60 -c 'aa; aflj' binary  # with a timeout
r2 -q0 -c 'aa; aflj' binary                 # quiet, no banner
```
