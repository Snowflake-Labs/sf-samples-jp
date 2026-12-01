"""Synthetic data generator for RAW.INSPECTION_IMAGES (module 04a): 32x32 grayscale images of a metal surface.

A normal image is a smooth brightness gradient plus a fine periodic pattern plus noise, with small random shifts of
position and brightness. Four defect types are drawn on top of it (SCRATCH, SPOT, CRACK, MISSING). LIGHTING is a
**normal** image whose illumination changed (a strong gradient / brightness shift); it is labelled as not defective,
so a detector that only looks at "how different from usual" raises false alarms on it (anomaly != defect).

Only numpy is used. The random seed is fixed to 42, so the same call returns the same images.
"""

import numpy as np
import pandas as pd

SEED = 42
SIZE = 32
DEFECT_TYPES = ["SCRATCH", "SPOT", "CRACK", "MISSING"]
LIGHTING = "LIGHTING"

# Number of images per split: total, defects per type, LIGHTING images (normal, labelled not defective)
SPLITS = {
    "TRAIN": {"n": 2000, "defects": {"SCRATCH": 6, "SPOT": 6, "CRACK": 4, "MISSING": 4}, "lighting": 0},
    "VAL": {"n": 500, "defects": {"SCRATCH": 15, "SPOT": 15, "CRACK": 10, "MISSING": 10}, "lighting": 0},
    "TEST": {"n": 1000, "defects": {"SCRATCH": 30, "SPOT": 30, "CRACK": 20, "MISSING": 20}, "lighting": 50},
}

COLUMNS = ["IMAGE_ID", "SPLIT", "PIXELS", "IS_DEFECT", "DEFECT_TYPE", "BBOX_X", "BBOX_Y", "BBOX_W", "BBOX_H"]

_YY, _XX = np.mgrid[0:SIZE, 0:SIZE].astype("float64")


def _background(rng: np.random.Generator) -> np.ndarray:
    """A normal metal surface (float, about 0-255): gradient + periodic pattern + noise."""
    base = rng.normal(128, 8)
    gx, gy = rng.normal(0, 0.35), rng.normal(0, 0.35)
    img = base + gx * (_XX - SIZE / 2) + gy * (_YY - SIZE / 2)
    # fine brushed-metal pattern: periodic in x with a random phase, plus a weaker one in y
    phase_x, phase_y = rng.uniform(0, 2 * np.pi, 2)
    img += 5.0 * np.sin(2 * np.pi * _XX / 4 + phase_x) + 2.5 * np.sin(2 * np.pi * _YY / 8 + phase_y)
    img += rng.normal(0, 2.5, img.shape)
    return img


def _lighting(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Change the illumination: a strong gradient and a brightness shift (the surface itself is still normal)."""
    angle = rng.uniform(0, 2 * np.pi)
    amp = rng.uniform(1.2, 2.0) * rng.choice([-1, 1])
    ramp = (np.cos(angle) * (_XX - SIZE / 2) + np.sin(angle) * (_YY - SIZE / 2)) * amp / 2
    return img + ramp + rng.uniform(15, 28) * rng.choice([-1, 1])


def _clip_box(x0, y0, x1, y1):
    x0, y0 = max(0, int(np.floor(x0))), max(0, int(np.floor(y0)))
    x1, y1 = min(SIZE - 1, int(np.ceil(x1))), min(SIZE - 1, int(np.ceil(y1)))
    return x0, y0, x1 - x0 + 1, y1 - y0 + 1


def _draw_polyline(mask: np.ndarray, pts, width: float) -> None:
    """Draw a thick polyline into mask (float 0..1) by distance to the segments."""
    for (xa, ya), (xb, yb) in zip(pts[:-1], pts[1:]):
        dx, dy = xb - xa, yb - ya
        length2 = dx * dx + dy * dy + 1e-9
        t = np.clip(((_XX - xa) * dx + (_YY - ya) * dy) / length2, 0, 1)
        dist = np.hypot(_XX - (xa + t * dx), _YY - (ya + t * dy))
        mask[:] = np.maximum(mask, np.clip(1.0 - (dist - width / 2) / 0.8, 0, 1))


def _defect(img: np.ndarray, kind: str, rng: np.random.Generator):
    """Draw one defect in place. Returns the bounding box (x, y, w, h)."""
    mask = np.zeros_like(img)
    sign = rng.choice([-1, 1])
    if kind == "SCRATCH":
        length = rng.uniform(7, 16)
        angle = rng.uniform(0, np.pi)
        cx, cy = rng.uniform(8, SIZE - 8, 2)
        dx, dy = np.cos(angle) * length / 2, np.sin(angle) * length / 2
        pts = [(cx - dx, cy - dy), (cx + dx, cy + dy)]
        _draw_polyline(mask, pts, width=rng.uniform(0.8, 1.2))
        img += mask * sign * rng.uniform(12, 30)
        box = _clip_box(min(p[0] for p in pts) - 1, min(p[1] for p in pts) - 1, max(p[0] for p in pts) + 1, max(p[1] for p in pts) + 1)
    elif kind == "SPOT":
        r = rng.uniform(1.0, 2.8)
        cx, cy = rng.uniform(5, SIZE - 5, 2)
        mask = np.exp(-(((_XX - cx) ** 2 + (_YY - cy) ** 2) / (2 * (r / 1.4) ** 2)))
        img += mask * sign * rng.uniform(15, 45)
        box = _clip_box(cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1)
    elif kind == "CRACK":
        n_seg = int(rng.integers(2, 4))
        x, y = rng.uniform(6, SIZE - 6, 2)
        angle = rng.uniform(0, 2 * np.pi)
        pts = [(x, y)]
        for _ in range(n_seg):
            angle += rng.uniform(-0.9, 0.9)
            seg = rng.uniform(4, 8)
            x = float(np.clip(x + np.cos(angle) * seg, 2, SIZE - 3))
            y = float(np.clip(y + np.sin(angle) * seg, 2, SIZE - 3))
            pts.append((x, y))
        _draw_polyline(mask, pts, width=rng.uniform(0.9, 1.4))
        img -= mask * rng.uniform(25, 55)  # a crack is a dark line
        box = _clip_box(min(p[0] for p in pts) - 1, min(p[1] for p in pts) - 1, max(p[0] for p in pts) + 1, max(p[1] for p in pts) + 1)
    elif kind == "MISSING":
        w, h = (int(v) for v in rng.integers(4, 8, 2))
        x0, y0 = int(rng.integers(2, SIZE - w - 1)), int(rng.integers(2, SIZE - h - 1))
        patch = img[y0 : y0 + h, x0 : x0 + w]
        img[y0 : y0 + h, x0 : x0 + w] = patch.mean() + sign * rng.uniform(8, 25)  # flat, pattern-less patch
        box = (x0, y0, w, h)
    else:
        raise ValueError(f"unknown defect type: {kind}")
    return box


def _to_pixels(img: np.ndarray) -> list[int]:
    return np.clip(np.rint(img), 0, 255).astype("uint8").ravel().astype(int).tolist()


def generate(seed: int = SEED, splits: dict | None = None) -> pd.DataFrame:
    """Return one row per image (columns: COLUMNS). PIXELS is a list of 1,024 ints (row-major 32x32, 0-255).

    splits: override of SPLITS (for tests / quick experiments). Rows are shuffled within each split.
    """
    rng = np.random.default_rng(seed)
    rows = []
    counter = 0
    for split, spec in (splits or SPLITS).items():
        plan = [(k, c) for k, c in spec["defects"].items() for _ in range(c)]
        plan += [(LIGHTING, None)] * spec["lighting"]
        plan += [(None, None)] * (spec["n"] - len(plan))
        order = rng.permutation(len(plan))
        for idx in order:
            kind = plan[idx][0]
            counter += 1
            img = _background(rng)
            box = (None,) * 4
            if kind == LIGHTING:
                img = _lighting(img, rng)
            elif kind is not None:
                box = _defect(img, kind, rng)
            rows.append(
                {
                    "IMAGE_ID": f"IMG_{counter:05d}",
                    "SPLIT": split,
                    "PIXELS": _to_pixels(img),
                    "IS_DEFECT": kind in DEFECT_TYPES,
                    "DEFECT_TYPE": kind,
                    "BBOX_X": box[0],
                    "BBOX_Y": box[1],
                    "BBOX_W": box[2],
                    "BBOX_H": box[3],
                }
            )
    df = pd.DataFrame(rows, columns=COLUMNS)
    for c in ("BBOX_X", "BBOX_Y", "BBOX_W", "BBOX_H"):
        df[c] = df[c].astype("Int64")
    return df


def to_array(pixels) -> np.ndarray:
    """A PIXELS value (list / JSON string) -> float32 array of shape (32, 32) scaled to 0-1."""
    if isinstance(pixels, str):
        import json

        pixels = json.loads(pixels)
    return np.asarray(pixels, dtype="float32").reshape(SIZE, SIZE) / 255.0
