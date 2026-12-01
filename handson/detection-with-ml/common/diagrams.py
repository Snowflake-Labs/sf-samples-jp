"""Box-and-arrow diagrams drawn with Plotly (pure Python; no Snowflake connection).

Usage:
    fig = flow(
        nodes=[{"id": "a", "label": "Input", "kind": "data", "desc": "Description shown on hover"}, ...],
        edges=[("a", "b"), ("b", "c", "label")],
        title="Title",
    )
    fig.show()

Each element of nodes is a dict. id and label are required; the rest are optional.
  kind: data / process / platform / model / human / result / fraud / normal / note / group
  desc: description shown on hover, sub: small supplementary text under the label
  x, y: coordinates (any unit). If not given for every node, nodes are laid out automatically from edges,
        left to right (direction="LR") or top to bottom ("TB")
  w, h: box width and height (default 1.7 x 0.8)
kind="group" is a background frame that groups other nodes (it is not an arrow target).
Each element of edges is (src, dst) / (src, dst, label) / dict (src, dst, label, dashed, color).
"""

import plotly.graph_objects as go

from . import i18n

KIND_COLORS = {
    "data": ("#E3F2FD", "#2E86AB"),
    "process": ("#F3F4F6", "#546E7A"),
    "platform": ("#E1F5FE", "#29B5E8"),
    "model": ("#EDE7F6", "#7A4FD1"),
    "human": ("#FFF3E0", "#F2A541"),
    "result": ("#E0F2F1", "#1B998B"),
    "fraud": ("#FDECEA", "#E4572E"),
    "normal": ("#E0F2F1", "#1B998B"),
    "note": ("#FFFDE7", "#B59F00"),
    "group": ("rgba(240,244,248,0.55)", "#B0BEC5"),
}
KIND_LABELS = {
    "data": "データ",
    "process": "処理",
    "platform": "Snowflake の機能",
    "model": "モデル",
    "human": "人の作業",
    "result": "結果",
    "fraud": "不正・異常",
    "normal": "正常",
    "note": "補足",
    "group": "",
}
KIND_LABELS_EN = {
    "data": "Data",
    "process": "Process",
    "platform": "Snowflake feature",
    "model": "Model",
    "human": "Human task",
    "result": "Result",
    "fraud": "Fraud / anomaly",
    "normal": "Normal",
    "note": "Note",
    "group": "",
}
_FONT = "Hiragino Sans, Noto Sans CJK JP, Noto Sans JP, Yu Gothic, Meiryo, sans-serif"
_PPU = 120  # pixels per unit


def _norm_nodes(nodes):
    out = []
    for n in nodes:
        n = dict(n)
        n.setdefault("kind", "process")
        n.setdefault("desc", "")
        n.setdefault("sub", "")
        if n["kind"] == "group":
            n.setdefault("w", 3.0)
            n.setdefault("h", 2.0)
        else:
            n.setdefault("w", 1.7)
            n.setdefault("h", 0.8)
        out.append(n)
    return out


def _norm_edges(edges):
    out = []
    for e in edges:
        if isinstance(e, dict):
            d = dict(e)
        else:
            d = {"src": e[0], "dst": e[1]}
            if len(e) > 2:
                d["label"] = e[2]
        d.setdefault("label", "")
        d.setdefault("dashed", False)
        d.setdefault("color", "#546E7A")
        out.append(d)
    return out


def _auto_layout(nodes, edges, direction):
    """Assign layers by longest path from edges and keep the given order within a layer. Only nodes without coordinates are placed."""
    todo = [n for n in nodes if "x" not in n or "y" not in n]
    ids = [n["id"] for n in todo if n["kind"] != "group"]
    preds = {i: [] for i in ids}
    for e in edges:
        if e["src"] in preds and e["dst"] in preds and e["src"] != e["dst"]:
            preds[e["dst"]].append(e["src"])
    depth = {}

    def d(i, stack=()):
        if i in depth:
            return depth[i]
        if i in stack:  # ignore cycles
            return 0
        depth[i] = 1 + max([d(p, (*stack, i)) for p in preds[i]], default=-1)
        return depth[i]

    for i in ids:
        d(i)
    layers = {}
    for i in ids:
        layers.setdefault(depth[i], []).append(i)
    pos = {}
    for k, members in layers.items():
        for j, i in enumerate(members):
            off = j - (len(members) - 1) / 2
            pos[i] = (
                (k * 2.4, -off * 1.3) if direction == "LR" else (off * 2.2, -k * 1.5)
            )
    for n in todo:
        if n["id"] in pos:
            n["x"], n["y"] = pos[n["id"]]


def _clip(cx, cy, w, h, tx, ty, margin=0.04):
    """The point where the line from the box center (cx, cy) toward (tx, ty) crosses the box border."""
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    sx = (w / 2 + margin) / abs(dx) if dx else float("inf")
    sy = (h / 2 + margin) / abs(dy) if dy else float("inf")
    s = min(sx, sy)
    return cx + dx * s, cy + dy * s


def _poly(n, cut=0.12):
    x0, x1 = n["x"] - n["w"] / 2, n["x"] + n["w"] / 2
    y0, y1 = n["y"] - n["h"] / 2, n["y"] + n["h"] / 2
    c = min(cut, n["w"] / 4, n["h"] / 4)
    xs = [x0 + c, x1 - c, x1, x1, x1 - c, x0 + c, x0, x0, x0 + c]
    ys = [y1, y1, y1 - c, y0 + c, y0, y0, y0 + c, y1 - c, y1]
    return xs, ys


def _text_px(text, font_size, bold=False):
    """Approximate display width in px. Full-width characters count as font_size, half-width as 0.6 times that."""
    w = 0.0
    for ch in text:
        w += font_size if ord(ch) > 0x2E80 else font_size * 0.6
    return w * (1.06 if bold else 1.0)


def _node_text_width(n, font_size):
    lines = [(t, True, font_size) for t in n["label"].split("\n")]
    lines += [(t, False, font_size - 2) for t in n["sub"].split("\n") if t]
    return max((_text_px(t, fs, b) for t, b, fs in lines), default=0.0)


def _label_pos(e, a, b):
    """Coordinates for placing an edge label. On nearly horizontal lines the label is moved above the line."""
    x0, y0 = _clip(a["x"], a["y"], a["w"], a["h"], b["x"], b["y"])
    x1, y1 = _clip(b["x"], b["y"], b["w"], b["h"], a["x"], a["y"], margin=0.06)
    lx, ly = (x0 + x1) / 2, (y0 + y1) / 2
    if abs(y1 - y0) < abs(x1 - x0) * 0.35:
        ly += 0.22
    return x0, y0, x1, y1, lx, ly


def layout_problems(
    nodes, edges, direction="LR", ppu=_PPU, font_size=12, min_gap_ratio=0.4
):
    """Return layout problems (box overlap, gaps too small, clipped text, label overlapping a box) as a list of strings."""
    nodes = _norm_nodes(nodes)
    edges = _norm_edges(edges)
    _auto_layout(nodes, edges, direction)
    by_id = {n["id"]: n for n in nodes}
    boxes = [n for n in nodes if n["kind"] != "group"]
    out = []

    def rect(n):
        return (
            n["x"] - n["w"] / 2,
            n["x"] + n["w"] / 2,
            n["y"] - n["h"] / 2,
            n["y"] + n["h"] / 2,
        )

    for i, a in enumerate(boxes):
        ax0, ax1, ay0, ay1 = rect(a)
        for b in boxes[i + 1 :]:
            bx0, bx1, by0, by1 = rect(b)
            x_ov = min(ax1, bx1) - max(ax0, bx0)
            y_ov = min(ay1, by1) - max(ay0, by0)
            if x_ov > 0 and y_ov > 0:
                out.append(f"overlap: {a['id']} / {b['id']}")
            elif y_ov > 0:  # boxes side by side in the same row: the gap is too narrow
                gap = -x_ov
                if gap < min_gap_ratio * min(a["w"], b["w"]):
                    out.append(f"gap: {a['id']} / {b['id']} = {gap:.2f}")
    for n in boxes:
        if _node_text_width(n, font_size) / ppu > n["w"] - 0.1:
            out.append(f"clipped text: {n['id']}")
    for e in edges:
        if not e["label"]:
            continue
        a, b = by_id[e["src"]], by_id[e["dst"]]
        *_, lx, ly = _label_pos(e, a, b)
        lw = max(_text_px(t, font_size - 1) for t in e["label"].split("\n")) / ppu
        lh = (font_size + 6) * len(e["label"].split("\n")) / ppu
        for n in boxes:
            x0, x1, y0, y1 = rect(n)
            if (
                min(lx + lw / 2, x1) - max(lx - lw / 2, x0) > 0
                and min(ly + lh / 2, y1) - max(ly - lh / 2, y0) > 0
            ):
                out.append(f"label overlaps box: '{e['label']}' / {n['id']}")
    return out


def flow(
    nodes,
    edges,
    title="",
    direction="LR",
    ppu=_PPU,
    font_size=12,
    legend=True,
    width=None,
    height=None,
    max_width=1000,
):
    """Return a box-and-arrow diagram as a Plotly Figure.

    A wide figure is shrunk to fit the notebook cell width, leaving blank space above and below,
    so when the width exceeds max_width the coordinate scale and the font size are reduced by the same ratio.
    """
    nodes = _norm_nodes(nodes)
    edges = _norm_edges(edges)
    _auto_layout(nodes, edges, direction)
    by_id = {n["id"]: n for n in nodes}
    missing = [e for e in edges if e["src"] not in by_id or e["dst"] not in by_id]
    if missing:
        raise ValueError(
            i18n.t(
                f"edges が存在しないノードを指しています: {missing}",
                f"edges point to nodes that do not exist: {missing}",
            )
        )

    overlaps = [
        p
        for p in layout_problems(nodes, edges, direction, ppu, font_size)
        if p.startswith("overlap")
    ]
    if overlaps:
        raise ValueError(i18n.t(f"箱が重なっています: {overlaps}", f"Boxes overlap: {overlaps}"))

    span = max(n["x"] + n["w"] / 2 for n in nodes) - min(n["x"] - n["w"] / 2 for n in nodes) + 0.6
    if width is None and max_width and span * ppu > max_width:
        factor = max_width / (span * ppu)
        ppu *= factor
        font_size = max(8, round(font_size * factor))

    fig = go.Figure()
    used_kinds = []
    ordered = [n for n in nodes if n["kind"] == "group"] + [
        n for n in nodes if n["kind"] != "group"
    ]
    for n in ordered:
        fill, line = KIND_COLORS.get(n["kind"], KIND_COLORS["process"])
        xs, ys = _poly(n)
        is_group = n["kind"] == "group"
        kind_label = (KIND_LABELS_EN if i18n.get_lang() == "en" else KIND_LABELS).get(n["kind"], n["kind"])
        hover = n["desc"].replace("\n", "<br>") if n["desc"] else ""
        show_legend = legend and not is_group and n["kind"] not in used_kinds
        if show_legend:
            used_kinds.append(n["kind"])
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="lines",
                fill="toself",
                fillcolor=fill,
                line={
                    "color": line,
                    "width": 1.5 if not is_group else 1,
                    "dash": "dot" if is_group else "solid",
                },
                name=kind_label,
                legendgroup=n["kind"],
                showlegend=show_legend,
                hoveron="fills",
                text=f"<b>{n['label'].replace(chr(10), ' ')}</b><br>{hover}"
                if not is_group
                else "",
                hoverinfo="text" if (hover and not is_group) else "skip",
            )
        )

    anns = []
    for n in nodes:
        label = n["label"].replace("\n", "<br>")
        sub = n["sub"].replace("\n", "<br>")
        if n["kind"] == "group":
            anns.append(
                {
                    "x": n["x"] - n["w"] / 2 + 0.1,
                    "y": n["y"] + n["h"] / 2 - 0.08,
                    "text": f"<b>{label}</b>",
                    "showarrow": False,
                    "xanchor": "left",
                    "yanchor": "top",
                    "font": {"size": font_size, "color": "#546E7A"},
                }
            )
            continue
        text = f"<b>{label}</b>" + (
            f"<br><span style='font-size:{font_size - 2}px'>{sub}</span>" if sub else ""
        )
        anns.append(
            {
                "x": n["x"],
                "y": n["y"],
                "text": text,
                "showarrow": False,
                "font": {"size": font_size, "color": "#263238"},
                "align": "center",
            }
        )
    dashed_lines = []
    for e in edges:
        a, b = by_id[e["src"]], by_id[e["dst"]]
        x0, y0, x1, y1, lx, ly = _label_pos(e, a, b)
        ax, ay = x0, y0
        if e["dashed"]:
            # An annotation arrow cannot be dashed: draw the shaft as a dashed shape and keep only a short arrowhead
            dashed_lines.append(
                {
                    "type": "line",
                    "xref": "x",
                    "yref": "y",
                    "x0": x0,
                    "y0": y0,
                    "x1": x1,
                    "y1": y1,
                    "line": {"color": e["color"], "width": 1.8, "dash": "dash"},
                }
            )
            ax, ay = x1 - (x1 - x0) * 0.12, y1 - (y1 - y0) * 0.12
        anns.append(
            {
                "x": x1,
                "y": y1,
                "ax": ax,
                "ay": ay,
                "xref": "x",
                "yref": "y",
                "axref": "x",
                "ayref": "y",
                "showarrow": True,
                "arrowhead": 3,
                "arrowsize": 1.2,
                "arrowwidth": 1.8,
                "arrowcolor": e["color"],
                "text": "",
            }
        )
        if e["label"]:
            anns.append(
                {
                    "x": lx,
                    "y": ly,
                    "text": e["label"].replace("\n", "<br>"),
                    "showarrow": False,
                    "font": {"size": font_size - 1, "color": e["color"]},
                    "bgcolor": "rgba(255,255,255,0.85)",
                    "borderpad": 2,
                }
            )

    xmin = min(n["x"] - n["w"] / 2 for n in nodes) - 0.3
    xmax = max(n["x"] + n["w"] / 2 for n in nodes) + 0.3
    ymin = min(n["y"] - n["h"] / 2 for n in nodes) - 0.3
    ymax = max(n["y"] + n["h"] / 2 for n in nodes) + 0.3
    fig.update_layout(
        template="plotly_white",
        font={"family": _FONT, "size": font_size},
        annotations=anns,
        shapes=dashed_lines,
        title={"text": title, "x": 0.01, "xanchor": "left"} if title else None,
        xaxis={"visible": False, "range": [xmin, xmax], "fixedrange": True},
        yaxis={
            "visible": False,
            "range": [ymin, ymax],
            "scaleanchor": "x",
            "fixedrange": True,
        },
        width=width or int((xmax - xmin) * ppu),
        height=height
        or int((ymax - ymin) * ppu) + (70 if title else 20) + (30 if legend else 0),
        margin={"l": 10, "r": 10, "t": 60 if title else 10, "b": 10},
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.01,
            "xanchor": "left",
            "x": 0,
        },
        hovermode="closest",
        plot_bgcolor="white",
    )
    return fig
