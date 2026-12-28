"""The contract covers the reviewed catalog only, not arbitrary SQL."""
import re
from collections import Counter
import sqlglot
from sqlglot import exp as E

from .cases import CASES

EXACT = re.compile(r"(?:TINYINT|SMALLINT|INTEGER|BIGINT|HUGEINT|VARCHAR|DECIMAL\(\d+,\d+\)|DATE|TIMESTAMP|BOOLEAN)")


def reviewed(sql):
    if not any(sql in (case.before, case.after) for case in CASES.values()):
        return False
    try:
        queries = sqlglot.parse(sql, read="duckdb")
        q = queries[0]
        if len(queries) != 1 or not isinstance(q, E.Select) or q.find(E.DML, E.DDL, E.Command, E.Into):
            return False
        return all(isinstance(t.this, E.Identifier) and t.name in {"sales","clients","tags"}
                   and not t.db and not t.catalog for t in q.find_all(E.Table))
    except (sqlglot.errors.SqlglotError, RecursionError):
        return False


def contract(case):
    if case not in CASES.values():
        return False
    for sql in (case.before, case.after):
        if not reviewed(sql):
            return False
        q = sqlglot.parse_one(sql, read="duckdb")
        order = q.args.get("order")
        if order:
            if tuple(term.this.name for term in order.expressions) != case.order or "id" not in case.order:
                return False
        elif case.order or q.args.get("limit") or q.args.get("offset"):
            return False
    return True


def compare(case, a, b):
    # a, b are (tuple of (name, DuckDB type), list of tuples) from fetchall().
    if not contract(case):
        return "unchecked", "Нет проверенного контракта детерминированности и порядка."
    if a[0] != b[0]:
        return "different", f"Схемы результата различаются: {a[0]} / {b[0]}"
    if not all(EXACT.fullmatch(t) for _, t in a[0]):
        return "unchecked", "Тип или точность вне поддерживаемого набора."
    left, right = a[1], b[1]
    if case.order:
        for i, (x, y) in enumerate(zip(left, right), 1):
            if x != y:
                return "different", f"Позиция {i}: {show(x)} / {show(y)}"
    before, after = Counter(left), Counter(right)
    if before != after:
        row = next(iter((before - after) or (after - before)))
        return "different", f"Строка {show(row)} · до {before[row]} раз, после {after[row]} раз."
    return "match", ("Совпал упорядоченный результат." if case.order else "Совпали строки с учётом кратности.") + " Только на этих данных."


def show(row):
    return "(" + ", ".join("NULL" if v is None else repr(v) if isinstance(v, str) else str(v) for v in row) + ")"
