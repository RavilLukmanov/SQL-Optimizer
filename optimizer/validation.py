"""Local input diagnostics never include input names or values."""
import json
import math


class InputError(ValueError):
    pass


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise InputError("В JSON повторяется ключ. Оставьте одно значение для каждого поля.")
        obj[key] = value
    return obj


def finite_number(text):
    value = float(text)
    if not math.isfinite(value):
        raise InputError("JSON требует конечные числа без NaN и Infinity.")
    return value


def read_json(raw):
    if isinstance(raw, str):
        raw = raw.removeprefix("\ufeff")
    try:
        return json.loads(raw, object_pairs_hook=unique_object,
                          parse_float=finite_number, parse_constant=finite_number)
    except RecursionError:
        raise InputError("Слишком глубокая вложенность JSON. Упростите структуру.") from None
