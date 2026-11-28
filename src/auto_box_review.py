"""
字元框自動草稿的人工修正量統計（PROGRESS.md D25；Phase 3 報告使用）。

使用者檢查完成後，比較「自動產生時的座標（auto_x_min 等四欄）」與「最終 verified 的座標」：
    - 每個字：寬度差、高度差（最終 − 自動，px）、四條邊的位移、IoU（交集面積 / 聯集面積）
    - verified 框中 auto_draft（沒改過）／auto_edited（改過）／manual（手動畫的）各佔多少

輸入：
    data/annotations/character_boxes.csv
輸出：
    results/csv/auto_box_review_boxes.csv    每個「自動產生、已 verified」的框一列
    results/csv/auto_box_review_summary.csv  彙整（各 annotation_method 的數量與比例、差異的描述統計）

規則：
    - 只用 box_status = verified、SHA256 和目前圖片相同、座標合理的框（和 character_stats.py 相同）。
    - 被使用者刪除的自動框不會留在 CSV，所以無法統計；刪掉後重畫的框算 manual。
    - Pilot 有選樣偏誤（PROGRESS.md D15），這些數字只描述這次 Pilot 的修正量，不代表其他圖片。
"""

import statistics

from config import settings
import character_annotation
import file_utils
import image_io


AUTO_BOX_REVIEW_BOXES_CSV = settings.RESULTS_CSV_DIR / "auto_box_review_boxes.csv"
AUTO_BOX_REVIEW_SUMMARY_CSV = settings.RESULTS_CSV_DIR / "auto_box_review_summary.csv"

BOX_COLUMNS = ["run_id", "image_id", "char_index", "char_text", "annotation_method", "confidence_flag",
               "auto_x_min", "auto_y_min", "auto_x_max", "auto_y_max",
               "final_x_min", "final_y_min", "final_x_max", "final_y_max",
               "auto_width_px", "final_width_px", "width_diff_px",
               "auto_height_px", "final_height_px", "height_diff_px",
               "left_shift_px", "top_shift_px", "right_shift_px", "bottom_shift_px", "iou"]

SUMMARY_COLUMNS = ["run_id", "group", "item", "value", "note"]


def compute_iou(box_a, box_b):
    """
    兩個框的 IoU（Intersection over Union，交集面積 / 聯集面積）。完全相同 = 1，沒有重疊 = 0。

    輸入：
        box_a、box_b：(x_min, y_min, x_max, y_max)，max 不含
    輸出：
        0～1 的 float
    """
    # 交集的寬、高 = 較小的右（下）邊 − 較大的左（上）邊；沒有重疊時為 0
    intersection_width = max(0, min(box_a[2], box_b[2]) - max(box_a[0], box_b[0]))
    intersection_height = max(0, min(box_a[3], box_b[3]) - max(box_a[1], box_b[1]))
    intersection = intersection_width * intersection_height
    area_a = (box_a[2] - box_a[0]) * (box_a[3] - box_a[1])
    area_b = (box_b[2] - box_b[0]) * (box_b[3] - box_b[1])
    # 聯集面積 = 兩個面積相加 − 交集
    union = area_a + area_b - intersection
    if union <= 0:
        return None
    return intersection / union


def compare_auto_and_final(box):
    """
    比較一個自動框的原始座標與最終座標。

    輸入：
        box：character_annotation.rows_to_boxes() 的框（必須有 auto_x_min 等四欄）
    輸出：
        dict：寬度差、高度差、四條邊的位移（最終 − 自動）、IoU
    """
    auto_box = (box["auto_x_min"], box["auto_y_min"], box["auto_x_max"], box["auto_y_max"])
    final_box = (box["x_min"], box["y_min"], box["x_max"], box["y_max"])
    auto_width = auto_box[2] - auto_box[0]
    auto_height = auto_box[3] - auto_box[1]
    final_width = final_box[2] - final_box[0]
    final_height = final_box[3] - final_box[1]
    return {
        "auto_width_px": auto_width,
        "final_width_px": final_width,
        "width_diff_px": final_width - auto_width,        # 正值 = 使用者把框加寬
        "auto_height_px": auto_height,
        "final_height_px": final_height,
        "height_diff_px": final_height - auto_height,     # 正值 = 使用者把框加高
        "left_shift_px": final_box[0] - auto_box[0],      # 正值 = 左邊往右移
        "top_shift_px": final_box[1] - auto_box[1],       # 正值 = 上邊往下移
        "right_shift_px": final_box[2] - auto_box[2],     # 正值 = 右邊往右移
        "bottom_shift_px": final_box[3] - auto_box[3],    # 正值 = 下邊往下移
        "iou": compute_iou(auto_box, final_box),
    }


def has_auto_coordinates(box):
    """
    判斷框是否有完整的自動座標。

    輸入：
        box：框（dict）
    輸出：
        True／False
    """
    for name in character_annotation.AUTO_COORDINATE_NAMES:
        if box.get(name) is None:
            return False
    return True


def describe_values(values):
    """
    一組數值的描述統計（沒有數值時全部 None）。

    輸入：
        values：list of 數值
    輸出：
        dict：n、mean、median、min、max
    """
    if len(values) == 0:
        return {"n": 0, "mean": None, "median": None, "min": None, "max": None}
    return {"n": len(values), "mean": statistics.mean(values), "median": statistics.median(values),
            "min": min(values), "max": max(values)}


def collect_usable_boxes(box_rows, image_info):
    """
    從 character_boxes.csv 取出可以統計的 verified 框（SHA256 相同、座標合理）。

    輸入：
        box_rows：CSV 的全部列
        image_info：dict，image_id → (sha256, 寬, 高)；讀不到的圖片不在裡面
    輸出：
        (usable, counts)
        usable：list of (image_id, box)
        counts：dict：draft_by_method（還是 draft 的框，依 annotation_method）、excluded（不納入的 verified 框數）
    """
    image_ids = []
    for row in box_rows:
        image_id = row.get("image_id", "")
        if image_id != "" and image_id not in image_ids:
            image_ids.append(image_id)

    usable = []
    draft_by_method = {}
    excluded = 0
    for image_id in image_ids:
        boxes, problems = character_annotation.rows_to_boxes(box_rows, image_id)
        excluded = excluded + len(problems)
        for box in boxes:
            method = box["annotation_method"]
            if box["box_status"] != "verified":
                draft_by_method[method] = draft_by_method.get(method, 0) + 1
                continue
            info = image_info.get(image_id)
            if info is None or box["stored_sha256"] != info[0]:
                excluded = excluded + 1
                continue
            if len(character_annotation.validate_box(box, info[1], info[2])) > 0:
                excluded = excluded + 1
                continue
            usable.append((image_id, box))
    return usable, {"draft_by_method": draft_by_method, "excluded": excluded}


def build_summary_rows(run_id, box_records, usable, counts):
    """
    產生彙整表的列。

    輸入：
        run_id：Run ID
        box_records：每個自動 verified 框的比較結果（build 自 compare_auto_and_final）
        usable：collect_usable_boxes() 的 usable
        counts：collect_usable_boxes() 的 counts
    輸出：
        list of dict（SUMMARY_COLUMNS）
    """
    rows = []

    def add(group, item, value, note=""):
        rows.append({"run_id": run_id, "group": group, "item": item, "value": value, "note": note})

    # 1. verified 框中各 annotation_method 的數量與比例
    total = len(usable)
    add("verified_boxes", "total", total, "可統計的 verified 框（SHA256 相同、座標合理）")
    for method in [character_annotation.METHOD_AUTO_DRAFT, character_annotation.METHOD_AUTO_EDITED,
                   character_annotation.METHOD_MANUAL]:
        count = 0
        for _, box in usable:
            if box["annotation_method"] == method:
                count = count + 1
        share = count / total * 100.0 if total > 0 else None
        add("verified_boxes", f"{method}_count", count)
        add("verified_boxes", f"{method}_percent", share, "佔 verified 框的百分比；total = 0 時 NA")
    add("verified_boxes", "excluded_count", counts["excluded"], "SHA256 不同、座標不合理或無法讀取的列，不納入")
    for method, count in sorted(counts["draft_by_method"].items()):
        add("draft_boxes", f"{method}_count", count, "還沒標成 verified 的框（尚未檢查完成），不納入差異統計")

    # 2. 自動框的修正量（全部、normal、low_confidence 分開）
    groups = [("auto_all", None), ("auto_normal", character_annotation.FLAG_NORMAL),
              ("auto_low_confidence", character_annotation.FLAG_LOW_CONFIDENCE)]
    for group_name, flag in groups:
        records = [record for record in box_records if flag is None or record["confidence_flag"] == flag]
        add(group_name, "box_count", len(records))
        unchanged = 0
        for record in records:
            if record["iou"] == 1.0:
                unchanged = unchanged + 1
        add(group_name, "unchanged_coordinate_count", unchanged, "座標完全沒改（IoU = 1）")
        for column in ["width_diff_px", "height_diff_px", "left_shift_px", "top_shift_px",
                       "right_shift_px", "bottom_shift_px", "iou"]:
            stats = describe_values([record[column] for record in records if record[column] is not None])
            for stat_name in ["mean", "median", "min", "max"]:
                add(group_name, f"{column}_{stat_name}", stats[stat_name],
                    "最終 − 自動；沒有框時 NA" if column != "iou" else "IoU；沒有框時 NA")
        absolute_width = describe_values([abs(record["width_diff_px"]) for record in records])
        absolute_height = describe_values([abs(record["height_diff_px"]) for record in records])
        add(group_name, "abs_width_diff_px_mean", absolute_width["mean"], "|寬度差| 的平均")
        add(group_name, "abs_height_diff_px_mean", absolute_height["mean"], "|高度差| 的平均")
    return rows


def run_auto_box_review(run_id, boxes_csv=None, boxes_output=None, summary_output=None):
    """
    計算自動框的人工修正量，輸出兩個 CSV（由 evaluation 階段呼叫）。

    輸入：
        run_id：Run ID
        boxes_csv、boxes_output、summary_output：路徑；None 時使用正式路徑（測試時可指定）
    輸出：
        dict：verified 框數、各 annotation_method 的數量、自動框（verified）數
    """
    if boxes_csv is None:
        boxes_csv = settings.CHARACTER_BOXES_CSV
    if boxes_output is None:
        boxes_output = AUTO_BOX_REVIEW_BOXES_CSV
    if summary_output is None:
        summary_output = AUTO_BOX_REVIEW_SUMMARY_CSV

    _, box_rows = file_utils.read_csv_rows(boxes_csv)
    image_info = {}
    for row in box_rows:
        image_id = row.get("image_id", "")
        if image_id == "" or image_id in image_info:
            continue
        try:
            path = image_io.image_id_to_path(image_id)
            if path.exists():
                read_result = image_io.read_image(path)
                image = read_result["image"]
                image_info[image_id] = (read_result["sha256"], image.shape[1], image.shape[0])
        except image_io.ImageReadError as error:
            file_utils.log_error(run_id, image_id, "auto_box_review", error)

    usable, counts = collect_usable_boxes(box_rows, image_info)
    box_records = []
    for image_id, box in usable:
        if not character_annotation.is_auto_box(box) or not has_auto_coordinates(box):
            continue
        record = {"run_id": run_id, "image_id": image_id, "char_index": box["char_index"],
                  "char_text": box["char_text"], "annotation_method": box["annotation_method"],
                  "confidence_flag": box["confidence_flag"],
                  "final_x_min": box["x_min"], "final_y_min": box["y_min"],
                  "final_x_max": box["x_max"], "final_y_max": box["y_max"]}
        for name in character_annotation.AUTO_COORDINATE_NAMES:
            record[name] = box[name]
        record.update(compare_auto_and_final(box))
        box_records.append(record)

    summary_rows = build_summary_rows(run_id, box_records, usable, counts)
    file_utils.write_csv_rows(boxes_output, BOX_COLUMNS, box_records)
    file_utils.write_csv_rows(summary_output, SUMMARY_COLUMNS, summary_rows)

    method_counts = {}
    for _, box in usable:
        method_counts[box["annotation_method"]] = method_counts.get(box["annotation_method"], 0) + 1
    print(f"[auto_box_review] verified 框 {len(usable)} 個（{method_counts}）；"
          f"有自動座標的 verified 框 {len(box_records)} 個 → {boxes_output.name}、{summary_output.name}")
    return {"verified_boxes": len(usable), "by_method": method_counts, "auto_verified_boxes": len(box_records)}
