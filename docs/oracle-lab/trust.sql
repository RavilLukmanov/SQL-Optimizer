-- Only in a new authorized SQLMVP_LAB session. No DDL or persistent data.
WHENEVER OSERROR EXIT FAILURE ROLLBACK
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
SET TRANSACTION READ ONLY;
BEGIN
  IF USER <> 'SQLMVP_LAB' OR SYS_CONTEXT('USERENV','CURRENT_SCHEMA') <> 'SQLMVP_LAB' THEN
    RAISE_APPLICATION_ERROR(-20010,'Wrong test schema');
  END IF;
END;
/
-- Expected 2 joined rows, 1 without the join. Distinct text keys collapse.
WITH f(n) AS (SELECT 1 FROM dual),
     r(c) AS (SELECT '1' FROM dual UNION ALL SELECT '01' FROM dual)
SELECT (SELECT COUNT(*) FROM f LEFT JOIN r ON r.c=f.n) AS joined_rows,
       (SELECT COUNT(*) FROM f) AS removed_rows
FROM dual;
-- Expected 0 for NOT IN, 1 for NOT EXISTS, 0 for NOT EXISTS with COUNT.
WITH f(n) AS (SELECT 2 FROM dual),
     r(k) AS (SELECT 1 FROM dual UNION ALL SELECT CAST(NULL AS NUMBER) FROM dual)
SELECT (SELECT COUNT(*) FROM f WHERE f.n NOT IN (SELECT r.k FROM r)) AS not_in_rows,
       (SELECT COUNT(*) FROM f WHERE NOT EXISTS (SELECT 1 FROM r WHERE r.k=f.n)) AS anti_rows,
       (SELECT COUNT(*) FROM f WHERE NOT EXISTS (SELECT COUNT(*) FROM r WHERE r.k=f.n)) AS count_rows
FROM dual;
-- Expected 2, 2, 1. Midnight of the next month and NULL are excluded.
WITH f(d) AS (
  SELECT DATE '2024-02-29' FROM dual UNION ALL
  SELECT DATE '2024-03-01'-1/86400 FROM dual UNION ALL
  SELECT DATE '2024-03-01' FROM dual UNION ALL
  SELECT CAST(NULL AS DATE) FROM dual)
SELECT COUNT(CASE WHEN TRUNC(d)=DATE '2024-02-29' THEN 1 END) AS by_day,
       COUNT(CASE WHEN d>=DATE '2024-02-29' AND d<DATE '2024-03-01' THEN 1 END) AS by_range,
       COUNT(CASE WHEN d=DATE '2024-02-29' THEN 1 END) AS midnight_only
FROM f;
ROLLBACK;
