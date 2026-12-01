> [!IMPORTANT]
> 
> **Disclaimer / 免責事項**
> 
> This application is not part of the Snowflake Service and is governed by the terms in LICENSE, unless expressly agreed to in writing. You use this application at your own risk, and Snowflake has no obligation to support your use of this application.
> 
> （参考訳）本アプリケーションは Snowflake Service の一部ではなく、書面による明示的な合意がない限り LICENSE の条件に従います。本アプリケーションの利用はご自身の責任で行うものとし、Snowflake は本アプリケーションの利用に関していかなるサポート義務も負いません。
> **※ この日本語訳は参考であり、必ず上記英文を確認してください。**
> 
> [Read more](../../../LEGAL.md)

# Notebooks / ノートブック

作成者 / Author: [@sfc-gh-yshibui](https://github.com/sfc-gh-yshibui)

## 日本語

まず Snowsight での手順書（[ja/README.md](ja/README.md)）から始めてください。

日本語で進める場合は `ja/` を開きます。セットアップは親ディレクトリの[日本語 README](../README.md)を参照してください。

| モジュール | タイトル | Notebook |
|---|---|---|
| 00 | データ準備 | [00_setup_data.ipynb](ja/00_setup_data.ipynb) |
| 01 | 教師なし異常検知 | [01_anomaly_detection.ipynb](ja/01_anomaly_detection.ipynb) |
| 02 | 教師あり不正検知 | [02_fraud_detection.ipynb](ja/02_fraud_detection.ipynb) |
| 03 | 評価指標と閾値 | [03_metrics_and_threshold.ipynb](ja/03_metrics_and_threshold.ipynb) |
| 04a | 画像 AutoEncoder による外観異常検知 | [04a_autoencoder.ipynb](ja/04a_autoencoder.ipynb) |
| 04b | LLM 違反判定 | [04b_llm_compliance.ipynb](ja/04b_llm_compliance.ipynb) |
| 05 | Human-in-the-Loop | [05_human_in_the_loop.ipynb](ja/05_human_in_the_loop.ipynb) |
| 06 | MLOps | [06_mlops.ipynb](ja/06_mlops.ipynb) |
| 07 | LLMOps | [07_llmops.ipynb](ja/07_llmops.ipynb) |

実行順序:

- 実行は 00 から開始してください。
- 01、04a、04b、07 は 00 の後であれば個別に実行できます。07 は 04b の後を推奨します。
- 03 は 02、05 は 02、06 は 02 と 05 の結果が必要です。

日本語版と英語版の違い:

- セルの構成と処理は同じです。
- 異なるのは、説明・コメント・表示する文字列（表の列名を含む）・出力の言語と、パラメータセルの `LANG`（日本語版は `"ja"`、英語版は `"en"`）です。
- `LANG` は `common/` モジュールが生成するグラフとメッセージの言語を切り替えます。
- 04b と 07 では、問い合わせデータ（`RAW.INQUIRIES` / `RAW.INQUIRIES_EN`、新着は `RAW.INQUIRIES_NEW` / `RAW.INQUIRIES_NEW_EN`）、プロンプト、結果テーブルも切り替えます。

アップロードと実行時の注意:

- 参照用に保存済みの出力を含めています。
- Workspace へアップロードするときは、`notebooks/ja` と `notebooks/en` の両方から `../../common` などを参照できるよう、フォルダ構成を保ってください。
- Notebook では Container Runtime、Compute Pool `DETECTION_ML_POOL`、Warehouse `DETECTION_ML_WH` を選択します。

## English

Start with the Snowsight procedure guide ([en/README.md](en/README.md)).

For the English hands-on, open `en/`. For setup instructions, see the parent [English README](../README.en.md).

| Module | Title | Notebook |
|---|---|---|
| 00 | Data preparation | [00_setup_data.ipynb](en/00_setup_data.ipynb) |
| 01 | Unsupervised anomaly detection | [01_anomaly_detection.ipynb](en/01_anomaly_detection.ipynb) |
| 02 | Supervised fraud detection | [02_fraud_detection.ipynb](en/02_fraud_detection.ipynb) |
| 03 | Metrics and thresholds | [03_metrics_and_threshold.ipynb](en/03_metrics_and_threshold.ipynb) |
| 04a | Image AutoEncoder surface-anomaly detection | [04a_autoencoder.ipynb](en/04a_autoencoder.ipynb) |
| 04b | LLM compliance classification | [04b_llm_compliance.ipynb](en/04b_llm_compliance.ipynb) |
| 05 | Human-in-the-Loop | [05_human_in_the_loop.ipynb](en/05_human_in_the_loop.ipynb) |
| 06 | MLOps | [06_mlops.ipynb](en/06_mlops.ipynb) |
| 07 | LLMOps | [07_llmops.ipynb](en/07_llmops.ipynb) |

Execution order:

- Run 00 first.
- Modules 01, 04a, 04b, and 07 can be run independently after 00; 07 is recommended after 04b.
- Module 03 requires 02; 05 requires 02; and 06 requires the results of 02 and 05.

Differences between the Japanese and English notebooks:

- They have the same cells and the same processing.
- They differ in the language of the text, comments, displayed strings (including table column names), and outputs, and in the `LANG` value in the parameter cell: `"ja"` or `"en"`.
- `LANG` switches the language of charts and messages produced by `common/`.
- In 04b and 07, it also selects inquiry data (`RAW.INQUIRIES` / `RAW.INQUIRIES_EN`; new arrivals are `RAW.INQUIRIES_NEW` / `RAW.INQUIRIES_NEW_EN`), prompts, and result tables.

Notes on uploading and running:

- Saved outputs are included for reference.
- When uploading to a Workspace, preserve the folder structure so both `notebooks/ja` and `notebooks/en` can resolve `../../common` and other relative paths.
- Select Container Runtime, Compute Pool `DETECTION_ML_POOL`, and Warehouse `DETECTION_ML_WH` for each notebook.
