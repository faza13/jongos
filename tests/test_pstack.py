import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ork import pstack


class Catalog(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = base / "skills"
        self.enterContext(patch.object(pstack, "ROOT", self.root))
        self.router = self.put("poteto-mode/SKILL.md", "# Poteto mode\n## Principles\nVerify")

    def put(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_catalog_and_named_documents(self):
        self.put("swarm/SKILL.md", "# Swarm")
        self.put("architect/SKILL.md", "Bentuk data → modul")
        self.put("poteto-mode/worker.md", "Worker")
        self.put("poteto-mode/playbooks/investigation.md", "Trace")
        self.put("poteto-mode/playbooks/bug-fix.md", "Fix")
        self.put("poteto-mode/playbooks/draft.txt", "Ignored")
        self.put("bad name/SKILL.md", "Ignored")
        self.put("empty/SKILL.md", "")
        with patch.object(pstack, "read", wraps=pstack.read) as reader:
            catalog = pstack.catalog()
            reader.assert_called_once_with("poteto-mode")
        self.assertTrue(catalog["available"])
        self.assertEqual(catalog["root"], str(self.root))
        self.assertEqual(catalog["skills"], ["architect", "poteto-mode", "swarm"])
        self.assertEqual(catalog["playbooks"], ["bug-fix", "investigation"])
        self.assertEqual(pstack.read("architect"), "Bentuk data → modul")
        self.assertEqual(catalog["principles"], "Verify")
        self.assertEqual(pstack.read("playbooks/bug-fix"), "Fix")

    def test_invalid_or_missing_router(self):
        self.put("tdd/SKILL.md", "# TDD")
        self.router.write_bytes(b"\xff")
        for case in ("invalid", "missing", "uninstalled"):
            with self.subTest(case):
                result = pstack.catalog()
                self.assertFalse(result["available"])
                self.assertTrue(result["reason"])
                self.assertEqual(result["skills"], [])
                self.assertEqual(result["playbooks"], [])
            if case == "invalid":
                self.router.unlink()
            elif case == "missing":
                self.root.rename(self.root.with_name("moved"))

    def test_only_exact_names(self):
        for name in (
            None,
            3,
            [],
            "",
            "poteto-mode/",
            "poteto-mode/SKILL.md",
            "../outside",
            "playbooks/../worker",
            "playbooks/test.md",
            "playbooks//test",
            "a\0b",
            "poteto-mode\n",
            str(self.router),
            "missing",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                pstack.read(name)

    def test_invalid_documents_and_non_regular_files(self):
        path = self.put("tdd/SKILL.md", "")
        for raw in (b"", b"   \n", b"\xff", b"text\0binary", b"\x1b", b"a" * (48 * 1024 + 1)):
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                pstack.read("tdd")
        path.unlink()
        os.mkfifo(path)
        with self.assertRaises(ValueError):
            pstack.read("tdd")
        self.assertNotIn("tdd", pstack.catalog()["skills"])

    def test_no_links_in_catalog_or_reads(self):
        outside = self.root.parent / "external"
        outside.mkdir()
        (outside / "SKILL.md").write_text("Outside")
        (outside / "feature.md").write_text("Outside")
        (self.root / "alias").symlink_to(outside)
        (self.root / "alias-file").mkdir()
        (self.root / "alias-file/SKILL.md").symlink_to(self.router)
        (self.root / "hard-link").mkdir()
        (self.root / "hard-link/SKILL.md").hardlink_to(outside / "SKILL.md")
        (self.router.parent / "playbooks").symlink_to(outside)
        for name in ("alias", "alias-file", "hard-link", "playbooks/feature"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                pstack.read(name)
        self.assertEqual(pstack.catalog()["skills"], ["poteto-mode"])
        self.assertEqual(pstack.catalog()["playbooks"], [])
        linked = self.root.with_name("linked")
        linked.symlink_to(self.root)
        with patch.object(pstack, "ROOT", linked):
            self.assertFalse(pstack.catalog()["available"])
            with self.assertRaises(ValueError):
                pstack.read("poteto-mode")
