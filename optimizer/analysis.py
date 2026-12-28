"""Static checks only. SQL text never crosses the benchmark boundary."""
import logging
import re
from collections import Counter
from datetime import date, timedelta

import sqlglot
from sqlglot import exp as E

logging.getLogger("sqlglot").disabled = True
IDENT = r"[A-Za-z][A-Za-z0-9_$#]*"


def number_type(typ):
    # Conservative subset of NUMBER(p,s). Unknown declarations stay manual.
    if typ == "NUMBER":
        return True
    m = re.fullmatch(r"NUMBER\(([1-9][0-9]?)(?:, *([0-9]{1,3}))?\)", typ or "")
    return bool(m and int(m[1]) <= 38 and int(m[2] or 0) <= 127)


def comparable_keys(a, b):
    # A unique text key can cease to be unique after numeric conversion
    # or linguistic comparison. No session collation is available here.
    return (a == b == "DATE") or (number_type(a) and number_type(b))


def metadata(schema):
    if not isinstance(schema, dict):
        raise ValueError("Ожидается JSON-объект со схемой.")
    out = {}
    for table, entry in schema.items():
        if not isinstance(entry, dict) or not re.fullmatch(IDENT + r"(?:\." + IDENT + ")?", table) or table.upper() in out:
            raise ValueError("Нужны уникальные простые имена таблиц без кавычек.")
        cols = entry.get("columns", {})
        if not isinstance(cols, dict) or not all(
            re.fullmatch(IDENT, k) and isinstance(v, str) and "\x00" not in v for k, v in cols.items()
        ) or len({k.upper() for k in cols}) != len(cols):
            raise ValueError("columns — объект с именами колонок и строковыми типами.")
        normalized = {"columns": {k.upper(): v.upper().strip() for k, v in cols.items()}}
        for field in ("indexes", "unique"):
            keys = entry.get(field, [])
            if not isinstance(keys, list) or not all(
                isinstance(key, list) and key and all(isinstance(c, str) and c.isascii() and c.upper() in normalized["columns"]
                                                     for c in key) for key in keys
            ):
                raise ValueError(f"{field} — массивы имён из columns, например [[\"id\"]].")
            normalized[field] = [[c.upper() for c in key] for key in keys]
        out[table.upper()] = normalized
    return out


def schema_object(data, name):
    """Match exact qualified names, or one unambiguous supplied basename.

    The export is not proof of Oracle current_schema or synonym resolution.
    """
    if not name or not name.isascii():
        return None, {}
    name = name.upper()
    if name in data:
        return name, data[name]
    if "." in name:
        return None, {}
    matches = [k for k in data if k.rsplit(".", 1)[-1] == name]
    if len(matches) == 1:
        return matches[0], data[matches[0]]
    return None, {}


def conjuncts(node):
    if node is None:
        return []
    node = node.unnest()
    if isinstance(node, E.And):
        return conjuncts(node.left) + conjuncts(node.right)
    return [node]


def _span(node):
    tokens = [n.meta for n in node.walk() if "start" in n.meta]
    if not tokens:
        return None
    return [min(t["start"] for t in tokens), max(t["end"] for t in tokens) + 1]


def _period_advice(tree, fn, sql, simple, tables, resolve, candidate):
    """A single positive WHERE predicate on a direct Oracle DATE source."""
    if (not simple or not isinstance(tree, E.Select) or len(tables)!=1 or
            any(v for k,v in tree.args.items() if k not in {"expressions","from_","where","group","order"})
            or any(v for k,v in tables[0].args.items() if k not in {"this","alias","db"})
            or any(n.comments for n in tree.walk())):
        return "Нужен простой SELECT из одной таблицы без JOIN, WITH, комментариев и ограничения строк."
    if any(c in sql for c in (":","&","?")) or tree.find(E.Placeholder,E.Parameter):
        return "Для проверки периода нужны константы без параметров в запросе."
    if isinstance(fn.parent,E.Dot):
        return "Поддерживается только встроенный TRUNC без квалификатора пакета."
    eq = fn.parent
    where = tree.args.get("where")
    if not (isinstance(eq,E.EQ) and eq.left is fn and where and where.this.unnest() is eq):
        return "Поддерживается только одно условие WHERE TRUNC(алиас.колонка, формат) = DATE '…'."
    if not isinstance(fn,E.DateTrunc):
        return "Нужен встроенный TRUNC с буквальным форматом MM, YYYY или YEAR."
    col = fn.this
    if not (isinstance(col,E.Column) and len(col.parts)==2 and
            col.table.upper()==tables[0].alias_or_name.upper()):
        return "Укажите прямую колонку с верным алиасом таблицы, без вычислений."
    if (not re.fullmatch(IDENT,tables[0].name) or
            any(not re.fullmatch(IDENT,i.name) for i in tree.find_all(E.Identifier)) or
            any(c.table and c.table.upper()!=col.table.upper() for c in tree.find_all(E.Column))):
        return "Проверьте имена таблицы и алиас во всех ссылках на колонки."
    allowed = (E.Select,E.From,E.Table,E.TableAlias,E.Identifier,E.Where,E.EQ,E.DateTrunc,
               E.DateStrToDate,E.Literal,E.Column,E.Star,E.Alias,E.Group,E.Order,E.Ordered,
               E.Paren,E.Count,E.Sum,E.Min,E.Max,E.Avg)
    if any(type(n) not in allowed for n in tree.walk()) or len(list(tree.find_all(E.DateTrunc))) != 1:
        return "Для периода поддерживаются простая проекция и обычные агрегаты без дополнительных функций периода."
    if resolve(col)[1] != "DATE":
        return "Для этой колонки требуется подтверждённый тип Oracle DATE в схеме. TIMESTAMP не поддерживается."
    rhs = eq.right
    if not (isinstance(rhs,E.DateStrToDate) and isinstance(rhs.this,E.Literal)
            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",rhs.this.this)):
        return "Справа нужен литерал DATE 'ГГГГ-ММ-ДД' без времени и преобразований."
    unit = fn.args.get("unit")
    if not isinstance(unit,E.Literal) or unit.this not in ("MONTH","YEAR"):
        return "Допустимы только MM, YYYY и YEAR. ISO-год и квартал не поддерживаются."
    month = unit.this=="MONTH"
    try:
        lo = date.fromisoformat(rhs.this.this)
    except ValueError:
        return "Проверьте календарную дату в литерале DATE."
    if lo.day!=1 or (not month and lo.month!=1):
        return "Литерал должен быть началом периода. Иначе диапазон изменит результат. Нужны первое число месяца или 1 января для года."
    rollover = not month or lo.month==12
    if lo.year<1583 or (lo.year==9999 and rollover):
        return "Обе границы периода должны попадать в поддерживаемые годы 1583–9999."
    hi = date(lo.year+1,1,1) if rollover else date(lo.year,lo.month+1,1)
    name = col.sql(dialect="oracle")
    fmt = "MM" if month else "(?:YYYY|YEAR)"
    pattern = rf"TRUNC\s*\(\s*{re.escape(name)}\s*,\s*'{fmt}'\s*\)\s*=\s*DATE\s*'{lo}'"
    title = "Диапазон за месяц" if month else "Диапазон за календарный год"
    reason = (f"Гипотеза для встроенного TRUNC и физической колонки Oracle DATE. С {lo} включительно до {hi} исключительно. "
              "NULL сохраняет UNKNOWN. Проверьте обе полуночи, последнюю секунду, кратность, план и время на тестовой Oracle.")
    if not candidate(eq,pattern,f"({name} >= DATE '{lo}' AND {name} < DATE '{hi}')",title,reason):
        return "Проверьте точный шаблон. Допустимы только TRUNC с 'MM', 'YYYY' или 'YEAR' и литерал DATE."
    return reason


def analyze(sql, dialect="oracle", schema=None):
    data = metadata({} if schema is None else schema)
    result = dict(parsed=False, source=sql, findings=[], alternatives=[], warning="")
    if dialect not in ("oracle", "postgres", "duckdb"):
        return dict(result, warning="Диалект не поддерживается.")
    if not sql.strip() or "\x00" in sql:
        return dict(result, warning="Введите непустой SELECT без нулевых символов.")
    try:
        masked = re.sub(r"""'(?:''|[^'])*'|"[^"]*"|--[^\n]*|/\*.*?\*/|&[a-zA-Z]\w*""",
                        lambda m: ":"+m[0][1:] if m[0].startswith("&") else m[0], sql, flags=re.S) if dialect=="oracle" else sql
        trees = sqlglot.parse(masked, read=dialect)
        if len(trees) != 1 or not isinstance(trees[0], (E.Select,E.Union)):
            raise ValueError
        tree = trees[0]
        if any(not q.expressions for q in tree.find_all(E.Select)):
            return dict(result, warning="Синтаксис: пустой SELECT.")
        if sum(1 for _ in tree.walk()) > 3500 or tree.find(E.DML, E.DDL, E.Command, E.Into, E.Lock):
            raise ValueError
    except (RecursionError, ValueError, sqlglot.errors.UnsupportedError):
        return dict(result, warning="Конструкция не поддерживается.")
    except sqlglot.errors.SqlglotError:
        return dict(result, warning="Ошибка разбора синтаксиса или неизвестная грамматика. Проверьте диалект и синтаксис. Исполнение отключено.")

    result["parsed"] = True

    def note(node, title, detail, code=None, confidence=None):
        if len(result["findings"]) >= 60:
            result["warning"] = "Показаны только первые 60 замечаний."
            return
        span = _span(node)
        result["findings"].append(dict(title=title, detail=detail, span=span, code=code, confidence=confidence,
                                       fragment=(sql[slice(*span)] if masked != sql and span else node.sql(dialect=dialect))[:280]))

    tables = list(tree.find_all(E.Table))
    non_ascii = any(not i.name.isascii() for i in tree.find_all(E.Identifier))
    simple = (not non_ascii and len(list(tree.find_all(E.Select))) == 1 and not tree.args.get("with_")
              and not any(c.db or c.catalog for c in tree.find_all(E.Column))
              and not any(i.quoted for i in tree.find_all(E.Identifier))
              and all(isinstance(t.this, E.Identifier) and not t.catalog
                      and all(re.fullmatch(IDENT, part.name) for part in t.parts)
                      and not any(v for k,v in t.args.items() if k not in {"this","alias","db"})
                      for t in tables)
              and len({t.alias_or_name.upper() for t in tables}) == len(tables))
    if non_ascii:
        result["warning"] = "Имена вне ASCII. Привязка схемы и автоматические замены отключены."
    elif not simple:
        result["warning"] = "Сложный запрос. Привязка только прямых источников, замены отключены."
    elif dialect != "oracle":
        result["warning"] = "Для этого диалекта доступны общие проверки без переписывания."

    row_limit = tree.find(E.Limit, E.Fetch, E.Offset) or any(
        c.name.upper() == "ROWNUM" for c in tree.find_all(E.Column)
    )
    if row_limit:
        result["warning"] += " Ограничение строк. Полный детерминированный порядок не подтверждён, замены отключены."

    unstable = (tree.find(E.TableSample, E.Window, E.CurrentTimestamp, E.CurrentDate,
                          E.Systimestamp, E.Rand) is not None
                or any(f.name.upper() != "TRUNC" for f in tree.find_all(E.Anonymous))
                or any(c.name.upper() in {"NEXTVAL", "CURRVAL"} for c in tree.find_all(E.Column)))
    if unstable and dialect == "oracle":
        result["warning"] += (" Не подтверждена повторяемость выборки или выражений. "
                              "Проверьте SAMPLE, функции, последовательности и порядок окон. Только ручная сверка.")

    from sqlglot.optimizer.scope import traverse_scope
    scopes = {id(s.expression):s for s in traverse_scope(tree)}

    # Scope keys from the parser are case-sensitive. Never collapse quoted
    # Oracle aliases into the namespace of their unquoted neighbours.
    quoted = non_ascii or any(i.quoted for i in tree.find_all(E.Identifier))
    cte_names = {c.alias_or_name.upper() for c in tree.find_all(E.CTE)}

    def correlated(scope):
        if quoted or not scope.can_be_correlated or not scope.parent:
            return False
        local = {k.upper() for k,_ in scope.references}
        outer = {k.upper() for k,_ in scope.parent.references}
        return any(c.table and c.table.upper() in outer-local
                   for c in scope.external_columns)

    def resolve(col):
        if quoted or col.db or col.catalog:
            return {}, None
        scope = scopes.get(id(col.find_ancestor(E.Select)))
        while scope:
            sources = {k.upper():scope.sources.get(k) for k,_ in scope.references}
            key = col.table.upper() or (next(iter(sources)) if len(sources)==1 else "")
            if key in sources:
                t = sources[key]
                if (isinstance(t,E.Table) and not t.catalog
                        and (t.db or t.name.upper() not in cte_names)):
                    _, entry = schema_object(data, ".".join(filter(None,[t.db,t.name])))
                    return entry, entry.get("columns",{}).get(col.name.upper())
                break
            if not col.table or not scope.can_be_correlated:
                break
            scope = scope.parent
        return {}, None

    def candidate(eq, pattern, replacement, title, reason):
        span = _span(eq)
        if unstable or masked != sql or row_limit or len(result["alternatives"]) >= 8 or not (span and dialect == "oracle" and simple and len(tables) == 1
                and not tree.args.get("joins") and not tree.find(E.Dot, E.Pivot, E.Connect)
                and not any(x.comments for x in tree.walk())):
            return False
        parent = eq.parent
        while isinstance(parent, (E.And, E.Or, E.Paren)):
            parent = parent.parent
        if not isinstance(parent, E.Where):
            return False
        start, end = span
        if reverse:
            prefix = re.search(r"\bDATE\s*$",sql[:start],re.I)
            suffix = re.match(r"\s*\)",sql[end:])
            if not prefix or not suffix:
                return False
            start,end = prefix.start(),end+suffix.end()
            span = [start,end]
        if not re.fullmatch(pattern, sql[start:end], re.I | re.ASCII):
            return False
        new = sql[:start] + replacement + sql[end:]
        if not isinstance(sqlglot.parse_one(new, read="oracle"), E.Select):
            return False
        if not tables[0].db:
            key, _ = schema_object(data, tables[0].name)
            if key and ("." in key or any(k.endswith("." + key) for k in data)):
                reason += f" Имя без OWNER сопоставлено с {key} только по загруженной схеме; подтвердите CURRENT_SCHEMA, синонимы и физический источник."
        if "TRUNC" in pattern.upper():
            reason += " Проверьте функциональный индекс по TRUNC: диапазон может лишить доступа по этому индексу."
        result["alternatives"].append(dict(status="гипотеза", title=title, detail=reason, sql=new, span=span))
        return True

    if dialect=="oracle":
        reverse = False
        for fn in tree.find_all(E.DateTrunc,E.Anonymous):
            if isinstance(fn,E.DateTrunc) or (fn.name.upper()=="TRUNC" and len(fn.expressions)>1):
                if fn.find_ancestor(E.Where,E.Having,E.Join):
                    detail = _period_advice(tree,fn,sql,simple,tables,resolve,candidate)
                    note(fn.parent,"TRUNC по периоду",detail)

    for q in tree.find_all(E.Select):
        if q.args.get("distinct"):
            note(q, "Удаление дублей", "Проверьте уникальность проекции после JOIN и стоимость сортировки.")
        for agg in q.find_all(E.Count):
            if isinstance(agg.this,E.Case) and agg.this.args.get("default") == E.Literal.number(0) and agg.find_ancestor(E.Select) is q:
                note(agg,"Условная агрегация","COUNT учитывает ELSE 0. Для подсчёта совпадений проверьте ELSE NULL и пустую группу.")
        if q.args.get("having") and not q.args["having"].find(E.AggFunc) and q.args.get("group"):
            note(q.args["having"],"Ранняя фильтрация","Проверьте перенос условия по ключу группы в WHERE. Исключите ROLLUP и недетерминированные выражения.")
    for n in tree.walk():
        if dialect == 'oracle' and isinstance(n,(E.EQ,E.NEQ)) and any(
                isinstance(x,E.Literal) and x.is_string and x.this=='' for x in (n.left,n.right)):
            note(n,"Пустая строка в Oracle","Для символьного значения сравнение с '' даёт UNKNOWN. IS NULL изменит результат. Сначала уточните намерение.")
        if isinstance(n,E.Not) and isinstance(n.this,E.In):
            values = n.this.expressions
            if n.this.args.get("query") or any(
                    not isinstance(x,E.Literal) or (dialect=="oracle" and x.is_string and x.this=="")
                    for x in values):
                note(n,"NOT IN и NULL","NULL справа может исключить все строки. Перед NOT EXISTS проверьте NULL с обеих сторон и пустой набор.")
        if isinstance(n,E.NEQ) and isinstance(n.right,E.All):
            note(n,"<> ALL и NULL","Семантика как NOT IN: NULL справа может исключить строки. Проверьте NULL с обеих сторон и пустой набор.")
        if isinstance(n,(E.EQ,E.NEQ)) and any(isinstance(side,E.Null) for side in (n.left,n.right)):
            note(n,"Сравнение с NULL","Результат UNKNOWN. Уточните намерение перед заменой на IS NULL.")
        if isinstance(n,E.Like) and isinstance(n.right,E.Literal) and n.right.this.startswith("%"):
            note(n,"Поиск подстроки","Начальный % ограничивает поиск по префиксу. Сверьте фильтр и число прочитанных строк.")
        if isinstance(n,(E.EQ,E.NEQ,E.GT,E.GTE,E.LT,E.LTE,E.Between,E.In,E.Like)) and n.find_ancestor(E.Where,E.Join,E.Having):
            for f in (n.this,n.expression):
                if isinstance(f,E.Func) and not (dialect=="oracle" and isinstance(f,E.DateTrunc)) and f.find(E.Column) and not (isinstance(n,E.EQ) and f.name.upper()=="TRUNC" and (f is n.this or isinstance(n.this,(E.DateStrToDate,E.Literal)))):
                    note(f,"Функция на колонке","Сверьте access/filter и Buffers. До переноса функции проверьте NULL, формат, NLS и типы.")
    def is_comma(join):
        return not any(join.args.get(k) for k in ("on","using","side","kind","method"))

    # Connected components of direct sources in each query block. Conditions
    # inside nested queries or OR, unknown qualifiers and ambiguous USING
    # are not evidence of disconnection. Never infer across scopes.
    if not quoted:
        for q in tree.find_all(E.Select):
            joins = q.args.get("joins") or []
            cross = [j for j in joins if is_comma(j) or j.kind=="CROSS"]
            fr = q.args.get("from_")
            if not cross or not fr:
                continue
            sources = [fr.this] + [j.this for j in joins]
            if not all(isinstance(t,E.Table) for t in sources):
                continue
            names = [t.alias_or_name.upper() for t in sources]
            if len(set(names)) != len(names):
                continue
            edges = {name:set() for name in names}
            def connect(group):
                for name in group:
                    edges[name].update(group-{name})
            where = q.args.get("where")
            predicates = conjuncts(where.this if where else None)
            uncertain = False
            for i,j in enumerate(joins,1):
                if j.args.get("using") or j.method=="NATURAL":
                    # Exact left source can be ambiguous: overconnect, not
                    # underconnect, to avoid a false disconnection warning.
                    connect(set(names[:i+1]))
                predicates += conjuncts(j.args.get("on"))
            for term in predicates:
                if isinstance(term,E.Or) or term.find(E.Select,E.Or):
                    uncertain = True
                    break
                cols = list(term.find_all(E.Column))
                # One unqualified column cannot by itself connect two sources.
                # Preserve uncertainty for predicates with multiple references.
                if len(cols)==1 and not cols[0].table and not cols[0].db and not cols[0].catalog:
                    continue
                group = {c.table.upper() for c in cols}
                if any(c.db or c.catalog for c in cols) or not group <= set(names):
                    uncertain = True
                    break
                connect(group)
            if uncertain:
                continue
            unseen = set(names)
            components = []
            while unseen:
                stack = [min(unseen)]
                group = set()
                while stack:
                    name = stack.pop()
                    if name in group:
                        continue
                    group.add(name)
                    stack.extend(edges[name]-group)
                unseen -= group
                components.append(", ".join(n for n in names if n in group))
            if len(components)>1:
                note(cross[0],"Возможное декартово произведение",
                     "Нет видимой связи между группами источников: " + " / ".join(components) +
                     ". Проверьте, намеренно ли перемножаются строки.")

    for join in tree.find_all(E.Join):
        right = join.this
        if not isinstance(right, E.Table):
            continue
        q = join.find_ancestor(E.Select)
        where = q.args.get("where")
        terms = conjuncts(where.this if where else None)
        alias = right.alias_or_name.upper()

        def right_col(col):
            return isinstance(col,E.Column) and col.table and col.table.upper()==alias and not col.db and not col.catalog and not col.args.get("join_mark")

        def strict_right(value):
            if value is None:
                return False
            value = value.unnest()
            if right_col(value):
                return True
            # Only known NULL-propagating built-in TRUNC, not arbitrary
            # functions (NVL, COALESCE, user-defined routines).
            if dialect=="oracle" and not isinstance(value.parent,E.Dot):
                if isinstance(value,E.DateTrunc):
                    return right_col(value.this)
                if isinstance(value,E.Anonymous) and value.name.upper()=="TRUNC" and len(value.expressions) in (1,2):
                    return right_col(value.expressions[0])
            return False

        def rejects_null(term):
            term = term.unnest()
            negated = isinstance(term,E.Not)
            if negated:
                term = term.this.unnest()
            if isinstance(term,(E.EQ,E.NEQ,E.GT,E.GTE,E.LT,E.LTE)):
                # NULL compared with ANY is UNKNOWN for nonempty input and
                # FALSE for empty input. NOT(ANY) can be TRUE for empty input,
                # as can ALL. Only positive ANY with a strict left side counts.
                if isinstance(term.right,E.Any):
                    return not negated and strict_right(term.left)
                if term.find(E.All,E.Any):
                    return False
                return strict_right(term.left) or strict_right(term.right)
            if isinstance(term,E.Escape) and isinstance(term.this,E.Like) and isinstance(term.expression,E.Literal):
                term = term.this
            if isinstance(term,E.Like):
                return strict_right(term.this) or strict_right(term.expression)
            if isinstance(term,E.In):
                return strict_right(term.this) and bool(term.expressions or (not negated and term.args.get("query")))
            if isinstance(term,E.Between):
                return strict_right(term.this) and all(term.args.get(k) is not None for k in ("low","high"))
            if negated and isinstance(term,E.Is):
                return strict_right(term.this) and isinstance(term.expression,E.Null)
            return False

        if join.side == "LEFT" and not quoted:
            for term in terms:
                if rejects_null(term):
                    note(term,"Фильтр после LEFT JOIN","При NULL справа это условие не пропускает строку без совпадения (для TRUNC предполагается встроенная функция). Перенос в ON может сохранить такие строки и изменить результат.")
        cond = join.args.get("on")
        scope = scopes.get(id(q))
        aliases = {k.upper() for k,_ in scope.references} if scope else set()
        # A comma join may have conditions in WHERE, including Oracle (+).
        # Only direct equality conjuncts count; never infer through OR.
        join_terms = terms if is_comma(join) and not quoted else conjuncts(cond)

        def key_proof(target, other_aliases):
            keys, comparable = set(), set()
            unique = []
            for term in join_terms:
                if isinstance(term,E.EQ) and all(isinstance(c,E.Column) for c in (term.left,term.right)):
                    for col,other in [(term.left,term.right),(term.right,term.left)]:
                        if (col.table.upper()==target and other.table.upper() in other_aliases
                                and not other.args.get("join_mark") and not col.db and not other.db):
                            keys.add(col.name.upper())
                            entry, typ = resolve(col)
                            unique = entry.get("unique",[])
                            if comparable_keys(typ, resolve(other)[1]):
                                comparable.add(col.name.upper())
            return any(set(key)<=keys for key in unique), any(set(key)<=comparable for key in unique)

        right_key,right_safe = key_proof(alias,aliases-{alias})
        if join.side in ("RIGHT","FULL"):
            # Preserved right rows may match multiple left rows. A unique
            # base-table key cannot prove uniqueness of a preceding join.
            qjoins = q.args.get("joins") or []
            fr = q.args.get("from_")
            left = fr.this if fr else None
            left_key = left_safe = False
            if (not quoted and qjoins and qjoins[0] is join and isinstance(left,E.Table)):
                left_key,left_safe = key_proof(left.alias_or_name.upper(),{alias})
            if not left_safe:
                detail = ("Уникальность ключа слева не подтверждена для всего левого источника. "
                          "RIGHT/FULL JOIN может размножать строки правой стороны.")
                if left_key:
                    detail += " Проверьте преобразования типов и NLS."
                note(join,"Проверьте кратность JOIN",detail)
            if join.side=="RIGHT":
                continue
        if right_key and not right_safe:
            note(join, "Проверьте кратность JOIN",
                 "Уникальность в таблице не гарантирует одно совпадение после преобразования типов. "
                 "Например, '1' и '01' могут совпасть с числом 1. Проверьте типы, NLS и правила сравнения текста. "
                 "Не удаляйте JOIN по этому признаку.")
            continue
        if right_safe:
            if (join.side=="LEFT" and not unstable and not row_limit and not q.find(E.Star)
                    and all(c.table and c.table.upper()!=alias for c in q.find_all(E.Column)
                            if c.find_ancestor(E.Join) is not join)):
                note(join,"Возможно лишний LEFT JOIN","По схеме ключ справа уникален, типы сопоставимы, внешних ссылок не видно. Проверьте полноту ключа, зависимости и кратности до удаления.")
            continue
        note(join, "Проверьте кратность JOIN", "Уникальность ключа справа не подтверждена. Для импортированных PK/UK нужен полный размер ключа KEY_SIZE; неполные и старые выгрузки не подтверждают уникальность. Сравните число строк на ключ до и после JOIN.")
    for scope in scopes.values():
        sub = scope.expression
        if not isinstance(sub,E.Select):
            continue
        if correlated(scope):
            note(sub, "Возможна корреляция", "Проверьте Starts и возможность предварительной агрегации. Сохраните пустые группы и NULL.")
        funcs = [n for n in scope.find_all(E.Func) if isinstance(n, (E.Lower, E.Upper, E.Substring, E.Anonymous))]
        for f, count in Counter(funcs).items():
            if count > 1:
                note(f, f"Повторы выражения · {count}", "Проверьте фактический план. Вынос допустим только для детерминированных вычислений.")
    for period in tree.find_all(E.Between):
        reverse = False
        f = period.this
        bounds = [period.args.get(k) for k in ("low","high")]
        if not (isinstance(f,E.Anonymous) and f.name.upper()=="TRUNC" and len(f.expressions)==1
                and isinstance(f.expressions[0],E.Column) and resolve(f.expressions[0])[1]=="DATE"
                and all(isinstance(x,E.DateStrToDate) and isinstance(x.this,E.Literal) for x in bounds)):
            continue
        try:
            lo, hi = [date.fromisoformat(x.this.this) for x in bounds]
            if lo.year < 1583 or hi < lo:
                continue
            end = hi + timedelta(days=1)
        except (ValueError,OverflowError):
            continue
        col = f.expressions[0].sql(dialect="oracle")
        candidate(period,rf"TRUNC\s*\(\s*{re.escape(col)}\s*\)\s+BETWEEN\s+DATE\s*'{lo}'\s+AND\s+DATE\s*'{hi}'",
                  f"({col} >= DATE '{lo}' AND {col} < DATE '{end}')",
                  "Включить последний день периода",
                  "Требуется проверка. Только Oracle DATE и встроенный TRUNC. NULL сохраняет UNKNOWN. Обычный BETWEEN без TRUNC потеряет полдень последней даты. Сверьте обе полуночи и план.")
    for eq in tree.find_all(E.GTE, E.LT, E.GT, E.LTE):
        reverse = False
        f, rhs = eq.left, eq.right
        if not (isinstance(f,E.Anonymous) and f.name.upper() == 'TRUNC' and len(f.expressions)==1
                and isinstance(f.expressions[0], E.Column) and isinstance(rhs,E.DateStrToDate)
                and isinstance(rhs.this,E.Literal)):
            continue
        col = f.expressions[0]
        if resolve(col)[1] != 'DATE':
            note(eq, 'Проверьте тип даты', 'Для замены границы TRUNC требуется Oracle DATE.')
            continue
        try:
            day = date.fromisoformat(rhs.this.this)
            if day.year < 1583:
                continue
            op, new_op, shift = {E.GTE:('>=','>=',0), E.LT:('<','<',0),
                                 E.GT:('>','>=',1), E.LTE:('<=','<',1)}[type(eq)]
            boundary = day + timedelta(days=shift)
        except (ValueError, OverflowError):
            continue
        name = col.sql(dialect='oracle')
        reason = ("Только встроенный TRUNC и DATE. NULL остаётся UNKNOWN. "
                  "Проверьте полночь и 23:59:59. Например, TRUNC(d) <= полночь включает полдень этого дня, d <= полночь его теряет.")
        candidate(eq, rf"TRUNC\s*\(\s*{re.escape(name)}\s*\)\s*{op}\s*DATE\s*'{day}'",
                  f"{name} {new_op} DATE '{boundary}'", "Граница календарного дня", reason)
        note(eq, "TRUNC на границе периода", reason)

    for eq in tree.find_all(E.EQ):
        left, right = eq.left, eq.right
        reverse = isinstance(left,(E.DateStrToDate,E.Literal))
        if reverse:
            left,right = right,left
        if isinstance(left, E.Anonymous) and left.name.upper() == "TRUNC" and len(left.expressions)==1:
            col = left.expressions[0]
            if not isinstance(col, E.Column):
                continue
            entry, typ = resolve(col)
            msg = f"Тип {typ or 'не задан'}. Функция может мешать доступу по диапазону; проверьте функциональный индекс по TRUNC."
            if any(i[0] == col.name.upper() for i in entry.get("indexes", [])):
                msg += " Указан индекс с этой ведущей колонкой. Сверьте access и filter."
            ok = False
            if (typ == "DATE" and len(left.expressions) == 1 and isinstance(right, E.DateStrToDate)
                    and isinstance(right.this, E.Literal)):
                try:
                    day = date.fromisoformat(right.this.this)
                    if day.year < 1583:
                        raise ValueError("Historical dates are outside this rule")
                    tomorrow = day + timedelta(days=1)
                    name = col.sql(dialect="oracle")
                    ok = candidate(eq, rf"DATE\s*'{day}'\s*=\s*TRUNC\s*\(\s*{re.escape(name)}\s*\)" if reverse else rf"TRUNC\s*\(\s*{re.escape(name)}\s*\)\s*=\s*DATE\s*'{day}'",
                                   f"({name} >= DATE '{day}' AND {name} < DATE '{tomorrow}')",
                                   "Полуоткрытый интервал", "Oracle DATE и стандартный TRUNC без формата. Включает весь день до следующей полуночи. Сверьте граничные значения и план.")
                except (ValueError, OverflowError):
                    pass
            if not ok:
                msg += " Для замены нужны простой WHERE, Oracle DATE, TRUNC без формата и корректный литерал DATE."
            note(eq, "Функция на колонке", msg)
        if isinstance(left, E.Column) and isinstance(right, E.Literal) and dialect == "oracle":
            typ = resolve(left)[1] or ""
            number = number_type(typ)
            if number and right.is_string:
                name = left.sql(dialect="oracle")
                if re.fullmatch(r"[0-9]{1,15}", right.this):
                    candidate(eq, rf"{re.escape(name)}\s*=\s*'{right.this}'", f"{name} = {int(right.this)}",
                              "Числовой литерал", "Только NUMBER и целые цифры без разделителей. Уточняет тип, ускорение не установлено.")
                note(eq, "Строка для NUMBER", "Проверьте неявное преобразование, NLS_NUMERIC_CHARACTERS и предикат в плане. Для разделителей и знаков требуется ручная сверка.")
            elif typ.startswith("NUMBER") and right.is_string:
                note(eq, "Проверьте тип NUMBER", "Точность или масштаб не подтверждены. Сверьте объявление колонки в словаре Oracle. Только ручная проверка.")
            elif (typ.startswith(("CHAR", "VARCHAR", "NCHAR", "NVARCHAR")) and not right.is_string
                  or typ == "DATE" and right.is_string):
                note(eq, "Несовпадение типов", f"Колонка {typ}. Проверьте преобразование, NLS, ошибки данных и ведущие нули. Автозамена небезопасна.")
    if dialect == "oracle":
        from .advice import inspect
        inspect(tree, scopes, resolve, note, correlated)
    return result
