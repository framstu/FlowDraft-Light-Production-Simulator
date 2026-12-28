
# main.py -- main window, project files, program entry.
#
# The GUI owns no simulation state. It reads the sim dict, draws it and
# forwards button presses to engine functions. Project handling is
# unchanged: config.json is the current project, Save As switches it, and
# a corrupt file is moved to .bak and replaced with defaults.

import os
import copy
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from json import JSONDecodeError

import shared
from shared import BG, PANEL, TEXT, GREEN, YELLOW, RED, GRAY, save_config
from default import DEFAULT_CONFIG
import simulator
from gui_windows import SectionConfigWindow, PauseConfigWindow, TimeConfigWindow
from stats_window import StatsWindow


def migrate_config(config):
    """Fill in fields missing from older project files."""
    config.setdefault("factory", {})
    factory = config["factory"]
    factory.setdefault("start_time", "06:00")
    factory.setdefault("end_time", "16:00")
    if "max_cycle_time_min" not in factory:
        factory["max_cycle_time_min"] = max(
            1, int(factory.get("max_cycle_time_sec", 3600) // 60))
    factory.setdefault("tick_ms", 100)
    factory.pop("max_cycle_time_sec", None)
    config.setdefault("visual", {})
    config["visual"].setdefault("cell_size", 42)
    config["visual"].setdefault("font_size", 10)
    config.setdefault("sections", [])
    config.setdefault("pauses", [])
    for section in config["sections"]:
        section.setdefault("pause_mode", "hole_size")
    return config


def load_config(path=None):
    """Read a project file; on corruption keep a .bak and use defaults."""
    path = path or shared.CURRENT_PROJECT_FILE
    if not os.path.exists(path):
        save_config(DEFAULT_CONFIG, path)
    try:
        with open(path, "r") as f:
            config = json.load(f)
    except (JSONDecodeError, ValueError):
        try:
            if os.path.exists(path):
                os.replace(path, path + ".bak")
        except Exception:
            pass
        save_config(DEFAULT_CONFIG, path)
        config = copy.deepcopy(DEFAULT_CONFIG)
    return migrate_config(config)


class Application(tk.Frame):
    """Main window: toolbar, scrolling canvas, simulation loop."""

    def __init__(self, master, sim):
        super().__init__(master)
        self.master, self.sim = master, sim
        self.running = False
        self.job = None  # pending after() call of the simulation loop
        self.speed_var = tk.StringVar(value="1.0x")
        self.configure(bg=BG)
        self.pack(fill="both", expand=True)
        self.build()

    # widgets

    def build(self):
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x")
        buttons = [
            ("New", self.new_proj),
            ("Load", self.load_proj),
            ("Save", self.save_proj),
            ("Save As", self.save_as_proj),
            ("Start", self.toggle_start_pause),
            ("Reset", self.reset),
            ("Sections", lambda: SectionConfigWindow(self.master, self.sim, self.on_config_changed)),
            ("Pauses", lambda: PauseConfigWindow(self.master, self.sim, self.on_config_changed)),
            ("Time Configurations", lambda: TimeConfigWindow(self.master, self.sim, self.on_config_changed)),
            ("Statistics", lambda: StatsWindow(self, self.sim)),
        ]
        for text, command in buttons:
            button = ttk.Button(top, text=text, command=command)
            button.pack(side="left", padx=5, pady=5)
            if text == "Start":
                self.btn_start = button

        speed = ttk.Combobox(top, textvariable=self.speed_var,
                             values=["0.5x", "1.0x", "2.0x", "4.0x"],
                             width=5, state="readonly")
        speed.pack(side="right", padx=5)
        ttk.Label(top, text="Speed:", background=PANEL, foreground=TEXT).pack(
            side="right", padx=5)

        area = tk.Frame(self)
        area.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(area, bg=BG, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        vsb.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=vsb.set)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        hsb.pack(fill="x")
        self.canvas.configure(xscrollcommand=hsb.set)

        self.update_gui()

    # simulation control

    def on_config_changed(self):
        self.update_gui()

    def toggle_start_pause(self):
        if self.running:
            self.stop()
            return
        self.running = True
        self.btn_start.config(text="Pause")
        self.simulate()

    def stop(self):
        """Stop the loop and cancel its pending call."""
        self.running = False
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        self.btn_start.config(text="Start")

    def reset(self):
        self.stop()
        simulator.reset(self.sim)
        self.update_gui()

    def simulate(self):
        if not simulator.tick(self.sim):
            self.stop()
            messagebox.showinfo("End", "Simulation finished.")
            return
        self.update_gui()
        speed = float(self.speed_var.get().replace("x", ""))
        delay = max(10, int(self.sim["config"]["factory"]["tick_ms"] / speed))
        self.job = self.after(delay, self.simulate)

    # project files

    def open_project(self, path, config):
        """Make path the current project and start a fresh simulation."""
        self.stop()
        shared.set_current_project_file(path)
        self.master.title(f"FlowDraft Light Production Simulator - {os.path.basename(path)}")
        self.sim = simulator.new_sim(config)
        self.update_gui()

    def new_proj(self):
        """Ask for a file name first, so no existing project gets overwritten."""
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        config = copy.deepcopy(DEFAULT_CONFIG)
        save_config(config, path)
        self.open_project(path, config)

    def load_proj(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        self.open_project(path, load_config(path))

    def save_proj(self):
        try:
            path = save_config(self.sim["config"])
            messagebox.showinfo("Saved", f"Project saved to {os.path.abspath(path)}")
        except Exception as error:
            messagebox.showerror("Save error", f"Could not save project: {error}")

    def save_as_proj(self):
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            save_config(self.sim["config"], path, set_current=True)
            self.master.title(f"FlowDraft Light Production Simulator - {os.path.basename(path)}")
            messagebox.showinfo("Saved", f"Project saved to {os.path.abspath(path)}")
        except Exception as error:
            messagebox.showerror("Save error", f"Could not save project: {error}")

    # drawing

    def update_gui(self):
        """Redraw the whole canvas from sim state."""
        self.canvas.delete("all")
        self.draw_header()
        size = self.sim["config"]["visual"]["cell_size"]
        y = 120
        for sec in self.sim["sections"]:
            self.draw_section(sec, y, size)
            y += 100
        box = self.canvas.bbox("all")
        self.canvas.configure(scrollregion=box if box else (0, 0, 1600, 900))

    def draw_header(self):
        """Limit, clock, WIP traffic box and starvation warning."""
        factory = self.sim["config"]["factory"]
        limit = factory.get("max_cycle_time_min", 60)
        self.canvas.create_text(1200, 10, text=f"Limit: {limit} min",
                                fill="white", font=("Segoe UI", 12, "bold"))
        self.canvas.create_text(1200, 40, text=simulator.clock(self.sim),
                                fill="white", font=("Consolas", 22, "bold"))
        self.canvas.create_rectangle(20, 20, 250, 80,
                                     fill=simulator.traffic_color(self.sim), outline="")
        self.canvas.create_text(135, 50, text=f"WIP: {simulator.wip(self.sim)}",
                                fill="white", font=("Segoe UI", 18, "bold"))
        if self.sim["starving"]:
            self.canvas.create_text(850, 40, text="STARVATION DETECTED", fill=RED,
                                    font=("Segoe UI", 18, "bold"))

    def draw_section(self, sec, y, size):
        self.canvas.create_text(60, y - 20, text=sec["cfg"].get("title", "Section"),
                                fill=TEXT, anchor="w", font=("Segoe UI", 14, "bold"))
        x = 60
        for unit in sec["slots"]:
            if unit:
                self.draw_unit(x, y, size, unit)
            else:
                self.canvas.create_rectangle(x, y, x + size, y + size,
                                             fill=GRAY, outline="#666666")
            x += size + 6

    def draw_unit(self, x, y, size, unit):
        if unit["hole"]:
            color, text = "#111111", "GAP"
        else:
            age = self.sim["time"] - unit["start"]
            color = RED if age >= 3600 else YELLOW if age >= 3000 else GREEN
            text = f"U{unit['uid']}\n{int(age) // 60}m"
        self.canvas.create_rectangle(x, y, x + size, y + size,
                                     fill=color, outline="#666666")
        self.canvas.create_text(x + size / 2, y + size / 2, text=text,
                                fill="white", font=("Consolas", 9, "bold"))


def main():
    sim = simulator.new_sim(load_config())
    root = tk.Tk()
    root.title("FlowDraft Light Production Simulator")
    root.geometry("1600x900")
    Application(root, sim)
    root.mainloop()


if __name__ == "__main__":
    main()
