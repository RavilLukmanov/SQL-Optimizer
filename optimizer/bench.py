"""CLI and bounded subprocess runner. Input is a fixed case ID only."""
import json
import subprocess
import sys
import time
from statistics import median

from .cases import CASES, FIXTURE
from .compare import compare, contract, show

CONFIG = dict(threads="1", enable_external_access="false", memory_limit="192MB",
              max_temp_directory_size="0B", autoinstall_known_extensions="false",
              autoload_known_extensions="false")


def run(key):
    if not isinstance(key, str) or key not in CASES:
        raise ValueError("Можно выбрать только встроенную демонстрацию.")
    try:
        return json.loads(subprocess.run(
            [sys.executable, "-B", "-m", "optimizer.bench", "--worker", key],
            check=True, capture_output=True, timeout=15, text=True, stdin=subprocess.DEVNULL
        ).stdout)
    except (subprocess.SubprocessError, ValueError):
        raise ValueError("Не проверено. Ошибка эксперимента или превышен лимит 15 с.") from None


def measure(db, sql):
    start = time.perf_counter_ns()
    rows = db.execute(sql).fetchall()
    elapsed = (time.perf_counter_ns() - start) / 1e6
    return elapsed, (tuple((d[0], str(d[1])) for d in db.description), rows)


def verdict(status, times):
    if status != "match":
        return "Сравнение скорости неприменимо."
    (a,b) = map(median, times)
    # Descriptive heuristic, not a significance test.
    mad = [median(abs(t - median(s)) for t in s) for s in times]
    wins = sum((x > y) == (a > b) for x,y in zip(*times))
    if abs(a - b) <= max(.10 * max(a,b), .05, 2 * max(mad)) or wins < 6:
        return "Устойчивого выигрыша не видно. Разница может быть шумом."
    return ("Вариант быстрее" if a > b else "Вариант медленнее") + f" в этой серии в {max(a,b)/min(a,b):.2f}×."


def worker(key):
    if sys.platform != "win32":
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (10, 11))
    import duckdb
    case = CASES[key]
    if not contract(case):
        raise ValueError("Не проверено")
    sql = [case.before, case.after]
    with duckdb.connect(":memory:", config=CONFIG) as db:
        for stmt in FIXTURE:
            db.execute(stmt)
        plans = [db.execute("EXPLAIN " + q).fetchone()[1] for q in sql]
        baseline = [measure(db, q)[1] for q in sql]
        times = [[], []]
        stable = True
        for i in range(8):
            for j in (i % 2, 1 - i % 2):
                ms, output = measure(db, sql[j])
                times[j].append(ms)
                stable &= compare(case, baseline[j], output)[0] == "match"
        status, detail = compare(case, *baseline)
        if not stable:
            status, detail = "unchecked", "Результат не воспроизводится."
        return dict(engine="DuckDB " + duckdb.__version__, case=key, status=status,
                    detail=detail, verdict=verdict(status,times), identical=plans[0] == plans[1],
                    versions=[dict(sql=sql[i], plan=plans[i], count=len(rows), schema=cols,
                                   sample=[show(r) for r in rows[:4]], times=times[i],
                                   median=median(times[i])) for i,(cols,rows) in enumerate(baseline)])


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--worker" and args[1] in CASES:
        print(json.dumps(worker(args[1])))
    elif len(args) == 1 and (args[0] == "all" or args[0] in CASES):
        print(json.dumps([run(k) for k in (CASES if args == ["all"] else args)], ensure_ascii=False, indent=2))
    else:
        sys.exit("Выберите " + " | ".join(["all", *CASES]))
