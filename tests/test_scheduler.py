import unittest

from osrm import scheduler
from osrm.models import Process
from osrm.validators import ValidationError, make_process


def classic():
    # Textbook set: FCFS avg wait 8.75, SJF 7.75, SRTF 6.5
    return [Process("P1", 0, 8), Process("P2", 1, 4), Process("P3", 2, 9), Process("P4", 3, 5)]


class SchedulerValid(unittest.TestCase):
    def test_fcfs_known_value(self):
        self.assertEqual(scheduler.run_algorithm("FCFS", classic()).metrics["avg_waiting"], 8.75)

    def test_sjf_known_value(self):
        self.assertEqual(scheduler.run_algorithm("SJF", classic()).metrics["avg_waiting"], 7.75)

    def test_srtf_known_value(self):
        self.assertEqual(scheduler.run_algorithm("SRTF", classic()).metrics["avg_waiting"], 6.5)

    def test_priority_order(self):
        ps = [Process("A", 0, 3, 3), Process("B", 0, 2, 1), Process("C", 0, 1, 2)]
        r = scheduler.run_algorithm("Priority", ps)
        self.assertEqual(scheduler.execution_order(r), ["B", "C", "A"])

    def test_invariants_all_algorithms(self):
        for name in scheduler.ALGORITHMS:
            r = scheduler.run_algorithm(name, classic(), quantum=2)
            busy = sum(e - s for pid, s, e in r.gantt if pid != "IDLE")
            self.assertEqual(busy, 26, name)                      # total CPU work conserved
            for p in r.procs:
                self.assertGreaterEqual(p.finish, p.arrival + p.burst, name)
                self.assertGreaterEqual(p.start, p.arrival, name)

    def test_idle_gap_when_nobody_ready(self):
        r = scheduler.run_algorithm("FCFS", [Process("A", 0, 2), Process("B", 5, 2)])
        self.assertIn(("IDLE", 2, 5), r.gantt)
        self.assertLess(r.metrics["cpu_util"], 100)


class SchedulerBoundary(unittest.TestCase):
    def test_single_process(self):
        for name in scheduler.ALGORITHMS:
            m = scheduler.run_algorithm(name, [Process("A", 0, 5)]).metrics
            self.assertEqual((m["avg_waiting"], m["avg_turnaround"]), (0, 5), name)

    def test_quantum_one_and_huge(self):
        self.assertGreater(scheduler.run_algorithm("RR", classic(), 1).metrics["context_switches"],
                           scheduler.run_algorithm("RR", classic(), 100).metrics["context_switches"])
        # a huge quantum makes RR behave like FCFS
        self.assertEqual(scheduler.run_algorithm("RR", classic(), 100).metrics["avg_waiting"], 8.75)

    def test_burst_of_one(self):
        r = scheduler.run_algorithm("SRTF", [Process("A", 0, 1), Process("B", 0, 1)])
        self.assertEqual(r.metrics["makespan"], 2)


class SchedulerInvalid(unittest.TestCase):
    def test_zero_quantum(self):
        with self.assertRaises(ValidationError):
            scheduler.run_algorithm("RR", classic(), 0)

    def test_negative_quantum(self):
        with self.assertRaises(ValidationError):
            scheduler.run_algorithm("RR", classic(), -2)

    def test_unknown_algorithm(self):
        with self.assertRaises(ValidationError):
            scheduler.run_algorithm("LOTTERY", classic())

    def test_empty_process_list(self):
        with self.assertRaises(ValidationError):
            scheduler.run_algorithm("FCFS", [])

    def test_duplicate_pids(self):
        with self.assertRaises(ValidationError):
            scheduler.run_algorithm("FCFS", [Process("A", 0, 1), Process("A", 1, 1)])

    def test_zero_burst_rejected(self):
        with self.assertRaises(ValidationError):
            make_process("A", 0, 0)

    def test_negative_arrival_rejected(self):
        with self.assertRaises(ValidationError):
            make_process("A", -1, 3)

    def test_text_burst_rejected(self):
        with self.assertRaises(ValidationError):
            make_process("A", 0, "abc")


if __name__ == "__main__":
    unittest.main()
