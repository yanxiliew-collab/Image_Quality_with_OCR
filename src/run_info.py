"""
Run ID 與環境紀錄（FINAL_DEV_PROMPT.md 第 4.5 節）。

每次執行 main.py 產生一個 Run ID（例如 RUN_20261128_221500），
並把這次執行的環境、版本、參數、資料雜湊「附加」到 results/run_info.txt。

為什麼用附加而不是覆蓋：
    各階段可以分開執行（例如只重跑 evaluation），結果 CSV 會帶著產生它的 run_id。
    保留每次執行的紀錄，才能從任何一個 run_id 查回當時的環境。
"""

import os
import platform
import subprocess
import sys
from datetime import datetime
from importlib import metadata

from config import settings
import file_utils
import image_io


def make_run_id(now=None):
    """
    產生 Run ID：RUN_年月日_時分秒。

    輸入：
        now：datetime（測試用；None 時使用現在時間）
    輸出：
        字串，例如 "RUN_20261128_221500"
    """
    if now is None:
        now = datetime.now()
    return now.strftime("RUN_%Y%m%d_%H%M%S")


def make_unique_run_id(run_info_path=None, now=None):
    """
    產生不重複的 Run ID：若同一秒內已經有一次執行（run_info.txt 已有相同 ID），
    就在後面加 _2、_3……，避免兩次執行的結果混在同一個 ID 下。

    輸入：
        run_info_path：run_info.txt 路徑（測試用；None 時使用 settings.RUN_INFO_TXT）
        now：datetime（測試用）
    輸出：
        字串，例如 "RUN_20261128_221500" 或 "RUN_20261128_221500_2"
    """
    if run_info_path is None:
        run_info_path = settings.RUN_INFO_TXT
    base_id = make_run_id(now)

    existing_text = ""
    if run_info_path.exists():
        with open(run_info_path, "r", encoding="utf-8") as file:
            existing_text = file.read()

    candidate = base_id
    number = 2
    while f"Run ID：{candidate}\n" in existing_text:
        candidate = f"{base_id}_{number}"
        number = number + 1
    return candidate


def run_git_command(arguments):
    """
    在專案根目錄執行 git 指令並回傳輸出；失敗時回傳 None。

    輸入：
        arguments：list，例如 ["rev-parse", "HEAD"]
    輸出：
        字串或 None
    """
    try:
        completed = subprocess.run(
            ["git"] + arguments,
            cwd=str(settings.PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return completed.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def get_git_info():
    """
    取得 Git Commit ID，以及「程式碼」是否有未提交的修改。
    只檢查 src、config、scripts、tests、requirements.txt：
    results/ 與 data/annotations/ 本來就會在執行後改變，不算在內。

    輸入：無
    輸出：dict：commit、has_uncommitted_changes
    """
    commit = run_git_command(["rev-parse", "HEAD"])
    status = run_git_command(["status", "--porcelain", "--",
                              "src", "config", "scripts", "tests", "requirements.txt"])
    if status is None:
        has_changes = None
    else:
        has_changes = status != ""
    return {"commit": commit, "has_uncommitted_changes": has_changes}


def get_package_version(package_name):
    """
    讀取已安裝套件的版本；沒有安裝時回傳 None。

    輸入：
        package_name：pip 套件名稱
    輸出：
        版本字串或 None
    """
    try:
        return metadata.version(package_name)
    except metadata.PackageNotFoundError:
        return None


def compute_dataset_hash(sha256_list):
    """
    資料集雜湊 = 全部圖片 SHA256 排序後，用換行串起來再算 SHA256。
    任何一張圖片新增、刪除或內容改變，資料集雜湊就會改變。

    輸入：
        sha256_list：圖片 SHA256 清單
    輸出：
        64 個字元的十六進位字串
    """
    sorted_list = sorted(sha256_list)
    return file_utils.hash_text("\n".join(sorted_list))


def get_annotation_hashes():
    """
    計算各人工 CSV 的 SHA256（檔案不存在時為 NA）。

    輸入：無
    輸出：dict：檔名 → SHA256 或 None
    """
    paths = [
        settings.IMAGE_MANIFEST_CSV,
        settings.IMAGE_REVIEW_CSV,
        settings.SIGN_ROI_CSV,
        settings.CHARACTER_BOXES_CSV,
        settings.PILOT_IMAGES_CSV,
    ]
    hashes = {}
    for path in paths:
        hashes[path.name] = file_utils.hash_file(path)
    return hashes


def build_run_info_lines(run_id, stages, stage_results):
    """
    組成這次執行要寫入 run_info.txt 的文字。

    輸入：
        run_id：Run ID
        stages：這次執行的階段清單
        stage_results：dict，階段名稱 → 該階段的回傳值
    輸出：
        list of 字串（每個元素一行）
    """
    lines = []
    lines.append("=" * 60)
    lines.append(f"Run ID：{run_id}")
    lines.append(f"時間：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"執行階段：{', '.join(stages)}")

    git_info = get_git_info()
    lines.append(f"Git Commit ID：{file_utils.to_csv_value(git_info['commit'])}")
    lines.append(f"執行時程式碼有未提交的修改：{file_utils.to_csv_value(git_info['has_uncommitted_changes'])}")

    lines.append("--- 版本 ---")
    lines.append(f"Python：{sys.version.split()[0]}")
    for package_name in ["opencv-contrib-python", "numpy", "pillow", "paddlepaddle",
                         "paddlex", "paddleocr", "openai"]:
        lines.append(f"{package_name}：{file_utils.to_csv_value(get_package_version(package_name))}")

    lines.append("--- 硬體 ---")
    lines.append(f"作業系統：{platform.platform()}")
    lines.append(f"CPU：{platform.processor()}（邏輯核心數 {os.cpu_count()}）")
    lines.append(f"OCR 裝置設定：{settings.OCR_DEVICE}")

    # 資料集雜湊
    sha256_list = []
    for _, image_path in image_io.list_images():
        sha256_list.append(image_io.compute_image_sha256(image_path))
    lines.append("--- 資料 ---")
    lines.append(f"圖片數：{len(sha256_list)}")
    lines.append(f"資料集雜湊（全部圖片 SHA256 排序後再雜湊）：{compute_dataset_hash(sha256_list)}")
    annotation_hashes = get_annotation_hashes()
    for file_name in annotation_hashes:
        lines.append(f"{file_name} SHA256：{file_utils.to_csv_value(annotation_hashes[file_name])}")

    # OCR（只有這次有執行 OCR 階段才有實際載入資訊）
    lines.append("--- OCR ---")
    if "ocr" in stage_results and "load_info" in stage_results["ocr"]:
        load_info = stage_results["ocr"]["load_info"]
        lines.append(f"實際載入的偵測模型：{load_info['loaded_det_model_name']}"
                     f"（inference.yml：{load_info['loaded_det_model_name_in_yml']}；{load_info['loaded_det_model_dir']}）")
        lines.append(f"實際載入的辨識模型：{load_info['loaded_rec_model_name']}"
                     f"（inference.yml：{load_info['loaded_rec_model_name_in_yml']}；{load_info['loaded_rec_model_dir']}）")
        parameters = load_info["parameters"]
        for name in parameters:
            lines.append(f"{name}：{parameters[name]}")
        applied = load_info["applied_params_from_result"]
        if applied is None:
            lines.append("結果中實際使用的偵測參數：本次全部使用快取，未重新辨識")
        else:
            lines.append(f"結果中實際使用的偵測參數：{applied['text_det_params']}；"
                         f"text_rec_score_thresh：{applied['text_rec_score_thresh']}")
        lines.append(f"warm-up 次數（不計入 OCR 時間）：{load_info['warmup_runs']}")
        result = stage_results["ocr"]
        lines.append(f"OCR 成功 {result['success']}（沒有輸出文字 {result['no_text']}）、"
                     f"失敗 {result['failed']}、使用快取 {result['cached']}")
    elif "ocr" in stage_results:
        lines.append(f"OCR 階段中途停止：{stage_results['ocr'].get('message')}")
    else:
        lines.append("本次未執行 OCR 階段（OCR 設定請看最近一次包含 ocr 的紀錄）")

    lines.append("--- Vision API ---")
    lines.append(f"VISION_API_MODE：{settings.VISION_API_MODE}")
    model_name = os.environ.get("OPENAI_VISION_MODEL", "").strip()
    if settings.VISION_API_MODE == "off":
        lines.append("模型名稱：NA（mode = off，未呼叫）")
    else:
        lines.append(f"模型名稱：{model_name if model_name else 'NA'}")
    lines.append(f"prompt 版本：{settings.VISION_PROMPT_VERSION}")

    lines.append("--- 各階段結果 ---")
    for stage_name in stage_results:
        result = dict(stage_results[stage_name])
        result.pop("load_info", None)
        lines.append(f"{stage_name}：{result}")
    lines.append("")
    return lines


def append_run_info(run_id, stages, stage_results):
    """
    把這次執行的紀錄附加到 results/run_info.txt。

    輸入：
        run_id：Run ID
        stages：這次執行的階段清單
        stage_results：dict，階段名稱 → 該階段的回傳值
    輸出：
        無
    """
    lines = build_run_info_lines(run_id, stages, stage_results)
    settings.RUN_INFO_TXT.parent.mkdir(parents=True, exist_ok=True)
    with open(settings.RUN_INFO_TXT, "a", encoding="utf-8") as file:
        file.write("\n".join(lines))
        file.write("\n")
    print(f"[run_info] 已附加到 {settings.RUN_INFO_TXT}")
