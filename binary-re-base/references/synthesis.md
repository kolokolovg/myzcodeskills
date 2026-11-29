# Phase 5: Synthesis

Assemble all the collected knowledge into an actionable result: validate
the hypotheses against evidence, produce a structured report with traceable
findings.

## Synthesis process

### Step 1: evidence review

Collect everything from the session journal:

- **FACTS** from triage (arch, ABI, dependencies, capabilities), static
  analysis (functions, xrefs, decompilation), dynamic analysis (syscalls,
  network, files)
- **HYPOTHESES** with supporting/contradicting evidence and statuses
- **QUESTIONS** remaining: blocking and open

### Step 2: hypothesis validation

| Evidence state | Status | Action |
|---------------------|--------|---------|
| Strong support, no contradictions | **Confirmed** | into the conclusions |
| Partly supports, partly contradicts | **Uncertain** | document both sides |
| Strong contradictions | **Refuted** | explain why it is wrong |
| No evidence either way | **Unvalidated** | listed as unknown |

### Step 3: cross-phase correlation

Link the findings of the phases to each other:

```
Static finding: Function at 0x8400 calls socket(), connect(), SSL_read()
Dynamic finding: connect() to 192.168.1.100:8443 observed
Strings found: "api.vendor.com/telemetry"

CORRELATED CONCLUSION:
Function 0x8400 is network initialization for telemetry submission
to api.vendor.com:8443 over TLS.
```

### Step 4: capability mapping

Summarize what the binary CAN do:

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

### Step 5: behavior summary

Document the observed/inferred behavior: the startup sequence, the main
loop behavior, error handling.

## Report template

```markdown
# Binary Analysis Report

## Executive Summary

[2–3 sentences about what was found]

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

**Purpose (Hypothesis):** [what we believe the binary does]

**Confidence:** [High/Medium/Low] — [brief justification]

## Capabilities Summary

### Confirmed Capabilities
- [Capability 1] - Evidence: [source]

### Potential Capabilities (Unverified)
- [Capability] - Reason: [why we suspect it]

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
[Trimmed raw outputs of the key steps]

### B. Timeline
[Chronology of the analysis steps]

### C. File Hashes
[SHA256 of all analyzed files]
```

## Confidence calibration

| Level | Meaning | Evidence required |
|---------|----------|---------------------|
| **High** | almost certain | several independent sources |
| **Medium** | likely | evidence present, no contradictions |
| **Low** | possible | limited evidence |
| **Speculative** | a guess | based on patterns, no direct evidence |

## Report quality checklist

- [ ] Every hypothesis has an explicit status (confirmed/refuted/uncertain)
- [ ] Every conclusion has traceable evidence
- [ ] Remaining unknowns are documented
- [ ] Technical details are accurate (addresses, names)
- [ ] Speculation is not passed off as fact
- [ ] Recommendations are actionable

## Output formats

- **Markdown** — for humans (template above)
- **JSON** — for tools/databases:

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

- **STIX/TAXII** — for threat intelligence, if the binary is potentially
  malicious:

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

## Session journal entry (final)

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

After synthesis: archive the analysis artifacts, hand over the report if
needed, record the lessons learned.
