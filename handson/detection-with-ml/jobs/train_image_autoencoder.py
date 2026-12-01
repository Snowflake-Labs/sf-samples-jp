"""Anomaly detection on inspection images with a convolutional AutoEncoder, for ML Jobs (module 04a).

Train only on the TRAIN images (no labels are used; about 1% of them are defective, as in a real line), score every image,
and write per-image reconstruction errors to RESULTS.AE_IMAGE_SCORES:
- RECON_ERROR: mean of the squared pixel errors over the interior (MSE; 28x28 = 784 pixels with the default border, so a small defect is diluted)
- TOPK_ERROR : mean of the k largest squared pixel errors (default k = 16; the main score)
Both scores, the error map and the position check ignore the outer `--border` pixels (default 2); the training loss still uses
every pixel. Edge and corner pixels are the farthest from the mean brightness (the background is a linear ramp) and the encoder
convolutions (padding=1) see only part of their neighbourhood there, so the largest error of a NORMAL image sits in the border
(about 90% of normal TEST images with border = 0), which would hide real defects and inflate the threshold. The synthetic
generator keeps almost every defect in the interior, so the cost of ignoring the border (a defect there is invisible) does not
show up in the evaluation; check the share of defects in the border before using this on real data.
The threshold is the 99th percentile of TOPK_ERROR over the normal VAL images.
Up to 2 TEST images each of TP / FN / FP / TN (chosen by a fixed rule) are written to RESULTS.AE_IMAGE_RECON_SAMPLES with
the input, the reconstruction and the error map. The trained model is registered in the Model Registry (MODELS.INSPECTION_AE).
Example: python train_image_autoencoder.py --epochs 30

This script is self-contained (it imports nothing from the repository at module level; only the local-run fallback of get_session()
imports common.session when it is run from a checkout), so it can be submitted as a single file.
Re-running with an existing --model-version needs --replace-existing: only that version is replaced. The Registry cannot delete
the only version of a model, so when it is the only one the whole model (this script's own INSPECTION_AE) is recreated.
"""

import argparse
import contextlib
import io
import json
import logging
import re
import time

import numpy as np
import pandas as pd
import torch
from torch import nn

SEED = 42
DB = "DETECTION_ML_STUDY"
SIZE = 32
N_PIXELS = SIZE * SIZE
SCORE_TABLE = f"{DB}.RESULTS.AE_IMAGE_SCORES"
SAMPLE_TABLE = f"{DB}.RESULTS.AE_IMAGE_RECON_SAMPLES"
BORDER = 2  # pixels ignored at every edge of the image when scoring
SAMPLE_PER_OUTCOME = ("HIGH", "MEDIAN")
OUTCOMES = ("TP", "FN", "FP", "TN")
SAMPLE_COLUMNS = [
    "IMAGE_ID", "SAMPLE_ORDER", "SAMPLE_TYPE", "OUTCOME", "DEFECT_TYPE", "IS_DEFECT", "IS_ANOMALY",
    "RECON_ERROR", "TOPK_ERROR", "BBOX_X", "BBOX_Y", "BBOX_W", "BBOX_H", "INPUT", "RECON", "ERROR_MAP", "MODEL_VERSION",
]
SCORE_TABLE_DDL = (
    "CREATE TABLE IF NOT EXISTS {table} ("
    "IMAGE_ID VARCHAR, SPLIT VARCHAR, RECON_ERROR FLOAT, TOPK_ERROR FLOAT, IS_ANOMALY BOOLEAN, BBOX_HIT BOOLEAN, "
    "IS_DEFECT BOOLEAN, DEFECT_TYPE VARCHAR, MODEL_VERSION VARCHAR, SCORED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP())"
)
SAMPLE_TABLE_DDL = (
    "CREATE TABLE IF NOT EXISTS {table} ("
    "IMAGE_ID VARCHAR, SAMPLE_ORDER NUMBER, SAMPLE_TYPE VARCHAR, OUTCOME VARCHAR, DEFECT_TYPE VARCHAR, "
    "IS_DEFECT BOOLEAN, IS_ANOMALY BOOLEAN, RECON_ERROR FLOAT, TOPK_ERROR FLOAT, "
    "BBOX_X NUMBER, BBOX_Y NUMBER, BBOX_W NUMBER, BBOX_H NUMBER, "
    "INPUT ARRAY, RECON ARRAY, ERROR_MAP ARRAY, MODEL_VERSION VARCHAR)"
)


class ConvAE(nn.Module):
    """Small convolutional AutoEncoder: 32x32 -> 4x4x16 -> latent vector -> 32x32 (the bottleneck forces it to learn 'normal')."""

    def __init__(self, latent: int = 16):
        super().__init__()
        self.enc = nn.Sequential(
            nn.Conv2d(1, 8, 3, 2, 1), nn.ReLU(),
            nn.Conv2d(8, 16, 3, 2, 1), nn.ReLU(),
            nn.Conv2d(16, 16, 3, 2, 1), nn.ReLU(),
            nn.Flatten(), nn.Linear(16 * 4 * 4, latent),
        )
        self.dec = nn.Sequential(
            nn.Linear(latent, 16 * 4 * 4), nn.ReLU(), nn.Unflatten(1, (16, 4, 4)),
            nn.ConvTranspose2d(16, 16, 4, 2, 1), nn.ReLU(),
            nn.ConvTranspose2d(16, 8, 4, 2, 1), nn.ReLU(),
            nn.ConvTranspose2d(8, 1, 4, 2, 1),
        )

    def forward(self, x):
        return self.dec(self.enc(x))


class ImageScorer(nn.Module):
    """The module registered in the Registry. Input: (N, 1024) pixels scaled to 0-1. Output: (N, 2) = [MSE, TOPK error].

    Both scores ignore the outer `border` pixels (same as the scores written by the job)."""

    def __init__(self, ae: ConvAE, k: int, border: int = BORDER):
        super().__init__()
        self.ae = ae
        self.k = k
        self.register_buffer("mask", torch.from_numpy(interior_mask(border).astype("float32")).reshape(1, N_PIXELS))
        self.n_inner = float(self.mask.sum())

    def forward(self, x):
        img = x.reshape(-1, 1, SIZE, SIZE)
        err = ((img - self.ae(img)) ** 2).flatten(1) * self.mask
        return torch.stack([err.sum(dim=1) / self.n_inner, err.topk(self.k, dim=1).values.mean(dim=1)], dim=1)


def interior_mask(border: int = BORDER) -> np.ndarray:
    """Boolean (1024,) mask: True for pixels at least `border` pixels away from every edge."""
    m = np.zeros((SIZE, SIZE), dtype=bool)
    m[border : SIZE - border, border : SIZE - border] = True
    return m.ravel()


def mask_error(err: np.ndarray, border: int = BORDER) -> np.ndarray:
    """Zero the squared error of the border pixels (the error map that is scored, stored and drawn)."""
    return err * interior_mask(border).astype(err.dtype)


def mse_of(err_masked: np.ndarray, border: int = BORDER) -> np.ndarray:
    """MSE over the interior pixels of an already masked error array (n, 1024)."""
    return err_masked.sum(axis=1) / float(interior_mask(border).sum())


def parse_pixels(values) -> np.ndarray:
    """PIXELS column (JSON strings or lists) -> float32 array (n, 1024) scaled to 0-1."""
    rows = [json.loads(v) if isinstance(v, str) else v for v in values]
    return np.asarray(rows, dtype="float32") / 255.0


def reconstruct(ae: ConvAE, x: np.ndarray, batch: int = 500):
    """Return (reconstruction, squared error map), both (n, 1024) float32."""
    outs = []
    with torch.no_grad():
        for i in range(0, len(x), batch):
            b = torch.from_numpy(x[i : i + batch]).reshape(-1, 1, SIZE, SIZE)
            outs.append(ae(b).flatten(1).numpy())
    rec = np.concatenate(outs)
    return rec, (x - rec) ** 2


def topk_mean(err: np.ndarray, k: int) -> np.ndarray:
    """Mean of the k largest values per row."""
    return np.sort(err, axis=1)[:, -k:].mean(axis=1)


def bbox_hit(err_map: np.ndarray, box, margin: int = 1) -> bool:
    """True if the pixel with the largest error lies inside the defect box (expanded by `margin` pixels)."""
    y, x = divmod(int(np.argmax(err_map)), SIZE)
    bx, by, bw, bh = (int(v) for v in box)
    return bx - margin <= x <= bx + bw - 1 + margin and by - margin <= y <= by + bh - 1 + margin


def outcome_of(is_defect, is_anomaly) -> str:
    """TP / FN / FP / TN. A LIGHTING image (normal) that is flagged is a FP."""
    return {(True, True): "TP", (True, False): "FN", (False, True): "FP", (False, False): "TN"}[(bool(is_defect), bool(is_anomaly))]


def select_recon_samples(scores: pd.DataFrame) -> pd.DataFrame:
    """Pick up to 2 images per outcome (deterministic). scores: IMAGE_ID, TOPK_ERROR, IS_DEFECT, IS_ANOMALY (TEST rows).

    Within each outcome the rows are sorted by (TOPK_ERROR, IMAGE_ID) ascending. HIGH = the largest error (ties: smallest
    IMAGE_ID); MEDIAN = the row at position (n-1)//2. If they are the same image (n = 1, or n = 2 where HIGH is also the
    median position), only HIGH is kept. An outcome with no rows is skipped (the notebook says so).
    Returns IMAGE_ID, OUTCOME, SAMPLE_TYPE (e.g. TP_HIGH), SAMPLE_ORDER (TP, FN, FP, TN order, 1-based).
    """
    d = scores[["IMAGE_ID", "TOPK_ERROR", "IS_DEFECT", "IS_ANOMALY"]].copy()
    d["OUTCOME"] = [outcome_of(a, b) for a, b in zip(d.IS_DEFECT, d.IS_ANOMALY)]
    picks = []
    for outcome in OUTCOMES:
        g = d[d.OUTCOME == outcome].sort_values(["TOPK_ERROR", "IMAGE_ID"], kind="mergesort")
        if g.empty:
            continue
        high = g.sort_values(["TOPK_ERROR", "IMAGE_ID"], ascending=[False, True], kind="mergesort").iloc[0].IMAGE_ID
        median = g.iloc[(len(g) - 1) // 2].IMAGE_ID
        for kind, image_id in zip(SAMPLE_PER_OUTCOME, (high, median)):
            if kind == "MEDIAN" and image_id == high:
                continue
            picks.append({"IMAGE_ID": image_id, "OUTCOME": outcome, "SAMPLE_TYPE": f"{outcome}_{kind}"})
    out = pd.DataFrame(picks, columns=["IMAGE_ID", "OUTCOME", "SAMPLE_TYPE"])
    out["SAMPLE_ORDER"] = range(1, len(out) + 1)
    return out


def build_recon_samples(ae: ConvAE, k: int, meta: pd.DataFrame, x: np.ndarray, model_version: str, border: int = BORDER) -> pd.DataFrame:
    """Rows for RESULTS.AE_IMAGE_RECON_SAMPLES. meta: TEST rows (IMAGE_ID, scores, labels, BBOX_*); x: their pixels (n, 1024).

    The sample rows are rebuilt from the model and checked against the scores (mean / top-k of the error map), so a
    mismatch stops the job before RESULTS.AE_IMAGE_SCORES is written.
    """
    picks = select_recon_samples(meta)
    pos = {iid: i for i, iid in enumerate(meta.IMAGE_ID)}
    idx = [pos[i] for i in picks.IMAGE_ID]
    rec, err = reconstruct(ae, x[idx])
    err = mask_error(err, border)
    rows = []
    for j, p in enumerate(picks.itertuples(index=False)):
        m = meta.iloc[idx[j]]
        mse, top = float(mse_of(err[j : j + 1], border)[0]), float(np.sort(err[j])[-k:].mean())
        assert abs(mse - m.RECON_ERROR) <= 1e-5 + 1e-3 * abs(m.RECON_ERROR), f"MSE mismatch for {p.IMAGE_ID}: {mse} vs {m.RECON_ERROR}"
        assert abs(top - m.TOPK_ERROR) <= 1e-5 + 1e-3 * abs(m.TOPK_ERROR), f"TOPK mismatch for {p.IMAGE_ID}: {top} vs {m.TOPK_ERROR}"
        has_box = bool(m.IS_DEFECT)
        rows.append(
            {
                "IMAGE_ID": p.IMAGE_ID,
                "SAMPLE_ORDER": int(p.SAMPLE_ORDER),
                "SAMPLE_TYPE": p.SAMPLE_TYPE,
                "OUTCOME": p.OUTCOME,
                "DEFECT_TYPE": None if pd.isna(m.DEFECT_TYPE) else str(m.DEFECT_TYPE),
                "IS_DEFECT": bool(m.IS_DEFECT),
                "IS_ANOMALY": bool(m.IS_ANOMALY),
                "RECON_ERROR": float(m.RECON_ERROR),
                "TOPK_ERROR": float(m.TOPK_ERROR),
                "BBOX_X": int(m.BBOX_X) if has_box else None,
                "BBOX_Y": int(m.BBOX_Y) if has_box else None,
                "BBOX_W": int(m.BBOX_W) if has_box else None,
                "BBOX_H": int(m.BBOX_H) if has_box else None,
                "INPUT": [round(float(v) * 255.0, 1) for v in x[idx[j]]],
                "RECON": [round(float(v) * 255.0, 1) for v in rec[j]],
                "ERROR_MAP": [round(float(v), 8) for v in err[j]],
                "MODEL_VERSION": model_version,
            }
        )
    return pd.DataFrame(rows, columns=SAMPLE_COLUMNS)


def get_session():
    from snowflake.snowpark import Session

    try:  # Inside an ML Job / Workspace, use the active session
        from snowflake.snowpark.context import get_active_session

        return get_active_session()
    except Exception:  # noqa: BLE001, S110  No active session (local run): fall through to the next option
        pass
    try:  # Local run from the repository: key-pair authentication (the keychain is not used)
        import os
        import sys

        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root (jobs/ -> ..)
        from common.session import local_connection_config
    except ImportError:  # submitted without the repository (flat file / directory): use the container's login options
        from snowflake.ml.utils.connection_params import SnowflakeLoginOptions

        return Session.builder.configs(SnowflakeLoginOptions()).create()
    return Session.builder.configs(local_connection_config()).create()


TABLE_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*(\.[A-Za-z_][A-Za-z0-9_$]*){0,2}")


def check_table_name(name: str) -> str:
    """Table names are interpolated into SQL text: accept only (DB.)(SCHEMA.)TABLE identifiers."""
    if not TABLE_NAME_RE.fullmatch(name):
        raise ValueError(f"invalid table name: {name!r}")
    return name


def model_versions(session, model_name: str) -> list[str]:
    """Upper-case version names of the model ([] if the model does not exist yet)."""
    try:
        rows = session.sql(f"SHOW VERSIONS IN MODEL {DB}.MODELS.{model_name}").collect()
    except Exception:  # noqa: BLE001  the model does not exist yet
        return []
    return [r.as_dict()["name"].upper() for r in rows]


def write_samples(session, samples: pd.DataFrame, table: str) -> None:
    """Insert the sample rows one by one (arrays are passed as JSON text and parsed to ARRAY in SQL)."""
    def py(v):  # pandas turns missing box values into NaN / numpy scalars; bind plain Python values (None for missing)
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return None
        return v.item() if isinstance(v, np.generic) else v

    for r in samples.itertuples(index=False):
        session.sql(
            f"INSERT INTO {table} SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
            "PARSE_JSON(?), PARSE_JSON(?), PARSE_JSON(?), ?",
            params=[
                py(v)
                for v in (
                    r.IMAGE_ID, r.SAMPLE_ORDER, r.SAMPLE_TYPE, r.OUTCOME, r.DEFECT_TYPE, r.IS_DEFECT, r.IS_ANOMALY,
                    r.RECON_ERROR, r.TOPK_ERROR, r.BBOX_X, r.BBOX_Y, r.BBOX_W, r.BBOX_H,
                    json.dumps(r.INPUT), json.dumps(r.RECON), json.dumps(r.ERROR_MAP), r.MODEL_VERSION,
                )
            ],
        ).collect()


def main(argv=None, session=None):
    """Passing argv / session lets the notebook process run the same logic in-process (RUN_MODE=LIGHT)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--images-table", default=f"{DB}.RAW.INSPECTION_IMAGES")
    ap.add_argument("--out-table", default=SCORE_TABLE)
    ap.add_argument("--samples-table", default=SAMPLE_TABLE)
    ap.add_argument("--model-name", default="INSPECTION_AE")
    ap.add_argument("--model-version", default="V1")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--latent", type=int, default=16)
    ap.add_argument("--topk", type=int, default=16)
    ap.add_argument("--threshold-quantile", type=float, default=0.99)
    ap.add_argument("--border", type=int, default=BORDER, help="pixels ignored at every image edge when scoring (0 = whole image)")
    ap.add_argument("--train-limit", type=int, default=0, help="use only the first N TRAIN images (0 = all)")
    ap.add_argument("--replace-existing", action="store_true", help="replace the model version if it already exists (only that version)")
    a = ap.parse_args(argv)
    for name in (a.model_name, a.model_version):  # these are interpolated into SQL text
        if not re.fullmatch(r"[A-Za-z0-9_]+", name):
            raise ValueError(f"model name / version must match [A-Za-z0-9_]+ (got {name!r})")
    for table in (a.images_table, a.out_table, a.samples_table):  # these are interpolated into SQL text
        check_table_name(table)
    if len(a.out_table.split(".")) != 3 or len(a.samples_table.split(".")) != 3:
        raise ValueError("--out-table / --samples-table must be fully qualified (DB.SCHEMA.TABLE)")
    if not 0 <= a.border <= 8:
        raise ValueError(f"--border must be between 0 and 8 (got {a.border})")

    torch.manual_seed(SEED)
    np.random.seed(SEED)
    t0 = time.time()
    print(f"torch {torch.__version__}, threads={torch.get_num_threads()}", flush=True)

    session = session or get_session()
    session.sql("USE WAREHOUSE DETECTION_ML_WH").collect()
    existing = model_versions(session, a.model_name)
    if a.model_version.upper() in existing and not a.replace_existing:
        raise SystemExit(
            f"{a.model_name} {a.model_version} already exists. Pass --replace-existing to replace that version "
            "(other versions are kept), or use another --model-version"
        )
    df = session.sql(
        "SELECT IMAGE_ID, SPLIT, PIXELS, IS_DEFECT, DEFECT_TYPE, BBOX_X, BBOX_Y, BBOX_W, BBOX_H "
        f"FROM {a.images_table} ORDER BY IMAGE_ID"
    ).to_pandas()
    x_all = parse_pixels(df.PIXELS)
    df = df.drop(columns=["PIXELS"])
    df["IS_DEFECT"] = df.IS_DEFECT.astype(bool)
    print(f"loaded {len(df):,} images in {time.time() - t0:.1f}s", flush=True)

    # Train on the TRAIN images as they are: labels are not used (the contamination, about 1% defects, stays in)
    train_mask = (df.SPLIT == "TRAIN").to_numpy()
    x_train = x_all[train_mask]
    if a.train_limit:
        x_train = x_train[: a.train_limit]
    contam = int(df.loc[train_mask, "IS_DEFECT"].to_numpy()[: len(x_train)].sum())  # evaluation info only
    print(f"train: {len(x_train):,} images (defects mixed in, unknown to the model: {contam})", flush=True)

    ae = ConvAE(a.latent)
    opt = torch.optim.Adam(ae.parameters(), lr=2e-3)
    z = torch.from_numpy(x_train).reshape(-1, 1, SIZE, SIZE)
    n = len(z)
    for ep in range(a.epochs):
        perm = torch.randperm(n)
        total = 0.0
        for i in range(0, n, a.batch_size):
            b = z[perm[i : i + a.batch_size]]
            loss = nn.functional.mse_loss(ae(b), b)
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(b)
        if (ep + 1) % 5 == 0 or ep == 0 or ep + 1 == a.epochs:
            print(f"epoch {ep + 1}/{a.epochs} loss={total / n:.6f} ({time.time() - t0:.0f}s)", flush=True)
    ae.eval()

    rec, err = reconstruct(ae, x_all)
    err = mask_error(err, a.border)  # the border pixels do not count (see the module docstring)
    df["RECON_ERROR"] = mse_of(err, a.border).astype("float64")
    df["TOPK_ERROR"] = topk_mean(err, a.topk).astype("float64")
    val_normal = (df.SPLIT == "VAL") & ~df.IS_DEFECT
    thr = float(np.quantile(df.loc[val_normal, "TOPK_ERROR"], a.threshold_quantile))
    thr_mse = float(np.quantile(df.loc[val_normal, "RECON_ERROR"], a.threshold_quantile))
    print(
        f"threshold (q={a.threshold_quantile} of TOPK_ERROR over {int(val_normal.sum())} normal VAL images) = {thr:.6f}"
        f" (MSE equivalent = {thr_mse:.6f}, k={a.topk}, border={a.border}px ignored)",
        flush=True,
    )
    df["IS_ANOMALY"] = df.TOPK_ERROR >= thr
    hits = []
    for i, r in enumerate(df.itertuples(index=False)):
        hits.append(bbox_hit(err[i], (r.BBOX_X, r.BBOX_Y, r.BBOX_W, r.BBOX_H)) if r.IS_DEFECT else None)
    df["BBOX_HIT"] = pd.Series(hits, dtype="object")
    df["MODEL_VERSION"] = a.model_version

    # Build and validate the sample rows first, so a failure here does not leave AE_IMAGE_SCORES written without samples
    test_mask = (df.SPLIT == "TEST").to_numpy()
    samples = build_recon_samples(ae, a.topk, df[test_mask].reset_index(drop=True), x_all[test_mask], a.model_version, a.border)
    print("samples: " + ", ".join(samples.SAMPLE_TYPE) + f" ({len(samples)} images)", flush=True)
    missing = [o for o in OUTCOMES if o not in set(samples.OUTCOME)]
    if missing:
        print(f"no TEST image falls into {missing}; those samples are skipped", flush=True)

    out = df[
        ["IMAGE_ID", "SPLIT", "RECON_ERROR", "TOPK_ERROR", "IS_ANOMALY", "BBOX_HIT", "IS_DEFECT", "DEFECT_TYPE", "MODEL_VERSION"]
    ].copy()
    session.sql(SCORE_TABLE_DDL.format(table=a.out_table)).collect()
    session.sql(f"DELETE FROM {a.out_table} WHERE MODEL_VERSION = '{a.model_version}'").collect()
    db, schema, table = a.out_table.split(".")
    session.write_pandas(out, table, database=db, schema=schema, auto_create_table=False, overwrite=False)
    print(f"wrote {len(out):,} rows to {a.out_table} ({time.time() - t0:.0f}s)", flush=True)

    session.sql(SAMPLE_TABLE_DDL.format(table=a.samples_table)).collect()
    session.sql(f"DELETE FROM {a.samples_table} WHERE MODEL_VERSION = '{a.model_version}'").collect()
    write_samples(session, samples, a.samples_table)
    print(f"wrote {len(samples):,} rows to {a.samples_table} ({time.time() - t0:.0f}s)", flush=True)

    try:
        from snowflake.ml.registry import Registry

        reg = Registry(session, database_name=DB, schema_name="MODELS")
        scorer = ImageScorer(ae, a.topk, a.border).eval()
        sample = torch.from_numpy(x_all[:100])
        if a.model_version.upper() in model_versions(session, a.model_name):  # --replace-existing was checked above
            others = [v for v in model_versions(session, a.model_name) if v != a.model_version.upper()]
            if others:  # replace only this version
                model = reg.get_model(a.model_name)
                if model.default.version_name.upper() == a.model_version.upper():
                    model.default = others[0]
                model.delete_version(a.model_version)
            else:  # the Registry cannot delete the only version of a model: recreate this script's own model
                reg.delete_model(a.model_name)
        # log_model prints the inferred signature (1,024 input columns) and progress bars; keep them out of the job log,
        # because get_logs() returns only the last ~1,000 lines and they would push the training lines out
        logging.disable(logging.CRITICAL)  # the container's logging handlers write to the original stderr, which redirect_stderr does not catch
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            mv = reg.log_model(
                scorer,
                model_name=a.model_name,
                version_name=a.model_version,
                sample_input_data=sample,
                comment=f"Conv AutoEncoder image scorer: outputs [MSE, TOP{a.topk} error] over the interior (border {a.border}px ignored), threshold(TOPK)={thr:.6f}",
                metrics={"threshold_topk": thr, "threshold_mse": thr_mse, "k": a.topk, "border": a.border, "epochs": a.epochs, "train_images": len(x_train)},
            )
        logging.disable(logging.NOTSET)
        print(f"registered {a.model_name} {mv.version_name}", flush=True)
    except Exception as e:  # noqa: BLE001
        logging.disable(logging.NOTSET)
        print(f"REGISTRY_FAILED: {type(e).__name__}: {str(e)[:500]}", flush=True)
        import os

        torch.save({"state": ae.state_dict(), "threshold": thr, "k": a.topk}, "/tmp/inspection_ae.pt")
        session.file.put(
            "/tmp/inspection_ae.pt",
            f"@{DB}.MODELS.JOB_STAGE/inspection_ae/{a.model_version}/",
            auto_compress=False,
            overwrite=True,
        )
        print("saved artifact to JOB_STAGE/inspection_ae/", os.path.getsize("/tmp/inspection_ae.pt"), flush=True)
    print(f"done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
