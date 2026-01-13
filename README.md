# harmos-to-freeway

HARMOS勤怠管理ソフトのCSVを、Freeway給与計算ソフトの
インポート形式CSVに変換するPythonスクリプトです。

## 使い方（Replit推奨）

1. Replitで「Import from GitHub」
2. HARMOSのCSVをアップロード
3. Shellで以下を実行

```bash
python harmos_to_freeway.py --in "インポート用（原本）.csv" --out "Freeway_import.csv"
