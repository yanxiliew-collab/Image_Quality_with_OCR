"""
檔案讀寫的共用工具。

用途：
    - CSV 讀寫（統一 utf-8-sig、統一 NA 規則、寫入人工資料前先備份）
    - JSON 讀寫（快取與 OCR 結果）
    - 錯誤紀錄（results/csv/error_log.csv）
    - 計算雜湊（快取鍵用）

所有模組都透過這裡讀寫檔案，避免每個模組各寫一套、規則不一致。
"""

import csv
import hashlib
import json
import shutil
from datetime import datetime

from config import settings


def to_csv_value(value):
    """
    把 Python 的值轉成要寫進 CSV 的文字。

    規則：
        - None 一律寫成 NA（第 4.3 節：無效值寫 NA，不可寫 0）
        - float 若是 NaN 或無限大，也寫成 NA
        - True／False 寫成 yes／no，方便在 Excel 閱讀

    輸入：
        value：任意值
    輸出：
        字串
    """
    if value is None:
        return settings.NA_VALUE
    if isinstance(value, bool):
        if value:
            return "yes"
        return "no"
    if isinstance(value, float):
        # NaN 不等於自己；無限大減無限大是 NaN，用這兩個特性判斷
        if value != value or value in (float("inf"), float("-inf")):
            return settings.NA_VALUE
    return str(value)


def read_csv_rows(csv_path):
    """
    讀取 CSV，回傳欄位名稱與每一列的 dict。

    檔案不存在時回傳空的欄位與空清單。
    若解碼失敗（可能被 Excel 存成 ANSI／Big5），直接停止並提示使用者，
    不會猜測編碼。

    輸入：
        csv_path：CSV 路徑（Path）
    輸出：
        (欄位名稱清單, 列的清單)；每一列是 {欄位名稱: 文字}
    """
    if not csv_path.exists():
        return [], []

    try:
        with open(csv_path, "r", encoding=settings.CSV_ENCODING, newline="") as file:
            reader = csv.DictReader(file)
            fieldnames = list(reader.fieldnames or [])
            rows = []
            for row in reader:
                rows.append(dict(row))
    except UnicodeDecodeError:
        message = (
            f"無法用 UTF-8 讀取 {csv_path}。\n"
            "這個檔案可能被 Excel 存成 ANSI／Big5。\n"
            "請用 Excel 開啟後，選「另存新檔」→ 檔案類型「CSV UTF-8（逗號分隔）」再執行一次。"
        )
        raise SystemExit(message)

    return fieldnames, rows


def write_csv_rows(csv_path, fieldnames, rows):
    """
    把資料寫成 CSV（utf-8-sig）。None 會寫成 NA。

    輸入：
        csv_path：CSV 路徑（Path）
        fieldnames：欄位名稱清單（決定欄位順序）
        rows：列的清單，每一列是 dict
    輸出：
        無
    """
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(csv_path, "w", encoding=settings.CSV_ENCODING, newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                clean_row = {}
                for name in fieldnames:
                    clean_row[name] = to_csv_value(row.get(name))
                writer.writerow(clean_row)
    except PermissionError:
        raise SystemExit(f"無法寫入 {csv_path}：請先關閉 Excel 中的檔案，再執行一次。")


def backup_file(file_path):
    """
    寫入人工資料 CSV 之前，先複製一份到 data/annotations/backup/（檔名加時間戳）。

    輸入：
        file_path：要備份的檔案（Path）；不存在時不做任何事
    輸出：
        備份檔的路徑（Path）；沒有備份時回傳 None
    """
    if not file_path.exists():
        return None

    settings.ANNOTATIONS_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_name = f"{file_path.stem}_{timestamp}{file_path.suffix}"
    backup_path = settings.ANNOTATIONS_BACKUP_DIR / backup_name
    shutil.copy2(file_path, backup_path)
    return backup_path


def write_human_csv(csv_path, fieldnames, rows):
    """
    寫入人工資料 CSV（data/annotations/ 底下的檔案）：先備份，再寫入。

    輸入：
        csv_path：CSV 路徑（Path）
        fieldnames：欄位名稱清單
        rows：列的清單
    輸出：
        備份檔路徑（Path），沒有舊檔時為 None
    """
    backup_path = backup_file(csv_path)
    write_csv_rows(csv_path, fieldnames, rows)
    return backup_path


def read_json(json_path):
    """
    讀取 JSON 檔（utf-8）。

    輸入：
        json_path：JSON 路徑（Path）
    輸出：
        讀到的資料；檔案不存在或內容壞掉時回傳 None
    """
    if not json_path.exists():
        return None
    try:
        with open(json_path, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def write_json(json_path, data):
    """
    把資料寫成 JSON（utf-8，保留中文，不轉成 \\u 編碼）。

    輸入：
        json_path：JSON 路徑（Path）
        data：要寫入的資料（dict 或 list）
    輸出：
        無
    """
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def hash_text(text):
    """
    計算一段文字的 SHA256。

    輸入：
        text：字串
    輸出：
        64 個字元的十六進位字串
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_dict(data):
    """
    計算 dict 的雜湊（先依 key 排序轉成 JSON 文字，再算 SHA256）。
    用於「參數的雜湊」：同樣的參數一定得到同樣的雜湊。

    輸入：
        data：dict
    輸出：
        64 個字元的十六進位字串
    """
    text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    return hash_text(text)


def hash_file(file_path):
    """
    計算檔案的 SHA256；檔案不存在時回傳 None。

    輸入：
        file_path：檔案路徑（Path）
    輸出：
        64 個字元的十六進位字串，或 None
    """
    if not file_path.exists():
        return None
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as file:
        while True:
            chunk = file.read(1024 * 1024)
            if not chunk:
                break
            sha256.update(chunk)
    return sha256.hexdigest()


ERROR_LOG_COLUMNS = ["run_id", "image_id", "stage", "error_message", "time"]


def log_error(run_id, image_id, stage, error_message):
    """
    把一筆錯誤附加到 results/csv/error_log.csv（不覆蓋舊紀錄）。

    輸入：
        run_id：這次執行的 Run ID
        image_id：出錯的圖片（不是單張圖片的錯誤時填 NA）
        stage：階段名稱，例如 "image_analysis"
        error_message：錯誤訊息
    輸出：
        無
    """
    log_path = settings.ERROR_LOG_CSV
    log_path.parent.mkdir(parents=True, exist_ok=True)
    is_new_file = not log_path.exists()

    row = {
        "run_id": run_id,
        "image_id": image_id,
        "stage": stage,
        "error_message": str(error_message),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    try:
        with open(log_path, "a", encoding=settings.CSV_ENCODING, newline="") as file:
            writer = csv.DictWriter(file, fieldnames=ERROR_LOG_COLUMNS)
            if is_new_file:
                writer.writeheader()
            clean_row = {}
            for name in ERROR_LOG_COLUMNS:
                clean_row[name] = to_csv_value(row[name])
            writer.writerow(clean_row)
    except PermissionError:
        print(f"警告：無法寫入 {log_path}（請先關閉 Excel 中的檔案）。錯誤內容：{error_message}")


def ensure_error_log_exists():
    """
    確保 error_log.csv 存在（沒有任何錯誤時也有一個只有欄位名稱的檔案，
    讓人一看就知道「沒有錯誤」而不是「沒有執行」）。

    輸入：無
    輸出：無
    """
    if not settings.ERROR_LOG_CSV.exists():
        write_csv_rows(settings.ERROR_LOG_CSV, ERROR_LOG_COLUMNS, [])


def format_number(value, digits=4):
    """
    把數值轉成固定小數位數的文字，NA 維持 NA。用於報告顯示。

    輸入：
        value：數值、None 或 "NA"
        digits：小數位數
    輸出：
        字串
    """
    if value is None or value == settings.NA_VALUE or value == "":
        return settings.NA_VALUE
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number != number:
        return settings.NA_VALUE
    if digits == 0:
        return str(int(round(number)))
    return f"{number:.{digits}f}"


def parse_float(text):
    """
    把 CSV 讀到的文字轉成 float；空白或 NA 回傳 None。

    輸入：
        text：字串
    輸出：
        float 或 None
    """
    if text is None:
        return None
    text = str(text).strip()
    if text == "" or text == settings.NA_VALUE:
        return None
    try:
        return float(text)
    except ValueError:
        return None
