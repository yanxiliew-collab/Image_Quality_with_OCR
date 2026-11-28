"""
sign_roi.csv 自動建立與更新（FINAL_DEV_PROMPT.md 第 9.2 節 + PROGRESS.md D9、D19）。

依 PROGRESS.md D9、D19：
    - 不做 ROI 框選工具，ROI 一律等於整張圖。
    - sign_roi.csv 的欄位：image_id, sha256, roi_type, text_direction, notes。
    - roi_type 由使用者填寫：SINGLE（單一路牌）或 COMPOSITE（多個路牌）。
    - text_direction 由使用者填寫：H（橫書）、V（直書）、MIXED（橫書直書都有）。

規則（和 image_manifest.csv 相同）：
    - 新圖片自動新增一列，人工欄位留空白（人工欄位「尚未填寫」= 空白，PROGRESS.md B12）。
    - 既有列已有的值一個字都不改。
      唯一的例外：舊版檔案沒有某個人工欄位（例如 text_direction）時，補上這個欄位並留空白。
    - 圖片消失或 SHA256 改變時，只在終端機提醒，不修改 sign_roi.csv。
"""

from config import settings
import file_utils
import image_io


SIGN_ROI_COLUMNS = ["image_id", "sha256", "roi_type", "text_direction", "notes"]

# 由使用者填寫的欄位（新列、或舊檔案缺少這個欄位時，一律留空白）
HUMAN_COLUMNS = ["roi_type", "text_direction", "notes"]

# 各人工欄位可以填的值（空白代表尚未填寫）
VALID_VALUES = {
    "roi_type": ["SINGLE", "COMPOSITE"],
    "text_direction": ["H", "V", "MIXED"],
}


def build_new_sign_roi_row(image_id, sha256):
    """
    建立一列新圖片的 sign_roi 資料。

    輸入：
        image_id：圖片 ID
        sha256：圖片 SHA256
    輸出：
        dict（人工欄位是空白，等使用者填寫）
    """
    row = {"image_id": image_id, "sha256": sha256}
    for name in HUMAN_COLUMNS:
        row[name] = ""
    return row


def merge_sign_roi_rows(existing_rows, current_images):
    """
    把目前的圖片清單合併進 sign_roi.csv：只新增，不修改既有列已有的值。
    既有列缺少某個人工欄位時（舊版檔案），補上空白。

    輸入：
        existing_rows：sign_roi.csv 既有的列（list of dict）
        current_images：dict，image_id → sha256
    輸出：
        (合併後的列, 新增的 image_id 清單, 提醒訊息清單)
    """
    merged_rows = []
    existing_ids = set()
    warnings = []

    for row in existing_rows:
        for name in HUMAN_COLUMNS:
            if name not in row:
                row[name] = ""
        merged_rows.append(row)
        image_id = row.get("image_id", "")
        existing_ids.add(image_id)
        if image_id not in current_images:
            warnings.append(f"{image_id}：sign_roi.csv 有這張圖，但 data/raw_images/ 找不到（不修改）")
        elif row.get("sha256", "") != current_images[image_id]:
            warnings.append(f"{image_id}：SHA256 與 sign_roi.csv 記錄不同，人工欄位可能需要重新確認（不修改）")

    new_ids = []
    for image_id in sorted(current_images):
        if image_id not in existing_ids:
            merged_rows.append(build_new_sign_roi_row(image_id, current_images[image_id]))
            new_ids.append(image_id)

    return merged_rows, new_ids, warnings


def find_invalid_values(rows):
    """
    找出 roi_type、text_direction 填了不允許的值的列（例如打錯字、小寫）。

    輸入：
        rows：sign_roi.csv 的列
    輸出：
        list of (image_id, 欄位名稱, 填的值)
    """
    invalid = []
    for row in rows:
        for name, allowed in VALID_VALUES.items():
            value = row.get(name, "")
            if value == "":
                continue
            if value not in allowed:
                invalid.append((row.get("image_id", ""), name, value))
    return invalid


def update_sign_roi(current_images=None, csv_path=None):
    """
    更新 data/annotations/sign_roi.csv。
    檔案不存在、有新圖片、或缺少欄位時才寫入（寫入前先備份）。

    輸入：
        current_images：dict，image_id → sha256；None 時自動掃描 data/raw_images/
        csv_path：CSV 路徑；None 時使用 settings.SIGN_ROI_CSV（測試時可指定暫存路徑）
    輸出：
        dict：{"total_rows": 列數, "new_rows": 新增列數, "added_columns": 補上的欄位,
               "invalid_values": 填錯的值}
    """
    if csv_path is None:
        csv_path = settings.SIGN_ROI_CSV

    if current_images is None:
        current_images = {}
        for image_id, image_path in image_io.list_images():
            current_images[image_id] = image_io.compute_image_sha256(image_path)

    fieldnames, existing_rows = file_utils.read_csv_rows(csv_path)

    # 欄位順序：本專案的欄位在前，使用者自己加的欄位保留在後面
    output_columns = list(SIGN_ROI_COLUMNS)
    for name in fieldnames:
        if name not in output_columns:
            output_columns.append(name)

    added_columns = []
    if csv_path.exists():
        for name in SIGN_ROI_COLUMNS:
            if name not in fieldnames:
                added_columns.append(name)

    merged_rows, new_ids, warnings = merge_sign_roi_rows(existing_rows, current_images)

    for message in warnings:
        print(f"[sign_roi] 提醒：{message}")

    invalid = find_invalid_values(merged_rows)
    for image_id, name, value in invalid:
        allowed = "、".join(VALID_VALUES[name])
        print(f"[sign_roi] 提醒：{image_id} 的 {name} = {value!r}，只能填 {allowed} 或留空白")

    if len(new_ids) > 0 or len(added_columns) > 0 or not csv_path.exists():
        file_utils.write_human_csv(csv_path, output_columns, merged_rows)
        print(f"[sign_roi] 新增 {len(new_ids)} 列、補上欄位 {added_columns}，共 {len(merged_rows)} 列：{csv_path}")

    return {"total_rows": len(merged_rows), "new_rows": len(new_ids),
            "added_columns": added_columns, "invalid_values": invalid}
