"""Discovery commands and disposable adapters. Never run an extra command."""

import base64
import re
from pathlib import Path

from .common import encode, need, uid


def framework(argv):
    program = Path(argv[0]).name
    args = argv[1:]
    if re.fullmatch(r"python(?:3(?:\.\d+)?)?", program):
        args = [a for a in args if a != "-B"]
        if args[:2] == ["-m", "pytest"]:
            program, args = "pytest", args[2:]
        elif [a for a in args if a not in ("-v", "-q")] in (
            ["-m", "unittest"],
            ["-m", "unittest", "discover"],
        ):
            return "unittest"
    if program in ("pytest", "py.test") and args in ([], ["-q"], ["-v"]):
        return "pytest"
    if program == "node" and args in (["--test"], ["--test", "--test-reporter=tap"]):
        return "node"
    if program == "php" and args and Path(args[0]).name in ("phpunit", "phpunit.phar"):
        program, args = "phpunit", args[1:]
    if program in ("phpunit", "phpunit.phar") and [
        a for a in args if a not in ("--no-configuration", "--do-not-cache-result", "--no-progress")
    ] in (["tests"], ["tests/"]):
        return "phpunit"


def suite_size(argv, text):
    patterns = {
        "pytest": r"^=* *(\d{1,9}) passed(?:, \d+ warnings?)? in [\d.]+s *=* *$",
        "phpunit": r"^OK \((\d{1,9}) tests?, \d+ assertions?\) *$",
    }
    pattern = patterns.get(framework(argv))
    if pattern:
        sizes = re.findall(pattern, text, re.MULTILINE)
        return int(sizes[0]) if len(sizes) == 1 else 0


_PYTHON = """import importlib, json, unittest
from pathlib import Path

class OrkScenarios(unittest.TestCase):
    def test_generated(self):
        rows = {}
        for key, file, name, cases in %r:
            fn = getattr(importlib.import_module(file[:-3]), name)
            self.assertEqual(Path(fn.__code__.co_filename).resolve(),
                             Path(__file__).with_name(file).resolve())
            rows[key] = [fn(*args) for args in cases]
        with Path(__file__).with_suffix(".json").open("x", encoding="utf-8") as output:
            json.dump(rows, output, allow_nan=False)
"""

_NODE = r"""import test from 'node:test';
import {writeFileSync} from 'node:fs';
test('Ork scenarios', async () => {
  const rows = {};
  for (const [key, file, name, cases] of JSON.parse(Buffer.from('%s', 'base64').toString())) {
    const fn = (await import('./' + file))[name];
    rows[key] = cases.map(args => fn(...args));
  }
  const data = JSON.stringify(rows, (_, v) => {
    if (['undefined','function','symbol'].includes(typeof v) ||
        (typeof v === 'number' && !Number.isFinite(v)) || v instanceof Promise)
      throw Error('Expected JSON');
    return v;
  });
  writeFileSync(new URL(import.meta.url.replace(/\.mjs$/, '.json')), data, {flag:'wx'});
});
"""

_PHP = r"""<?php
final class %s extends \PHPUnit\Framework\TestCase {
    public function testGenerated(): void {
        $rows = [];
        foreach (json_decode(base64_decode('%s'), true, 512, JSON_THROW_ON_ERROR) as [$key,$file,$name,$cases]) {
            $path = dirname(__DIR__) . '/' . $file;
            require_once $path;
            self::assertSame(realpath($path), (new ReflectionFunction($name))->getFileName());
            foreach ($cases as $args) {
                $rows[$key][] = $name(...$args);
            }
        }
        $out = fopen(substr(__FILE__, 0, -4) . '.json', 'x');
        fwrite($out, json_encode($rows, JSON_THROW_ON_ERROR));
        fclose($out);
    }
}
"""


def module(folder, tests):
    file = tests[0][1]
    if file.endswith(".py"):
        return folder / (uid("test_ork_") + ".py"), (_PYTHON % tests).encode()
    data = base64.b64encode(encode(tests).encode()).decode()
    if file.endswith(".php"):
        dest = folder / "tests"
        need(dest.is_dir() and not dest.is_symlink(), "Perlu direktori tests untuk PHPUnit.")
        name = uid("Ork") + "Test"
        return dest / (name + ".php"), (_PHP % (name, data)).encode()
    return folder / (uid("ork") + ".test.mjs"), (_NODE % data).encode()
