"""Writes the finished timetable to an Excel file and prints it on screen."""
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.config import DAY_NAMES, N_DAYS, N_SLOTS, SLOT_TIMES


def timetable_rows(csp, assignment):
    """One row per exam, sorted by day, slot and room."""
    data = csp.data
    rows = []
    for course, (day, slot, room) in assignment.items():
        rows.append({
            "Course": course,
            "Course name": data.course_name[course],
            "Day": DAY_NAMES[day],
            "Time": SLOT_TIMES[slot],
            "Room": room,
            "Students": data.enrolled[course],
            "Room capacity": data.capacity[room],
            "Teacher": data.teacher_of[course],
            "_sort": (day, slot, room),
        })
    rows.sort(key=lambda r: r["_sort"])
    for row in rows:
        del row["_sort"]
    return rows


def print_timetable(csp, assignment):
    rows = timetable_rows(csp, assignment)
    print(f"{'Course':<7}{'Name':<36}{'Day':<5}{'Time':<7}{'Room':<5}{'Students':<9}{'Teacher'}")
    for r in rows:
        print(f"{r['Course']:<7}{r['Course name']:<36}{r['Day']:<5}{r['Time']:<7}"
              f"{r['Room']:<5}{r['Students']:<9}{r['Teacher']}")


def style_header(sheet, row_number):
    fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[row_number]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def set_widths(sheet, widths):
    for i, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(i)].width = width


def export_excel(csp, result, path="output/timetable.xlsx"):
    """Saves three sheets: grid, exam list and summary (with soft violations)."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    assignment = result.assignment
    data = csp.data
    book = Workbook()

    # sheet 1: grid with slots as rows and days as columns
    grid = book.active
    grid.title = "Timetable grid"
    grid.append(["Time"] + DAY_NAMES)
    style_header(grid, 1)
    for slot in range(N_SLOTS):
        cells = []
        for day in range(N_DAYS):
            lines = [f"{c} ({v[2]})" for c, v in sorted(assignment.items())
                     if v[0] == day and v[1] == slot]
            cells.append("\n".join(lines))
        grid.append([SLOT_TIMES[slot]] + cells)
        grid.row_dimensions[slot + 2].height = 15 * max(3, max(len(c.split("\n")) for c in cells))
    for row in grid.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    set_widths(grid, [10] + [22] * N_DAYS)

    # sheet 2: one row per exam
    exams = book.create_sheet("Exam list")
    rows = timetable_rows(csp, assignment)
    headers = list(rows[0].keys())
    exams.append(headers)
    style_header(exams, 1)
    for r in rows:
        exams.append(list(r.values()))
    set_widths(exams, [9, 36, 7, 8, 7, 10, 14, 9])

    # sheet 3: summary and soft violations
    summary = book.create_sheet("Summary")
    summary.append(["Item", "Value"])
    style_header(summary, 1)
    summary.append(["Solver", result.name or "custom"])
    summary.append(["Status", result.status])
    summary.append(["Backtracks", result.backtracks])
    summary.append(["Placements tried", result.nodes])
    summary.append(["Time (seconds)", round(result.time_sec, 4)])
    summary.append(["Hard constraint problems", len(csp.check_solution(assignment))])
    details = csp.violation_details(assignment)
    summary.append(["Soft violations (student with more than 2 exams in a day)", len(details)])
    summary.append([])
    summary.append(["Student", "Day", "Exams that day"])
    style_header(summary, 10)
    for student, day, its_courses in details:
        summary.append([student, DAY_NAMES[day], ", ".join(its_courses)])
    set_widths(summary, [58, 18, 30])

    book.save(path)
    return path
