-- Oracle 12c. Manual use only in a permitted, dedicated test session.
-- No connection, credentials, grants, index creation or session-wide optimizer changes.
-- Single-use statement id for this example. Change both occurrences on reuse.
-- EXPLAIN PLAN writes to the existing session PLAN_TABLE.
SET LINESIZE 240
SET PAGESIZE 500
SET LONG 100000
SET SERVEROUTPUT OFF

EXPLAIN PLAN SET STATEMENT_ID = 'SQLMVP_DAY_01' FOR
WITH sample_dates (d) AS (
  SELECT DATE '2024-02-29' FROM dual UNION ALL
  SELECT DATE '2024-03-01' - 1/86400 FROM dual UNION ALL
  SELECT DATE '2024-03-01' FROM dual UNION ALL
  SELECT CAST(NULL AS DATE) FROM dual
)
SELECT COUNT(*) AS n FROM sample_dates WHERE TRUNC(d) = DATE '2024-02-29';

SELECT * FROM TABLE(DBMS_XPLAN.DISPLAY('PLAN_TABLE','SQLMVP_DAY_01','TYPICAL +PREDICATE'));

-- A and B should each return one row with N = 2.
-- Fully fetch each result. Nothing may run between each SELECT and DISPLAY_CURSOR.
WITH sample_dates (d) AS (
  SELECT DATE '2024-02-29' FROM dual UNION ALL
  SELECT DATE '2024-03-01' - 1/86400 FROM dual UNION ALL
  SELECT DATE '2024-03-01' FROM dual UNION ALL
  SELECT CAST(NULL AS DATE) FROM dual
)
SELECT /*+ gather_plan_statistics */ COUNT(*) AS n
FROM sample_dates WHERE TRUNC(d) = DATE '2024-02-29';

SELECT * FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR(NULL,NULL,'ALLSTATS LAST +PREDICATE'));

WITH sample_dates (d) AS (
  SELECT DATE '2024-02-29' FROM dual UNION ALL
  SELECT DATE '2024-03-01' - 1/86400 FROM dual UNION ALL
  SELECT DATE '2024-03-01' FROM dual UNION ALL
  SELECT CAST(NULL AS DATE) FROM dual
)
SELECT /*+ gather_plan_statistics */ COUNT(*) AS n
FROM sample_dates WHERE d >= DATE '2024-02-29' AND d < DATE '2024-03-01';

SELECT * FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR(NULL,NULL,'ALLSTATS LAST +PREDICATE'));
