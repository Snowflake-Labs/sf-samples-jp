"""Diagram definitions for the notebooks (drawn with diagrams.flow(**spec(name))). Tests check them for overlaps.

SPECS holds the Japanese definitions and SPECS_EN the English ones (same keys, same geometry, translated text).
Use spec(name) to get the definition for the current language (i18n.get_lang()).
"""

import copy

from . import i18n


def _alias_panels():
    nodes, edges = [], []
    cols = [
        (
            "g1",
            "① 昇格前",
            0.0,
            [("PRODUCTION", "V1", "model"), ("CHALLENGER", "V2", "model")],
        ),
        ("g2", "② 昇格後（基準を満たしたとき）", 7.0, [("PRODUCTION", "V2", "model")]),
        (
            "g3",
            "③ ロールバック（問題が見つかったとき）",
            14.0,
            [("PRODUCTION", "V1", "model"), ("CHALLENGER", "V2", "model")],
        ),
    ]
    for gid, title, cx, pairs in cols:
        nodes.append(
            {
                "id": gid,
                "label": title,
                "kind": "group",
                "x": cx,
                "y": -0.1,
                "w": 5.4,
                "h": 2.5,
            }
        )
        for r, (alias, ver, kind) in enumerate(pairs):
            y = 0.35 - 1.1 * r
            nodes.append(
                {
                    "id": f"{gid}_a{r}",
                    "label": alias,
                    "kind": "note",
                    "x": cx - 1.35,
                    "y": y,
                    "w": 2.1,
                    "h": 0.7,
                }
            )
            nodes.append(
                {
                    "id": f"{gid}_v{r}",
                    "label": ver,
                    "kind": kind,
                    "x": cx + 1.45,
                    "y": y,
                    "w": 1.9,
                    "h": 0.7,
                }
            )
            edges.append((f"{gid}_a{r}", f"{gid}_v{r}"))
    nodes.append(
        {
            "id": "g2_old",
            "label": "V1",
            "sub": "エイリアスなし・残っている",
            "kind": "process",
            "x": 7.0 + 1.3,
            "y": -0.75,
            "w": 2.3,
            "h": 0.7,
            "desc": "版は消えない。エイリアスが外れただけで、いつでも付け直せる。",
        }
    )
    edges += [
        {"src": "g1", "dst": "g2", "label": "昇格", "color": "#1B998B"},
        {"src": "g2", "dst": "g3", "label": "ロールバック", "color": "#E4572E"},
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "legend": False,
        "ppu": 95,
        "title": "エイリアスの付け替え：PRODUCTION / CHALLENGER、昇格とロールバック（版は消えず、エイリアスだけが動く）",
    }


SPECS = {
    "anomaly_overview": {
        "nodes": [
            {
                "id": "raw",
                "label": "RAW.WH_DAILY_CREDITS",
                "sub": "Warehouse 別の日次クレジット",
                "kind": "data",
                "x": 0,
                "y": 0,
                "w": 2.8,
            },
            {
                "id": "z",
                "label": "Z スコア",
                "sub": "SQL",
                "kind": "platform",
                "x": 4.2,
                "y": 1.5,
                "w": 2.8,
                "desc": "学習期間の平均・標準偏差で標準化し、|Z| が閾値を超えた日を異常にする。",
            },
            {
                "id": "adm",
                "label": "ANOMALY_DETECTION",
                "sub": "学習期間 → 検知期間",
                "kind": "platform",
                "x": 4.2,
                "y": 0,
                "w": 2.8,
                "desc": "SNOWFLAKE.ML.ANOMALY_DETECTION。1 つのモデルで Warehouse ごとの系列を学習する。",
            },
            {
                "id": "ml",
                "label": "Isolation Forest / LOF",
                "sub": "IF: ノートブック内 / LOF: ML Job",
                "kind": "model",
                "x": 4.2,
                "y": -1.5,
                "w": 2.8,
                "desc": "Isolation Forest はノートブック内で実行する。snowflake.ml にない LOF は、独自のスクリプトを ML Jobs で実行する（RUN_MODE=LIGHT ではノートブック内）。",
            },
            {
                "id": "res",
                "label": "RESULTS.*",
                "sub": "手法ごとの検知結果",
                "kind": "data",
                "x": 8.4,
                "y": 0,
                "w": 2.2,
            },
            {
                "id": "ev",
                "label": "評価",
                "sub": "Precision / Recall\n（水準シフトを除く）",
                "kind": "result",
                "x": 11.6,
                "y": 0,
                "w": 2.2,
            },
        ],
        "edges": [
            ("raw", "z"),
            ("raw", "adm"),
            ("raw", "ml"),
            ("z", "res"),
            ("adm", "res"),
            ("ml", "res"),
            ("res", "ev"),
        ],
        "title": "Warehouse コストの異常検知：処理の流れ",
    },
    "fraud_pipeline": {
        "nodes": [
            {
                "id": "train",
                "label": "学習",
                "sub": "XGBoost\n（TRAIN の観測ラベル）",
                "kind": "model",
                "x": 0,
                "y": 0,
                "w": 2.4,
                "h": 0.9,
            },
            {
                "id": "reg",
                "label": "Model Registry",
                "sub": "FRAUD_XGB V1\nエイリアス PRODUCTION",
                "kind": "platform",
                "x": 4.2,
                "y": 0,
                "w": 2.4,
                "h": 0.9,
            },
            {
                "id": "run",
                "label": "mv.run()",
                "sub": "predict_proba で\nバッチ推論",
                "kind": "platform",
                "x": 8.4,
                "y": 0,
                "w": 2.4,
                "h": 0.9,
                "desc": "Snowflake の中で推論する。データは外に出ない。",
            },
            {
                "id": "out",
                "label": "RESULTS.FRAUD_SCORES",
                "sub": "TEST / PROD_1 / PROD_2_DRIFT",
                "kind": "data",
                "x": 12.9,
                "y": 0,
                "w": 3.0,
                "h": 0.9,
            },
        ],
        "edges": [
            ("train", "reg", "log_model"),
            ("reg", "run", "推論"),
            ("run", "out", "保存"),
        ],
        "title": "学習 → Registry に登録（V1）→ mv.run で推論 → RESULTS.FRAUD_SCORES",
        "ppu": 100,
    },
    "llm_flow": {
        "nodes": [
            {
                "id": "q",
                "label": "RAW.INQUIRIES",
                "sub": "問い合わせ文",
                "kind": "data",
                "x": 0,
                "y": 1.0,
                "w": 2.2,
            },
            {
                "id": "rule",
                "label": "キーワードのルール",
                "sub": "ILIKE ANY（ベースライン）",
                "kind": "process",
                "x": 4.4,
                "y": 2.4,
                "w": 2.8,
            },
            {
                "id": "flt",
                "label": "AI_FILTER",
                "sub": "違反かどうか（真偽）",
                "kind": "platform",
                "x": 4.4,
                "y": 1.0,
                "w": 2.8,
            },
            {
                "id": "cls",
                "label": "AI_CLASSIFY",
                "sub": "5 カテゴリに分類",
                "kind": "platform",
                "x": 4.4,
                "y": -0.4,
                "w": 2.8,
            },
            {
                "id": "ev",
                "label": "評価",
                "sub": "Precision / Recall / F1",
                "kind": "result",
                "x": 9.0,
                "y": 1.0,
                "w": 2.4,
            },
            {
                "id": "comp",
                "label": "AI_COMPLETE",
                "sub": "理由と根拠（違反候補にだけ）",
                "kind": "model",
                "x": 4.4,
                "y": -2.2,
                "w": 3.0,
                "desc": "全件ではなく AI_CLASSIFY が違反とした行だけに実行してコストを抑える。",
            },
            {
                "id": "human",
                "label": "人のレビュー",
                "sub": "理由を見て最終判断",
                "kind": "human",
                "x": 9.0,
                "y": -2.2,
                "w": 2.4,
            },
        ],
        "edges": [
            ("q", "rule"),
            ("q", "flt"),
            ("q", "cls"),
            ("rule", "ev"),
            ("flt", "ev"),
            ("cls", "ev"),
            ("cls", "comp", "違反の候補だけ"),
            ("comp", "human"),
        ],
        "title": "判定の流れ：問い合わせ文 → ルール／AI_FILTER／AI_CLASSIFY → 評価、違反候補だけ AI_COMPLETE で理由 → 人のレビュー",
        "ppu": 105,
    },
    "hitl_bands": {
        "nodes": [
            {
                "id": "score",
                "label": "V1 のスコア",
                "sub": "PROD_1 の取引",
                "kind": "model",
                "x": 0,
                "y": 0,
                "w": 1.9,
            },
            {
                "id": "high",
                "label": "HIGH",
                "sub": "スコア ≥ τ_h\n自動で保留（事後に人が確認）",
                "kind": "fraud",
                "x": 3.9,
                "y": 1.7,
                "w": 3.2,
                "h": 1.0,
                "desc": "τ_h は TEST 期間で Precision ≥ 0.9 を満たす最小のスコア。",
            },
            {
                "id": "mid",
                "label": "MID",
                "sub": "τ_l ≤ スコア < τ_h\n人がレビュー（必要に応じて2人で確認）",
                "kind": "human",
                "x": 3.9,
                "y": 0,
                "w": 3.2,
                "h": 1.0,
                "desc": "曖昧な取引だけを人が見る。PRIORITY（不確実さ＋金額）の高い順に並べる。",
            },
            {
                "id": "low",
                "label": "LOW",
                "sub": "スコア < τ_l\n自動で通す・1% を監査で抽出",
                "kind": "normal",
                "x": 3.9,
                "y": -1.7,
                "w": 3.2,
                "h": 1.0,
            },
            {
                "id": "q",
                "label": "REVIEW.QUEUE",
                "sub": "レビューキュー",
                "kind": "data",
                "x": 8.4,
                "y": 0.8,
                "w": 2.2,
            },
        ],
        "edges": [
            ("score", "high", "高"),
            ("score", "mid", "中"),
            ("score", "low", "低"),
            ("high", "q", "事後確認"),
            ("mid", "q", "全件"),
            {"src": "low", "dst": "q", "label": "1% 抽出", "dashed": True},
        ],
        "title": "スコアの三分割（HIGH / MID / LOW）と、それぞれの処理",
        "ppu": 110,
    },
    "hitl_review": {
        "nodes": [
            {
                "id": "q",
                "label": "REVIEW.QUEUE",
                "sub": "HIGH の事後確認 + MID",
                "kind": "data",
                "x": 0,
                "y": 0,
                "w": 2.4,
            },
            {
                "id": "r1",
                "label": "1 人目",
                "sub": "判定",
                "kind": "human",
                "x": 3.8,
                "y": 0,
                "w": 1.4,
            },
            {
                "id": "r2",
                "label": "2 人目",
                "sub": "FRAUD 判定・難しいものを確認",
                "kind": "human",
                "x": 7.6,
                "y": 0,
                "w": 2.8,
            },
            {
                "id": "boss",
                "label": "上長",
                "sub": "判定が分かれたとき",
                "kind": "human",
                "x": 11.8,
                "y": 0,
                "w": 2.0,
            },
            {
                "id": "lab",
                "label": "REVIEW.LABELS",
                "sub": "確定したラベル",
                "kind": "data",
                "x": 7.6,
                "y": -2.2,
                "w": 2.4,
            },
            {
                "id": "job",
                "label": "再学習（ML Job）",
                "sub": "jobs/retrain.py",
                "kind": "platform",
                "x": 11.8,
                "y": -2.2,
                "w": 2.4,
            },
            {
                "id": "v2",
                "label": "V2（CHALLENGER）",
                "sub": "次の版",
                "kind": "model",
                "x": 15.6,
                "y": -2.2,
                "w": 2.4,
            },
        ],
        "edges": [
            ("q", "r1"),
            ("r1", "r2", "確認が必要"),
            ("r2", "boss", "判定が分かれたら"),
            ("r2", "lab", "一致したら確定"),
            ("boss", "lab", "最終判断"),
            ("lab", "job", "ラベルとして使う"),
            ("job", "v2"),
        ],
        "title": "レビューの流れ（1 人目 → 2 人目 → 判定が分かれたら上長）と、ラベル → 再学習",
        "ppu": 100,
    },
    "alias_swap": _alias_panels(),
}


# English text overlay: {spec name: {"title", "nodes": {node id: {field: text}}, "edges": {(src, dst): label}}}.
# Geometry (x, y, w, h, ppu) is shared with SPECS.
_EN = {
    "anomaly_overview": {
        "title": "Warehouse cost anomaly detection: processing flow",
        "nodes": {
            "raw": {"sub": "Daily credits per warehouse"},
            "z": {
                "label": "Z-score",
                "desc": "Standardize with the mean and standard deviation of the training period; "
                "days where |Z| exceeds the threshold are anomalies.",
            },
            "adm": {
                "sub": "Training period -> detection period",
                "desc": "SNOWFLAKE.ML.ANOMALY_DETECTION. One model learns the series of every warehouse.",
            },
            "ml": {
                "sub": "IF: in notebook / LOF: ML Job",
                "desc": "Isolation Forest runs inside the notebook. LOF, which snowflake.ml does not provide, "
                "runs as a custom script in ML Jobs (inside the notebook when RUN_MODE=LIGHT).",
            },
            "res": {"sub": "Detections per method"},
            "ev": {"label": "Evaluation", "sub": "Precision / Recall\n(excluding level shifts)"},
        },
    },
    "fraud_pipeline": {
        "title": "Train -> register in Registry (V1) -> infer with mv.run -> RESULTS.FRAUD_SCORES",
        "nodes": {
            "train": {"label": "Training", "sub": "XGBoost\n(observed labels of TRAIN)"},
            "reg": {"sub": "FRAUD_XGB V1\nalias PRODUCTION"},
            "run": {
                "sub": "Batch inference\nwith predict_proba",
                "desc": "Inference runs inside Snowflake. The data never leaves it.",
            },
        },
        "edges": {("reg", "run"): "Infer", ("run", "out"): "Save"},
    },
    "llm_flow": {
        "title": "Judgement flow: inquiry text -> rules / AI_FILTER / AI_CLASSIFY -> evaluation; "
        "reasons via AI_COMPLETE for violation candidates only -> human review",
        "nodes": {
            "q": {"label": "RAW.INQUIRIES_EN", "sub": "Inquiry text"},
            "rule": {"label": "Keyword rules", "sub": "ILIKE ANY (baseline)"},
            "flt": {"sub": "Violation or not (boolean)"},
            "cls": {"sub": "Classify into 5 categories"},
            "ev": {"label": "Evaluation"},
            "comp": {
                "sub": "Reason and evidence (candidates only)",
                "desc": "Run only on the rows AI_CLASSIFY flagged as violations, not on all rows, to keep cost down.",
            },
            "human": {"label": "Human review", "sub": "Final call based on the reason"},
        },
        "edges": {("cls", "comp"): "Violation candidates only"},
    },
    "hitl_bands": {
        "title": "Three score bands (HIGH / MID / LOW) and how each is handled",
        "nodes": {
            "score": {"label": "V1 score", "sub": "PROD_1 transactions"},
            "high": {
                "sub": "score >= tau_h\nHeld automatically (humans check afterwards)",
                "desc": "tau_h is the lowest score that satisfies Precision >= 0.9 on the TEST period.",
            },
            "mid": {
                "sub": "tau_l <= score < tau_h\nHuman review (second check if needed)",
                "desc": "Humans look only at ambiguous transactions, ordered by PRIORITY (uncertainty + amount).",
            },
            "low": {"sub": "score < tau_l\nPassed automatically, 1% sampled for audit"},
            "q": {"sub": "Review queue"},
        },
        "edges": {
            ("score", "high"): "High",
            ("score", "mid"): "Mid",
            ("score", "low"): "Low",
            ("high", "q"): "Post-check",
            ("mid", "q"): "All",
            ("low", "q"): "1% sample",
        },
    },
    "hitl_review": {
        "title": "Review flow (1st reviewer -> 2nd reviewer -> manager if judgements differ) and labels -> retraining",
        "nodes": {
            "q": {"sub": "HIGH post-checks + MID"},
            "r1": {"label": "1st reviewer", "sub": "Judges"},
            "r2": {"label": "2nd reviewer", "sub": "Checks FRAUD and hard cases"},
            "boss": {"label": "Manager", "sub": "When judgements differ"},
            "lab": {"sub": "Confirmed labels"},
            "job": {"label": "Retraining (ML Job)"},
            "v2": {"label": "V2 (CHALLENGER)", "sub": "Next version"},
        },
        "edges": {
            ("r1", "r2"): "Needs a check",
            ("r2", "boss"): "If judgements differ",
            ("r2", "lab"): "Confirmed if they agree",
            ("boss", "lab"): "Final call",
            ("lab", "job"): "Use as labels",
        },
    },
    "alias_swap": {
        "title": "Alias swaps: PRODUCTION / CHALLENGER, promotion and rollback "
        "(versions are never deleted; only aliases move)",
        "nodes": {
            "g1": {"label": "1. Before promotion"},
            "g2": {"label": "2. After promotion (criteria met)"},
            "g3": {"label": "3. Rollback (a problem was found)"},
            "g2_old": {
                "sub": "No alias, still present",
                "desc": "The version is not deleted. Only the alias was removed, and it can be re-attached at any time.",
            },
        },
        "edges": {("g1", "g2"): "Promote", ("g2", "g3"): "Roll back"},
    },
}


def _translate(base: dict, overlay: dict) -> dict:
    out = copy.deepcopy(base)
    if "title" in overlay:
        out["title"] = overlay["title"]
    for node in out["nodes"]:
        node.update(overlay.get("nodes", {}).get(node["id"], {}))
    edges = []
    for e in out["edges"]:
        key = (e["src"], e["dst"]) if isinstance(e, dict) else tuple(e[:2])
        label = overlay.get("edges", {}).get(key)
        if label is not None:
            e = {**e, "label": label} if isinstance(e, dict) else (*e[:2], label)
        edges.append(e)
    out["edges"] = edges
    return out


SPECS_EN = {name: _translate(SPECS[name], _EN.get(name, {})) for name in SPECS}


def spec(name: str, lang: str | None = None) -> dict:
    """Return the diagram definition `name` for lang (default: the current i18n language)."""
    lang = lang or i18n.get_lang()
    if lang not in i18n.LANGS:
        raise ValueError(f'lang must be "ja" or "en" (got {lang!r})')
    return (SPECS_EN if lang == "en" else SPECS)[name]
