import base64
import csv
import io
from .validation import InputError, read_json
import re
import zipfile
import xml.etree.ElementTree as ET
from .analysis import metadata


def sheet(raw):
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(raw, validate=True))) as z:
        def xml(path):
            with z.open('xl/'+path) as f:
                data = f.read(1500001)
            if len(data)>1500000 or b'<!' in data or b'\0' in data:
                raise ValueError
            return ET.fromstring(data)
        def content(cell):
            return ''.join(t.text or '' for t in cell.iterfind('.//{*}t'))
        strings = [content(x) for x in xml('sharedStrings.xml')] if 'xl/sharedStrings.xml' in z.namelist() else []
        headers = {}
        budget = 500000
        for row in xml('worksheets/sheet1.xml').iterfind('.//{*}row'):
            values = {}
            for c in row.findall('{*}c'):
                if c.find('{*}f') is not None:
                    raise ValueError
                v = c.findtext('{*}v') or content(c)
                budget -= len(strings[int(v)] if c.get("t")=="s" else v)
                if budget<0:
                    raise ValueError
                values[re.sub('[0-9]', '', c.attrib['r'])] = strings[int(v)] if c.get('t')=='s' else v
            if not headers:
                headers = values
            elif values:
                yield {name:values.get(i,'') for i,name in headers.items()}


def csv_records(raw):
    rows = csv.reader(io.StringIO(raw.lstrip('\ufeff'), newline=''), strict=True)
    try:
        names = [s.strip().lower() for s in next(rows, [])]
        if not names or not all(names) or len(set(names)) != len(names):
            raise InputError("CSV содержит пустые или повторяющиеся заголовки. Проверьте первую строку.")
        if not {'table_name', 'column_name'} <= set(names):
            raise InputError("CSV требует TABLE_NAME и COLUMN_NAME. Разделитель — запятая.")
        for values in rows:
            if not values:
                continue
            if len(values) != len(names):
                raise InputError(f"Строка CSV {rows.line_num}. Ожидалось полей {len(names)}, получено {len(values)}. Проверьте запятые.")
            yield dict(zip(names, values))
    except csv.Error:
        raise InputError(f"Ошибка CSV около строки {rows.line_num}. Проверьте кавычки и длину полей.") from None


def load(fmt, raw):
    if isinstance(raw, str) and "\x00" in raw:
        raise InputError("Нулевой символ в выгрузке. Проверьте кодировку UTF-8.")
    if fmt=='json':
        rows = read_json(raw)
        if isinstance(rows,dict):
            metadata(rows)
            return rows
    elif fmt=='csv':
        rows = csv_records(raw)
    elif fmt=='xlsx':
        rows = sheet(raw)
    else:
        raise ValueError
    tables, groups = {}, {}
    text_fields = {"owner", "table_name", "column_name", "data_type", "kind", "key_name",
                   "ref_table", "ref_column", "direction", "nullable"}
    for record in rows:
        if not isinstance(record, dict) or any(not k.isascii() or not k.strip() for k in record):
            raise InputError("Нужны записи с именованными полями TABLE_NAME и COLUMN_NAME.")
        r = {}
        for field, value in record.items():
            key = field.strip().lower()
            if key in r:
                raise InputError("Повтор поля выгрузки без учёта регистра. Проверьте имена полей.")
            if isinstance(value, (bool, list, dict)) or (key in text_fields and value is not None and not isinstance(value, str)):
                raise InputError("Имена и типы колонок должны быть строками. Вложенные значения не поддерживаются.")
            r[key] = str(value if value is not None else '').strip()
            if '\x00' in r[key]:
                raise InputError("Нулевой символ в значении поля выгрузки.")
        if any(not r.get(k,'').isascii() for k in ('owner','table_name','column_name')):
            raise InputError("Для схемы нужны простые имена ASCII без кавычек.")
        name = '.'.join(filter(None,[r.get('owner'),r['table_name']])).upper()
        col = r['column_name'].upper()
        if not col or not r['table_name']:
            raise ValueError
        t = tables.setdefault(name,dict(columns={},unique=[],indexes=[],details={},keys=[]))
        typ = r.get('data_type','').upper()
        if t['columns'].setdefault(col,typ)!=typ:
            raise ValueError
        t['details'][col] = {k:r[k] for k in ('nullable','num_distinct','num_nulls','num_rows','last_analyzed','data_length','data_precision','data_scale') if r.get(k)}
        if r.get('kind'):
            groups.setdefault((name,r['kind'],r['key_name']),[]).append(
                dict(column=col,position=int(r['pos']),target=r.get('ref_table'),field=r.get('ref_column'),direction=r.get('direction'),key_size=r.get('key_size','')))
    for (name,kind,key), parts in groups.items():
        parts.sort(key=lambda x:x['position'])
        t = tables[name]
        t['keys'].append(dict(kind=kind,name=key,parts=parts))
        if [p['position'] for p in parts]==list(range(1,len(parts)+1)) and kind=='I':
            t['indexes'].append([p['column'] for p in parts])
        # Only a complete, explicitly sized constraint from the dictionary
        # can become unique; legacy exports remain descriptive, not proof.
        if (kind in ('P','U') and key and parts and
                all(p['key_size']==str(len(parts)) for p in parts) and
                [p['position'] for p in parts]==list(range(1,len(parts)+1)) and
                len({p['column'] for p in parts})==len(parts)):
            t['unique'].append([p['column'] for p in parts])
    if not tables:
        raise InputError("Нет строк с колонками. Добавьте данные после заголовков.")
    metadata(tables)
    return tables
