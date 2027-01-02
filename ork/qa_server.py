"""Run a catalog or operator-approved server in its own process group."""

import hashlib
import os
import signal
import socket
import stat
import subprocess
import tempfile
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from . import browser, probe_files
from .common import need
from .sources import git_environment


@contextmanager
def _server(config, root, origin, build, plan, *, integration_root=None):
    argv = config["argv"]
    timeout = config.get("timeout", 120)
    need(type(timeout) is int and 1 <= timeout <= 900, "Batas waktu server 1 sampai 900 detik.")
    url = urlsplit(origin)
    host = "127.0.0.1" if url.hostname == "localhost" else url.hostname
    with socket.socket(socket.AF_INET6 if host == "::1" else socket.AF_INET) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((host, url.port))
    env = dict(git_environment(), ORK_TEST_ROOT=str(root), ORK_QA_ORIGIN=origin, ORK_QA_BUILD=build)
    if integration_root is not None:
        env["ORK_INTEGRATION_ROOT"] = str(integration_root)
    with tempfile.TemporaryFile() as output:
        child = subprocess.Popen(
            argv,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + timeout
            while True:
                if child.poll() is not None:
                    output.seek(max(0, output.seek(0, os.SEEK_END) - 800))
                    raise ValueError(
                        "Server QA berhenti. "
                        + probe_files.safe(output.read().decode(errors="replace"))
                    )
                try:
                    browser.preflight(plan, build)
                    break
                except ValueError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.25)
            yield child
        finally:
            # The command may itself be a launcher. Stop only this new process group.
            try:
                os.killpg(child.pid, signal.SIGTERM)
                child.wait(timeout=3)
            except (subprocess.TimeoutExpired, ProcessLookupError):
                pass
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()


def _check_files(root, manifest):
    """Build outputs may be new. The supplied source files must stay identical."""
    for name, (mode, digest) in sorted(manifest.items()):
        path = root / name
        info = path.lstat()
        need(info.st_mode == mode, "Jenis atau izin berkas input server berubah.")
        if stat.S_ISDIR(mode):
            continue
        need(stat.S_ISREG(mode) and info.st_nlink == 1, "Gunakan berkas biasa tanpa tautan.")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
            need(
                hashlib.file_digest(source, "sha256").hexdigest() == digest,
                "Berkas input server berubah saat pengujian.",
            )
