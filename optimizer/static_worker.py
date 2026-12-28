"""Separate process, stdin only. No connection to a database."""
import json
import sys

from .analysis import analyze
from .validation import InputError, read_json
from .xplan import parse_plan


def check(mode, payload):
    try:
        if mode == "/import":
            from .importer import load
            try:
                return dict(schema=load(**payload))
            except InputError as exc:
                return dict(error=str(exc))
            except Exception:
                return dict(error="Проверьте формат, заголовки и значения выгрузки.")
        if mode == "/plans":
            from .xplan import compare
            return dict(nodes=compare(**payload))
        if mode == "/verify":
            from .verify import script, manual
            try:
                return dict(sql=script(**payload))
            except ValueError as exc:
                return dict(reason=str(exc), manual=manual(payload["before"],payload["after"]))
        schema = read_json(payload["schema"].strip() or "{}")
        if not isinstance(schema, dict):
            raise ValueError("Схема должна быть JSON-объектом.")
        if mode == "/plan":
            return parse_plan(payload["plan"], schema)
        result = analyze(payload["sql"], payload["dialect"], schema)
        if mode == "/review":
            from .xplan import priority
            if payload["dialect"] != "oracle":
                raise ValueError("Совместный разбор доступен только для Oracle.")
            result["priority"] = priority(parse_plan(payload["plan"], schema))
        return result
    except json.JSONDecodeError:
        return {"error": "Проверьте синтаксис JSON со схемой."}
    except ValueError as exc:
        return {"error": str(exc)}
    except Exception:
        return {"error": "Не проверено. Уточните диалект или упростите синтаксис."}


if __name__ == "__main__":
    if sys.platform != "win32":
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (3,4))
    print(json.dumps(check(sys.argv[1], json.load(sys.stdin))))
