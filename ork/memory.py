"""Project-scoped notes approved explicitly in the control terminal."""

from .common import clean, need, uid

KINDS = ("architecture", "business", "api")


def add_commands(commands):
    actions = commands.add_parser("memory", help="Kelola catatan proyek").add_subparsers(
        dest="action", required=True
    )
    for action in ("list", "add", "edit", "approve", "delete"):
        parser = actions.add_parser(action)
        parser.add_argument("project")
        if action == "add":
            parser.add_argument("kind", choices=KINDS)
        elif action != "list":
            parser.add_argument("id")
            parser.add_argument("revision", type=int)
        if action in ("add", "edit"):
            parser.add_argument("text")


def approved(s, project):
    return s.rows(
        """SELECT id,kind,text,revision FROM project_notes
        WHERE project=? AND approved=1 ORDER BY kind,id""",
        project,
    )


def handle(s, a):
    if a.action == "list":
        s.project(a.project)
        return s.rows("SELECT * FROM project_notes WHERE project=? ORDER BY kind,id", a.project)
    with s.tx():
        s.project(a.project)
        if a.action == "add":
            ident = uid("n")
            s.sql(
                "INSERT INTO project_notes(id,project,kind,text) VALUES(?,?,?,?)",
                (ident, a.project, a.kind, clean(a.text, 2000)),
            )
        else:
            ident = a.id
            note = s.one("SELECT * FROM project_notes WHERE id=? AND project=?", ident, a.project)
            need(note["revision"] == a.revision, "Revisi berubah. Baca ulang catatan proyek.")
            if a.action == "approve" and not note["approved"]:
                size = s.one(
                    """SELECT coalesce(sum(length(text)),0) AS n FROM project_notes
                    WHERE project=? AND approved=1""",
                    a.project,
                )["n"]
                need(
                    size + len(note["text"]) <= 12000,
                    "Ringkas catatan aktif hingga 12.000 karakter",
                )
                s.sql(
                    "UPDATE project_notes SET approved=1,revision=revision+1 WHERE id=?", (ident,)
                )
            elif a.action == "edit":
                s.sql(
                    "UPDATE project_notes SET text=?,approved=0,revision=revision+1 WHERE id=?",
                    (clean(a.text, 2000), ident),
                )
            elif a.action == "delete":
                s.sql("DELETE FROM project_notes WHERE id=?", (ident,))
            else:
                return note
        s.event(None, "memory_" + a.action, f"{a.project} · {ident}")
        if a.action == "delete":
            return {"deleted": ident}
        return s.one("SELECT * FROM project_notes WHERE id=?", ident)
