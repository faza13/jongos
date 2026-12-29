"""Human display names are separate from immutable Core session labels."""

import re

COORDINATOR = "Claudia"
PLAYERS = {
    "FE": "Martina",
    "QA": "Bea González",
    "BE": "Paula Josemaría",
    "REVIEW": "Ari Sánchez",
    "DOCS": "Delfi Brea",
    "DEVOPS": "Tamara Icardo",
    "DEV": "Gemma Triay",
    "DATA": "Marta Ortega",
}
JOB_ALIASES = {
    "UI": "FE",
    "FRONTEND": "FE",
    "FRONT": "FE",
    "API": "BE",
    "BACKEND": "BE",
    "BACK": "BE",
    "TEST": "QA",
    "TESTS": "QA",
    "TESTING": "QA",
    "AUDIT": "REVIEW",
    "DOC": "DOCS",
    "INFRA": "DEVOPS",
    "BACKLOG": "BACKLOG",
}


def job_for(job, slice_id):
    if job is None:
        for part in re.split(r"[-_.]", slice_id.upper()):
            if part in JOB_ALIASES or part in PLAYERS:
                return JOB_ALIASES.get(part, part)
        return "DEV"
    if not isinstance(job, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,13}", job):
        raise ValueError("Gunakan kode pekerjaan singkat seperti FE, BE atau QA.")
    return job.upper()


def worker_name(job, active):
    taken = {name.partition(" [")[0] for name in active if name}
    preferred = PLAYERS.get(job, PLAYERS["DEV"])
    for player in (preferred, *reversed(PLAYERS.values())):
        if player not in taken:
            return f"{player} [{job}]"
    # Keep the job suffix searchable when all eight original names are taken.
    number = 2
    while f"{preferred} {number}" in taken:
        number += 1
    return f"{preferred} {number} [{job}]"
