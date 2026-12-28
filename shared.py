# shared.py -- theme colors and project file handling.
#
# CURRENT_PROJECT_FILE is deliberately hard-coded to config.json: one
# known project file for this tool. save_config() never changes it unless
# asked to (Save As), so ordinary saving can never silently move the project.

import json
import os

# Theme colors
BG = "#1E1E1E"
PANEL = "#2B2B2B"
TEXT = "#F2F2F2"
GREEN = "#43A047"
YELLOW = "#FDD835"
RED = "#E53935"
GRAY = "#444444"

CURRENT_PROJECT_FILE = "config.json"


def save_config(config, path=None, set_current=False):
    """Write config as JSON to path (or the current project file).

    Returns the path written. Only changes the current project file when
    set_current=True (Save As).
    """
    global CURRENT_PROJECT_FILE
    path = path or CURRENT_PROJECT_FILE
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        json.dump(config, f, indent=4)
    if set_current:
        CURRENT_PROJECT_FILE = path
    return path


def set_current_project_file(path):
    """Switch the project file used by load_config() and stats."""
    global CURRENT_PROJECT_FILE
    CURRENT_PROJECT_FILE = path