WHENEVER SQLERROR EXIT FAILURE ROLLBACK
BEGIN
  IF USER <> 'SQLMVP_LAB' OR SYS_CONTEXT('USERENV','CURRENT_SCHEMA') <> 'SQLMVP_LAB' THEN
    RAISE_APPLICATION_ERROR(-20010,'Wrong test schema');
  END IF;
END;
/
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
SET TRANSACTION READ ONLY;
-- Expected 6, 4, 4. Empty VARCHAR2 counts as NULL.
SELECT COUNT(*), COUNT(tag), COUNT(amount) FROM mvp_orders;
-- Expected 0 versus 2 (ids 4 and 5). NULL on both sides.
SELECT COUNT(*) FROM mvp_orders WHERE cid NOT IN (SELECT cid FROM mvp_clients);
SELECT COUNT(*) FROM mvp_orders o WHERE NOT EXISTS (SELECT 1 FROM mvp_clients c WHERE c.cid=o.cid);
-- Expected 6 vs 2 rows. Moving a filter changes outer join preservation.
SELECT COUNT(*) FROM mvp_orders o LEFT JOIN mvp_clients c ON c.cid=o.cid AND c.city='B';
SELECT COUNT(*) FROM mvp_orders o LEFT JOIN mvp_clients c ON c.cid=o.cid WHERE c.city='B';
-- Expected 3, 5. Ties resolved by unique fixture id.
SELECT id FROM mvp_orders ORDER BY amount DESC NULLS LAST, id FETCH FIRST 2 ROWS ONLY;
ROLLBACK;
