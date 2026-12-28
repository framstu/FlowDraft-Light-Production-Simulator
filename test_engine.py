
# test_engine.py -- headless smoke test for the engine (no GUI needed).
# Run: python test_engine.py

import copy

import default
import simulator


def run(config):
    sim = simulator.new_sim(config)
    while simulator.tick(sim):
        pass
    return sim


def check(label, condition):
    print(f"{label}: {'OK' if condition else 'FAIL'}")
    assert condition


def main():
    # A full default day: 06:00-16:00.
    sim = run(copy.deepcopy(default.DEFAULT_CONFIG))
    units = [u for u in sim["finished"] if not u["hole"]]
    check("day ends at 16:00 (36000 s)", sim["time"] == 36000)
    # Throughput is capped by the slowest section: 125 s per slot gives
    # roughly one unit per 125 s, so a 10-hour day finishes around 270.
    check("units reached the end", len(units) > 250)
    check("uids are unique", len({u["uid"] for u in units}) == len(units))
    check("cycle times are sane",
          all(0 <= u["done"] - u["start"] <= sim["time"] for u in units))
    print(f"  finished={len(units)}, wip={simulator.wip(sim)}, "
          f"late={sim['late']}, starving={sim['starving']}")

    # A hole_size pause: exactly hole_size holes enter the line, no units.
    config = copy.deepcopy(default.DEFAULT_CONFIG)
    config["pauses"] = [{"name": "Break", "start_time": "09:00",
                         "duration_min": 60, "affected_sections": [1],
                         "hole_size": 5}]
    sim = run(config)
    holes = [u for u in sim["finished"] if u["hole"]]
    check("holes fed during pause", len(holes) == 5)

    # A section with a later earliest_start must not stop the run.
    config = copy.deepcopy(default.DEFAULT_CONFIG)
    config["sections"][2]["earliest_start"] = "08:00"
    sim = run(config)
    check("delayed start section accepted", sim["time"] == 36000)

    # Determinism: same config, same result.
    a, b = run(config), run(config)
    check("deterministic",
          len(a["finished"]) == len(b["finished"]) and a["late"] == b["late"])

    # A 'duration' pause stops the section.
    config = copy.deepcopy(default.DEFAULT_CONFIG)
    config["sections"][1]["pause_mode"] = "duration"
    config["pauses"] = [{"name": "Stop", "start_time": "09:00",
                         "duration_min": 30, "affected_sections": [2]}]
    sim = simulator.new_sim(config)
    while simulator.now_sec(sim) < simulator.time_to_sec("09:00"):
        simulator.tick(sim)
    before = list(sim["sections"][1]["slots"][1:])
    for _ in range(600):
        simulator.tick(sim)
    check("duration pause stops section", sim["sections"][1]["slots"][1:] == before)

    # The default line must not end the day flagged as starving.
    sim = run(copy.deepcopy(default.DEFAULT_CONFIG))
    check("no false starvation", not sim["starving"])

    # Night shift: a pause after midnight still happens.
    config = copy.deepcopy(default.DEFAULT_CONFIG)
    config["factory"].update(start_time="22:00", end_time="06:00")
    for section in config["sections"]:
        section["earliest_start"] = "22:00"
    config["pauses"] = [{"name": "Night", "start_time": "02:00", "duration_min": 30,
                         "affected_sections": [1], "hole_size": 5}]
    sim = run(config)
    check("night shift pause", any(u["hole"] for u in sim["finished"]))

    print("All checks passed.")


if __name__ == "__main__":
    main()