import unittest

from osrm import memory
from osrm.validators import ValidationError

REFS = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]


class PagingValid(unittest.TestCase):
    def test_textbook_fault_counts(self):
        self.assertEqual(memory.simulate_paging("FIFO", REFS, 3)["faults"], 15)
        self.assertEqual(memory.simulate_paging("LRU", REFS, 3)["faults"], 12)
        self.assertEqual(memory.simulate_paging("OPT", REFS, 3)["faults"], 9)

    def test_belady_anomaly_for_fifo(self):
        f3 = memory.simulate_paging("FIFO", memory.BELADY_REFS, 3)["faults"]
        f4 = memory.simulate_paging("FIFO", memory.BELADY_REFS, 4)["faults"]
        self.assertEqual((f3, f4), (9, 10))

    def test_opt_is_never_worse(self):
        for frames in range(1, 8):
            opt = memory.simulate_paging("OPT", REFS, frames)["faults"]
            for a in ("FIFO", "LRU"):
                self.assertLessEqual(opt, memory.simulate_paging(a, REFS, frames)["faults"])

    def test_faults_plus_hits_equals_refs(self):
        r = memory.simulate_paging("LRU", REFS, 4)
        self.assertEqual(r["faults"] + r["hits"], len(REFS))


class PagingBoundary(unittest.TestCase):
    def test_one_frame_every_change_faults(self):
        self.assertEqual(memory.simulate_paging("FIFO", [1, 2, 1, 2], 1)["faults"], 4)

    def test_frames_at_least_distinct_pages(self):
        distinct = len(set(REFS))                                              # pages 7,0,1,2,3,4 = 6
        self.assertEqual(memory.simulate_paging("LRU", REFS, 8)["faults"], distinct)
        self.assertEqual(memory.simulate_paging("LRU", REFS, 50)["faults"], distinct)

    def test_single_reference(self):
        self.assertEqual(memory.simulate_paging("OPT", [3], 2)["faults"], 1)


class PagingInvalid(unittest.TestCase):
    def test_zero_frames(self):
        with self.assertRaises(ValidationError):
            memory.simulate_paging("FIFO", REFS, 0)

    def test_empty_refs(self):
        with self.assertRaises(ValidationError):
            memory.simulate_paging("FIFO", [], 3)

    def test_bad_algorithm(self):
        with self.assertRaises(ValidationError):
            memory.simulate_paging("MRU", REFS, 3)


class Partitions(unittest.TestCase):
    PARTS = [100, 500, 200, 300, 600]
    REQ = [("P1", 212), ("P2", 417), ("P3", 112), ("P4", 426)]

    def test_first_fit_fails_p4(self):
        r = memory.allocate_partitions("first", self.PARTS, self.REQ)
        self.assertEqual(r.failed, ["P4"])

    def test_best_fit_places_all(self):
        r = memory.allocate_partitions("best", self.PARTS, self.REQ)
        self.assertEqual(r.failed, [])
        self.assertEqual(r.assignment["P1"], 3)      # 212 -> 300 KB partition

    def test_worst_fit_picks_largest(self):
        r = memory.allocate_partitions("worst", self.PARTS, self.REQ)
        self.assertEqual(r.assignment["P1"], 4)      # 212 -> 600 KB partition

    def test_exact_fit_has_no_internal_fragmentation(self):
        r = memory.allocate_partitions("best", [100], [("A", 100)])
        self.assertEqual(r.internal_frag, 0)

    def test_request_larger_than_every_partition(self):
        r = memory.allocate_partitions("first", [10, 20], [("A", 21)])
        self.assertEqual(r.failed, ["A"])

    def test_invalid_inputs(self):
        with self.assertRaises(ValidationError):
            memory.allocate_partitions("first", [], [("A", 5)])
        with self.assertRaises(ValidationError):
            memory.allocate_partitions("first", [10], [("A", 0)])
        with self.assertRaises(ValidationError):
            memory.allocate_partitions("random", [10], [("A", 5)])


if __name__ == "__main__":
    unittest.main()
