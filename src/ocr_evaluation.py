"""
OCR 評估（FINAL_DEV_PROMPT.md 第 8 節，並套用 PROGRESS.md 的已確認決定）。

用途：
    1. 把 OCR 的各個文字區域排成「由上到下、同一行由左到右」再串接。
    2. 文字正規化（NFKC + 移除所有空白）。
    3. 用 Levenshtein 動態規劃算出 S、D、I，再計算 CER、Hit Rate 等指標。
    4. 依可讀性分類決定哪些圖片可以正式評估。
    5. 輸出：
        results/csv/ocr_evaluation_verified.csv（正式，只用 verified 的人工資料）
        results/csv/ocr_evaluation_ai_pseudo.csv（參考，AI Pseudo Ground Truth，不可當正式結果）
        results/csv/dataset_summary.csv（只彙整正式結果）
"""

import json
import re
import statistics
import unicodedata
from collections import Counter

from config import settings
import file_utils
import ground_truth
import image_io
import ocr_engine


OCR_EVALUATION_VERIFIED_CSV = settings.RESULTS_CSV_DIR / "ocr_evaluation_verified.csv"
OCR_EVALUATION_AI_PSEUDO_CSV = settings.RESULTS_CSV_DIR / "ocr_evaluation_ai_pseudo.csv"
DATASET_SUMMARY_CSV = settings.RESULTS_CSV_DIR / "dataset_summary.csv"

READABILITY_CATEGORIES = ["CLEAR", "PARTIAL", "UNREADABLE", "NO_TEXT", "NOT_A_SIGN"]

# image_review.csv 中的兩個人工標記（PROGRESS.md D31）
UNKNOWN_CHARACTER_MARK = "?"     # 一個認不出的字（字數已知）
UNKNOWN_LENGTH_MARK = "*"        # 字數不明的段落：不可當成一般字元納入任何統計

EVALUATION_COLUMNS = [
    "run_id",
    "data_source",
    "image_id",
    "sha256",
    "readability_status",
    "evaluation_status",
    "na_reason",
    "ground_truth_raw",
    "ground_truth_normalized",
    "ocr_text_raw",
    "ocr_text_normalized",
    "ocr_status",
    "ocr_has_text",
    "n_chars",
    "substitutions",
    "deletions",
    "insertions",
    "edit_distance",
    "cer_percent",
    "hit_count",
    "hit_rate_percent",
    "exact_match",
    "unordered_hit_rate_percent",
    "raw_cer_percent",
    "average_confidence",
    "ocr_time_seconds",
]

SUMMARY_COLUMNS = ["run_id", "item", "value", "note"]


# ============================================================
# 1. 文字排序（第 8.1 節）
# ============================================================

def get_bounding_box(polygon):
    """
    取得多邊形的外接矩形。

    輸入：
        polygon：[[x, y], [x, y], ...]
    輸出：
        (x_min, y_min, x_max, y_max)
    """
    x_values = []
    y_values = []
    for point in polygon:
        x_values.append(float(point[0]))
        y_values.append(float(point[1]))
    return min(x_values), min(y_values), max(x_values), max(y_values)


def is_same_line(box_a, box_b):
    """
    判斷兩個框是否在同一行：
    垂直方向的重疊長度 ≥ 較矮框高度 × 50% → 同一行。

    輸入：
        box_a、box_b：(x_min, y_min, x_max, y_max)
    輸出：
        True 或 False
    """
    height_a = box_a[3] - box_a[1]
    height_b = box_b[3] - box_b[1]
    shorter_height = min(height_a, height_b)
    if shorter_height <= 0:
        return False

    # 重疊長度 = 兩個下邊界的較小值 − 兩個上邊界的較大值
    overlap = min(box_a[3], box_b[3]) - max(box_a[1], box_b[1])
    return overlap >= shorter_height * settings.SAME_LINE_MIN_OVERLAP_RATIO


def sort_regions(regions):
    """
    把文字區域排成閱讀順序。

    步驟：
        1. 依中心 Y 由上到下逐一處理每個框；若和某一行中「任何一個框」符合
           is_same_line()，就放進那一行（找第一個符合的行），否則自成新的一行。
        2. 行與行之間依「該行所有框中心 Y 的平均」由上到下排序。
        3. 同一行內依左邊界 X 由左到右排序。

    輸入：
        regions：list，每個元素是 dict，至少包含 "text" 與 "polygon"
    輸出：
        排序後的 list（不修改原本的 list）
    """
    entries = []
    for original_index, region in enumerate(regions):
        box = get_bounding_box(region["polygon"])
        center_y = (box[1] + box[3]) / 2.0
        entries.append({"region": region, "box": box, "center_y": center_y,
                        "original_index": original_index})

    # 先依中心 Y、再依左邊界 X、最後依原始順序排序，確保結果固定
    entries.sort(key=lambda entry: (entry["center_y"], entry["box"][0], entry["original_index"]))

    lines = []
    for entry in entries:
        placed = False
        for line in lines:
            for member in line:
                if is_same_line(entry["box"], member["box"]):
                    line.append(entry)
                    placed = True
                    break
            if placed:
                break
        if not placed:
            lines.append([entry])

    # 行與行之間：依平均中心 Y 由上到下
    def line_center_y(line):
        total = 0.0
        for member in line:
            total = total + member["center_y"]
        return total / len(line)

    lines.sort(key=line_center_y)

    sorted_regions = []
    for line in lines:
        # 同一行內：依左邊界 X 由左到右
        line.sort(key=lambda member: (member["box"][0], member["original_index"]))
        for member in line:
            sorted_regions.append(member["region"])
    return sorted_regions


def join_region_texts(regions):
    """
    排序後直接串接所有區域的文字，不加分隔符號。

    輸入：
        regions：list，每個元素包含 "text" 與 "polygon"
    輸出：
        串接後的字串
    """
    sorted_regions = sort_regions(regions)
    texts = []
    for region in sorted_regions:
        texts.append(str(region["text"]))
    return "".join(texts)


# ============================================================
# 2. 正規化（第 8.2 節）
# ============================================================

def normalize_text(text):
    """
    文字正規化：Unicode NFKC → 移除所有空白與換行。
    不做簡繁轉換、不改大小寫、不移除標點、不做任何其他修改。

    輸入：
        text：字串
    輸出：
        正規化後的字串
    """
    if text is None:
        return ""
    normalized = unicodedata.normalize("NFKC", str(text))
    # \s 會比對所有 Unicode 空白（空格、Tab、換行、全形空白等）
    normalized = re.sub(r"\s+", "", normalized)
    return normalized


# ============================================================
# 3. Levenshtein 與指標（第 8.3 節）
# ============================================================

def levenshtein_alignment(reference, hypothesis):
    """
    用動態規劃計算編輯距離，並回溯出 S、D、I。
    回溯優先順序固定為：Match → Substitution → Deletion → Insertion。

    名詞：
        reference = Ground Truth（正確答案）
        hypothesis = OCR 輸出
        Substitution（S）：字被認成別的字
        Deletion（D）：Ground Truth 有、OCR 漏掉的字
        Insertion（I）：OCR 多出來的字

    輸入：
        reference：字串
        hypothesis：字串
    輸出：
        dict：substitutions、deletions、insertions、edit_distance、
              operations（由前到後的操作清單，每個元素是 (操作, GT 字, OCR 字)）
    """
    n = len(reference)
    m = len(hypothesis)

    # table[i][j] = reference 前 i 個字 與 hypothesis 前 j 個字 的最小編輯距離
    table = []
    for i in range(n + 1):
        table.append([0] * (m + 1))
    for i in range(n + 1):
        table[i][0] = i
    for j in range(m + 1):
        table[0][j] = j

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if reference[i - 1] == hypothesis[j - 1]:
                substitution_cost = 0
            else:
                substitution_cost = 1
            from_diagonal = table[i - 1][j - 1] + substitution_cost
            from_up = table[i - 1][j] + 1      # 刪除 reference 的字
            from_left = table[i][j - 1] + 1    # 插入 hypothesis 的字
            table[i][j] = min(from_diagonal, from_up, from_left)

    # 回溯：從右下角走回左上角
    substitutions = 0
    deletions = 0
    insertions = 0
    operations = []
    i = n
    j = m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and reference[i - 1] == hypothesis[j - 1] and table[i][j] == table[i - 1][j - 1]:
            operations.append(("match", reference[i - 1], hypothesis[j - 1]))
            i = i - 1
            j = j - 1
        elif i > 0 and j > 0 and reference[i - 1] != hypothesis[j - 1] and table[i][j] == table[i - 1][j - 1] + 1:
            operations.append(("substitution", reference[i - 1], hypothesis[j - 1]))
            substitutions = substitutions + 1
            i = i - 1
            j = j - 1
        elif i > 0 and table[i][j] == table[i - 1][j] + 1:
            operations.append(("deletion", reference[i - 1], ""))
            deletions = deletions + 1
            i = i - 1
        elif j > 0 and table[i][j] == table[i][j - 1] + 1:
            operations.append(("insertion", "", hypothesis[j - 1]))
            insertions = insertions + 1
            j = j - 1
        else:
            raise RuntimeError("Levenshtein 回溯失敗（程式錯誤）")

    operations.reverse()
    edit_distance = table[n][m]

    # 程式內檢查：S + D + I 必須等於編輯距離
    if substitutions + deletions + insertions != edit_distance:
        raise RuntimeError("S + D + I 不等於編輯距離（程式錯誤）")

    return {
        "substitutions": substitutions,
        "deletions": deletions,
        "insertions": insertions,
        "edit_distance": edit_distance,
        "operations": operations,
    }


def compute_unordered_hit_rate(reference, hypothesis):
    """
    Unordered Hit Rate（只作輔助）：
    Σ min(各字元在 GT 的次數, 在 OCR 的次數) / N × 100%。
    即使是 100% 也不代表順序正確。

    輸入：
        reference：正規化後的 Ground Truth
        hypothesis：正規化後的 OCR 文字
    輸出：
        百分比（float）；N = 0 時回傳 None
    """
    n = len(reference)
    if n == 0:
        return None
    reference_counts = Counter(reference)
    hypothesis_counts = Counter(hypothesis)
    matched = 0
    for character in reference_counts:
        matched = matched + min(reference_counts[character], hypothesis_counts.get(character, 0))
    return matched / n * 100.0


def compute_text_metrics(ground_truth_raw, ocr_text_raw):
    """
    計算一張圖片的全部文字指標。

    N = 正規化後 Ground Truth 字元數；N = 0 時指標全部為 None（NA）。

    輸入：
        ground_truth_raw：原始 Ground Truth
        ocr_text_raw：排序串接後的原始 OCR 文字
    輸出：
        dict：正規化文字、N、S、D、I、編輯距離、CER%、Hit Count、Hit Rate%、
              Exact Match、Unordered Hit Rate%、原始文字 CER%
    """
    ground_truth_normalized = normalize_text(ground_truth_raw)
    ocr_text_normalized = normalize_text(ocr_text_raw)
    n = len(ground_truth_normalized)

    result = {
        "ground_truth_normalized": ground_truth_normalized,
        "ocr_text_normalized": ocr_text_normalized,
        "n_chars": n,
        "substitutions": None,
        "deletions": None,
        "insertions": None,
        "edit_distance": None,
        "cer_percent": None,
        "hit_count": None,
        "hit_rate_percent": None,
        "exact_match": None,
        "unordered_hit_rate_percent": None,
        "raw_cer_percent": None,
    }
    if n == 0:
        return result

    alignment = levenshtein_alignment(ground_truth_normalized, ocr_text_normalized)
    s = alignment["substitutions"]
    d = alignment["deletions"]
    i = alignment["insertions"]

    result["substitutions"] = s
    result["deletions"] = d
    result["insertions"] = i
    result["edit_distance"] = alignment["edit_distance"]

    # CER = (S + D + I) / N，可以大於 100%，不截斷
    result["cer_percent"] = (s + d + i) / n * 100.0

    # Character Hit Count = N − S − D；Hit Rate = Hit Count / N × 100%
    hit_count = n - s - d
    result["hit_count"] = hit_count
    result["hit_rate_percent"] = hit_count / n * 100.0

    # Exact Match：正規化後完全相同 = 1，否則 0
    if ground_truth_normalized == ocr_text_normalized:
        result["exact_match"] = 1
    else:
        result["exact_match"] = 0

    result["unordered_hit_rate_percent"] = compute_unordered_hit_rate(
        ground_truth_normalized, ocr_text_normalized)

    # 參考用：原始文字（不正規化）的 CER
    raw_ground_truth = "" if ground_truth_raw is None else str(ground_truth_raw)
    raw_ocr_text = "" if ocr_text_raw is None else str(ocr_text_raw)
    if len(raw_ground_truth) > 0:
        raw_alignment = levenshtein_alignment(raw_ground_truth, raw_ocr_text)
        result["raw_cer_percent"] = raw_alignment["edit_distance"] / len(raw_ground_truth) * 100.0

    return result


# ============================================================
# 4. 依可讀性分類評估每張圖片（第 8.4 節）
# ============================================================

def load_ocr_results():
    """
    讀取 results/csv/ocr_results.csv，整理成 image_id → 該列資料，
    並把 regions_json 轉回清單。

    輸入：無
    輸出：dict
    """
    _, rows = file_utils.read_csv_rows(ocr_engine.OCR_RESULTS_CSV)
    results = {}
    for row in rows:
        regions = []
        regions_text = row.get("regions_json", "")
        if regions_text not in ("", settings.NA_VALUE):
            regions = json.loads(regions_text)
        row["regions"] = regions
        results[row["image_id"]] = row
    return results


def has_unknown_length_marker(ground_truth_text):
    """
    Ground Truth 是否含 *（字數不明的段落，PROGRESS.md D31）。
    先做 NFKC 正規化，所以全形「＊」也算。

    輸入：
        ground_truth_text：Ground Truth 原始文字
    輸出：
        True／False
    """
    return UNKNOWN_LENGTH_MARK in normalize_text(ground_truth_text or "")


def has_uncertain_marker(ground_truth_text):
    """
    Ground Truth 是否含 ? 或 *（PROGRESS.md D31）。
    CLEAR 的 Ground Truth 不應該有這兩個標記；有的話不計算 CER。

    輸入：
        ground_truth_text：Ground Truth 原始文字
    輸出：
        True／False
    """
    normalized = normalize_text(ground_truth_text or "")
    return UNKNOWN_CHARACTER_MARK in normalized or UNKNOWN_LENGTH_MARK in normalized


def evaluate_one_image(image_id, sha256, readability_status, ground_truth_text, ocr_row):
    """
    依可讀性分類處理一張圖片。

    分類處理（含 PROGRESS.md 決定 6）：
        CLEAR：OCR 成功 → 正式計算；OCR 執行失敗 → NA，計入失敗數
        PARTIAL：CER、Hit Rate、Exact Match、Unordered Hit Rate 全部 NA，只統計數量
        UNREADABLE：全部 NA（不可填 100% 或 0%）
        NO_TEXT：記錄 OCR 是否誤輸出文字
        NOT_A_SIGN：排除於路牌 OCR 統計，只計數

    輸入：
        image_id、sha256：圖片識別
        readability_status：可讀性分類文字
        ground_truth_text：Ground Truth 原始文字
        ocr_row：load_ocr_results() 中該圖片的資料；沒有 OCR 結果時為 None
    輸出：
        dict：一列評估結果（不含 run_id、data_source）
    """
    status = (readability_status or "").strip().upper()
    row = {
        "image_id": image_id,
        "sha256": sha256,
        "readability_status": status,
        "ground_truth_raw": ground_truth_text,
        "evaluation_status": "",
        "na_reason": "",
    }

    # OCR 結果的基本資訊
    ocr_text_raw = ""
    if ocr_row is not None:
        ocr_text_raw = join_region_texts(ocr_row["regions"])
        row["ocr_status"] = ocr_row.get("ocr_status")
        row["ocr_has_text"] = ocr_row.get("has_text")
        row["average_confidence"] = file_utils.parse_float(ocr_row.get("average_confidence"))
        row["ocr_time_seconds"] = file_utils.parse_float(ocr_row.get("ocr_time_seconds"))
    row["ocr_text_raw"] = ocr_text_raw
    row["ocr_text_normalized"] = normalize_text(ocr_text_raw)
    row["ground_truth_normalized"] = normalize_text(ground_truth_text)

    if status not in READABILITY_CATEGORIES:
        row["evaluation_status"] = "na_invalid_readability_status"
        row["na_reason"] = f"可讀性分類「{readability_status}」不是有效值"
        return row

    if status == "NOT_A_SIGN":
        row["evaluation_status"] = "excluded_not_a_sign"
        row["na_reason"] = "畫面中沒有目標路牌，排除於路牌 OCR 統計"
        return row

    if status == "PARTIAL":
        row["evaluation_status"] = "na_partial"
        row["na_reason"] = "PARTIAL：Ground Truth 不完整，CER、Hit Rate、Exact Match、Unordered Hit Rate 不計算"
        return row

    if status == "UNREADABLE":
        row["evaluation_status"] = "na_unreadable"
        row["na_reason"] = "UNREADABLE：沒有可靠的 Ground Truth，不計算（不可填 100% 或 0%）"
        return row

    # 以下（NO_TEXT、CLEAR）需要 OCR 結果
    if ocr_row is None:
        row["evaluation_status"] = "na_no_ocr_result"
        row["na_reason"] = "找不到這張圖片的 OCR 結果（請先執行 --stage ocr）"
        return row

    if ocr_row.get("sha256") != sha256:
        row["evaluation_status"] = "na_sha256_mismatch"
        row["na_reason"] = "OCR 結果的圖片 SHA256 與審核資料不一致，請重跑 OCR 並重新確認 Ground Truth"
        return row

    if status == "NO_TEXT":
        row["evaluation_status"] = "no_text_checked"
        if ocr_row.get("ocr_status") != "success":
            row["na_reason"] = "OCR 執行失敗，無法判斷是否誤輸出文字"
        return row

    # 以下是 CLEAR
    if ocr_row.get("ocr_status") != "success":
        row["evaluation_status"] = "na_ocr_failed"
        row["na_reason"] = "OCR 執行失敗（例外），CER 填 NA，計入失敗數"
        return row

    # PROGRESS.md D31：CLEAR 的 Ground Truth 含 ? 或 * → 不計算（* 不可當成一般字元），列出原因
    if has_uncertain_marker(ground_truth_text):
        row["evaluation_status"] = "na_invalid_ground_truth"
        row["na_reason"] = ("CLEAR 的 Ground Truth 含 ? 或 *（CLEAR 不應有認不出的字；* 是字數不明的段落，"
                            "不可當成一般字元統計），不計算，請檢查 image_review.csv（D31）")
        return row

    metrics = compute_text_metrics(ground_truth_text, ocr_text_raw)
    row.update(metrics)
    if metrics["n_chars"] == 0:
        row["evaluation_status"] = "na_empty_ground_truth"
        row["na_reason"] = "Ground Truth 正規化後是空字串（N = 0），指標全部 NA"
        return row

    row["evaluation_status"] = "evaluated"
    return row


def evaluate_rows(review_rows, ocr_results, data_source, run_id):
    """
    對審核資料逐張評估。

    data_source = "verified"：只用 review_status = verified 的人工資料
    data_source = "ai_pseudo"：只用已產生 AI 草稿的資料（AI Pseudo Ground Truth）

    輸入：
        review_rows：image_review.csv 的列
        ocr_results：load_ocr_results() 的結果
        data_source："verified" 或 "ai_pseudo"
        run_id：Run ID
    輸出：
        list：每張圖片一列評估結果
    """
    evaluated_rows = []
    for review_row in review_rows:
        image_id = review_row.get("image_id", "")
        if data_source == "verified":
            if (review_row.get("review_status") or "").strip() != "verified":
                continue
            readability_status = review_row.get("readability_status", "")
            ground_truth_text = review_row.get("final_ground_truth_text", "")
        else:
            if (review_row.get("ai_generated_at") or "").strip() == "":
                continue
            readability_status = review_row.get("ai_readability_status", "")
            ground_truth_text = review_row.get("ai_draft_text", "")

        ocr_row = ocr_results.get(image_id)
        row = evaluate_one_image(image_id, review_row.get("sha256", ""),
                                 readability_status, ground_truth_text, ocr_row)
        row["run_id"] = run_id
        if data_source == "verified":
            row["data_source"] = "verified"
        else:
            row["data_source"] = "AI Pseudo Ground Truth（未經人工確認，不可當正式結果）"
        evaluated_rows.append(row)
    return evaluated_rows


# ============================================================
# 5. 資料集摘要（第 8.5 節）
# ============================================================

def percent_or_none(numerator, denominator):
    """
    計算百分比；分母為 0 時回傳 None（NA）。

    輸入：
        numerator：分子
        denominator：分母
    輸出：
        百分比（float）或 None
    """
    if denominator == 0:
        return None
    return numerator / denominator * 100.0


def build_dataset_summary(run_id, total_images, ocr_rows, review_rows, evaluation_rows):
    """
    建立 dataset_summary.csv 的內容（只用正式 verified 結果）。

    Micro 與 Macro 的差別：
        Micro：先把所有圖片的 S、D、I、N 加總再相除 → Σ(S + D + I) / ΣN
        Macro：先算每張圖片的 CER，再取平均
        不可把各圖片 CER 相加後平均當成 Micro。

    輸入：
        run_id：Run ID
        total_images：data/raw_images/ 的圖片數
        ocr_rows：ocr_results.csv 的 dict（image_id → 列）
        review_rows：image_review.csv 的列
        evaluation_rows：evaluate_rows(..., "verified", ...) 的結果
    輸出：
        list：每個項目一列（item、value、note）
    """
    summary = []

    def add(item, value, note=""):
        summary.append({"run_id": run_id, "item": item, "value": value, "note": note})

    add("total_images", total_images, "data/raw_images/ 目前的圖片數")

    # ---------- OCR ----------
    ocr_success = 0
    ocr_failed = 0
    ocr_no_text = 0
    confidences = []
    ocr_times = []
    for image_id in ocr_rows:
        ocr_row = ocr_rows[image_id]
        if ocr_row.get("ocr_status") == "success":
            ocr_success = ocr_success + 1
            if ocr_row.get("has_text") == "no":
                ocr_no_text = ocr_no_text + 1
            confidence = file_utils.parse_float(ocr_row.get("average_confidence"))
            if confidence is not None:
                confidences.append(confidence)
            ocr_time = file_utils.parse_float(ocr_row.get("ocr_time_seconds"))
            if ocr_time is not None:
                ocr_times.append(ocr_time)
        else:
            ocr_failed = ocr_failed + 1
    add("ocr_success_count", ocr_success, "OCR 執行成功的圖片數（含沒有輸出文字）")
    add("ocr_failed_count", ocr_failed, "OCR 執行失敗（例外）的圖片數")
    add("ocr_success_but_no_text_count", ocr_no_text, "OCR 成功但沒有輸出任何文字")

    if len(confidences) > 0:
        add("average_confidence", statistics.mean(confidences),
            f"有文字區域的 {len(confidences)} 張圖片，各自平均 region confidence 的平均；Confidence 不等於 Accuracy")
    else:
        add("average_confidence", None, "沒有任何輸出文字的圖片")
    if len(ocr_times) > 0:
        add("average_ocr_time_seconds", statistics.mean(ocr_times),
            f"{len(ocr_times)} 張成功圖片的 predict 時間平均（CPU，不含模型載入與 warm-up）")
    else:
        add("average_ocr_time_seconds", None, "沒有成功的 OCR 結果")

    # ---------- 審核狀態 ----------
    verified_count = 0
    pending_count = 0
    needs_recheck_count = 0
    missing_count = 0
    for review_row in review_rows:
        review_status = (review_row.get("review_status") or "").strip()
        if review_status == "verified":
            verified_count = verified_count + 1
        elif review_status == "pending":
            pending_count = pending_count + 1
        elif review_status == "needs_recheck":
            needs_recheck_count = needs_recheck_count + 1
        if (review_row.get("file_status") or "").strip() == "missing":
            missing_count = missing_count + 1
    add("verified_count", verified_count, "review_status = verified")
    add("pending_count", pending_count, "review_status = pending")
    add("needs_recheck_count", needs_recheck_count, "review_status = needs_recheck")
    add("missing_image_count", missing_count, "image_review.csv 中 file_status = missing")
    add("reviewed_ratio_percent", percent_or_none(verified_count, total_images),
        "verified 數 / 總圖片數 × 100%")

    # ---------- 可讀性分類（只算 verified） ----------
    category_counts = {}
    for category in READABILITY_CATEGORIES:
        category_counts[category] = 0
    for evaluation_row in evaluation_rows:
        category = evaluation_row.get("readability_status")
        if category in category_counts:
            category_counts[category] = category_counts[category] + 1
    for category in READABILITY_CATEGORIES:
        add(f"readability_{category}_count", category_counts[category], "verified 圖片中的數量")
        add(f"readability_{category}_ratio_percent",
            percent_or_none(category_counts[category], len(evaluation_rows)),
            "佔 verified 圖片的比例；沒有 verified 資料時為 NA")

    # ---------- NO_TEXT 誤輸出 ----------
    no_text_rows = []
    for evaluation_row in evaluation_rows:
        if evaluation_row.get("evaluation_status") == "no_text_checked":
            no_text_rows.append(evaluation_row)
    false_output_count = 0
    for evaluation_row in no_text_rows:
        if evaluation_row.get("ocr_has_text") == "yes":
            false_output_count = false_output_count + 1
    add("no_text_false_output_count", false_output_count, "NO_TEXT 圖片中 OCR 誤輸出文字的數量")
    add("no_text_false_output_ratio_percent", percent_or_none(false_output_count, len(no_text_rows)),
        "NO_TEXT 圖片中誤輸出文字的比例")

    # ---------- CLEAR 但 OCR 失敗（不可默默刪除） ----------
    failed_names = []
    for evaluation_row in evaluation_rows:
        if evaluation_row.get("evaluation_status") == "na_ocr_failed":
            failed_names.append(evaluation_row["image_id"])
    add("clear_ocr_failed_count", len(failed_names), "; ".join(failed_names))

    # ---------- CLEAR 但 Ground Truth 含 ? 或 *（D31，不可默默刪除） ----------
    invalid_gt_names = []
    for evaluation_row in evaluation_rows:
        if evaluation_row.get("evaluation_status") == "na_invalid_ground_truth":
            invalid_gt_names.append(evaluation_row["image_id"])
    add("clear_invalid_ground_truth_count", len(invalid_gt_names),
        "CLEAR 但 Ground Truth 含 ? 或 *，不計算（D31）：" + "; ".join(invalid_gt_names))

    # ---------- 正式評估 ----------
    valid_rows = []
    for evaluation_row in evaluation_rows:
        if evaluation_row.get("evaluation_status") == "evaluated":
            valid_rows.append(evaluation_row)
    add("valid_evaluation_image_count", len(valid_rows), "CLEAR + verified + OCR 成功 + N > 0")

    sum_n = 0
    sum_s = 0
    sum_d = 0
    sum_i = 0
    sum_hit = 0
    exact_count = 0
    image_cers = []
    for evaluation_row in valid_rows:
        sum_n = sum_n + evaluation_row["n_chars"]
        sum_s = sum_s + evaluation_row["substitutions"]
        sum_d = sum_d + evaluation_row["deletions"]
        sum_i = sum_i + evaluation_row["insertions"]
        sum_hit = sum_hit + evaluation_row["hit_count"]
        exact_count = exact_count + evaluation_row["exact_match"]
        image_cers.append(evaluation_row["cer_percent"])

    add("sum_N", sum_n, "正規化後 Ground Truth 字元數總和")
    add("sum_S", sum_s, "替換字元數總和")
    add("sum_D", sum_d, "漏字數總和")
    add("sum_I", sum_i, "多字數總和")
    add("sum_hit", sum_hit, "命中字元數總和（N − S − D）")
    add("exact_match_count", exact_count, "")
    add("exact_match_ratio_percent", percent_or_none(exact_count, len(valid_rows)), "")
    add("micro_cer_percent", percent_or_none(sum_s + sum_d + sum_i, sum_n), "Micro：Σ(S + D + I) / ΣN")
    add("micro_hit_rate_percent", percent_or_none(sum_hit, sum_n), "Micro：ΣHit / ΣN；不等於 1 − CER")
    if len(image_cers) > 0:
        add("macro_cer_percent", statistics.mean(image_cers), "Macro：每張有效圖片 CER 的平均")
    else:
        add("macro_cer_percent", None, "沒有有效評估圖片")

    return summary


# ============================================================
# 6. 階段入口：evaluation
# ============================================================

def run_evaluation(run_id):
    """
    階段 evaluation：讀取 OCR 結果與 image_review.csv，輸出三個評估 CSV。

    輸入：
        run_id：Run ID
    輸出：
        dict：{"verified_rows": 數量, "valid": 有效評估數, "ai_pseudo_rows": 數量}
    """
    ocr_results = load_ocr_results()
    _, review_rows = file_utils.read_csv_rows(settings.IMAGE_REVIEW_CSV)
    total_images = len(image_io.list_images())

    if len(ocr_results) == 0:
        print("[evaluation] 警告：找不到 OCR 結果，請先執行 --stage ocr")
    if len(review_rows) == 0:
        print("[evaluation] 警告：image_review.csv 不存在或是空的，請先執行 --stage ground_truth")

    verified_rows = evaluate_rows(review_rows, ocr_results, "verified", run_id)
    ai_rows = evaluate_rows(review_rows, ocr_results, "ai_pseudo", run_id)

    file_utils.write_csv_rows(OCR_EVALUATION_VERIFIED_CSV, EVALUATION_COLUMNS, verified_rows)
    file_utils.write_csv_rows(OCR_EVALUATION_AI_PSEUDO_CSV, EVALUATION_COLUMNS, ai_rows)

    summary = build_dataset_summary(run_id, total_images, ocr_results, review_rows, verified_rows)
    file_utils.write_csv_rows(DATASET_SUMMARY_CSV, SUMMARY_COLUMNS, summary)

    valid_count = 0
    for row in verified_rows:
        if row["evaluation_status"] == "evaluated":
            valid_count = valid_count + 1
        if row["evaluation_status"] == "na_invalid_ground_truth":
            print(f"[evaluation] 警告：{row['image_id']} 是 CLEAR，但 Ground Truth 含 ? 或 *，不計算（D31）")

    print(f"[evaluation] verified 圖片 {len(verified_rows)} 張，其中有效評估 {valid_count} 張")
    print(f"[evaluation] AI Pseudo 圖片 {len(ai_rows)} 張（參考用）")
    return {"verified_rows": len(verified_rows), "valid": valid_count, "ai_pseudo_rows": len(ai_rows)}
