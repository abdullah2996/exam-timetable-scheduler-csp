"""Run with: python -m unittest discover -s tests -v"""
import unittest

from src.csp import ExamCSP
from src.data_loader import build_data, validate
from src.generate_data import generate_frames
from src.solvers import VARIANTS, make_arc_consistent, solve_variant


def make_csp(n_courses=24, seed=1, open_electives=2, prob=0.4):
    frames = generate_frames(n_courses, 200, prob, seed, open_electives)
    return ExamCSP(build_data(**frames))


class DataTests(unittest.TestCase):
    def test_sizes_match_the_brief(self):
        data = build_data(**generate_frames(24, 200, 0.4, 1))
        self.assertGreaterEqual(len(data.courses), 20)
        self.assertEqual(len(data.rooms), 6)
        self.assertEqual(validate(data), [])

    def test_students_have_four_to_six_courses(self):
        data = build_data(**generate_frames(24, 200, 0.4, 3))
        for courses in data.courses_of.values():
            self.assertTrue(4 <= len(courses) <= 6)

    def test_same_seed_gives_same_data(self):
        a = generate_frames(24, 200, 0.4, 5)["enrollments"]
        b = generate_frames(24, 200, 0.4, 5)["enrollments"]
        self.assertTrue(a.equals(b))


class SolverTests(unittest.TestCase):
    def test_every_solver_gives_a_valid_timetable(self):
        csp = make_csp(seed=1)
        for name in VARIANTS:
            result = solve_variant(csp, name, timeout=20)
            self.assertTrue(result.solved, name)
            self.assertEqual(csp.check_solution(result.assignment), [], name)

    def test_checker_finds_a_clash(self):
        csp = make_csp(seed=1)
        result = solve_variant(csp, "all_heuristics")
        broken = dict(result.assignment)
        a, b = next((a, b) for a in csp.variables for b in csp.neighbors[a])
        broken[b] = broken[a]
        self.assertNotEqual(csp.check_solution(broken), [])

    def test_fixed_exam_is_respected(self):
        csp = make_csp(seed=2)
        day, slot, room = csp.domains["C01"][-1]   # a place that is really possible
        csp.fix_exam("C01", day, slot)
        for name in ("plain", "all_heuristics", "all_plus_ac3"):
            result = solve_variant(csp, name, timeout=20)
            self.assertTrue(result.solved, name)
            self.assertEqual(result.assignment["C01"][:2], (day, slot))
            self.assertEqual(csp.check_solution(result.assignment), [])

    def test_impossible_fix_is_rejected(self):
        csp = make_csp(seed=2)
        teacher = csp.data.teacher_of["C01"]
        day, slot = sorted(csp.data.unavailable[teacher])[0]
        with self.assertRaises(ValueError):
            csp.fix_exam("C01", day, slot)

    def test_ac3_removes_values_when_exams_are_fixed(self):
        csp = make_csp(seed=2)
        day, slot, room = csp.domains["C01"][0]
        csp.fix_exam("C01", day, slot)
        domains = {v: list(d) for v, d in csp.domains.items()}
        before = sum(len(d) for d in domains.values())
        possible, removed = make_arc_consistent(csp, domains)
        self.assertTrue(possible)
        self.assertGreater(removed, 0)
        self.assertEqual(before - removed, sum(len(d) for d in domains.values()))

    def test_limits_stop_the_search(self):
        csp = make_csp(n_courses=24, seed=3, open_electives=3, prob=0.9)
        result = solve_variant(csp, "plain", timeout=20, max_backtracks=100)
        self.assertIn(result.status, ("solved", "backtrack_limit"))


if __name__ == "__main__":
    unittest.main()
