"""Parse diff commands and select preview or journaled publication."""

from . import diff_publish, diff_recovery
from .common import slug
from .diff_publish import publish_files

__all__ = ["add_commands", "handle", "publish_files"]


def add_commands(commands):
    parser = commands.add_parser("diff", allow_abbrev=False, help="Tinjau perubahan satu tugas")
    parser.add_argument("id", help="ID tugas tulis")
    parser.add_argument("--json", action="store_true", help="Keluaran JSON (bawaan)")
    parser.add_argument(
        "--group",
        action="store_true",
        help="Tinjau dan terapkan bersama tugas satu permintaan pada proyek ini",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--preview", action="store_true", help="Lihat perubahan saja (bawaan)")
    action.add_argument(
        "--apply", "--accept", metavar="FINGERPRINT", help="Terapkan pratinjau ini ke sumber"
    )
    action.add_argument(
        "--rollback",
        action="store_true",
        help="Tinjau operasi terputus atau pemulihan semua file yang diterapkan bersama",
    )
    action.add_argument("--restore", metavar="FINGERPRINT", help="Konfirmasi pemulihan")
    action.add_argument("--reject", metavar="FINGERPRINT", help="Tolak tanpa mengubah sumber")


def handle(s, a):
    if a.apply is None and a.reject is None and not a.rollback and a.restore is None:
        tid = slug(a.id)
        return diff_recovery.pending_view(s, tid) or diff_publish.selection(s, tid, a.group)[0]
    return diff_recovery.run(s, a)
