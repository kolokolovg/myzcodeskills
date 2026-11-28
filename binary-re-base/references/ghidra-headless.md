# Ghidra headless: руководство

`analyzeHeadless` даёт анализ и декомпиляцию из командной строки без GUI —
основа автоматизированных пайплайнов и агентного анализа.

## Базовое использование

```bash
analyzeHeadless <project_location> <project_name> [options]
```

### Минимальный пример

```bash
# проанализировать и сразу удалить проект
analyzeHeadless /tmp/ghidra_proj proj \
  -import binary \
  -overwrite \
  -deleteProject
```

### С явным процессором

```bash
analyzeHeadless /tmp/ghidra_proj proj \
  -import binary \
  -overwrite \
  -processor ARM:LE:32:v7 \
  -deleteProject
```

## Строки процессоров

| Архитектура | Processor String |
|--------------|------------------|
| ARM 32-bit (v7) | `ARM:LE:32:v7` |
| ARM 32-bit (Cortex) | `ARM:LE:32:Cortex` |
| ARM 64-bit (v8) | `AARCH64:LE:64:v8A` |
| x86 32-bit | `x86:LE:32:default` |
| x86-64 | `x86:LE:64:default` |
| MIPS 32 LE / BE | `MIPS:LE:32:default` / `MIPS:BE:32:default` |
| MIPS 64 LE | `MIPS:LE:64:default` |
| PowerPC 32 BE | `PowerPC:BE:32:default` |

Без `-processor` Ghidra определит архитектуру автоматически — используй
авто-детект, если не уверен.

## Запуск скриптов

```bash
# postScript — после анализа
analyzeHeadless /tmp/proj proj \
  -import binary -overwrite \
  -scriptPath /path/to/scripts \
  -postScript MyScript.java arg1 arg2 \
  -deleteProject

# preScript — до анализа
analyzeHeadless /tmp/proj proj \
  -import binary -overwrite \
  -preScript SetupScript.java \
  -postScript AnalyzeScript.java \
  -deleteProject
```

## Полезные скрипты экспорта

### Экспорт функций в JSON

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

### Экспорт декомпиляции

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
        // попробовать как адрес
        try {
            return fm.getFunctionAt(currentProgram.getAddressFactory()
                .getAddress(name));
        } catch (Exception e) {
            return null;
        }
    }
}
```

### Экспорт строк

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

### Экспорт кросс-ссылок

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

## Опции командной строки

| Опция | Описание |
|-------|----------|
| `-import <file>` | импортировать файл |
| `-overwrite` | перезаписать проект |
| `-deleteProject` | удалить проект по завершении |
| `-noanalysis` | пропустить авто-анализ |
| `-processor <spec>` | процессор/архитектура |
| `-scriptPath <dir>` | каталог со скриптами |
| `-preScript` / `-postScript` | скрипты до/после анализа |
| `-max-cpu <N>` | максимум ядер |
| `-analysisTimeoutPerFile <secs>` | таймаут анализа |

## Память

```bash
# в скрипте analyzeHeadless:
MAXMEM=4G

# или через окружение:
export _JAVA_OPTIONS="-Xmx4g"
```

## Захват вывода

Ghidra печатает в stdout; для парсинга:

```bash
analyzeHeadless /tmp/proj proj \
  -import binary \
  -postScript ExportFunctions.java \
  -deleteProject 2>/dev/null | tail -1 > functions.json
```

## Ошибки

| Ошибка | Причина | Решение |
|--------|---------|---------|
| `Unable to determine language` | неизвестная арх | задать `-processor` |
| `OutOfMemoryError` | heap | увеличить MAXMEM |
| `Analysis timeout` | сложный бинарник | `-analysisTimeoutPerFile` |
| `Script not found` | путь | проверить `-scriptPath` |

Дебаг: добавь `-log /tmp/ghidra.log`.

## Совместно с r2

Ghidra — когда r2ghidra не справляется:

```bash
# сначала r2
r2 -q -c 'pdgj @sym.complex_func' binary

# если вывод плох — Ghidra
analyzeHeadless /tmp/proj proj \
  -import binary \
  -processor ARM:LE:32:v7 \
  -postScript ExportDecompilation.java sym.complex_func \
  -deleteProject 2>/dev/null | tail -1
```

## Батч-обработка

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
