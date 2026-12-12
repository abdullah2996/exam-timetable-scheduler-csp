"""
Generates synthetic exam data. No real student data is used.

Generation rules (these are also written in the report):
1. Courses are grouped into cohorts (like semesters) of about 6 courses.
   The first course of every cohort is the compulsory one.
2. Students are split into cohorts. Earlier cohorts are a bit bigger.
3. Every student takes the compulsory course of their cohort and 3 or 4 more
   courses from the same cohort. The last few courses of every cohort
   (open_electives of them) are also open as electives. With some probability
   (elective_prob) a student takes one open elective of another cohort.
   So a student has 4 to 6 courses. Electives come only from this pool.
   If they could be any course, almost every pair of courses would share a
   student and no timetable with 15 slots would exist. A bigger pool
   gives more clashes, so open_electives controls how hard the problem is.
4. There are always 6 rooms with capacities 30, 40, 50, 60, 80, 100.
5. Courses are shuffled and given to teachers one by one, so every teacher
   teaches 2 to 3 courses.
6. Each teacher is not available in 2 random (day, slot) pairs.
7. Student ids look like S001, S002 and so on. Nothing personal is stored.
"""
import os
import random

import pandas as pd

from src.config import N_DAYS, N_SLOTS, ROOM_CAPACITIES

COURSE_NAMES = [
    "Programming Fundamentals", "Calculus", "Applied Physics",
    "Islamic Studies", "English Composition", "Discrete Mathematics",
    "Object Oriented Programming", "Linear Algebra", "Digital Logic Design",
    "Pakistan Studies", "Probability Theory", "Communication Skills",
    "Data Structures", "Computer Organization", "Database Systems",
    "Differential Equations", "Software Engineering", "Engineering Economics",
    "Design and Analysis of Algorithms", "Operating Systems", "Computer Networks",
    "Theory of Automata", "Artificial Intelligence", "Web Engineering",
    "Information Security", "Machine Learning", "Compiler Construction",
    "Mobile App Development", "Cloud Computing", "Human Computer Interaction",
]


def generate_frames(n_courses=24, n_students=200, elective_prob=0.4, seed=42, open_electives=2):
    """Builds the four tables in memory and returns them in a dictionary."""
    rng = random.Random(seed)

    # courses and cohorts
    n_cohorts = -(-n_courses // 6)  # rounds up
    base, extra = divmod(n_courses, n_cohorts)
    cohort_sizes = [base + (1 if i < extra else 0) for i in range(n_cohorts)]

    courses = []
    cohort_courses = []
    number = 1
    for cohort, size in enumerate(cohort_sizes, start=1):
        ids = []
        for _ in range(size):
            course_id = f"C{number:02d}"
            name = COURSE_NAMES[number - 1] if number <= len(COURSE_NAMES) else f"Course {number}"
            courses.append({"course_id": course_id, "course_name": name, "cohort": cohort})
            ids.append(course_id)
            number += 1
        cohort_courses.append(ids)
    all_ids = [c["course_id"] for c in courses]

    # teachers
    n_teachers = max(8, round(n_courses * 0.375))
    shuffled = all_ids[:]
    rng.shuffle(shuffled)
    teacher_of = {}
    for i, course_id in enumerate(shuffled):
        teacher_of[course_id] = f"T{i % n_teachers + 1:02d}"
    for course in courses:
        course["teacher_id"] = teacher_of[course["course_id"]]

    all_slots = [(d, s) for d in range(N_DAYS) for s in range(N_SLOTS)]
    teachers = []
    for t in range(1, n_teachers + 1):
        blocked = rng.sample(all_slots, 2)
        text = ";".join(f"{d}-{s}" for d, s in blocked)
        teachers.append({"teacher_id": f"T{t:02d}", "unavailable": text})

    # rooms
    rooms = [{"room_id": f"R{i + 1}", "capacity": cap} for i, cap in enumerate(ROOM_CAPACITIES)]

    # students per cohort
    weights = [1.0 - 0.12 * i for i in range(n_cohorts)]
    total_weight = sum(weights)
    student_counts = [int(n_students * w / total_weight) for w in weights]
    student_counts[0] += n_students - sum(student_counts)

    enrollments = []
    student_number = 1
    for cohort_index, count in enumerate(student_counts):
        own = cohort_courses[cohort_index]
        others = [c for ids in cohort_courses if ids is not own for c in ids[-open_electives:]]
        for _ in range(count):
            student_id = f"S{student_number:03d}"
            student_number += 1
            chosen = {own[0]}
            how_many = min(rng.choice([3, 4]), len(own) - 1)
            chosen.update(rng.sample(own[1:], how_many))
            if rng.random() < elective_prob:
                chosen.add(rng.choice(others))
            for course_id in sorted(chosen):
                enrollments.append({"student_id": student_id, "course_id": course_id})

    return {
        "courses": pd.DataFrame(courses),
        "rooms": pd.DataFrame(rooms),
        "teachers": pd.DataFrame(teachers),
        "enrollments": pd.DataFrame(enrollments),
    }


def save_frames(frames, out_dir="data"):
    os.makedirs(out_dir, exist_ok=True)
    for name, frame in frames.items():
        frame.to_csv(os.path.join(out_dir, f"{name}.csv"), index=False)


def generate(out_dir="data", n_courses=24, n_students=200, elective_prob=0.4, seed=42,
             open_electives=2):
    frames = generate_frames(n_courses, n_students, elective_prob, seed, open_electives)
    save_frames(frames, out_dir)
    print(f"Saved data to {out_dir}: {len(frames['courses'])} courses, "
          f"{len(frames['rooms'])} rooms, {len(frames['teachers'])} teachers, "
          f"{frames['enrollments']['student_id'].nunique()} students, "
          f"{len(frames['enrollments'])} enrollments (seed {seed})")


if __name__ == "__main__":
    generate()
