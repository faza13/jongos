"""Move live project references within the registry transaction."""

import json

from . import lab_data
from .common import encode, need, slug


def _pinned_projects(s, old, new):
    # Keep the reviewed device/inode pairs even if the folder has been replaced.
    for table in ("project_tools", "recurring"):
        for row in s.rows(f"SELECT rowid,identity FROM {table} WHERE project=?", old):
            identity = json.loads(row["identity"])
            identity[0]["alias"] = new
            s.sql(
                f"UPDATE {table} SET project=?,identity=? WHERE rowid=?",
                (new, encode(identity), row["rowid"]),
            )


def _settings(s, old, new):
    s.sql("UPDATE token_budgets SET key=? WHERE scope='project' AND key=?", (new, old))
    s.sql("UPDATE metadata SET key=? WHERE key=?", ("verification:" + new, "verification:" + old))

    def tool(ref):
        return new + ref[len(old) :] if ref.startswith(old + ":") else ref

    key = "integration-review:"
    policy = s.one("SELECT value FROM metadata WHERE key=?", key + old, optional=True)
    if policy:
        s.sql(
            "UPDATE metadata SET key=?,value=? WHERE key=?",
            (key + new, tool(policy["value"]), key + old),
        )
    for row in s.rows("SELECT ref,body FROM worker_profiles WHERE active"):
        profile = json.loads(row["body"])
        tools = [tool(ref) for ref in profile.get("tools", [])]
        if tools != profile.get("tools", []):
            profile["tools"] = tools
            s.sql("UPDATE worker_profiles SET body=? WHERE ref=?", (encode(profile), row["ref"]))


def _drafts(s, old, new):
    # Stage identifiers, paths and user-authored text may also equal the alias.
    for row in s.rows(
        "SELECT key,value FROM metadata WHERE key GLOB 'plan:*' OR key GLOB 'workflow:*'"
    ):
        record = json.loads(row["value"])
        draft = record.get("draft", record)
        changed = False
        for stage in draft["stages"]:
            if stage["project"] == old:
                stage["project"] = new
                changed = True
        if changed:
            s.sql("UPDATE metadata SET value=? WHERE key=?", (encode(record), row["key"]))

    if s.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='git_drafts'", optional=True):
        for row in s.rows("SELECT request_id,body FROM git_drafts WHERE project=?", old):
            draft = json.loads(row["body"])
            need(draft["state"] not in ("pushing", "publishing"), "Tunggu pengiriman Git selesai.")
            draft["project"] = new
            s.sql(
                "UPDATE git_drafts SET project=?,body=? WHERE request_id=? AND project=?",
                (new, encode(draft), row["request_id"], old),
            )


def _move_references(s, old, new):
    need(
        not s.one("SELECT 1 FROM metadata WHERE key=?", "diff-pending:" + old, optional=True),
        "Selesaikan pemulihan perubahan proyek sebelum mengganti alias.",
    )
    lab_data.rename_reviews(s, old, new)
    s.sql("PRAGMA defer_foreign_keys=ON")
    s.sql("UPDATE projects SET alias=? WHERE alias=?", (new, old))
    for table in ("tasks", "project_notes"):
        s.sql(f"UPDATE {table} SET project=? WHERE project=?", (new, old))
    s.sql(
        """UPDATE metadata SET value=json_set(value,'$.project',?)
             WHERE key GLOB 'diff:*' AND json_extract(value,'$.project')=?""",
        (new, old),
    )
    _pinned_projects(s, old, new)
    _settings(s, old, new)
    _drafts(s, old, new)


def rename_project(self, alias, new_alias, *, expected_root=None):
    slug(new_alias)
    with self.tx():
        row = self.project(alias)
        self._require_idle_project(row, expected_root)
        need(alias != new_alias, "Masukkan alias yang berbeda.")
        need(
            not self.one("SELECT 1 FROM projects WHERE alias=?", new_alias, optional=True),
            "Alias sudah dipakai oleh proyek aktif atau nonaktif. Pilih alias lain.",
        )
        _move_references(self, alias, new_alias)
        self.event(None, "project_renamed", f"{alias} → {new_alias}")
        return self.project(new_alias)
