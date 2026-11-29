"""
統計分析（FINAL_DEV_PROMPT.md 第 10 節；PROGRESS.md 的已確認決定優先）。

套用的決定：
    D15、D29：Pilot（字元尺寸）只能描述，不可推論；選樣有偏誤。
    D17：探索家族用 Detection Region Short Side（取代 Detection Region Height）。
    D20：CER 依文字方向（H／V／MIXED）分開描述。
    D22：字元尺寸分組（分析 A 用 all_boxes，分析 B 用 chinese_only）。
    D23：CER 依「辨識前是否有旋轉區域」分開描述；列出 1～2 字、沒有旋轉的直書片段。
    D31：Ground Truth 的 * 不可當成一般字元（evaluation 已處理；這裡只用 evaluation 的結果）。
    D32：分析 B 的主要分析只用 roi_type = SINGLE；包含 COMPOSITE 的結果另外列出比較。

分析單位是「圖片」：字元尺寸已在 character_stats.csv 彙整成每張圖片的中位數、最小值，
不把同一張圖片的多個字元當成多筆獨立樣本。

輸出（results/csv/）：
    analysis_dataset.csv                   每張圖片一列：分析用到的 X、Y 與分組（方便檢查）
    analysis_a_readability.csv             分析 A：各可讀性分類的 n、Median、Q1、Q3
    correlation_results.csv                分析 B：各家族的係數、Raw P、BH Q、N、group 數
    cer_by_group.csv                       CER 依文字方向（D20）、辨識前旋轉（D23）、roi_type 分開描述
    unrotated_short_vertical_regions.csv   直書圖片中 1～2 字、沒有旋轉的偵測區域（D23）
圖表（results/charts/）：分析 A 盒鬚圖、分析 B 散佈圖、混淆說明散佈圖、CER 依文字方向與旋轉的盒鬚圖。

只描述相關，不寫成因果；N < 5 填 NA；N < 30 標示「探索性結果」。
"""

import statistics

import numpy as np
from scipy import stats

from config import settings
import character_stats
import file_utils
import image_metrics
import ocr_engine
import ocr_evaluation
import roi_analysis


ANALYSIS_DATASET_CSV = settings.RESULTS_CSV_DIR / "analysis_dataset.csv"
ANALYSIS_A_CSV = settings.RESULTS_CSV_DIR / "analysis_a_readability.csv"
CORRELATION_RESULTS_CSV = settings.RESULTS_CSV_DIR / "correlation_results.csv"
CER_BY_GROUP_CSV = settings.RESULTS_CSV_DIR / "cer_by_group.csv"
UNROTATED_SHORT_VERTICAL_CSV = settings.RESULTS_CSV_DIR / "unrotated_short_vertical_regions.csv"

MIN_SAMPLE_SIZE = 5            # 規格 10.2：N < 5 → NA
EXPLORATORY_SAMPLE_SIZE = 30   # 規格 10.2：N < 30 → 標示「探索性結果」
SHORT_SEGMENT_MAX_CHARS = 2    # D23：1～2 字的直書片段

READABILITY_FOR_ANALYSIS_A = ["CLEAR", "PARTIAL", "UNREADABLE"]

# 樣本範圍（D32）
SCOPE_SINGLE = "SINGLE"
SCOPE_ALL = "SINGLE+COMPOSITE"
SAMPLE_SCOPES = [SCOPE_SINGLE, SCOPE_ALL]
SCOPE_DESCRIPTIONS = {
    SCOPE_SINGLE: "主要分析：只用 roi_type = SINGLE",
    SCOPE_ALL: "比較用：包含 COMPOSITE（COMPOSITE 的 CER 會因排序差異偏高，D32）",
}

LABEL_EXPLORATORY = "探索性結果（N < 30）"
LABEL_DESCRIPTIVE_PILOT = "描述性結果，不可推論（Pilot，D15、D29）"
LABEL_CONFOUNDING = "混淆說明（不屬於 BH 家族，P 值只供參考）"

# ---------- 變數 ----------
# 中文名稱（報告與圖表使用）
VARIABLE_LABELS = {
    "roi_sharpness": "ROI Sharpness（Laplacian Variance）",
    "roi_local_contrast_mean": "ROI Local Contrast Mean",
    "roi_noise_estimate": "ROI Noise Estimate（高頻雜訊代理值）",
    "roi_snr_db": "ROI SNR（dB）",
    "roi_height": "ROI Height（px；ROI = 整張圖，等於圖片高度）",
    "char_height_median": "Median Character Height（chinese_only，px）",
    "char_height_min": "Min Character Height（chinese_only，px）",
    "char_area_median": "Median Character Area（chinese_only，px²）",
    "char_all_boxes_height_median": "字元高度中位數（all_boxes：中文字 + 數字 + ?，px）",
    "img_sharpness": "Sharpness（全圖 Laplacian Variance）",
    "img_tenengrad": "Tenengrad（全圖）",
    "img_edge_density": "Edge Density（全圖）",
    "img_local_contrast_mean": "Local Contrast Mean（全圖）",
    "img_noise_estimate": "Noise Estimate（全圖）",
    "img_snr_db": "SNR（全圖，dB）",
    "img_fft_high_frequency_ratio": "FFT High Frequency Ratio（全圖）",
    "img_fft_spectral_centroid": "FFT Spectral Centroid（全圖）",
    "img_brightness": "Brightness（全圖）",
    "img_total_pixels": "Resolution（Total Pixels）",
    "detection_region_short_side": "Detection Region Short Side（偵測框短邊中位數，px，D17）",
    "cer_percent": "CER（%）",
    "hit_rate_percent": "Character Hit Rate（%）",
    "exact_match": "Exact Match（0／1）",
}

# 只有 Pilot 圖片有值的變數（字元尺寸）：只描述，不計算 P 值（D15）
PILOT_ONLY_VARIABLES = ["char_height_median", "char_height_min", "char_area_median",
                        "char_all_boxes_height_median"]

# 從各 CSV 讀哪一欄
ROI_COLUMNS = {
    "roi_sharpness": "sharpness_laplacian_var",
    "roi_local_contrast_mean": "local_contrast_mean",
    "roi_noise_estimate": "noise_estimate",
    "roi_snr_db": "snr_db",
    "roi_height": "roi_height",
}
IMAGE_COLUMNS = {
    "img_sharpness": "sharpness_laplacian_var",
    "img_tenengrad": "tenengrad",
    "img_edge_density": "edge_density",
    "img_local_contrast_mean": "local_contrast_mean",
    "img_noise_estimate": "noise_estimate",
    "img_snr_db": "snr_db",
    "img_fft_high_frequency_ratio": "fft_high_frequency_ratio",
    "img_fft_spectral_centroid": "fft_spectral_centroid",
    "img_brightness": "brightness",
    "img_total_pixels": "total_pixels",
}
CHARACTER_COLUMNS = {
    "char_height_median": "chinese_only_height_median",
    "char_height_min": "chinese_only_height_min",
    "char_area_median": "chinese_only_area_median",
    "char_all_boxes_height_median": "all_boxes_height_median",
}
EVALUATION_NUMBER_COLUMNS = ["n_chars", "substitutions", "deletions", "insertions",
                             "cer_percent", "hit_rate_percent", "exact_match"]

# ---------- 家族（規格 10.2） ----------
MAIN_FAMILY_X = ["roi_sharpness", "roi_local_contrast_mean", "roi_noise_estimate",
                 "char_height_median", "char_height_min", "char_area_median"]
EXPLORATORY_FAMILY_X = ["img_sharpness", "img_tenengrad", "img_edge_density", "img_local_contrast_mean",
                        "img_noise_estimate", "img_snr_db", "img_fft_high_frequency_ratio",
                        "img_fft_spectral_centroid", "img_brightness", "img_total_pixels",
                        "detection_region_short_side"]

# (家族代號, 說明, Y, 方法, X 清單)
FAMILIES = [
    ("main", "主要家族：X × CER × Spearman", "cer_percent", "spearman", MAIN_FAMILY_X),
    ("aux_hit_rate", "輔助家族：X × Character Hit Rate × Spearman", "hit_rate_percent", "spearman", MAIN_FAMILY_X),
    ("aux_pearson", "輔助家族：X × CER × Pearson", "cer_percent", "pearson", MAIN_FAMILY_X),
    ("aux_point_biserial", "輔助家族：X × Exact Match × Point-Biserial", "exact_match", "point_biserial",
     MAIN_FAMILY_X),
    ("exploratory", "探索家族：全圖指標 × CER × Spearman", "cer_percent", "spearman", EXPLORATORY_FAMILY_X),
]
METHOD_LABELS = {"spearman": "Spearman ρ", "pearson": "Pearson r", "point_biserial": "Point-Biserial r"}

# 混淆說明（規格 10.2）：字元高度 vs ROI Sharpness、ROI Height vs ROI Sharpness
CONFOUNDING_PAIRS = [("char_height_median", "roi_sharpness"), ("roi_height", "roi_sharpness")]

# 分析 A（規格 10.1）
ANALYSIS_A_METRICS = ["roi_sharpness", "roi_local_contrast_mean", "roi_noise_estimate", "roi_snr_db",
                      "roi_height", "char_all_boxes_height_median"]

# 辨識前旋轉的分類（D23）
ROTATION_LABELS = {
    "rotated": "有旋轉區域（rec_rotated_region_count ≥ 1）",
    "not_rotated": "沒有旋轉區域（有偵測區域，0 個被旋轉）",
    "no_regions": "沒有偵測到文字區域（無法旋轉）",
}
ROTATION_ORDER = ["rotated", "not_rotated", "no_regions"]
DIRECTION_ORDER = ["H", "V", "MIXED"]

DATASET_COLUMNS = (["run_id", "image_id", "group_id", "readability_status", "review_status",
                    "roi_type", "text_direction", "roi_label_na_reason", "in_pilot",
                    "evaluation_status", "ocr_status", "detected_region_count", "rec_rotated_region_count",
                    "rotation_category"]
                   + EVALUATION_NUMBER_COLUMNS + list(ROI_COLUMNS) + list(IMAGE_COLUMNS)
                   + ["detection_region_short_side"] + list(CHARACTER_COLUMNS))

ANALYSIS_A_COLUMNS = ["run_id", "sample_scope", "metric", "metric_label", "readability_status",
                      "n", "na_count", "group_count", "group_na_count",
                      "median", "q1", "q3", "min", "max", "note"]

CORRELATION_COLUMNS = ["run_id", "sample_scope", "analysis_level", "family", "family_description",
                       "x", "x_label", "y", "y_label", "method", "coefficient", "raw_p", "bh_q",
                       "bh_family_size", "bh_q_if_6_tests", "n", "group_count", "group_na_count",
                       "direction", "result_label", "na_reason", "interpretation"]

CER_BY_GROUP_COLUMNS = ["run_id", "sample_scope", "grouping", "group_value", "group_label",
                        "n", "group_count", "group_na_count", "cer_median", "cer_q1", "cer_q3",
                        "cer_min", "cer_max", "macro_cer", "micro_cer", "sum_n", "note"]

UNROTATED_COLUMNS = ["run_id", "image_id", "text_direction", "readability_status", "roi_type",
                     "in_analysis_b_single", "image_cer_percent", "region_text", "region_width_px",
                     "region_height_px", "height_to_width_ratio", "rotated_before_rec"]


# ============================================================
# 1. 讀取資料，整理成每張圖片一列
# ============================================================

def rows_by_image_id(rows):
    """
    把 CSV 的列整理成 image_id → 列。

    輸入：
        rows：list of dict
    輸出：
        dict
    """
    result = {}
    for row in rows:
        result[row.get("image_id", "")] = row
    return result


def clean_label_value(value):
    """
    人工標記欄位的值：空白或 NA 一律視為「沒有值」（None）。

    輸入：
        value：CSV 讀到的文字
    輸出：
        去掉空白的文字，或 None
    """
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text == settings.NA_VALUE:
        return None
    return text


def classify_rotation(ocr_row):
    """
    依 OCR 結果把圖片分成三類（D23）：有旋轉區域、沒有旋轉區域、沒有偵測到文字區域。

    輸入：
        ocr_row：ocr_results.csv 的一列（沒有時為 None）
    輸出：
        "rotated"、"not_rotated"、"no_regions"，或 None（OCR 失敗或旋轉紀錄 NA）
    """
    if ocr_row is None or ocr_row.get("ocr_status") != "success":
        return None
    detected_count = file_utils.parse_float(ocr_row.get("detected_region_count"))
    if detected_count is None:
        return None
    if detected_count == 0:
        return "no_regions"
    rotated_count = file_utils.parse_float(ocr_row.get("rec_rotated_region_count"))
    if rotated_count is None:
        return None
    if rotated_count >= 1:
        return "rotated"
    return "not_rotated"


def build_analysis_dataset(review_rows, evaluation_by_id, roi_by_id, metrics_by_id, ocr_by_id,
                           manifest_by_id, character_by_id):
    """
    把各個結果 CSV 合併成「每張圖片一列」的分析資料。

    規則：
        - roi_type／text_direction 只採用 roi_metrics.csv 中 status = success 且 label_na_reason 空白的值
          （C16：標記空白、值不正確或 SHA256 不同時是 NA）。
        - group_id 空白或 NA → None（報告時另計）。
        - 字元尺寸只來自 character_stats.csv（Pilot），其他圖片是 None。

    輸入：
        review_rows：image_review.csv 的列（決定圖片順序）
        其他：各 CSV 的 image_id → 列
    輸出：
        list of dict（每張圖片一列）
    """
    records = []
    for review_row in review_rows:
        image_id = review_row.get("image_id", "")
        evaluation_row = evaluation_by_id.get(image_id, {})
        roi_row = roi_by_id.get(image_id)
        metrics_row = metrics_by_id.get(image_id)
        ocr_row = ocr_by_id.get(image_id)
        manifest_row = manifest_by_id.get(image_id, {})
        character_row = character_by_id.get(image_id)

        record = {
            "image_id": image_id,
            "group_id": clean_label_value(manifest_row.get("group_id")),
            "readability_status": clean_label_value(review_row.get("readability_status")),
            "review_status": clean_label_value(review_row.get("review_status")),
            "roi_type": None,
            "text_direction": None,
            "roi_label_na_reason": "沒有 roi_metrics.csv 的結果",
            "in_pilot": "no",
            "evaluation_status": evaluation_row.get("evaluation_status"),
            "ocr_status": None,
            "detected_region_count": None,
            "rec_rotated_region_count": None,
            "rotation_category": classify_rotation(ocr_row),
        }

        for column in EVALUATION_NUMBER_COLUMNS:
            record[column] = file_utils.parse_float(evaluation_row.get(column))

        for key in ROI_COLUMNS:
            record[key] = None
        if roi_row is not None:
            record["roi_label_na_reason"] = roi_row.get("label_na_reason", "")
            if roi_row.get("status") == "success":
                for key, column in ROI_COLUMNS.items():
                    record[key] = file_utils.parse_float(roi_row.get(column))
            if roi_row.get("label_na_reason", "") == "":
                record["roi_type"] = clean_label_value(roi_row.get("roi_type"))
                record["text_direction"] = clean_label_value(roi_row.get("text_direction"))

        for key, column in IMAGE_COLUMNS.items():
            record[key] = None
            if metrics_row is not None and metrics_row.get("status") == "success":
                record[key] = file_utils.parse_float(metrics_row.get(column))

        record["detection_region_short_side"] = None
        if ocr_row is not None:
            record["ocr_status"] = ocr_row.get("ocr_status")
            record["detected_region_count"] = file_utils.parse_float(ocr_row.get("detected_region_count"))
            record["rec_rotated_region_count"] = file_utils.parse_float(ocr_row.get("rec_rotated_region_count"))
            record["detection_region_short_side"] = file_utils.parse_float(ocr_row.get("detection_region_short_side"))

        for key, column in CHARACTER_COLUMNS.items():
            record[key] = None
            if character_row is not None:
                record[key] = file_utils.parse_float(character_row.get(column))
        if character_row is not None and character_row.get("in_pilot") == "yes":
            record["in_pilot"] = "yes"

        records.append(record)
    return records


# ============================================================
# 2. 樣本選擇
# ============================================================

def matches_scope(record, scope):
    """
    圖片是否屬於這個樣本範圍（D32）。

    輸入：
        record：分析資料的一列
        scope：SCOPE_SINGLE 或 SCOPE_ALL
    輸出：
        True／False（roi_type 是 NA 的圖片兩種範圍都不納入）
    """
    if scope == SCOPE_SINGLE:
        return record["roi_type"] == "SINGLE"
    return record["roi_type"] in ("SINGLE", "COMPOSITE")


def select_analysis_a_sample(records, scope):
    """
    分析 A 的樣本：verified，且可讀性是 CLEAR、PARTIAL、UNREADABLE（規格 10.1）。

    輸入：
        records：分析資料
        scope：樣本範圍
    輸出：
        list of dict
    """
    sample = []
    for record in records:
        if record["review_status"] != "verified":
            continue
        if record["readability_status"] not in READABILITY_FOR_ANALYSIS_A:
            continue
        if not matches_scope(record, scope):
            continue
        sample.append(record)
    return sample


def select_analysis_b_sample(records, scope):
    """
    分析 B 的樣本：CLEAR、verified、OCR 成功且 N > 0（evaluation_status = evaluated，規格 10.2）。
    PARTIAL、UNREADABLE、Ground Truth 含 ? 或 * 的 CLEAR（D31）都不會是 evaluated。

    輸入：
        records：分析資料
        scope：樣本範圍
    輸出：
        list of dict
    """
    sample = []
    for record in records:
        if record["review_status"] != "verified":
            continue
        if record["readability_status"] != "CLEAR":
            continue
        if record["evaluation_status"] != "evaluated":
            continue
        if not matches_scope(record, scope):
            continue
        sample.append(record)
    return sample


def count_groups(records):
    """
    計算樣本涵蓋多少個不同的 group_id（NA 另計，規格第 10 節）。

    輸入：
        records：list of dict（需有 group_id）
    輸出：
        (不同 group 數, group_id 是 NA 的圖片數)
    """
    groups = set()
    na_count = 0
    for record in records:
        if record["group_id"] is None:
            na_count = na_count + 1
        else:
            groups.add(record["group_id"])
    return len(groups), na_count


# ============================================================
# 3. 描述統計
# ============================================================

def describe_values(values):
    """
    n、中位數、Q1、Q3、最小、最大。
    Q1／Q3 使用 numpy.percentile 的線性內插（numpy 預設方法）。

    輸入：
        values：數值清單（不含 None）
    輸出：
        dict；沒有數值時各項為 None
    """
    if len(values) == 0:
        return {"n": 0, "median": None, "q1": None, "q3": None, "min": None, "max": None}
    return {
        "n": len(values),
        "median": float(np.median(values)),
        "q1": float(np.percentile(values, 25)),
        "q3": float(np.percentile(values, 75)),
        "min": float(min(values)),
        "max": float(max(values)),
    }


def describe_cer(records):
    """
    一組圖片的 CER 描述統計，含 Macro 與 Micro（規格 8.5 的定義）。
        Macro = 每張圖片 CER 的平均
        Micro = Σ(S + D + I) / ΣN × 100%

    輸入：
        records：分析資料（都是 evaluated 的圖片）
    輸出：
        dict
    """
    cer_values = []
    sum_errors = 0.0
    sum_n = 0.0
    for record in records:
        if record["cer_percent"] is None:
            continue
        cer_values.append(record["cer_percent"])
        sum_errors = sum_errors + record["substitutions"] + record["deletions"] + record["insertions"]
        sum_n = sum_n + record["n_chars"]
    result = describe_values(cer_values)
    result["macro_cer"] = statistics.mean(cer_values) if len(cer_values) > 0 else None
    result["micro_cer"] = sum_errors / sum_n * 100.0 if sum_n > 0 else None
    result["sum_n"] = int(sum_n)
    return result


# ============================================================
# 4. 相關係數與 Benjamini–Hochberg
# ============================================================

def benjamini_hochberg(p_values):
    """
    Benjamini–Hochberg 校正（控制偽發現率）。

    做法：把 m 個 P 值由小到大排，第 k 個的 Q = P × m / k；
    再從最大的往回取「累積最小值」，讓 Q 值的順序和 P 值一致；Q 最大為 1。
    None（NA）不計入 m，對應的 Q 也是 None。

    輸入：
        p_values：P 值清單（可含 None）
    輸出：
        Q 值清單（順序和輸入相同）
    """
    indexed = []
    for index, p_value in enumerate(p_values):
        if p_value is not None:
            indexed.append((p_value, index))
    q_values = [None] * len(p_values)
    m = len(indexed)
    if m == 0:
        return q_values
    indexed.sort()
    running_min = 1.0
    for rank in range(m, 0, -1):
        p_value, index = indexed[rank - 1]
        # Q_(k) = min(Q_(k+1), P_(k) × m / k)
        value = p_value * m / rank
        if value < running_min:
            running_min = value
        q_values[index] = min(running_min, 1.0)
    return q_values


def describe_direction(coefficient):
    """
    係數的方向。

    輸入：
        coefficient：係數或 None
    輸出：
        "正"、"負"、"無（= 0）" 或 None
    """
    if coefficient is None:
        return None
    if coefficient > 0:
        return "正"
    if coefficient < 0:
        return "負"
    return "無（= 0）"


def describe_y_change(y_key, positive):
    """
    「X 較高的圖片，Y 傾向 …」的 Y 部分（中文解釋用）。

    輸入：
        y_key：Y 變數
        positive：係數是否為正
    輸出：
        字串
    """
    if y_key == "cer_percent":
        return "CER 傾向較高（錯得較多）" if positive else "CER 傾向較低（錯得較少）"
    if y_key == "hit_rate_percent":
        return "Hit Rate 傾向較高" if positive else "Hit Rate 傾向較低"
    if y_key == "exact_match":
        return "較常完全正確" if positive else "較少完全正確"
    label = VARIABLE_LABELS.get(y_key, y_key)
    return f"{label}傾向較高" if positive else f"{label}傾向較低"


def build_interpretation(x_key, y_key, method, coefficient, n, descriptive_only):
    """
    每組相關的中文解釋（只描述相關，不寫成因果）。

    輸入：
        x_key、y_key：變數
        method：方法
        coefficient：係數或 None
        n：樣本數
        descriptive_only：是否只能描述（Pilot）
    輸出：
        字串（係數為 None 時空白）
    """
    if coefficient is None:
        return ""
    if coefficient == 0:
        text = f"在這 {n} 張圖中，{VARIABLE_LABELS.get(x_key, x_key)}與 Y 沒有單調關係（係數 = 0）。"
    else:
        text = (f"在這 {n} 張圖中，{VARIABLE_LABELS.get(x_key, x_key)}較高的圖片，"
                f"{describe_y_change(y_key, coefficient > 0)}（{METHOD_LABELS[method]} = {coefficient:.3f}）。")
    text = text + "只描述相關，不代表因果。"
    if descriptive_only:
        text = text + "Pilot 不是隨機樣本，只能描述，不可推論。"
    return text


def compute_correlation(records, x_key, y_key, method, descriptive_only=False):
    """
    計算一組 X、Y 的相關（以圖片為單位）。

    規則（規格 10.2）：
        - 只用 X、Y 都不是 NA 的圖片
        - N < 5 → NA；X 或 Y 沒有變異 → NA
        - descriptive_only（Pilot 字元尺寸，D15）：只算係數，不算 P 值
        - N < 30 → 標示「探索性結果」

    方法：
        spearman：scipy.stats.spearmanr（等級相關，主要方法）
        pearson：scipy.stats.pearsonr（線性相關，輔助）
        point_biserial：scipy.stats.pointbiserialr（Y 是 0／1 的 Exact Match）

    輸入：
        records：樣本
        x_key、y_key：變數
        method：方法
        descriptive_only：是否只描述
    輸出：
        dict：n、group_count、group_na_count、coefficient、raw_p、result_label、na_reason
    """
    used = []
    for record in records:
        if record[x_key] is None or record[y_key] is None:
            continue
        used.append(record)
    group_count, group_na_count = count_groups(used)
    result = {"n": len(used), "group_count": group_count, "group_na_count": group_na_count,
              "coefficient": None, "raw_p": None, "result_label": "NA", "na_reason": ""}

    if len(used) < MIN_SAMPLE_SIZE:
        result["na_reason"] = f"N = {len(used)} < {MIN_SAMPLE_SIZE}，不計算"
        return result

    x_values = [record[x_key] for record in used]
    y_values = [record[y_key] for record in used]
    if len(set(x_values)) < 2:
        result["na_reason"] = "X 沒有變異（全部相同），不計算"
        return result
    if len(set(y_values)) < 2:
        result["na_reason"] = "Y 沒有變異（全部相同），不計算"
        return result

    if method == "spearman":
        test = stats.spearmanr(x_values, y_values)
    elif method == "pearson":
        test = stats.pearsonr(x_values, y_values)
    elif method == "point_biserial":
        # Point-Biserial：第一個參數是 0／1 的變數
        test = stats.pointbiserialr(y_values, x_values)
    else:
        raise ValueError(f"未知的方法：{method}")

    result["coefficient"] = float(test.statistic)
    if descriptive_only:
        result["result_label"] = LABEL_DESCRIPTIVE_PILOT
        result["na_reason"] = "Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）"
        return result

    result["raw_p"] = float(test.pvalue)
    if len(used) < EXPLORATORY_SAMPLE_SIZE:
        result["result_label"] = LABEL_EXPLORATORY
    else:
        result["result_label"] = ""
    return result


def build_correlation_row(run_id, scope, level, family, family_description, x_key, y_key, method, result,
                          descriptive_only):
    """
    把 compute_correlation() 的結果整理成 correlation_results.csv 的一列。

    輸入：
        run_id、scope、level、family、family_description、x_key、y_key、method：說明欄位
        result：compute_correlation() 的結果
        descriptive_only：是否只描述
    輸出：
        dict
    """
    return {
        "run_id": run_id,
        "sample_scope": scope,
        "analysis_level": level,
        "family": family,
        "family_description": family_description,
        "x": x_key,
        "x_label": VARIABLE_LABELS.get(x_key, x_key),
        "y": y_key,
        "y_label": VARIABLE_LABELS.get(y_key, y_key),
        "method": method,
        "coefficient": result["coefficient"],
        "raw_p": result["raw_p"],
        "bh_q": None,
        "bh_family_size": None,
        "bh_q_if_6_tests": None,
        "n": result["n"],
        "group_count": result["group_count"],
        "group_na_count": result["group_na_count"],
        "direction": describe_direction(result["coefficient"]),
        "result_label": result["result_label"],
        "na_reason": result["na_reason"],
        "interpretation": build_interpretation(x_key, y_key, method, result["coefficient"], result["n"],
                                               descriptive_only),
    }


def apply_bh_to_family(family_rows, family):
    """
    在一個家族內做 BH 校正，並寫回每一列。

    主要家族另外計算「照規格 6 組都算進 BH」時的 Q 值上限（bh_q_if_6_tests）：
    字元尺寸 3 組依 D15 不計算 P 值，所以用最保守的 P = 1 代入（Q 值只會更大，不會更小）。

    輸入：
        family_rows：同一家族的列（會被修改）
        family：家族代號
    輸出：無
    """
    p_values = [row["raw_p"] for row in family_rows]
    q_values = benjamini_hochberg(p_values)
    family_size = len([p for p in p_values if p is not None])
    for row, q_value in zip(family_rows, q_values):
        row["bh_q"] = q_value
        if row["raw_p"] is not None:
            row["bh_family_size"] = family_size

    if family == "main" and len(family_rows) == len(MAIN_FAMILY_X):
        conservative_p_values = []
        for row in family_rows:
            if row["x"] in PILOT_ONLY_VARIABLES and row["coefficient"] is not None:
                conservative_p_values.append(1.0)
            else:
                conservative_p_values.append(row["raw_p"])
        conservative_q_values = benjamini_hochberg(conservative_p_values)
        for row, q_value in zip(family_rows, conservative_q_values):
            if row["raw_p"] is not None:
                row["bh_q_if_6_tests"] = q_value


def group_analysis_status(sample):
    """
    判斷是否需要做 group 分析（規格 10.2）：
    樣本中有 group 包含 2 張以上圖片，且不同 group 數 ≥ 5。

    輸入：
        sample：分析 B 的樣本
    輸出：
        (是否計算, 說明文字, 有 2 張以上圖片的 group 清單)
    """
    counts = {}
    for record in sample:
        if record["group_id"] is None:
            continue
        counts[record["group_id"]] = counts.get(record["group_id"], 0) + 1
    multi_image_groups = sorted([group for group in counts if counts[group] >= 2])
    if len(multi_image_groups) == 0:
        return (False, "分析樣本中每個 group 只有 1 張圖片：group 中位數和逐張數值完全相同，不另外計算",
                multi_image_groups)
    if len(counts) < MIN_SAMPLE_SIZE:
        return False, f"不同 group 只有 {len(counts)} 個（< {MIN_SAMPLE_SIZE}），不計算", multi_image_groups
    return (True, f"{len(multi_image_groups)} 個 group 有 2 張以上圖片：{'、'.join(multi_image_groups)}",
            multi_image_groups)


def build_group_median_records(sample, keys):
    """
    每個 group 取各變數的中位數（NA 不計入；全部 NA 時為 None），當成一筆資料。
    group_id 是 NA 的圖片不納入。

    輸入：
        sample：樣本
        keys：要彙整的變數
    輸出：
        list of dict（每個 group 一列）
    """
    by_group = {}
    for record in sample:
        if record["group_id"] is None:
            continue
        by_group.setdefault(record["group_id"], []).append(record)
    group_records = []
    for group_id in sorted(by_group):
        group_record = {"group_id": group_id, "image_id": group_id}
        for key in keys:
            values = [record[key] for record in by_group[group_id] if record[key] is not None]
            group_record[key] = float(np.median(values)) if len(values) > 0 else None
        group_records.append(group_record)
    return group_records


def run_correlation_families(records, run_id):
    """
    分析 B：兩種樣本範圍 × 五個家族，加上混淆說明與 group 分析。

    輸入：
        records：分析資料
        run_id：Run ID
    輸出：
        (correlation_results 的列, 每個範圍的 group 分析說明 dict)
    """
    all_rows = []
    group_notes = {}
    for scope in SAMPLE_SCOPES:
        sample = select_analysis_b_sample(records, scope)

        # ---------- 五個家族（逐張） ----------
        for family, family_description, y_key, method, x_keys in FAMILIES:
            family_rows = []
            for x_key in x_keys:
                descriptive_only = x_key in PILOT_ONLY_VARIABLES
                result = compute_correlation(sample, x_key, y_key, method, descriptive_only)
                family_rows.append(build_correlation_row(run_id, scope, "image", family, family_description,
                                                         x_key, y_key, method, result, descriptive_only))
            apply_bh_to_family(family_rows, family)
            all_rows.extend(family_rows)

        # ---------- 混淆說明（不屬於 BH 家族） ----------
        for x_key, y_key in CONFOUNDING_PAIRS:
            descriptive_only = x_key in PILOT_ONLY_VARIABLES
            result = compute_correlation(sample, x_key, y_key, "spearman", descriptive_only)
            if not descriptive_only and result["coefficient"] is not None:
                result["result_label"] = LABEL_CONFOUNDING
            all_rows.append(build_correlation_row(run_id, scope, "image", "confounding",
                                                  "混淆說明：X × ROI Sharpness × Spearman",
                                                  x_key, y_key, "spearman", result, descriptive_only))

        # ---------- group 分析（規格 10.2） ----------
        should_run, note, _ = group_analysis_status(sample)
        group_notes[scope] = note
        if should_run:
            keys = MAIN_FAMILY_X + ["cer_percent"]
            group_records = build_group_median_records(sample, keys)
            family_rows = []
            for x_key in MAIN_FAMILY_X:
                descriptive_only = x_key in PILOT_ONLY_VARIABLES
                result = compute_correlation(group_records, x_key, "cer_percent", "spearman", descriptive_only)
                family_rows.append(build_correlation_row(run_id, scope, "group_median", "main_group_median",
                                                         "主要家族（每個 group 取中位數）", x_key, "cer_percent",
                                                         "spearman", result, descriptive_only))
            apply_bh_to_family(family_rows, "main_group_median")
            all_rows.extend(family_rows)
    return all_rows, group_notes


# ============================================================
# 5. 分析 A：影像品質與人類可讀性（只描述）
# ============================================================

def run_analysis_a(records, run_id):
    """
    分析 A（規格 10.1）：各可讀性分類的 n、Median、Q1、Q3（另附最小、最大）。
    字元高度只有 Pilot 圖片（all_boxes，D22），樣本極少時照實標示。

    輸入：
        records：分析資料
        run_id：Run ID
    輸出：
        list of dict（analysis_a_readability.csv 的列）
    """
    rows = []
    for scope in SAMPLE_SCOPES:
        sample = select_analysis_a_sample(records, scope)
        for metric in ANALYSIS_A_METRICS:
            pilot_only = metric in PILOT_ONLY_VARIABLES
            for category in READABILITY_FOR_ANALYSIS_A:
                category_records = []
                for record in sample:
                    if record["readability_status"] != category:
                        continue
                    if pilot_only and record["in_pilot"] != "yes":
                        continue
                    category_records.append(record)
                used = [record for record in category_records if record[metric] is not None]
                described = describe_values([record[metric] for record in used])
                group_count, group_na_count = count_groups(used)
                notes = []
                if pilot_only:
                    notes.append("只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29）")
                if described["n"] < MIN_SAMPLE_SIZE:
                    notes.append(f"樣本極少（n = {described['n']}）")
                na_count = len(category_records) - len(used)
                if na_count > 0:
                    notes.append(f"{na_count} 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons）")
                rows.append({
                    "run_id": run_id,
                    "sample_scope": scope,
                    "metric": metric,
                    "metric_label": VARIABLE_LABELS[metric],
                    "readability_status": category,
                    "n": described["n"],
                    "na_count": na_count,
                    "group_count": group_count,
                    "group_na_count": group_na_count,
                    "median": described["median"],
                    "q1": described["q1"],
                    "q3": described["q3"],
                    "min": described["min"],
                    "max": described["max"],
                    "note": "；".join(notes),
                })
    return rows


# ============================================================
# 6. CER 依文字方向（D20）、辨識前旋轉（D23）、roi_type（D32）分開描述
# ============================================================

def build_cer_group_row(run_id, scope, grouping, group_value, group_label, group_records, note=""):
    """
    一組圖片的 CER 描述統計列。

    輸入：
        run_id、scope、grouping、group_value、group_label：說明欄位
        group_records：這組的圖片
        note：備註
    輸出：
        dict
    """
    described = describe_cer(group_records)
    group_count, group_na_count = count_groups(group_records)
    return {
        "run_id": run_id,
        "sample_scope": scope,
        "grouping": grouping,
        "group_value": group_value,
        "group_label": group_label,
        "n": described["n"],
        "group_count": group_count,
        "group_na_count": group_na_count,
        "cer_median": described["median"],
        "cer_q1": described["q1"],
        "cer_q3": described["q3"],
        "cer_min": described["min"],
        "cer_max": described["max"],
        "macro_cer": described["macro_cer"],
        "micro_cer": described["micro_cer"],
        "sum_n": described["sum_n"],
        "note": note,
    }


def run_cer_by_group(records, run_id):
    """
    分析 B 樣本的 CER 依分組描述（只描述，不檢定）。

    分組：
        all：整個樣本
        text_direction：H／V／MIXED（D20）
        rotation：有旋轉區域／沒有旋轉區域／沒有偵測區域（D23）
        direction_rotation：文字方向 × 旋轉（看兩者重疊多少）
        roi_type：SINGLE／COMPOSITE（只在包含 COMPOSITE 的範圍，D32）

    輸入：
        records：分析資料
        run_id：Run ID
    輸出：
        list of dict（cer_by_group.csv 的列）
    """
    rows = []
    for scope in SAMPLE_SCOPES:
        sample = select_analysis_b_sample(records, scope)
        rows.append(build_cer_group_row(run_id, scope, "all", "all", "整個樣本", sample))

        for direction in DIRECTION_ORDER + [None]:
            group_records = [record for record in sample if record["text_direction"] == direction]
            if direction is None and len(group_records) == 0:
                continue
            value = direction if direction is not None else settings.NA_VALUE
            rows.append(build_cer_group_row(run_id, scope, "text_direction", value, value, group_records))

        for category in ROTATION_ORDER + [None]:
            group_records = [record for record in sample if record["rotation_category"] == category]
            if category is None and len(group_records) == 0:
                continue
            value = category if category is not None else settings.NA_VALUE
            label = ROTATION_LABELS.get(category, "旋轉紀錄 NA")
            note = ""
            if category == "no_regions":
                note = "OCR 沒有偵測到任何區域，CER = 100%（全部是漏字），和旋轉無關"
            rows.append(build_cer_group_row(run_id, scope, "rotation", value, label, group_records, note))

        for direction in DIRECTION_ORDER:
            for category in ROTATION_ORDER:
                group_records = [record for record in sample
                                 if record["text_direction"] == direction and record["rotation_category"] == category]
                rows.append(build_cer_group_row(run_id, scope, "direction_rotation", f"{direction}／{category}",
                                                f"{direction}／{ROTATION_LABELS[category]}", group_records))

        if scope == SCOPE_ALL:
            for roi_type in ["SINGLE", "COMPOSITE"]:
                group_records = [record for record in sample if record["roi_type"] == roi_type]
                note = ""
                if roi_type == "COMPOSITE":
                    note = "Ground Truth 是一塊路牌讀完再讀下一塊，和程式的整張圖排序不同，CER 會偏高（D32）"
                rows.append(build_cer_group_row(run_id, scope, "roi_type", roi_type, roi_type, group_records, note))
    return rows


def find_unrotated_short_vertical_regions(records, ocr_by_id, run_id):
    """
    列出直書（text_direction = V）圖片中，辨識文字 1～2 字、而且辨識前「沒有」被旋轉的偵測區域（D23）。

    PaddleX 只在裁切圖「高 / 寬 ≥ 1.5」時旋轉；短的直書片段可能低於門檻，被當成橫書辨識。
    這裡依「整張圖的 text_direction = V」判斷，不是逐區域確認方向，所以是候選清單。
    MIXED 圖片無法知道哪個區域是直書，不列入。

    輸入：
        records：分析資料
        ocr_by_id：load_ocr_results() 的結果（每列有 regions）
        run_id：Run ID
    輸出：
        list of dict（unrotated_short_vertical_regions.csv 的列）
    """
    single_sample_ids = set(record["image_id"] for record in select_analysis_b_sample(records, SCOPE_SINGLE))
    rows = []
    for record in records:
        if record["text_direction"] != "V":
            continue
        ocr_row = ocr_by_id.get(record["image_id"])
        if ocr_row is None or ocr_row.get("ocr_status") != "success":
            continue
        for region in ocr_row.get("regions", []):
            text = ocr_evaluation.normalize_text(region.get("text", ""))
            if len(text) < 1 or len(text) > SHORT_SEGMENT_MAX_CHARS:
                continue
            if region.get("rotated_before_rec") is not False:
                continue
            size = ocr_engine.compute_region_size(region["polygon"])
            ratio = None
            if size["width"] is not None and size["width"] > 0:
                ratio = size["height"] / size["width"]
            rows.append({
                "run_id": run_id,
                "image_id": record["image_id"],
                "text_direction": record["text_direction"],
                "readability_status": record["readability_status"],
                "roi_type": record["roi_type"],
                "in_analysis_b_single": "yes" if record["image_id"] in single_sample_ids else "no",
                "image_cer_percent": record["cer_percent"],
                "region_text": region.get("text", ""),
                "region_width_px": size["width"],
                "region_height_px": size["height"],
                "height_to_width_ratio": ratio,
                "rotated_before_rec": "no",
            })
    return rows


# ============================================================
# 7. 圖表（results/charts/）
# ============================================================

# 顏色：資料視覺化參考色盤的前兩個類別色（藍、橘）＋中性文字色
COLOR_SINGLE = "#2a78d6"
COLOR_COMPOSITE = "#eb6834"
COLOR_TEXT_PRIMARY = "#0b0b0b"
COLOR_TEXT_SECONDARY = "#52514e"
COLOR_GRID = "#e4e3df"
COLOR_TREND = "#8a8984"
COLOR_SURFACE = "#fcfcfb"

# 圖表字型（依序找第一個已安裝的；Windows 是 Microsoft JhengHei）
CHINESE_FONT_CANDIDATES = ["Microsoft JhengHei", "Noto Sans CJK TC", "PingFang TC", "Heiti TC"]


def setup_matplotlib():
    """
    設定 matplotlib：不開視窗（Agg）、使用可以顯示繁體中文的字型。

    輸入：無
    輸出：pyplot 模組
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as pyplot
    from matplotlib import font_manager

    # 只放「這台電腦真的有」的中文字型，避免 matplotlib 對找不到的字型一直印警告
    installed_names = set(font.name for font in font_manager.fontManager.ttflist)
    font_families = []
    for name in CHINESE_FONT_CANDIDATES:
        if name in installed_names:
            font_families.append(name)
    if len(font_families) == 0:
        print("[correlation] 提醒：找不到繁體中文字型，圖表中的中文可能無法顯示")
    matplotlib.rcParams["font.family"] = font_families + ["sans-serif"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["axes.edgecolor"] = COLOR_GRID
    matplotlib.rcParams["axes.labelcolor"] = COLOR_TEXT_PRIMARY
    matplotlib.rcParams["xtick.color"] = COLOR_TEXT_SECONDARY
    matplotlib.rcParams["ytick.color"] = COLOR_TEXT_SECONDARY
    matplotlib.rcParams["figure.facecolor"] = COLOR_SURFACE
    matplotlib.rcParams["axes.facecolor"] = COLOR_SURFACE
    return pyplot


def format_chart_number(value, digits=3):
    """
    圖表標題用的數字格式；None 顯示 NA。

    輸入：
        value：數值或 None
        digits：小數位數
    輸出：
        字串
    """
    if value is None:
        return settings.NA_VALUE
    return f"{value:.{digits}f}"


def save_figure(pyplot, figure, file_name):
    """
    存檔並關閉圖表。PNG 不寫入軟體版本以外的中繼資料，重跑時內容一致。

    輸入：
        pyplot：pyplot 模組
        figure：圖表
        file_name：檔名
    輸出：
        存檔路徑
    """
    settings.CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    path = settings.CHARTS_DIR / file_name
    figure.savefig(path, dpi=120, bbox_inches="tight", metadata={"Software": None})
    pyplot.close(figure)
    return path


def style_axes(axes):
    """
    座標軸樣式：淡格線、去掉上方與右方邊框。

    輸入：
        axes：matplotlib Axes
    輸出：無
    """
    axes.grid(True, color=COLOR_GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.spines["top"].set_visible(False)
    axes.spines["right"].set_visible(False)


def draw_box_plot(pyplot, groups, title, subtitle, y_label, file_name):
    """
    盒鬚圖，並把每張圖片畫成一個點（樣本少時看得到每個值）。
    點的水平位置用固定亂數種子微調，重跑時位置相同。

    輸入：
        pyplot：pyplot 模組
        groups：list of (標籤, 數值清單)
        title、subtitle、y_label：文字
        file_name：檔名
    輸出：
        存檔路徑
    """
    figure, axes = pyplot.subplots(figsize=(7.2, 4.6))
    labels = [f"{label}\n(n = {len(values)})" for label, values in groups]
    positions = list(range(1, len(groups) + 1))
    box_data = [values if len(values) > 0 else [np.nan] for _, values in groups]
    axes.boxplot(box_data, positions=positions, widths=0.45, showfliers=False,
                 medianprops={"color": COLOR_TEXT_PRIMARY, "linewidth": 2},
                 boxprops={"color": COLOR_TEXT_SECONDARY, "linewidth": 1},
                 whiskerprops={"color": COLOR_TEXT_SECONDARY, "linewidth": 1},
                 capprops={"color": COLOR_TEXT_SECONDARY, "linewidth": 1})
    random_generator = np.random.default_rng(0)
    for position, (_, values) in zip(positions, groups):
        if len(values) == 0:
            continue
        offsets = random_generator.uniform(-0.12, 0.12, len(values))
        axes.scatter([position + offset for offset in offsets], values, s=28, color=COLOR_SINGLE,
                     alpha=0.75, edgecolors=COLOR_SURFACE, linewidths=0.8, zorder=3)
    axes.set_xticks(positions)
    axes.set_xticklabels(labels)
    axes.set_ylabel(y_label)
    style_axes(axes)
    figure.suptitle(title, x=0.01, ha="left", fontsize=12, color=COLOR_TEXT_PRIMARY)
    axes.set_title(subtitle, loc="left", fontsize=8.5, color=COLOR_TEXT_SECONDARY)
    return save_figure(pyplot, figure, file_name)


def draw_scatter(pyplot, points, x_label, y_label, title, info_text, file_name, label_points=False,
                 composite_points=None):
    """
    散佈圖：每張圖片一個點；虛線是最小平方直線，只供視覺參考。

    輸入：
        pyplot：pyplot 模組
        points：list of (x, y, image_id)（SINGLE）
        x_label、y_label、title、info_text：文字（info_text 放 N、group 數、ρ、Q、資料來源）
        file_name：檔名
        label_points：是否在點旁標出圖片名稱（樣本很少時）
        composite_points：COMPOSITE 的點（另一種顏色；None 表示不畫）
    輸出：
        存檔路徑
    """
    figure, axes = pyplot.subplots(figsize=(7.2, 4.8))
    x_values = [point[0] for point in points]
    y_values = [point[1] for point in points]
    axes.scatter(x_values, y_values, s=34, color=COLOR_SINGLE, alpha=0.8, edgecolors=COLOR_SURFACE,
                 linewidths=1.0, zorder=3, label="SINGLE")
    if composite_points:
        axes.scatter([point[0] for point in composite_points], [point[1] for point in composite_points],
                     s=34, color=COLOR_COMPOSITE, alpha=0.85, edgecolors=COLOR_SURFACE, linewidths=1.0,
                     zorder=3, marker="D", label="COMPOSITE（比較用）")
    if len(points) >= 2 and len(set(x_values)) >= 2:
        slope, intercept = np.polyfit(x_values, y_values, 1)
        line_x = np.array([min(x_values), max(x_values)])
        axes.plot(line_x, slope * line_x + intercept, linestyle="--", linewidth=1.5, color=COLOR_TREND,
                  label="最小平方直線（僅供視覺參考）", zorder=2)
    if label_points and len(points) > 0:
        # 靠得很近的點，名稱往上錯開，避免文字重疊
        x_range = (max(x_values) - min(x_values)) or 1.0
        y_range = (max(y_values) - min(y_values)) or 1.0
        placed = []
        for x_value, y_value, image_id in sorted(points):
            nearby_count = 0
            for placed_x, placed_y in placed:
                if abs(placed_x - x_value) < 0.08 * x_range and abs(placed_y - y_value) < 0.05 * y_range:
                    nearby_count = nearby_count + 1
            placed.append((x_value, y_value))
            # 錯開的名稱用細線連回自己的點
            arrow = None
            if nearby_count > 0:
                arrow = {"arrowstyle": "-", "color": COLOR_TREND, "linewidth": 0.6}
            axes.annotate(image_id.replace(".png", ""), (x_value, y_value), textcoords="offset points",
                          xytext=(5, 4 + 11 * nearby_count), fontsize=7.5, color=COLOR_TEXT_SECONDARY,
                          arrowprops=arrow)
    axes.set_xlabel(x_label)
    axes.set_ylabel(y_label)
    style_axes(axes)
    axes.legend(loc="best", fontsize=8, frameon=False)
    figure.suptitle(title, x=0.01, ha="left", fontsize=12, color=COLOR_TEXT_PRIMARY)
    axes.set_title(info_text, loc="left", fontsize=8.5, color=COLOR_TEXT_SECONDARY)
    return save_figure(pyplot, figure, file_name)


def find_correlation_row(correlation_rows, scope, family, x_key, y_key):
    """
    在 correlation_results 的列中找出一列。

    輸入：
        correlation_rows：列
        scope、family、x_key、y_key：條件
    輸出：
        dict 或 None
    """
    for row in correlation_rows:
        if (row["sample_scope"] == scope and row["family"] == family and row["analysis_level"] == "image"
                and row["x"] == x_key and row["y"] == y_key):
            return row
    return None


def build_info_text(row, coefficient_name):
    """
    散佈圖副標題：N、group 數、係數、Q 值、資料來源。

    輸入：
        row：correlation_results 的一列
        coefficient_name：係數名稱
    輸出：
        字串
    """
    text = (f"N = {row['n']}｜group 數 = {row['group_count']}｜{coefficient_name} = "
            f"{format_chart_number(row['coefficient'])}｜")
    if row["x"] in PILOT_ONLY_VARIABLES:
        text = text + "Q：不計算（Pilot，描述性，不可推論）"
    elif row["result_label"] == LABEL_CONFOUNDING:
        text = text + f"Raw P = {format_chart_number(row['raw_p'])}（不屬於 BH 家族）"
    else:
        text = text + f"BH Q = {format_chart_number(row['bh_q'])}"
    return text + "｜資料來源：Verified（SINGLE）"


def draw_all_charts(records, correlation_rows):
    """
    產生 Phase 3 的全部圖表（只用主要樣本 SINGLE）。

    輸入：
        records：分析資料
        correlation_rows：correlation_results 的列
    輸出：
        list：圖表檔名
    """
    pyplot = setup_matplotlib()
    file_names = []

    # ---------- 分析 A：盒鬚圖 ----------
    sample_a = select_analysis_a_sample(records, SCOPE_SINGLE)
    for metric in ANALYSIS_A_METRICS:
        pilot_only = metric in PILOT_ONLY_VARIABLES
        groups = []
        for category in READABILITY_FOR_ANALYSIS_A:
            values = []
            for record in sample_a:
                if record["readability_status"] != category or record[metric] is None:
                    continue
                if pilot_only and record["in_pilot"] != "yes":
                    continue
                values.append(record[metric])
            groups.append((category, values))
        subtitle = "分析 A（只描述）｜樣本：verified、roi_type = SINGLE｜資料來源：Verified"
        if pilot_only:
            subtitle = subtitle + "｜只有 Pilot，描述性，不可推論"
        path = draw_box_plot(pyplot, groups, f"{VARIABLE_LABELS[metric]} 依可讀性分類", subtitle,
                             VARIABLE_LABELS[metric], f"analysis_a_{metric}.png")
        file_names.append(path.name)

    # ---------- 分析 B：主要家族散佈圖 ----------
    sample_b = select_analysis_b_sample(records, SCOPE_SINGLE)
    for x_key in MAIN_FAMILY_X:
        row = find_correlation_row(correlation_rows, SCOPE_SINGLE, "main", x_key, "cer_percent")
        points = [(record[x_key], record["cer_percent"], record["image_id"]) for record in sample_b
                  if record[x_key] is not None and record["cer_percent"] is not None]
        path = draw_scatter(pyplot, points, VARIABLE_LABELS[x_key], VARIABLE_LABELS["cer_percent"],
                            f"{VARIABLE_LABELS[x_key]} vs CER", build_info_text(row, "Spearman ρ"),
                            f"analysis_b_{x_key}_vs_cer.png", label_points=x_key in PILOT_ONLY_VARIABLES)
        file_names.append(path.name)

    # ---------- 混淆說明 ----------
    for x_key, y_key in CONFOUNDING_PAIRS:
        row = find_correlation_row(correlation_rows, SCOPE_SINGLE, "confounding", x_key, y_key)
        points = [(record[x_key], record[y_key], record["image_id"]) for record in sample_b
                  if record[x_key] is not None and record[y_key] is not None]
        path = draw_scatter(pyplot, points, VARIABLE_LABELS[x_key], VARIABLE_LABELS[y_key],
                            f"混淆說明：{VARIABLE_LABELS[x_key]} vs {VARIABLE_LABELS[y_key]}",
                            build_info_text(row, "Spearman ρ"), f"confounding_{x_key}_vs_{y_key}.png",
                            label_points=x_key in PILOT_ONLY_VARIABLES)
        file_names.append(path.name)

    # ---------- D20：CER 依文字方向 ----------
    groups = []
    for direction in DIRECTION_ORDER:
        groups.append((direction, [record["cer_percent"] for record in sample_b
                                   if record["text_direction"] == direction]))
    path = draw_box_plot(pyplot, groups, "CER 依文字方向（D20）",
                         "只描述｜樣本：CLEAR、verified、evaluated、roi_type = SINGLE｜資料來源：Verified",
                         VARIABLE_LABELS["cer_percent"], "cer_by_text_direction.png")
    file_names.append(path.name)

    # ---------- D23：CER 依辨識前旋轉 ----------
    groups = []
    short_labels = {"rotated": "有旋轉區域", "not_rotated": "沒有旋轉區域", "no_regions": "沒有偵測區域"}
    for category in ROTATION_ORDER:
        groups.append((short_labels[category], [record["cer_percent"] for record in sample_b
                                                if record["rotation_category"] == category]))
    path = draw_box_plot(pyplot, groups, "CER 依辨識前是否有旋轉區域（D23）",
                         "只描述；旋轉與直書高度重疊，不可推論旋轉造成錯誤｜樣本：SINGLE｜資料來源：Verified",
                         VARIABLE_LABELS["cer_percent"], "cer_by_rotation.png")
    file_names.append(path.name)
    return file_names


# ============================================================
# 8. 階段入口：correlation
# ============================================================

def run_correlation(run_id):
    """
    階段 correlation：讀取 evaluation、roi_analysis、image_analysis、ocr 的結果，輸出 Phase 3 的 CSV 與圖表。

    輸入：
        run_id：Run ID
    輸出：
        dict：各輸出的數量與樣本數
    """
    _, review_rows = file_utils.read_csv_rows(settings.IMAGE_REVIEW_CSV)
    _, evaluation_rows = file_utils.read_csv_rows(ocr_evaluation.OCR_EVALUATION_VERIFIED_CSV)
    _, roi_rows = file_utils.read_csv_rows(roi_analysis.ROI_METRICS_CSV)
    _, metric_rows = file_utils.read_csv_rows(image_metrics.IMAGE_METRICS_CSV)
    _, manifest_rows = file_utils.read_csv_rows(settings.IMAGE_MANIFEST_CSV)
    _, character_rows = file_utils.read_csv_rows(character_stats.CHARACTER_STATS_CSV)
    ocr_by_id = ocr_evaluation.load_ocr_results()

    missing = []
    for name, rows in [("ocr_evaluation_verified.csv（--stage evaluation）", evaluation_rows),
                       ("roi_metrics.csv（--stage roi_analysis）", roi_rows),
                       ("image_metrics.csv（--stage image_analysis）", metric_rows),
                       ("ocr_results.csv（--stage ocr）", list(ocr_by_id.values()))]:
        if len(rows) == 0:
            missing.append(name)
    if len(missing) > 0:
        print(f"[correlation] 缺少輸入，請先執行：{'、'.join(missing)}")
        return {"status": "missing_input", "missing": missing}

    records = build_analysis_dataset(review_rows, rows_by_image_id(evaluation_rows), rows_by_image_id(roi_rows),
                                     rows_by_image_id(metric_rows), ocr_by_id, rows_by_image_id(manifest_rows),
                                     rows_by_image_id(character_rows))
    dataset_rows = []
    for record in records:
        row = dict(record)
        row["run_id"] = run_id
        dataset_rows.append(row)
    file_utils.write_csv_rows(ANALYSIS_DATASET_CSV, DATASET_COLUMNS, dataset_rows)

    unlabeled = [record["image_id"] for record in records if record["roi_type"] is None]
    if len(unlabeled) > 0:
        print(f"[correlation] 提醒：{len(unlabeled)} 張圖片的 roi_type 是 NA，不納入任何樣本："
              f"{'、'.join(unlabeled)}")

    analysis_a_rows = run_analysis_a(records, run_id)
    file_utils.write_csv_rows(ANALYSIS_A_CSV, ANALYSIS_A_COLUMNS, analysis_a_rows)

    correlation_rows, group_notes = run_correlation_families(records, run_id)
    file_utils.write_csv_rows(CORRELATION_RESULTS_CSV, CORRELATION_COLUMNS, correlation_rows)

    cer_group_rows = run_cer_by_group(records, run_id)
    file_utils.write_csv_rows(CER_BY_GROUP_CSV, CER_BY_GROUP_COLUMNS, cer_group_rows)

    unrotated_rows = find_unrotated_short_vertical_regions(records, ocr_by_id, run_id)
    file_utils.write_csv_rows(UNROTATED_SHORT_VERTICAL_CSV, UNROTATED_COLUMNS, unrotated_rows)

    chart_names = draw_all_charts(records, correlation_rows)

    sample_sizes = {}
    for scope in SAMPLE_SCOPES:
        sample_sizes[f"analysis_a_{scope}"] = len(select_analysis_a_sample(records, scope))
        sample_sizes[f"analysis_b_{scope}"] = len(select_analysis_b_sample(records, scope))
    na_correlations = len([row for row in correlation_rows if row["coefficient"] is None])
    print(f"[correlation] 樣本數：{sample_sizes}")
    print(f"[correlation] 相關結果 {len(correlation_rows)} 列（係數為 NA：{na_correlations} 列）；"
          f"group 分析：{group_notes}")
    print(f"[correlation] 直書 1～2 字未旋轉的區域：{len(unrotated_rows)} 個；圖表 {len(chart_names)} 張")
    return {"sample_sizes": sample_sizes, "correlation_rows": len(correlation_rows),
            "na_correlation_rows": na_correlations, "group_analysis": group_notes,
            "unrotated_short_vertical_regions": len(unrotated_rows), "charts": len(chart_names)}
