# FlowDraft Light Production Simulator v1.0

![Main screen](img/scr_01.png)

## Overview

FlowDraft Light is a lightweight production line simulator designed for small to medium-sized manufacturing environments. It provides a practical way to model, test and optimize production flows through a simple and configurable interface.
The project also serves as an experiment in LLM-assisted GUI programming for building tools for production planning, analysis and visualization.
Originally developed as a personal tool, this version includes only the essential components required for practical use and modification, with sensitive or proprietary elements removed.

## Why?

Visualizing how small disruptions ripple through a production line shouldn't require a massive software suite or weeks of setup
— especially when a straightforward visual tool makes it much easier for teams to see what is happening and agree on changes.
FlowDraft Light started as a personal tool to quickly sketch out production flows, test break schedules, and see where queues build up.
It is intentionally kept lightweight and easy to modify—serving both as a practical planning aid for small-to-medium setups and a playground for experimenting with LLM-assisted GUI development.

## What the simulator does

Model a production line as a sequence of sections, each with a configurable number of slots, step time, temperature sensitivity and earliest start time.
Schedule pauses for breaks or maintenance, in two modes: as a fixed number of gaps in the flow, or as a standing halt.
Feed units into the line at a fixed interval, watch them move slot by slot, and record start and finish times for every unit.
Monitor work-in-progress (WIP) against factory-wide warning and critical thresholds, with a green/yellow/red traffic light.
Predict which units currently in the line will exceed the max cycle time.
Detect starvation: a section that has started and is not paused, but stands without input.
Save and load projects as JSON files, browse run statistics per project, and export them to CSV.

FlowDraft Light is intended for engineers, planners, tinkerers and managers who need a straightforward tool to test configurations and identify potential inefficiencies before implementation.

## Core Features

### 1. Section Configuration
Each production section is configured with:
- Id and title: Identity and label of the section.
- Length: Number of slots in the section.
- Step Time: Time (in simulated seconds) required for a unit to move from one slot to the next.
- Temperature Sensitivity: A multiplier on the step time (1.0 = no change). Higher values slow the section down.
- Earliest Start: The time of day the section begins accepting and moving units.
- Pause Mode: How the section handles scheduled pauses (see below).
- Two fields exist in the configuration but are not yet used by the engine: buffer_limit and color. They are kept for planned future features.

Example: A section with a step time of 120 seconds and a temperature sensitivity of 1.2 moves units every 144 simulated seconds.

### 2. Scheduled Pauses
- Pauses are scheduled in the project configuration. There are no condition-triggered or dynamic pauses.

Each pause is configured with:
- name: Label of the pause.
- start_time and duration_min: When the pause begins and how long it lasts.
- affected_sections: Which sections the pause applies to.
- hole_size: How many gaps to inject (used in hole_size mode).

Pause modes:
- hole_size: While the pause is active, a fixed number of holes (gaps) is fed into the line head instead of units.
- duration: While the pause is active, holes are fed into the line head; the gap is the paused time itself.

Example: A lunch pause from 12:00 with a 30-minute duration, applied to sections 1 and 2, with a hole size of 5, feeds five gaps into the line at 12:00 instead of units.

### 3. Simulation
- Tick-Based Engine: The simulation advances in fixed simulated increments, driven by a configurable tick rate (tick_ms). Speed is adjustable (0.5x, 1.0x, 2.0x, 4.0x).
- Unit Tracking: Each unit gets a unique ID, a start time and a finish time. Holes are empty slots moving through the line and do not count as WIP, which is particularly relevant in industries such as food production.
- Determinism: The same project configuration always produces the same run. The engine uses no randomness and never reads the real clock; this contract is documented in simulator.py and verified by the engine tests.
- Night Shift: An end time earlier than the start time is interpreted as the next day.

### 4. Metrics
- WIP and Traffic Light: The traffic light compares total work-in-progress against factory-wide thresholds: green below warning_wip, yellow from warning_wip, red from critical_wip. It is a factory-wide measure, not per-section.
- Late-Unit Prediction: With each tick, the engine estimates whether each unit in the line will exceed max_cycle_time_min by the time it finishes, and counts those units.
- Starvation Detection: A section counts as starving when it has started, is not paused, and its first slot is empty. After starvation_threshold_min of continuous starvation, a warning banner is shown. The flag is raised after the fact; the engine does not predict starvation in advance.

### 5. Visual Feedback
- GUI Dashboard: One scrolling canvas showing every section and its slots.
- Color-Coded Units: Slot colors encode unit age: green below 50 minutes, yellow from 50 minutes, red from 60 minutes. Holes are drawn as dark "GAP" slots.
- Header: Clock, max cycle time limit, WIP traffic box and starvation banner.

### 6. Factory-Wide Settings
- Operating Hours: Factory start and end times.
- Max Cycle Time: The limit used by the late-unit prediction.
- Starvation Threshold: How long a section may stand empty before the warning is raised.
- WIP Thresholds: Warning and critical levels for the traffic light.
- Visual Customization: Cell size and font size.

## Technical Structure

### Simulator Engine (simulator.py)
- A plain-function engine with no classes. All state of a running session lives in one dictionary (sim), passed explicitly to every function. The engine owns no GUI code, and the GUI owns no simulation state. The module header documents the state layout, the tick order (part of the determinism contract), and the invariants the engine maintains.

### Support Modules (shared.py, default.py)
- shared.py: Theme colors and project file handling. The current project file is config.json unless switched by Save As.
- default.py: The default project configuration.

### GUI (main.py, gui_windows.py, stats_window.py)
- Main Window (main.py): Toolbar, scrolling canvas, simulation loop and project handling. A corrupt project file is moved to .bak and replaced with defaults.

### Configuration Windows (gui_windows.py)
- Modal windows for editing sections, pauses and factory times. All fields are validated before anything is written.

### Stats Window (stats_window.py)
- Per-project statistics: a cycle-time line chart, a unit table and CSV export. When opened, a snapshot of the current run is stored in the project; the window then browses saved runs across project files in the Projects folder.

### Tests (test_engine.py)
- Headless invariant checks for the engine, runnable without a GUI:

python test_engine.py

The suite verifies day length, throughput, unique unit IDs, cycle-time bounds, exact hole counts from pauses, delayed section starts and determinism.

## Installation, getting started

FlowDraft Light is written in Python and uses the tkinter library. No additional dependencies are required. To run:
python main.py

## Configuration

- Start with the default project (config.json is created on first run) or load a project file via Load.
- Define production sections via Sections and pauses via Pauses.
- Set operating hours and thresholds via Time Configurations.
- Start the simulation and observe the production flow.

Example Configuration (config.json)

{
  "factory": {
    "name": "Production line",
    "start_time": "06:00",
    "end_time": "16:00",
    "max_cycle_time_min": 60,
    "tick_ms": 100,
    "warning_wip": 20,
    "critical_wip": 24,
    "starvation_threshold_min": 5
  },
  "visual": {
    "cell_size": 42,
    "font_size": 10,
    "dark_mode": true
  },
  "sections": [
    {
      "id": 1,
      "title": "Assembly",
      "length": 5,
      "step_time": 120,
      "temp_sensitivity": 1.0,
      "buffer_limit": 2,
      "color": "#4CAF50",
      "earliest_start": "06:00",
      "pause_mode": "hole_size"
    }
  ],
  "pauses": [
    {
      "name": "Lunch Break",
      "start_time": "12:00",
      "duration_min": 30,
      "affected_sections": [1],
      "hole_size": 5
    }
  ]
}

## Use Cases

### 1. Bottleneck Analysis
- Scenario: Production output is below target.
- Action: Adjust step times per section, watch where WIP accumulates, and use the late-unit prediction to see which configurations push units past the cycle-time limit.

### 2. Shift and Break Planning
- Scenario: Introducing a new shift or changing break schedules.
- Action: Simulate the schedule, including pauses in hole_size or duration mode, to see the impact on cycle times.

### 3. Training
- Scenario: Training new staff on production line dynamics.
- Action: Use the simulator to demonstrate how pauses, step times and line lengths affect the overall process.

## Project Context

FlowDraft Light is an experiment in using tkinter based GUI programming to create a practical, adaptable tool for production environments. The goal is to provide a simple yet effective simulator that can be modified and extended to fit specific needs. The codebase is designed to be clear and modular, making it accessible for further development or integration into larger systems.

## Known Quirks

- Some features were intentionally removed to keep the project lightweight and publicly shareable. FlowDraft Light is not an officially deployed industrial tool, but rather an experimental simulation platform.
- buffer_limit, pull_mode and per-section color are carried in the configuration but are not yet used by the engine.
- The stats window stores a snapshot of the run when it is opened; it does not update live during a run.
- The statistics table currently renders in the default light theme inside the dark window.
- Adding or removing a section or pause in the configuration windows saves the project file immediately; the same applies to edits.
- Saving a section configuration rebuilds the line state, so units in transit are cleared.

## Future Developments

- Implement per-section buffer limits and congestion flagging (buffer_limit is currently unused)
- Support for parallel production lines
- Enhanced starvation and temperature settings
- Integration with optimization algorithms
- Enhanced visualization options
- Redesigned GUI for optimized tkinter usage

## Project Status

FlowDraft Light is an evolving tool and will continue to receive updates and additional releases over time.

## Contributing

Contributions are welcome in the form of bug reports, feature suggestions, or code improvements. The project is open to modifications and extensions to better serve production planning needs. Please don't submit overly large chunks of agentic code.

## License

This project is licensed under the MIT-License. Users are free to use, modify, and distribute the software as needed.

## Author

Core ideas, architecture, simulation logic, and most of the implementation were created by Matias Back (matias.back@gmail.com).
GUI components and feature extensions were developed using LLM-assisted workflows.

