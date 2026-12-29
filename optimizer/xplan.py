"""Import one English DBMS_XPLAN text table without guessing missing statistics."""
import re
from decimal import Decimal, localcontext
from .analysis import metadata, schema_object

EXAMPLE = """SQL_ID  synthetic, child number 0
Plan hash value: 123456
------------------------------------------------------------------------------------
| Id  | Operation         | Name   | Starts | E-Rows | A-Rows | A-Time     | Buffers |
------------------------------------------------------------------------------------
|   0 | SELECT STATEMENT  |        |      1 |        |    400 |00:00:00.03 |      60 |
|*  1 |  TABLE ACCESS FULL| ORDERS |      2 |      5 |    400 |00:00:00.02 |      60 |
------------------------------------------------------------------------------------
Predicate Information (identified by operation id):
---------------------------------------------------
   1 - filter(TRUNC("PLACED_AT")=TO_DATE('2024-02-29','YYYY-MM-DD'))"""


def decimal_count(s):
    # Preserve the bounded mantissa before computing a delta. A compact
    # counter is still approximate to the underlying Oracle value.
    # Preserve the pre-existing Python parser's unitless decimals and
    # ASCII spacing, adding only T/P/E and exact intermediate arithmetic.
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGTPE]?)", s or "", re.I | re.ASCII)
    if m and len(m[1]) <= 20:
        power = " KMGTPE".index(m[2].upper() if m[2] else " ")
        # 20 mantissa chars + at most 18 exponent digits, with room for
        # subtraction of unlike scales. Do not lose a small delta at 1e18.
        with localcontext() as ctx:
            ctx.prec = 60
            return Decimal(m[1]).scaleb(3 * power)


def number(s):
    value = decimal_count(s)
    if value is not None:
        return float(value)


def parse_plan(source, schema=None):
    if len(source)>96000 or "\x00" in source:
        raise ValueError("Нужен текст плана до 96 000 символов.")
    data = metadata({} if schema is None else schema)
    headers, nodes, stack = [], {}, []
    schema_nodes = {}
    orphan_ids = set()
    predicate = False
    aliases = False
    current = None
    for line_no, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("Query Block Name / Object Alias"):
            aliases, predicate, current = True, False, None
            continue
        if aliases:
            if not stripped or not stripped.strip("- "):
                continue
            match = re.fullmatch(r"(\d+)\s*-\s*(\S+)(?:\s+/\s+(.+))?", stripped)
            if match:
                node = nodes.get(match[1])
                if node is None:
                    orphan_ids.add(match[1])
                    continue
                block, alias = match[2], match[3]
                if ((node['block'] and node['block'] != block) or
                        (alias and node['alias'] and node['alias'] != alias)):
                    raise ValueError("Противоречивые блоки или Alias одного Id. Проверьте вывод +ALIAS.")
                node['block'] = block
                if alias:
                    node['alias'] = alias
                continue
            if re.match(r"\d", stripped):
                raise ValueError("Неполная строка +ALIAS. Проверьте переносы.")
            aliases = False
        if stripped.startswith("Predicate Information"):
            predicate = True
            continue
        if predicate and (re.match(r"(Column Projection|Query Block|Outline Data|Note$|Peeked Binds|Hint Report|Remote SQL|Partition Start)",stripped,re.I)
                          or re.match(r"[A-Za-z]", stripped) and not line.startswith(" ")):
            predicate = False; current = None
        if headers and not predicate and stripped.startswith("|") and not stripped.endswith("|"):
            raise ValueError("Оборвана строка плана. Скопируйте таблицу целиком без переносов.")
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [x.strip() for x in stripped[1:-1].split("|")]
            if cells[:2] == ["Id", "Operation"]:
                if headers:
                    raise ValueError("Вставьте один план с одной таблицей операций.")
                if len(set(cells))!=len(cells):
                    raise ValueError("Заголовки столбцов повторяются.")
                headers = cells
                continue
            if not headers or predicate:
                continue
            if len(headers) != len(cells):
                raise ValueError("Повреждённая таблица плана. Отключите перенос строк.")
            row = dict(zip(headers, cells))
            for k in ("Starts","A-Rows","Buffers","A-Time","E-Rows","Rows","Time"):
                if k in row and not row[k].strip("- "):
                    row[k] = None
            for field in ("Starts","A-Rows","Buffers","E-Rows","Rows"):
                if row.get(field) and number(row[field]) is None:
                    raise ValueError("Повреждён числовой счётчик плана.")
            raw = line.split("|")[2]
            indent = len(raw)-len(raw.lstrip())
            while stack and stack[-1][0] >= indent:
                stack.pop()
            key = row["Id"].strip("*- ")
            if not re.fullmatch(r"0|[1-9][0-9]*", key) or key in nodes:
                raise ValueError("Неоднозначный Id узла.")
            if len(nodes)>=1000:
                raise ValueError("В плане больше 1000 операций. Нужен один полный план до 1000 узлов.")
            if len(stack)>80:
                raise ValueError("Глубина плана превышает 80 уровней. Проверьте отступы.")
            if len(key)>8 or not row["Operation"]:
                raise ValueError("Слишком сложный план или отсутствует операция.")
            node = nodes[key] = dict(id=key, line=line_no, operation=row["Operation"],
                                     name=row.get("Name"), inactive="-" in row["Id"],
                                     estimate=row.get("E-Rows", row.get("Rows")),
                                     cost=next((v for k, v in row.items() if k.startswith("Cost")), None),
                                     time_est=row.get("Time"), starts=row.get("Starts"),
                                     actual=row.get("A-Rows"), elapsed=row.get("A-Time"),
                                     buffers=row.get("Buffers"), predicate="", notes=[])
            for field,label in [('alias','Alias'),('memory','Used-Mem'),('temp','Used-Tmp'),
                                ('optimal','OMem'),('onepass','1Mem'),('temp_est','TempSpc'),
                                ('pstart','Pstart'),('pstop','Pstop'),('queue','TQ')]:
                val=row.get(label)
                node[field]=val if val and val.strip('- ') else None
            node.update(parent=stack[-1][1] if stack else None, depth=len(stack))
            stack.append((indent,key))
            notes = node["notes"]
            if node["elapsed"] and not re.fullmatch(r"[0-9]+:[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?", node["elapsed"]):
                node["elapsed"] = None
                notes.append("Формат A-Time не распознан. Время исключено из наблюдений.")
            e, a, s = map(number, [node["estimate"], node["actual"], node["starts"]])
            node.update(block=None, access=[], filter=[], per_start=None)
            metrics = {"Starts":"starts","A-Rows":"actual","A-Time":"elapsed","Buffers":"buffers"}
            node["missing"] = [label for label,key in metrics.items() if not node[key]]
            if node["inactive"]:
                notes.append("Неактивная ветвь. Не используйте её оценки как наблюдение.")
            elif s == 0:
                notes.append("Starts = 0. Операция не запускалась по этим счётчикам. Деление невозможно.")
            elif s and a is not None:
                node["per_start"] = a/s
                if s >= 100 and number(node["buffers"]):
                    notes.append(f"Повторные запуски: {s:g}. Buffers / Starts ≈ {number(node['buffers'])/s:.3g}. Проверьте внешний поток строк и повторный поиск.")
            elif a is not None:
                notes.append("Нет Starts. Сравнивать суммарные A-Rows с E-Rows за запуск нельзя.")
            if not node["inactive"] and a is None:
                notes.append("Нет A-Rows. Фактическое число строк неизвестно.")
            if not node["inactive"] and e is None:
                notes.append("Нет оценки строк. Отклонение оценить нельзя.")
            if e and s and a is not None and not node["inactive"]:
                ratio = a / s / e
                if ratio >= 10 or ratio <= .1:
                    notes.append(f"A-Rows / Starts относительно E-Rows ≈ {ratio:.3g}×. Проверьте селективность, перекос и статистику.")
            if "TABLE ACCESS FULL" in node["operation"]:
                notes.append("Полный просмотр может быть выгоден. Сверьте долю выборки и Buffers.")
            name = node["name"] or ""
            matched_name, entry = schema_object(data, name) if node["operation"].startswith(("TABLE ACCESS", "MAT_VIEW ")) else (None,{})
            # Only the schema description is shared. Measurements and
            # predicates belong to each operation, including repeated scans.
            if entry and matched_name in schema_nodes:
                node["schema_ref"] = schema_nodes[matched_name]
            elif entry:
                schema_nodes[matched_name] = key
                notes.append("Колонки по имени объекта: " + ", ".join(f"{c} {t}" for c, t in entry["columns"].items()))
                if matched_name != name.upper():
                    notes.append("Выгрузка: " + matched_name + ". OWNER в плане не указан; подтвердите физический объект.")
                if entry["indexes"]:
                    notes.append("Ключи имеющихся индексов: " + " · ".join(", ".join(k) for k in entry["indexes"]))
        elif predicate:
            match = re.match(r"(\d+)\s*-\s*(.*)", stripped)
            if match:
                current = nodes.get(match[1])
                if current is None:
                    orphan_ids.add(match[1])
                stripped = match[2]
            elif not stripped or not line.startswith(" "):
                current = None
            if current:
                kind = re.match(r"(access|filter)\s*[(]",stripped,re.I)
                if kind:
                    category = kind[1].lower()
                    current[category].append(stripped)
                elif current["predicate"] and current.get("_category"):
                    current[current["_category"]][-1] += " " + stripped
                current["_category"] = category if kind else current.get("_category")
                current["predicate"] += (" " if current["predicate"] else "") + stripped
    if not nodes:
        raise ValueError("Нет таблицы Id | Operation. Нужен текст одного DBMS_XPLAN на английском.")
    for n in nodes.values():
        n.pop("_category",None)
        if n["filter"] and not n["access"] and not n["inactive"] and number(n["buffers"]):
            n["notes"].insert(1,"Виден filter без access на этом узле. Сверьте объём чтения с числом выданных строк и условиями дочерних операций.")
    observed = any(n["actual"] or n["elapsed"] or n["buffers"] or n["starts"] for n in nodes.values())
    return dict(nodes=list(nodes.values()), observed=observed, orphan_ids=sorted(orphan_ids))


def predicate_key(value):
    """Ignore spacing near comparisons, never inside quoted identifiers or literals."""
    if len(value)>4096 or re.search(r"(?i)\bq'",value):
        return value
    # Only remove horizontal space adjacent to operators outside quotes.
    out=[]
    quote=None
    for i,c in enumerate(value):
        if quote:
            if c==quote:
                quote=None
        elif c in ("'",'"'):
            quote=c
        elif c==' ' and ((out and out[-1] in '=<>') or value[i+1:i+2] in ['=','<','>']):
            continue
        out.append(c)
    return value if quote else ''.join(out)


def identity(node):
    op = ' '.join(node['operation'].split())
    name = node['name'] or ''
    if op.startswith('PX SEND ') and re.fullmatch(r':TQ[0-9]+',name):
        name = ':TQ'
    return op,name,node['alias'] or '',node.get('block') or ''


def align(left,right):
    from collections import defaultdict
    def children(nodes):
        index=defaultdict(lambda:defaultdict(list))
        for node in nodes:
            index[node['parent']][identity(node)].append(node)
        return index

    a,b=children(left),children(right)
    # Intern unordered subtrees in one shared namespace, bottom up.
    # IDs, counters and PX queue numbers never decide sibling identity.
    intern = {}
    def signatures(nodes,index):
        result = {}
        for node in reversed(nodes):
            sub = index.get(node['id'], {})
            children = tuple(sorted(result[c['id']] for group in sub.values() for c in group))
            key = (identity(node), predicate_key(node['predicate']), children)
            result[node['id']] = intern.setdefault(key, len(intern))
        return result

    trees = signatures(left,a), signatures(right,b)
    pairs,used={},set()
    ambiguous=[set(),set()]
    pending=[(None,None)]
    while pending:
        x,y=pending.pop()
        for key in a[x].keys() & b[y].keys():
            groups=a[x][key],b[y][key]
            if len(groups[0])==len(groups[1])==1:
                matches=[(groups[0][0],groups[1][0],'parent')]
            else:
                indices=[defaultdict(list),defaultdict(list)]
                for side,group in enumerate(groups):
                    for n in group:
                        ambiguous[side].add(n['id'])
                        branches=(a,b)[side].get(n['id'],{})
                        shape=trees[side][n["id"]] + 1 if branches else 0
                        pred=predicate_key(n['predicate'])
                        if shape or pred:
                            indices[side][shape,pred].append(n)
                l,r=indices
                matches=[(l[k][0],r[k][0],'branch' if k[0] else 'predicate')
                         for k in l.keys() & r.keys() if len(l[k])==len(r[k])==1]
            for old,new,reason in matches:
                pairs[old['id']]=(new,reason)
                used.add(new['id'])
                pending.append((old['id'],new['id']))
                for side,n in enumerate((old,new)):
                    ambiguous[side].discard(n['id'])
    # Cross-parent hints only for globally unique, qualified table leaves.
    # Never rescue a leaf from an unresolved sibling group.
    def leaves(nodes,index,uncertain):
        groups = defaultdict(list)
        for n in nodes:
            if n['parent'] in uncertain:
                uncertain.add(n['id'])
            if (n['operation'].startswith('TABLE ACCESS ') and n['name']
                    and re.fullmatch(r'[\w$#]+@[\w$#]+',n['alias'] or '')):
                groups[identity(n)].append(n)
        return {k:v[0] for k,v in groups.items() if len(v)==1
                and v[0]['id'] not in uncertain and not v[0]['inactive']
                and not index.get(v[0]['id'])}

    l,r = leaves(left,a,ambiguous[0]), leaves(right,b,ambiguous[1])
    def anchors(nodes, known):
        result = {None: None}
        for n in nodes:
            result[n['id']] = n['id'] if n['id'] in known else result[n['parent']]
        return result

    before_anchor,after_anchor = anchors(left,pairs),anchors(right,used)
    for key in l.keys() & r.keys():
        old,new = l[key],r[key]
        anchor = before_anchor[old['id']]
        if (pairs[anchor][0]['id'] if anchor is not None else None) != after_anchor[new['id']]:
            continue
        if (old['id'] in pairs or new['id'] in used or
                old['parent'] is None or new['parent'] is None or
                old['parent'] in pairs or new['parent'] in used or
                predicate_key(old['predicate']) != predicate_key(new['predicate'])):
            continue
        pairs[old['id']] = (new,'relocated')
        used.add(new['id'])
    return pairs,used,ambiguous


def compare(before,after):
    left,right=[parse_plan(text)['nodes'] for text in (before,after)]
    pairs,used,ambiguous=align(left,right)
    fields = 'inactive starts estimate cost time_est actual buffers elapsed predicate memory temp optimal onepass temp_est pstart pstop queue'.split()
    output = []
    for side, nodes in enumerate((left,right)):
        for n in nodes:
            if side and n['id'] in used:
                continue
            if n['parent'] in ambiguous[side]:
                ambiguous[side].add(n['id'])
            old = None if side else n
            new,reason = (n,None) if side else pairs.get(n['id'],(None,None))
            state = 'added' if side else 'removed'
            changes = []
            if old and new:
                state = 'paired'
                changes = [k for k in fields if old[k] != new[k]]
            elif n['id'] in ambiguous[side]:
                state = 'ambiguous'
            delta = None
            if old and new and reason != "relocated" and not (old["inactive"] or new["inactive"]):
                values = [decimal_count(v["buffers"]) for v in (old,new)]
                if None not in values and all(number(v["starts"]) for v in (old,new)):
                    # Subtract before converting to the approximate JSON/UI
                    # number, rather than subtracting two rounded floats.
                    with localcontext() as ctx:
                        ctx.prec = 60
                        delta = float(values[1]-values[0])
            output.append(dict(reason=reason,buffer_delta=delta,id=n['id'], before=old, after=new, changes=changes, match=state))
    return output


def priority(plan):
    """Rank by row-estimate discrepancy only, never infer SQL lineage."""
    ranked = []
    for n in plan["nodes"]:
        e, a = number(n["estimate"]), n["per_start"]
        if e and a is not None and not n["inactive"]:
            ratio = a / e
            if ratio >= 10 or ratio <= .1:
                ranked.append((max(ratio, 1/ratio if ratio else float("inf")), n))
    if not ranked:
        return "Нет сопоставимых расхождений от 10 раз. Проверьте наличие Starts, E-Rows и A-Rows в ALLSTATS LAST."
    _, n = max(ranked, key=lambda pair: pair[0])
    return (f"Сначала узел {n['id']} · строка плана {n['line']} · {n['operation']}. "
            f"Оценка E-Rows {n['estimate']}, наблюдение A-Rows {n['actual']} / Starts {n['starts']} ≈ {n['per_start']:.4g}. "
            "Наибольшее относительное расхождение. Сверьте access/filter, селективность и значения bind. Это не оценка времени.")
