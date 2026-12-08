import argparse
import csv
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import benchmark_advanced as benchmark


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.instance = self.root / "input.txt"
        self.instance.write_text("Pfad\n3 2 1\n1 1 1\n1 2\n2 3\n", encoding="utf-8")
        self.args = argparse.Namespace(output=self.root / "results", time_limit=30, seed=42,
                                       grace_seconds=30, rerun=False)

    def valid_row(self, algorithm="ils", score=2):
        solution = self.root / (algorithm + ".txt")
        solution.write_text(self.instance.read_text() + "1 0 0\n", encoding="utf-8")
        return dict(instance="family/input.txt", algorithm=algorithm, n=3, m=2, k=1,
                    status="ok", valid=True, covered=score, coverage_percent=100 * score / 3,
                    time_limit_seconds=30, binary_sha256="binary", input_sha256=benchmark.sha256(self.instance),
                    solution_file=str(solution), solution_sha256=benchmark.sha256(solution),
                    solver_seconds=0.1, seed=42 if algorithm == "ils" else "")

    def test_resume_rejects_changed_budget_seed_or_files(self):
        row = self.valid_row()
        self.assertTrue(benchmark.reusable(row, self.instance, self.args, "binary"))
        self.args.seed = 7
        self.assertFalse(benchmark.reusable(row, self.instance, self.args, "binary"))
        self.args.seed = 42
        self.args.time_limit = 1
        self.assertFalse(benchmark.reusable(row, self.instance, self.args, "binary"))
        self.args.time_limit = 30
        self.assertFalse(benchmark.reusable(row, self.instance, self.args, "new binary"))
        Path(row["solution_file"]).write_text("verändert")
        self.assertFalse(benchmark.reusable(row, self.instance, self.args, "binary"))
        row = self.valid_row()
        self.instance.write_text(self.instance.read_text() + "\n")
        self.assertFalse(benchmark.reusable(row, self.instance, self.args, "binary"))

    def test_pair_comparison_uses_coverage_difference(self):
        records = {("input", algorithm): self.valid_row(algorithm, score)
                   for algorithm, score in [("grow", 2), ("ils", 3), ("grasp", 2)]}
        benchmark.write_tables(self.root, records)
        with (self.root / "vergleich.csv").open(encoding="utf-8-sig", newline="") as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["winner"], "ils")
        self.assertEqual(row["ils_minus_grow_nodes"], "1")
        self.assertAlmostEqual(float(row["ils_minus_grow_percentage_points"]), 100 / 3)

    def test_failed_or_incompatible_runs_do_not_get_a_winner(self):
        grow, ils, grasp = self.valid_row("grow"), self.valid_row("ils"), self.valid_row("grasp")
        for invalid in [dict(ils, valid=False, status="timeout", covered=""),
                        dict(ils, time_limit_seconds=1)]:
            benchmark.write_tables(self.root, {("input", "grow"): grow, ("input", "ils"): invalid,
                                              ("input", "grasp"): grasp})
            with (self.root / "vergleich.csv").open(encoding="utf-8-sig", newline="") as stream:
                row = next(csv.DictReader(stream))
            self.assertNotIn(row["winner"], {"grow", "ils", "grasp", "tie"})

    def test_comparison_supports_grasp_wins_and_partial_ties(self):
        for scores, winner in [((1, 2, 3), "grasp"), ((3, 3, 2), "grow+ils"), ((2, 2, 2), "tie")]:
            records = {("input", algorithm): self.valid_row(algorithm, score)
                       for algorithm, score in zip(benchmark.ALGORITHMS, scores)}
            benchmark.write_tables(self.root, records)
            with (self.root / "vergleich.csv").open(encoding="utf-8-sig", newline="") as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["winner"], winner)
            self.assertEqual(int(row["grasp_minus_grow_nodes"]), scores[2] - scores[0])
            self.assertEqual(int(row["grasp_minus_ils_nodes"]), scores[2] - scores[1])

    def test_grasp_resume_requires_matching_seed(self):
        row = self.valid_row("grasp")
        row["seed"] = 42
        self.assertTrue(benchmark.reusable(row, self.instance, self.args, "binary"))
        self.args.seed = 7
        self.assertFalse(benchmark.reusable(row, self.instance, self.args, "binary"))

    def test_grasp_command_receives_budget_and_seed(self):
        with patch.object(benchmark.subprocess, "run", side_effect=subprocess.TimeoutExpired(["commando"], 60)):
            row = benchmark.solve(self.instance, Path("family/input.txt"), "grasp", self.args, "binary")
        command = row["command"]
        self.assertEqual(command[command.index("-algo") + 1], "grasp")
        self.assertEqual(command[command.index("-time") + 1], "30")
        self.assertEqual(command[command.index("-seed") + 1], "42")

    def test_optional_genetic_comparison(self):
        algorithms = (*benchmark.ALGORITHMS, "genetic")
        records = {("input", algorithm): self.valid_row(algorithm, score)
                   for algorithm, score in zip(algorithms, (1, 2, 2, 3))}
        benchmark.write_tables(self.root, records, algorithms)
        with (self.root / "vergleich.csv").open(encoding="utf-8-sig", newline="") as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["winner"], "genetic")
        self.assertEqual(row["genetic_minus_grow_nodes"], "2")
        self.assertEqual(row["genetic_minus_grasp_nodes"], "1")
        # A later default run still compares the original three algorithms.
        benchmark.write_tables(self.root, records)
        with (self.root / "vergleich.csv").open(encoding="utf-8-sig", newline="") as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["winner"], "ils+grasp")
        self.assertNotIn("genetic_status", row)

    def test_genetic_command_receives_budget_and_seed(self):
        with patch.object(benchmark.subprocess, "run", side_effect=subprocess.TimeoutExpired(["commando"], 60)):
            row = benchmark.solve(self.instance, Path("family/input.txt"), "genetic", self.args, "binary")
        command = row["command"]
        self.assertEqual(command[command.index("-algo") + 1], "genetic")
        self.assertEqual(command[command.index("-time") + 1], "30")
        self.assertEqual(command[command.index("-seed") + 1], "42")
        self.assertEqual(row["seed"], 42)

    def test_timeout_is_not_reported_as_zero_coverage(self):
        with patch.object(benchmark.subprocess, "run", side_effect=subprocess.TimeoutExpired(["commando"], 60)):
            row = benchmark.solve(self.instance, Path("family/input.txt"), "ils", self.args, "binary")
        self.assertEqual(row["status"], "timeout")
        self.assertFalse(row["valid"])
        self.assertNotIn("covered", row)
        self.assertFalse(Path(row["solution_file"]).exists())
        self.assertTrue(Path(row["log_file"]).is_file())

    def test_invalid_solution_does_not_replace_a_previous_solution(self):
        destination = self.args.output / "solutions/ils/family/input.txt"
        destination.parent.mkdir(parents=True)
        destination.write_text("vorherige Lösung")

        def fake_run(command, **kwargs):
            if "-out" in command:
                Path(command[command.index("-out") + 1]).write_text(self.instance.read_text() + "1 0 0\n")
                return subprocess.CompletedProcess(command, 0, stdout="2\t0.5\n", stderr="")
            return subprocess.CompletedProcess(command, 0, stdout="1\n", stderr="")

        with patch.object(benchmark.subprocess, "run", side_effect=fake_run):
            row = benchmark.solve(self.instance, Path("family/input.txt"), "ils", self.args, "binary")
        self.assertFalse(row["valid"])
        self.assertEqual(destination.read_text(), "vorherige Lösung")
        self.assertFalse(destination.with_suffix(".part").exists())

    def test_checkpoint_roundtrip(self):
        row = self.valid_row()
        checkpoint = self.root / "records/ils/input.json"
        benchmark.atomic_json(checkpoint, row)
        loaded = json.loads(checkpoint.read_text())
        self.assertEqual(loaded, row)
        self.assertFalse(checkpoint.with_suffix(".json.tmp").exists())


if __name__ == "__main__":
    unittest.main()
