"""Observe real browser submissions, JSON responses and rendered fields on loopback."""

import json
import socket
import time

from . import behavior, browser, e2e_plan, folders, qa_plan, qa_server, scenario_contracts
from .common import encode, need, unique_keys


def _read(data, path):
    for part in e2e_plan.parts(path):
        try:
            data = data[part]
        except (KeyError, TypeError, IndexError):
            return None
    return data


def _issue(kind, path, expected=None, actual=None):
    issue = {"kind": kind, "path": path}
    if expected is not None:
        issue.update(expected=expected, actual=actual)
    return issue


def _parse(raw):
    need(raw and len(raw) <= 65536, "Ukuran JSON di luar batas.")
    value = json.loads(raw, object_pairs_hook=unique_keys)
    behavior._canonical(value, 65536)
    return value


def _measure(context, origin, config, plan, index, api, timeout):
    allowed = {"post": None, "page": None}
    posts = []
    blocked = []
    changed = []

    def route_request(route):
        req = route.request
        if qa_plan._origin(req.url) == origin:
            if (
                req.method == "GET"
                and req.resource_type not in ("fetch", "xhr")
                and (req.resource_type != "document" or req.url == allowed["page"])
            ):
                route.continue_()
                return
            if req.url == allowed["post"] and req.method == "POST" and not posts:
                posts.append(req)
                route.continue_()
                return
        blocked.append(True)
        route.abort("blockedbyclient")

    def inspect(response):
        if response.header_value("x-ork-build") != plan["build_id"] or 300 <= response.status < 400:
            changed.append(True)

    def block_socket(ws):
        blocked.append(True)
        ws.close()

    context.route("**/*", route_request)
    context.route_web_socket("**/*", block_socket)
    context.on("response", inspect)
    context.set_default_timeout(timeout)
    page = context.new_page()
    outputs = []
    previous = None
    pages = [config, *config.get("steps", [])]
    plans = [plan, *plan.get("steps", [])]
    for number, (step, check) in enumerate(zip(pages, plans, strict=True), 1):
        posts.clear()
        allowed["page"] = origin + step["page"]
        issues, evidence = _step(
            page,
            origin,
            step,
            check,
            plan["inputs"][index],
            index,
            api,
            timeout,
            previous,
            allowed,
            posts,
        )
        allowed["post"] = None
        need(not changed, "Identitas build e2e berubah atau terjadi pengalihan.")
        need(not blocked, "Koneksi di luar skenario e2e diblokir.")
        outputs.append(evidence)
        if issues:
            if len(pages) > 1:
                for issue in issues:
                    issue.update(step=number, page=step["page"], operation=step["operation"])
            break
        previous = evidence["response"]
    return (
        issues,
        e2e_plan.digest(outputs[0] if len(pages) == 1 else outputs),
        len(outputs) - bool(issues),
    )


def _step(page, origin, config, plan, initial, index, api, timeout, previous, allowed, posts):
    contract = plan["contract"]
    url = origin + contract["route"]
    issues = []
    evidence = {}
    input_row = initial
    stage = "page"
    try:
        if "via" in config:
            carry = config["carry"]
            input_row = {
                name: _read(previous, carry[name]) if name in carry else initial[name]
                for name in contract["request"]["properties"]
            }
            if not scenario_contracts.valid(input_row, contract["request"]):
                return [_issue("request", "carry")], evidence
            with page.expect_response(
                lambda r: r.url == allowed["page"] and r.request.is_navigation_request()
            ) as navigation:
                page.locator("css=" + config["via"]).click()
            response = navigation.value
            page.wait_for_url(allowed["page"])
        else:
            response = page.goto(allowed["page"])
        need(response and response.ok and page.url == allowed["page"], "Halaman e2e tidak sesuai.")
        if "via" not in config:
            for key, value in input_row.items():
                stage = key
                element = page.locator(f'[name="{key}"]')
                if type(value) is bool:
                    element.set_checked(value)
                elif type(value) is int:
                    element.fill(str(value))
                else:
                    element.select_option(value)
        allowed["post"] = url
        stage = "submit"
        with page.expect_response(lambda r: r.url == url and r.request.method == "POST") as pending:
            page.locator("css=" + config["submit"]).click()
        response = pending.value
        stage = "response"
        evidence["status"] = response.status
        if response.status != 200:
            issues.append(_issue("http", "status", 200, response.status))
        elif (
            response.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            issues.append(_issue("http", "content-type"))
        else:
            try:
                data = _parse(response.body())
            except (ValueError, RecursionError):
                issues.append(_issue("schema", "$"))
            else:
                evidence["response"] = data
                if path := scenario_contracts.violation(data, contract["response"]):
                    issues.append(_issue("schema", path))
                else:
                    for key, expected in plan["expected"][index].items():
                        actual = _read(data, key)
                        if encode(actual) != encode(expected):
                            issues.append(_issue("business", key, expected, actual))
                    for key, selector in config["display"].items():
                        stage = key
                        value = _read(data, key)
                        if value is None:
                            issues.append(_issue("schema", key))
                            continue
                        expected = value if isinstance(value, str) else encode(value)
                        element = page.locator("css=" + selector)
                        element.wait_for(state="visible")
                        try:
                            api.expect(element).to_have_text(
                                expected, use_inner_text=True, timeout=timeout
                            )
                        except AssertionError:
                            pass
                        text = element.inner_text().strip()
                        behavior._canonical(text, 1024)
                        evidence.setdefault("display", {})[key] = text
                        if text != expected or not element.is_visible():
                            issues.append(_issue("display", key, expected, text))
    except api.TimeoutError:
        issues.append(_issue("interaction", stage))
    if len(posts) != 1:
        issues.append(_issue("request", "POST"))
    else:
        req = posts[0]
        try:
            actual = _parse(req.post_data_buffer)
        except (ValueError, RecursionError):
            actual = None
        if req.headers.get("content-type", "").split(";")[
            0
        ].strip().lower() != "application/json" or encode(actual) != encode(input_row):
            issues.append(_issue("request", "payload"))
        evidence["request"] = actual
    return issues, evidence


def _exercise(origin, config, plan, deadline):
    from playwright import sync_api as api

    outputs = []
    examples = {}
    failed = []
    completed = 0
    with api.sync_playwright() as pw, browser._launch(pw.chromium, origin) as chromium:
        for index, row in enumerate(plan["inputs"]):
            remaining = int((deadline - time.monotonic()) * 1000)
            need(remaining > 0, "Batas waktu e2e tercapai.")
            with chromium.new_context(service_workers="block", accept_downloads=False) as context:
                issues, output, count = _measure(
                    context, origin, config, plan, index, api, min(1500, remaining)
                )
            outputs.append(output)
            completed += count
            if issues:
                failed.append(index)
                for issue in issues:
                    if len(examples) < 6:
                        examples.setdefault(issue["kind"], {"index": index, "input": row, **issue})
    need(time.monotonic() <= deadline, "Batas waktu e2e tercapai.")
    plan.update(
        cases=len(outputs),
        mismatches=len(failed),
        failed_indexes=failed,
        completed_steps=completed,
        examples=list(examples.values()),
        outputs_sha256=e2e_plan.digest(outputs),
        state="FAIL" if failed else "PASS",
    )


def run(root, backend, tool, plan):
    config = tool["e2e"]
    manifest = folders._scan(folders._directory(root), set(), checkout=True)
    build = folders._fingerprint(manifest).removeprefix("folder:")
    plan["build_id"] = build
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
    readiness = {
        "url": origin + config["page"],
        "steps": [{"action": "layout"}],
        "timeout_ms": 1000,
    }
    deadline = time.monotonic() + tool["timeout"]
    server = {"argv": config["server"], "timeout": min(30, tool["timeout"])}
    with qa_server._server(
        server, root / backend, origin, build, readiness, integration_root=root
    ) as process:
        try:
            from playwright import sync_api as api
        except ImportError:
            raise ValueError("Pasang Playwright untuk e2e.") from None
        need(hasattr(api.BrowserContext, "route_web_socket"), "Perbarui Playwright untuk e2e.")
        try:
            _exercise(origin, config, plan, deadline)
        except (api.Error, RuntimeError):
            raise ValueError("Browser e2e gagal. Periksa Chromium, halaman dan selector.") from None
        need(process.poll() is None, "Server e2e berhenti.")
    qa_server._check_files(root, manifest)
