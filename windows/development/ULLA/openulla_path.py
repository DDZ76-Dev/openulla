"""Locate the OpenULLA sources.

Standalone workspace: an upstream checkout in repos/ (see scripts/repositories.json).
Inside the OpenULLA fork: this tree lives in windows/, so OpenULLA is the
fork root one level up.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def openulla_path(sub="", prefer="openulla-colorfulshadow"):
    candidates = [ROOT / "repos" / prefer, ROOT / "repos/openulla-colorfulshadow",
                  ROOT / "repos/openulla-original", ROOT.parent]
    for base in candidates:
        if (base / "openulla").is_dir():
            return str(base / sub) if sub else str(base)
    raise ImportError("OpenULLA not found: clone it into repos/ or run from the OpenULLA fork")
