
# simulator.py -- the complete simulation engine.
#
# Plain functions on plain data, no classes. All mutable state of a running
# session lives in one dict, `sim`, passed explicitly to every function:
#
#   sim = {
#     "config":        the project config dict (factory, visual, sections, pauses)
#     "sections":      one state dict per production section, see load_sections
#     "pauses":        one state dict per pause, see load_pauses
#     "time":          float, simulated seconds since factory start
#     "next_uid":      int, id given to the next unit
#     "finished":      units that have left the line, in order
#     "late":          units predicted to exceed the max cycle time
#     "starving":      True once starvation has lasted past the threshold
#     "starved_since": float, simulated seconds of continuous starvation
#     "last_inflow":   float, sim time of the last inflow attempt
#   }
#
# A unit is {"uid": int, "start": float, "hole": bool, "done": float or None}.
# A section slot holds either a unit dict or None.
#
# Determinism contract: the same config always produces the same state
# sequence. Replay, statistics and undo all build on that, so nothing in
# this module may use randomness or read the real clock.

from shared import GREEN, YELLOW, RED

INFLOW_INTERVAL = 10  # simulated seconds between inflow attempts


# time

def time_to_sec(text):
    """'10:30' -> 37800. Text must be HH:MM."""
    hours, minutes = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60


def day_start(sim):
    return time_to_sec(sim["config"]["factory"].get("start_time", "06:00"))


def day_end(sim):
    """Factory end time; end before start means a night shift (next day)."""
    end = time_to_sec(sim["config"]["factory"].get("end_time", "16:00"))
    if end <= day_start(sim):
        end += 24 * 3600
    return end


def shift_sec(sim, text):
    """'HH:MM' on the factory timeline. Night shift: early hours are next day."""
    seconds = time_to_sec(text)
    if seconds < day_end(sim) - 24 * 3600:
        seconds += 24 * 3600
    return seconds


def now_sec(sim):
    """Absolute time of day, in seconds (factory start + sim time)."""
    return day_start(sim) + sim["time"]


def clock(sim):
    """Clock text for the GUI, e.g. '10:30:00'."""
    total = int(now_sec(sim))
    h, m, s = (total // 3600) % 24, (total % 3600) // 60, total % 60
    return f"{h:02}:{m:02}:{s:02}"


# state

def load_sections(sim):
    """(Re)build section state from config. Slots always start empty."""
    sim["sections"] = [
        {
            "cfg": cfg,
            "start_sec": shift_sec(sim, cfg.get("earliest_start", "06:00")),
            "last_move": 0.0,
            "slots": [None] * int(cfg.get("length", 5)),
        }
        for cfg in sim["config"]["sections"]
    ]


def load_pauses(sim):
    """(Re)build pause state from config. 'made' counts holes created."""
    sim["pauses"] = []
    for p in sim["config"].get("pauses", []):
        start = shift_sec(sim, p["start_time"])
        sim["pauses"].append({
            "name": p.get("name", ""),
            "start_sec": start,
            "end_sec": start + p.get("duration_min", 0) * 60,
            "sections": p.get("affected_sections", []),
            "hole_size": p.get("hole_size", 0),
            "made": 0,
            "active": False,
        })


def new_sim(config):
    """Create the session state for a config."""
    sim = {
        "config": config,
        "sections": [],
        "pauses": [],
        "time": 0.0,
        "next_uid": 0,
        "finished": [],
        "late": 0,
        "starving": False,
        "starved_since": 0.0,
        "last_inflow": 0.0,
    }
    reset(sim)
    return sim


def reset(sim):
    """Back to factory start: empty line, no units, no history."""
    sim["time"] = 0.0
    sim["next_uid"] = 0
    sim["finished"] = []
    sim["late"] = 0
    sim["starving"] = False
    sim["starved_since"] = 0.0
    sim["last_inflow"] = 0.0
    load_sections(sim)
    load_pauses(sim)


# metrics

def step_sec(section):
    """Simulated seconds one slot-advance takes in this section."""
    cfg = section["cfg"]
    return max(1, int(cfg.get("step_time", 120) * cfg.get("temp_sensitivity", 1.0)))


def wip(sim):
    """Units in the line right now. Holes do not count."""
    return sum(
        1
        for sec in sim["sections"]
        for unit in sec["slots"]
        if unit and not unit["hole"]
    )


def traffic_color(sim):
    """Green/yellow/red from work-in-progress against the thresholds."""
    factory = sim["config"]["factory"]
    count = wip(sim)
    if count >= factory.get("critical_wip", 24):
        return RED
    if count >= factory.get("warning_wip", 20):
        return YELLOW
    return GREEN


def count_late(sim):
    """Predict units that will exceed the cycle time limit, store in sim['late']."""
    limit = sim["config"]["factory"].get("max_cycle_time_min", 60) * 60
    late = 0
    for i, sec in enumerate(sim["sections"]):
        for j, unit in enumerate(sec["slots"]):
            if not unit or unit["hole"]:
                continue
            remaining = (len(sec["slots"]) - 1 - j) * step_sec(sec)
            for later in sim["sections"][i + 1:]:
                remaining += len(later["slots"]) * step_sec(later)
            if sim["time"] - unit["start"] + remaining > limit:
                late += 1
    sim["late"] = late


# pauses

def active_pauses(sim):
    now = now_sec(sim)
    return [p for p in sim["pauses"] if p["start_sec"] <= now < p["end_sec"]]


def in_pause(sim, section_id):
    """Is this section standing still because of an active pause?"""
    now = now_sec(sim)
    return any(
        p["start_sec"] <= now < p["end_sec"] and section_id in p["sections"]
        for p in sim["pauses"]
    )


# movement

def move_unit(section, index):
    """Advance one slot inside a section: slot i-1 -> slot i, if i is empty."""
    slots = section["slots"]
    if slots[index - 1] and not slots[index]:
        slots[index] = slots[index - 1]
        slots[index - 1] = None


def hand_off(sim, section_index):
    """Move the unit at the section end into the next section, or out of the line."""
    sec = sim["sections"][section_index]
    unit = sec["slots"][-1]
    if not unit:
        return
    if section_index + 1 < len(sim["sections"]):
        target = sim["sections"][section_index + 1]["slots"]
        if target[0] is None:
            target[0] = unit
            sec["slots"][-1] = None
    else:
        unit["done"] = sim["time"]
        sim["finished"].append(unit)
        sec["slots"][-1] = None


def step_section(sim, section_index):
    """One section's advance, if its step time has elapsed.

    Walks backwards so every unit moves at most one slot per tick;
    that is what keeps the tick deterministic.
    """
    sec = sim["sections"][section_index]
    if now_sec(sim) < sec["start_sec"]:
        return
    # 'duration' mode: the section stands still during its pauses.
    if sec["cfg"].get("pause_mode") == "duration" and in_pause(sim, sec["cfg"].get("id")):
        return
    if sim["time"] - sec["last_move"] < step_sec(sec):
        return
    for index in range(len(sec["slots"]) - 1, 0, -1):
        move_unit(sec, index)
    hand_off(sim, section_index)
    sec["last_move"] = sim["time"]


# inflow

def add_unit(sim):
    """Feed one unit into the line head. Returns False if the head is full."""
    head = sim["sections"][0]["slots"]
    if head[0] is not None:
        return False
    head[0] = {"uid": sim["next_uid"], "start": sim["time"], "hole": False, "done": None}
    sim["next_uid"] += 1
    return True


def add_hole(sim):
    """Feed one hole into the line head. Returns False if the head is full."""
    head = sim["sections"][0]["slots"]
    if head[0] is not None:
        return False
    head[0] = {"uid": -1, "start": sim["time"], "hole": True, "done": None}
    return True


def uses_holes(sim, pause):
    """Does the pause affect any section in 'hole_size' mode?"""
    return any(
        sec["cfg"].get("id") in pause["sections"]
        and sec["cfg"].get("pause_mode", "hole_size") == "hole_size"
        for sec in sim["sections"]
    )


def inflow(sim):
    """Feed the line: units normally, holes during a 'hole_size' pause."""
    pauses = [p for p in active_pauses(sim) if uses_holes(sim, p)]
    if not pauses:
        add_unit(sim)
        return
    for p in pauses:
        if p["made"] < p["hole_size"] and add_hole(sim):
            p["made"] += 1


# starvation

def update_starvation(sim):
    """Flag starvation when a started, unpaused section stands without input."""
    starving = any(
        now_sec(sim) >= sec["start_sec"]
        and not in_pause(sim, sec["cfg"].get("id", 0))
        and sec["slots"][0] is None
        for sec in sim["sections"]
    )
    if starving:
        sim["starved_since"] += 1
    else:
        sim["starved_since"] = 0.0
    threshold = sim["config"]["factory"].get("starvation_threshold_min", 5) * 60
    sim["starving"] = sim["starved_since"] >= threshold


# tick

def tick(sim):
    """Advance the simulation by one second. Returns False at day end.

    The order below is part of the contract; changing it changes the run.
    """
    if now_sec(sim) >= day_end(sim):
        return False

    sim["time"] += 1
    now = now_sec(sim)

    # Pause edges: on activation, reset the hole budget and feed at once.
    for p in sim["pauses"]:
        active = p["start_sec"] <= now < p["end_sec"]
        if active and not p["active"]:
            p["active"] = True
            p["made"] = 0
            sim["last_inflow"] = sim["time"] - INFLOW_INTERVAL
        elif not active and p["active"]:
            p["active"] = False

    # Movement, downstream section first, so that space is freed before hand-off.
    for section_index in reversed(range(len(sim["sections"]))):
        step_section(sim, section_index)

    count_late(sim)
    update_starvation(sim)

    if sim["time"] - sim["last_inflow"] >= INFLOW_INTERVAL:
        inflow(sim)
        sim["last_inflow"] = sim["time"]

    return True
