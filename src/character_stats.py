"""
字元尺寸統計與 Character Box Coverage（FINAL_DEV_PROMPT.md 第 9.3 節 + PROGRESS.md D16、D22）。

輸入：
    data/annotations/character_boxes.csv（逐字框選工具的輸出）
    data/annotations/pilot_images.csv
    data/annotations/image_review.csv（Coverage 的分母只用 verified Ground Truth）
輸出：
    results/csv/character_stats.csv（每張圖片一列）

規則：
    - 只用 box_status = verified 的框。
    - 框的 SHA256 和目前圖片不同（圖片改變過）、座標不合理的框，不納入統計，只計數。
    - 字元分類（PROGRESS.md D22）：中文字、數字、?（看得出字形但無法確定）、其他（例如英文字母，依 D16 不應出現）。
    - 三組統計：
        all_boxes    = 中文字 + 數字 + ? 框（分析 A：可讀性比較）
        chinese_only = 只有中文字（分析 B：主要字元尺寸指標）
        digits       = 只有數字（另外列出）
    - 每組：Count、Min／Median／Mean／Max Height、Median／Mean Width、Median／Mean Area。
      Width = x_max − x_min，Height = y_max − y_min，Area = Width × Height（框的面積，不是筆畫像素數）。
    - Coverage = (中文字 + 數字 + ? 框數) / verified Ground Truth（正規化後）中「中文字 + 數字 + ?」的數量 × 100%
      （PROGRESS.md D27，取代 D22 的分母：分母也算 ?）。
      假設：Ground Truth 中的 ? 都代表中文字或數字（目前 Pilot 符合；非 Pilot 的 sign_17 中 ? 代表英文 g）。
      沒有 verified Ground Truth、或分母為 0 時填 NA。Coverage 可以超過 100%，不截斷。
    - Pilot 是有選樣偏誤的小樣本（PROGRESS.md D15），結果只能描述，不可推論。
"""

import statistics
import unicodedata

from config import settings
import character_annotation
import file_utils
import image_io
import ocr_evaluation


CHARACTER_STATS_CSV = settings.RESULTS_CSV_DIR / "character_stats.csv"

# 三組統計的名稱（欄位前綴）
BOX_GROUPS = ["all_boxes", "chinese_only", "digits"]

# 每組的統計項目（第 9.3 節）
GROUP_STAT_NAMES = ["count", "height_min", "height_median", "height_mean", "height_max",
                    "width_median", "width_mean", "area_median", "area_mean"]

# Unicode 漢字的範圍（CJK 統一表意文字、擴充區 A～H、相容表意文字）
CHINESE_CODE_POINT_RANGES = [
    (0x3400, 0x4DBF),     # 擴充區 A
    (0x4E00, 0x9FFF),     # 基本區
    (0xF900, 0xFAFF),     # 相容表意文字
    (0x20000, 0x2A6DF),   # 擴充區 B
    (0x2A700, 0x2EBEF),   # 擴充區 C～F（含 I）
    (0x2F800, 0x2FA1F),   # 相容表意文字補充
    (0x30000, 0x323AF),   # 擴充區 G～H
]


def build_columns():
    """
    產生 character_stats.csv 的欄位順序。

    輸入：無
    輸出：欄位名稱清單
    """
    columns = ["run_id", "image_id", "sha256", "in_pilot",
               "box_rows_in_csv", "verified_box_count", "draft_box_count",
               "stale_box_count", "invalid_box_count",
               "question_box_count", "other_box_count"]
    for group in BOX_GROUPS:
        for stat_name in GROUP_STAT_NAMES:
            columns.append(f"{group}_{stat_name}")
    columns = columns + ["gt_review_status", "gt_chinese_count", "gt_digit_count", "gt_question_count",
                         "coverage_numerator", "coverage_denominator",
                         "character_box_coverage_percent", "na_reason"]
    return columns


CHARACTER_STATS_COLUMNS = build_columns()

# Coverage > 100% 時的提示文字（終端機與報告共用，PROGRESS.md D24）
COVERAGE_OVER_100_MESSAGE = "可能有重複框或框錯字，請檢查標註"

# Coverage 分母計入 ? 的假設（報告中註明，PROGRESS.md D27）
COVERAGE_QUESTION_ASSUMPTION = ("Coverage 的分母包含 Ground Truth 中的 ?，假設這些 ? 都代表中文字或數字"
                                "（目前 Pilot 符合；非 Pilot 的 sign_17 中 ? 代表英文 g，不符合這個假設）。")


def is_coverage_over_100(coverage_value):
    """
    判斷 Coverage 是否超過 100%（框比 Ground Truth 的中文字 + 數字 + ? 還多）。

    輸入：
        coverage_value：數值、CSV 讀到的文字、None 或 "NA"
    輸出：
        True／False（NA 時為 False）
    """
    coverage = file_utils.parse_float(coverage_value)
    if coverage is None:
        return False
    return coverage > 100.0


# ============================================================
# 1. 字元分類
# ============================================================

def is_chinese_character(character):
    """
    判斷一個字元是不是漢字（Unicode 範圍見 CHINESE_CODE_POINT_RANGES）。

    輸入：
        character：一個字元
    輸出：
        True／False
    """
    code_point = ord(character)
    for start, end in CHINESE_CODE_POINT_RANGES:
        if start <= code_point <= end:
            return True
    return False


def is_digit_character(character):
    """
    判斷一個字元是不是數字 0～9（呼叫前已做 NFKC，所以全形數字也會變成 0～9）。

    輸入：
        character：一個字元
    輸出：
        True／False
    """
    return "0" <= character <= "9"


def classify_box_text(char_text):
    """
    把字元框的「字」分類（PROGRESS.md D22）。

    輸入：
        char_text：框的 char_text
    輸出：
        "chinese"、"digit"、"question"（?）、"other"（空白、英文字母、標點、多個字元等）
    """
    text = unicodedata.normalize("NFKC", str(char_text)).strip()
    if text == "?":
        return "question"
    if len(text) != 1:
        return "other"
    if is_chinese_character(text):
        return "chinese"
    if is_digit_character(text):
        return "digit"
    return "other"


def count_target_characters(ground_truth_text):
    """
    計算 Ground Truth（正規化後）中的中文字數、數字數與 ? 數（Coverage 的分母，PROGRESS.md D16、D27）。
    英文字母、標點、符號不計入。
    ? 計入分母的假設：Ground Truth 中的 ? 都代表中文字或數字（見 COVERAGE_QUESTION_ASSUMPTION）。

    輸入：
        ground_truth_text：final_ground_truth_text
    輸出：
        (中文字數, 數字數, ? 數)
    """
    normalized = ocr_evaluation.normalize_text(ground_truth_text)
    chinese_count = 0
    digit_count = 0
    question_count = 0
    for character in normalized:
        if is_chinese_character(character):
            chinese_count = chinese_count + 1
        elif is_digit_character(character):
            digit_count = digit_count + 1
        elif character == "?":
            question_count = question_count + 1
    return chinese_count, digit_count, question_count


# ============================================================
# 2. 統計
# ============================================================

def summarize_boxes(boxes, group):
    """
    計算一組框的尺寸統計。

    輸入：
        boxes：框的清單（含 x_min、y_min、x_max、y_max）
        group：組名（欄位前綴），例如 "chinese_only"
    輸出：
        dict：{group}_count、{group}_height_min ...；沒有框時 count = 0，其餘為 None
    """
    heights = []
    widths = []
    areas = []
    for box in boxes:
        width = box["x_max"] - box["x_min"]       # 寬 = x_max − x_min
        height = box["y_max"] - box["y_min"]      # 高 = y_max − y_min
        heights.append(height)
        widths.append(width)
        areas.append(width * height)              # 面積 = 寬 × 高（框的面積）

    summary = {f"{group}_count": len(boxes)}
    if len(boxes) == 0:
        for stat_name in GROUP_STAT_NAMES[1:]:
            summary[f"{group}_{stat_name}"] = None
        return summary

    summary[f"{group}_height_min"] = min(heights)
    summary[f"{group}_height_median"] = statistics.median(heights)
    summary[f"{group}_height_mean"] = statistics.mean(heights)
    summary[f"{group}_height_max"] = max(heights)
    summary[f"{group}_width_median"] = statistics.median(widths)
    summary[f"{group}_width_mean"] = statistics.mean(widths)
    summary[f"{group}_area_median"] = statistics.median(areas)
    summary[f"{group}_area_mean"] = statistics.mean(areas)
    return summary


def build_character_stats_row(image_id, current_sha256, image_size, box_rows, review_row, in_pilot):
    """
    計算一張圖片的字元尺寸統計與 Coverage。

    輸入：
        image_id：圖片 ID
        current_sha256：目前圖片的 SHA256（圖片不存在時為 None）
        image_size：(寬, 高)（圖片不存在時為 None）
        box_rows：character_boxes.csv 的全部列
        review_row：image_review.csv 中這張圖片的列（沒有時為 None）
        in_pilot：是否在 pilot_images.csv
    輸出：
        dict：character_stats.csv 的一列（run_id 由呼叫的人加上）
    """
    reasons = []
    boxes, problems = character_annotation.rows_to_boxes(box_rows, image_id)

    row = {"image_id": image_id, "sha256": current_sha256, "in_pilot": in_pilot,
           "box_rows_in_csv": len(boxes) + len(problems)}

    verified_count = 0
    draft_count = 0
    stale_count = 0
    invalid_count = len(problems)
    groups = {"chinese": [], "digit": [], "question": [], "other": []}

    for box in boxes:
        if box["box_status"] == "draft":
            draft_count = draft_count + 1
            continue
        if box["box_status"] != "verified":
            invalid_count = invalid_count + 1
            continue
        verified_count = verified_count + 1
        # 圖片改變過（或不存在）：這個框可能已經不對應，不納入統計
        if current_sha256 is None or box["stored_sha256"] != current_sha256:
            stale_count = stale_count + 1
            continue
        if len(character_annotation.validate_box(box, image_size[0], image_size[1])) > 0:
            invalid_count = invalid_count + 1
            continue
        groups[classify_box_text(box["char_text"])].append(box)

    row["verified_box_count"] = verified_count
    row["draft_box_count"] = draft_count
    row["stale_box_count"] = stale_count
    row["invalid_box_count"] = invalid_count
    row["question_box_count"] = len(groups["question"])
    row["other_box_count"] = len(groups["other"])

    all_boxes = groups["chinese"] + groups["digit"] + groups["question"]
    row.update(summarize_boxes(all_boxes, "all_boxes"))
    row.update(summarize_boxes(groups["chinese"], "chinese_only"))
    row.update(summarize_boxes(groups["digit"], "digits"))

    if current_sha256 is None:
        reasons.append("data/raw_images/ 找不到這張圖片")
    if len(all_boxes) == 0:
        reasons.append("沒有可用的 verified 字元框，尺寸統計為 NA")
    else:
        if len(groups["chinese"]) == 0:
            reasons.append("沒有 verified 的中文字框，chinese_only 為 NA")
        if len(groups["digit"]) == 0:
            reasons.append("沒有 verified 的數字框，digits 為 NA")
    if stale_count > 0:
        reasons.append(f"{stale_count} 個 verified 框的 SHA256 和目前圖片不同，未納入")
    if invalid_count > 0:
        reasons.append(f"{invalid_count} 個框的內容不合理（座標、狀態或格式），未納入")
    if len(groups["other"]) > 0:
        reasons.append(f"{len(groups['other'])} 個 verified 框不是中文字、數字或 ?（例如英文字母），未納入")

    # ---------- Coverage ----------
    row["gt_review_status"] = review_row.get("review_status", "") if review_row is not None else None
    row["coverage_numerator"] = len(all_boxes)
    row["gt_chinese_count"] = None
    row["gt_digit_count"] = None
    row["gt_question_count"] = None
    row["coverage_denominator"] = None
    row["character_box_coverage_percent"] = None
    ground_truth_text = ""
    if review_row is not None:
        ground_truth_text = review_row.get("final_ground_truth_text", "") or ""
    if review_row is None or review_row.get("review_status") != "verified":
        reasons.append("沒有 verified Ground Truth，Coverage 為 NA")
    elif ocr_evaluation.has_unknown_length_marker(ground_truth_text):
        # PROGRESS.md D31：* 是字數不明的段落，不可當成一般字元；分母不完整 → Coverage 填 NA
        reasons.append("Ground Truth 含 *（字數不明的段落），Coverage 的分母無法確定，填 NA（D31）")
    else:
        chinese_count, digit_count, question_count = count_target_characters(ground_truth_text)
        # 分母 = 中文字 + 數字 + ?（PROGRESS.md D27）
        denominator = chinese_count + digit_count + question_count
        row["gt_chinese_count"] = chinese_count
        row["gt_digit_count"] = digit_count
        row["gt_question_count"] = question_count
        row["coverage_denominator"] = denominator
        if denominator == 0:
            reasons.append("verified Ground Truth 沒有中文字、數字或 ?，Coverage 為 NA")
        else:
            # Coverage = 分子 / 分母 × 100%（可以超過 100%，不截斷）
            row["character_box_coverage_percent"] = len(all_boxes) / denominator * 100.0

    row["na_reason"] = "；".join(reasons)
    return row


# ============================================================
# 3. 階段入口（由 evaluation 階段呼叫）
# ============================================================

def run_character_stats(run_id, boxes_csv=None, pilot_csv=None, review_csv=None, output_csv=None):
    """
    計算 Pilot 圖片（以及任何有字元框的圖片）的字元尺寸統計與 Coverage，輸出 character_stats.csv。

    輸入：
        run_id：Run ID
        boxes_csv、pilot_csv、review_csv、output_csv：路徑；None 時使用 settings 的正式路徑（測試時可指定）
    輸出：
        dict：圖片數、verified 框數、有 Coverage 的圖片數
    """
    if boxes_csv is None:
        boxes_csv = settings.CHARACTER_BOXES_CSV
    if pilot_csv is None:
        pilot_csv = settings.PILOT_IMAGES_CSV
    if review_csv is None:
        review_csv = settings.IMAGE_REVIEW_CSV
    if output_csv is None:
        output_csv = CHARACTER_STATS_CSV

    _, box_rows = file_utils.read_csv_rows(boxes_csv)
    pilot_ids = character_annotation.load_pilot_image_ids(pilot_csv)
    _, review_rows = file_utils.read_csv_rows(review_csv)
    review_by_id = {}
    for review_row in review_rows:
        review_by_id[review_row.get("image_id", "")] = review_row

    # 統計範圍：Pilot 圖片 + 任何有字元框的圖片（後者會提醒）
    image_ids = list(pilot_ids)
    for box_row in box_rows:
        image_id = box_row.get("image_id", "")
        if image_id != "" and image_id not in image_ids:
            image_ids.append(image_id)
            print(f"[character_stats] 提醒：{image_id} 不在 pilot_images.csv，但有字元框（仍會統計，in_pilot = no）")

    rows = []
    verified_total = 0
    coverage_count = 0
    over_100_images = []
    for image_id in image_ids:
        image_path = image_io.image_id_to_path(image_id)
        current_sha256 = None
        image_size = None
        try:
            if image_path.exists():
                read_result = image_io.read_image(image_path)
                current_sha256 = read_result["sha256"]
                image_size = (read_result["image"].shape[1], read_result["image"].shape[0])
        except image_io.ImageReadError as error:
            file_utils.log_error(run_id, image_id, "character_stats", error)

        row = build_character_stats_row(image_id, current_sha256, image_size, box_rows,
                                        review_by_id.get(image_id), image_id in pilot_ids)
        row["run_id"] = run_id
        rows.append(row)
        verified_total = verified_total + row["verified_box_count"]
        if row["character_box_coverage_percent"] is not None:
            coverage_count = coverage_count + 1
        if is_coverage_over_100(row["character_box_coverage_percent"]):
            over_100_images.append(f"{image_id}（{row['character_box_coverage_percent']:.1f}%）")
        if row["other_box_count"] > 0:
            print(f"[character_stats] 提醒：{image_id} 有 {row['other_box_count']} 個 verified 框不是中文字、數字或 ?")

    file_utils.write_csv_rows(output_csv, CHARACTER_STATS_COLUMNS, rows)
    print(f"[character_stats] 圖片 {len(rows)} 張（Pilot {len(pilot_ids)} 張），verified 字元框 {verified_total} 個，"
          f"有 Coverage 的圖片 {coverage_count} 張")
    if len(over_100_images) > 0:
        print(f"[character_stats] 警告：{len(over_100_images)} 張圖片的 Coverage > 100%（{COVERAGE_OVER_100_MESSAGE}）：")
        for item in over_100_images:
            print(f"[character_stats]   - {item}")
    print(f"[character_stats] 輸出：{output_csv}")
    return {"images": len(rows), "pilot_images": len(pilot_ids), "verified_boxes": verified_total,
            "images_with_coverage": coverage_count, "coverage_over_100": over_100_images}
