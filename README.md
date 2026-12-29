# SQL Optimizer

**Offline Oracle SQL review and execution-plan workbench.** It helps investigate a query before changing it, using text, schema metadata and pasted DBMS_XPLAN output. No cloud AI, database login, telemetry or arbitrary query execution.

[Русский README](README.ru.md) · [Windows source (V32)](windows/Program.cs) · [Windows build guide (Russian)](windows/Build-Windows-RU.txt)

## Choose an edition

| Python/browser workbench | Windows C# (V32) |
| --- | --- |
| SQLGlot-based static review, schema import, guarded alternatives, plan comparison, generated verification text, fixed synthetic DuckDB demonstrations | Single-file WinForms application; static Oracle SQL hints, pasted CSV metadata, guarded TRUNC date-range candidate, plan comparison, generated verification text and a complete synthetic tutorial |
| Python 3.12; SQLGlot and DuckDB; local browser | Visual Studio 2022, C# 7.3, .NET Framework 4.8; no NuGet or Python required |

The C# edition is a compact independent implementation, not full parity with the Python workbench. The interface and detailed explanations are currently in Russian. The canonical C# source is windows/Program.cs; earlier snapshots are preserved in Git history.

## Windows (C#)

1. In Visual Studio 2022, create **Windows Forms App (.NET Framework)** (C#), target **.NET Framework 4.8**, name it `SqlOptimizerOffline`. The .NET desktop development workload and the 4.8 targeting pack must already be installed or installed through an approved channel.
2. Replace the entire `Program.cs` with [the supplied complete text](windows/Program.cs).
3. Choose Release / Any CPU and build with Ctrl+Shift+B. The project creates `bin/Release/SqlOptimizerOffline.exe`.
4. Open the synthetic tutorial and run the built-in checks. See [the full guide](windows/Build-Windows-RU.txt).

The Windows CI job builds the canonical source targeting C# 7.3 and Framework 4.8 and runs the built-in core tests. **Windows GUI execution and Oracle 12c execution have not yet been verified.** No prebuilt EXE is shipped here. Obtain approval before using this tool in a managed work environment.

## macOS / Python

From the cloned source directory, with approved access to the pinned dependencies:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
.venv/bin/python -B -m optimizer.server
```

Open <http://127.0.0.1:8765/>. Stop with Ctrl+C. See [START.md](START.md) for the Mac launchers and offline package preparation. The browser workbench binds to loopback only; do not expose it on a network. Dependency installation may need network or a pre-approved offline wheel directory; the application does not use a remote AI/DB service.

```sh
.venv/bin/python -m unittest discover -s tests -q
node tests/ui.cjs
node tests/report.cjs
node tests/pilot.cjs
node tests/races.cjs
node tests/layout.cjs
```

See the CI workflow for current Python, JavaScript and Windows core checks. Tests and synthetic data are included. The fixed DuckDB examples illustrate why apparently faster SQL can change results; these are **not Oracle performance measurements**. Review [Oracle caveats](docs/oracle.md) and [the synthetic Oracle lab](docs/oracle-lab/README.md).

## What the tool does not promise

- It does not derive actual Oracle execution plans or prove query equivalence from text alone.
- It does not execute user SQL, connect to a database or automatically change database objects.
- Suggested rewrites are conservative hypotheses; NULLs, duplicates, types, settings, privileges and real workload can change behavior. Validate on a permitted isolated test environment. A comparison on one snapshot is not a universal proof or performance guarantee.
- Keep proprietary queries, credentials, plans, and data out of issues, pull requests and public examples. Use only synthetic examples; respect workplace IT policies.

## Contributing

Report a reproducible issue with a small synthetic SQL / plan example, expected result and observed result. Improvements to accuracy, usability and independently reproducible Oracle 12c cases are welcome. A failing example is valuable even without a patch.

Source code is MIT-licensed. SQLGlot and DuckDB are separate dependencies with their own licenses; no third-party binaries are bundled.


Schema review: OWNER-qualified names match exactly; an unqualified name prefers an explicitly supplied exact key; otherwise its basename must be unique. Confirm CURRENT_SCHEMA and synonyms yourself. The dictionary export includes KEY_SIZE; only complete, enabled, validated, non-deferrable PK/UK constraints count as unique. Older incomplete exports do not certify uniqueness. TRUNC alternatives warn about functional indexes. See [historical synthetic measurements](docs/measurements.md).

Conservative coverage: LEFT JOIN null-rejection hints do not infer general function behavior (including UPPER, SUBSTR, TO_CHAR, REGEXP_LIKE), arithmetic expressions, or OR branches. Disconnected-source detection applies to direct comma/CROSS sources; explicit JOIN ... ON 1=1 is not covered. Absence of a warning is not evidence of safety. Real Oracle 12c execution of dictionary.sql and the generated comparison scripts, and launching the Windows GUI, remain unverified. Next validation: the synthetic Oracle lab, dictionary export, and one generated bag-comparison script.


Plan import and evidence export recognize compact decimal counters K, M, G, T, P, E (1000-based, case-insensitive). Python and the evidence exporter retain the existing unitless decimal syntax; Windows keeps its stricter rule that unitless counters must be integers. Mantissas are bounded to 20 characters; malformed values are rejected. Original counter text is preserved; ratios and UI values are approximate IEEE-754 numbers, not exact integer arithmetic. Buffer deltas are subtracted in decimal before conversion, so small differences at large magnitudes are not lost. Verification SQL accepts only supported unquoted identifiers. Reserved names such as COMMENT, SIZE, and ACCESS or quoted identifiers require manual comparison; names are never silently quoted. See [Oracle SQL reserved words](https://docs.oracle.com/en/database/oracle/oracle-database/12.2/sqlrf/Oracle-SQL-Reserved-Words.html).
