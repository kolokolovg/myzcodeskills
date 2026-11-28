# Фаза 5: Синтез

Собрать всё собранное знание в действующий результат: провалидировать
гипотезы по evidences, выпустить структурированный отчёт с прослеживаемыми
находками.

## Процесс синтеза

### Шаг 1: обзор evidences

Собери всё из журнала сессии:

- **FACTS** из триажа (arch, ABI, зависимости, capabilities), статики
  (функции, xrefs, декомпиляция), динамики (syscalls, сеть, файлы)
- **HYPOTHESES** с подтверждающими/противоречащими evidences и статусами
- **QUESTIONS** оставшиеся: блокирующие и открытые

### Шаг 2: валидация гипотез

| Состояние evidences | Статус | Действие |
|---------------------|--------|---------|
| Сильная поддержка, нет противоречий | **Confirmed** | в выводы |
| Часть поддерживает, часть противоречит | **Uncertain** | задокументировать обе стороны |
| Сильные противоречия | **Refuted** | объяснить, почему неверно |
| Нет evidences ни туда, ни туда | **Unvalidated** | listed as unknown |

### Шаг 3: корреляция между фазами

Свяжи находки фаз друг с другом:

```
Static finding: Function at 0x8400 calls socket(), connect(), SSL_read()
Dynamic finding: connect() to 192.168.1.100:8443 observed
Strings found: "api.vendor.com/telemetry"

CORRELATED CONCLUSION:
Function 0x8400 is network initialization for telemetry submission
to api.vendor.com:8443 over TLS.
```

### Шаг 4: маппинг capabilities

Суммируй, что бинарник МОЖЕТ делать:

```markdown
## Capabilities

### Network
- [x] HTTP/HTTPS client (libcurl, libssl imports)
- [x] Custom TCP connections (socket/connect observed)
- [ ] Server functionality (no bind/listen/accept)

### File System
- [x] Read configuration (/etc/config.json accessed)
- [x] Write logs (/var/log/app.log)
- [ ] Execute other programs (no exec* calls)

### Cryptography
- [x] TLS encryption (SSL_* imports)
- [ ] Symmetric encryption (no AES/DES imports)
```

### Шаг 5: поведенческое резюме

Задокументируй наблюдаемое/выведенное поведение: последовательность старта,
поведение основного цикла, обработка ошибок.

## Шаблон отчёта

```markdown
# Binary Analysis Report

## Executive Summary

[2–3 предложения о том, что найдено]

## Artifact Information

| Property | Value |
|----------|-------|
| Filename | [name] |
| SHA256 | [hash] |
| Architecture | [arch] |
| Libc | [glibc/musl/uclibc] |
| Stripped | [yes/no] |
| Analysis Date | [date] |
| Analyst | [human + agent] |

## Identification

**File Type:** ELF [32/64]-bit [LSB/MSB] [executable/shared object]

**Purpose (Hypothesis):** [что, как мы считаем, делает бинарник]

**Confidence:** [High/Medium/Low] — [краткое обоснование]

## Capabilities Summary

### Confirmed Capabilities
- [Capability 1] - Evidence: [source]

### Potential Capabilities (Unverified)
- [Capability] - Reason: [почему подозреваем]

## Technical Findings

### Key Functions

| Address | Inferred Name | Purpose | Confidence |
|---------|---------------|---------|------------|
| 0x8400 | network_init | Initialize network connection | High |

### External Communications

| Destination | Port | Protocol | Purpose |
|-------------|------|----------|---------|
| api.vendor.com | 8443 | HTTPS | Telemetry submission |

### File System Access

| Path | Access | Purpose |
|------|--------|---------|
| /etc/config.json | Read | Configuration |

## Evidence Log

### Confirmed Hypotheses

**H1: Binary is a telemetry client**
- Status: CONFIRMED
- Supporting evidence:
  - Import of libcurl (HTTP client)
  - String "telemetry" found at 0x12340
  - connect() to api.vendor.com:8443 observed
- Contradicting evidence: None

### Refuted Hypotheses

**H2: Binary acts as server**
- Status: REFUTED
- Reason: No bind/listen/accept imports or calls observed

### Unresolved Questions

- Q1: What triggers telemetry submission? (Timing or event-based?)

## Recommendations

### For Security Review
- [ ] Verify TLS certificate validation
- [ ] Check for hardcoded credentials

### For Further Analysis
- [ ] Capture network traffic during execution

## Appendices

### A. Tool Outputs
[Обрезанные сырые выводы ключевых шагов]

### B. Timeline
[Хронология шагов анализа]

### C. File Hashes
[SHA256 всех проанализированных файлов]
```

## Калибровка уверенности

| Уровень | Значение | Требуемые evidences |
|---------|----------|---------------------|
| **High** | почти наверняка | несколько независимых источников |
| **Medium** | вероятно | есть evidences, нет противоречий |
| **Low** | возможно | ограниченные evidences |
| **Speculative** | догадка | по паттернам, без прямых evidences |

## Чек-лист качества отчёта

- [ ] У каждой гипотезы явный статус (confirmed/refuted/uncertain)
- [ ] У каждого вывода прослеживаемое evidence
- [ ] Оставшиеся неизвестные задокументированы
- [ ] Технические детали точны (адреса, имена)
- [ ] Спекуляции не выдаются за факты
- [ ] Рекомендации выполнимы

## Форматы выхода

- **Markdown** — для человека (шаблон выше)
- **JSON** — для инструментов/БД:

```json
{
  "artifact": { "sha256": "...", "arch": "arm" },
  "conclusions": [
    {
      "statement": "Binary is telemetry client",
      "confidence": 0.9,
      "evidence": ["fact_001", "fact_012", "obs_003"]
    }
  ],
  "capabilities": { "network_client": true, "network_server": false },
  "open_questions": ["Q1: Trigger mechanism"]
}
```

- **STIX/TAXII** — для threat intelligence, если бинарник потенциально
  вредоносный:

```json
{
  "type": "malware",
  "spec_version": "2.1",
  "id": "malware--...",
  "name": "telemetry-client",
  "malware_types": ["spyware"],
  "capabilities": ["exfiltrates-data"],
  "implementation_languages": ["c"]
}
```

## Запись в журнал сессии (финальная)

```
[BINARY-RE:synthesis] {filename} (sha256: {hash})
Analysis completed: {date}
Phases completed: {triage|static|dynamic|synthesis}

=== FINAL CONCLUSIONS ===

Primary purpose: {what binary does}
Confidence: {HIGH|MEDIUM|LOW}

Confirmed hypotheses:
  CONFIRMED: {hypothesis} (evidence: {facts})

Refuted hypotheses:
  REFUTED: {hypothesis} (reason: {contradicting evidence})

Key capabilities:
  - {capability}: {evidence summary}

Security findings:
  {CRITICAL|HIGH|MEDIUM|LOW}: {finding} (location: {addr/function})

Remaining unknowns:
  UNRESOLVED: {question}

=== EVIDENCE INDEX ===
Facts: {count} recorded across phases
Hypotheses: {confirmed}/{total}
Questions: {answered}/{total}
```

После синтеза: заархивируй артефакты анализа, при необходимости передай
отчёт, зафиксируй lessons learned.
