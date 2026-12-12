"""Small Tkinter demo. Open it with: python main.py gui"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from src.config import DAY_NAMES, N_DAYS, N_SLOTS, SLOT_TIMES
from src.csp import ExamCSP
from src.data_loader import load_data
from src.export import export_excel, timetable_rows
from src.generate_data import generate
from src.solvers import VARIANTS, solve_variant


class SchedulerApp:
    def __init__(self, root, data_dir):
        self.root = root
        self.data_dir = data_dir
        self.fixed = []          # list of (course, day, slot)
        self.csp = None
        self.result = None
        root.title("Exam Timetable Scheduler (CSP)")
        root.geometry("900x620")

        if not os.path.exists(os.path.join(data_dir, "courses.csv")):
            generate(data_dir)
        self.load_csp()

        top = ttk.Frame(root, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Solver").grid(row=0, column=0, sticky="w")
        self.solver_box = ttk.Combobox(top, values=list(VARIANTS), state="readonly", width=20)
        self.solver_box.set("all_heuristics")
        self.solver_box.grid(row=0, column=1, padx=6)
        ttk.Button(top, text="Solve", command=self.solve).grid(row=0, column=2, padx=4)
        ttk.Button(top, text="Compare all solvers", command=self.compare).grid(row=0, column=3, padx=4)
        ttk.Button(top, text="Save Excel", command=self.save).grid(row=0, column=4, padx=4)
        ttk.Button(top, text="New data", command=self.new_data).grid(row=0, column=5, padx=4)

        fix = ttk.LabelFrame(root, text="Fix an exam (optional)", padding=8)
        fix.pack(fill="x", padx=8)
        self.course_box = ttk.Combobox(fix, values=self.csp.variables, state="readonly", width=8)
        self.course_box.set(self.csp.variables[0])
        self.day_box = ttk.Combobox(fix, values=DAY_NAMES, state="readonly", width=6)
        self.day_box.set(DAY_NAMES[0])
        self.slot_box = ttk.Combobox(fix, values=SLOT_TIMES, state="readonly", width=7)
        self.slot_box.set(SLOT_TIMES[0])
        for i, widget in enumerate([self.course_box, self.day_box, self.slot_box]):
            widget.grid(row=0, column=i, padx=4)
        ttk.Button(fix, text="Add", command=self.add_fix).grid(row=0, column=3, padx=4)
        ttk.Button(fix, text="Clear all", command=self.clear_fix).grid(row=0, column=4, padx=4)
        self.fixed_label = ttk.Label(fix, text="Nothing fixed")
        self.fixed_label.grid(row=0, column=5, padx=8)

        self.info = ttk.Label(root, text="Press Solve to make a timetable", padding=8)
        self.info.pack(fill="x")

        columns = ("Course", "Course name", "Day", "Time", "Room", "Students", "Capacity", "Teacher")
        self.table = ttk.Treeview(root, columns=columns, show="headings", height=18)
        for col in columns:
            self.table.heading(col, text=col)
            self.table.column(col, width=100 if col != "Course name" else 230)
        self.table.pack(fill="both", expand=True, padx=8, pady=4)

    def load_csp(self):
        self.csp = ExamCSP(load_data(self.data_dir))

    def build_with_fixes(self):
        self.load_csp()
        for course, day, slot in self.fixed:
            self.csp.fix_exam(course, day, slot)

    def add_fix(self):
        course = self.course_box.get()
        day = DAY_NAMES.index(self.day_box.get())
        slot = SLOT_TIMES.index(self.slot_box.get())
        try:
            self.csp.fix_exam(course, day, slot)   # only to check it is possible
        except ValueError as error:
            messagebox.showerror("Cannot fix this exam", str(error))
            self.load_csp()
            return
        self.fixed = [f for f in self.fixed if f[0] != course] + [(course, day, slot)]
        self.show_fixed()

    def clear_fix(self):
        self.fixed = []
        self.show_fixed()

    def show_fixed(self):
        if not self.fixed:
            self.fixed_label.config(text="Nothing fixed")
        else:
            text = ", ".join(f"{c} {DAY_NAMES[d]} {SLOT_TIMES[s]}" for c, d, s in self.fixed)
            self.fixed_label.config(text=text)

    def solve(self):
        try:
            self.build_with_fixes()
        except ValueError as error:
            messagebox.showerror("Problem with fixed exams", str(error))
            return
        self.info.config(text="Solving...")
        self.root.update_idletasks()
        self.result = solve_variant(self.csp, self.solver_box.get(), timeout=30)
        r = self.result
        for item in self.table.get_children():
            self.table.delete(item)
        if not r.solved:
            self.info.config(text=f"No timetable found (status: {r.status}, backtracks: {r.backtracks})")
            return
        for row in timetable_rows(self.csp, r.assignment):
            self.table.insert("", "end", values=list(row.values()))
        self.info.config(text=f"Solved with {r.name}. Backtracks: {r.backtracks}. "
                              f"Time: {r.time_sec:.4f} s. Soft violations: {r.soft_violations}")

    def compare(self):
        try:
            self.build_with_fixes()
        except ValueError as error:
            messagebox.showerror("Problem with fixed exams", str(error))
            return
        lines = [f"{'Solver':<18}{'Status':<16}{'Backtracks':>11}{'Time (s)':>10}{'Soft':>6}"]
        for name in VARIANTS:
            r = solve_variant(self.csp, name, timeout=10, max_backtracks=50000)
            soft = r.soft_violations if r.solved else "-"
            lines.append(f"{name:<18}{r.status:<16}{r.backtracks:>11}{r.time_sec:>10.3f}{soft:>6}")
        messagebox.showinfo("Comparison (limit 10 s or 50000 backtracks)", "\n".join(lines))

    def save(self):
        if self.result is None or not self.result.solved:
            messagebox.showwarning("Nothing to save", "Solve first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                            initialfile="timetable.xlsx",
                                            filetypes=[("Excel", "*.xlsx")])
        if path:
            export_excel(self.csp, self.result, path)
            messagebox.showinfo("Saved", f"Saved to {path}")

    def new_data(self):
        generate(self.data_dir, seed=int.from_bytes(os.urandom(2), "big"))
        self.fixed = []
        self.show_fixed()
        self.load_csp()
        self.info.config(text="New data generated. Press Solve")


def run_gui(data_dir="data"):
    root = tk.Tk()
    SchedulerApp(root, data_dir)
    root.mainloop()


if __name__ == "__main__":
    run_gui()
