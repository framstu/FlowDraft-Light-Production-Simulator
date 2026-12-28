
# gui_windows.py -- modal windows for editing sections, pauses and times.
#
# Every window edits the config dict in place. On Save it writes the
# project file, asks the engine to rebuild its section/pause state, and
# calls back so the main window redraws.

import re
import tkinter as tk
from tkinter import ttk, messagebox

from shared import BG, PANEL, TEXT, GREEN, save_config
import simulator

TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def valid_time(text):
    """Accept HH:MM with real hours and minutes."""
    if not TIME_RE.match(text):
        return False
    hours, minutes = map(int, text.split(":"))
    return 0 <= hours < 24 and 0 <= minutes < 60


def make_modal(window, parent):
    """Keep the window on top and block input to the main window."""
    window.transient(parent)
    window.grab_set()
    window.focus_set()
    try:
        window.wait_visibility()
    except Exception:
        pass


def labeled_entry(parent, label, value):
    """One grid row: label on the left, prefilled entry on the right."""
    row = parent.grid_size()[1]
    tk.Label(parent, text=label, bg=PANEL, fg=TEXT).grid(
        row=row, column=0, padx=5, pady=2, sticky="w")
    entry = tk.Entry(parent)
    entry.insert(0, str(value))
    entry.grid(row=row, column=1, padx=5, pady=2, sticky="w")
    return entry


class ScrollableFrame(tk.Frame):
    """Vertical-scrolling area; pack rows inside self.inner."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfig(self.window_id, width=e.width))


SECTION_FIELDS = ("title", "length", "step_time", "temp_sensitivity",
                  "buffer_limit", "earliest_start")


class SectionConfigWindow(tk.Toplevel):
    def __init__(self, parent, sim, refresh):
        super().__init__(parent)
        self.sim, self.refresh = sim, refresh
        self.title("Configuration - Sections")
        self.geometry("800x600")
        self.configure(bg=BG)
        make_modal(self, parent)
        self.entries = {}
        self.area = None
        bar = tk.Frame(self, bg=BG)
        bar.pack(side="bottom", fill="x", padx=10, pady=5)
        ttk.Button(bar, text="+ Add section", command=self.add_section).pack(side="left", padx=5)
        ttk.Button(bar, text="Save", command=self.save).pack(side="right", padx=5)
        self.build()

    def build(self):
        if self.area:
            self.area.destroy()
        self.entries.clear()
        self.area = ScrollableFrame(self)
        self.area.pack(fill="both", expand=True, padx=10, pady=10)
        for index, section in enumerate(self.sim["config"]["sections"]):
            self.build_section(index, section)

    def build_section(self, index, section):
        frame = tk.LabelFrame(self.area.inner, text=section["title"], bg=PANEL, fg=TEXT)
        frame.pack(fill="x", padx=5, pady=5)
        for label in SECTION_FIELDS:
            self.entries[(index, label)] = labeled_entry(frame, label, section.get(label, ""))
        row = frame.grid_size()[1]
        tk.Label(frame, text="pause_mode", bg=PANEL, fg=TEXT).grid(
            row=row, column=0, padx=5, pady=2, sticky="w")
        mode = ttk.Combobox(frame, values=["hole_size", "duration"], state="readonly", width=12)
        mode.set(section.get("pause_mode", "hole_size"))
        mode.grid(row=row, column=1, padx=5, pady=2, sticky="w")
        self.entries[(index, "pause_mode")] = mode
        ttk.Button(frame, text="- Remove",
                   command=lambda idx=index: self.remove_section(idx)).grid(
            row=row + 1, column=0, columnspan=2, pady=5)

    def add_section(self):
        sections = self.sim["config"]["sections"]
        new_id = max((s["id"] for s in sections), default=0) + 1
        sections.append({
            "id": new_id,
            "title": f"Section {new_id}",
            "length": 5,
            "step_time": 120,
            "temp_sensitivity": 1.0,
            "buffer_limit": 2,
            "color": GREEN,
            "earliest_start": "06:00",
            "pause_mode": "hole_size",
        })
        save_config(self.sim["config"])
        self.build()

    def remove_section(self, index):
        sections = self.sim["config"]["sections"]
        if len(sections) <= 1:
            messagebox.showinfo("Sections", "The line needs at least one section.")
            return
        del sections[index]
        save_config(self.sim["config"])
        self.build()

    def collect(self):
        """Read and validate all fields before anything is written."""
        values = {}
        for index in range(len(self.sim["config"]["sections"])):
            entry = lambda label: self.entries[(index, label)].get()  # noqa: E731
            values[(index, "title")] = entry("title")
            for label in ("length", "step_time", "buffer_limit"):
                values[(index, label)] = int(entry(label))
            if values[(index, "length")] < 1:
                raise ValueError(f"Length of section {index + 1} must be at least 1")
            values[(index, "temp_sensitivity")] = float(entry("temp_sensitivity"))
            values[(index, "earliest_start")] = entry("earliest_start")
            if not valid_time(values[(index, "earliest_start")]):
                raise ValueError(f"Invalid time for section {index + 1}: "
                                 f"{values[(index, 'earliest_start')]}")
            values[(index, "pause_mode")] = entry("pause_mode")
        return values

    def save(self):
        try:
            values = self.collect()
        except ValueError as error:
            messagebox.showerror("Error", str(error))
            return
        for (index, label), value in values.items():
            self.sim["config"]["sections"][index][label] = value
        save_config(self.sim["config"])
        simulator.load_sections(self.sim)
        self.refresh()


PAUSE_FIELDS = ("name", "start_time", "duration_min", "hole_size")


class PauseConfigWindow(tk.Toplevel):
    def __init__(self, parent, sim, refresh):
        super().__init__(parent)
        self.sim, self.refresh = sim, refresh
        self.title("Configuration - Pauses")
        self.geometry("800x600")
        self.configure(bg=BG)
        make_modal(self, parent)
        self.entries = {}
        self.section_vars = []
        self.area = None
        bar = tk.Frame(self, bg=BG)
        bar.pack(side="bottom", fill="x", padx=10, pady=5)
        ttk.Button(bar, text="+ Add pause", command=self.add_pause).pack(side="left", padx=5)
        ttk.Button(bar, text="Save", command=self.save).pack(side="right", padx=5)
        self.build()

    def build(self):
        if self.area:
            self.area.destroy()
        self.entries.clear()
        self.section_vars = []
        self.area = ScrollableFrame(self)
        self.area.pack(fill="both", expand=True, padx=10, pady=10)
        for index, pause in enumerate(self.sim["config"]["pauses"]):
            self.build_pause(index, pause)

    def build_pause(self, index, pause):
        frame = tk.LabelFrame(self.area.inner, text=pause.get("name", f"Pause {index + 1}"),
                              bg=PANEL, fg=TEXT)
        frame.pack(fill="x", padx=5, pady=5)
        for label in PAUSE_FIELDS:
            self.entries[(index, label)] = labeled_entry(frame, label, pause.get(label, ""))
        row = frame.grid_size()[1]
        tk.Label(frame, text="affected_sections", bg=PANEL, fg=TEXT).grid(
            row=row, column=0, padx=5, pady=2, sticky="nw")
        boxes = tk.Frame(frame, bg=PANEL)
        boxes.grid(row=row, column=1, padx=5, pady=2, sticky="w")
        self.section_vars.append([])
        for section in self.sim["config"]["sections"]:
            var = tk.BooleanVar(value=(section["id"] in pause.get("affected_sections", [])))
            tk.Checkbutton(boxes, text=section["title"], variable=var,
                           bg=PANEL, fg=TEXT, selectcolor=PANEL).pack(anchor="w")
            self.section_vars[-1].append((section["id"], var))
        ttk.Button(frame, text="Remove",
                   command=lambda idx=index: self.remove_pause(idx)).grid(
            row=row + 1, column=0, columnspan=2, pady=5)

    def add_pause(self):
        pauses = self.sim["config"]["pauses"]
        pauses.append({
            "name": f"Pause {len(pauses) + 1}",
            "start_time": "10:00",
            "duration_min": 15,
            "affected_sections": [s["id"] for s in self.sim["config"]["sections"][:2]],
            "hole_size": 5,
        })
        save_config(self.sim["config"])
        self.build()

    def remove_pause(self, index):
        pauses = self.sim["config"]["pauses"]
        if len(pauses) <= 1 and not messagebox.askyesno(
                "Confirm", "This is the last pause. Remove anyway?"):
            return
        del pauses[index]
        save_config(self.sim["config"])
        self.build()

    def collect(self):
        values = {}
        for index in range(len(self.sim["config"]["pauses"])):
            entry = lambda label: self.entries[(index, label)].get()  # noqa: E731
            values[(index, "name")] = entry("name")
            values[(index, "start_time")] = entry("start_time")
            if not valid_time(values[(index, "start_time")]):
                raise ValueError(f"Invalid time for pause {index + 1}: "
                                 f"{values[(index, 'start_time')]}")
            values[(index, "duration_min")] = int(entry("duration_min"))
            values[(index, "hole_size")] = int(entry("hole_size"))
            values[(index, "affected_sections")] = [
                section_id for section_id, var in self.section_vars[index] if var.get()
            ]
        return values

    def save(self):
        try:
            values = self.collect()
        except ValueError as error:
            messagebox.showerror("Error", str(error))
            return
        for (index, label), value in values.items():
            self.sim["config"]["pauses"][index][label] = value
        save_config(self.sim["config"])
        simulator.load_pauses(self.sim)
        self.refresh()


TIME_FIELDS = (
    ("start_time", "Start time (HH:MM)"),
    ("end_time", "End time (HH:MM)"),
    ("max_cycle_time_min", "Max cycle time (min)"),
    ("starvation_threshold_min", "Starvation threshold (min)"),
)


class TimeConfigWindow(tk.Toplevel):
    def __init__(self, parent, sim, refresh):
        super().__init__(parent)
        self.sim, self.refresh = sim, refresh
        self.title("Configuration - Time")
        self.geometry("400x260")
        self.configure(bg=BG)
        make_modal(self, parent)
        self.entries = {}
        form = tk.Frame(self, bg=BG)
        form.pack(fill="both", expand=True, padx=10, pady=10)
        factory = self.sim["config"]["factory"]
        for key, label in TIME_FIELDS:
            self.entries[key] = labeled_entry(form, label, factory.get(key, ""))
        ttk.Button(form, text="Save", command=self.save).grid(
            row=form.grid_size()[1], column=0, columnspan=2, pady=10)

    def save(self):
        try:
            start = self.entries["start_time"].get()
            end = self.entries["end_time"].get()
            if not valid_time(start):
                raise ValueError(f"Invalid start time: {start}")
            if not valid_time(end):
                raise ValueError(f"Invalid end time: {end}")
            limit = int(self.entries["max_cycle_time_min"].get())
            threshold = int(self.entries["starvation_threshold_min"].get())
        except ValueError as error:
            messagebox.showerror("Error!", str(error))
            return
        factory = self.sim["config"]["factory"]
        factory["start_time"] = start
        factory["end_time"] = end
        factory["max_cycle_time_min"] = limit
        factory["starvation_threshold_min"] = threshold
        save_config(self.sim["config"])
        self.refresh()
