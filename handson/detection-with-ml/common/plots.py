"""Common evaluation charts (Plotly). All return values are plotly.graph_objects.Figure; show them with fig.show() in a notebook."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import i18n
from .metrics import pr_auc, pr_curve

# Color convention: fraud / anomaly = red, normal = green, others = blue / purple
C_FRAUD = "#E4572E"
C_NORMAL = "#1B998B"
C_BLUE = "#2E86AB"
C_PURPLE = "#7A4FD1"
C_GRAY = "#90A4AE"
PALETTE = [C_BLUE, C_FRAUD, C_NORMAL, C_PURPLE, C_GRAY, "#F2A541"]
_FONT = "Hiragino Sans, Noto Sans CJK JP, Noto Sans JP, Yu Gothic, Meiryo, sans-serif"


def setup_japanese_font() -> None:
    """Kept for compatibility with the old matplotlib version. Plotly draws with browser fonts, so this does nothing."""


def style(
    fig: go.Figure,
    title: str | None = None,
    width: int | None = None,
    height: int | None = None,
):
    """Apply the common style (plotly_white, CJK-capable fonts, legend position)."""
    fig.update_layout(
        template="plotly_white",
        font={"family": _FONT, "size": 13},
        colorway=PALETTE,
        margin={"l": 60, "r": 30, "t": 70, "b": 55},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1,
        },
        hovermode="closest",
    )
    if title is not None:
        fig.update_layout(title={"text": title, "x": 0.01, "xanchor": "left"})
    if _is_multi_panel(fig):
        # in multi-panel figures (make_subplots) the panel headings sit at the top, so put the legend below
        fig.update_layout(
            legend={"yanchor": "top", "y": -0.18, "xanchor": "left", "x": 0},
            margin={"b": 95},
        )
    if width or height:
        fig.update_layout(width=width, height=height)
    return fig


def _is_multi_panel(fig: go.Figure) -> bool:
    grid = getattr(fig, "_grid_ref", None)
    return bool(grid) and sum(len(row) for row in grid) > 1


def _thin(n: int, limit: int = 400):
    """Thin out curves with many points to what hover needs (keeps the notebook small). The first and last points are kept."""
    if n <= limit:
        return np.arange(n), False
    return np.unique(np.linspace(0, n - 1, limit).astype(int)), True


def _sub(fig, row, col):
    return {} if row is None else {"row": row, "col": col}


def plot_pr_curve(df, label, score, fig=None, name=None, row=None, col=None, title=None, base_name=None):
    """PR curve. Hover shows threshold, Precision, and Recall. The baseline is a horizontal line at the positive rate.

    base_name: optional (ja, en) pair naming the positive rate in the baseline label (default: fraud rate)."""
    title = title or i18n.t("PR 曲線", "PR curve")
    fig = fig or style(go.Figure(), title, 520, 420)
    p, r, t = pr_curve(df, label, score)
    thr = np.r_[np.nan, t]  # the leading (1, 0) has no threshold
    idx, thinned = _thin(len(r))
    p, r, thr = p[idx], r[idx], thr[idx]
    fig.add_trace(
        go.Scatter(
            x=r,
            y=p,
            mode="lines",
            line={
                "color": C_BLUE,
                "width": 2.5,
                "shape": "linear" if thinned else "vh",  # Average Precision uses the Precision at the right end of each step
            },
            name=f"{name or score} (PR-AUC={pr_auc(df, label, score):.3f})",
            customdata=thr,
            hovertemplate=i18n.t(
                "Recall=%{x:.3f}<br>Precision=%{y:.3f}<br>閾値=%{customdata:.4g}<extra></extra>",
                "Recall=%{x:.3f}<br>Precision=%{y:.3f}<br>Threshold=%{customdata:.4g}<extra></extra>",
            ),
        ),
        **_sub(fig, row, col),
    )
    base = float(df[label].astype(bool).mean())
    base_ja, base_en = base_name or ("不正率", "fraud rate")
    fig.add_trace(
        go.Scatter(
            x=[0, 1],
            y=[base, base],
            mode="lines",
            line={"color": C_GRAY, "dash": "dash", "width": 1},
            name=i18n.t(f"ベースライン（{base_ja} {base:.2%}）", f"Baseline ({base_en} {base:.2%})"),
            hovertemplate=i18n.t(f"{base_ja}=%{{y:.4f}}<extra></extra>", f"{base_en.capitalize()}=%{{y:.4f}}<extra></extra>"),
        ),
        **_sub(fig, row, col),
    )
    fig.update_xaxes(title_text=i18n.t("Recall（再現率）", "Recall"), range=[0, 1], **_sub(fig, row, col))
    fig.update_yaxes(title_text=i18n.t("Precision（適合率）", "Precision"), range=[0, 1.02], **_sub(fig, row, col))
    return fig


def plot_roc_curve(df, label, score, fig=None, row=None, col=None, title=None):
    from .metrics import roc_auc, roc_curve

    title = title or i18n.t("ROC 曲線", "ROC curve")
    fig = fig or style(go.Figure(), title, 520, 420)
    fpr, tpr = roc_curve(df, label, score)
    idx, _ = _thin(len(fpr))
    fpr, tpr = fpr[idx], tpr[idx]
    fig.add_trace(
        go.Scatter(
            x=fpr,
            y=tpr,
            mode="lines",
            line={"color": C_PURPLE, "width": 2.5},
            name=f"ROC-AUC={roc_auc(df, label, score):.3f}",
            hovertemplate="FPR=%{x:.3f}<br>TPR=%{y:.3f}<extra></extra>",
        ),
        **_sub(fig, row, col),
    )
    fig.add_trace(
        go.Scatter(
            x=[0, 1],
            y=[0, 1],
            mode="lines",
            line={"color": C_GRAY, "dash": "dash", "width": 1},
            name=i18n.t("ランダム", "Random"),
            hoverinfo="skip",
        ),
        **_sub(fig, row, col),
    )
    fig.update_xaxes(
        title_text=i18n.t("FPR（偽陽性率）", "FPR (false positive rate)"), range=[0, 1], **_sub(fig, row, col)
    )
    fig.update_yaxes(title_text=i18n.t("TPR（= Recall）", "TPR (= Recall)"), range=[0, 1.02], **_sub(fig, row, col))
    return fig


def plot_threshold_curves(tbl, best=None, title=None):
    """Precision / Recall / F1 against threshold (left axis) and cost (right axis, in 10k JPY). A vertical line marks best."""
    title = title or i18n.t("閾値と指標", "Threshold and metrics")
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    style(fig, title, 760, 440)
    cd = np.c_[tbl.TP, tbl.FP, tbl.FN, tbl.alerts, tbl.cost / 1e4]
    for col, nm, color, dash in [
        ("precision", "Precision", C_BLUE, "solid"),
        ("recall", "Recall", C_NORMAL, "solid"),
        ("f1", "F1", C_PURPLE, "dot"),
    ]:
        fig.add_trace(
            go.Scatter(
                x=tbl.threshold,
                y=tbl[col],
                mode="lines+markers",
                name=nm,
                line={"color": color, "dash": dash},
                marker={"size": 4},
                customdata=cd,
                hovertemplate=(
                    i18n.t("閾値=%{x}<br>", "Threshold=%{x}<br>")
                    + nm
                    + "=%{y:.3f}<br>TP=%{customdata[0]} / FP=%{customdata[1]} / FN=%{customdata[2]}"
                    + i18n.t(
                        "<br>アラート=%{customdata[3]} 件<br>コスト=%{customdata[4]:,.0f} 万円<extra></extra>",
                        "<br>Alerts=%{customdata[3]}<br>Cost=%{customdata[4]:,.0f} (10k JPY)<extra></extra>",
                    )
                ),
            ),
            secondary_y=False,
        )
    fig.add_trace(
        go.Scatter(
            x=tbl.threshold,
            y=tbl.cost / 1e4,
            mode="lines+markers",
            name=i18n.t("コスト（万円）", "Cost (10k JPY)"),
            line={"color": C_FRAUD, "width": 2},
            marker={"size": 4},
            opacity=0.8,
            hovertemplate=i18n.t(
                "閾値=%{x}<br>コスト=%{y:,.0f} 万円<extra></extra>",
                "Threshold=%{x}<br>Cost=%{y:,.0f} (10k JPY)<extra></extra>",
            ),
        ),
        secondary_y=True,
    )
    if best is not None:
        fig.add_vline(
            x=best,
            line={"color": "black", "dash": "dash", "width": 1},
            annotation_text=i18n.t(f"コスト最小 {best}", f"Minimum cost {best}"),
            annotation_position="top",
        )
    fig.update_xaxes(
        title_text=i18n.t(
            "閾値（スコアがこれ以上なら不正と判定）", "Threshold (scores at or above it are judged fraud)"
        )
    )
    fig.update_yaxes(title_text="Precision / Recall / F1", range=[0, 1.02], secondary_y=False)
    fig.update_yaxes(title_text=i18n.t("コスト（万円）", "Cost (10k JPY)"), secondary_y=True, showgrid=False)
    return fig


def _cm_arrays(c: dict, labels):
    z = [[c["TN"], c["FP"]], [c["FN"], c["TP"]]]
    names = [["TN", "FP"], ["FN", "TP"]]
    pred, actual = i18n.t("予測", "Predicted"), i18n.t("実際", "Actual")
    x = [f"{pred}: {labels[0]}", f"{pred}: {labels[1]}"]
    y = [f"{actual}: {labels[0]}", f"{actual}: {labels[1]}"]
    return z, names, x, y


def _default_labels():
    return (i18n.t("正常", "Normal"), i18n.t("不正", "Fraud"))


def _cm_trace(c: dict, labels=None):
    labels = labels or _default_labels()
    z, names, x, y = _cm_arrays(c, labels)
    text = [[f"{names[i][j]}<br>{z[i][j]:,}" for j in range(2)] for i in range(2)]
    return go.Heatmap(
        z=z,
        x=x,
        y=y,
        text=text,
        texttemplate="%{text}",
        textfont={"size": 15},
        colorscale=[[0, "#F4F9FC"], [1, "#7FB6D6"]],
        showscale=False,
        customdata=[[names[i][j] for j in range(2)] for i in range(2)],
        hovertemplate=i18n.t(
            "%{y} / %{x}<br>%{customdata}: %{z:,} 件<extra></extra>",
            "%{y} / %{x}<br>%{customdata}: %{z:,}<extra></extra>",
        ),
        xgap=3,
        ygap=3,
    )


def plot_confusion_matrix(c: dict, title=None, fig=None, row=None, col=None, labels=None):
    """Confusion matrix heatmap (TN/FP/FN/TP counts). Pass fig and row/col to add it as a subplot."""
    title = title or i18n.t("混同行列", "Confusion matrix")
    fig = fig or style(go.Figure(), title, 460, 400)
    fig.add_trace(_cm_trace(c, labels), **_sub(fig, row, col))
    fig.update_yaxes(autorange="reversed", **_sub(fig, row, col))
    return fig


def plot_confusion_grid(items, labels=None, title=None, width=None, height=380):
    """Place [(confusion matrix dict, subtitle), ...] side by side."""
    n = len(items)
    fig = make_subplots(
        rows=1, cols=n, subplot_titles=[t for _, t in items], horizontal_spacing=0.06
    )
    for i, (c, _) in enumerate(items, start=1):
        plot_confusion_matrix(c, fig=fig, row=1, col=i, labels=labels)
    style(fig, title, width or 380 * n, height)
    fig.update_layout(margin={"l": 60, "r": 20, "t": 90 if title else 60, "b": 40})
    return fig


def plot_threshold_slider(tbl, title=None, default=None):
    """Move the threshold with a Plotly slider (frames) and watch the confusion matrix and cost. ipywidgets is not needed."""
    ths = list(tbl.threshold)
    default = default if default in ths else ths[len(ths) // 2]
    fig = make_subplots(
        rows=1,
        cols=2,
        column_widths=[0.45, 0.55],
        horizontal_spacing=0.12,
        subplot_titles=(
            i18n.t("混同行列", "Confusion matrix"),
            i18n.t("閾値とコスト（万円）", "Threshold and cost (10k JPY)"),
        ),
    )

    def cm_of(row):
        return {k: int(row[k]) for k in ["TP", "FP", "FN", "TN"]}

    def head(row):
        return i18n.t(
            f"閾値 {row.threshold}：Precision={row.precision:.2f}  Recall={row.recall:.2f}  "
            f"アラート {int(row.alerts)} 件  コスト {row.cost / 1e4:,.0f} 万円",
            f"Threshold {row.threshold}: Precision={row.precision:.2f}  Recall={row.recall:.2f}  "
            f"Alerts {int(row.alerts)}  Cost {row.cost / 1e4:,.0f} (10k JPY)",
        )

    rows = {r.threshold: r for r in tbl.itertuples(index=False)}
    r0 = rows[default]
    fig.add_trace(_cm_trace(cm_of(r0._asdict())), row=1, col=1)
    fig.add_trace(
        go.Scatter(
            x=tbl.threshold,
            y=tbl.cost / 1e4,
            mode="lines",
            line={"color": C_FRAUD},
            name=i18n.t("コスト（万円）", "Cost (10k JPY)"),
            hovertemplate=i18n.t(
                "閾値=%{x}<br>コスト=%{y:,.0f} 万円<extra></extra>",
                "Threshold=%{x}<br>Cost=%{y:,.0f} (10k JPY)<extra></extra>",
            ),
        ),
        row=1,
        col=2,
    )
    fig.add_trace(
        go.Scatter(
            x=[default],
            y=[r0.cost / 1e4],
            mode="markers",
            marker={"size": 14, "color": "black"},
            name=i18n.t("選択中", "Selected"),
            hoverinfo="skip",
        ),
        row=1,
        col=2,
    )
    frames = []
    for th in ths:
        r = rows[th]
        frames.append(
            go.Frame(
                name=str(th),
                traces=[0, 2],
                data=[
                    _cm_trace(cm_of(r._asdict())),
                    go.Scatter(
                        x=[th],
                        y=[r.cost / 1e4],
                        mode="markers",
                        marker={"size": 14, "color": "black"},
                    ),
                ],
                layout={"title": {"text": head(r)}},
            )
        )
    fig.frames = frames
    style(fig, head(r0), 980, 460)  # title is accepted for compatibility but unused
    fig.update_yaxes(autorange="reversed", row=1, col=1)
    fig.update_xaxes(title_text=i18n.t("閾値", "Threshold"), row=1, col=2)
    fig.update_yaxes(title_text=i18n.t("コスト（万円）", "Cost (10k JPY)"), row=1, col=2)
    fig.update_layout(
        margin={"l": 60, "r": 30, "t": 90, "b": 90},
        sliders=[
            {
                "active": ths.index(default),
                "currentvalue": {"prefix": i18n.t("閾値 = ", "Threshold = ")},
                "pad": {"t": 30},
                "steps": [
                    {
                        "label": str(th),
                        "method": "animate",
                        "args": [
                            [str(th)],
                            {
                                "mode": "immediate",
                                "frame": {"duration": 0, "redraw": True},
                                "transition": {"duration": 0},
                            },
                        ],
                    }
                    for th in ths
                ],
            }
        ],
    )
    return fig


def grouped_bar(
    data,
    title=None,
    ylabel=None,
    colors=None,
    ylim=None,
    stacked=False,
    horizontal=False,
    width=720,
    height=420,
    text_fmt=None,
    xlabel=None,
):
    """Build a bar chart from a pandas DataFrame / Series (index = category, columns = series)."""
    if isinstance(data, pd.Series):
        data = data.to_frame(data.name or i18n.t("値", "Value"))
    fig = go.Figure()
    for i, c in enumerate(data.columns):
        color = (
            (colors.get(c) if isinstance(colors, dict) else colors[i % len(colors)])
            if colors
            else None
        )
        x, y = (
            (data[c].values, data.index.astype(str))
            if horizontal
            else (data.index.astype(str), data[c].values)
        )
        fig.add_trace(
            go.Bar(
                x=x,
                y=y,
                name=str(c),
                marker_color=color or PALETTE[i % len(PALETTE)],
                orientation="h" if horizontal else "v",
                text=data[c].values if text_fmt else None,
                texttemplate=text_fmt,
                textposition="auto",
                hovertemplate=("%{y}" if horizontal else "%{x}")
                + f"<br>{c}="
                + ("%{x:,.4g}" if horizontal else "%{y:,.4g}")
                + "<extra></extra>",
            )
        )
    style(fig, title, width, height)
    fig.update_layout(
        barmode="stack" if stacked else "group", showlegend=data.shape[1] > 1
    )
    val_axis = fig.update_xaxes if horizontal else fig.update_yaxes
    cat_axis = fig.update_yaxes if horizontal else fig.update_xaxes
    if ylabel:
        val_axis(title_text=ylabel)
    if xlabel:
        cat_axis(title_text=xlabel)
    if ylim:
        val_axis(range=list(ylim))
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


# ---------------------------------------------------------------------------------------------------------------------
# Module 04a: inspection images (32x32 grayscale), reconstructions and error maps
# ---------------------------------------------------------------------------------------------------------------------
C_BOX = "#F2A541"  # defect bounding box overlay
IMAGE_SIZE = 32


def image_type_labels() -> dict:
    """Display names of DEFECT_TYPE values (None / 'NORMAL' = a normal image) in the current display language."""
    return {
        "NORMAL": i18n.t("正常", "Normal"),
        "SCRATCH": i18n.t("不良: 傷（SCRATCH）", "Defect: scratch (SCRATCH)"),
        "SPOT": i18n.t("不良: 点（SPOT）", "Defect: spot (SPOT)"),
        "CRACK": i18n.t("不良: ひび（CRACK）", "Defect: crack (CRACK)"),
        "MISSING": i18n.t("不良: 欠け（MISSING）", "Defect: missing part (MISSING)"),
        "LIGHTING": i18n.t("正常: 照明の変化（LIGHTING）", "Normal: lighting change (LIGHTING)"),
    }


def image_type_label(defect_type) -> str:
    """Display name of one DEFECT_TYPE (None / NaN = normal)."""
    key = "NORMAL" if defect_type is None or (isinstance(defect_type, float) and np.isnan(defect_type)) else str(defect_type)
    return image_type_labels().get(key, key)


def outcome_labels() -> dict:
    """Display names of the confusion-matrix outcomes of an image."""
    return {
        "TP": i18n.t("検知できた不良（TP）", "Detected defect (TP)"),
        "FN": i18n.t("見逃した不良（FN）", "Missed defect (FN)"),
        "FP": i18n.t("誤検知（FP）", "False alarm (FP)"),
        "TN": i18n.t("正しく正常（TN）", "Correctly normal (TN)"),
    }


def _to_grid(values) -> np.ndarray:
    return np.asarray(values, dtype="float64").reshape(IMAGE_SIZE, IMAGE_SIZE)


def _add_image(fig, grid, row, col, *, colorscale, zmin, zmax, box=None, hover=""):
    fig.add_trace(
        go.Heatmap(
            z=grid,
            colorscale=colorscale,
            zmin=zmin,
            zmax=zmax,
            showscale=False,
            hovertemplate="x=%{x}, y=%{y}<br>" + hover + "=%{z:.4g}<extra></extra>",
        ),
        row=row,
        col=col,
    )
    if box is not None:
        bx, by, bw, bh = (float(v) for v in box)
        fig.add_shape(
            type="rect",
            x0=bx - 0.5,
            y0=by - 0.5,
            x1=bx + bw - 0.5,
            y1=by + bh - 0.5,
            line={"color": C_BOX, "width": 2},
            row=row,
            col=col,
        )


def _finish_image_axes(fig):
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=False, constrain="domain")
    fig.update_yaxes(showticklabels=False, showgrid=False, zeroline=False, autorange="reversed")


def plot_image_gallery(items, ncols=6, cell=150, title=None):
    """Grid of grayscale images. items: list of dicts with PIXELS (1,024 values), LABEL, and optionally BBOX (x, y, w, h)."""
    items = list(items)
    nrows = -(-len(items) // ncols)
    fig = make_subplots(
        rows=nrows,
        cols=ncols,
        subplot_titles=[str(it["LABEL"]) for it in items],
        horizontal_spacing=0.01,
        vertical_spacing=0.12 if nrows > 1 else 0.05,
    )
    for k, it in enumerate(items):
        _add_image(
            fig,
            _to_grid(it["PIXELS"]),
            k // ncols + 1,
            k % ncols + 1,
            colorscale="gray",
            zmin=0,
            zmax=255,
            box=it.get("BBOX"),
            hover=i18n.t("画素値", "pixel"),
        )
    _finish_image_axes(fig)
    fig.update_annotations(font_size=11)
    style(fig, title, cell * ncols + 40, cell * nrows + 110)
    fig.update_layout(margin={"l": 20, "r": 20, "t": 80, "b": 20})
    return fig


def plot_recon_triptych(samples, outcomes=("TP", "FN"), cell=230, title=None):
    """Input / reconstruction / error map side by side, one row per sample. The defect box (if any) is drawn in orange.

    samples: rows of RESULTS.AE_IMAGE_RECON_SAMPLES with INPUT, RECON, ERROR_MAP as lists (or JSON strings) and the
    columns SAMPLE_ORDER, OUTCOME, SAMPLE_TYPE, IMAGE_ID, DEFECT_TYPE, TOPK_ERROR, BBOX_*. The error maps of all rows
    share one color scale, so the brightness can be compared between rows (and between the two figures if the same zmax is used).
    """
    import json

    d = samples[samples.OUTCOME.isin(list(outcomes))].sort_values("SAMPLE_ORDER")
    if d.empty:
        raise ValueError(i18n.t(f"{list(outcomes)} に該当するサンプルがありません", f"No samples for {list(outcomes)}"))

    def arr(v):
        return json.loads(v) if isinstance(v, str) else v

    maps = [_to_grid(arr(v)) for v in d.ERROR_MAP]
    zmax = float(max(m.max() for m in maps))
    fig = make_subplots(
        rows=len(d),
        cols=3,
        horizontal_spacing=0.02,
        vertical_spacing=0.16 if len(d) > 2 else 0.12,
        subplot_titles=[
            t
            for r in d.itertuples()
            for t in (
                f"{outcome_labels()[r.OUTCOME]}<br>{r.IMAGE_ID}・{image_type_label(r.DEFECT_TYPE)}",
                i18n.t("再構成", "Reconstruction"),
                i18n.t(f"誤差マップ（top-k {r.TOPK_ERROR:.4f}）", f"Error map (top-k {r.TOPK_ERROR:.4f})"),
            )
        ],
    )
    for i, r in enumerate(d.itertuples(), start=1):
        box = None
        if bool(r.IS_DEFECT) and pd.notna(r.BBOX_X):
            box = (r.BBOX_X, r.BBOX_Y, r.BBOX_W, r.BBOX_H)
        _add_image(fig, _to_grid(arr(r.INPUT)), i, 1, colorscale="gray", zmin=0, zmax=255, box=box, hover=i18n.t("画素値", "pixel"))
        _add_image(fig, _to_grid(arr(r.RECON)), i, 2, colorscale="gray", zmin=0, zmax=255, box=box, hover=i18n.t("画素値", "pixel"))
        _add_image(fig, maps[i - 1], i, 3, colorscale="Inferno", zmin=0, zmax=zmax, box=box, hover=i18n.t("二乗誤差", "squared error"))
    _finish_image_axes(fig)
    fig.update_annotations(font_size=11)
    style(fig, title, cell * 3 + 60, cell * len(d) + 130)
    fig.update_layout(margin={"l": 20, "r": 20, "t": 90, "b": 20})
    return fig


def plot_score_distribution(df, score, threshold, group="GROUP", title=None, width=760, height=430):
    """Overlaid histograms (log10 of the score) per group with the threshold as a vertical line.

    df: rows with the score column and a group column holding image_type_labels() keys (NORMAL / LIGHTING / defect types).
    """
    colors = {
        "NORMAL": C_NORMAL,
        "LIGHTING": C_PURPLE,
        "SCRATCH": C_FRAUD,
        "SPOT": "#F2A541",
        "CRACK": "#B5179E",
        "MISSING": C_BLUE,
    }
    fig = go.Figure()
    logs = np.log10(df[score].astype("float64").clip(lower=1e-9))
    bins = {"start": float(logs.min()) - 0.05, "end": float(logs.max()) + 0.05, "size": (float(logs.max()) - float(logs.min()) + 0.1) / 50}
    for key in ["NORMAL", "LIGHTING", "SCRATCH", "SPOT", "CRACK", "MISSING"]:
        part = logs[df[group] == key]
        if part.empty:
            continue
        fig.add_trace(
            go.Histogram(
                x=part,
                xbins=bins,
                histnorm="probability",
                name=image_type_labels()[key],
                marker_color=colors[key],
                opacity=0.6,
                hovertemplate="log10=%{x:.2f}<br>" + i18n.t("割合", "share") + "=%{y:.3f}<extra>" + key + "</extra>",
            )
        )
    fig.add_vline(
        x=float(np.log10(threshold)),
        line_dash="dash",
        line_color="black",
        annotation_text=i18n.t("閾値", "threshold"),
        annotation_position="top right",
    )
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(title_text=f"log10({score})")
    fig.update_yaxes(title_text=i18n.t("画像の割合（グループ内）", "Share of images (within group)"))
    return style(fig, title, width, height)
