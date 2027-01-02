"""Propose an E2E catalog entry from bounded static files. Never launch the application."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from . import e2e_plan, scenario_contracts
from .common import need, unique_keys


class _Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.form = None
        self.submit = []
        self.inputs = []
        self.links = []
        self.outputs = []
        self.ids = set()
        self.inside = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        need(len(values) == len(attrs), "Atribut HTML ganda.")
        ident = values.get("id")
        if ident:
            need(ident not in self.ids, "ID HTML ganda.")
            self.ids.add(ident)
        if tag == "form":
            need(self.form is None, "Pilih satu formulir per halaman.")
            self.form = values
            self.inside = True
        kind = values.get("type", "submit" if tag == "button" else "text")
        if self.inside and tag in ("input", "button") and kind == "submit":
            self.submit.append(ident)
        if self.inside and tag in ("input", "select") and values.get("name"):
            self.inputs.append(values["name"])
        if tag == "a" and values.get("href"):
            self.links.append((ident, values["href"]))
        if tag == "output" or "data-field" in values:
            self.outputs.append((ident, values.get("data-field") or values.get("name")))

    def handle_endtag(self, tag):
        if tag == "form":
            self.inside = False


def _one(items, description):
    need(len(items) == 1 and items[0], f"Perlu tepat satu {description} yang jelas.")
    return items[0]


def _leaves(spec, prefix=""):
    if spec["type"] == "object":
        for key, child in spec["properties"].items():
            yield from _leaves(child, prefix + "." + key if prefix else key)
    elif spec["type"] != "array":
        yield prefix


def _match(spec, name):
    return _one(
        [
            key
            for key in _leaves(spec)
            if scenario_contracts.normalize(key.split(".")[-1])
            == scenario_contracts.normalize(name)
        ],
        "kolom untuk " + name,
    )


def _pages(api, web):
    try:
        doc = json.loads(
            scenario_contracts.source(api / "openapi.json"), object_pairs_hook=unique_keys
        )
    except (ValueError, RecursionError):
        raise ValueError("Periksa openapi.json backend.") from None
    specs = scenario_contracts.operations(api, set())
    pages = []
    path = "/"
    previous = None
    link = ""
    initial = {}
    while True:
        need(
            len(pages) < 4 and all(p["page"] != path for p in pages),
            "Navigasi berulang atau lebih dari empat halaman.",
        )
        html = scenario_contracts.source(web / ("index.html" if path == "/" else path[1:]))
        page = _Page(html)
        need(
            page.form is not None and (page.form.get("method") or "").lower() == "post",
            "Perlu form POST.",
        )
        route = page.form.get("action")
        contract = _one(
            [s for s in specs.values() if s and s["route"] == route], "operasi POST OpenAPI"
        )
        operation = doc["paths"][route]["post"]
        need(len(page.inputs) == len(set(page.inputs)), "Nama kontrol ganda.")
        props = contract["request"]["properties"]
        display = {}
        for ident, field in page.outputs:
            need(ident, "Output memerlukan id.")
            key = field or _match(contract["response"], ident)
            need(key not in display, "Pemetaan output ganda.")
            display[key] = "#" + ident
        rules = operation.get("x-ork-rules", {})
        step = {
            "page": path,
            "operation": contract["operation"],
            "submit": "#" + _one(page.submit, "tombol submit dengan id"),
            "display": display,
            "rules": rules,
        }
        if "x-ork-rules" not in operation:
            step["schema_only"] = True
        if not previous:
            initial = props
            need(set(page.inputs) == set(props), "Nama kontrol harus cocok dengan masukan OpenAPI.")
        else:
            step["via"] = "#" + link
            step["carry"] = {k: _match(previous["response"], k) for k in props if k not in initial}
        pages.append(step)
        if not page.links:
            return pages
        link, path = _one(page.links, "tautan ke halaman berikutnya")
        need(
            link and re.fullmatch(r"/[a-zA-Z0-9_-]+\.html", path),
            "Gunakan tautan ber-ID ke halaman HTML lokal.",
        )
        previous = contract


def detect(api, web, frontend, argv):
    pages = _pages(api, web)
    server = _one(
        [
            name
            for name in ("server.py", "server.js", "server.mjs")
            if scenario_contracts.source(api / name)
        ],
        "server di akar backend",
    )
    if server.endswith(".py"):
        python = (
            argv[0] if re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(argv[0]).name) else "python3"
        )
        command = [python, "-B", server]
    else:
        command = ["node", server]
    result = {**pages[0], "frontend": frontend, "server": command}
    if len(pages) > 1:
        result["steps"] = pages[1:]
    e2e_plan.validate(result)
    return result
