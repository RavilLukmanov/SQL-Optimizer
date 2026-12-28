# Historical synthetic measurements

These are development records, not Oracle measurements or a performance guarantee.
They contain synthetic cases only. The original public snapshot preserves the code
and tests associated with them (Git commit 88cb9f2).
- results*.json: early fixed synthetic DuckDB examples, row equality and timings.
- xplan-v*.json: synthetic DBMS_XPLAN parser/comparison cases.
- v10–v20 before/after/baseline: regression counts and guarded rewrite checks.
- v21-before/after: one macOS measurement of large synthetic plans and SQL.
  Compare only matching cases on the same host; hardware and versions matter.
- v15.md and v17.md: test/use walkthroughs.

To run the current tests use the README commands. Do not compare benchmark
numbers across machines, and do not publish actual workplace SQL or plans.
