"""Generate text only. Narrow grammar, no arbitrary SQL interpolation."""
import re
import textwrap
from datetime import date

NAME = r'[A-Z][A-Z0-9_]{0,29}'
# Unquoted physical names only. Oracle 12.2 SQL Reserved Words:
# https://docs.oracle.com/en/database/oracle/oracle-database/12.2/sqlrf/Oracle-SQL-Reserved-Words.html
# Also exclude system expressions, structural keywords and generated aliases.
# Conservative rejection is safer than adding quotes to an invalid query.
RESERVED_NAMES = frozenset((
    'ACCESS ADD ALL ALTER AND ANY AS ASC AUDIT '
    'BETWEEN BY CHAR CHECK CLUSTER COLUMN COLUMN_VALUE COMMENT COMPRESS '
    'CONNECT CREATE CURRENT CURRENT_DATE CURRENT_TIMESTAMP CURRENT_USER CURRVAL DATE DBTIMEZONE '
    'DECIMAL DEFAULT DELETE DESC DISTINCT DROP ELSE EXCLUSIVE EXISTS '
    'FALSE FETCH FILE FIRST FLOAT FOR FROM FULL GRANT '
    'GROUP HAVING IDENTIFIED IMMEDIATE IN INCREMENT INDEX INITIAL INNER '
    'INSERT INTEGER INTERSECT INTO IS JOIN LEFT LEVEL LHS '
    'LIKE LOCALTIMESTAMP LOCK LONG MAXEXTENTS MINUS MLSLABEL MODE MODIFY '
    'NESTED_TABLE_ID NEXTVAL NOAUDIT NOCOMPRESS NOT NOWAIT NULL NULLIF NUMBER '
    'OF OFFLINE ON ONLINE ONLY OPTION OR ORDER PCTFREE '
    'PRIOR PUBLIC RAW RENAME RESOURCE REVOKE RHS RIGHT ROW '
    'ROWID ROWNUM ROWS SELECT SESSION SESSIONTIMEZONE SESSION_USER SET SHARE '
    'SIZE SMALLINT SQLMVP_A SQLMVP_B SQLMVP_N SQLMVP_POS START SUCCESSFUL SYNONYM '
    'SYSDATE SYSTIMESTAMP TABLE THEN TO TRIGGER TRUE TRUNC UID '
    'UNION UNIQUE UPDATE USER VALIDATE VALUES VARCHAR VARCHAR2 VIEW '
    'WHENEVER WHERE WITH '
).split())
VALUE = r"(?:DATE +'[0-9]{4}-[0-9]{2}-[0-9]{2}'|[0-9]{1,15})"
TERM = rf"(?:TRUNC *\( *{NAME} *\)|{NAME}) *(?:(?:<=|>=|<>|=|<|>) *{VALUE}|IS +(?:NOT +)?NULL)"
QUERY = re.compile(rf"SELECT +({NAME}(?: *, *{NAME})*) +FROM +({NAME}(?:\.{NAME})?)"
                   rf"(?: +WHERE +\(? *{TERM}(?: +AND +{TERM})* *\)?)?"
                   rf"(?: +ORDER +BY +({NAME}(?: *, *{NAME})*) +FETCH +FIRST +([1-9][0-9]{{0,5}}) +ROWS +ONLY)?")
DENY = "Допустим один SELECT простых колонок из тестовой таблицы. Параметры, агрегаты и выражения требуют ручной сверки. Проверьте WHERE, скобки и полный порядок TOP-N."


def simple(raw):
    if not raw.isascii():
        raise ValueError(DENY)
    sql = ' '.join(raw.upper().split())
    m = QUERY.fullmatch(sql)
    if not m or sql.count('(')!=sql.count(')'):
        raise ValueError(DENY)
    cols,table,order,limit = m.groups()
    names = cols.replace(' ','').split(',')
    if len(set(names))!=len(names) or len(names)>50 or (order and set(order.replace(' ','').split(','))!=set(names)):
        raise ValueError(DENY)
    ordering = order.replace(' ', '').split(',') if order else []
    if len(ordering) != len(set(ordering)):
        raise ValueError("Повтор колонок ORDER BY. Укажите полный порядок без повторений.")
    identifiers = names + table.split('.') + ordering
    for term in re.finditer(TERM, sql.split(' WHERE ', 1)[-1] if ' WHERE ' in sql else ''):
        identifiers.append(re.match(rf'(?:TRUNC *[(] *)?({NAME})', term[0])[1])
    for name in identifiers:
        identifier(name)
    if set(re.findall(NAME,sql)) & set('SYSDATE SYSTIMESTAMP CURRENT_DATE CURRENT_TIMESTAMP LOCALTIMESTAMP USER UID ROWNUM ROWID NEXTVAL CURRVAL LEVEL SESSIONTIMEZONE DBTIMEZONE NULLIF SQLMVP_N'.split()):
        raise ValueError(DENY)
    for d in re.findall("'([^']+)'",sql):
        date.fromisoformat(d)
    return sql,names,table,limit,ordering


QUAL = rf"{NAME}\.{NAME}"
PROJECTION = rf"{QUAL}(?: *, *{QUAL})*"
TABLE = rf"{NAME}(?:\.{NAME})?"
JOIN = re.compile(rf"SELECT ({PROJECTION}) FROM ({TABLE}) ({NAME}) INNER JOIN ({TABLE}) ({NAME}) ON (.+)")
CTE = re.compile(rf"WITH ({NAME}) AS *\((SELECT .+)\) SELECT ({PROJECTION}) FROM ({NAME})")


def identifier(value):
    if not re.fullmatch(NAME, value) or value in RESERVED_NAMES:
        raise ValueError("Зарезервированный идентификатор или системное выражение. Нужна ручная сверка без автоматического изменения кавычек.")


def projection(raw, aliases):
    cols = []
    for field in raw.split(','):
        owner, col = field.strip().split('.')
        if owner not in aliases:
            raise ValueError("Неизвестный алиас в проекции.")
        identifier(col)
        cols.append(col)
    if len(cols)>50 or len(set(cols)) != len(cols):
        raise ValueError("Нужны разные имена выходных колонок, не более 50.")
    return cols


def parse(raw, side):
    if not raw.isascii() or len(raw)>3000:
        raise ValueError("Скрипт ограничен 3000 символами ASCII на версию.")
    sql = ' '.join(raw.upper().split())
    if sql.startswith('WITH '):
        m = CTE.fullmatch(sql)
        if not m:
            raise ValueError("Поддержан один WITH q AS (простой SELECT) SELECT q.поле FROM q.")
        alias, body, fields, source = m.groups()
        identifier(alias)
        inner, available, table, limit, _ = simple(body)
        cols = projection(fields, {alias})
        if alias != source or alias == table or limit or not set(cols) <= set(available):
            raise ValueError("CTE должен быть нерекурсивным, без TOP-N, с явно выведенными колонками.")
        # Oracle 12c does not allow nested WITH. Lift both independent CTEs.
        label = 'SQLMVP_'+side
        return sql, cols, table, None, [], f"{label} AS ({inner}), ", f"SELECT {fields} FROM {label} {alias}"
    if ' JOIN ' in sql:
        head, _, where = sql.partition(' WHERE ')
        m = JOIN.fullmatch(head)
        if not m:
            raise ValueError("Нужен один INNER JOIN с двумя алиасами и проекцией вида a.id, b.city.")
        fields, t, a, u, b, on = m.groups()
        for part in [a,b,*t.split('.'),*u.split('.')]:
            identifier(part)
        if a==b:
            raise ValueError("Алиасы JOIN должны различаться.")
        cols = projection(fields,{a,b})
        for predicate in on.split(' AND '):
            parts = re.fullmatch(rf"({NAME})\.({NAME}) *= *({NAME})\.({NAME})",predicate)
            if not parts or {parts[1],parts[3]} != {a,b}:
                raise ValueError("ON допускает только равенства колонок разных сторон через AND.")
            identifier(parts[2])
            identifier(parts[4])
        if where:
            for term in where.split(' AND '):
                match = re.fullmatch(rf"({NAME})\.({NAME}) *(IS (?:NOT )?NULL|(?:<=|>=|<>|=|<|>) *{VALUE})", term)
                if not match or match[1] not in {a,b}:
                    raise ValueError("WHERE после JOIN требует квалифицированную колонку, число, DATE либо IS [NOT] NULL.")
                identifier(match[2])
                simple('SELECT X FROM T WHERE X '+match[3])
        return sql,cols,(t,u),None,[],'',sql
    parsed = simple(sql)
    return *parsed,'',sql


def manual(before, after):
    lines = ["Ручная сверка · не проверено. Скрипт не создан.",
             "1. Проверьте источники и функции на побочные эффекты. Используйте только разрешённый стенд и один снимок данных."]
    for label, text in [('До',before),('После',after)]:
        tokens = dict.fromkeys(re.findall(r'&&?[\w$#]+|:[\w$#]+',text))
        lines.append(label+' · возможные параметры (сверьте с исходником, исключите строки и комментарии)')
        lines.extend(f"{token} — тип ___, значение или NULL ___, формат/NLS ___" for token in tokens)
    return '\n'.join(lines+[
        "2. Не передавайте значения сюда. На стенде сопоставьте bind по типу и значению. Для & сохраните точный текст подстановки. Проверьте NULL и границы дат.",
        "3. Сверьте типы, точность, размер и NULL. Сравните строки с COUNT(*) по всем полям в обе стороны. Проверьте дубли JOIN и отсутствующие ключи.",
        "4. Для агрегатов сравните ключи групп, пустой вход, группы только из NULL, COUNT(*) и COUNT(поле), округление. Для TOP-N нужен одинаковый полный порядок.",
        "5. При совпадении прогрейте обе версии, чередуйте AB/BA с полной выборкой. Сравните медианы, разброс и планы ALLSTATS LAST. Вывод ограничен выборкой."])


COUNT_DENY = ("Для COUNT нужны одна таблица с алиасом, COUNT(*) или COUNT(алиас.поле), "
              "явные разные AS и простые ключи GROUP BY. Без DISTINCT, HAVING, параметров и подзапросов.")


def count_report(raw, confirmed):
    """Render a report only from validated tokens. Return its ordered output contract."""
    if not raw.isascii() or len(raw)>1200 or any(c.isspace() and c not in ' \r\n\t' for c in raw):
        raise ValueError("Для COUNT допустимо до 1200 символов ASCII.")
    text=' '.join(raw.upper().split())
    head, sep, group=text.partition(' GROUP BY ')
    source, filtered, where=head.partition(' WHERE ')
    fields, _, table=source.partition(' FROM ')
    match=re.fullmatch(rf'({NAME}) ({NAME})',table)
    if not fields.startswith('SELECT ') or not match or (sep and not group) or (filtered and not where):
        raise ValueError(COUNT_DENY)
    name,alias=match.groups()
    if not confirmed or not confirmed.isascii() or confirmed.strip().upper()!=name:
        raise ValueError("Подтвердите одну и ту же физическую таблицу текущей тестовой схемы по имени для обеих версий.")
    identifier(name)
    identifier(alias)
    if name=='DUAL':
        raise ValueError(COUNT_DENY)
    required={}

    def column(token, typ=None):
        m=re.fullmatch(rf'{alias}\.({NAME})',token)
        if not m:
            raise ValueError(COUNT_DENY)
        key=m[1]
        identifier(key)
        if typ and required.get(key) not in (None,typ):
            raise ValueError("Разные типы границ для одной колонки.")
        required[key]=typ or required.get(key)
        return key

    outputs=[]
    projection=[]
    groups=[]
    for item in fields[7:].split(','):
        expr, _, label=item.strip().partition(' AS ')
        if not re.fullmatch(NAME,label) or label in [x[0] for x in outputs] or len(outputs)>=12:
            raise ValueError("Укажите уникальный AS для каждой колонки отчёта. Не более 12 полей.")
        identifier(label)
        if re.match(r"COUNT *[(] *DISTINCT\b",expr):
            raise ValueError("COUNT(DISTINCT) требует ручной проверки точного режима подсчёта в Oracle 12.2.")
        count=re.fullmatch(rf'COUNT *\( *(\*|{QUAL}) *\)',expr)
        if count:
            if count[1]!='*':
                column(count[1])
            outputs.append((label,None))
            projection.append(f'COUNT({count[1]}) AS {label}')
        else:
            groups.append(expr)
            outputs.append((label,column(expr)))
            projection.append(f'{expr} AS {label}')
    if not any(key is None for _,key in outputs):
        raise ValueError(COUNT_DENY)
    keys=[k.strip() for k in group.split(',')] if group else []
    if keys!=groups or len(keys)!=len(set(keys)):
        raise ValueError("GROUP BY должен точно повторять все ключи проекции в том же порядке.")
    sql='SELECT '+', '.join(projection)+f' FROM {name} {alias}'
    if where:
        if where.startswith('(') and where.endswith(')'):
            where=where[1:-1].strip()
        parts=[]
        for term in where.split(' AND '):
            m=re.fullmatch(rf'(?:(?:TRUNC *\( *({QUAL}) *\))|({QUAL})) *(IS (?:NOT )?NULL|(?:<=|>=|<>|=|<|>) *({VALUE}))',term)
            if not m or (m[3].startswith("IS") and term[m.start(3)-1]!=" "):
                raise ValueError("WHERE для COUNT допускает только AND, поля с алиасом, TRUNC даты, числа, DATE и IS [NOT] NULL.")
            value=m[4]
            typ=None
            if value and value.startswith('DATE '):
                try:
                    if date.fromisoformat(value[6:-1]).year<1583:
                        raise ValueError
                except ValueError:
                    raise ValueError("Проверьте дату. Поддерживаются годы 1583–9999.") from None
                typ='DATE'
            elif value:
                typ='NUMBER'
            if m[1] and typ=='NUMBER':
                raise ValueError(COUNT_DENY)
            column(m[1] or m[2],'DATE' if m[1] else typ)
            parts.append((f'TRUNC({m[1]})' if m[1] else m[2])+' '+m[3])
        sql+=' WHERE '+' AND '.join(parts)
    if keys:
        sql+=' GROUP BY '+', '.join(keys)
    return sql,outputs,name,required


def report_guard(table, requirements):
    """Check the current owner's physical source before parsing either statement."""
    checks=[]
    for cols in requirements:
        for col,typ in cols.items():
            types=f"= '{typ}'" if typ else "IN ('NUMBER','DATE','VARCHAR2')"
            checks.append(f"""  SELECT COUNT(*) INTO n FROM SYS.USER_TAB_COLS
    WHERE table_name='{table}' AND column_name='{col}' AND data_type {types}
      AND virtual_column='NO' AND hidden_column='NO' AND data_type_owner IS NULL;
  IF n<>1 THEN RAISE_APPLICATION_ERROR(-20005,'Check physical column {col}'); END IF;
""")
    return f"""DECLARE
  n NUMBER;
BEGIN
  IF SYS_CONTEXT('USERENV','CURRENT_SCHEMA')<>USER THEN
    RAISE_APPLICATION_ERROR(-20003,'Use own test schema');
  END IF;
  SELECT COUNT(*) INTO n FROM SYS.USER_TABLES t
    WHERE t.table_name='{table}' AND t.temporary='N'
      AND NOT EXISTS (SELECT 1 FROM SYS.USER_EXTERNAL_TABLES e WHERE e.table_name=t.table_name);
  IF n<>1 THEN RAISE_APPLICATION_ERROR(-20004,'Check physical table'); END IF;
{''.join(sorted(set(checks)))}END;
/
"""


def wrap_sql(text):
    """SQL*Plus-safe lines, preserving tokens of the validated ASCII grammar."""
    return textwrap.fill(re.sub(r",\s*", ", ", text), width=900, break_long_words=False,
                         break_on_hyphens=False, replace_whitespace=False)


def script(before,after,confirmed=""):
    guard = ""
    if any(re.search(r"\bCOUNT\s*\(",q,re.I) for q in (before,after)):
        a,left,t,cols_a=count_report(before,confirmed)
        b,right,u,cols_b=count_report(after,confirmed)
        if left!=right or t!=u:
            raise ValueError("Сверьте таблицу, ключи группировки, имена и порядок результатов COUNT.")
        for key in cols_a.keys() & cols_b.keys():
            if cols_a[key] and cols_b[key] and cols_a[key]!=cols_b[key]:
                raise ValueError("В версиях различаются типы границ одной колонки.")
        guard=report_guard(t,(cols_a,cols_b))
        cols=other=[label for label,_ in left]
        limit=n=None
        order_a=order_b=[]
        pre_a=pre_b=""
        bag_a,bag_b=a,b
    else:
        a,cols,t,limit,order_a,pre_a,bag_a=parse(before,'A')
        b,other,u,n,order_b,pre_b,bag_b=parse(after,'B')
    if order_a != order_b:
        raise ValueError("Разный ORDER BY. Для TOP-N нужен одинаковый порядок всех выходных колонок.")
    if (cols,t,limit)!=(other,u,n):
        raise ValueError("Нужны одинаковые имена и порядок колонок, таблица и размер TOP-N.")
    sources = t if isinstance(t,tuple) else [t]
    for source in sources:
        for part in source.split('.'):
            identifier(part)
    sql = """-- Только новая тестовая сессия, проверенная физическая таблица без VPD,
-- виртуальных колонок и пользовательских типов. Только NUMBER, DATE, VARCHAR2.
-- Бинарное сравнение, одинаковый NLS. Подготовьте NULL, дубли и границы ±1 секунда.
-- Убедитесь, что все имена разрешаются в физические колонки, исключите одноимённые функции.
-- Для TOP-N подтвердите бинарный порядок всех полей. Совпадение относится только к этому снимку.
-- Первые A и B служат прогревом. Время клиента включает передачу и вывод строк.
SET DEFINE OFF
SET SERVEROUTPUT ON
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET TRANSACTION READ ONLY;
"""+guard+"""DECLARE
  ca INTEGER := DBMS_SQL.OPEN_CURSOR;
  cb INTEGER := DBMS_SQL.OPEN_CURSOR;
  x INTEGER; y INTEGER;
  l DBMS_SQL.DESC_TAB2; r DBMS_SQL.DESC_TAB2;
BEGIN
"""
    for c,q,count,desc in [('ca',a,'x','l'),('cb',b,'y','r')]:
        sql+=f"  DBMS_SQL.PARSE({c},q'[{wrap_sql(q)}]',DBMS_SQL.NATIVE);\n  DBMS_SQL.DESCRIBE_COLUMNS2({c},{count},{desc});\n  DBMS_SQL.CLOSE_CURSOR({c});\n"
    sql+="""  IF x<>y THEN RAISE_APPLICATION_ERROR(-20001,'Column count'); END IF;
  FOR i IN 1..x LOOP
    IF l(i).col_type NOT IN (1,2,12) OR """
    sql+=' OR\n       '.join(f"NVL(l(i).col_{k},{default})<>NVL(r(i).col_{k},{default})" for k,default in [('name',"'-'"),('type',-1),('max_len',-1),('precision',-999),('scale',-999),('charsetid',-1),('charsetform',-1)])
    sql+=""" OR l(i).col_null_ok<>r(i).col_null_ok THEN
      RAISE_APPLICATION_ERROR(-20002,'Column '||i);
    END IF;
  END LOOP;
END;
/
"""
    def grouped(q):
        if limit:
            q=f"SELECT v.*, ROWNUM sqlmvp_pos FROM ({q}) v"
        return f"SELECT {keys}, COUNT(*) sqlmvp_n FROM ({q}) GROUP BY {keys}"
    keys=', '.join(cols+(['sqlmvp_pos'] if limit else []))
    if limit and 'SQLMVP_POS' in cols:
        raise ValueError(DENY)
    sql+=f"""WITH {wrap_sql(pre_a+pre_b+"lhs AS ("+grouped(bag_a)+"), rhs AS ("+grouped(bag_b)+")")}
SELECT 'A-B' side_label, d.* FROM (SELECT * FROM lhs MINUS SELECT * FROM rhs) d
UNION ALL
SELECT 'B-A', d.* FROM (SELECT * FROM rhs MINUS SELECT * FROM lhs) d;
"""
    for d in sorted(set(re.findall("'([^']+)'",a+b))):
        sql+=f"SELECT DATE '{d}'-1/86400 prev_second, DATE '{d}' boundary, DATE '{d}'+1/86400 next_second FROM dual;\n"
    sql+="SET TIMING ON\n"
    for label in 'ABABBAABBAABBAABBA':
        sql+=f"PROMPT {label}\n{wrap_sql(a if label=='A' else b)};\n"
    return sql+'SET TIMING OFF\nROLLBACK;\n'
