import os
import subprocess
import sys
import tempfile
import unittest

from osrm import bashbridge, pipeline, validators
from osrm.logger import ROOT
from osrm.validators import ValidationError


class FileLoaders(unittest.TestCase):
    def write(self, text, suffix=".csv"):
        f = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_valid_csv(self):
        procs = validators.load_processes(os.path.join(ROOT, "data", "processes.csv"))
        self.assertEqual(len(procs), 5)

    def test_missing_file(self):
        with self.assertRaises(ValidationError):
            validators.load_processes("/no/such/file.csv")

    def test_missing_column(self):
        with self.assertRaises(ValidationError):
            validators.load_processes(self.write("pid,arrival,burst\nP1,0,3\n"))

    def test_bad_row_reports_line_number(self):
        path = self.write("pid,arrival,burst,priority,mem_kb,cylinder\nP1,0,3,1,100,5\nP2,x,3,1,100,5\n")
        with self.assertRaises(ValidationError) as cm:
            validators.load_processes(path)
        self.assertIn("line 3", str(cm.exception))

    def test_header_only_csv(self):
        with self.assertRaises(ValidationError):
            validators.load_processes(self.write("pid,arrival,burst,priority,mem_kb,cylinder\n"))

    def test_corrupt_json(self):
        with self.assertRaises(ValidationError):
            validators.load_json(self.write("{not json", ".json"))

    def test_parse_int_list_variants(self):
        self.assertEqual(validators.parse_int_list("1, 2  3", "x"), [1, 2, 3])
        with self.assertRaises(ValidationError):
            validators.parse_int_list("", "x")
        with self.assertRaises(ValidationError):
            validators.parse_int_list("1 two 3", "x")
        with self.assertRaises(ValidationError):
            validators.parse_int_list("5 -1", "x", lo=0)


class Integration(unittest.TestCase):
    def test_pipeline_runs_and_is_consistent(self):
        lines = []
        s = pipeline.run_pipeline(emit=lines.append, save=False)
        self.assertEqual(s["deadlock"]["safe_sequence"], ["P2", "P4", "P5", "P1", "P3"])
        self.assertEqual(s["memory"]["partition"]["best"]["placed"], 5)
        self.assertEqual(set(s["disk"]), {"FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK", "C-LOOK"})

    def test_bash_integration(self):
        stats = bashbridge.host_stats()
        self.assertGreaterEqual(int(stats["cpus"]), 1)

    def test_bash_missing_script(self):
        with self.assertRaises(bashbridge.BashError):
            bashbridge.run_script("does_not_exist.sh")

    def test_menu_survives_bad_input(self):
        """Feed garbage to the real menu: it must report errors, never crash."""
        # bad option, bad option, memory > contiguous > non-numeric partition, back, exit
        script = "abc\n9\n2\n1\n99999999999 x\n0\n0\n"
        cp = subprocess.run([sys.executable, os.path.join(ROOT, "main.py")], input=script,
                            capture_output=True, text=True, timeout=60, cwd=ROOT)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertNotIn("Traceback", cp.stdout + cp.stderr)
        self.assertIn("Invalid input", cp.stdout)


if __name__ == "__main__":
    unittest.main()
