-- Only in a NEW disposable account SQLMVP_LAB in an isolated Oracle 12c test database.
-- DDL implicitly commits. Never run in a shared or production session.
WHENEVER OSERROR EXIT FAILURE ROLLBACK
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
DECLARE
  n NUMBER;
BEGIN
  IF USER <> 'SQLMVP_LAB' OR SYS_CONTEXT('USERENV','CURRENT_SCHEMA') <> 'SQLMVP_LAB' THEN
    RAISE_APPLICATION_ERROR(-20010,'Wrong test schema');
  END IF;
  SELECT COUNT(*) INTO n FROM user_objects;
  IF n <> 0 THEN RAISE_APPLICATION_ERROR(-20011,'Expected empty schema'); END IF;
END;
/
CREATE TABLE mvp_orders (id NUMBER, cid NUMBER, d DATE, amount NUMBER(10,2), tag VARCHAR2(12));
CREATE TABLE mvp_clients (cid NUMBER, city VARCHAR2(12));
INSERT ALL
 INTO mvp_orders VALUES(1,10,DATE '2024-02-28'-1/86400,1,'A')
 INTO mvp_orders VALUES(2,10,DATE '2024-02-28',NULL,'')
 INTO mvp_orders VALUES(3,20,DATE '2024-02-29'+0.5,2.50,'B')
 INTO mvp_orders VALUES(4,30,DATE '2024-03-01'-1/86400,0,NULL)
 INTO mvp_orders VALUES(5,NULL,DATE '2024-03-01',2.50,'C')
 INTO mvp_orders VALUES(6,20,NULL,NULL,'D')
SELECT 1 FROM dual;
INSERT ALL
 INTO mvp_clients VALUES(10,'A')
 INTO mvp_clients VALUES(10,'A')
 INTO mvp_clients VALUES(20,'B')
 INTO mvp_clients VALUES(NULL,'C')
SELECT 1 FROM dual;
COMMIT;
