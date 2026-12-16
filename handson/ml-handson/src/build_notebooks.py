"""demand_forecast.py（`# %%` セル形式）から Notebook（demand_forecast.ipynb、1 本）を生成する。

- 説明（`# %% [markdown]`）は Markdown セル、コードは Code セルにする。`[cli]` のセルは含めない
- common.py をコピーする（Workspaces では Notebook と同じフォルダに置く）

使い方: python src/build_notebooks.py
出力先: notebooks/
"""
import shutil
from pathlib import Path

import nbformat

import notebook_cells

SRC = Path(__file__).resolve().parent
OUT = SRC.parent / "notebooks"
NAME = "demand_forecast.ipynb"


def build() -> nbformat.NotebookNode:
    cells, _ = notebook_cells.parse()
    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    for kind, text in notebook_cells.notebook_cells(cells):
        nb.cells.append(nbformat.v4.new_markdown_cell(text) if kind == "markdown" else nbformat.v4.new_code_cell(text))
    nbformat.validate(nb)
    return nb


def main():
    OUT.mkdir(exist_ok=True)
    nb = build()
    out = OUT / NAME
    nbformat.write(nb, out)
    print(f"wrote {out.relative_to(SRC.parent.parent)} ({len(nb.cells)} cells)")
    shutil.copy(SRC / "common.py", OUT / "common.py")
    print(f"copied common.py -> {OUT.relative_to(SRC.parent.parent)}")


if __name__ == "__main__":
    main()
