"""Read a bounded, local OpenAPI subset without executing project code."""

import hashlib
import json
import re

from .common import encode, unique_keys

TYPES = {"integer": int, "boolean": bool, "string": str}
ALIASES = {
    "int": "integer",
    "number": "integer",
    "bool": "boolean",
    "str": "string",
    "dict": "object",
    "array": "object",
}


def source(path):
    try:
        if not path.is_symlink() and path.is_file() and path.stat().st_size <= 131072:
            return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        pass
    return ""


def normalize(name):
    return name.replace("_", "").lower()


def _schema(doc, schema, request, depth=0, budget=None):
    if budget is None:
        budget = [64]
    budget[0] -= 1
    if depth > 5 or budget[0] < 0 or not isinstance(schema, dict):
        raise ValueError
    if set(schema) == {"$ref"}:
        name = re.fullmatch(r"#/components/schemas/([\w.-]+)", schema["$ref"])
        if not name:
            raise ValueError
        schema = doc["components"]["schemas"][name[1]]
    fields = set(schema) - {"type", "title", "description", "example"}
    kind = schema["type"]
    if kind == "array" and not request:
        if fields - {"items", "minItems", "maxItems"}:
            raise ValueError
        lo, hi = schema.get("minItems", 0), schema.get("maxItems", 128)
        if type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi <= 128:
            raise ValueError
        return {
            "type": "array",
            "items": _schema(doc, schema["items"], False, depth + 1, budget),
            "minItems": lo,
            "maxItems": hi,
        }
    if kind == "object" and (not request or not depth):
        props = schema["properties"]
        if (
            fields - {"properties", "required", "additionalProperties"}
            or schema.get("additionalProperties", False) is not False
            or not isinstance(props, dict)
            or not isinstance(schema["required"], list)
            or not 1 <= len(props) <= 6
            or set(schema["required"]) != set(props)
            or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", p) for p in props)
            or len(set(map(normalize, props))) != len(props)
        ):
            raise ValueError
        return {
            "type": kind,
            "properties": {
                k: _schema(doc, props[k], request, depth + 1, budget) for k in sorted(props)
            },
        }
    if kind not in TYPES or (request and not depth):
        raise ValueError
    if fields == {"enum"} and kind == "string":
        values = schema["enum"]
        if (
            isinstance(values, list)
            and 1 <= len(values) <= 24
            and all(re.fullmatch(r"[A-Za-z0-9_-]{1,32}", v) for v in values)
        ):
            return {"type": kind, "enum": sorted(set(values))}
    if fields == {"minimum", "maximum"} and kind == "integer":
        lo, hi = schema["minimum"], schema["maximum"]
        if type(lo) is type(hi) is int and -(10**9) <= lo <= hi <= 10**9:
            return {"type": kind, "minimum": lo, "maximum": hi}
    if not fields and (not request or kind == "boolean"):
        return {"type": kind}
    raise ValueError


def operations(folder, changed):
    if "openapi.json" in changed:
        return {}
    try:
        doc = json.loads(source(folder / "openapi.json"), object_pairs_hook=unique_keys)
        if not doc["openapi"].startswith("3.") or len(doc["paths"]) > 128:
            return {}
        result = {}
        for route, methods in doc["paths"].items():
            if "post" not in methods or not re.fullmatch(r"/[\w/-]{1,100}", route):
                continue
            try:
                op = methods["post"]
                operation = op["operationId"]
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", operation):
                    continue
                key = normalize(operation)
                if key in result:
                    return {}
                result[key] = None
                contract = {
                    "operation": operation,
                    "route": route,
                    "request": _schema(
                        doc, op["requestBody"]["content"]["application/json"]["schema"], True
                    ),
                    "response": _schema(
                        doc, op["responses"]["200"]["content"]["application/json"]["schema"], False
                    ),
                }
                contract["digest"] = hashlib.sha256(encode(contract).encode()).hexdigest()
                result[key] = contract
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return result
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}


def compatible(annotation, kind):
    return not annotation or ALIASES.get(annotation, annotation) == kind


def binding(contract, params, types, structures, returns):
    props = contract["request"]["properties"]
    names = {normalize(p): p for p in props}
    output = contract["response"]

    def matches(name, obj):
        if name in structures:
            return obj["type"] == "object" and structures[name] == {
                p: s["type"] for p, s in obj["properties"].items()
            }
        return compatible(name, obj["type"])

    if not matches(returns, output):
        return None
    if (
        len(params) == 1
        and (types[0] or normalize(params[0]) not in names)
        and matches(types[0], contract["request"])
    ):
        return "object"
    if len(params) == len(props) and set(map(normalize, params)) == set(names):
        order = [names[normalize(p)] for p in params]
        if all(compatible(t, props[p]["type"]) for t, p in zip(types, order, strict=True)):
            return order


def samples(contract):
    columns = []
    for spec in contract["request"]["properties"].values():
        if spec["type"] == "integer":
            columns.append([spec["minimum"], spec["maximum"]])
        elif spec["type"] == "boolean":
            columns.append([False, True])
        else:
            columns.append(spec["enum"])
    return [[col[i % len(col)] for col in columns] for i in range(max(map(len, columns)))]


def violation(value, spec, path="$"):
    """Return the first invalid field, never persist arbitrary response bodies."""
    kind = spec["type"]
    if kind == "object":
        props = spec["properties"]
        if not isinstance(value, dict):
            return path
        for key, child in props.items():
            field = f"{path}.{key}"
            if key not in value:
                return field
            if problem := violation(value[key], child, field):
                return problem
        return path if value.keys() != props.keys() else None
    if kind == "array":
        if not isinstance(value, list) or not spec["minItems"] <= len(value) <= spec["maxItems"]:
            return path
        for index, item in enumerate(value):
            if problem := violation(item, spec["items"], f"{path}[{index}]"):
                return problem
        return None
    if (
        type(value) is not TYPES[kind]
        or ("enum" in spec and value not in spec["enum"])
        or ("minimum" in spec and not spec["minimum"] <= value <= spec["maximum"])
    ):
        return path


def valid(value, spec):
    return violation(value, spec) is None
