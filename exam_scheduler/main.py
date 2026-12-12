"""
Command line entry point of the exam timetable scheduler.

Examples:
  python main.py generate
  python main.py solve --solver all_heuristics
  python main.py solve --solver all_heuristics --fix C01:0:1 --fix C05:2:0
  python main.py compare
  python main.py experiments
  python main.py gui
"""
import argparse

from src.config import DAY_NAMES, SLOT_TIMES
from src.csp import ExamCSP
from src.data_loader import load_data, validate
from src.export import export_excel, print_timetable
from src.generate_data import generate
from src.solvers import VARIANTS, solve_variant


def parse_fix(text):
    """Turns 'C01:0:1' or 'C01:0:1:R5' into (course, day, slot, room)."""
    parts = text.split(":")
    if len(parts) not in (3, 4):
        raise argparse.ArgumentTypeError("use COURSE:DAY:SLOT or COURSE:DAY:SLOT:ROOM, e.g. C01:0:1")
    room = parts[3] if len(parts) == 4 else None
    return parts[0], int(parts[1]), int(parts[2]), room


def build_csp(data_dir, fixes):
    data = load_data(data_dir)
    problems = validate(data)
    if problems:
        raise SystemExit("Data problems found: " + "; ".join(problems))
    csp = ExamCSP(data)
    for course, day, slot, room in fixes or []:
        try:
            csp.fix_exam(course, day, slot, room)
        except ValueError as error:
            raise SystemExit(f"Cannot fix exam: {error}")
        print(f"Fixed {course} to {DAY_NAMES[day]} {SLOT_TIMES[slot]}")
    return csp


def command_generate(args):
    generate(args.data_dir, args.courses, args.students, args.elective_prob,
             args.seed, args.open_electives)


def command_solve(args):
    csp = build_csp(args.data_dir, args.fix)
    result = solve_variant(csp, args.solver, args.timeout, args.max_backtracks)
    print(f"Solver: {args.solver}")
    print(f"Status: {result.status}")
    print(f"Backtracks: {result.backtracks}")
    print(f"Placements tried: {result.nodes}")
    print(f"Time: {result.time_sec:.4f} seconds")
    if not result.solved:
        print("No timetable found. Try another solver or a larger limit.")
        return
    problems = csp.check_solution(result.assignment)
    print(f"Hard constraint problems: {len(problems)}")
    print(f"Soft violations: {result.soft_violations}")
    print()
    print_timetable(csp, result.assignment)
    path = export_excel(csp, result, args.output)
    print(f"\nExcel file saved to {path}")


def command_compare(args):
    csp = build_csp(args.data_dir, args.fix)
    print(f"{'Solver':<20}{'Status':<17}{'Backtracks':<12}{'Placements':<12}{'Time (s)':<10}{'Soft'}")
    for name in VARIANTS:
        r = solve_variant(csp, name, args.timeout, args.max_backtracks)
        soft = r.soft_violations if r.solved else "-"
        print(f"{name:<20}{r.status:<17}{r.backtracks:<12}{r.nodes:<12}{r.time_sec:<10.4f}{soft}")


def command_experiments(args):
    from src.experiments import run_experiments
    run_experiments(args.results_dir, quick=args.quick)


def command_gui(args):
    from gui import run_gui
    run_gui(args.data_dir)


def make_parser():
    parser = argparse.ArgumentParser(description="Exam timetable scheduler using CSP")
    parser.add_argument("--data-dir", default="data", help="folder with the csv files")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("generate", help="create the synthetic data")
    p.add_argument("--courses", type=int, default=24)
    p.add_argument("--students", type=int, default=200)
    p.add_argument("--elective-prob", type=float, default=0.4)
    p.add_argument("--open-electives", type=int, default=2)
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=command_generate)

    for name, helptext, func in [("solve", "solve and save an Excel timetable", command_solve),
                                 ("compare", "run every solver and print a table", command_compare)]:
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--solver", default="all_heuristics", choices=list(VARIANTS))
        p.add_argument("--fix", action="append", type=parse_fix,
                       help="pin an exam, like C01:0:1 (day 0 to 4, slot 0 to 2). Can be repeated")
        p.add_argument("--timeout", type=float, default=30)
        p.add_argument("--max-backtracks", type=int, default=200000)
        p.add_argument("--output", default="output/timetable.xlsx")
        p.set_defaults(func=func)

    p = sub.add_parser("experiments", help="run all experiments, save tables and plots")
    p.add_argument("--results-dir", default="results")
    p.add_argument("--quick", action="store_true", help="fewer seeds, finishes faster")
    p.set_defaults(func=command_experiments)

    p = sub.add_parser("gui", help="open the Tkinter demo")
    p.set_defaults(func=command_gui)
    return parser


if __name__ == "__main__":
    args = make_parser().parse_args()
    args.func(args)
