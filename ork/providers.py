"""Local CLI capabilities. Listing settings never contacts a model provider."""

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
from pathlib import Path

from . import agy
from .common import clean, encode, need, slug

NAMES = ("codex", "claude", "agy")
CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")
AGY_EFFORTS = ("none", *CLAUDE_EFFORTS)
_MAX_CACHE = 8 * 1024 * 1024


class Unavailable(ValueError):
    pass


def executable(provider):
    need(provider in NAMES, "Provider tidak dikenal.")
    path = shutil.which(provider)
    if not path:
        raise Unavailable(f"CLI {provider} tidak ditemukan. Periksa instalasi dan PATH.")
    return path


def valid(name):
    try:
        return slug(name) == clean(name)
    except ValueError:
        return False


def codex_home():
    return Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")


def _read(name, load, home=None):
    home = home or codex_home()
    try:
        fd = os.open(home / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if stat.S_ISREG(info.st_mode) and info.st_size <= _MAX_CACHE:
                data = load(stream)
                if isinstance(data, dict):
                    return data
    except (ValueError, OSError, RecursionError):
        pass
    return {}


def codex_catalog():
    entries = _read("models_cache.json", json.load).get("models")
    models = {}
    for item in entries if isinstance(entries, list) else []:
        if (
            not isinstance(item, dict)
            or item.get("visibility") != "list"
            or not valid(item.get("slug"))
        ):
            continue
        levels = item.get("supported_reasoning_levels")
        efforts = (
            [
                level["effort"]
                for level in levels
                if isinstance(level, dict) and valid(level.get("effort"))
            ]
            if isinstance(levels, list)
            else []
        )
        default = item.get("default_reasoning_level")
        models[item["slug"]] = {
            "id": item["slug"],
            "efforts": efforts,
            "default": default if default in efforts else None,
        }
    return [models[key] for key in sorted(models)]


def _codex_defaults(*, subagent=False):
    cfg = _read("config.toml", tomllib.load)
    profiles = cfg.get("profiles")
    profile = None
    if isinstance(profiles, dict) and isinstance(cfg.get("profile"), str):
        profile = profiles.get(cfg["profile"])
    if not isinstance(profile, dict):
        profile = {}
    model = profile.get("model", cfg.get("model"))
    effort = profile.get("model_reasoning_effort", cfg.get("model_reasoning_effort"))
    # Ork launches workers as separate CLI processes, so Codex won't apply
    # native subagent defaults unless Ork passes them explicitly.
    if subagent:
        for agents in (cfg.get("agents"), profile.get("agents")):
            if isinstance(agents, dict):
                model = agents.get("default_subagent_model", model)
                effort = agents.get("default_subagent_reasoning_effort", effort)
    return model, effort


def _agy(s):
    row = s.one("SELECT value FROM metadata WHERE key='catalog:agy'", optional=True)
    ids = json.loads(row["value"]) if row else []
    result = []
    for name in ids:
        suffix = name.rpartition("-")[2]
        fixed = suffix if suffix in AGY_EFFORTS else None
        result.append(
            {"id": name, "efforts": [fixed] if fixed else list(AGY_EFFORTS), "default": fixed}
        )
    return result


def discover_agy(s):
    """Only a deliberate refresh runs the authenticated CLI. Keep the last good list on failure."""
    path = executable("agy")
    try:
        result = subprocess.run(
            [path, "models"],
            cwd=s.home,
            timeout=20,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            check=True,
            text=True,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise Unavailable(
            "Gagal memuat model AGY. Periksa login dan jalankan agy models."
        ) from None
    ids = list(
        dict.fromkeys(
            name
            for line in result.stdout.splitlines()
            if (name := line.partition("\t")[0]) and "\t" in line and valid(name)
        )
    )
    need(0 < len(ids) <= 512, "Katalog AGY tidak terbaca. Periksa agy models.")
    with s.tx():
        s.sql("INSERT OR REPLACE INTO metadata VALUES('catalog:agy',?)", (encode(ids),))


def catalog(s):
    return {
        "codex": {"installed": bool(shutil.which("codex")), "models": codex_catalog()},
        "claude": {
            "installed": bool(shutil.which("claude")),
            "models": [
                {"id": name, "efforts": list(CLAUDE_EFFORTS) if name != "haiku" else []}
                for name in ("sonnet", "opus", "fable", "haiku")
            ],
        },
        "agy": {
            "installed": bool(shutil.which("agy")),
            "models": _agy(s),
            "connected": agy.connected(),
        },
    }


def choice(provider="codex", model=None, effort=None):
    return {"provider": provider, "model": model, "effort": effort}


def resolve(config, catalogs, *, subagent=False):
    """Resolve known provider defaults before Ork pins the launch settings."""
    provider, model, effort = (config[key] for key in ("provider", "model", "effort"))
    entries = {item["id"]: item for item in catalogs[provider]["models"]}
    if provider == "codex":
        default_model, default_effort = _codex_defaults(subagent=subagent)
        if model is None and valid(default_model) and default_model in entries:
            model = default_model
        if effort is None and model in entries:
            entry = entries[model]
            effort = default_effort if default_effort in entry["efforts"] else entry["default"]
    elif provider == "claude":
        folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
        settings = _read("settings.json", json.load, folder)
        default = os.environ.get("ANTHROPIC_MODEL") or settings.get("model")
        if model is None and valid(default) and default in entries:
            model = default
        level = os.environ.get("CLAUDE_CODE_EFFORT_LEVEL") or settings.get("effortLevel")
        if effort is None and model in entries and level in entries[model]["efforts"]:
            effort = level
    elif provider == "agy":
        if model is None:
            settings = _read("settings.json", json.load, Path.home() / ".gemini/antigravity-cli")
            default = settings.get("model")
            if isinstance(default, str):
                name = re.sub("[^a-z0-9]+", "-", default.lower()).strip("-")
                if name in entries:
                    model = name
        if model in entries and effort is None:
            effort = entries[model]["default"]
    return choice(provider, model, effort)


def check(config, catalogs):
    provider, model, effort = (config[key] for key in ("provider", "model", "effort"))
    if provider not in catalogs:
        raise Unavailable("Provider tidak dikenal.")
    if not catalogs[provider]["installed"]:
        raise Unavailable(f"CLI {provider} tidak ditemukan. Periksa instalasi dan PATH.")
    if provider == "agy" and not catalogs[provider]["connected"]:
        raise Unavailable("Pilih Hubungkan MCP AGY atau jalankan ork models connect agy.")
    if model is None and effort is None:
        return
    entry = next((m for m in catalogs[provider]["models"] if m["id"] == model), None)
    if not entry or not valid(model):
        raise Unavailable("Model tidak tersedia. Periksa ork models atau muat ulang katalog.")
    if effort is not None and effort not in entry["efforts"]:
        raise Unavailable("Reasoning tidak tersedia untuk model ini. Segarkan pilihan model.")


def _effort_profile(effort):
    name = "ork-effort-" + slug(effort)
    home = codex_home()
    path = home / f"{name}.config.toml"
    if not os.path.lexists(path):
        try:
            with tempfile.NamedTemporaryFile(dir=home, mode="w") as temp:
                temp.write(f'model_reasoning_effort = "{effort}"\n')
                temp.flush()
                try:
                    os.link(temp.name, path)
                except FileExistsError:
                    pass
        except OSError as exc:
            raise Unavailable(f"Gagal membuat profil Codex {path}. Periksa izin folder.") from exc
    # Codex persists the operator's workspace trust choices in the active profile.
    # Never create or edit these entries, or accept arbitrary profile overrides.
    profile = _read(path.name, tomllib.load, home)
    projects = profile.pop("projects", {})
    if (
        profile != {"model_reasoning_effort": effort}
        or not isinstance(projects, dict)
        or not all(
            Path(root).is_absolute()
            and entry in ({"trust_level": "trusted"}, {"trust_level": "untrusted"})
            for root, entry in projects.items()
        )
    ):
        raise Unavailable(f"Profil Codex {path} tidak sesuai. Periksa berkas sebelum melanjutkan.")
    return name


def codex_options(config):
    need(config["provider"] == "codex", "Hanya percakapan Codex yang bisa dilanjutkan.")
    args = ["--model", config["model"]] if config["model"] else []
    if config["effort"]:
        args.extend(["--profile", _effort_profile(config["effort"])])
    return args
