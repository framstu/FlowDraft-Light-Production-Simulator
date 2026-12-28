
# stats_window.py -- statistics over runs: line chart, table, CSV export.
#
# The engine never stores statistics. On open, the current run's finished
# units are copied into config['last_run_stats'] (stored the next time the
# project is saved); the window can then show that block from any project
# file in the Projects folder.

import os
import json
import csv
from datetime import datetime

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import shared
from shared import BG, TEXT, GRAY


class StatsWindow(tk.Toplevel):
    def __init__(self, parent, sim):
        super().__init__(parent)
        self.sim = sim
        self.title("Statistics")
        self.geometry("900x600")
        self.configure(bg=BG)
        self.files = self.find_project_files()
        self.index = self.index_of_current()
        self.build()
        self.remember_current_run()
        self.update_view()

    # files

    def find_project_files(self):
        """All project JSON files, oldest first, preferring a Projects folder."""
        base = os.path.dirname(os.path.abspath(shared.CURRENT_PROJECT_FILE))
        folder = os.path.join(base, "Projects")
        if not os.path.isdir(folder):
            folder = base
        files = [os.path.join(folder, name)
                 for name in os.listdir(folder)
                 if name.lower().endswith(".json")]
        files.sort(key=os.path.getmtime)
        return files

    def index_of_current(self):
        current = os.path.abspath(shared.CURRENT_PROJECT_FILE)
        for index, path in enumerate(self.files):
            if os.path.abspath(path) == current:
                return index
        return len(self.files) - 1 if self.files else -1

    def remember_current_run(self):
        """Copy this run's finished units into the config for later saving."""
        if not self.sim["finished"]:
            return
        units = [
            {
                "uid": u["uid"],
                "start_time": u["start"],
                "finished_time": u["done"],
                "total_time": u["done"] - u["start"],
            }
            for u in self.sim["finished"]
            if not u["hole"] and u["done"] is not None
        ]
        self.sim["config"]["last_run_stats"] = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "units": units,
        }

    def stats_from_file(self, path):
        """Read the last_run_stats block from a project file."""
        # The current project may have newer stats in memory than on disk.
        if os.path.abspath(path) == os.path.abspath(shared.CURRENT_PROJECT_FILE):
            return self.sim["config"].get("last_run_stats")
        try:
            with open(path, "r") as f:
                config = json.load(f)
        except Exception as error:
            messagebox.showerror("Error", f"Could not load {path}: {error}")
            return None
        return config.get("last_run_stats")

    # widgets

    def build(self):
        self.header = tk.Label(self, text="", bg=BG, fg=TEXT,
                               font=("Segoe UI", 12, "bold"))
        self.header.pack(pady=5)

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=10, pady=5)
        ttk.Button(bar, text="\u27e8 Older", command=lambda: self.browse(-1)).pack(side="left", padx=5)
        ttk.Button(bar, text="Newer \u27e9", command=lambda: self.browse(1)).pack(side="left", padx=5)
        ttk.Button(bar, text="Export CSV", command=self.export_csv).pack(side="right", padx=5)

        self.chart = tk.Canvas(self, bg=BG, highlightthickness=0, height=250)
        self.chart.pack(fill="x", padx=10, pady=5)

        table = tk.Frame(self)
        table.pack(fill="both", expand=True, padx=10, pady=5)
        self.tree = ttk.Treeview(table, columns=("uid", "start", "end", "total"),
                                  show="headings")
        for key, title in (("uid", "Unit"), ("start", "Start time (s)"),
                           ("end", "End time (s)"), ("total", "Total time (s)")):
            self.tree.heading(key, text=title)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        vsb.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=vsb.set)

    # view

    def update_view(self):
        self.tree.delete(*self.tree.get_children())
        self.chart.delete("all")
        if self.index < 0:
            self.header.config(text="No project files found.")
            return
        path = self.files[self.index]
        stats = self.stats_from_file(path)
        if not stats or not stats.get("units"):
            self.header.config(text=f"{os.path.basename(path)} \u2013 no stats saved yet.")
            return
        self.header.config(text=f"{os.path.basename(path)} \u2013 Last run: "
                                f"{self.format_timestamp(stats.get('timestamp', ''))}")
        for unit in stats["units"]:
            self.tree.insert("", "end", values=(
                unit["uid"],
                f"{unit['start_time']:.1f}",
                f"{unit['finished_time']:.1f}",
                f"{unit['total_time']:.1f}",
            ))
        self.draw_chart([u["total_time"] for u in stats["units"]])

    def format_timestamp(self, text):
        try:
            return datetime.fromisoformat(text).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return text

    def draw_chart(self, times):
        """Cycle time per unit, drawn as a simple line chart."""
        self.update_idletasks()  # without this the width is still 1
        width = self.chart.winfo_width()
        height = int(self.chart["height"])
        margin = 40
        x0, y0, x1, y1 = margin, margin, width - margin, height - margin
        low, high = min(times), max(times)
        if high == low:
            high += 1.0
        count = len(times)
        xs = [(x0 + x1) / 2] if count == 1 else \
             [x0 + i * (x1 - x0) / (count - 1) for i in range(count)]
        ys = [y1 - (t - low) / (high - low) * (y1 - y0) for t in times]

        self.chart.create_rectangle(x0, y0, x1, y1, outline=GRAY)
        for i in range(1, count):
            self.chart.create_line(xs[i - 1], ys[i - 1], xs[i], ys[i],
                                   fill="#4CAF50", width=2)
        for x, y in zip(xs, ys):
            self.chart.create_oval(x - 3, y - 3, x + 3, y + 3,
                                   fill="#4CAF50", outline="")
        self.chart.create_text(x0, y0 - 10, text="Cycle time (s)", fill=TEXT, anchor="w")
        self.chart.create_text(x1, y1 + 10, text="Units", fill=TEXT, anchor="e")

    def browse(self, delta):
        if 0 <= self.index + delta < len(self.files):
            self.index += delta
            self.update_view()

    # export

    def export_csv(self):
        if self.index < 0:
            messagebox.showinfo("Export", "No project selected.")
            return
        stats = self.stats_from_file(self.files[self.index])
        if not stats or not stats.get("units"):
            messagebox.showinfo("Export", "No stats to export for this project.")
            return
        target = filedialog.asksaveasfilename(defaultextension=".csv",
                                              filetypes=[("CSV", "*.csv")],
                                              title="Export stats to CSV")
        if not target:
            return
        try:
            with open(target, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["uid", "start_time", "finished_time", "total_time"])
                for unit in stats["units"]:
                    writer.writerow([unit["uid"], unit["start_time"],
                                     unit["finished_time"], unit["total_time"]])
            messagebox.showinfo("Export", f"Stats exported to {target}")
        except Exception as error:
            messagebox.showerror("Export error", f"Could not export CSV: {error}")
