import unittest

from osrm import deadlock, disk
from osrm.validators import ValidationError, validate_banker

AV = [3, 3, 2]
MX = [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]
AL = [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]]


class Banker(unittest.TestCase):
    def test_textbook_safe_sequence(self):
        safe, seq, _ = deadlock.is_safe(AV, MX, AL)
        self.assertTrue(safe)
        self.assertEqual(seq, [1, 3, 4, 0, 2])

    def test_valid_request_granted(self):
        ok, _, _ = deadlock.request_resources(1, [1, 0, 2], AV, MX, AL)
        self.assertTrue(ok)

    def test_request_beyond_available_waits(self):
        # P5 (index 4) may claim 4 of resource A, but only 3 are free right now
        ok, msg, _ = deadlock.request_resources(4, [4, 0, 0], AV, MX, AL)
        self.assertFalse(ok)
        self.assertIn("WAIT", msg)

    def test_unsafe_request_denied(self):
        # within need and within available, but leaves no safe sequence (verified by brute force)
        ok, msg, _ = deadlock.request_resources(0, [0, 3, 0], AV, MX, AL)
        self.assertFalse(ok)
        self.assertIn("UNSAFE", msg)

    def test_request_beyond_max_claim_denied(self):
        ok, msg, _ = deadlock.request_resources(1, [9, 0, 0], AV, MX, AL)
        self.assertFalse(ok)
        self.assertIn("maximum", msg)

    def test_inputs_not_mutated(self):
        av, al = list(AV), [r[:] for r in AL]
        deadlock.request_resources(1, [1, 0, 2], av, MX, al)
        self.assertEqual((av, al), (AV, AL))

    def test_wrong_vector_length(self):
        with self.assertRaises(ValidationError):
            deadlock.request_resources(0, [1, 1], AV, MX, AL)

    def test_negative_request(self):
        with self.assertRaises(ValidationError):
            deadlock.request_resources(0, [-1, 0, 0], AV, MX, AL)

    def test_all_zero_resources_is_unsafe(self):
        safe, _, _ = deadlock.is_safe([0, 0, 0], MX, AL)
        self.assertFalse(safe)

    def test_allocation_above_max_rejected(self):
        with self.assertRaises(ValidationError):
            validate_banker({"available": [1], "max": [[2]], "allocation": [[3]]})

    def test_ragged_matrix_rejected(self):
        with self.assertRaises(ValidationError):
            validate_banker({"available": [1, 1], "max": [[2, 2], [1]], "allocation": [[0, 0], [0, 0]]})

    def test_matches_bruteforce_oracle_for_every_request(self):
        """Independent oracle: a state is safe iff SOME ordering of processes is a safe sequence."""
        import itertools
        n, need = len(MX), deadlock.need_matrix(MX, AL)

        def oracle(av, al):
            return any(deadlock.check_sequence(av, MX, al, list(p)) for p in itertools.permutations(range(n)))

        for i in range(n):
            for r in itertools.product(range(0, 8), repeat=3):
                r = list(r)
                if r == [0, 0, 0] or any(r[j] > need[i][j] or r[j] > AV[j] for j in range(3)):
                    continue
                new_av = [a - b for a, b in zip(AV, r)]
                new_al = [row[:] for row in AL]
                new_al[i] = [a + b for a, b in zip(new_al[i], r)]
                granted, _, _ = deadlock.request_resources(i, r, AV, MX, AL)
                self.assertEqual(granted, oracle(new_av, new_al), f"P{i + 1} request {r}")

    def test_check_sequence(self):
        self.assertTrue(deadlock.check_sequence(AV, MX, AL, [1, 3, 4, 0, 2]))
        self.assertFalse(deadlock.check_sequence(AV, MX, AL, [0, 1, 2, 3, 4]))


class Detection(unittest.TestCase):
    ALLOC = [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]]

    def test_no_deadlock(self):
        req = [[0, 0, 0], [2, 0, 2], [0, 0, 0], [1, 0, 0], [0, 0, 2]]
        self.assertEqual(deadlock.detect_deadlock([0, 0, 0], self.ALLOC, req), [])

    def test_deadlock_found(self):
        req = [[0, 0, 0], [2, 0, 2], [0, 0, 1], [1, 0, 0], [0, 0, 2]]
        self.assertEqual(deadlock.detect_deadlock([0, 0, 0], self.ALLOC, req), [1, 2, 3, 4])


class DiskTests(unittest.TestCase):
    REQ = [98, 183, 37, 122, 14, 124, 65, 67]

    def mv(self, algo, direction="left"):
        return disk.schedule(algo, 53, 200, self.REQ, direction)["movement"]

    def test_textbook_values(self):
        self.assertEqual(self.mv("FCFS"), 640)
        self.assertEqual(self.mv("SSTF"), 236)
        self.assertEqual(self.mv("SCAN"), 53 + 183)            # to cylinder 0, then up to 183 = 236
        self.assertEqual(self.mv("SCAN", "right"), (199 - 53) + (199 - 14))   # 331
        self.assertEqual(self.mv("LOOK"), (53 - 14) + (183 - 14))              # 208
        self.assertEqual(self.mv("LOOK", "right"), (183 - 53) + (183 - 14))    # 299

    def test_look_never_worse_than_scan(self):
        for d in ("left", "right"):
            self.assertLessEqual(self.mv("LOOK", d), self.mv("SCAN", d))
            self.assertLessEqual(self.mv("C-LOOK", d), self.mv("C-SCAN", d))

    def test_every_request_is_served(self):
        for a in disk.ALGOS:
            path = disk.schedule(a, 53, 200, self.REQ)["path"]
            for r in self.REQ:
                self.assertIn(r, path, a)

    def test_boundary_single_request_at_head(self):
        self.assertEqual(disk.schedule("FCFS", 10, 100, [10])["movement"], 0)

    def test_boundary_head_at_edges(self):
        self.assertEqual(disk.schedule("SCAN", 0, 100, [50], "right")["movement"], 99)
        self.assertEqual(disk.schedule("SSTF", 99, 100, [0])["movement"], 99)

    def test_invalid_inputs(self):
        bad = [lambda: disk.schedule("FCFS", 5, 100, []),                # empty queue
               lambda: disk.schedule("FCFS", 5, 100, [100]),             # request == size
               lambda: disk.schedule("FCFS", 5, 100, [-1]),              # negative request
               lambda: disk.schedule("FCFS", 100, 100, [1]),             # head out of range
               lambda: disk.schedule("FCFS", 5, 1, [0]),                 # disk too small
               lambda: disk.schedule("FCFS", 5, 100, [1], "up"),         # bad direction
               lambda: disk.schedule("ELEVATOR", 5, 100, [1]),           # unknown algorithm
               lambda: disk.schedule("FCFS", "x", 100, [1])]             # non-numeric head
        for fn in bad:
            with self.assertRaises(ValidationError):
                fn()


if __name__ == "__main__":
    unittest.main()
