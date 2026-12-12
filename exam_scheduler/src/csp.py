"""
The exam timetable as a constraint satisfaction problem.

Variables: one per course (the exam of that course).
Domain of a variable: all (day, slot, room) triples that are possible for it.
  We remove a triple at the start if the room is too small for the course
  or the teacher of the course is not available in that day and slot.
Hard constraints between two exams:
  1. they cannot use the same room at the same day and slot
  2. they cannot be at the same day and slot if a student takes both
  3. they cannot be at the same day and slot if they have the same teacher
Soft constraint: a student should not have more than 2 exams in one day.
"""
from itertools import combinations

from src.config import MAX_EXAMS_PER_DAY, N_DAYS, N_SLOTS


class ExamCSP:
    def __init__(self, data):
        self.data = data
        self.variables = list(data.courses["course_id"])
        self.rooms = list(data.rooms["room_id"])
        self.fixed = {}  # exams the user pinned: course -> (day, slot, room or None)

        # two courses are neighbours if they must not share a day and slot
        self.neighbors = {c: set(data.conflicts[c]) for c in self.variables}
        for a, b in combinations(self.variables, 2):
            if data.teacher_of[a] == data.teacher_of[b]:
                self.neighbors[a].add(b)
                self.neighbors[b].add(a)

        self.domains = {c: self.make_domain(c) for c in self.variables}

    def make_domain(self, course):
        needed = self.data.enrolled[course]
        blocked = self.data.unavailable[self.data.teacher_of[course]]
        domain = []
        for day in range(N_DAYS):
            for slot in range(N_SLOTS):
                if (day, slot) in blocked:
                    continue
                for room in self.rooms:
                    if self.data.capacity[room] >= needed:
                        domain.append((day, slot, room))
        return domain

    def fix_exam(self, course, day, slot, room=None):
        """Pins an exam to a day and slot (and optionally a room)."""
        if course not in self.domains:
            raise ValueError(f"Unknown course {course}")
        allowed = [v for v in self.domains[course]
                   if v[0] == day and v[1] == slot and (room is None or v[2] == room)]
        if not allowed:
            raise ValueError(
                f"{course} cannot be placed on day {day} slot {slot}"
                f"{'' if room is None else ' in ' + room}. "
                "The room may be too small or the teacher may be unavailable.")
        self.domains[course] = allowed
        self.fixed[course] = (day, slot, room)

    def is_consistent(self, var, value, assignment):
        """True if giving var this value does not clash with the exams already placed."""
        day, slot, room = value
        for other, (day2, slot2, room2) in assignment.items():
            if day == day2 and slot == slot2:
                if room == room2:
                    return False
                if other in self.neighbors[var]:
                    return False
        return True

    def compatible(self, x, value_x, y, value_y):
        """Same test as is_consistent but for one pair of values (used by AC-3)."""
        if value_x[0] == value_y[0] and value_x[1] == value_y[1]:
            if value_x[2] == value_y[2]:
                return False
            if y in self.neighbors[x]:
                return False
        return True

    def soft_violations(self, assignment):
        """Counts (student, day) pairs where the student has more than 2 exams."""
        return len(self.violation_details(assignment))

    def violation_details(self, assignment):
        """Returns a list of (student, day, [courses]) for every soft violation."""
        per_day = {}
        for course, (day, slot, room) in assignment.items():
            for student in self.data.students_of[course]:
                per_day.setdefault((student, day), []).append(course)
        details = []
        for (student, day), its_courses in sorted(per_day.items()):
            if len(its_courses) > MAX_EXAMS_PER_DAY:
                details.append((student, day, sorted(its_courses)))
        return details

    def check_solution(self, assignment):
        """Checks a finished timetable from scratch. Empty list means it is valid."""
        data = self.data
        problems = []
        for course in self.variables:
            if course not in assignment:
                problems.append(f"{course} has no exam slot")
        for course, (day, slot, room) in assignment.items():
            if data.enrolled[course] > data.capacity[room]:
                problems.append(f"{course} does not fit in room {room}")
            if (day, slot) in data.unavailable[data.teacher_of[course]]:
                problems.append(f"{course} teacher is not available on day {day} slot {slot}")
        for a, b in combinations(assignment, 2):
            day1, slot1, room1 = assignment[a]
            day2, slot2, room2 = assignment[b]
            if (day1, slot1) == (day2, slot2):
                if room1 == room2:
                    problems.append(f"{a} and {b} use the same room at the same time")
                if data.students_of[a] & data.students_of[b]:
                    problems.append(f"{a} and {b} have a student clash")
                if data.teacher_of[a] == data.teacher_of[b]:
                    problems.append(f"{a} and {b} have the same teacher at the same time")
        for course, (day, slot, room) in self.fixed.items():
            if course in assignment:
                got = assignment[course]
                if got[0] != day or got[1] != slot or (room is not None and got[2] != room):
                    problems.append(f"{course} is not at its fixed position")
        return problems
