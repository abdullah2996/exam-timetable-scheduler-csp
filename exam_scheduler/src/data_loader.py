"""Loads the csv files and builds the lookup tables the solver needs."""
import os
from dataclasses import dataclass
from itertools import combinations

import pandas as pd

from src.config import N_DAYS, N_SLOTS


@dataclass
class ExamData:
    courses: pd.DataFrame
    rooms: pd.DataFrame
    teachers: pd.DataFrame
    enrollments: pd.DataFrame
    enrolled: dict      # course -> number of students
    students_of: dict   # course -> set of students
    courses_of: dict    # student -> set of courses
    conflicts: dict     # course -> {other course: number of common students}
    teacher_of: dict    # course -> teacher
    unavailable: dict   # teacher -> set of (day, slot)
    capacity: dict      # room -> capacity
    course_name: dict   # course -> name


def parse_slots(text):
    """Turns '0-1;3-2' into {(0, 1), (3, 2)}."""
    if not isinstance(text, str) or not text.strip():
        return set()
    result = set()
    for part in text.split(";"):
        day, slot = part.split("-")
        result.add((int(day), int(slot)))
    return result


def build_data(courses, rooms, teachers, enrollments):
    students_of = {c: set() for c in courses["course_id"]}
    courses_of = {}
    for student, course in zip(enrollments["student_id"], enrollments["course_id"]):
        students_of[course].add(student)
        courses_of.setdefault(student, set()).add(course)
    enrolled = {c: len(s) for c, s in students_of.items()}

    conflicts = {c: {} for c in students_of}
    for student, its_courses in courses_of.items():
        for a, b in combinations(sorted(its_courses), 2):
            conflicts[a][b] = conflicts[a].get(b, 0) + 1
            conflicts[b][a] = conflicts[b].get(a, 0) + 1

    return ExamData(
        courses=courses,
        rooms=rooms,
        teachers=teachers,
        enrollments=enrollments,
        enrolled=enrolled,
        students_of=students_of,
        courses_of=courses_of,
        conflicts=conflicts,
        teacher_of=dict(zip(courses["course_id"], courses["teacher_id"])),
        unavailable={t: parse_slots(u) for t, u in zip(teachers["teacher_id"], teachers["unavailable"])},
        capacity=dict(zip(rooms["room_id"], rooms["capacity"])),
        course_name=dict(zip(courses["course_id"], courses["course_name"])),
    )


def load_data(data_dir="data"):
    names = ["courses", "rooms", "teachers", "enrollments"]
    for name in names:
        path = os.path.join(data_dir, f"{name}.csv")
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"{path} not found. Run 'python main.py generate' first.")
    frames = {n: pd.read_csv(os.path.join(data_dir, f"{n}.csv")) for n in names}
    return build_data(**frames)


def validate(data):
    """Checks the data for mistakes. Returns a list of problem messages."""
    problems = []
    course_ids = set(data.courses["course_id"])
    if len(course_ids) != len(data.courses):
        problems.append("duplicate course ids")
    if not set(data.enrollments["course_id"]) <= course_ids:
        problems.append("enrollment refers to an unknown course")
    if data.enrollments.duplicated().any():
        problems.append("duplicate enrollment rows")
    biggest_room = max(data.capacity.values())
    for course, count in data.enrolled.items():
        if count == 0:
            problems.append(f"{course} has no students")
        if count > biggest_room:
            problems.append(f"{course} has {count} students, more than the biggest room")
    for course, teacher in data.teacher_of.items():
        if teacher not in data.unavailable:
            problems.append(f"{course} has unknown teacher {teacher}")
    for student in data.courses_of:
        if not student.startswith("S"):
            problems.append(f"student id {student} is not anonymised")
    return problems


def conflict_matrix(data):
    """Course by course table of the number of common students."""
    ids = list(data.courses["course_id"])
    matrix = pd.DataFrame(0, index=ids, columns=ids)
    for a, row in data.conflicts.items():
        for b, count in row.items():
            matrix.loc[a, b] = count
    return matrix
