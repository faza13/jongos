import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.fixtures import make_pair


class Probe(unittest.TestCase):
    def test_fixture_contract(self):
        with TemporaryDirectory() as root:
            api, ui = make_pair(Path(root))
            sets = [set(json.loads((p / "states.json").read_text())) for p in (api, ui)]
            self.assertEqual(sorted(sets[0] - sets[1]), ["failed"])
            for p in (api, ui):
                self.assertEqual(
                    subprocess.check_output(["git", "status", "--porcelain"], cwd=p), b""
                )
