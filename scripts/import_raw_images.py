"""
第一次匯入原始圖片（FINAL_DEV_PROMPT.md 第 2.5 節）。

用途：
    1. 把 C:\\roadocr\\test_images 的全部內容（含子資料夾）複製到 data/raw_images/，
       保留檔名與資料夾結構。
    2. 複製後逐檔比對 SHA256，確認數量與內容一致。
    3. 統計：圖片總數、總大小、最大檔案、格式分布、子資料夾分布、重複圖片。
    4. 依本專案規則判斷是否需要 Git LFS。

安全規則：
    - 只「讀取」來源資料夾，不修改、不刪除來源的任何檔案。
    - 目的地已經有同名檔案時：內容相同就跳過；內容不同就「不覆蓋」，並回報衝突。
    - 不壓縮、不轉檔，使用 shutil.copy2 原封不動複製位元組。

執行方式（在專案根目錄）：
    python scripts/import_raw_images.py

這個腳本只需要在第一次匯入時執行。之後所有分析都以 data/raw_images/ 為準。
"""

import hashlib
import shutil
import sys
from pathlib import Path

# 讓這個腳本可以 import 專案根目錄底下的 config/settings.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Windows 的終端機或輸出被導向檔案時，預設編碼可能無法顯示中文，統一改成 UTF-8
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import settings  # noqa: E402  （必須在設定 sys.path 之後才能 import）


def compute_sha256(file_path):
    """
    計算檔案的 SHA256。

    輸入：
        file_path：檔案路徑（Path）
    輸出：
        64 個字元的十六進位 SHA256 字串
    """
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as file:
        # 每次讀 1 MB，避免大檔案一次佔用太多記憶體
        while True:
            chunk = file.read(1024 * 1024)
            if not chunk:
                break
            sha256.update(chunk)
    return sha256.hexdigest()


def list_all_files(folder):
    """
    列出資料夾內（含子資料夾）所有檔案，依相對路徑排序。

    輸入：
        folder：資料夾路徑（Path）
    輸出：
        相對路徑（Path）的清單
    """
    relative_paths = []
    for path in folder.rglob("*"):
        if path.is_file():
            relative_paths.append(path.relative_to(folder))
    relative_paths.sort()
    return relative_paths


def detect_format_from_header(file_path):
    """
    讀取檔案開頭的幾個位元組（檔案簽章），判斷實際的圖片格式。
    用來檢查「副檔名」和「實際內容」是否一致。

    輸入：
        file_path：檔案路徑（Path）
    輸出：
        格式名稱字串，例如 "PNG"、"JPEG"；無法判斷時回傳 "UNKNOWN"
    """
    with open(file_path, "rb") as file:
        header = file.read(12)

    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if header.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if header.startswith(b"BM"):
        return "BMP"
    if header.startswith(b"II*\x00") or header.startswith(b"MM\x00*"):
        return "TIFF"
    if header[0:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "WEBP"
    return "UNKNOWN"


def is_supported_image(relative_path):
    """
    依副檔名判斷是不是本專案支援的圖片格式（不分大小寫）。

    輸入：
        relative_path：相對路徑（Path）
    輸出：
        True 或 False
    """
    extension = relative_path.suffix.lower()
    return extension in settings.SUPPORTED_IMAGE_EXTENSIONS


def to_image_id(relative_path):
    """
    把相對路徑轉成 image_id（使用 / 分隔，第 4.1 節）。

    輸入：
        relative_path：相對於 data/raw_images/ 的路徑（Path）
    輸出：
        image_id 字串，例如 "videoA/frame001.png"
    """
    return relative_path.as_posix()


def copy_files(source_dir, target_dir, relative_paths):
    """
    把來源檔案複製到目的地，已存在的檔案不覆蓋。

    輸入：
        source_dir：來源資料夾（Path）
        target_dir：目的資料夾（Path）
        relative_paths：要複製的相對路徑清單
    輸出：
        dict，包含 copied（新複製）、skipped_same（已存在且相同）、
        conflicts（已存在但內容不同，未覆蓋）三個清單
    """
    copied = []
    skipped_same = []
    conflicts = []

    for relative_path in relative_paths:
        source_path = source_dir / relative_path
        target_path = target_dir / relative_path

        if target_path.exists():
            # 目的地已經有檔案：比對 SHA256，絕不覆蓋
            source_hash = compute_sha256(source_path)
            target_hash = compute_sha256(target_path)
            if source_hash == target_hash:
                skipped_same.append(relative_path)
            else:
                conflicts.append(relative_path)
            continue

        # 建立子資料夾後複製（copy2 會保留修改時間，內容一個位元組都不改）
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, target_path)
        copied.append(relative_path)

    return {"copied": copied, "skipped_same": skipped_same, "conflicts": conflicts}


def verify_copies(source_dir, target_dir, relative_paths):
    """
    逐檔比對來源與目的地的 SHA256，並找出目的地多出來的檔案。

    輸入：
        source_dir：來源資料夾（Path）
        target_dir：目的資料夾（Path）
        relative_paths：來源的相對路徑清單
    輸出：
        dict，包含：
            records：每個檔案的 (相對路徑, 檔案大小, SHA256)
            missing：目的地缺少的檔案
            mismatched：SHA256 不一致的檔案
            extra_in_target：目的地有、來源沒有的檔案
    """
    records = []
    missing = []
    mismatched = []

    for relative_path in relative_paths:
        source_path = source_dir / relative_path
        target_path = target_dir / relative_path

        if not target_path.exists():
            missing.append(relative_path)
            continue

        source_hash = compute_sha256(source_path)
        target_hash = compute_sha256(target_path)
        if source_hash != target_hash:
            mismatched.append(relative_path)
            continue

        file_size = target_path.stat().st_size
        records.append((relative_path, file_size, target_hash))

    # 目的地多出來的檔案（例如之前手動放進去的），只回報，不刪除
    source_set = set(relative_paths)
    extra_in_target = []
    for relative_path in list_all_files(target_dir):
        if relative_path not in source_set:
            extra_in_target.append(relative_path)

    return {
        "records": records,
        "missing": missing,
        "mismatched": mismatched,
        "extra_in_target": extra_in_target,
    }


def bytes_to_mb(size_in_bytes):
    """
    把位元組換算成 MB（1 MB = 1024 × 1024 bytes）。

    輸入：
        size_in_bytes：位元組數（int）
    輸出：
        MB（float）
    """
    return size_in_bytes / (1024 * 1024)


def print_statistics(target_dir, records):
    """
    印出圖片統計，並依本專案規則判斷是否需要 Git LFS。

    輸入：
        target_dir：data/raw_images/ 路徑（Path）
        records：verify_copies 回傳的 (相對路徑, 檔案大小, SHA256) 清單
    輸出：
        無（直接印在終端機）
    """
    image_records = []
    non_image_records = []
    for record in records:
        if is_supported_image(record[0]):
            image_records.append(record)
        else:
            non_image_records.append(record)

    print("")
    print("========== 圖片統計 ==========")
    print(f"圖片總數：{len(image_records)}")

    if len(image_records) == 0:
        print("沒有任何支援格式的圖片。")
        return

    # 總大小 = 所有圖片檔案大小相加
    total_size = 0
    for record in image_records:
        total_size = total_size + record[1]
    print(f"總大小：{total_size} bytes（{bytes_to_mb(total_size):.3f} MB）")

    # 最大檔案
    largest_record = image_records[0]
    for record in image_records:
        if record[1] > largest_record[1]:
            largest_record = record
    print(
        f"最大檔案：{to_image_id(largest_record[0])}，"
        f"{largest_record[1]} bytes（{bytes_to_mb(largest_record[1]):.3f} MB）"
    )

    # 最小檔案（順便列出，方便檢查是否有異常小的檔案）
    smallest_record = image_records[0]
    for record in image_records:
        if record[1] < smallest_record[1]:
            smallest_record = record
    print(f"最小檔案：{to_image_id(smallest_record[0])}，{smallest_record[1]} bytes")

    # 格式分布：副檔名 與 檔案簽章（實際內容）
    extension_counts = {}
    header_counts = {}
    extension_header_mismatch = []
    for record in image_records:
        extension = record[0].suffix.lower()
        extension_counts[extension] = extension_counts.get(extension, 0) + 1

        header_format = detect_format_from_header(target_dir / record[0])
        header_counts[header_format] = header_counts.get(header_format, 0) + 1

        # 副檔名與實際內容是否一致
        expected_format = extension.replace(".", "").upper()
        if expected_format == "JPG":
            expected_format = "JPEG"
        if expected_format == "TIF":
            expected_format = "TIFF"
        if header_format != expected_format:
            extension_header_mismatch.append((record[0], extension, header_format))

    print("格式分布（依副檔名）：")
    for extension in sorted(extension_counts):
        print(f"    {extension}：{extension_counts[extension]}")
    print("格式分布（依檔案簽章，即實際內容）：")
    for header_format in sorted(header_counts):
        print(f"    {header_format}：{header_counts[header_format]}")
    if len(extension_header_mismatch) > 0:
        print("副檔名與實際內容不一致：")
        for relative_path, extension, header_format in extension_header_mismatch:
            print(f"    {to_image_id(relative_path)}：副檔名 {extension}，實際 {header_format}")
    else:
        print("副檔名與實際內容：全部一致")

    # 子資料夾分布（根目錄的圖片顯示為「(根目錄)」）
    folder_counts = {}
    for record in image_records:
        folder_name = record[0].parent.as_posix()
        if folder_name == ".":
            folder_name = "(根目錄)"
        folder_counts[folder_name] = folder_counts.get(folder_name, 0) + 1
    print("子資料夾分布：")
    for folder_name in sorted(folder_counts):
        print(f"    {folder_name}：{folder_counts[folder_name]}")

    # 重複圖片：SHA256 相同的檔案
    files_by_hash = {}
    for record in image_records:
        sha256 = record[2]
        if sha256 not in files_by_hash:
            files_by_hash[sha256] = []
        files_by_hash[sha256].append(to_image_id(record[0]))
    duplicate_groups = []
    for sha256 in files_by_hash:
        if len(files_by_hash[sha256]) > 1:
            duplicate_groups.append((sha256, files_by_hash[sha256]))
    print(f"不同內容的圖片數（不同 SHA256）：{len(files_by_hash)}")
    if len(duplicate_groups) > 0:
        print(f"重複圖片組數：{len(duplicate_groups)}")
        for sha256, image_ids in duplicate_groups:
            print(f"    SHA256 {sha256[:12]}...：{', '.join(image_ids)}")
    else:
        print("重複圖片：無")

    if len(non_image_records) > 0:
        print("非圖片檔案（已一併複製，但不納入圖片統計）：")
        for record in non_image_records:
            print(f"    {to_image_id(record[0])}，{record[1]} bytes")

    # Git LFS 判斷（本專案內部規則，不是 GitHub 官方規定）
    single_limit_bytes = settings.LFS_SINGLE_FILE_LIMIT_MB * 1024 * 1024
    total_limit_bytes = settings.LFS_TOTAL_SIZE_LIMIT_MB * 1024 * 1024
    need_lfs_single = largest_record[1] > single_limit_bytes
    need_lfs_total = total_size > total_limit_bytes

    print("")
    print("========== Git LFS 判斷 ==========")
    print(
        f"規則：任一圖片 > {settings.LFS_SINGLE_FILE_LIMIT_MB} MB，"
        f"或全部圖片 > {settings.LFS_TOTAL_SIZE_LIMIT_MB} MB → 使用 Git LFS"
    )
    print(f"最大檔案是否超過：{'是' if need_lfs_single else '否'}")
    print(f"總大小是否超過：{'是' if need_lfs_total else '否'}")
    if need_lfs_single or need_lfs_total:
        print("結論：使用 Git LFS（需先確認 GitHub Billing 頁面上的 LFS 額度）")
    else:
        print("結論：使用一般 Git，不需要 Git LFS")


def main():
    """
    主程式：複製 → 驗證 → 統計。

    輸入：無
    輸出：結束代碼（0 = 全部成功；1 = 有缺檔、衝突或 SHA256 不一致）
    """
    source_dir = settings.RAW_IMAGE_SOURCE_DIR
    target_dir = settings.RAW_IMAGES_DIR

    print(f"來源：{source_dir}")
    print(f"目的地：{target_dir}")

    if not source_dir.exists():
        print("錯誤：找不到來源資料夾，停止。")
        return 1

    target_dir.mkdir(parents=True, exist_ok=True)

    source_files = list_all_files(source_dir)
    print(f"來源檔案數（含所有檔案類型）：{len(source_files)}")

    # 第 1 步：複製（不覆蓋）
    copy_result = copy_files(source_dir, target_dir, source_files)
    print("")
    print("========== 複製結果 ==========")
    print(f"新複製：{len(copy_result['copied'])}")
    print(f"已存在且內容相同（跳過）：{len(copy_result['skipped_same'])}")
    print(f"已存在但內容不同（未覆蓋）：{len(copy_result['conflicts'])}")
    for relative_path in copy_result["conflicts"]:
        print(f"    衝突：{to_image_id(relative_path)}")

    # 第 2 步：逐檔驗證 SHA256
    verify_result = verify_copies(source_dir, target_dir, source_files)
    print("")
    print("========== SHA256 驗證 ==========")
    print(f"來源檔案數：{len(source_files)}")
    print(f"SHA256 一致：{len(verify_result['records'])}")
    print(f"目的地缺少：{len(verify_result['missing'])}")
    print(f"SHA256 不一致：{len(verify_result['mismatched'])}")
    print(f"目的地多出的檔案（未刪除）：{len(verify_result['extra_in_target'])}")
    for relative_path in verify_result["missing"]:
        print(f"    缺少：{to_image_id(relative_path)}")
    for relative_path in verify_result["mismatched"]:
        print(f"    不一致：{to_image_id(relative_path)}")
    for relative_path in verify_result["extra_in_target"]:
        print(f"    多出：{to_image_id(relative_path)}")

    # 第 3 步：統計與 LFS 判斷
    print_statistics(target_dir, verify_result["records"])

    has_problem = (
        len(copy_result["conflicts"]) > 0
        or len(verify_result["missing"]) > 0
        or len(verify_result["mismatched"]) > 0
    )
    print("")
    if has_problem:
        print("結果：有問題，請先處理上面列出的檔案。")
        return 1
    print("結果：全部檔案數量與 SHA256 一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
