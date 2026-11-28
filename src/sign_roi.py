"""
sign_roi.csv 自動建立與更新（FINAL_DEV_PROMPT.md 第 9.2 節 + PROGRESS.md D9）。

依 PROGRESS.md D9：
    - 不做 ROI 框選工具，ROI 一律等於整張圖。
    - sign_roi.csv 只有 image_id, sha256, roi_type, notes 四個欄位。
    - roi_type 由使用者填寫：SINGLE（單一路牌）或 COMPOSITE（多個路牌）。

規則（和 image_manifest.csv 相同）：
    - 新圖片自動新增一列，roi_type 與 notes 留空白（人工欄位「尚未填寫」= 空白，PROGRESS.md B12）。
    - 既有列一個字都不改。
    - 圖片消失或 SHA256 改變時，只在終端機提醒，不修改 sign_roi.csv。
"""

from config import settings
import file_utils
import image_io


SIGN_ROI_COLUMNS = ["image_id", "sha256", "roi_type", "notes"]

# roi_type 可以填的值（空白代表尚未填寫）
VALID_ROI_TYPES = ["SINGLE", "COMPOSITE"]


def build_new_sign_roi_row(image_id, sha256):
    """
    建立一列新圖片的 sign_roi 資料。

    輸入：
        image_id：圖片 ID
        sha256：圖片 SHA256
    輸出：
        dict（roi_type、notes 是空白，等使用者填寫）
    """
    return {
        "image_id": image_id,
        "sha256": sha256,
        "roi_type": "",
        "notes": "",
    }


def merge_sign_roi_rows(existing_rows, current_images):
    """
    把目前的圖片清單合併進 sign_roi.csv：只新增，不修改既有列。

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
        merged_rows.append(row)
        image_id = row.get("image_id", "")
        existing_ids.add(image_id)
        if image_id not in current_images:
            warnings.append(f"{image_id}：sign_roi.csv 有這張圖，但 data/raw_images/ 找不到（不修改）")
        elif row.get("sha256", "") != current_images[image_id]:
            warnings.append(f"{image_id}：SHA256 與 sign_roi.csv 記錄不同，roi_type 可能需要重新確認（不修改）")

    new_ids = []
    for image_id in sorted(current_images):
        if image_id not in existing_ids:
            merged_rows.append(build_new_sign_roi_row(image_id, current_images[image_id]))
            new_ids.append(image_id)

    return merged_rows, new_ids, warnings


def find_invalid_roi_types(rows):
    """
    找出 roi_type 不是 SINGLE、COMPOSITE 或空白的列（例如打錯字、多了小寫）。

    輸入：
        rows：sign_roi.csv 的列
    輸出：
        list of (image_id, roi_type)
    """
    invalid = []
    for row in rows:
        roi_type = row.get("roi_type", "")
        if roi_type == "":
            continue
        if roi_type not in VALID_ROI_TYPES:
            invalid.append((row.get("image_id", ""), roi_type))
    return invalid


def update_sign_roi(current_images=None, csv_path=None):
    """
    更新 data/annotations/sign_roi.csv：檔案不存在或有新圖片時才寫入（寫入前先備份）。

    輸入：
        current_images：dict，image_id → sha256；None 時自動掃描 data/raw_images/
        csv_path：CSV 路徑；None 時使用 settings.SIGN_ROI_CSV（測試時可指定暫存路徑）
    輸出：
        dict：{"total_rows": 列數, "new_rows": 新增列數, "invalid_roi_types": 填錯的列}
    """
    if csv_path is None:
        csv_path = settings.SIGN_ROI_CSV

    if current_images is None:
        current_images = {}
        for image_id, image_path in image_io.list_images():
            current_images[image_id] = image_io.compute_image_sha256(image_path)

    fieldnames, existing_rows = file_utils.read_csv_rows(csv_path)

    # 保留使用者自己加的欄位
    output_columns = list(SIGN_ROI_COLUMNS)
    for name in fieldnames:
        if name not in output_columns:
            output_columns.append(name)

    merged_rows, new_ids, warnings = merge_sign_roi_rows(existing_rows, current_images)

    for message in warnings:
        print(f"[sign_roi] 提醒：{message}")

    invalid = find_invalid_roi_types(merged_rows)
    for image_id, roi_type in invalid:
        print(f"[sign_roi] 提醒：{image_id} 的 roi_type = {roi_type!r}，只能填 SINGLE、COMPOSITE 或留空白")

    if len(new_ids) > 0 or not csv_path.exists():
        file_utils.write_human_csv(csv_path, output_columns, merged_rows)
        print(f"[sign_roi] 新增 {len(new_ids)} 列，共 {len(merged_rows)} 列：{csv_path}")

    return {"total_rows": len(merged_rows), "new_rows": len(new_ids), "invalid_roi_types": invalid}
