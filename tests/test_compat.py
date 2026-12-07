"""The plugin promises Python 3.11+. Newer Pythons accept syntax 3.11 rejects, so check for it here."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = sorted([*(ROOT / "skills").rglob("*.py"), *(ROOT / "examples").glob("*.py"), *(ROOT / "tests").glob("*.py")])


def backslashes_in_fstring_expressions(path: Path) -> list[int]:
    """Lines where an f-string's {expression} holds a backslash: a SyntaxError before Python 3.12 (PEP 701)."""
    src = path.read_text(encoding="utf-8")
    bad = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FormattedValue):
            seg = ast.get_source_segment(src, node.value) or ""
            if "\\" in seg:
                bad.append(node.lineno)
    return bad


def reused_quotes_in_fstrings(path: Path) -> list[int]:
    """Lines where an f-string's {expression} uses the f-string's own quotes: also 3.12+ only (PEP 701)."""
    src = path.read_text(encoding="utf-8")
    bad = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.JoinedStr):
            continue
        whole = ast.get_source_segment(src, node) or ""
        body = whole.lstrip("rRbBfFuU")
        quote = body[:3] if body[:3] in ("'''", '"""') else body[:1]
        for part in node.values:
            if isinstance(part, ast.FormattedValue):
                if quote in (ast.get_source_segment(src, part.value) or ""):
                    bad.append(part.lineno)
    return bad


class TestPython311(unittest.TestCase):
    @unittest.skipIf(sys.version_info < (3, 12), "3.11 cannot parse such files at all; the imports fail instead")
    def test_no_backslash_inside_fstring_expressions(self):
        found = {p.relative_to(ROOT).as_posix(): lines for p in SOURCES if (lines := backslashes_in_fstring_expressions(p))}
        self.assertEqual(found, {})

    @unittest.skipIf(sys.version_info < (3, 12), "3.11 cannot parse such files at all; the imports fail instead")
    def test_no_reused_quotes_inside_fstring_expressions(self):
        found = {p.relative_to(ROOT).as_posix(): lines for p in SOURCES if (lines := reused_quotes_in_fstrings(p))}
        self.assertEqual(found, {})

    def test_requires_python_line_matches(self):
        self.assertIn("3.11", (ROOT / "skills" / "wrapped" / "SKILL.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
