"""Only these immutable, manually reviewed pairs can be benchmarked."""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Case:
    title: str
    why: str
    before: str
    after: str
    order: tuple = ()


CASES = MappingProxyType({
    "day": Case("Границы дня",
        "Вместо форматирования каждой даты проверяем диапазон. Есть NULL, обе полуночи и последняя микросекунда 29 февраля.",
        """SELECT count(*) AS n, sum(amount) AS total FROM sales
WHERE strftime(ts, '%Y-%m-%d') = '2024-02-29'""",
        """SELECT count(*) AS n, sum(amount) AS total FROM sales
WHERE ts >= TIMESTAMP '2024-02-29'
  AND ts < TIMESTAMP '2024-03-01'"""),
    "aggregate": Case("Две суммы за проход",
        "Два скалярных подзапроса заменены на FILTER. Обе суммы игнорируют NULL. Сравните число сканирований и стоимость вычисления фильтров.",
        """SELECT (SELECT sum(amount) FROM sales WHERE dept = 1) AS a,
       (SELECT sum(amount) FROM sales WHERE dept = 2) AS b""",
        """SELECT sum(amount) FILTER (WHERE dept = 1) AS a,
       sum(amount) FILTER (WHERE dept = 2) AS b FROM sales"""),
    "top": Case("Первые 20 строк",
        "FETCH и LIMIT при одинаковом полном порядке. Уникальный id разрешает равенство сумм. Движок может построить одинаковый план.",
        """SELECT id, amount FROM sales
ORDER BY amount DESC NULLS LAST, id FETCH FIRST 20 ROWS ONLY""",
        """SELECT id, amount FROM sales
ORDER BY amount DESC NULLS LAST, id LIMIT 20""", ("amount","id")),
    "wide": Case("Лишняя сортировка",
        "Для точной суммы DECIMAL порядок не нужен. Проверяем заведомо сомнительную идею предварительно упорядочить данные. Сортировка может добавить работу.",
        "SELECT sum(amount) AS total FROM sales",
        """SELECT sum(amount) AS total
FROM (SELECT amount FROM sales ORDER BY amount) AS sorted_sales"""),
    "duplicates": Case("Ловушка JOIN",
        "Намеренная ошибка. EXISTS учитывает покупателя один раз, JOIN повторяет его для каждого совпадения. В том числе повторяются строки с NULL.",
        """SELECT c.id, c.city FROM clients c
WHERE EXISTS (SELECT 1 FROM tags t WHERE t.cid = c.id)""",
        """SELECT c.id, c.city FROM clients c
JOIN tags t ON t.cid = c.id"""),
    "nulls": Case("NULL в NOT IN",
        "Намеренная ошибка. Среди ключей есть NULL. Для отсутствующего ключа NOT IN даёт UNKNOWN, тогда как NOT EXISTS истинно.",
        "SELECT id FROM clients WHERE id NOT IN (SELECT cid FROM tags)",
        """SELECT c.id FROM clients c WHERE NOT EXISTS
(SELECT 1 FROM tags t WHERE t.cid = c.id)"""),
})

# Private bootstrap only. No input from HTTP, the CLI or the editor.
FIXTURE = (
    """CREATE TEMP TABLE sales AS
    SELECT i AS id, i % 12 AS dept,
      CASE WHEN i % 101 = 0 THEN NULL ELSE (i % 9000)::DECIMAL(14,2) END AS amount,
      CASE WHEN i = 0 THEN NULL WHEN i = 1 THEN TIMESTAMP '2024-02-29'
           WHEN i = 2 THEN TIMESTAMP '2024-02-29 23:59:59.999999'
           WHEN i = 3 THEN TIMESTAMP '2024-03-01'
           WHEN i = 4 THEN TIMESTAMP '2024-02-28 23:59:59.999999'
           ELSE TIMESTAMP '2024-01-01' + i * INTERVAL '30 seconds' END AS ts
    FROM range(300000) t(i)""",
    "CREATE TEMP TABLE clients AS SELECT * FROM (VALUES (1,NULL),(2,'Тула'),(3,'Омск')) t(id,city)",
    "CREATE TEMP TABLE tags AS SELECT * FROM (VALUES (1),(1),(2),(NULL)) t(cid)",
)
