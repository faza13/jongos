"""Versioned worker instructions. A task keeps its reviewed version across retries."""

import json

from .common import clean, encode, need, slug


def add_commands(commands):
    actions = commands.add_parser("profile", help="Kelola profil worker").add_subparsers(
        dest="action", required=True
    )
    actions.add_parser("list")
    for action in ("add", "edit", "delete"):
        p = actions.add_parser(action)
        p.add_argument("name" if action == "add" else "ref")
        if action != "delete":
            p.add_argument("instructions")
            p.add_argument("--skill", action="append", default=[])
            p.add_argument(
                "--tool", action="append", default=[], help="Referensi alat alias:skenario@revisi"
            )


def handle(s, a):
    if a.action == "list":
        return list_profiles(s)
    if a.action == "delete":
        return delete(s, a.ref)
    if a.action == "edit":
        return save(
            s, a.ref.partition("@")[0], a.instructions, a.skill, tools=a.tool, previous=a.ref
        )
    return save(s, a.name, a.instructions, a.skill, tools=a.tool)


def list_profiles(s):
    return [
        json.loads(row["body"])
        for row in s.rows("SELECT body FROM worker_profiles WHERE active ORDER BY name")
    ]


def selected(s, ref, project=None):
    need(isinstance(ref, str), "Pilih revisi profil dari ork profile list.")
    row = s.one("SELECT body FROM worker_profiles WHERE ref=? AND active", ref, optional=True)
    need(row, "Profil berubah atau tidak tersedia. Periksa ork profile list.")
    profile = json.loads(row["body"])
    if project:
        from . import catalog

        for tool in profile.get("tools", []):
            catalog.check_ref(s, project, tool)
    return profile


def assigned(s, tid):
    row = s.one(
        """SELECT body FROM task_profiles JOIN worker_profiles USING(ref)
                   WHERE task_id=?""",
        tid,
        optional=True,
    )
    return json.loads(row["body"]) if row else None


def save(s, name, instructions, skills, *, previous=None, tools=None):
    slug(name)
    need(isinstance(skills, list) and len(skills) <= 12, "Pilih maksimal 12 skill.")
    skills = list(dict.fromkeys(slug(item) for item in skills))
    if tools is None:
        tools = []
    need(
        isinstance(tools, list) and len(tools) <= 12 and all(isinstance(t, str) for t in tools),
        "Pilih maksimal 12 alat.",
    )
    with s.tx():
        if tools:
            from . import catalog

            alias = tools[0].partition(":")[0]
            for tool in tools:
                catalog.check_ref(s, alias, tool)
        if previous is not None:
            need(selected(s, previous)["name"] == name, "Nama profil berbeda.")
            s.sql("UPDATE worker_profiles SET active=0 WHERE ref=?", (previous,))
        else:
            need(
                not s.one(
                    "SELECT ref FROM worker_profiles WHERE name=? AND active", name, optional=True
                ),
                "Profil sudah ada. Gunakan edit dengan revisi terbaru.",
            )
        rev = s.one("SELECT count(*)+1 n FROM worker_profiles WHERE name=?", name)["n"]
        ref = f"{name}@{rev}"
        profile = {
            "name": name,
            "ref": ref,
            "instructions": clean(instructions, 4000),
            "skills": skills,
        }
        if tools:
            profile["tools"] = list(dict.fromkeys(tools))
        s.sql(
            "INSERT INTO worker_profiles(ref,name,body) VALUES(?,?,?)", (ref, name, encode(profile))
        )
        s.event(None, "profile", f"Profil disimpan · {ref}")
        return profile


def delete(s, ref):
    with s.tx():
        selected(s, ref)
        s.sql("UPDATE worker_profiles SET active=0 WHERE ref=?", (ref,))
        s.event(None, "profile", f"Profil dihapus · {ref}")
        return {"deleted": ref}
