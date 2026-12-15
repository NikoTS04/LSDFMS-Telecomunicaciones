"""Particiones por rangos de registros y su uso en INDEX paralelo."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "Requiere JDK 17+")
class RecordRangesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.classes = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.classes.cleanup)
        sources = list((ROOT / "src").rglob("*.java"))
        sources += list((ROOT / "tests" / "java" / "com").rglob("*.java"))
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-Xlint:all",
                        "-Werror", "-d", cls.classes.name, *map(str, sources)],
                       check=True, capture_output=True, text=True)

    def run_main(self, main):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(["java", "-cp", self.classes.name, main, work],
                                    capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_partition_is_aligned_exact_and_deterministic(self):
        self.run_main("com.hpc.lsdfms.io.RecordRangesTest")

    def test_parallel_index_over_ranges_matches_sequential(self):
        self.run_main("com.hpc.lsdfms.core.RangeIndexTest")
