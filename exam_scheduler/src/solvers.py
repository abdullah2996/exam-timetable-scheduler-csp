"""
Backtracking solvers for the exam CSP, written from scratch.

One function (solve) runs every version. The heuristics are switched on
with flags:
  mrv         pick the exam with the fewest legal values left
  degree      pick the exam with the most unassigned neighbours
              (used alone, or to break ties when mrv is on)
  lcv         try the values that rule out the fewest choices for others first
  fc          forward checking: after each placement remove the values that
              are no longer possible from the other exams
  ac3_first   run arc consistency on the domains once before the search
  soft_aware  among equal values prefer the one that creates fewer soft violations
"""
import time
from collections import Counter, deque
from dataclasses import dataclass, field

# Named versions used by the command line, the demo and the experiments
VARIANTS = {
    "plain": {},
    "degree": {"degree": True},
    "mrv": {"mrv": True},
    "mrv_degree": {"mrv": True, "degree": True},
    "lcv": {"lcv": True},
    "forward_checking": {"fc": True},
    "all_heuristics": {"mrv": True, "degree": True, "lcv": True, "fc": True},
    "all_plus_ac3": {"mrv": True, "degree": True, "lcv": True, "fc": True, "ac3_first": True},
    "all_plus_soft": {"mrv": True, "degree": True, "lcv": True, "fc": True, "soft_aware": True},
}


@dataclass
class SolveResult:
    status: str                 # solved, unsolvable, timeout or backtrack_limit
    assignment: dict
    backtracks: int
    nodes: int                  # how many placements were tried
    time_sec: float
    ac3_removed: int = 0        # values removed by AC-3
    soft_violations: int = -1
    name: str = ""
    notes: list = field(default_factory=list)

    @property
    def solved(self):
        return self.status == "solved"


class StopSearch(Exception):
    pass


def make_arc_consistent(csp, domains):
    """
    Makes every pair of exams arc consistent. For an arc (x, y) a value of x
    is removed if no value of y can go together with it.
    Returns (still_possible, number_of_removed_values).
    """
    queue = deque((x, y) for x in csp.variables for y in csp.variables if x != y)
    removed = 0
    while queue:
        x, y = queue.popleft()
        kept = []
        for vx in domains[x]:
            if any(csp.compatible(x, vx, y, vy) for vy in domains[y]):
                kept.append(vx)
        if len(kept) != len(domains[x]):
            removed += len(domains[x]) - len(kept)
            domains[x] = kept
            if not kept:
                return False, removed
            for z in csp.variables:
                if z != x and z != y:
                    queue.append((z, x))
    return True, removed


def solve(csp, mrv=False, degree=False, lcv=False, fc=False, ac3_first=False,
          soft_aware=False, timeout=30, max_backtracks=200000):
    """Runs backtracking search with the chosen heuristics."""
    start = time.perf_counter()
    stats = {"backtracks": 0, "nodes": 0}
    domains = {v: list(d) for v, d in csp.domains.items()}
    assignment = {}
    exams_per_day = {}           # (student, day) -> number of exams placed
    removed_by_ac3 = 0

    if ac3_first:
        possible, removed_by_ac3 = make_arc_consistent(csp, domains)
        if not possible:
            return SolveResult("unsolvable", {}, 0, 0, time.perf_counter() - start,
                               removed_by_ac3)

    def legal_values(var):
        if fc:
            return domains[var]   # forward checking keeps this list up to date
        return [v for v in domains[var] if csp.is_consistent(var, v, assignment)]

    def free_neighbors(var):
        return sum(1 for n in csp.neighbors[var] if n not in assignment)

    def choose_variable():
        unassigned = [v for v in csp.variables if v not in assignment]
        if not mrv and not degree:
            return unassigned[0]

        def key(v):
            size = len(legal_values(v)) if mrv else 0
            bonus = -free_neighbors(v) if degree else 0
            return (size, bonus)
        return min(unassigned, key=key)

    def order_values(var, values):
        if not lcv and not soft_aware:
            return values
        if lcv:
            # count, for every other exam, how many values it has at each time and place
            time_counts = {}
            place_counts = {}
            for other in csp.variables:
                if other == var or other in assignment:
                    continue
                current = legal_values(other)
                time_counts[other] = Counter((d, s) for d, s, r in current)
                place_counts[other] = Counter(current)

        def key(value):
            day, slot, room = value
            ruled_out = 0
            if lcv:
                for other, counts in time_counts.items():
                    if other in csp.neighbors[var]:
                        ruled_out += counts[(day, slot)]
                    else:
                        ruled_out += place_counts[other][value]
            penalty = 0
            if soft_aware:
                for student in csp.data.students_of[var]:
                    if exams_per_day.get((student, day), 0) >= 2:
                        penalty += 1
            return (ruled_out, penalty)
        return sorted(values, key=key)

    def place(var, value):
        assignment[var] = value
        for student in csp.data.students_of[var]:
            k = (student, value[0])
            exams_per_day[k] = exams_per_day.get(k, 0) + 1

    def remove(var):
        value = assignment.pop(var)
        for student in csp.data.students_of[var]:
            exams_per_day[(student, value[0])] -= 1

    def forward_check(var, value):
        """Removes values from unassigned exams. Returns (changes, ok)."""
        day, slot, room = value
        changes = []
        for other in csp.variables:
            if other in assignment:
                continue
            if other in csp.neighbors[var]:
                new = [v for v in domains[other] if not (v[0] == day and v[1] == slot)]
            else:
                new = [v for v in domains[other] if v != value]
            if len(new) != len(domains[other]):
                changes.append((other, domains[other]))
                domains[other] = new
                if not new:
                    return changes, False
        return changes, True

    def search():
        if len(assignment) == len(csp.variables):
            return True
        var = choose_variable()
        for value in order_values(var, legal_values(var)):
            if time.perf_counter() - start > timeout:
                raise StopSearch("timeout")
            if not csp.is_consistent(var, value, assignment):
                continue
            stats["nodes"] += 1
            place(var, value)
            changes, ok = [], True
            if fc:
                changes, ok = forward_check(var, value)
            if ok and search():
                return True
            for other, old in reversed(changes):
                domains[other] = old
            remove(var)
            stats["backtracks"] += 1
            if stats["backtracks"] >= max_backtracks:
                raise StopSearch("backtrack_limit")
        return False

    try:
        found = search()
        status = "solved" if found else "unsolvable"
    except StopSearch as stop:
        status = str(stop)

    result = SolveResult(status, dict(assignment) if status == "solved" else {},
                         stats["backtracks"], stats["nodes"],
                         time.perf_counter() - start, removed_by_ac3)
    if result.solved:
        result.soft_violations = csp.soft_violations(result.assignment)
    return result


def solve_variant(csp, name, timeout=30, max_backtracks=200000):
    """Runs one of the named versions from VARIANTS."""
    if name not in VARIANTS:
        raise ValueError(f"Unknown solver {name}. Choose from: {', '.join(VARIANTS)}")
    result = solve(csp, timeout=timeout, max_backtracks=max_backtracks, **VARIANTS[name])
    result.name = name
    return result
