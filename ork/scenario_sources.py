"""Conservative recognition of small JS, TS and PHP calculations and test literals."""

import json
import re

from .common import encode
from .scenario_contracts import ALIASES, source

IDENT = r"[A-Za-z]\w*"
VALUE = r"""(?:\d{1,9}|true|false|"[\w-]{1,32}"|'[\w-]{1,32}')"""


def examples(folder, changed, php):
    samples = {}
    if php:
        if (folder / "tests").is_symlink():
            return {}
        paths = (folder / "tests").glob("*Test.php")
    else:
        paths = (p for p in folder.glob("*.test.*") if p.suffix in (".ts", ".js", ".mjs"))
    for path in sorted(paths)[:32]:
        if path.relative_to(folder).as_posix() in changed:
            continue
        text = source(path)
        text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.DOTALL)
        if php:
            files = re.findall(
                r"""require_once\s+dirname\(__DIR__\)\s*\.\s*['"]/([\w]+\.php)['"]""", text
            )
            if len(files) != 1:
                continue
            pattern = rf"\$this->assertSame\(\s*(?P<v>{VALUE})\s*,\s*(?P<f>{IDENT})\((?P<a>[^()]{{1,240}})\)\s*\)"
        else:
            imports = dict(
                re.findall(
                    r"""import\s*\{\s*(\w+)\s*\}\s*from\s*['"]\./(\w+\.(?:js|mjs|ts))['"]""", text
                )
            )
            pattern = rf"assert\.(?:strictEqual|equal)\(\s*(?P<f>{IDENT})\((?P<a>[^()]{{1,240}})\)\s*,\s*(?P<v>{VALUE})\s*\)"
        for m in re.finditer(pattern, text):
            file = files[0] if php else imports.get(m["f"])
            args = [arg.strip() for arg in m["a"].split(",")]
            if file and 1 <= len(args) <= 6 and all(re.fullmatch(VALUE, a) for a in args):
                try:
                    row = json.loads(("[" + m["a"] + "]").replace("'", '"'))
                    value = json.loads(m["v"].replace("'", '"'))
                except ValueError:
                    continue
                samples.setdefault((file, m["f"]), {})[encode(row)] = encode(value)
    return samples


def _structures(text):
    structures = {}
    for name, body in re.findall(r"(?:interface|type)\s+(\w+)\s*=?\s*\{([^{}]{1,512})\}", text):
        props = {}
        for field in re.split("[;,\n]", body):
            if not field.strip():
                continue
            match = re.fullmatch(r"\s*(?:readonly\s+)?(\w+)\s*:\s*(\w+)\s*", field)
            if not match:
                break
            props[match[1]] = ALIASES.get(match[2], match[2])
        else:
            structures[name] = props
    return structures


def functions(path):
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", source(path), flags=re.DOTALL)
    php = path.suffix == ".php"
    if php and re.search(r"\b(?:namespace|class|trait)\b", text):
        return
    structs = _structures(text) if not php else {}
    prefix = "" if php else r"export\s+"
    pattern = rf"^{prefix}function\s+(\w+)\s*\(([^()]{{0,512}})\)\s*(?::\s*(\w+)\s*)?\{{"
    for match in re.finditer(pattern, text, re.MULTILINE):
        name, args, returns = match.groups()
        if not re.fullmatch(IDENT, name):
            continue
        params = []
        types = []
        for arg in args.split(","):
            sig = re.fullmatch(
                r"(?:(\w+)\s+)?\$(\w+)" if php else r"(\w+)(?:\s*:\s*(\w+))?", arg.strip()
            )
            if not sig:
                break
            params.append(sig[2 if php else 1])
            types.append(sig[1 if php else 2])
        else:
            if not 1 <= len(params) <= 6:
                continue
            end = match.end()
            depth = 1
            while depth and end < min(match.end() + 8193, len(text)):
                depth += (text[end] == "{") - (text[end] == "}")
                end += 1
            body = text[match.end() : end - 1]
            if depth or len(body) > 8192 or "return" not in body:
                continue
            if re.search(
                r"\b(?:new|global|yield|await|include|require|echo|print|delete|throw|while|for|foreach|eval|exit|process|globalThis)\b|`|\+\+|--|[.\]]\w*\s*=(?!=)|\$\w+\s*\(",
                body,
            ):
                continue
            if any(
                call
                not in {
                    "if",
                    "return",
                    "ceil",
                    "floor",
                    "round",
                    "min",
                    "max",
                    "abs",
                    "intdiv",
                    "Number",
                }
                for call in re.findall(r"\b(\w+)\s*\(", body)
            ):
                continue
            edges = [
                (key, int(value))
                for key, value in re.findall(
                    r"""\b(\w+)['"\]]*\s*(?:[<>]=?|[/%]|===?)\s*(\d{1,9})\b""", body
                )
            ]
            yield name, tuple(params), types, structs, returns, edges
