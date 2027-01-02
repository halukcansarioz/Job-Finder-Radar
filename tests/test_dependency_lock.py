"""Guard the committed dependency locks against accidental range-based installs."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
PINNED_LINE = re.compile(r"^[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+$")


def _requirements(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not PINNED_LINE.fullmatch(line):
            raise AssertionError(f"{path.name} contains a non-pinned requirement: {line}")
        name, version = line.split("==", 1)
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in entries:
            raise AssertionError(f"{path.name} contains a duplicate package pin: {name}")
        entries[key] = version
    return entries


class TestDependencyLocks(unittest.TestCase):
    def test_runtime_lock_contains_exact_direct_requirements(self):
        direct = _requirements(ROOT / "requirements.in")
        locked = _requirements(ROOT / "requirements.txt")
        for name, version in direct.items():
            self.assertEqual(
                locked.get(name),
                version,
                f"{name} is missing from requirements.txt or has a different version.",
            )

    def test_runtime_and_optional_assistant_requirements_are_fully_pinned(self):
        self.assertTrue(_requirements(ROOT / "requirements.txt"))
        assistant = _requirements(ROOT / "requirements-assistant.txt")
        self.assertEqual(assistant.get("playwright"), "1.66.1")
        self.assertEqual(assistant.get("greenlet"), "3.5.6")

    def test_no_unpinned_or_duplicate_entries_in_any_lock_file(self):
        for filename in ("requirements.in", "requirements.txt", "requirements-assistant.txt"):
            with self.subTest(filename=filename):
                _requirements(ROOT / filename)


if __name__ == "__main__":
    unittest.main()
