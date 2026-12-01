"""Helper for the retraining Job of module 05 (Human-in-the-Loop).

Collects the files needed to submit jobs/retrain.py as an ML Job into a temporary directory.
retrain.py imports fraud_train.py / registry.py / metrics.py from the same directory,
so the whole directory is submitted (not all of common/).
"""

import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOB_FILES = [
    ROOT / "jobs" / "retrain.py",
    ROOT / "common" / "fraud_train.py",
    ROOT / "common" / "registry.py",
    ROOT / "common" / "metrics.py",
    ROOT / "common" / "i18n.py",  # registry.py imports it when run as a flat module
]


def stage_dir() -> str:
    """Return the path of a temporary directory holding retrain.py and its dependencies (pass it as target to jobs.submit)."""
    d = tempfile.mkdtemp(prefix="retrain_")
    for src in JOB_FILES:
        shutil.copy(src, d)
    return d
