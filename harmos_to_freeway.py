# harmos_to_freeway.py
# HARMOS勤怠CSV -> Freeway給与インポートCSV 変換
# 使い方:
#   python harmos_to_freeway.py --in "インポート用（原本）.csv" --out "freeway_import.csv"
#
# 注意:
# - 入出力は日本語環境のCSV想定で cp932(SJIS) をデフォルトにしています
# - 不就労減額は「欠勤減額=数量1」「遅刻=数量2」「早退=数量3」に割当（必要なら下のMAPを変更）

import argparse
import pandas as pd
import re
from pathlib import Path

# ===== ここを必要に応じて調整 =====
OVERTIME_NAME_KEYWORDS = ["時間外手当", "残業"]  # HARMOS側の「時間外」っぽい名称を拾う
NONWORK_MAP = {
    "欠勤減額": "不就労減額数量1",  # 日数（数値）想定
    "遅刻":     "不就労減額数量2",  # 時間（H:MM）想定
    "早退":     "不就労減額数量3",  # 時間（H:MM）想定
}
# =================================


def clean_name(s) -> str:
    """氏名の全角/半角スペースを除去"""
    if pd.isna(s):
        return ""
    return re.sub(r"[ 　]+", "", str(s))


def to_int_or_zero(x) -> int:
    if pd.isna(x) or x == "":
        return 0
    try:
        return int(float(x))
    except Exception:
        return 0


def to_float_or_zero(x) -> float:
    if pd.isna(x) or x == "":
        return 0.0
    try:
        return float(x)
    except Exception:
        return 0.0


def parse_hhmm(x) -> str:
    """
    時刻/時間を H:MM 形式に統一
    例:
      "177:30:00" -> "177:30"
      "1:30"      -> "1:30"
      0, "", NaN  -> "0:00"
    """
    if pd.isna(x) or x == "":
        return "0:00"
    s = str(x).strip()

    # すでに H:MM ならOK
    if re.fullmatch(r"\d+:\d{2}", s):
        return s

    # H:MM:SS
    m = re.fullmatch(r"(\d+):(\d{2}):(\d{2})", s)
    if m:
        h, mm, _ss = m.groups()
        return f"{int(h)}:{mm}"

    # 数値(分)などが来た時の保険（必要なら変える）
    try:
        v = float(s)
        if v <= 0:
            return "0:00"
        # vを「時間」と解釈して H:MM にする（例: 1.5 -> 1:30）
        h = int(v)
        mm = int(round((v - h) * 60))
        if mm == 60:
            h += 1
            mm = 0
        return f"{h}:{mm:02d}"
    except Exception:
        return "0:00"


def is_overtime_name(name: str) -> bool:
    if not name:
        return False
    return any(k in name for k in OVERTIME_NAME_KEYWORDS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True, help="HARMOS出力CSV（原本）")
    ap.add_argument("--out", dest="out", required=True, help="FreewayインポートCSV（出力）")
    ap.add_argument("--encoding", default="cp932", help="CSVエンコーディング（既定: cp932）")
    args = ap.parse_args()

    inp = Path(args.inp)
    out = Path(args.out)

    df = pd.read_csv(inp, encoding=args.encoding)

    # Freeway 13列の器を作る
    out_df = pd.DataFrame()
    out_df["計算月"] = df["計算月"]
    out_df["従業員番号"] = df["従業員番号"].apply(lambda x: to_int_or_zero(x))
    out_df["氏名"] = df["氏名"].apply(clean_name)

    out_df["出勤日数"] = df["出勤日数"].apply(to_int_or_zero)
    out_df["勤務時間"] = df["勤務時間"].apply(parse_hhmm)

    out_df["有給休暇消化日数"] = df["有給休暇消化日数"].apply(to_int_or_zero)
    out_df["有給休暇残り日数"] = df["有給休暇残り日数"].apply(to_int_or_zero)

    # HARMOS側に無いので 0 固定
    out_df["特別休暇消化日数"] = 0

    # 時間外手当数量1：HARMOS「時間外手当名称1」が該当なら数量を採用
    # もし将来「名称2」など増えるならここを拡張
    ot_name = df.get("時間外手当名称1")
    ot_qty = df.get("時間外手当数量1")

    def pick_overtime(row):
        name = row.get("時間外手当名称1", "")
        qty = row.get("時間外手当数量1", "")
        if is_overtime_name("" if pd.isna(name) else str(name)):
            return parse_hhmm(qty)
        return "0:00"

    out_df["時間外手当数量1"] = df.apply(lambda r: pick_overtime(r), axis=1)
    out_df["時間外手当数量2"] = "0:00"  # HARMOS側に列が無いので 0 固定

    # 不就労減額：名称1〜3を見て、該当する列へ割当
    out_df["不就労減額数量1"] = 0          # 欠勤減額（日数）
    out_df["不就労減額数量2"] = "0:00"      # 遅刻（時間）
    out_df["不就労減額数量3"] = 0          # 早退（※会社運用で「時間」なら "0:00" に変えてOK）

    # HARMOS側の列名（今回のCSVに合わせる）
    name_cols = ["不就労減額名称1", "不就労減額名称2", "不就労減額名称3"]
    qty_cols  = ["不就労減額数量1", "不就労減額数量2", "不就労減額数量3"]

    for i in range(3):
        ncol = name_cols[i]
        qcol = qty_cols[i]
        if ncol not in df.columns or qcol not in df.columns:
            continue

        for key_name, target_col in NONWORK_MAP.items():
            mask = df[ncol].fillna("").astype(str).str.contains(key_name, regex=False)
            if target_col == "不就労減額数量1":
                # 欠勤減額は数値（日数）想定
                out_df.loc[mask, target_col] = df.loc[mask, qcol].apply(to_int_or_zero)
            elif target_col == "不就労減額数量2":
                # 遅刻は時間（H:MM）
                out_df.loc[mask, target_col] = df.loc[mask, qcol].apply(parse_hhmm)
            elif target_col == "不就労減額数量3":
                # 早退は「時間」運用なら parse_hhmm に変更推奨
                # 今回はテンプレに合わせて数値扱い（必要ならここを変えてOK）
                # out_df.loc[mask, target_col] = df.loc[mask, qcol].apply(parse_hhmm)
                out_df.loc[mask, target_col] = df.loc[mask, qcol].apply(to_int_or_zero)

    # Freeway側の列順に整形（見本CSVの順番）
    cols = [
        "計算月","従業員番号","氏名","出勤日数","勤務時間",
        "有給休暇消化日数","有給休暇残り日数","特別休暇消化日数",
        "時間外手当数量1","時間外手当数量2",
        "不就労減額数量1","不就労減額数量2","不就労減額数量3"
    ]
    out_df = out_df[cols]

    # 出力（FreewayがSJIS想定のことが多いので cp932 で保存）
    out_df.to_csv(out, index=False, encoding=args.encoding)
    print(f"OK: {out} を作成しました（{len(out_df)}行）")


if __name__ == "__main__":
    main()
