"""
AI 參考答案與人工審核（FINAL_DEV_PROMPT.md 第 7 節 + PROGRESS.md 決定 1、2）。

用途：
    1. 建立與合併 data/annotations/image_review.csv。
    2. （選用）呼叫 Vision API 產生 AI 草稿。預設 VISION_API_MODE = "off"，完全不呼叫。

欄位分工：
    程式欄位：image_id、sha256、previous_sha256、file_status、ai_*
    人工欄位：final_ground_truth_text、readability_status、review_status、human_notes
        → 程式一個字都不改。
        → 唯一例外：圖片 SHA256 改變時，程式把 review_status 改成 needs_recheck。

合併規則（重跑時）：
    1. 新圖片 → 新增一列，review_status = pending，file_status = present；
       final_ground_truth_text 留空，不預先複製 AI 草稿。
    2. 既有圖片、SHA256 相同 → 人工欄位不動；verified 不會改回 pending。
    3. SHA256 改變 → previous_sha256 = 舊值，sha256 = 新值，
       review_status = needs_recheck，file_status = hash_changed；舊答案保留。
    4. 圖片從資料夾消失 → 保留該列，file_status = missing，不刪除。
    5. 寫入前先備份到 data/annotations/backup/。
"""

import base64
import json
import os
from datetime import datetime

from config import settings
import file_utils
import image_io


REVIEW_COLUMNS = [
    "image_id",
    "sha256",
    "previous_sha256",
    "file_status",
    "ai_draft_text",
    "ai_uncertain_parts",
    "ai_readability_status",
    "ai_model",
    "ai_prompt_version",
    "ai_generated_at",
    "final_ground_truth_text",
    "readability_status",
    "review_status",
    "human_notes",
]

AI_COLUMNS = [
    "ai_draft_text",
    "ai_uncertain_parts",
    "ai_readability_status",
    "ai_model",
    "ai_prompt_version",
    "ai_generated_at",
]

HUMAN_COLUMNS = ["final_ground_truth_text", "readability_status", "review_status", "human_notes"]

VALID_REVIEW_STATUS = ["pending", "verified", "needs_recheck"]
VALID_READABILITY_STATUS = ["CLEAR", "PARTIAL", "UNREADABLE", "NO_TEXT", "NOT_A_SIGN"]

VISION_LOG_CSV = settings.ANNOTATIONS_DIR / "vision_api_log.csv"
VISION_LOG_COLUMNS = [
    "sent_at",
    "run_id",
    "image_id",
    "image_sha256",
    "sent_version",
    "sent_file_sha256",
    "model",
    "prompt_version",
    "status",
    "error_message",
]
VISION_CACHE_DIR = settings.CACHE_DIR / "vision"


# ============================================================
# 1. 合併規則（純函式，方便測試）
# ============================================================

def build_new_review_row(image_id, sha256):
    """
    建立新圖片的 image_review.csv 列（合併規則 1）。

    輸入：
        image_id：圖片 ID
        sha256：圖片 SHA256
    輸出：
        dict
    """
    row = {}
    for name in REVIEW_COLUMNS:
        row[name] = ""
    row["image_id"] = image_id
    row["sha256"] = sha256
    row["previous_sha256"] = None      # 寫出時變成 NA
    row["file_status"] = "present"
    row["review_status"] = "pending"
    return row


def merge_review_rows(existing_rows, current_images):
    """
    依合併規則 1～4 合併 image_review.csv（不處理 AI 欄位）。

    輸入：
        existing_rows：image_review.csv 既有的列（list of dict）
        current_images：dict，image_id → 目前圖片的 sha256
    輸出：
        (合併後的列, 變更摘要 dict)
    """
    merged_rows = []
    existing_ids = set()
    summary = {"new": 0, "hash_changed": 0, "missing": 0, "unchanged": 0}

    for old_row in existing_rows:
        # 複製一份，不修改呼叫者傳進來的資料
        row = dict(old_row)
        for name in REVIEW_COLUMNS:
            if name not in row or row[name] is None:
                row[name] = ""
        image_id = row["image_id"]
        existing_ids.add(image_id)

        if image_id not in current_images:
            # 規則 4：圖片消失 → 保留該列，標記 missing
            row["file_status"] = "missing"
            summary["missing"] = summary["missing"] + 1
        elif row["sha256"] != current_images[image_id]:
            # 規則 3：SHA256 改變 → 舊值存到 previous_sha256，標記 needs_recheck
            row["previous_sha256"] = row["sha256"]
            row["sha256"] = current_images[image_id]
            row["review_status"] = "needs_recheck"   # 程式唯一可以改 review_status 的情況
            row["file_status"] = "hash_changed"
            summary["hash_changed"] = summary["hash_changed"] + 1
        else:
            # 規則 2：SHA256 相同 → 人工欄位不動
            # hash_changed 會一直保留，直到使用者重新確認（review_status 不再是 needs_recheck）
            if row["file_status"] == "hash_changed" and row["review_status"] == "needs_recheck":
                pass
            else:
                row["file_status"] = "present"
            if row["previous_sha256"] == "":
                row["previous_sha256"] = None
            summary["unchanged"] = summary["unchanged"] + 1

        merged_rows.append(row)

    # 規則 1：新圖片
    for image_id in sorted(current_images):
        if image_id not in existing_ids:
            merged_rows.append(build_new_review_row(image_id, current_images[image_id]))
            summary["new"] = summary["new"] + 1

    return merged_rows, summary


def apply_ai_results(rows, ai_results):
    """
    把 Vision API 的結果寫進 ai_* 欄位（只改 ai_* 欄位，人工欄位不動）。

    輸入：
        rows：合併後的列
        ai_results：dict，image_id → {ai_* 欄位: 值}
    輸出：
        更新後的列（新的 list）
    """
    updated_rows = []
    for row in rows:
        new_row = dict(row)
        image_id = new_row["image_id"]
        if image_id in ai_results:
            for name in AI_COLUMNS:
                new_row[name] = ai_results[image_id].get(name, "")
        updated_rows.append(new_row)
    return updated_rows


def find_invalid_values(rows):
    """
    找出使用者填寫的無效值（只提醒，不修改）。

    輸入：
        rows：image_review.csv 的列
    輸出：
        提醒訊息清單
    """
    messages = []
    for row in rows:
        review_status = (row.get("review_status") or "").strip()
        if review_status not in VALID_REVIEW_STATUS:
            messages.append(f"{row['image_id']}：review_status「{review_status}」不是 pending／verified／needs_recheck")
        readability_status = (row.get("readability_status") or "").strip()
        if readability_status != "" and readability_status not in VALID_READABILITY_STATUS:
            messages.append(f"{row['image_id']}：readability_status「{readability_status}」不是有效分類")
    return messages


def rows_as_text(fieldnames, rows):
    """
    把列轉成寫入 CSV 時的文字，用來判斷內容有沒有改變。

    輸入：
        fieldnames：欄位清單
        rows：列的清單
    輸出：
        list of list（每列每欄的文字）
    """
    result = []
    for row in rows:
        values = []
        for name in fieldnames:
            values.append(file_utils.to_csv_value(row.get(name)))
        result.append(values)
    return result


# ============================================================
# 2. Vision API（預設 off；未經使用者同意不實際呼叫）
# ============================================================

VISION_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "image_id": {"type": "string"},
        "transcription": {"type": "string"},
        "uncertain_parts": {"type": "array", "items": {"type": "string"}},
        "readability_status": {"type": "string", "enum": VALID_READABILITY_STATUS},
        "unreadable_reason": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["image_id", "transcription", "uncertain_parts",
                 "readability_status", "unreadable_reason", "notes"],
    "additionalProperties": False,
}


def build_vision_prompt(image_id):
    """
    建立給 Vision AI 的提示文字（版本見 settings.VISION_PROMPT_VERSION）。
    每次只送一張圖；不提供 OCR 結果或其他圖片。

    輸入：
        image_id：圖片 ID
    輸出：
        字串
    """
    return (
        f"這是一張道路路牌的裁切圖片，image_id 是 {image_id}。\n"
        "請只根據這張圖片中實際看得到的內容，忠實辨識目標路牌上的文字。\n"
        "規則：\n"
        "1. 保留繁體中文、英文、數字與標點；不要翻譯、不要改寫、不要轉成簡體。\n"
        "2. 依「由上到下；同一行由左到右」的順序輸出到 transcription。\n"
        "3. 看不清楚的字不要猜，也不要根據常見路牌內容補字；把無法確定的部分列在 uncertain_parts。\n"
        "4. readability_status 只能是以下其中一個：\n"
        "   CLEAR：目標路牌上的所有目標文字都能確定辨識\n"
        "   PARTIAL：至少一個字能確定，但有字無法確定\n"
        "   UNREADABLE：有目標路牌，但沒有任何字能可靠辨識\n"
        "   NO_TEXT：有路牌，但上面沒有文字（例如純圖形標誌）\n"
        "   NOT_A_SIGN：畫面中沒有目標路牌\n"
        "5. 不是 CLEAR 時，在 unreadable_reason 簡短說明原因；其他補充寫在 notes。\n"
        f"6. image_id 欄位請原樣填 {image_id}。"
    )


def choose_image_to_send(image_id, image_path):
    """
    決定實際送出的檔案：若使用者在 data/masked_images/ 提供同名的遮蔽版本，就送遮蔽版本。
    API 只接受 PNG／JPEG／WEBP；其他格式改用 image_io 讀出的影像重新編碼成 PNG。

    輸入：
        image_id：圖片 ID
        image_path：原始圖片路徑
    輸出：
        dict：data_bytes、mime_type、sent_version
    """
    masked_path = settings.VISION_MASKED_IMAGES_DIR / image_id
    if masked_path.exists():
        source_path = masked_path
        sent_version = "masked"
    else:
        source_path = image_path
        sent_version = "original"

    with open(source_path, "rb") as file:
        data_bytes = file.read()

    file_format = image_io.detect_file_format(data_bytes)
    mime_types = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
    if file_format in mime_types:
        return {"data_bytes": data_bytes, "mime_type": mime_types[file_format], "sent_version": sent_version}

    # 其他格式：重新編碼成 PNG（記錄下來，讓使用者知道送出的不是原始位元組）
    import cv2
    read_result = image_io.read_image(source_path)
    success, encoded = cv2.imencode(".png", read_result["image"])
    if not success:
        raise ValueError("無法把圖片重新編碼成 PNG")
    return {"data_bytes": encoded.tobytes(), "mime_type": "image/png",
            "sent_version": sent_version + "_reencoded_png"}


def parse_vision_response(response):
    """
    從 Responses API 的回應取出 JSON 結果；處理拒答與未完成的情況。

    輸入：
        response：client.responses.create() 的回傳值
    輸出：
        dict（符合 VISION_RESPONSE_SCHEMA）
    失敗時：
        丟出 ValueError，訊息說明原因
    """
    if getattr(response, "status", None) == "incomplete":
        raise ValueError(f"回應未完成：{getattr(response, 'incomplete_details', '')}")

    for item in getattr(response, "output", []) or []:
        if getattr(item, "type", None) != "message":
            continue
        for part in getattr(item, "content", []) or []:
            if getattr(part, "type", None) == "refusal":
                raise ValueError(f"模型拒絕回答：{part.refusal}")

    return json.loads(response.output_text)


def call_vision_api(client, model_name, image_id, image_path):
    """
    對一張圖片呼叫 Vision API（OpenAI Responses API + Structured Outputs）。

    輸入：
        client：openai.OpenAI() 物件
        model_name：模型名稱（來自 .env 的 OPENAI_VISION_MODEL）
        image_id：圖片 ID
        image_path：原始圖片路徑
    輸出：
        (結果 dict, 送出資訊 dict)
    """
    sent = choose_image_to_send(image_id, image_path)
    encoded_image = base64.b64encode(sent["data_bytes"]).decode("utf-8")
    data_url = f"data:{sent['mime_type']};base64,{encoded_image}"

    response = client.responses.create(
        model=model_name,
        input=[{
            "role": "user",
            "content": [
                {"type": "input_text", "text": build_vision_prompt(image_id)},
                {"type": "input_image", "image_url": data_url, "detail": settings.VISION_IMAGE_DETAIL},
            ],
        }],
        text={"format": {
            "type": "json_schema",
            "name": "road_sign_transcription",
            "schema": VISION_RESPONSE_SCHEMA,
            "strict": True,
        }},
    )
    result = parse_vision_response(response)
    sent_info = {
        "sent_version": sent["sent_version"],
        "sent_file_sha256": image_io.compute_sha256_of_bytes(sent["data_bytes"]),
    }
    return result, sent_info


def append_vision_log(row):
    """
    把一次送出紀錄附加到 data/annotations/vision_api_log.csv（隱私紀錄，不覆蓋）。

    輸入：
        row：dict（欄位見 VISION_LOG_COLUMNS）
    輸出：
        無
    """
    _, existing_rows = file_utils.read_csv_rows(VISION_LOG_CSV)
    existing_rows.append(row)
    file_utils.write_csv_rows(VISION_LOG_CSV, VISION_LOG_COLUMNS, existing_rows)


def select_images_for_vision(rows, mode):
    """
    選出要送 Vision API 的圖片：還沒有 AI 草稿（ai_generated_at 空白）且圖片存在。

    輸入：
        rows：合併後的 image_review.csv 列
        mode："sample" 或 "batch"
    輸出：
        image_id 清單
    """
    candidates = []
    for row in rows:
        if (row.get("ai_generated_at") or "").strip() != "":
            continue
        if row.get("file_status") == "missing":
            continue
        candidates.append(row["image_id"])
    if mode == "sample":
        return candidates[:settings.VISION_SAMPLE_LIMIT]
    return candidates


def ask_user_confirmation(image_count, model_name, input_function=input):
    """
    在終端機列出將送出的圖片數量，要求使用者輸入 YES 確認。

    輸入：
        image_count：將送出的圖片數
        model_name：模型名稱
        input_function：讀取輸入的函式（測試時可替換）
    輸出：
        True（使用者輸入 YES）或 False
    """
    print(f"[ground_truth] 即將把 {image_count} 張圖片送到 Vision API（模型：{model_name}）。")
    print("[ground_truth] 道路圖片可能含車牌或行人。")
    answer = input_function("[ground_truth] 確認送出請輸入 YES，其他任何輸入都會取消：")
    return answer.strip() == "YES"


def run_vision_api(rows, run_id, mode, input_function=input, client=None):
    """
    依 VISION_API_MODE 產生 AI 草稿。mode = "off" 時完全不呼叫、也不匯入 openai。

    輸入：
        rows：合併後的 image_review.csv 列
        run_id：Run ID
        mode："off"、"sample" 或 "batch"
        input_function：讀取使用者確認的函式（測試時可替換）
        client：OpenAI client（測試時可替換；None 時自動建立）
    輸出：
        dict，image_id → {ai_* 欄位: 值}；沒有呼叫時是空 dict
    """
    if mode == "off":
        print("[ground_truth] VISION_API_MODE = off：不呼叫 Vision API")
        return {}
    if mode not in ("sample", "batch"):
        print(f"[ground_truth] VISION_API_MODE「{mode}」無效，視為 off")
        return {}

    if client is None:
        from dotenv import load_dotenv
        load_dotenv(settings.PROJECT_ROOT / ".env")
        if os.environ.get("OPENAI_API_KEY", "").strip() == "":
            print("[ground_truth] 找不到 OPENAI_API_KEY（.env），略過 Vision API，其他分析照常執行")
            return {}
    model_name = os.environ.get("OPENAI_VISION_MODEL", "").strip()
    if model_name == "":
        print("[ground_truth] 找不到 OPENAI_VISION_MODEL（.env），略過 Vision API")
        return {}

    image_ids = select_images_for_vision(rows, mode)
    if len(image_ids) == 0:
        print("[ground_truth] 沒有需要產生 AI 草稿的圖片")
        return {}

    # 任何真實送出都要在終端機確認（sample 與 batch 都要）
    if not ask_user_confirmation(len(image_ids), model_name, input_function):
        print("[ground_truth] 使用者取消，未送出任何圖片")
        return {}

    if client is None:
        from openai import OpenAI
        client = OpenAI()  # 從環境變數讀取 OPENAI_API_KEY；Key 不寫進程式或 log

    sha_by_id = {}
    for row in rows:
        sha_by_id[row["image_id"]] = row["sha256"]

    ai_results = {}
    for index, image_id in enumerate(image_ids, start=1):
        image_sha256 = sha_by_id[image_id]
        cache_key = file_utils.hash_text(f"{image_sha256}|{model_name}|{settings.VISION_PROMPT_VERSION}")
        cache_path = VISION_CACHE_DIR / f"{cache_key}.json"
        cached = file_utils.read_json(cache_path)

        if cached is not None:
            result = cached["result"]
            generated_at = cached["generated_at"]
            print(f"[ground_truth] {index}/{len(image_ids)} {image_id} 使用快取")
        else:
            log_row = {
                "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "run_id": run_id, "image_id": image_id, "image_sha256": image_sha256,
                "sent_version": None, "sent_file_sha256": None,
                "model": model_name, "prompt_version": settings.VISION_PROMPT_VERSION,
                "status": "", "error_message": "",
            }
            try:
                image_path = image_io.image_id_to_path(image_id)
                result, sent_info = call_vision_api(client, model_name, image_id, image_path)
                log_row["sent_version"] = sent_info["sent_version"]
                log_row["sent_file_sha256"] = sent_info["sent_file_sha256"]
                log_row["status"] = "success"
                append_vision_log(log_row)
            except Exception as error:
                log_row["status"] = "failed"
                log_row["error_message"] = str(error)
                append_vision_log(log_row)
                file_utils.log_error(run_id, image_id, "ground_truth", f"Vision API 失敗：{error}")
                print(f"[ground_truth] {index}/{len(image_ids)} {image_id} 失敗：{error}")
                continue
            generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            file_utils.write_json(cache_path, {"cache_key": cache_key, "generated_at": generated_at,
                                               "model": model_name, "result": result})
            print(f"[ground_truth] {index}/{len(image_ids)} {image_id} 完成")

        ai_results[image_id] = {
            "ai_draft_text": result.get("transcription", ""),
            "ai_uncertain_parts": json.dumps(result.get("uncertain_parts", []), ensure_ascii=False),
            "ai_readability_status": result.get("readability_status", ""),
            "ai_model": model_name,
            "ai_prompt_version": settings.VISION_PROMPT_VERSION,
            "ai_generated_at": generated_at,
        }
    return ai_results


# ============================================================
# 3. 階段入口：ground_truth
# ============================================================

def run_ground_truth(run_id, input_function=input):
    """
    階段 ground_truth：合併 image_review.csv（必要時呼叫 Vision API），有變更才寫入。

    輸入：
        run_id：Run ID
        input_function：讀取使用者確認的函式（測試時可替換）
    輸出：
        dict：變更摘要
    """
    current_images = {}
    for image_id, image_path in image_io.list_images():
        current_images[image_id] = image_io.compute_image_sha256(image_path)

    fieldnames, existing_rows = file_utils.read_csv_rows(settings.IMAGE_REVIEW_CSV)

    # 保留使用者自己加的欄位
    output_columns = list(REVIEW_COLUMNS)
    for name in fieldnames:
        if name not in output_columns:
            output_columns.append(name)

    merged_rows, summary = merge_review_rows(existing_rows, current_images)
    ai_results = run_vision_api(merged_rows, run_id, settings.VISION_API_MODE, input_function)
    merged_rows = apply_ai_results(merged_rows, ai_results)
    summary["ai_generated"] = len(ai_results)

    for message in find_invalid_values(merged_rows):
        print(f"[ground_truth] 提醒：{message}")

    old_text = rows_as_text(output_columns, existing_rows)
    new_text = rows_as_text(output_columns, merged_rows)
    if old_text != new_text or not settings.IMAGE_REVIEW_CSV.exists():
        backup_path = file_utils.write_human_csv(settings.IMAGE_REVIEW_CSV, output_columns, merged_rows)
        if backup_path is not None:
            print(f"[ground_truth] 已備份舊檔：{backup_path}")
        print(f"[ground_truth] 已更新 {settings.IMAGE_REVIEW_CSV}")
    else:
        print("[ground_truth] image_review.csv 沒有變更，不寫入")

    print(f"[ground_truth] 新增 {summary['new']}、SHA256 改變 {summary['hash_changed']}、"
          f"圖片消失 {summary['missing']}、未變 {summary['unchanged']}、AI 草稿 {summary['ai_generated']}")
    return summary
