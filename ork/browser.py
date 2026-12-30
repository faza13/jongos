"""Exercise a local browser against a single task and record the result."""

import http.client
import json
import os
import re
import socket
import ssl
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import probe_files
from .common import encode, need, now, slug, uid
from .qa_plan import ACTIONS, _origin, _validate


def preflight(plan, content_hash):
    """Cek kesiapan awal saja. Browser tetap memeriksa seluruh respons aktual."""
    origin, timeout, _ = _validate(plan)
    url = urlsplit(plan["url"])
    port = urlsplit(origin).port
    # Samakan pemetaan localhost dengan Chrome. Pertahankan Host dan nama TLS asli.
    address = "127.0.0.1" if url.hostname == "localhost" else url.hostname
    path = url.path or "/"
    if url.query:
        path += "?" + url.query
    conn = http.client.HTTPConnection(url.hostname, port, timeout=timeout / 1000)
    try:
        conn.sock = socket.create_connection((address, port), timeout=timeout / 1000)
        if url.scheme == "https":
            conn.sock = ssl.create_default_context().wrap_socket(
                conn.sock, server_hostname=url.hostname
            )
        # Tanpa proksi, kredensial, pengalihan atau pengiriman hash yang diharapkan.
        conn.request("HEAD", quote(path, safe="/?:@!$&'()*+,;=%[]"), headers={"Host": url.netloc})
        with conn.getresponse() as response:
            need(
                200 <= response.status < 300,
                f"QA belum dimulai. HEAD mendapat HTTP {response.status}. "
                "Gunakan URL akhir yang mendukung HEAD tanpa pengalihan.",
            )
            need(
                response.getheader("X-Ork-Build") == content_hash,
                "QA belum dimulai. Pastikan server uji dibuat dari isi tugas terkini "
                "dan mengirim X-Ork-Build yang sesuai pada respons HEAD.",
            )
    except (OSError, http.client.HTTPException):
        raise ValueError("QA belum dimulai. Periksa server lokal, TLS dan dukungan HEAD.") from None
    finally:
        conn.close()


def _save(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(data)


def _launch(chromium, origin):
    from playwright.sync_api import Error

    # Playwright hanya merutekan permintaan pertama dalam rantai pengalihan.
    # Batasi juga koneksi langsung Chrome ke origin ini, termasuk untuk loopback.
    args = [
        "--proxy-server=http://blocked.invalid:1",
        f"--proxy-bypass-list=<-loopback>;{origin}",
        (
            "--host-resolver-rules=MAP localhost 127.0.0.1, EXCLUDE 127.0.0.1, "
            "EXCLUDE [::1], MAP * ~NOTFOUND"
        ),
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--disable-quic",
    ]
    try:
        return chromium.launch(headless=True, args=args, timeout=10000)
    except Error:
        return chromium.launch(channel="chrome", headless=True, args=args, timeout=10000)


def _perform(page, step, report, expect):
    action = step["action"]
    if action == "open":
        response = page.goto(step["url"], wait_until="load")
        if response is None:
            return False, "Tidak ada respons HTTP"
        if "content_hash" in report:
            build = response.header_value("x-ork-build")
            report["build_id"] = build if build and re.fullmatch(r"[a-f0-9]{64}", build) else None
            if report["build_id"] != report["content_hash"]:
                return False, "Build tidak sesuai. Periksa X-Ork-Build."
        return response.ok, f"HTTP {response.status}"
    if action == "screenshot":
        path = Path(report["report_path"]).with_name(f"layar-{len(report['screenshots']) + 1}.png")
        data = page.screenshot(animations="disabled", full_page=False)
        if len(data) > 16 * 1024 * 1024:
            return False, "Tangkapan layar melebihi 16 MiB"
        try:
            _save(path, data)
        except OSError:
            return False, "Tangkapan layar gagal disimpan"
        report["screenshots"].append(str(path))
        return True, str(path)
    if action == "layout":
        width, available = page.locator("html").evaluate("el => [el.scrollWidth, el.clientWidth]")
        return width <= available, f"Lebar halaman {width} px, area tersedia {available} px"

    element = page.locator("css=" + step["selector"])
    if action == "scroll_into_view":
        element.scroll_into_view_if_needed()
        return True, "Elemen digulir ke area tampilan"
    if action == "expect_cell":
        element = element.locator(
            f":scope > tbody > tr:nth-child({step['row']}) > :nth-child({step['column']})"
        )
    if action == "fill":
        element.fill(step["value"])
        ok = element.input_value() == step["value"]
        return ok, "Isian sesuai" if ok else "Isian berbeda"
    if action == "select":
        values = element.select_option(value=step["value"])
        ok = step["value"] in values
        return ok, "Opsi terpilih" if ok else "Opsi tidak terpilih"
    if action == "check":
        element.check()
        return True, "Pilihan dicentang"
    if action == "click":
        element.click()
        return True, "Klik berhasil"
    element.wait_for(state="visible")
    if action == "expect_visible":
        return True, "Elemen terlihat"
    if action in ("expect_text", "expect_cell"):
        try:
            expect(element).to_have_text(
                step["text"], use_inner_text=True, timeout=report["timeout_ms"]
            )
            ok = True
        except AssertionError:
            ok = False
        text = element.evaluate("el => el.innerText.slice(0, 602)")
        return ok, text[:300] + ("…" if len(text) > 300 else "")
    box = element.bounding_box()
    if not box:
        return False, "Ukuran elemen tidak tersedia"
    x, y, width, height = (box[k] for k in ("x", "y", "width", "height"))
    viewport = report["viewport"]
    inside = 0 <= x <= viewport["width"] - width and 0 <= y <= viewport["height"] - height
    return inside, f"x={x:g}, y={y:g}, lebar={width:g}, tinggi={height:g} px"


def _exercise(context, plan, report, api):
    origin = report["origin"]
    timeout = report["timeout_ms"]

    def inspect(request):
        if _origin(request.url) != origin:
            report["blocked"] = True

    def route_request(route):
        if _origin(route.request.url) == origin:
            route.continue_()
        else:
            report["blocked"] = True
            route.abort("blockedbyclient")

    def block_socket(socket):
        report["blocked"] = True
        socket.close()

    def inspect_build(response):
        if (
            response.request.resource_type in ("document", "xhr", "fetch")
            and response.header_value("x-ork-build") != report["content_hash"]
        ):
            report["build_changed"] = True

    if "content_hash" in report:
        context.on("response", inspect_build)
    context.set_default_timeout(timeout)
    context.on("request", inspect)
    context.route("**/*", route_request)
    context.route_web_socket("**/*", block_socket)
    page = context.new_page()

    def record(step):
        action = step["action"]
        expected = "HTTP 2xx" if action == "open" else ACTIONS[action][1]
        result = {"action": action, "expected": step.get("text", expected)}
        if "selector" in step:
            result["selector"] = step["selector"]
        if action == "expect_cell":
            result.update(row=step["row"], column=step["column"])
        try:
            ok, actual = _perform(page, step, report, api.expect)
        except api.TimeoutError:
            ok, actual = False, f"Batas waktu {timeout} ms tercapai"
        except api.Error:
            ok, actual = False, "Browser gagal menjalankan aksi. Periksa halaman dan selector."
        if report.get("build_changed") and action != "screenshot":
            ok, actual = False, "Build respons tidak sesuai. Periksa X-Ork-Build."
        result.update(state="PASS" if ok else "FAIL", actual=probe_files.safe(actual))
        report["steps"].append(result)
        return ok

    steps = [{"action": "open", "url": plan["url"]}, *plan["steps"]]
    if steps[-1]["action"] != "layout":
        steps.append({"action": "layout"})
    for step in steps:
        if not record(step) or report["blocked"]:
            break
    record({"action": "screenshot"})


def _browse(plan, report):
    try:
        from playwright import sync_api as api
    except ImportError:
        return "Pasang Playwright Python di lingkungan Ork untuk menjalankan QA."
    if not hasattr(api.BrowserContext, "route_web_socket"):
        return "Gunakan Playwright Python dengan dukungan route_web_socket."
    try:
        with (
            api.sync_playwright() as playwright,
            _launch(playwright.chromium, report["origin"]) as browser,
            browser.new_context(
                viewport=report["viewport"], service_workers="block", accept_downloads=False
            ) as context,
        ):
            _exercise(context, plan, report, api)
    except (api.Error, OSError):
        return "Periksa instalasi Playwright, Chromium atau Google Chrome lokal."


def run(s, task, plan, binding):
    task_id = task["id"]
    origin, timeout, viewport = _validate(plan)
    directory = Path(tempfile.mkdtemp(prefix=f"qa-{task['id']}-", dir=s.home))
    path = directory / "report.json"
    report = {
        "task_id": task["id"],
        "origin": origin,
        "timeout_ms": timeout,
        "viewport": viewport,
        "steps": [],
        "blocked": False,
        "screenshots": [],
        "report_path": str(path),
    }
    if binding:
        report.update(
            {
                k: binding[k]
                for k in (
                    "run_id",
                    "attempt_id",
                    "revision",
                    "qa_task_id",
                    "qa_attempt_id",
                    "qa_revision",
                    "plan_hash",
                    "plan_version",
                    "content_hash",
                    "scenario_id",
                )
                if k in binding
            }
        )
    else:
        report.update(
            run_id=uid("qa-"), attempt_id=task["attempt_id"], mode="direct", started_at=now()
        )
    failure = _browse(plan, report)
    if report.get("build_changed"):
        report["steps"].append(
            {
                "action": "build",
                "state": "FAIL",
                "expected": report["content_hash"],
                "actual": "X-Ork-Build tidak cocok.",
            }
        )
    if failure:
        report["steps"].append(
            {"action": "browser", "expected": "Browser siap", "actual": failure, "state": "FAIL"}
        )
    if report["blocked"]:
        report["steps"].append(
            {
                "action": "network",
                "expected": f"Hanya HTTP(S) di {origin}",
                "actual": "Permintaan di luar origin atau WebSocket diblokir",
                "state": "FAIL",
            }
        )
    report["state"] = (
        "PASS"
        if report["steps"] and all(st["state"] == "PASS" for st in report["steps"])
        else "FAIL"
    )
    _save(path, json.dumps(report, indent=2).encode())
    with s.tx():
        if not binding:
            artifacts = {
                str(p): probe_files.artifact(s.home, p) for p in (path, *report["screenshots"])
            }
            s.sql(
                "INSERT INTO metadata VALUES(?,?)",
                (
                    "browser:" + task_id + ":" + report["run_id"],
                    encode({"report": report, "artifacts": artifacts}),
                ),
            )
        s.event(
            task_id,
            "browser_qa",
            f"QA browser · {report['state']} · {report['run_id']} · {path}",
            detail={"checks": [f"{step['action']} · {step['state']}" for step in report["steps"]]},
        )
    return report


def history(s, tid):
    results = []
    for row in s.rows(
        "SELECT value FROM metadata WHERE key GLOB ? ORDER BY rowid DESC",
        "browser:" + slug(tid) + ":*",
    ):
        record = json.loads(row["value"])
        report = record["report"]
        try:
            need(
                all(probe_files.artifact(s.home, k) == v for k, v in record["artifacts"].items()),
                "Artefak QA berubah.",
            )
        except (OSError, ValueError):
            report.update(recorded_state=report["state"], state="STALE")
        results.append(report)
    return results
