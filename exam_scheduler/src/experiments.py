"""
Runs all solver versions on many generated instances and saves tables and plots.

Experiment 1: three difficulty levels (easy, medium, hard) with 24 courses.
Experiment 2: different numbers of courses (20, 24, 28, 30) at medium difficulty.
Every run is limited by a timeout and a backtrack limit, because plain
backtracking can take very long on hard instances. A run that hits a limit
counts as not solved and its backtracks are the number reached at the limit.
"""
import os

import matplotlib
matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.pyplot as plt
import pandas as pd

from src.csp import ExamCSP
from src.data_loader import build_data
from src.generate_data import generate_frames
from src.solvers import VARIANTS, solve_variant

LEVELS = {
    "easy": {"open_electives": 2, "elective_prob": 0.4},
    "medium": {"open_electives": 3, "elective_prob": 0.6},
    "hard": {"open_electives": 3, "elective_prob": 0.9},
}


def run_one(n_courses, level, seed, name, timeout, max_backtracks):
    settings = LEVELS[level]
    frames = generate_frames(n_courses, 200, settings["elective_prob"], seed,
                             settings["open_electives"])
    csp = ExamCSP(build_data(**frames))
    result = solve_variant(csp, name, timeout, max_backtracks)
    if result.solved:
        assert csp.check_solution(result.assignment) == []
    return {
        "courses": n_courses, "level": level, "seed": seed, "solver": name,
        "status": result.status, "solved": int(result.solved),
        "backtracks": result.backtracks, "nodes": result.nodes,
        "time_sec": result.time_sec, "soft_violations": result.soft_violations,
        "ac3_removed": result.ac3_removed,
    }


def drop_unsolved_instances(rows):
    """
    Removes instances that no solver version could solve. Those are probably
    impossible (too many clashing exams for 15 slots), so they say nothing
    about which solver is better. Returns the kept rows and the removed count.
    """
    frame = pd.DataFrame(rows)
    key = ["courses", "level", "seed"]
    solved_by_any = frame.groupby(key)["solved"].transform("max")
    kept = frame[solved_by_any == 1]
    removed = frame[solved_by_any == 0][key].drop_duplicates()
    return kept.to_dict("records"), len(removed)


def summarise(rows, group_columns):
    frame = pd.DataFrame(rows)
    solved_only = frame[frame["solved"] == 1]
    table = frame.groupby(group_columns).agg(
        runs=("seed", "count"),
        solved=("solved", "sum"),
        mean_backtracks=("backtracks", "mean"),
        mean_time=("time_sec", "mean"),
    )
    soft = solved_only.groupby(group_columns)["soft_violations"].mean().rename("mean_soft")
    table = table.join(soft).reset_index()
    return table


def order_solvers(table):
    table["solver"] = pd.Categorical(table["solver"], categories=list(VARIANTS), ordered=True)
    return table.sort_values([c for c in table.columns if c in ("courses", "level")] + ["solver"])


def latex_table(table, caption, label):
    lines = [r"\begin{table}[t]", r"\centering", r"\footnotesize", rf"\caption{{{caption}}}", rf"\label{{{label}}}",
             r"\begin{tabular}{lrrrr}", r"\hline",
             r"Solver & Solved & Backtracks & Time (s) & Soft \\", r"\hline"]
    for _, r in table.iterrows():
        soft = "-" if pd.isna(r["mean_soft"]) else f"{r['mean_soft']:.1f}"
        name = str(r["solver"]).replace("_", r"\_")
        lines.append(f"{name} & {int(r['solved'])}/{int(r['runs'])} & "
                     f"{r['mean_backtracks']:.0f} & {r['mean_time']:.3f} & {soft} \\\\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines)


def size_table_latex(t2):
    """Solved runs and mean time for every solver and every number of courses."""
    sizes = sorted(t2["courses"].unique())
    lines = [r"\begin{table}[t]", r"\centering", r"\footnotesize",
             r"\caption{Solved runs out of 5 (mean time in seconds) for different numbers of courses, medium difficulty.}",
             r"\label{tab:sizes}", r"\begin{tabular}{l" + "r" * len(sizes) + "}", r"\hline",
             "Solver & " + " & ".join(f"{n} courses" for n in sizes) + r" \\", r"\hline"]
    for solver in VARIANTS:
        cells = []
        for n in sizes:
            r = t2[(t2["courses"] == n) & (t2["solver"] == solver)].iloc[0]
            cells.append(f"{int(r['solved'])} ({r['mean_time']:.2f})")
        lines.append(solver.replace("_", r"\_") + " & " + " & ".join(cells) + r" \\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines)


def ac3_table_latex(t3):
    lines = [r"\begin{table}[t]", r"\centering", r"\footnotesize",
             r"\caption{AC-3 with 3 fixed exams on medium instances (24 courses).}",
             r"\label{tab:ac3}", r"\begin{tabular}{lrrrr}", r"\hline",
             r"Solver & Solved & Backtracks & Time (s) & Removed \\", r"\hline"]
    for _, r in t3.iterrows():
        lines.append(f"{r['solver'].replace('_', chr(92) + '_')} & {int(r['solved'])}/{int(r['runs'])} & "
                     f"{r['mean_backtracks']:.0f} & {r['mean_time']:.3f} & {r['mean_removed']:.0f} \\\\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines)


def instance_table_latex(rows, level, solvers):
    """Backtracks of a few solvers on every single instance of one difficulty level."""
    frame = pd.DataFrame(rows)
    frame = frame[frame["level"] == level]
    caption = (f"Backtracks on every {level} instance (24 courses). "
               "A star means the limit of 50000 backtracks or 5 s was reached.")
    header = " & ".join(s.replace("_", r"\_") for s in solvers)
    lines = [r"\begin{table}[t]", r"\centering", r"\footnotesize",
             rf"\caption{{{caption}}}", r"\label{tab:instances}",
             r"\begin{tabular}{l" + "r" * len(solvers) + "}", r"\hline",
             "Seed & " + header + r" \\", r"\hline"]
    for seed in sorted(frame["seed"].unique()):
        cells = []
        for s in solvers:
            r = frame[(frame["seed"] == seed) & (frame["solver"] == s)].iloc[0]
            cells.append(f"{int(r['backtracks'])}" + ("" if r["solved"] else "*"))
        lines.append(f"{seed} & " + " & ".join(cells) + r" \\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines)


def bar_plot(table, column, ylabel, title, path, log=False):
    levels = list(table["level"].unique())
    solvers = list(VARIANTS)
    width = 0.8 / len(levels)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for i, level in enumerate(levels):
        part = table[table["level"] == level].set_index("solver").reindex(solvers)
        positions = [j + i * width for j in range(len(solvers))]
        ax.bar(positions, part[column].fillna(0), width=width, label=level)
    ax.set_xticks([j + width * (len(levels) - 1) / 2 for j in range(len(solvers))])
    ax.set_xticklabels(solvers, rotation=35, ha="right")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if log:
        ax.set_yscale("symlog")
    ax.legend(title="difficulty", loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def line_plot(table, column, ylabel, title, path):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for solver in VARIANTS:
        part = table[table["solver"] == solver].sort_values("courses")
        ax.plot(part["courses"], part[column], marker="o", label=solver)
    ax.set_xlabel("number of courses")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xticks(sorted(table["courses"].unique()))
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_example_figures(out_dir):
    """Draws the conflict matrix of the default data and one example timetable."""
    from src.config import DAY_NAMES, N_DAYS, N_SLOTS, SLOT_TIMES
    from src.data_loader import conflict_matrix
    frames = generate_frames(24, 200, 0.4, 42, 2)
    data = build_data(**frames)
    csp = ExamCSP(data)

    matrix = conflict_matrix(data)
    fig, ax = plt.subplots(figsize=(6, 5))
    image = ax.imshow(matrix.values, cmap="Blues")
    ax.set_xticks(range(len(matrix)))
    ax.set_xticklabels(matrix.columns, rotation=90, fontsize=6)
    ax.set_yticks(range(len(matrix)))
    ax.set_yticklabels(matrix.index, fontsize=6)
    ax.set_title("Number of common students between courses")
    fig.colorbar(image, ax=ax, shrink=0.8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "conflict_matrix.png"), dpi=150)
    plt.close(fig)

    result = solve_variant(csp, "all_heuristics")
    cells = []
    for slot in range(N_SLOTS):
        row = []
        for day in range(N_DAYS):
            exams = sorted(c for c, v in result.assignment.items() if v[0] == day and v[1] == slot)
            row.append("\n".join(f"{c} {result.assignment[c][2]}" for c in exams))
        cells.append(row)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.axis("off")
    table = ax.table(cellText=cells, rowLabels=SLOT_TIMES, colLabels=DAY_NAMES, loc="center",
                     cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(8)
    table.scale(1, 4.2)
    ax.set_title("Example timetable (course and room)")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "timetable_grid.png"), dpi=150)
    plt.close(fig)


def run_ac3_experiment(out_dir, seeds=8, n_fixed=3, timeout=5, max_backtracks=50000):
    """
    Experiment 3: AC-3 together with fixed exams. For every instance we take a
    timetable we already know is possible, copy the places of a few exams from
    it and pin them. Then we solve with and without AC-3 as a first step.
    """
    rows = []
    for seed in range(1, seeds + 1):
        settings = LEVELS["medium"]
        frames = generate_frames(24, 200, settings["elective_prob"], seed, settings["open_electives"])
        data = build_data(**frames)
        known = solve_variant(ExamCSP(data), "degree", timeout, max_backtracks)
        if not known.solved:
            continue
        pinned = sorted(known.assignment)[::8][:n_fixed]
        for name in ("all_heuristics", "all_plus_ac3"):
            csp = ExamCSP(data)
            for course in pinned:
                day, slot, room = known.assignment[course]
                csp.fix_exam(course, day, slot)
            r = solve_variant(csp, name, timeout, max_backtracks)
            rows.append({"seed": seed, "solver": name, "solved": int(r.solved),
                         "backtracks": r.backtracks, "time_sec": r.time_sec,
                         "ac3_removed": r.ac3_removed})
    frame = pd.DataFrame(rows)
    table = frame.groupby("solver").agg(runs=("seed", "count"), solved=("solved", "sum"),
                                        mean_backtracks=("backtracks", "mean"),
                                        mean_time=("time_sec", "mean"),
                                        mean_removed=("ac3_removed", "mean")).reset_index()
    frame.to_csv(os.path.join(out_dir, "experiment3_raw.csv"), index=False)
    table.to_csv(os.path.join(out_dir, "experiment3_summary.csv"), index=False)
    print("\nExperiment 3 summary (3 exams fixed)")
    print(table.round(3).to_string(index=False))
    return table


def run_experiments(out_dir="results", seeds_levels=8, seeds_sizes=5,
                    timeout=5, max_backtracks=50000, quick=False):
    os.makedirs(out_dir, exist_ok=True)
    if quick:
        seeds_levels, seeds_sizes = 3, 2

    rows1 = []
    for level in LEVELS:
        for seed in range(1, seeds_levels + 1):
            for name in VARIANTS:
                rows1.append(run_one(24, level, seed, name, timeout, max_backtracks))
            print(f"experiment 1: level {level}, seed {seed} done")
    rows2 = []
    for n in (20, 24, 28, 30):
        for seed in range(1, seeds_sizes + 1):
            for name in VARIANTS:
                rows2.append(run_one(n, "medium", seed, name, timeout, max_backtracks))
            print(f"experiment 2: {n} courses, seed {seed} done")

    pd.DataFrame(rows1).to_csv(os.path.join(out_dir, "experiment1_raw.csv"), index=False)
    pd.DataFrame(rows2).to_csv(os.path.join(out_dir, "experiment2_raw.csv"), index=False)

    kept1, removed1 = drop_unsolved_instances(rows1)
    kept2, removed2 = drop_unsolved_instances(rows2)
    print(f"\nInstances removed because no solver solved them: "
          f"{removed1} in experiment 1, {removed2} in experiment 2")
    t1 = order_solvers(summarise(kept1, ["level", "solver"]))
    t2 = order_solvers(summarise(kept2, ["courses", "solver"]))
    t1.to_csv(os.path.join(out_dir, "experiment1_summary.csv"), index=False)
    t2.to_csv(os.path.join(out_dir, "experiment2_summary.csv"), index=False)

    # one latex table per difficulty level, and one for the largest size
    with open(os.path.join(out_dir, "tables.tex"), "w") as f:
        for level in LEVELS:
            f.write(latex_table(t1[t1["level"] == level],
                                f"Results on {level} instances with 24 courses.",
                                f"tab:{level}") + "\n\n")
        f.write(latex_table(t2[t2["courses"] == 30],
                            "Results on medium instances with 30 courses.", "tab:size30") + "\n")

    bar_plot(t1, "mean_backtracks", "mean backtracks", "Backtracks by solver and difficulty",
             os.path.join(out_dir, "backtracks.png"), log=True)
    bar_plot(t1, "mean_time", "mean time (seconds)", "Time by solver and difficulty",
             os.path.join(out_dir, "time.png"), log=True)
    bar_plot(t1, "mean_soft", "mean soft violations", "Soft violations by solver and difficulty",
             os.path.join(out_dir, "soft_violations.png"))
    bar_plot(t1.assign(mean_solved=t1["solved"] / t1["runs"]), "mean_solved",
             "fraction of runs solved", "Solved runs by solver and difficulty",
             os.path.join(out_dir, "solved.png"))
    line_plot(t2, "mean_time", "mean time (seconds)", "Time against number of courses",
              os.path.join(out_dir, "time_vs_courses.png"))
    line_plot(t2, "mean_soft", "mean soft violations", "Soft violations against number of courses",
              os.path.join(out_dir, "soft_vs_courses.png"))

    save_example_figures(out_dir)
    t3 = run_ac3_experiment(out_dir, seeds=seeds_levels)
    with open(os.path.join(out_dir, "tables.tex"), "a") as f:
        f.write("\n" + size_table_latex(t2) + "\n\n" + ac3_table_latex(t3) + "\n\n"
                + instance_table_latex(rows1, "hard", ["plain", "mrv", "mrv_degree", "all_heuristics"]) + "\n")

    pd.set_option("display.width", 200)
    print("\nExperiment 1 summary")
    print(t1.round(3).to_string(index=False))
    print("\nExperiment 2 summary")
    print(t2.round(3).to_string(index=False))
    print(f"\nFiles saved in {out_dir}")


if __name__ == "__main__":
    run_experiments()
