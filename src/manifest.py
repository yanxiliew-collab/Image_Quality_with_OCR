"""
image_manifest.csv 自動建立與更新（FINAL_DEV_PROMPT.md 第 4.4 節 + PROGRESS.md 決定 7）。

規則：
    - 新圖片自動新增一列；既有列一個字都不改。
    - 新圖片的 group_id 預設 = image_id（每張自成一組）。
      這是使用者明確訂定的規則，不是程式猜測分組。
      同一個路牌的不同影格，由使用者手動改成相同的 group_id。
    - source_video、capture_session 預設 NA。
    - 圖片消失或 SHA256 改變時，只在終端機提醒，不修改 manifest
      （這些狀態記錄在 image_review.csv 的 file_status）。
"""

from config import settings
import file_utils
import image_io


MANIFEST_COLUMNS = ["image_id", "sha256", "group_id", "source_video", "capture_session", "notes"]


def build_new_manifest_row(image_id, sha256):
    """
    建立一列新圖片的 manifest 資料。

    輸入：
        image_id：圖片 ID
        sha256：圖片 SHA256
    輸出：
        dict
    """
    return {
        "image_id": image_id,
        "sha256": sha256,
        "group_id": image_id,       # 使用者規則：預設每張自成一組
        "source_video": None,       # 寫出時變成 NA
        "capture_session": None,    # 寫出時變成 NA
        "notes": "",
    }


def merge_manifest_rows(existing_rows, current_images):
    """
    把目前的圖片清單合併進 manifest：只新增，不修改既有列。

    輸入：
        existing_rows：manifest 既有的列（list of dict）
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
            warnings.append(f"{image_id}：manifest 有這張圖，但 data/raw_images/ 找不到（manifest 不修改）")
        elif row.get("sha256", "") != current_images[image_id]:
            warnings.append(f"{image_id}：SHA256 與 manifest 記錄不同（manifest 不修改，請查看 image_review.csv）")

    new_ids = []
    for image_id in sorted(current_images):
        if image_id not in existing_ids:
            merged_rows.append(build_new_manifest_row(image_id, current_images[image_id]))
            new_ids.append(image_id)

    return merged_rows, new_ids, warnings


def update_manifest(current_images=None):
    """
    更新 data/annotations/image_manifest.csv：有新圖片才寫入（寫入前先備份）。

    輸入：
        current_images：dict，image_id → sha256；None 時自動掃描 data/raw_images/
    輸出：
        dict：{"total_rows": 列數, "new_rows": 新增列數}
    """
    if current_images is None:
        current_images = {}
        for image_id, image_path in image_io.list_images():
            current_images[image_id] = image_io.compute_image_sha256(image_path)

    fieldnames, existing_rows = file_utils.read_csv_rows(settings.IMAGE_MANIFEST_CSV)

    # 保留使用者自己加的欄位
    output_columns = list(MANIFEST_COLUMNS)
    for name in fieldnames:
        if name not in output_columns:
            output_columns.append(name)

    merged_rows, new_ids, warnings = merge_manifest_rows(existing_rows, current_images)

    for message in warnings:
        print(f"[manifest] 提醒：{message}")

    if len(new_ids) > 0 or not settings.IMAGE_MANIFEST_CSV.exists():
        file_utils.write_human_csv(settings.IMAGE_MANIFEST_CSV, output_columns, merged_rows)
        print(f"[manifest] 新增 {len(new_ids)} 列，共 {len(merged_rows)} 列：{settings.IMAGE_MANIFEST_CSV}")

    return {"total_rows": len(merged_rows), "new_rows": len(new_ids)}
