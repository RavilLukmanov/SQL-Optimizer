"""Oracle review prompts. No SQL generation or execution."""
import re
from collections import Counter
from sqlglot import exp as E


def inspect(tree, scopes, resolve, note, correlated):
    def hint(node, code, title, detail, level="средняя"):
        note(node, title, detail, code, level)

    for union in tree.find_all(E.Union):
        a, b = union.this, union.expression
        if (union.args.get("distinct") is False and all(
                isinstance(q, E.Select) and q.args.get("where") and not q.args.get("joins")
                and isinstance(q.args.get("from_"), E.From) for q in (a,b))
                and a.args["from_"] == b.args["from_"] and a.expressions == b.expressions):
            hint(union, "branches", "Пересечение ветвей UNION ALL",
                 "Одинаковый источник и проекция. Сосчитайте строки, проходящие оба фильтра. OR уберёт повторное прохождение, UNION удалит и исходные дубли.")

    repeated = Counter()
    for scope in scopes.values():
        q = scope.expression
        if not isinstance(q, E.Select):
            continue
        parent = scope.parent
        if correlated(scope):
            key = (id(parent), q)
            repeated[key] += 1
            if repeated[key] == 2:
                hint(q, "repeat", "Повтор коррелированного блока",
                     "Сверьте Starts обоих блоков. Проверьте одну агрегацию на ключ и LEFT JOIN. Дубли справа размножают строки, COUNT пустого набора даёт 0 вместо NULL.")
        if (isinstance(q.parent, E.Exists) and len(q.expressions)==1
                and isinstance(q.expressions[0].unalias(), E.Count)
                and not any(v for k,v in q.args.items() if k not in {"expressions","from_","where","joins"})):
            hint(q, "exist_count", "EXISTS проверяет строку COUNT",
                 "Без группировки COUNT возвращает строку даже для пустого набора. NOT EXISTS тогда ложен. Для поиска совпадений рассмотрите SELECT 1 с тем же FROM и WHERE. Это изменит смысл.", "высокая")
        group = q.args.get("group")
        if group and group.expressions and all(isinstance(c,E.Column) for c in group.expressions):
            if (q.args.get("distinct") and Counter(group.expressions)==Counter(q.expressions)
                    and not any(v for k,v in group.args.items() if k!="expressions")):
                hint(q, "group", "DISTINCT поверх ключей группы",
                     "Проверьте вариант без DISTINCT при обычной группировке по всей проекции. Исключите ROLLUP и потери ключей. NULL образует одну группу. Оптимизатор уже мог убрать операцию.")
            if q.args.get("order"):
                hint(q.args["order"], "sort", "Порядок после группировки",
                     "Ищите SORT ORDER BY и Used-Tmp. GROUP BY не гарантирует порядок. Сохраните ORDER BY для выдачи и TOP-N, проверьте ничьи и NULLS FIRST/LAST.", "низкая")
        where = q.args.get("where")
        if not where:
            continue
        term = where.this.unnest()
        arms = [side.unnest() for side in (term.this,term.expression)] if isinstance(term,E.Or) else []
        if arms and all(isinstance(t,E.EQ) and isinstance(t.this,E.Column)
                        and not any(i.quoted for i in t.this.parts)
                        and isinstance(t.expression,E.Literal) for t in arms) and (
                arms[0].this.name.upper()!=arms[1].this.name.upper()
                or (arms[0].this.table and arms[1].this.table and
                    arms[0].this.table.upper()!=arms[1].this.table.upper())):
            hint(term, "overlap", "OR по разным колонкам",
                 "Измерьте селективность ветвей и пересечение. UNION ALL повторит общие строки, а AND NOT первого условия потеряет строки при UNKNOWN. Проверьте преобразование OR в плане.")
        for n in scope.find_all(E.Between,E.GT,E.GTE,E.LT,E.LTE):
            col, bound = n.this, n.expression
            if isinstance(col, E.Literal) and isinstance(bound, E.Column):
                col, bound = bound, col
            if n.find_ancestor(E.Where) is not where or not isinstance(col,E.Column) or col.this.quoted:
                continue
            typ = resolve(col)[1]
            if isinstance(n,E.Between):
                # Do not describe an exclusion as a positive date interval.
                if n.find_ancestor(E.Not,E.Where) is not where:
                    continue
                end = n.args.get("high")
                if typ=="DATE" and isinstance(end,E.DateStrToDate) and isinstance(end.this,E.Literal):
                    hint(n,"midnight","Верхняя граница DATE",
                         "BETWEEN включает полночь, но пропускает полдень последнего дня при границе без времени. Если нужен весь день, проверьте >= начала и < следующих суток. Это изменение результата.")
            elif (isinstance(bound,E.Literal) and bound.is_number and
                  re.fullmatch(r"(?:N?VARCHAR2|N?CHAR)(?:\s*\(\s*\d+(?:\s+(?:CHAR|BYTE))?\s*\))?", typ or "")):
                hint(n,"conversion","Числовая граница для текста",
                     "Проверьте TO_NUMBER в filter, NLS и нечисловые строки. Текстовый порядок '10' и '2' отличается от числового. Замена типа может изменить выборку.")
