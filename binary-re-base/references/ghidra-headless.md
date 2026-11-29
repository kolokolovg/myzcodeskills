# Ghidra headless: guide

`analyzeHeadless` gives analysis and decompilation from the command line
without a GUI — the basis for automated pipelines and agent-driven analysis.

## Basic usage

```bash
analyzeHeadless <project_location> <project_name> [options]
```

### Minimal example

```bash
# analyze and delete the project right away
analyzeHeadless /tmp/ghidra_proj proj \
  -import binary \
  -overwrite \
  -deleteProject
```

### With an explicit processor

```bash
analyzeHeadless /tmp/ghidra_proj proj \
  -import binary \
  -overwrite \
  -processor ARM:LE:32:v7 \
  -deleteProject
```

## Processor strings

| Architecture | Processor String |
|--------------|------------------|
| ARM 32-bit (v7) | `ARM:LE:32:v7` |
| ARM 32-bit (Cortex) | `ARM:LE:32:Cortex` |
| ARM 64-bit (v8) | `AARCH64:LE:64:v8A` |
| x86 32-bit | `x86:LE:32:default` |
| x86-64 | `x86:LE:64:default` |
| MIPS 32 LE / BE | `MIPS:LE:32:default` / `MIPS:BE:32:default` |
| MIPS 64 LE | `MIPS:LE:64:default` |
| PowerPC 32 BE | `PowerPC:BE:32:default` |

Without `-processor` Ghidra detects the architecture automatically — use
auto-detection if you are not sure.

## Running scripts

```bash
# postScript — after the analysis
analyzeHeadless /tmp/proj proj \
  -import binary -overwrite \
  -scriptPath /path/to/scripts \
  -postScript MyScript.java arg1 arg2 \
  -deleteProject

# preScript — before the analysis
analyzeHeadless /tmp/proj proj \
  -import binary -overwrite \
  -preScript SetupScript.java \
  -postScript AnalyzeScript.java \
  -deleteProject
```

## Useful export scripts

### Exporting functions to JSON

**ExportFunctions.java:**
```java
// @category Analysis
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import com.google.gson.*;

public class ExportFunctions extends GhidraScript {
    @Override
    public void run() throws Exception {
        JsonArray functions = new JsonArray();
        FunctionIterator iter = currentProgram.getFunctionManager().getFunctions(true);

        while (iter.hasNext()) {
            Function func = iter.next();
            JsonObject obj = new JsonObject();
            obj.addProperty("name", func.getName());
            obj.addProperty("address", func.getEntryPoint().toString());
            obj.addProperty("size", func.getBody().getNumAddresses());
            functions.add(obj);
        }

        println(new Gson().toJson(functions));
    }
}
```

### Exporting decompilation

**ExportDecompilation.java:**
```java
// @category Analysis
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;

public class ExportDecompilation extends GhidraScript {
    @Override
    public void run() throws Exception {
        String funcName = getScriptArgs()[0];
        Function func = getFunction(funcName);

        if (func == null) {
            printerr("Function not found: " + funcName);
            return;
        }

        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);

        DecompileResults results = decomp.decompileFunction(func, 60, monitor);
        if (results.decompileCompleted()) {
            println(results.getDecompiledFunction().getC());
        } else {
            printerr("Decompilation failed");
        }

        decomp.dispose();
    }

    private Function getFunction(String name) {
        FunctionManager fm = currentProgram.getFunctionManager();
        for (Function f : fm.getFunctions(true)) {
            if (f.getName().equals(name)) return f;
        }
        // try it as an address
        try {
            return fm.getFunctionAt(currentProgram.getAddressFactory()
                .getAddress(name));
        } catch (Exception e) {
            return null;
        }
    }
}
```

### Exporting strings

**ExportStrings.java:**
```java
// @category Analysis
import ghidra.app.script.GhidraScript;
import ghidra.program.model.data.*;
import ghidra.program.model.listing.*;
import com.google.gson.*;

public class ExportStrings extends GhidraScript {
    @Override
    public void run() throws Exception {
        JsonArray strings = new JsonArray();
        DataIterator iter = currentProgram.getListing().getDefinedData(true);

        while (iter.hasNext()) {
            Data data = iter.next();
            if (data.hasStringValue()) {
                JsonObject obj = new JsonObject();
                obj.addProperty("address", data.getAddress().toString());
                obj.addProperty("value", data.getValue().toString());
                strings.add(obj);
            }
        }

        println(new Gson().toJson(strings));
    }
}
```

### Exporting cross-references

**ExportXrefs.java:**
```java
// @category Analysis
import ghidra.app.script.GhidraScript;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import com.google.gson.*;

public class ExportXrefs extends GhidraScript {
    @Override
    public void run() throws Exception {
        String targetAddr = getScriptArgs()[0];
        Address addr = currentProgram.getAddressFactory().getAddress(targetAddr);

        JsonArray xrefs = new JsonArray();
        ReferenceManager refMgr = currentProgram.getReferenceManager();

        for (Reference ref : refMgr.getReferencesTo(addr)) {
            JsonObject obj = new JsonObject();
            obj.addProperty("from", ref.getFromAddress().toString());
            obj.addProperty("type", ref.getReferenceType().toString());
            xrefs.add(obj);
        }

        println(new Gson().toJson(xrefs));
    }
}
```

## Command-line options

| Option | Description |
|-------|----------|
| `-import <file>` | file to import |
| `-overwrite` | overwrite the project |
| `-deleteProject` | delete the project on completion |
| `-noanalysis` | skip auto-analysis |
| `-processor <spec>` | processor/architecture |
| `-scriptPath <dir>` | directory with scripts |
| `-preScript` / `-postScript` | scripts before/after the analysis |
| `-max-cpu <N>` | maximum number of cores |
| `-analysisTimeoutPerFile <secs>` | analysis timeout |

## Memory

```bash
# in the analyzeHeadless script:
MAXMEM=4G

# or via the environment:
export _JAVA_OPTIONS="-Xmx4g"
```

## Capturing output

Ghidra prints to stdout; for parsing:

```bash
analyzeHeadless /tmp/proj proj \
  -import binary \
  -postScript ExportFunctions.java \
  -deleteProject 2>/dev/null | tail -1 > functions.json
```

## Errors

| Error | Cause | Solution |
|--------|---------|---------|
| `Unable to determine language` | unknown arch | specify `-processor` |
| `OutOfMemoryError` | heap | increase MAXMEM |
| `Analysis timeout` | complex binary | `-analysisTimeoutPerFile` |
| `Script not found` | path | check `-scriptPath` |

Debugging: add `-log /tmp/ghidra.log`.

## Together with r2

Ghidra — when r2ghidra does not cope:

```bash
# r2 first
r2 -q -c 'pdgj @sym.complex_func' binary

# if the output is poor — Ghidra
analyzeHeadless /tmp/proj proj \
  -import binary \
  -processor ARM:LE:32:v7 \
  -postScript ExportDecompilation.java sym.complex_func \
  -deleteProject 2>/dev/null | tail -1
```

## Batch processing

```bash
for bin in binaries/*; do
  echo "Processing $bin"
  analyzeHeadless /tmp/proj proj \
    -import "$bin" \
    -overwrite \
    -postScript ExportFunctions.java \
    -deleteProject 2>/dev/null | tail -1 > "${bin}.json"
done
```
