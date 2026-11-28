"""
ROI 品質分析（FINAL_DEV_PROMPT.md 第 9.4 節 + PROGRESS.md D9、D19）。

依 PROGRESS.md D9：本專案不框選 ROI，ROI 一律等於整張裁切圖。
所以這個階段：
    1. 讀取 sign_roi.csv（roi_type、text_direction 由使用者填寫）
    2. 用 image_io 讀圖，「裁切」整張圖（ROI 範圍 = 0, 0, 寬, 高），不縮放
    3. 用和全圖相同的函式（image_metrics.compute_quality_metrics）計算第 5 節全部指標（不含 5.1 基本資訊）
    4. 輸出 results/csv/roi_metrics.csv

因為 ROI = 整張圖，ROI 指標的數值會和 image_metrics.csv 的全圖指標相同；
這個檔案的用途是把 roi_type、text_direction 和指標放在一起，Phase 3 直接讀取。

標記的檢查（不修改 sign_roi.csv，只在輸出中寫 NA 與原因）：
    - roi_type、text_direction 空白 → NA（尚未填寫）
    - 填了不允許的值 → NA（值不正確）
    - sign_roi.csv 記錄的 SHA256 和目前圖片不同 → 兩個標記都 NA（圖片改變過，標記可能過期）
"""

from config import settings
import file_utils
import image_io
import image_metrics
import sign_roi


ROI_METRICS_CSV = settings.RESULTS_CSV_DIR / "roi_metrics.csv"

ROI_METRICS_COLUMNS = (
    ["run_id", "computed_in_run_id", "image_id", "sha256", "status", "error_message",
     "roi_type", "text_direction", "label_na_reason",
     "roi_definition", "roi_x_min", "roi_y_min", "roi_x_max", "roi_y_max",
     "roi_width", "roi_height", "roi_area"]
    + image_metrics.QUALITY_METRIC_COLUMNS
    + ["na_reasons"]
)

# ROI 的定義（PROGRESS.md D9）
ROI_DEFINITION = "whole_image"


def clean_label(row, field_name, reasons):
    """
    取出 sign_roi.csv 的一個人工標記；空白或值不正確時回傳 None，並把原因加進 reasons。

    輸入：
        row：sign_roi.csv 的一列
        field_name："roi_type" 或 "text_direction"
        reasons：list，NA 原因會附加在這裡
    輸出：
        允許的值（例如 "SINGLE"），或 None
    """
    value = row.get(field_name, "").strip()
    allowed = sign_roi.VALID_VALUES[field_name]
    if value == "":
        reasons.append(f"{field_name} 尚未填寫")
        return None
    if value not in allowed:
        reasons.append(f"{field_name} = {value!r} 不是 {'／'.join(allowed)}")
        return None
    return value


def get_roi_box(image):
    """
    取得 ROI 範圍。依 PROGRESS.md D9，ROI 一律等於整張圖。

    輸入：
        image：image_io 讀出的影像陣列
    輸出：
        (x_min, y_min, x_max, y_max)：x_min、y_min 含，x_max、y_max 不含
    """
    height, width = image.shape[:2]
    return (0, 0, width, height)


def crop_roi(image, roi_box):
    """
    從原始陣列裁切 ROI（不縮放、不做任何處理）。

    輸入：
        image：影像陣列
        roi_box：(x_min, y_min, x_max, y_max)
    輸出：
        裁切後的影像陣列
    """
    x_min, y_min, x_max, y_max = roi_box
    return image[y_min:y_max, x_min:x_max]


def analyze_one_roi(sign_roi_row, image_path, run_id):
    """
    計算一張圖片的 ROI 指標。

    輸入：
        sign_roi_row：sign_roi.csv 的一列
        image_path：圖片路徑
        run_id：Run ID
    輸出：
        dict：roi_metrics.csv 的一列
    """
    read_result = image_io.read_image(image_path)
    image = read_result["image"]

    reasons = []
    roi_type = clean_label(sign_roi_row, "roi_type", reasons)
    text_direction = clean_label(sign_roi_row, "text_direction", reasons)
    if sign_roi_row.get("sha256", "") != read_result["sha256"]:
        reasons.append("圖片 SHA256 與 sign_roi.csv 記錄不同，標記可能過期")
        roi_type = None
        text_direction = None

    roi_box = get_roi_box(image)
    roi_image = crop_roi(image, roi_box)
    metrics, na_reasons = image_metrics.compute_quality_metrics(roi_image)

    roi_width = roi_box[2] - roi_box[0]
    roi_height = roi_box[3] - roi_box[1]
    row = {
        "run_id": run_id,
        "computed_in_run_id": run_id,
        "image_id": sign_roi_row.get("image_id", ""),
        "sha256": read_result["sha256"],
        "status": "success",
        "error_message": "",
        "roi_type": roi_type,
        "text_direction": text_direction,
        "label_na_reason": "；".join(reasons),
        "roi_definition": ROI_DEFINITION,
        "roi_x_min": roi_box[0],
        "roi_y_min": roi_box[1],
        "roi_x_max": roi_box[2],
        "roi_y_max": roi_box[3],
        "roi_width": roi_width,
        "roi_height": roi_height,
        "roi_area": roi_width * roi_height,     # 面積 = 寬 × 高
        "na_reasons": image_metrics.format_na_reasons(na_reasons),
    }
    row.update(metrics)
    return row


def count_values(rows, field_name):
    """
    計算某個欄位各個值出現幾次（None 算成 NA）。

    輸入：
        rows：列的清單
        field_name：欄位名稱
    輸出：
        dict：值 → 次數
    """
    counts = {}
    for row in rows:
        value = row.get(field_name)
        if value is None:
            value = settings.NA_VALUE
        counts[value] = counts.get(value, 0) + 1
    return counts


def run_roi_analysis(run_id, sign_roi_csv=None, output_csv=None):
    """
    階段 roi_analysis：依 sign_roi.csv 計算每張圖片的 ROI 指標，輸出 roi_metrics.csv。
    單張圖片失敗不中斷，錯誤寫入 error_log.csv。

    輸入：
        run_id：Run ID
        sign_roi_csv：sign_roi.csv 路徑；None 時使用 settings.SIGN_ROI_CSV（測試時可指定）
        output_csv：輸出路徑；None 時使用 results/csv/roi_metrics.csv（測試時可指定）
    輸出：
        dict：成功數、失敗數、roi_type 與 text_direction 的數量
    """
    if sign_roi_csv is None:
        sign_roi_csv = settings.SIGN_ROI_CSV
    if output_csv is None:
        output_csv = ROI_METRICS_CSV

    _, sign_roi_rows = file_utils.read_csv_rows(sign_roi_csv)
    if len(sign_roi_rows) == 0:
        print(f"[roi_analysis] {sign_roi_csv} 不存在或是空的，沒有可分析的 ROI")

    rows = []
    success_count = 0
    failed_count = 0
    total = len(sign_roi_rows)
    for index, sign_roi_row in enumerate(sign_roi_rows, start=1):
        image_id = sign_roi_row.get("image_id", "")
        image_path = image_io.image_id_to_path(image_id)
        try:
            if not image_path.exists():
                raise FileNotFoundError("data/raw_images/ 找不到這張圖片")
            row = analyze_one_roi(sign_roi_row, image_path, run_id)
            success_count = success_count + 1
            print(f"[roi_analysis] {index}/{total} {image_id} 完成")
        except Exception as error:
            failed_count = failed_count + 1
            file_utils.log_error(run_id, image_id, "roi_analysis", error)
            print(f"[roi_analysis] {index}/{total} {image_id} 失敗：{error}")
            row = {"run_id": run_id, "computed_in_run_id": run_id, "image_id": image_id,
                   "status": "failed", "error_message": str(error), "roi_definition": ROI_DEFINITION,
                   "label_na_reason": "讀圖或計算失敗", "na_reasons": "讀圖或計算失敗，全部指標為 NA"}
        rows.append(row)

    file_utils.write_csv_rows(output_csv, ROI_METRICS_COLUMNS, rows)

    roi_type_counts = count_values(rows, "roi_type")
    direction_counts = count_values(rows, "text_direction")
    print(f"[roi_analysis] 成功 {success_count}，失敗 {failed_count}")
    print(f"[roi_analysis] roi_type：{roi_type_counts}；text_direction：{direction_counts}")
    print(f"[roi_analysis] 輸出：{output_csv}")
    return {"success": success_count, "failed": failed_count,
            "roi_type_counts": roi_type_counts, "text_direction_counts": direction_counts}
