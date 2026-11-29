"""
逐字框選工具（Tkinter）（FINAL_DEV_PROMPT.md 第 9.1、9.3 節）。

用途：
    在 Pilot 圖片上，每個字畫一個軸對齊矩形（緊貼該字筆畫的外緣），
    存到 data/annotations/character_boxes.csv。

座標規則（存檔一律使用這個規則）：
    - 原始圖片的像素座標（EXIF 校正後，和 image_io.read_image() 讀出的陣列相同），整數。
    - x_min、y_min「含」；x_max、y_max「不含」。
      例：只框住第 3 欄、第 5 列這 1 個像素 → x_min = 3, x_max = 4, y_min = 5, y_max = 6。
    - Width = x_max − x_min，Height = y_max − y_min，Area = Width × Height
      （Area 是框的面積，不是筆畫實際佔用的像素數）。

顯示方式：
    - 顯示的影像就是 image_io.read_image() 讀出的同一份陣列，
      只用「最近鄰」放大（每個原始像素變成一塊方格，不內插、不做任何增強）。
    - 縮放倍率最小 1 倍（不縮小）。
    - 「顯示的是哪個原始像素」和「滑鼠點到的是哪個原始像素」用同一個公式計算
      （display_to_pixel 與 make_display_index），所以看到的和存下來的一定一致。

自動草稿的檢查（PROGRESS.md D25、D26）：
    - auto_character_boxes.py 產生的框（annotation_method = auto_draft，box_status = draft）開啟時直接顯示；
      low_confidence 的 draft 框用洋紅色粗線，其他 draft 框橘色，verified 綠色。
    - 拖曳邊界或改字 → annotation_method 自動改成 auto_edited；auto_x_min 等四欄（原始自動座標）永遠不改。
    - 自己畫的新框 → annotation_method = manual。
    - 狀態列顯示這張圖的「自動框數／Ground Truth 字數／low_confidence 數」。
    - 「下一張未檢查的圖片」：跳到下一張還有 draft 框（或完全沒有框）的圖。
    - 「本張全部 → verified」在還有 draft 自動框時會先要求確認「已逐框檢查」。

執行：
    python src/main.py --stage character_tool
        正式使用：只開啟 pilot_images.csv 列出的圖片，存到 character_boxes.csv。
    python src/character_annotation.py --test-images sign_01.png sign_30.png
        測試用（例如 DPI 測試）：可開任何圖片，結果存到 logs/character_boxes_test.csv（不進 Git）。
"""

import argparse
import ctypes
import math
import sys
import time
from pathlib import Path

import numpy as np

# 直接執行本檔（測試模式）時，讓 Python 找得到 config/ 與 src/ 底下的模組
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from config import settings  # noqa: E402
import file_utils  # noqa: E402
import image_io  # noqa: E402
import ocr_evaluation  # noqa: E402


CHARACTER_BOX_COLUMNS = ["image_id", "sha256", "char_index", "char_text",
                         "x_min", "y_min", "x_max", "y_max",
                         "width_px", "height_px", "area_px2",
                         "box_status", "annotator", "notes",
                         # PROGRESS.md D25～D26：字元框自動草稿
                         "annotation_method", "confidence_flag",
                         "auto_x_min", "auto_y_min", "auto_x_max", "auto_y_max", "auto_reason"]

VALID_BOX_STATUSES = ["draft", "verified"]

# annotation_method：
#   manual       = 使用者在工具中手動畫的框
#   auto_draft   = 程式自動產生、使用者沒有改過邊界或字
#   auto_edited  = 程式自動產生、使用者拖曳過邊界或改過字
# 舊版檔案沒有這個欄位（或空白）的列，都是在自動草稿功能之前手動畫的 → manual
METHOD_MANUAL = "manual"
METHOD_AUTO_DRAFT = "auto_draft"
METHOD_AUTO_EDITED = "auto_edited"
AUTO_METHODS = [METHOD_AUTO_DRAFT, METHOD_AUTO_EDITED]

# confidence_flag：自動框才有（normal／low_confidence）；手動框是 NA
FLAG_NORMAL = "normal"
FLAG_LOW_CONFIDENCE = "low_confidence"

# 自動框的標註者欄位（使用者修改或改狀態後，會變成使用者填的標註者）
AUTO_ANNOTATOR = "auto"

# 自動產生時的原始座標欄位（之後使用者修改框也不覆蓋，用來計算人工修正量）
AUTO_COORDINATE_NAMES = ["auto_x_min", "auto_y_min", "auto_x_max", "auto_y_max"]

# 框的顏色：draft 橘色、low_confidence 的 draft 洋紅色（粗線）、verified 綠色、目前選取的框紅色
COLOR_DRAFT = "#ff8c00"
COLOR_LOW_CONFIDENCE = "#d500f9"
COLOR_VERIFIED = "#00c853"
COLOR_SELECTED = "#ff1744"


# ============================================================
# 1. 座標換算（純函式，不需要視窗，單元測試直接測這裡）
# ============================================================

def get_display_size(size, zoom):
    """
    原始圖片的寬（或高）放大後，在畫面上佔幾個螢幕像素。

    輸入：
        size：原始寬或高（px）
        zoom：縮放倍率（≥ 1）
    輸出：
        整數（至少 1）
    """
    display_size = int(round(size * zoom))
    if display_size < 1:
        display_size = 1
    return display_size


def display_to_pixel(display_value, zoom, size):
    """
    把畫布（螢幕）座標換算成原始圖片的像素編號。

    做法：
        滑鼠座標 display_value 指向第 floor(display_value) 個螢幕像素；
        取這個螢幕像素的中心（+ 0.5）除以倍率，再無條件捨去，就是原始像素編號。
        make_display_index() 用同一個公式決定每個螢幕像素顯示哪個原始像素，
        所以「看到的像素」和「記錄的座標」一定一致。

    輸入：
        display_value：畫布座標（可以是小數）
        zoom：縮放倍率
        size：原始寬或高（用來把結果限制在圖片範圍內）
    輸出：
        0 ～ size − 1 的整數
    """
    display_pixel = math.floor(display_value)
    # 原始像素編號 = floor((螢幕像素中心) / 倍率)
    pixel = math.floor((display_pixel + 0.5) / zoom)
    # 滑鼠拖到圖片外面時，限制在圖片範圍內
    if pixel < 0:
        pixel = 0
    if pixel > size - 1:
        pixel = size - 1
    return pixel


def make_display_index(size, zoom):
    """
    計算每個螢幕像素要顯示哪個原始像素（最近鄰放大用）。

    公式和 display_to_pixel() 相同：原始像素編號 = floor((螢幕像素編號 + 0.5) / 倍率)。

    輸入：
        size：原始寬或高
        zoom：縮放倍率
    輸出：
        numpy 整數陣列，長度 = get_display_size(size, zoom)
    """
    display_size = get_display_size(size, zoom)
    display_pixels = np.arange(display_size)
    indices = np.floor((display_pixels + 0.5) / zoom).astype(np.int64)
    indices = np.clip(indices, 0, size - 1)
    return indices


def make_display_image(image_bgr, zoom):
    """
    用最近鄰把影像放大，並從 BGR 轉成 RGB（Tkinter 顯示用）。
    只改變顯示大小，不改變任何像素值。

    輸入：
        image_bgr：image_io.read_image() 讀出的 8-bit BGR 陣列
        zoom：縮放倍率
    輸出：
        放大後的 RGB 陣列
    """
    height, width = image_bgr.shape[:2]
    row_index = make_display_index(height, zoom)
    column_index = make_display_index(width, zoom)
    enlarged = image_bgr[row_index][:, column_index]
    # OpenCV 是 B、G、R 順序；顯示要用 R、G、B
    rgb = enlarged[:, :, ::-1]
    return np.ascontiguousarray(rgb)


def pixel_box_to_display(box, zoom):
    """
    把原始像素座標的框換算成畫布上的矩形邊界。

    輸入：
        box：(x_min, y_min, x_max, y_max)，max 不含
        zoom：縮放倍率
    輸出：
        (left, top, right, bottom)：畫布座標（小數）
    """
    x_min, y_min, x_max, y_max = box
    return (x_min * zoom, y_min * zoom, x_max * zoom, y_max * zoom)


def drag_to_pixel_box(start_x, start_y, end_x, end_y, zoom, width, height):
    """
    把滑鼠拖曳的起點、終點（畫布座標）換算成原始像素座標的框。
    起點和終點所在的原始像素都包含在框內（往任何方向拖曳都可以）。

    輸入：
        start_x、start_y、end_x、end_y：畫布座標
        zoom：縮放倍率
        width、height：原始圖片寬、高
    輸出：
        (x_min, y_min, x_max, y_max)，max 不含
    """
    start_pixel_x = display_to_pixel(start_x, zoom, width)
    start_pixel_y = display_to_pixel(start_y, zoom, height)
    end_pixel_x = display_to_pixel(end_x, zoom, width)
    end_pixel_y = display_to_pixel(end_y, zoom, height)

    x_min = min(start_pixel_x, end_pixel_x)
    y_min = min(start_pixel_y, end_pixel_y)
    # max 不含，所以最右（最下）那個像素的編號再 + 1
    x_max = max(start_pixel_x, end_pixel_x) + 1
    y_max = max(start_pixel_y, end_pixel_y) + 1
    return (x_min, y_min, x_max, y_max)


def display_to_boundary(display_value, zoom, size, side):
    """
    把畫布座標換算成最接近的「像素邊界」編號（0 ～ size）。拖曳框的邊緣時使用：
    邊線會跳到離滑鼠最近的像素邊界，所以抓住邊線、不移動，框就不會改變。

    邊界 b 是第 b − 1 個像素和第 b 個像素之間的線，在畫面上的位置是 b × 倍率。

    剛好在兩條邊界正中間（只會發生在 1 倍、滑鼠在某個像素上）時：
        side = "start"（左、上邊）→ 選前面的邊界：滑鼠所在像素成為框內第一個像素
        side = "end"（右、下邊）→ 選後面的邊界：滑鼠所在像素成為框內最後一個像素
    這樣 1 倍時的行為和「畫新框」一樣：滑鼠所在的像素一定包含在框內。

    輸入：
        display_value：畫布座標
        zoom：縮放倍率
        size：原始寬或高
        side："start" 或 "end"
    輸出：
        0 ～ size 的整數
    """
    # 滑鼠所在螢幕像素的中心，換算成原始座標（小數）
    position = (math.floor(display_value) + 0.5) / zoom
    if side == "start":
        # 四捨五入，剛好 .5 時往小的方向
        boundary = math.ceil(position - 0.5)
    else:
        # 四捨五入，剛好 .5 時往大的方向
        boundary = math.floor(position + 0.5)
    if boundary < 0:
        boundary = 0
    if boundary > size:
        boundary = size
    return boundary


def resize_box_edges(box, edges, cursor_x, cursor_y, zoom, width, height):
    """
    拖曳框的邊緣：把指定的邊移到離滑鼠最近的像素邊界（display_to_boundary）。
    框至少保留 1 × 1 像素。

    輸入：
        box：(x_min, y_min, x_max, y_max)
        edges：要移動的邊，集合，元素是 "left"、"right"、"top"、"bottom"
        cursor_x、cursor_y：滑鼠的畫布座標
        zoom：縮放倍率
        width、height：原始圖片寬、高
    輸出：
        新的 (x_min, y_min, x_max, y_max)
    """
    x_min, y_min, x_max, y_max = box

    if "left" in edges:
        x_min = min(display_to_boundary(cursor_x, zoom, width, "start"), x_max - 1)
    if "right" in edges:
        x_max = max(display_to_boundary(cursor_x, zoom, width, "end"), x_min + 1)
    if "top" in edges:
        y_min = min(display_to_boundary(cursor_y, zoom, height, "start"), y_max - 1)
    if "bottom" in edges:
        y_max = max(display_to_boundary(cursor_y, zoom, height, "end"), y_min + 1)
    return (x_min, y_min, x_max, y_max)


def find_edges_near(box, zoom, cursor_x, cursor_y, grab_distance):
    """
    找出滑鼠靠近框的哪幾條邊（用來決定拖曳是不是在調整框）。
    框很小時，抓取範圍會縮小到框寬（高）的 1/3，避免點框內部也變成調整邊緣。

    輸入：
        box：(x_min, y_min, x_max, y_max)
        zoom：縮放倍率
        cursor_x、cursor_y：滑鼠的畫布座標
        grab_distance：最大抓取距離（螢幕 px）
    輸出：
        集合，可能包含 "left"／"right" 其中一個與 "top"／"bottom" 其中一個；不靠近任何邊時是空集合
    """
    left, top, right, bottom = pixel_box_to_display(box, zoom)
    grab_x = max(2.0, min(grab_distance, (right - left) / 3.0))
    grab_y = max(2.0, min(grab_distance, (bottom - top) / 3.0))

    within_x_range = (left - grab_x) <= cursor_x <= (right + grab_x)
    within_y_range = (top - grab_y) <= cursor_y <= (bottom + grab_y)

    edges = set()
    if within_y_range and abs(cursor_x - left) <= grab_x:
        edges.add("left")
    elif within_y_range and abs(cursor_x - right) <= grab_x:
        edges.add("right")
    if within_x_range and abs(cursor_y - top) <= grab_y:
        edges.add("top")
    elif within_x_range and abs(cursor_y - bottom) <= grab_y:
        edges.add("bottom")
    return edges


def find_box_at(boxes, zoom, cursor_x, cursor_y):
    """
    找出滑鼠位置在哪個框裡面；同時在好幾個框裡面時，選面積最小的（最精確的那個）。

    輸入：
        boxes：框的清單（每個框是 dict，含 x_min、y_min、x_max、y_max）
        zoom：縮放倍率
        cursor_x、cursor_y：滑鼠的畫布座標
    輸出：
        框在清單中的位置；不在任何框裡面時回傳 None
    """
    best_index = None
    best_area = None
    for index, box in enumerate(boxes):
        left, top, right, bottom = pixel_box_to_display(box_coordinates(box), zoom)
        if left <= cursor_x < right and top <= cursor_y < bottom:
            area = (box["x_max"] - box["x_min"]) * (box["y_max"] - box["y_min"])
            if best_area is None or area < best_area:
                best_index = index
                best_area = area
    return best_index


def box_coordinates(box):
    """
    取出框的四個座標。

    輸入：
        box：dict，含 x_min、y_min、x_max、y_max
    輸出：
        (x_min, y_min, x_max, y_max)
    """
    return (box["x_min"], box["y_min"], box["x_max"], box["y_max"])


# ============================================================
# 2. character_boxes.csv 讀寫（純函式）
# ============================================================

def parse_int(text):
    """
    把 CSV 文字轉成整數；不是整數時回傳 None。

    輸入：
        text：字串
    輸出：
        int 或 None
    """
    try:
        return int(str(text).strip())
    except ValueError:
        return None


def rows_to_boxes(rows, image_id):
    """
    從 character_boxes.csv 的列中，取出某張圖片的框，依 char_index 排序。

    輸入：
        rows：CSV 的全部列（list of dict）
        image_id：圖片 ID
    輸出：
        (boxes, problems)
        boxes：框的清單；每個框是 dict：
            char_text、x_min、y_min、x_max、y_max、box_status、annotator、notes、
            annotation_method、confidence_flag、auto_x_min、auto_y_min、auto_x_max、auto_y_max
            （自動座標沒有時為 None）、auto_reason、
            stored_sha256（CSV 記錄的 SHA256）、extra（使用者自己加的欄位）
        problems：無法讀取的列的說明（例如座標不是整數）；有問題時工具不允許修改這張圖
    """
    boxes = []
    problems = []
    for row in rows:
        if row.get("image_id", "") != image_id:
            continue

        coordinates = {}
        for name in ["x_min", "y_min", "x_max", "y_max"]:
            coordinates[name] = parse_int(row.get(name, ""))
        char_index = parse_int(row.get("char_index", ""))

        if None in coordinates.values() or char_index is None:
            problems.append(f"char_index={row.get('char_index', '')!r}：座標或 char_index 不是整數")
            continue

        extra = {}
        for name, value in row.items():
            if name not in CHARACTER_BOX_COLUMNS:
                extra[name] = value

        method = (row.get("annotation_method") or "").strip()
        if method in ("", settings.NA_VALUE):
            # 舊版檔案（自動草稿功能之前）的框都是手動畫的
            method = METHOD_MANUAL
        flag = (row.get("confidence_flag") or "").strip()
        if flag == "":
            flag = settings.NA_VALUE

        box = {
            "char_index": char_index,
            "char_text": row.get("char_text", ""),
            "x_min": coordinates["x_min"],
            "y_min": coordinates["y_min"],
            "x_max": coordinates["x_max"],
            "y_max": coordinates["y_max"],
            "box_status": row.get("box_status", "draft"),
            "annotator": row.get("annotator", ""),
            "notes": row.get("notes", ""),
            "annotation_method": method,
            "confidence_flag": flag,
            "auto_reason": (row.get("auto_reason") or settings.NA_VALUE),
            "stored_sha256": row.get("sha256", ""),
            "extra": extra,
        }
        # 自動產生時的原始座標（NA 或空白 → None）；之後使用者修改框也不會改這四欄
        for name in AUTO_COORDINATE_NAMES:
            box[name] = parse_int(row.get(name, ""))
        boxes.append(box)

    boxes.sort(key=lambda box: box["char_index"])
    return boxes, problems


def validate_box(box, width, height):
    """
    檢查一個框是否合理：座標在圖片範圍內、寬高至少 1、box_status 是 draft 或 verified，
    verified 的框必須已經填字。

    輸入：
        box：框（dict）
        width、height：原始圖片寬、高
    輸出：
        問題說明的清單；沒有問題時是空清單
    """
    problems = []
    if box["x_min"] < 0 or box["y_min"] < 0:
        problems.append("x_min 或 y_min 小於 0")
    if box["x_max"] > width or box["y_max"] > height:
        problems.append("x_max 或 y_max 超出圖片範圍")
    if box["x_max"] - box["x_min"] < 1 or box["y_max"] - box["y_min"] < 1:
        problems.append("寬或高小於 1 px")
    if box["box_status"] not in VALID_BOX_STATUSES:
        problems.append(f"box_status = {box['box_status']!r}，只能是 draft 或 verified")
    if box["box_status"] == "verified" and box["char_text"].strip() == "":
        problems.append("verified 的框必須填字（看不出是什麼字可填 ?）")
    return problems


def box_to_row(image_id, sha256, char_index, box):
    """
    把一個框轉成 character_boxes.csv 的一列（計算寬、高、面積）。

    輸入：
        image_id、sha256：圖片 ID 與目前的 SHA256
        char_index：字的順序（從 1 開始）
        box：框（dict）
    輸出：
        dict（CSV 一列）
    """
    # 寬 = x_max − x_min；高 = y_max − y_min（max 不含，所以直接相減就是像素數）
    width_px = box["x_max"] - box["x_min"]
    height_px = box["y_max"] - box["y_min"]
    # 面積 = 寬 × 高（框的面積，不是筆畫像素數）
    area_px2 = width_px * height_px

    row = {
        "image_id": image_id,
        "sha256": sha256,
        "char_index": char_index,
        "char_text": box["char_text"],
        "x_min": box["x_min"],
        "y_min": box["y_min"],
        "x_max": box["x_max"],
        "y_max": box["y_max"],
        "width_px": width_px,
        "height_px": height_px,
        "area_px2": area_px2,
        "box_status": box["box_status"],
        "annotator": box["annotator"],
        "notes": box["notes"],
        "annotation_method": box.get("annotation_method", METHOD_MANUAL),
        # 手動框沒有 confidence_flag、自動座標與原因 → 寫 NA（程式欄位「不適用」，PROGRESS.md B12）
        "confidence_flag": box.get("confidence_flag", settings.NA_VALUE),
        "auto_reason": box.get("auto_reason", settings.NA_VALUE),
    }
    for name in AUTO_COORDINATE_NAMES:
        row[name] = box.get(name)
    for name, value in box.get("extra", {}).items():
        row[name] = value
    return row


def make_new_manual_box(x_min, y_min, x_max, y_max, annotator, sha256):
    """
    建立一個使用者手動畫的新框（annotation_method = manual；沒有自動座標）。

    輸入：
        x_min、y_min、x_max、y_max：座標（max 不含）
        annotator：標註者
        sha256：目前圖片的 SHA256
    輸出：
        框（dict）
    """
    box = {"char_index": None, "char_text": "",
           "x_min": x_min, "y_min": y_min, "x_max": x_max, "y_max": y_max,
           "box_status": "draft", "annotator": annotator, "notes": "",
           "annotation_method": METHOD_MANUAL, "confidence_flag": settings.NA_VALUE,
           "auto_reason": settings.NA_VALUE,
           "stored_sha256": sha256, "extra": {}}
    for name in AUTO_COORDINATE_NAMES:
        box[name] = None
    return box


def mark_box_edited(box):
    """
    使用者拖曳了框的邊界或改了字：自動框（auto_draft）改成 auto_edited。
    手動框維持 manual；已經是 auto_edited 的維持不變。自動座標（auto_*）永遠不改。

    輸入：
        box：框（dict，會直接修改）
    輸出：
        無
    """
    if box.get("annotation_method") == METHOD_AUTO_DRAFT:
        box["annotation_method"] = METHOD_AUTO_EDITED


def fill_annotator_on_save(box, annotator):
    """
    儲存前補上標註者（PROGRESS.md D28）：
        - 還沒有標註者的框 → 工具中設定的代號；
        - 自動框被使用者調整過（auto_edited）或已經設為 verified，標註者卻還是 auto → 改成工具中設定的代號。
    沒動過、仍是 draft 的自動框維持 auto。框的來源由 annotation_method 記錄，auto_* 原始座標不改。

    輸入：
        box：框（dict，會直接修改）
        annotator：工具中設定的標註者代號
    輸出：
        無
    """
    if box["annotator"] == "":
        box["annotator"] = annotator
        return
    touched_by_user = (box.get("annotation_method") == METHOD_AUTO_EDITED or box["box_status"] == "verified")
    if box["annotator"] == AUTO_ANNOTATOR and touched_by_user:
        box["annotator"] = annotator


def is_auto_box(box):
    """
    判斷是不是自動產生的框（auto_draft 或 auto_edited）。

    輸入：
        box：框（dict）
    輸出：
        True／False
    """
    return box.get("annotation_method") in AUTO_METHODS


def summarize_review_counts(boxes):
    """
    統計一張圖的框：自動框數、low_confidence 數、還是 draft 的框數（狀態列與「下一張未檢查」使用）。

    輸入：
        boxes：框的清單
    輸出：
        dict：auto_count、low_confidence_count、draft_count、total
    """
    auto_count = 0
    low_count = 0
    draft_count = 0
    for box in boxes:
        if is_auto_box(box):
            auto_count = auto_count + 1
        if box.get("confidence_flag") == FLAG_LOW_CONFIDENCE:
            low_count = low_count + 1
        if box.get("box_status") != "verified":
            draft_count = draft_count + 1
    return {"auto_count": auto_count, "low_confidence_count": low_count,
            "draft_count": draft_count, "total": len(boxes)}


def image_needs_review(boxes):
    """
    判斷一張圖是不是「未檢查」：沒有任何框（需要手動框選），或還有 draft 的框。

    輸入：
        boxes：這張圖的框
    輸出：
        True／False
    """
    if len(boxes) == 0:
        return True
    for box in boxes:
        if box.get("box_status") != "verified":
            return True
    return False


def find_next_unchecked_index(image_ids, current_index, all_rows):
    """
    從目前這張的下一張開始（到最後一張後再從第一張繞回來），找第一張「未檢查」的圖。
    目前這張不算（就算它也未檢查）。

    輸入：
        image_ids：圖片清單
        current_index：目前這張的位置
        all_rows：character_boxes.csv 的全部列（重新讀取的最新內容）
    輸出：
        圖片位置；全部都檢查完時回傳 None
    """
    count = len(image_ids)
    for step in range(1, count):
        index = (current_index + step) % count
        boxes, problems = rows_to_boxes(all_rows, image_ids[index])
        if len(problems) > 0 or image_needs_review(boxes):
            return index
    return None


def ground_truth_target_count(review_row):
    """
    從 image_review.csv 的一列算出 Ground Truth 要框的字數 N（中文字 + 數字 + ?），給狀態列顯示。

    輸入：
        review_row：image_review.csv 中這張圖的列（沒有時為 None）
    輸出：
        (N 或 None, 說明文字)；N 為 None 時，說明文字是原因
    """
    if review_row is None:
        return None, "image_review.csv 沒有這張圖"
    if review_row.get("review_status") != "verified":
        return None, "Ground Truth 尚未 verified"
    text = review_row.get("final_ground_truth_text", "")
    if "*" in text:
        return None, "Ground Truth 含 *（字數不明）"
    # 在這裡才 import，避免模組互相 import
    import auto_character_boxes
    return auto_character_boxes.count_target_characters(text), ""


def fill_missing_new_columns(row):
    """
    舊版 character_boxes.csv（自動草稿功能之前）的列沒有 annotation_method 等欄位：
    這些框都是手動畫的，所以 annotation_method 補 manual；confidence_flag、auto_*、auto_reason 補 NA。
    已經有值的欄位不改；其他欄位一個字都不改。

    輸入：
        row：CSV 的一列（dict，會直接修改）
    輸出：
        無
    """
    if (row.get("annotation_method") or "").strip() in ("", settings.NA_VALUE):
        row["annotation_method"] = METHOD_MANUAL
    for name in ["confidence_flag", "auto_reason"] + AUTO_COORDINATE_NAMES:
        if (row.get(name) or "").strip() == "":
            row[name] = settings.NA_VALUE


def replace_image_rows(all_rows, image_id, new_rows):
    """
    只替換某張圖片的列，其他圖片的列保持原樣與原本的順序。
    這張圖的新列放在它原本第一列的位置；原本沒有這張圖時，放在最後。

    輸入：
        all_rows：CSV 的全部列
        image_id：要替換的圖片
        new_rows：這張圖片的新列
    輸出：
        新的全部列（list）
    """
    merged = []
    inserted = False
    for row in all_rows:
        if row.get("image_id", "") == image_id:
            if not inserted:
                merged.extend(new_rows)
                inserted = True
            continue
        merged.append(row)
    if not inserted:
        merged.extend(new_rows)
    return merged


def save_image_boxes(csv_path, image_id, sha256, boxes):
    """
    把一張圖片的框寫進 character_boxes.csv：
    重新讀取目前的檔案、只替換這張圖片的列、保留使用者自己加的欄位，寫入前先備份。

    輸入：
        csv_path：CSV 路徑
        image_id、sha256：圖片 ID 與目前的 SHA256
        boxes：這張圖片的框（清單順序就是 char_index 順序）
    輸出：
        備份檔路徑（沒有舊檔時為 None）
    """
    fieldnames, all_rows = file_utils.read_csv_rows(csv_path)
    # 舊版檔案的列補上新欄位（manual／NA），其他欄位不變
    for row in all_rows:
        fill_missing_new_columns(row)

    output_columns = list(CHARACTER_BOX_COLUMNS)
    for name in fieldnames:
        if name not in output_columns:
            output_columns.append(name)

    new_rows = []
    for position, box in enumerate(boxes):
        row = box_to_row(image_id, sha256, position + 1, box)
        # 使用者自己加的欄位，新框留空白（人工欄位尚未填寫 = 空白）
        for name in output_columns:
            if name not in row:
                row[name] = ""
        new_rows.append(row)

    merged_rows = replace_image_rows(all_rows, image_id, new_rows)
    return file_utils.write_human_csv(csv_path, output_columns, merged_rows)


def sort_boxes_reading_order(boxes):
    """
    依「由上到下；同一行由左到右」排序框，規則和 OCR 文字排序完全相同
    （直接使用 ocr_evaluation.sort_regions()）。

    輸入：
        boxes：框的清單
    輸出：
        排序後的新清單
    """
    regions = []
    for box in boxes:
        polygon = [[box["x_min"], box["y_min"]], [box["x_max"], box["y_min"]],
                   [box["x_max"], box["y_max"]], [box["x_min"], box["y_max"]]]
        regions.append({"text": box["char_text"], "polygon": polygon, "box": box})
    sorted_regions = ocr_evaluation.sort_regions(regions)
    sorted_boxes = []
    for region in sorted_regions:
        sorted_boxes.append(region["box"])
    return sorted_boxes


def contains_latin_letter(text):
    """
    判斷文字裡有沒有英文字母（A～Z、a～z，含全形，先做 NFKC 正規化）。
    PROGRESS.md D16：英文字母不逐字框選，只框中文字和數字。

    輸入：
        text：字串
    輸出：
        True／False
    """
    import unicodedata
    normalized = unicodedata.normalize("NFKC", text)
    for character in normalized:
        if ("A" <= character <= "Z") or ("a" <= character <= "z"):
            return True
    return False


def box_color(box, is_selected):
    """
    決定框在畫面上的顏色與線寬。
        選取中 → 紅色、2 px
        verified → 綠色、1 px
        draft 且 low_confidence → 洋紅色、3 px（一眼就看得出來要特別檢查）
        其他 draft → 橘色、1 px

    輸入：
        box：框（dict）
        is_selected：是不是目前選取的框
    輸出：
        (顏色, 線寬)
    """
    if is_selected:
        return COLOR_SELECTED, 2
    if box["box_status"] == "verified":
        return COLOR_VERIFIED, 1
    if box.get("confidence_flag") == FLAG_LOW_CONFIDENCE:
        return COLOR_LOW_CONFIDENCE, 3
    return COLOR_DRAFT, 1


def describe_method(box):
    """
    框清單中顯示的「來源」短字：手動／自動／自動改過，low_confidence 再加「！」。

    輸入：
        box：框（dict）
    輸出：
        字串
    """
    names = {METHOD_MANUAL: "手動", METHOD_AUTO_DRAFT: "自動", METHOD_AUTO_EDITED: "自動改過"}
    text = names.get(box.get("annotation_method"), str(box.get("annotation_method")))
    if box.get("confidence_flag") == FLAG_LOW_CONFIDENCE:
        text = text + "！低信心"
    return text


def load_pilot_image_ids(csv_path):
    """
    讀取 pilot_images.csv 中仍在 Pilot 的 image_id（重複的只保留第一次出現）。
    in_pilot = no 的列（已移出 Pilot，PROGRESS.md D29）不列入；沒有 in_pilot 欄位或空白時視為 yes。

    輸入：
        csv_path：pilot_images.csv 路徑
    輸出：
        image_id 清單；檔案不存在時是空清單
    """
    _, rows = file_utils.read_csv_rows(csv_path)
    image_ids = []
    for row in rows:
        image_id = row.get("image_id", "").strip()
        in_pilot = (row.get("in_pilot") or "").strip().lower()
        if in_pilot == "no":
            continue
        if image_id != "" and image_id not in image_ids:
            image_ids.append(image_id)
    return image_ids


def choose_fit_zoom(width, height, view_width, view_height, zoom_levels, max_display_side):
    """
    選出能讓整張圖放進視窗的最大縮放倍率（至少 1 倍）。

    輸入：
        width、height：原始圖片寬、高
        view_width、view_height：畫布可見範圍（螢幕 px）
        zoom_levels：可選的倍率清單
        max_display_side：放大後最長邊上限
    輸出：
        倍率
    """
    best_zoom = zoom_levels[0]
    for zoom in allowed_zoom_levels(width, height, zoom_levels, max_display_side):
        fits_view = (get_display_size(width, zoom) <= view_width
                     and get_display_size(height, zoom) <= view_height)
        if fits_view:
            best_zoom = zoom
    return best_zoom


def allowed_zoom_levels(width, height, zoom_levels, max_display_side):
    """
    過濾掉放大後太大（超過 max_display_side）的倍率；1 倍永遠保留。

    輸入：
        width、height：原始圖片寬、高
        zoom_levels：倍率清單
        max_display_side：放大後最長邊上限
    輸出：
        可用的倍率清單
    """
    allowed = []
    for zoom in zoom_levels:
        longest_side = max(get_display_size(width, zoom), get_display_size(height, zoom))
        if zoom == 1 or longest_side <= max_display_side:
            allowed.append(zoom)
    return allowed


# ============================================================
# 3. Windows DPI 設定（必須在建立主視窗之前呼叫）
# ============================================================

def set_windows_dpi_awareness():
    """
    讓 Windows 不要自動放大（模糊化）視窗，畫布座標才會等於實際螢幕像素。
    先試 Per-Monitor DPI Aware（Windows 8.1 以上），失敗時改用舊版 SetProcessDPIAware()。

    輸入：無
    輸出：
        說明設定結果的文字（顯示在工具的狀態列，DPI 測試時請記錄）
    """
    if sys.platform != "win32":
        return "非 Windows，不需要設定 DPI"

    # 2 = PROCESS_PER_MONITOR_DPI_AWARE；回傳 0 代表成功
    try:
        result = ctypes.windll.shcore.SetProcessDpiAwareness(2)
        if result == 0:
            return "DPI 設定：SetProcessDpiAwareness(2) 成功（Per-Monitor）"
        first_message = f"SetProcessDpiAwareness(2) 回傳 {result & 0xFFFFFFFF:#x}"
    except (AttributeError, OSError) as error:
        first_message = f"SetProcessDpiAwareness 無法使用（{error}）"

    # 備援：舊版 API（Windows Vista 以上）；回傳非 0 代表成功
    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            return f"DPI 設定：{first_message}；改用 SetProcessDPIAware() 成功"
        return f"DPI 設定：{first_message}；SetProcessDPIAware() 也失敗"
    except (AttributeError, OSError) as error:
        return f"DPI 設定：{first_message}；SetProcessDPIAware() 無法使用（{error}）"


# ============================================================
# 4. Tkinter 視窗
#    Tkinter 的按鈕、滑鼠事件需要共用「目前的圖片、框、縮放倍率」等狀態，
#    所以這裡用一個 class 把狀態集中管理；座標計算全部呼叫上面的純函式。
# ============================================================

class CharacterAnnotationApp:
    """逐字框選視窗。"""

    def __init__(self, root, image_ids, csv_path, dpi_message, review_csv=None):
        """
        建立視窗並開啟第一張圖片。

        輸入：
            root：tkinter.Tk()
            image_ids：要框選的圖片 ID 清單
            csv_path：character_boxes.csv 的路徑
            dpi_message：set_windows_dpi_awareness() 的結果文字
            review_csv：image_review.csv 的路徑（狀態列顯示 Ground Truth 字數用）；None 時使用正式路徑
        輸出：無
        """
        import tkinter as tk

        self.tk = tk
        self.root = root
        self.image_ids = list(image_ids)
        self.csv_path = csv_path
        self.dpi_message = dpi_message

        if review_csv is None:
            review_csv = settings.IMAGE_REVIEW_CSV
        _, review_rows = file_utils.read_csv_rows(review_csv)
        self.review_by_id = {}
        for review_row in review_rows:
            self.review_by_id[review_row.get("image_id", "")] = review_row

        self.current_index = 0
        self.image_id = None
        self.image = None
        self.sha256 = None
        self.width = 0
        self.height = 0
        self.zoom = 1
        self.boxes = []
        self.selected = None
        self.dirty = False
        self.read_only = False
        self.sha_mismatch = False
        self.saved_count = 0

        self.photo = None
        self.photo_zoom = None
        self.drag_mode = None
        self.drag_start = None
        self.drag_edges = set()
        self.drag_moved = False
        self.preview_item = None
        self.image_opened_at = time.monotonic()
        self.timer_job = None

        self.build_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        # 先讓視窗真正顯示出來，畫布才有實際大小（用來決定「適合視窗」的倍率）
        self.root.update()

        # 開啟第一張讀得到的圖片；全部讀不到時 opened = False，由呼叫的人關閉視窗
        self.opened = False
        for index in range(len(self.image_ids)):
            if self.load_image(index):
                self.opened = True
                break
        if self.opened:
            self.update_timer()

    # ---------- 版面 ----------

    def build_widgets(self):
        """
        建立所有按鈕、畫布與右側的框清單。

        輸入：無
        輸出：無
        """
        tk = self.tk
        self.root.title("逐字框選工具")
        # 視窗大小：最大 1280 × 820，但不超過螢幕（扣掉工作列的空間）
        window_width = min(1280, self.root.winfo_screenwidth() - 40)
        window_height = min(820, self.root.winfo_screenheight() - 100)
        self.root.geometry(f"{window_width}x{window_height}+10+10")

        # 上方工具列
        toolbar = tk.Frame(self.root)
        toolbar.pack(side="top", fill="x", padx=4, pady=4)
        tk.Button(toolbar, text="◀ 上一張", command=self.go_previous).pack(side="left")
        tk.Button(toolbar, text="下一張 ▶", command=self.go_next).pack(side="left", padx=(4, 4))
        tk.Button(toolbar, text="下一張未檢查的圖片 ⏭", command=self.go_next_unchecked).pack(side="left", padx=(0, 12))
        tk.Button(toolbar, text="－", width=3, command=self.zoom_out).pack(side="left")
        tk.Button(toolbar, text="＋", width=3, command=self.zoom_in).pack(side="left")
        tk.Button(toolbar, text="適合視窗", command=self.zoom_fit).pack(side="left", padx=(4, 12))
        tk.Label(toolbar, text="標註者：").pack(side="left")
        self.annotator_var = tk.StringVar()
        tk.Entry(toolbar, textvariable=self.annotator_var, width=12).pack(side="left", padx=(0, 12))
        tk.Button(toolbar, text="儲存（Ctrl+S）", command=self.save).pack(side="left")
        self.image_label = tk.Label(toolbar, text="", anchor="w")
        self.image_label.pack(side="left", padx=12)

        # 下方狀態列
        status_bar = tk.Frame(self.root)
        status_bar.pack(side="bottom", fill="x", padx=4, pady=2)
        self.mouse_label = tk.Label(status_bar, text="滑鼠：圖片外", width=34, anchor="w")
        self.mouse_label.pack(side="left")
        self.timer_label = tk.Label(status_bar, text="", width=18, anchor="w")
        self.timer_label.pack(side="left")
        # 這張圖：自動框數／Ground Truth 字數／low_confidence 數
        self.review_label = tk.Label(status_bar, text="", anchor="w", fg="#6a1b9a")
        self.review_label.pack(side="left", padx=(0, 12))
        dpi_text = f"{self.dpi_message}；Tk 每英吋像素 = {self.root.winfo_fpixels('1i'):.1f}"
        tk.Label(status_bar, text=dpi_text, anchor="w").pack(side="left")

        # 右側：框清單與編輯欄位
        # 編輯欄位放在 controls（先 pack 在底部），框清單佔剩下的空間；
        # 視窗不夠高時，被壓縮的是框清單，按鈕永遠看得到
        side = tk.Frame(self.root, width=360)
        side.pack(side="right", fill="y", padx=4)
        controls = tk.Frame(side)
        controls.pack(side="bottom", fill="x")
        tk.Label(side, text="框清單（順序 = char_index）", anchor="w").pack(side="top", fill="x")
        self.box_list = tk.Listbox(side, width=48, height=6, exportselection=False,
                                   font=("Consolas", 10))
        self.box_list.pack(side="top", fill="both", expand=True)
        self.box_list.bind("<<ListboxSelect>>", self.on_list_select)
        self.box_list.bind("<Delete>", lambda event: self.delete_selected())

        self.selected_label = tk.Label(controls, text="選取的框：無", anchor="w", justify="left",
                                       wraplength=340)
        self.selected_label.pack(fill="x", pady=(6, 2))

        text_row = tk.Frame(controls)
        text_row.pack(fill="x")
        tk.Label(text_row, text="字：").pack(side="left")
        self.char_var = tk.StringVar()
        self.char_entry = tk.Entry(text_row, textvariable=self.char_var, width=8,
                                   font=("Microsoft JhengHei", 14))
        self.char_entry.pack(side="left")
        self.char_entry.bind("<Return>", lambda event: self.apply_text())
        tk.Label(text_row, text=" 備註：").pack(side="left")
        self.notes_var = tk.StringVar()
        notes_entry = tk.Entry(text_row, textvariable=self.notes_var, width=16)
        notes_entry.pack(side="left")
        notes_entry.bind("<Return>", lambda event: self.apply_text())

        buttons = tk.Frame(controls)
        buttons.pack(fill="x", pady=4)
        tk.Button(buttons, text="套用文字（Enter）", command=self.apply_text).pack(fill="x")
        tk.Button(buttons, text="刪除選取的框（Delete）", command=self.delete_selected).pack(fill="x")
        tk.Button(buttons, text="依閱讀順序重新排序", command=self.sort_reading_order).pack(fill="x")
        tk.Button(buttons, text="選取的框 → verified",
                  command=lambda: self.mark_selected("verified")).pack(fill="x")
        tk.Button(buttons, text="選取的框 → draft",
                  command=lambda: self.mark_selected("draft")).pack(fill="x")
        tk.Button(buttons, text="本張全部 → verified", command=self.mark_all_verified).pack(fill="x")

        self.message_label = tk.Label(controls, text="", anchor="w", justify="left",
                                      wraplength=340, fg="#b00020")
        self.message_label.pack(fill="x", pady=4)

        # 中間：畫布（含捲軸）
        # borderwidth 與 highlightthickness 設為 0：畫布座標 = 顯示影像的像素座標，沒有偏移
        canvas_frame = tk.Frame(self.root)
        canvas_frame.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(canvas_frame, background="#404040", borderwidth=0,
                                highlightthickness=0, cursor="crosshair")
        x_scroll = tk.Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview)
        y_scroll = tk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=x_scroll.set, yscrollcommand=y_scroll.set)
        x_scroll.pack(side="bottom", fill="x")
        y_scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<Delete>", lambda event: self.delete_selected())
        self.canvas.bind("<Control-MouseWheel>", self.on_ctrl_wheel)
        self.root.bind("<Control-s>", lambda event: self.save())

    # ---------- 對話框（集中在這裡，測試時可以替換） ----------

    def show_error(self, title, message):
        """顯示錯誤訊息。輸入：標題、內容。輸出：無。"""
        from tkinter import messagebox
        messagebox.showerror(title, message, parent=self.root)

    def show_warning(self, title, message):
        """顯示警告訊息。輸入：標題、內容。輸出：無。"""
        from tkinter import messagebox
        messagebox.showwarning(title, message, parent=self.root)

    def ask_yes_no(self, title, message):
        """詢問是／否。輸入：標題、內容。輸出：True／False。"""
        from tkinter import messagebox
        return messagebox.askyesno(title, message, parent=self.root)

    def ask_yes_no_cancel(self, title, message):
        """詢問是／否／取消。輸入：標題、內容。輸出：True／False／None（取消）。"""
        from tkinter import messagebox
        return messagebox.askyesnocancel(title, message, parent=self.root)

    # ---------- 開啟圖片 ----------

    def load_image(self, index):
        """
        開啟第 index 張圖片，並讀取 character_boxes.csv 中這張圖既有的框。

        輸入：
            index：圖片在 image_ids 中的位置
        輸出：
            True = 成功開啟；False = 讀圖失敗
        """
        image_id = self.image_ids[index]
        try:
            image_data = image_io.read_image(image_io.image_id_to_path(image_id))
        except image_io.ImageReadError as error:
            self.show_error("無法讀取圖片", f"{image_id}：{error}")
            return False

        _, all_rows = file_utils.read_csv_rows(self.csv_path)
        boxes, problems = rows_to_boxes(all_rows, image_id)

        self.current_index = index
        self.image_id = image_id
        self.image = image_data["image"]
        self.sha256 = image_data["sha256"]
        self.height, self.width = self.image.shape[:2]
        self.boxes = boxes
        self.selected = None
        self.dirty = False
        self.read_only = len(problems) > 0
        self.photo_zoom = None
        self.image_opened_at = time.monotonic()

        # CSV 記錄的 SHA256 和目前圖片不同：框可能已經不對應
        self.sha_mismatch = False
        for box in boxes:
            if box["stored_sha256"] != self.sha256:
                self.sha_mismatch = True

        self.message_label.config(text="")
        if self.read_only:
            self.show_error("CSV 內容有問題",
                            f"{image_id} 在 character_boxes.csv 中有無法讀取的列：\n"
                            + "\n".join(problems)
                            + "\n\n這張圖改為唯讀（不能儲存），請先修正 CSV。")
            self.message_label.config(text="唯讀：CSV 有無法讀取的列，請先修正。")
        elif self.sha_mismatch:
            self.show_warning("圖片內容已改變",
                              f"{image_id} 的 SHA256 和 character_boxes.csv 記錄的不同。\n"
                              "既有的框可能已經不對應。儲存時這張圖的所有框會改回 draft，請重新確認。")
            self.message_label.config(text="圖片 SHA256 已改變：儲存時全部框會改回 draft。")

        self.zoom = self.compute_fit_zoom()
        self.redraw()
        return True

    def compute_fit_zoom(self):
        """
        依目前畫布大小，選出能放下整張圖的最大倍率。

        輸入：無
        輸出：倍率
        """
        self.root.update_idletasks()
        view_width = max(self.canvas.winfo_width(), 200)
        view_height = max(self.canvas.winfo_height(), 200)
        return choose_fit_zoom(self.width, self.height, view_width, view_height,
                               settings.CHARACTER_TOOL_ZOOM_LEVELS,
                               settings.CHARACTER_TOOL_MAX_DISPLAY_SIDE)

    # ---------- 繪圖 ----------

    def redraw(self):
        """
        重畫影像、所有框、框清單與上方資訊。

        輸入：無
        輸出：無
        """
        from PIL import Image, ImageTk

        # 倍率改變時才重新產生放大影像（只用 image_io 讀出的同一份陣列）
        if self.photo_zoom != self.zoom:
            display_rgb = make_display_image(self.image, self.zoom)
            self.photo = ImageTk.PhotoImage(Image.fromarray(display_rgb))
            self.photo_zoom = self.zoom

        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        display_width = get_display_size(self.width, self.zoom)
        display_height = get_display_size(self.height, self.zoom)
        self.canvas.configure(scrollregion=(0, 0, display_width, display_height))

        for index, box in enumerate(self.boxes):
            self.draw_box(index, box)
        self.preview_item = None

        self.refresh_box_list()
        self.refresh_labels()

    def draw_box(self, index, box):
        """
        在畫布上畫一個框和它的編號。

        輸入：
            index：框在清單中的位置
            box：框（dict）
        輸出：無
        """
        left, top, right, bottom = pixel_box_to_display(box_coordinates(box), self.zoom)
        color, line_width = box_color(box, index == self.selected)
        self.canvas.create_rectangle(left, top, right, bottom, outline=color, width=line_width)
        self.canvas.create_text(left, top - 1, text=str(index + 1), anchor="sw",
                                fill=color, font=("Arial", 8))

    def refresh_box_list(self):
        """
        更新右側的框清單。

        輸入：無
        輸出：無
        """
        self.box_list.delete(0, "end")
        for index, box in enumerate(self.boxes):
            text = box["char_text"] if box["char_text"] != "" else "（未填）"
            width_px = box["x_max"] - box["x_min"]
            height_px = box["y_max"] - box["y_min"]
            line = (f"{index + 1:>2}. {text}  ({box['x_min']},{box['y_min']})-"
                    f"({box['x_max']},{box['y_max']})  {width_px}×{height_px}  {box['box_status']}"
                    f"  {describe_method(box)}")
            self.box_list.insert("end", line)
        if self.selected is not None:
            self.box_list.selection_set(self.selected)
            self.box_list.see(self.selected)

    def refresh_labels(self):
        """
        更新上方圖片資訊與「選取的框」說明。

        輸入：無
        輸出：無
        """
        unsaved = "（尚未儲存）" if self.dirty else ""
        self.image_label.config(
            text=(f"{self.current_index + 1} / {len(self.image_ids)}　{self.image_id}　"
                  f"{self.width}×{self.height} px　縮放 {self.zoom} 倍　框 {len(self.boxes)} 個 {unsaved}"))
        self.review_label.config(text=self.build_review_status_text())

        if self.selected is None:
            self.selected_label.config(text="選取的框：無")
            return
        box = self.boxes[self.selected]
        width_px = box["x_max"] - box["x_min"]
        height_px = box["y_max"] - box["y_min"]
        text = (f"選取的框：第 {self.selected + 1} 個（{box['box_status']}，{describe_method(box)}）\n"
                f"x_min={box['x_min']}  y_min={box['y_min']}（含）\n"
                f"x_max={box['x_max']}  y_max={box['y_max']}（不含）\n"
                f"寬 {width_px} px、高 {height_px} px")
        if box.get("confidence_flag") == FLAG_LOW_CONFIDENCE:
            text = text + f"\n低信心原因：{box.get('auto_reason', '')}"
        self.selected_label.config(text=text)

    def build_review_status_text(self):
        """
        狀態列文字：這張圖的「自動框數／Ground Truth 字數／low_confidence 數」，以及還有幾個 draft 框。

        輸入：無
        輸出：字串
        """
        counts = summarize_review_counts(self.boxes)
        expected, reason = ground_truth_target_count(self.review_by_id.get(self.image_id))
        expected_text = str(expected) if expected is not None else f"NA（{reason}）"
        return (f"自動框 {counts['auto_count']}／Ground Truth 字數 {expected_text}／"
                f"low_confidence {counts['low_confidence_count']}　（draft 還有 {counts['draft_count']} 個）")

    def update_timer(self):
        """
        每秒更新一次「本張已開啟多久」（方便記錄每張圖的框選時間）。

        輸入：無
        輸出：無
        """
        elapsed = int(time.monotonic() - self.image_opened_at)
        minutes = elapsed // 60
        seconds = elapsed % 60
        self.timer_label.config(text=f"本張已開啟 {minutes:02d}:{seconds:02d}")
        self.timer_job = self.root.after(1000, self.update_timer)

    # ---------- 滑鼠 ----------

    def event_to_canvas(self, event):
        """
        把滑鼠事件的視窗座標換成畫布座標（已考慮捲軸位置）。

        輸入：
            event：Tkinter 滑鼠事件
        輸出：
            (canvas_x, canvas_y)
        """
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def is_inside_image(self, canvas_x, canvas_y):
        """
        判斷畫布座標是否在顯示影像範圍內。

        輸入：
            canvas_x、canvas_y：畫布座標
        輸出：
            True／False
        """
        display_width = get_display_size(self.width, self.zoom)
        display_height = get_display_size(self.height, self.zoom)
        return 0 <= canvas_x < display_width and 0 <= canvas_y < display_height

    def on_press(self, event):
        """
        按下滑鼠左鍵：
            1. 靠近「選取的框」的邊緣 → 開始調整邊緣
            2. 在某個框裡面 → 選取那個框
            3. 其他位置（或按住 Shift）→ 開始畫新框

        輸入：
            event：Tkinter 滑鼠事件
        輸出：無
        """
        self.canvas.focus_set()
        canvas_x, canvas_y = self.event_to_canvas(event)
        self.drag_mode = None
        self.drag_moved = False
        if self.read_only:
            return

        shift_pressed = (event.state & 0x0001) != 0

        if self.selected is not None and not shift_pressed:
            box = self.boxes[self.selected]
            edges = find_edges_near(box_coordinates(box), self.zoom, canvas_x, canvas_y,
                                    settings.CHARACTER_TOOL_EDGE_GRAB_PX)
            if len(edges) > 0:
                self.drag_mode = "resize"
                self.drag_edges = edges
                return

        if not shift_pressed:
            hit_index = find_box_at(self.boxes, self.zoom, canvas_x, canvas_y)
            if hit_index is not None:
                self.select_box(hit_index)
                return

        if self.is_inside_image(canvas_x, canvas_y):
            self.drag_mode = "new"
            self.drag_start = (canvas_x, canvas_y)

    def on_drag(self, event):
        """
        按住左鍵拖曳：畫新框時顯示預覽；調整邊緣時即時更新框。

        輸入：
            event：Tkinter 滑鼠事件
        輸出：無
        """
        canvas_x, canvas_y = self.event_to_canvas(event)
        self.on_mouse_move(event)

        if self.drag_mode == "new":
            start_x, start_y = self.drag_start
            if math.floor(canvas_x) != math.floor(start_x) or math.floor(canvas_y) != math.floor(start_y):
                self.drag_moved = True
            box = drag_to_pixel_box(start_x, start_y, canvas_x, canvas_y,
                                    self.zoom, self.width, self.height)
            left, top, right, bottom = pixel_box_to_display(box, self.zoom)
            if self.preview_item is None:
                self.preview_item = self.canvas.create_rectangle(left, top, right, bottom,
                                                                 outline=COLOR_SELECTED, dash=(3, 2))
            else:
                self.canvas.coords(self.preview_item, left, top, right, bottom)

        elif self.drag_mode == "resize":
            box = self.boxes[self.selected]
            new_coordinates = resize_box_edges(box_coordinates(box), self.drag_edges,
                                               canvas_x, canvas_y, self.zoom, self.width, self.height)
            if new_coordinates != box_coordinates(box):
                box["x_min"], box["y_min"], box["x_max"], box["y_max"] = new_coordinates
                box["annotator"] = self.annotator_var.get().strip()
                # 自動框被拖曳過邊界 → auto_edited（auto_* 原始座標不改）
                mark_box_edited(box)
                self.dirty = True
                self.redraw()

    def on_release(self, event):
        """
        放開左鍵：畫新框時，拖曳過才新增框（只點一下不會新增 1×1 的框）。

        輸入：
            event：Tkinter 滑鼠事件
        輸出：無
        """
        canvas_x, canvas_y = self.event_to_canvas(event)

        if self.drag_mode == "new":
            if self.drag_moved:
                start_x, start_y = self.drag_start
                x_min, y_min, x_max, y_max = drag_to_pixel_box(start_x, start_y, canvas_x, canvas_y,
                                                               self.zoom, self.width, self.height)
                new_box = make_new_manual_box(x_min, y_min, x_max, y_max,
                                              self.annotator_var.get().strip(), self.sha256)
                self.boxes.append(new_box)
                self.dirty = True
                self.select_box(len(self.boxes) - 1)
                # 新增框後，游標直接移到「字」欄位，輸入後按 Enter
                self.char_entry.focus_set()
                self.char_entry.select_range(0, "end")
            else:
                # 只點一下空白處：取消選取
                self.select_box(None)

        self.drag_mode = None
        self.drag_edges = set()

    def on_mouse_move(self, event):
        """
        在狀態列顯示滑鼠所在的原始像素座標（DPI 測試時用來核對）。

        輸入：
            event：Tkinter 滑鼠事件
        輸出：無
        """
        canvas_x, canvas_y = self.event_to_canvas(event)
        if self.is_inside_image(canvas_x, canvas_y):
            pixel_x = display_to_pixel(canvas_x, self.zoom, self.width)
            pixel_y = display_to_pixel(canvas_y, self.zoom, self.height)
            self.mouse_label.config(text=f"滑鼠：原圖像素 x = {pixel_x}, y = {pixel_y}")
        else:
            self.mouse_label.config(text="滑鼠：圖片外")

    def on_ctrl_wheel(self, event):
        """
        Ctrl + 滑鼠滾輪：放大／縮小。

        輸入：
            event：Tkinter 滾輪事件
        輸出：無
        """
        if event.delta > 0:
            self.zoom_in()
        else:
            self.zoom_out()

    # ---------- 編輯 ----------

    def select_box(self, index):
        """
        選取一個框（None = 取消選取），並把它的字與備註放進右側欄位。

        輸入：
            index：框的位置或 None
        輸出：無
        """
        self.selected = index
        if index is None:
            self.char_var.set("")
            self.notes_var.set("")
        else:
            self.char_var.set(self.boxes[index]["char_text"])
            self.notes_var.set(self.boxes[index]["notes"])
        self.redraw()

    def on_list_select(self, event):
        """
        在右側清單點選一列 → 選取對應的框。

        輸入：
            event：Tkinter 事件
        輸出：無
        """
        selection = self.box_list.curselection()
        if len(selection) > 0:
            self.select_box(int(selection[0]))

    def apply_text(self):
        """
        把右側「字」與「備註」欄位的內容寫進選取的框，然後把焦點還給畫布（可以接著畫下一個框）。

        輸入：無
        輸出：無
        """
        if self.selected is None or self.read_only:
            return
        box = self.boxes[self.selected]
        text = self.char_var.get().strip()
        notes = self.notes_var.get().strip()
        if text != box["char_text"]:
            # 自動框被改字 → auto_edited（只改備註不算）
            mark_box_edited(box)
        if text != box["char_text"] or notes != box["notes"]:
            box["char_text"] = text
            box["notes"] = notes
            box["annotator"] = self.annotator_var.get().strip()
            self.dirty = True
        if contains_latin_letter(text):
            self.message_label.config(text=f"提醒：第 {self.selected + 1} 個框是英文字母。"
                                           "英文字母不需要框選，只框中文字和數字（可以刪除這個框）。")
        elif len(text) > 1:
            self.message_label.config(text=f"提醒：第 {self.selected + 1} 個框填了 {len(text)} 個字元，"
                                           "一個框通常只放一個字。")
        self.redraw()
        self.canvas.focus_set()

    def delete_selected(self):
        """
        刪除選取的框。

        輸入：無
        輸出：無
        """
        if self.selected is None or self.read_only:
            return
        del self.boxes[self.selected]
        self.dirty = True
        self.select_box(None)

    def sort_reading_order(self):
        """
        依「由上到下；同一行由左到右」重新排序框（和 OCR 文字排序規則相同）。

        輸入：無
        輸出：無
        """
        if self.read_only:
            return
        selected_box = None
        if self.selected is not None:
            selected_box = self.boxes[self.selected]
        sorted_boxes = sort_boxes_reading_order(self.boxes)
        if [id(box) for box in sorted_boxes] != [id(box) for box in self.boxes]:
            self.dirty = True
        self.boxes = sorted_boxes
        if selected_box is not None:
            self.selected = self.boxes.index(selected_box)
        self.redraw()

    def mark_selected(self, status):
        """
        把選取的框標為 draft 或 verified（verified 的框必須已經填字）。

        輸入：
            status："draft" 或 "verified"
        輸出：無
        """
        if self.selected is None or self.read_only:
            return
        box = self.boxes[self.selected]
        if status == "verified" and box["char_text"] == "":
            self.show_warning("還沒填字", "verified 的框必須填字（看得出字形但無法確定是什麼字，請填 ?）。")
            return
        if box["box_status"] != status:
            box["box_status"] = status
            box["annotator"] = self.annotator_var.get().strip()
            self.dirty = True
        self.redraw()

    def mark_all_verified(self):
        """
        把本張全部的框標為 verified（有框還沒填字時不執行）。
        還有沒確認過的自動框時，先跳出確認視窗：必須逐框檢查過才可以按（USER_GUIDE 第 7 節）。

        輸入：無
        輸出：無
        """
        if self.read_only:
            return
        empty_count = 0
        for box in self.boxes:
            if box["char_text"] == "":
                empty_count = empty_count + 1
        if empty_count > 0:
            self.show_warning("還沒填字", f"有 {empty_count} 個框還沒填字，不能全部標為 verified。")
            return

        unverified_auto = 0
        unverified_low = 0
        for box in self.boxes:
            if is_auto_box(box) and box["box_status"] != "verified":
                unverified_auto = unverified_auto + 1
                if box.get("confidence_flag") == FLAG_LOW_CONFIDENCE:
                    unverified_low = unverified_low + 1
        if unverified_auto > 0:
            confirmed = self.ask_yes_no(
                "請確認已逐框檢查",
                f"這張圖還有 {unverified_auto} 個自動框是 draft（其中 low_confidence {unverified_low} 個）。\n\n"
                "只有在你已經放大、逐一檢查過每個框的四條邊與字之後，才可以全部標為 verified。\n"
                "還沒看過的框請不要標為 verified。\n\n已經逐框檢查完成了嗎？")
            if not confirmed:
                return
        for box in self.boxes:
            if box["box_status"] != "verified":
                box["box_status"] = "verified"
                box["annotator"] = self.annotator_var.get().strip()
                self.dirty = True
        self.redraw()

    # ---------- 縮放 ----------

    def current_allowed_zooms(self):
        """回傳這張圖可用的倍率清單。輸入：無。輸出：list。"""
        return allowed_zoom_levels(self.width, self.height, settings.CHARACTER_TOOL_ZOOM_LEVELS,
                                   settings.CHARACTER_TOOL_MAX_DISPLAY_SIDE)

    def set_zoom(self, zoom):
        """
        設定縮放倍率並重畫（框的原始座標不變，只改變顯示）。

        輸入：
            zoom：倍率
        輸出：無
        """
        self.zoom = zoom
        self.redraw()

    def zoom_in(self):
        """放大一級。輸入：無。輸出：無。"""
        for zoom in self.current_allowed_zooms():
            if zoom > self.zoom:
                self.set_zoom(zoom)
                return

    def zoom_out(self):
        """縮小一級（最小 1 倍）。輸入：無。輸出：無。"""
        smaller = [zoom for zoom in self.current_allowed_zooms() if zoom < self.zoom]
        if len(smaller) > 0:
            self.set_zoom(smaller[-1])

    def zoom_fit(self):
        """縮放到剛好放得下整張圖。輸入：無。輸出：無。"""
        self.set_zoom(self.compute_fit_zoom())

    # ---------- 儲存與切換圖片 ----------

    def save(self):
        """
        儲存目前這張圖片的框（只替換這張圖的列，其他圖片的資料不動；寫入前先備份）。

        輸入：無
        輸出：
            True = 已儲存（或不需要儲存）；False = 沒有儲存
        """
        if self.read_only:
            self.show_error("唯讀", "這張圖的 CSV 有無法讀取的列，不能儲存。請先修正 CSV。")
            return False

        # 先把右側欄位還沒按 Enter 的文字套用進去
        if self.selected is not None:
            self.apply_text()

        annotator = self.annotator_var.get().strip()
        if annotator == "":
            self.show_warning("請填寫標註者", "請先在上方「標註者」欄位填寫你的名字或代號，再儲存。")
            return False

        problems = []
        for index, box in enumerate(self.boxes):
            for problem in validate_box(box, self.width, self.height):
                problems.append(f"第 {index + 1} 個框：{problem}")
        if len(problems) > 0:
            self.show_error("框有問題，沒有儲存", "\n".join(problems))
            return False

        empty_count = 0
        for box in self.boxes:
            if box["char_text"] == "":
                empty_count = empty_count + 1
        if empty_count > 0:
            keep_going = self.ask_yes_no("還有框沒填字",
                                         f"有 {empty_count} 個框還沒填字（會以空白儲存）。\n要繼續儲存嗎？")
            if not keep_going:
                return False

        for box in self.boxes:
            fill_annotator_on_save(box, annotator)
            # 圖片 SHA256 改變過：全部改回 draft，請使用者重新確認
            if self.sha_mismatch:
                box["box_status"] = "draft"

        try:
            save_image_boxes(self.csv_path, self.image_id, self.sha256, self.boxes)
        except SystemExit as error:
            # 例如 Excel 開著檔案（file_utils 會給出提示訊息）
            self.show_error("無法儲存", str(error))
            return False

        for box in self.boxes:
            box["stored_sha256"] = self.sha256
        self.sha_mismatch = False
        self.dirty = False
        self.saved_count = self.saved_count + 1
        self.message_label.config(text=f"已儲存 {len(self.boxes)} 個框到 {self.csv_path.name}")
        self.redraw()
        return True

    def confirm_leave_image(self):
        """
        離開目前圖片前，有未儲存的修改就詢問是否儲存。

        輸入：無
        輸出：
            True = 可以離開；False = 留在這張圖
        """
        if not self.dirty:
            return True
        answer = self.ask_yes_no_cancel("尚未儲存", f"{self.image_id} 有未儲存的修改。\n要先儲存嗎？")
        if answer is None:
            return False
        if answer:
            return self.save()
        return True

    def go_previous(self):
        """切換到上一張。輸入：無。輸出：無。"""
        if self.current_index > 0 and self.confirm_leave_image():
            self.load_image(self.current_index - 1)

    def go_next(self):
        """切換到下一張。輸入：無。輸出：無。"""
        if self.current_index < len(self.image_ids) - 1 and self.confirm_leave_image():
            self.load_image(self.current_index + 1)

    def go_next_unchecked(self):
        """
        切換到下一張「未檢查」的圖（還有 draft 框，或完全沒有框；到最後一張後從第一張繞回來）。
        用 character_boxes.csv 的最新內容判斷，所以目前這張要先儲存（有修改時會詢問）。

        輸入：無
        輸出：無
        """
        if not self.confirm_leave_image():
            return
        _, all_rows = file_utils.read_csv_rows(self.csv_path)
        index = find_next_unchecked_index(self.image_ids, self.current_index, all_rows)
        if index is None:
            self.message_label.config(text="其他圖片都已經檢查完成（沒有 draft 框，也沒有缺框的圖）。")
            return
        self.load_image(index)

    def on_close(self):
        """關閉視窗（有未儲存的修改時先詢問）。輸入：無。輸出：無。"""
        if self.confirm_leave_image():
            if self.timer_job is not None:
                self.root.after_cancel(self.timer_job)
            self.root.destroy()


# ============================================================
# 5. 入口
# ============================================================

def run_character_tool(run_id=None, image_ids=None, csv_path=None):
    """
    開啟逐字框選工具。

    輸入：
        run_id：Run ID（只用於錯誤紀錄）
        image_ids：要框選的圖片；None 時讀取 pilot_images.csv
        csv_path：輸出 CSV；None 時使用 character_boxes.csv
    輸出：
        dict：執行摘要
    """
    if csv_path is None:
        csv_path = settings.CHARACTER_BOXES_CSV
    if image_ids is None:
        image_ids = load_pilot_image_ids(settings.PILOT_IMAGES_CSV)
        if len(image_ids) == 0:
            print(f"[character_tool] {settings.PILOT_IMAGES_CSV} 不存在或沒有圖片。"
                  "Pilot 名單確認後才會建立這個檔案。")
            return {"status": "no_pilot_images"}

    existing_ids = []
    for image_id in image_ids:
        if image_io.image_id_to_path(image_id).exists():
            existing_ids.append(image_id)
        else:
            print(f"[character_tool] 找不到圖片，略過：{image_id}")
            file_utils.log_error(run_id, image_id, "character_tool", "找不到圖片")
    if len(existing_ids) == 0:
        return {"status": "no_images_found"}

    # 必須在建立主視窗之前設定 DPI
    dpi_message = set_windows_dpi_awareness()
    print(f"[character_tool] {dpi_message}")

    import tkinter as tk
    root = tk.Tk()
    app = CharacterAnnotationApp(root, existing_ids, csv_path, dpi_message)
    if not app.opened:
        root.destroy()
        print("[character_tool] 所有圖片都無法讀取，已關閉。")
        return {"status": "no_images_readable"}
    root.mainloop()

    print(f"[character_tool] 關閉；本次共儲存 {app.saved_count} 次，輸出：{csv_path}")
    return {"status": "closed", "images": len(existing_ids), "save_count": app.saved_count,
            "csv_path": str(csv_path), "dpi": dpi_message}


def main():
    """
    測試模式入口：可開啟任何圖片，結果寫到 logs/character_boxes_test.csv（不進 Git）。

    輸入：命令列參數 --test-images
    輸出：結束代碼
    """
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="逐字框選工具（測試模式）")
    parser.add_argument("--test-images", nargs="+", required=True,
                        help="要開啟的 image_id，例如 sign_01.png sign_30.png")
    arguments = parser.parse_args()
    settings.CHARACTER_TOOL_TEST_CSV.parent.mkdir(parents=True, exist_ok=True)
    run_character_tool(image_ids=arguments.test_images, csv_path=settings.CHARACTER_TOOL_TEST_CSV)
    return 0


if __name__ == "__main__":
    sys.exit(main())
