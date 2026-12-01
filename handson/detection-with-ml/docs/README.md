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

# Documents / ドキュメント

作成者 / Author: [@sfc-gh-yshibui](https://github.com/sfc-gh-yshibui)

## 日本語

日本語の文書は `ja/` にあります。`en/` と同じ構成・ファイル名であり、各文書の冒頭には対応する英語版へのリンクがあります。

| 文書 | 内容 |
|---|---|
| [手法の選び方](ja/concepts/method_selection.md) | ラベル、データ形式、業務要件からの手法選択 |
| [評価指標と閾値の決め方](ja/concepts/metrics_and_thresholds.md) | 混同行列、PR-AUC、期待コスト、レビュー容量 |
| [Human-in-the-Loop の設計](ja/concepts/hitl_design.md) | 帯分け、ダブルチェック、レビューラベル |
| [本番運用のチェックリスト](ja/concepts/mlops_checklist.md) | 昇格、監視、再学習、ロールバック |
| [責任ある利用](ja/concepts/responsible_use.md) | 誤検知、公平性、個人情報、LLM の限界 |
| [機能の提供状況と前提条件](ja/design/requirements.md) | エディション、リージョン、権限、トライアルの制約 |
| [権限設計](ja/design/privileges.md) | 管理者と実施者の必要権限 |
| [実装方式の記録](ja/design/implementation_matrix.md) | 手法ごとの実装方式と理由 |
| [データ設計](ja/design/data_spec.md) | 合成データ、ラベル、特徴量の仕様 |
| [トラブルシューティング](ja/troubleshooting.md) | よくあるエラーと対処 |
| [コストと所要時間](ja/cost.md) | コンピュート、実測時間、削減方法 |
| [実行結果の要約](ja/results/summary.md) | 最終 FULL 実行の主要な数値、FULL と LIGHT の差 |

環境の準備とノートブックの実行順序は、[日本語 README](../README.md)を参照してください。

## English

English documents are in `en/`. They have the same structure and file names as `ja/`, and every document links to its Japanese counterpart at the top.

| Document | Contents |
|---|---|
| [Method selection](en/concepts/method_selection.md) | Selecting a method from labels, data format, and business requirements |
| [Metrics and threshold selection](en/concepts/metrics_and_thresholds.md) | Confusion matrix, PR-AUC, expected cost, and review capacity |
| [Human-in-the-Loop design](en/concepts/hitl_design.md) | Bands, double checks, and review labels |
| [Production operations checklist](en/concepts/mlops_checklist.md) | Promotion, monitoring, retraining, and rollback |
| [Responsible use](en/concepts/responsible_use.md) | False positives, fairness, personal information, and LLM limitations |
| [Feature availability and prerequisites](en/design/requirements.md) | Edition, region, permissions, and trial limitations |
| [Privilege design](en/design/privileges.md) | Required privileges for administrators and participants |
| [Implementation matrix](en/design/implementation_matrix.md) | Implementation approach and rationale for each method |
| [Data specification](en/design/data_spec.md) | Specifications for synthetic data, labels, and features |
| [Troubleshooting](en/troubleshooting.md) | Common errors and remediation |
| [Cost and runtime](en/cost.md) | Compute, measured runtimes, and cost reduction |
| [Execution results summary](en/results/summary.md) | Key values from the final FULL execution and FULL/LIGHT differences |

For environment setup and notebook execution order, see the [English README](../README.en.md).
