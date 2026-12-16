"""デモ Notebook のソース（demand_forecast.py）のパーサ。run_demo.py（CLI）と build_notebooks.py（Notebook 生成）が共用する。

ソースの書き方
- `# ==== STEP <ID>: <題名> ====` の行で Step を区切る。最初の STEP 行より前のセルは共通（step=None）。
- `# %%` で始まる行でセルを区切る。`# %%` の後ろには、タグと見出しを書ける。
    # %% [markdown]            説明（以降のコメント行を Markdown にする）
    # %% 見出し                 コードセル。直前が説明でなければ「### 見出し」の Markdown セルを前に付ける
    # %% [setup] 見出し         CLI では選んだ Step でなくても常に実行する軽い定義（import・関数）
    # %% [config] 見出し        実行設定。CLI では run_demo.py が値を上書きする
    # %% [nb] 見出し            Notebook のみで実行する
    # %% [cli] 見出し           CLI のみで実行する（Notebook には出さない）
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "demand_forecast.py"
TAGS = {"markdown", "setup", "config", "nb", "cli"}
STEP_RE = re.compile(r"^# ==== STEP (\S+): (.*?) ====\s*$")


@dataclass
class Cell:
    index: int
    step: str | None            # Step ID（共通は None）
    kind: str                   # "markdown" | "code"
    text: str                   # markdown: コメント記号を外した本文 / code: コード
    tags: set = field(default_factory=set)
    heading: str = ""
    line: int = 0               # 本文の最初の行のソース中の行番号（1 始まり）


def parse(path: Path = SOURCE) -> tuple[list[Cell], dict]:
    """(セルのリスト, {Step ID: 題名}) を返す。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    cells: list[Cell] = []
    titles: dict[str, str] = {}
    step: str | None = None
    cur: dict | None = None

    def flush():
        nonlocal cur
        if cur is None:
            return
        body = "\n".join(cur["body"]).strip("\n")
        if cur["kind"] == "markdown":
            text = "\n".join(re.sub(r"^# ?", "", ln) for ln in body.splitlines())
        else:
            text = body
        if text.strip():
            raw = "\n".join(cur["body"])
            lead = len(raw) - len(raw.lstrip("\n"))
            first = cur["line"] + 1 + raw[:lead].count("\n")   # 最初の行の行番号（1 始まり）
            cells.append(Cell(len(cells), cur["step"], cur["kind"], text, cur["tags"], cur["heading"], first))
        cur = None

    for no, ln in enumerate(lines, 1):
        m = STEP_RE.match(ln)
        if m:
            flush()
            step = m.group(1)
            titles[step] = m.group(2)
            continue
        if ln.startswith("# %%"):
            flush()
            head = ln[4:].strip()
            tags = set()
            while head.startswith("["):
                end = head.index("]")
                tags.add(head[1:end])
                head = head[end + 1:].strip()
            unknown = tags - TAGS
            if unknown:
                raise ValueError(f"{path.name}:{no}: 未知のタグ {unknown}")
            kind = "markdown" if "markdown" in tags else "code"
            cur = {"step": step, "kind": kind, "tags": tags, "heading": head, "body": [], "line": no}
            continue
        if cur is not None:
            cur["body"].append(ln)
    flush()
    return cells, titles


def step_ids(cells: list[Cell]) -> list[str]:
    seen: list[str] = []
    for c in cells:
        if c.step is not None and c.step not in seen:
            seen.append(c.step)
    return seen


def cli_cells(cells: list[Cell], selected: list[str]) -> list[Cell]:
    """CLI で実行するコードセル（ファイル順）。共通・[setup]・[config] は常に、それ以外は選んだ Step のものだけ。[nb] は除く。"""
    out = []
    for c in cells:
        if c.kind != "code" or "nb" in c.tags:
            continue
        always = c.step is None or "setup" in c.tags or "config" in c.tags
        if always or c.step in selected:
            out.append(c)
    return out


def notebook_cells(cells: list[Cell]):
    """Notebook にするセルを (kind, text) で返す。[cli] は除く。直前が説明でないコードに見出しを付ける。"""
    out = []
    prev_md = False
    for c in cells:
        if c.kind == "markdown":
            out.append(("markdown", c.text))
            prev_md = True
            continue
        if "cli" in c.tags:
            continue
        code = c.text
        if c.heading and prev_md:
            code = f"# {c.heading}\n{code}"
        elif c.heading:
            out.append(("markdown", f"### {c.heading}"))
        out.append(("code", code))
        prev_md = False
    return out
