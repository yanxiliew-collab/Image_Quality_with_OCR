"""
PP-OCRv5 Mobile 辨識與文字區域尺寸（FINAL_DEV_PROMPT.md 第 6 節）。

重點：
    - 明確指定 PP-OCRv5_mobile_det／PP-OCRv5_mobile_rec，不傳 lang、ocr_version。
    - 一律輸入 image_io 讀出的完整原始影像陣列（EXIF 校正後），不裁切、不增強。
    - OCR 時間只計算 predict 呼叫本身；開始計時前先做 warm-up（不計入）。
    - 「OCR 執行失敗（例外）」與「成功但沒有輸出文字」分開記錄。
    - 偵測框會經過 unclip 擴張，所以尺寸命名為 Detection Region Height（偵測區域高度，估計值），
      不是字高。真實字高只來自人工字元框。
"""

import json
import math
import statistics
import time
from importlib import metadata

import cv2
import numpy as np

from config import settings
import file_utils
import image_io


OCR_RESULTS_CSV = settings.RESULTS_CSV_DIR / "ocr_results.csv"


class OcrConfigurationError(Exception):
    """模型或參數與 settings.py 不同時使用的錯誤：整批停止，不可默默繼續。"""


# 偵測模型輸入尺寸相關欄位（數值全部從 PaddleX 的實際執行流程記錄，不自行推算）
DET_INPUT_COLUMNS = [
    "det_original_height",
    "det_original_width",
    "det_padded",
    "det_padded_height",
    "det_padded_width",
    "det_input_height",
    "det_input_width",
    "det_scale_factor_h",
    "det_scale_factor_w",
    "det_scale_factor",
]

OCR_RESULTS_COLUMNS = [
    "run_id",
    "computed_in_run_id",
    "image_id",
    "sha256",
    "ocr_status",
    "error_message",
    "has_text",
    "region_count",
    "detected_region_count",
    "empty_text_region_count",
    "rec_rotated_region_count",
    "region_texts",
    "regions_json",
    "average_confidence",
    "ocr_time_seconds",
    "detection_region_height_median",
    "detection_region_height_min",
    "detection_region_height_max",
    "detection_region_short_side",
    "detection_region_area_median",
    "detection_region_area_max",
    "region_size_na_reason",
] + DET_INPUT_COLUMNS + [
    "text_detection_model",
    "text_recognition_model",
    "paddleocr_version",
    "paddlex_version",
    "paddlepaddle_version",
    "device",
]


# ============================================================
# 1. 參數與版本
# ============================================================

def get_ocr_parameters():
    """
    收集所有 OCR 參數（寫入 run_info，也用於快取鍵）。

    輸入：無
    輸出：dict
    """
    return {
        "text_detection_model_name": settings.OCR_TEXT_DETECTION_MODEL_NAME,
        "text_recognition_model_name": settings.OCR_TEXT_RECOGNITION_MODEL_NAME,
        "use_doc_orientation_classify": settings.OCR_USE_DOC_ORIENTATION_CLASSIFY,
        "use_doc_unwarping": settings.OCR_USE_DOC_UNWARPING,
        "use_textline_orientation": settings.OCR_USE_TEXTLINE_ORIENTATION,
        "text_det_limit_side_len": settings.OCR_TEXT_DET_LIMIT_SIDE_LEN,
        "text_det_limit_type": settings.OCR_TEXT_DET_LIMIT_TYPE,
        "text_det_thresh": settings.OCR_TEXT_DET_THRESH,
        "text_det_box_thresh": settings.OCR_TEXT_DET_BOX_THRESH,
        "text_det_unclip_ratio": settings.OCR_TEXT_DET_UNCLIP_RATIO,
        "text_rec_score_thresh": settings.OCR_TEXT_REC_SCORE_THRESH,
        "expected_text_det_max_side_limit": settings.OCR_EXPECTED_TEXT_DET_MAX_SIDE_LIMIT,
        "device": settings.OCR_DEVICE,
        "enable_mkldnn": settings.OCR_ENABLE_MKLDNN,
        "cpu_threads": settings.OCR_CPU_THREADS,
    }


def get_ocr_versions():
    """
    讀取 OCR 相關套件的版本（不需要 import paddle，速度快）。

    輸入：無
    輸出：dict
    """
    versions = {}
    for package_name in ["paddleocr", "paddlex", "paddlepaddle"]:
        try:
            versions[package_name] = metadata.version(package_name)
        except metadata.PackageNotFoundError:
            versions[package_name] = None
    return versions


def make_cache_key(image_sha256):
    """
    快取鍵 = 圖片 SHA256 + OCR 參數雜湊 + 模型與套件版本雜湊。

    輸入：
        image_sha256：圖片 SHA256
    輸出：
        字串
    """
    parameters = get_ocr_parameters()
    parameters["versions"] = get_ocr_versions()
    parameters["record_code_version"] = settings.OCR_RECORD_CODE_VERSION
    return f"{image_sha256}_{file_utils.hash_dict(parameters)}"


# ============================================================
# 2. 建立 OCR 與確認實際載入的模型
# ============================================================

def read_model_name_from_dir(model_dir):
    """
    從模型資料夾的 inference.yml 讀出 Global.model_name，確認實際載入的模型。

    輸入：
        model_dir：模型資料夾路徑（字串或 Path）
    輸出：
        模型名稱字串；讀不到時回傳 None
    """
    import yaml
    from pathlib import Path

    yaml_path = Path(str(model_dir)) / "inference.yml"
    if not yaml_path.exists():
        return None
    with open(yaml_path, "r", encoding="utf-8") as file:
        content = yaml.safe_load(file)
    return content.get("Global", {}).get("model_name")


def create_ocr_engine():
    """
    建立 PaddleOCR，並確認實際載入的是 PP-OCRv5 mobile det/rec。
    若載入的模型和設定不同，直接停止（不可默默改用其他模型）。

    輸入：無
    輸出：
        (ocr 物件, load_info dict)
        load_info 包含實際載入的模型名稱、模型資料夾、PaddleX 的 log 訊息
    """
    from paddleocr import PaddleOCR

    ocr = PaddleOCR(
        text_detection_model_name=settings.OCR_TEXT_DETECTION_MODEL_NAME,
        text_recognition_model_name=settings.OCR_TEXT_RECOGNITION_MODEL_NAME,
        use_doc_orientation_classify=settings.OCR_USE_DOC_ORIENTATION_CLASSIFY,
        use_doc_unwarping=settings.OCR_USE_DOC_UNWARPING,
        use_textline_orientation=settings.OCR_USE_TEXTLINE_ORIENTATION,
        text_det_limit_side_len=settings.OCR_TEXT_DET_LIMIT_SIDE_LEN,
        text_det_limit_type=settings.OCR_TEXT_DET_LIMIT_TYPE,
        text_det_thresh=settings.OCR_TEXT_DET_THRESH,
        text_det_box_thresh=settings.OCR_TEXT_DET_BOX_THRESH,
        text_det_unclip_ratio=settings.OCR_TEXT_DET_UNCLIP_RATIO,
        text_rec_score_thresh=settings.OCR_TEXT_REC_SCORE_THRESH,
        device=settings.OCR_DEVICE,
        enable_mkldnn=settings.OCR_ENABLE_MKLDNN,
        cpu_threads=settings.OCR_CPU_THREADS,
    )

    # 從 pipeline 讀出實際載入的模型（paddleocr 3.7.0 的內部結構，已實測確認），
    # 再和模型資料夾 inference.yml 裡的 model_name 交叉比對
    inner_pipeline = ocr.paddlex_pipeline._pipeline
    det_model = inner_pipeline.text_det_model
    rec_model = inner_pipeline.text_rec_model

    load_info = {
        "loaded_det_model_name": det_model.model_name,
        "loaded_det_model_dir": str(det_model.model_dir),
        "loaded_det_model_name_in_yml": read_model_name_from_dir(det_model.model_dir),
        "loaded_rec_model_name": rec_model.model_name,
        "loaded_rec_model_dir": str(rec_model.model_dir),
        "loaded_rec_model_name_in_yml": read_model_name_from_dir(rec_model.model_dir),
    }

    # 確認沒有被換成其他模型
    expected_det = settings.OCR_TEXT_DETECTION_MODEL_NAME
    expected_rec = settings.OCR_TEXT_RECOGNITION_MODEL_NAME
    det_ok = (load_info["loaded_det_model_name"] == expected_det
              and load_info["loaded_det_model_name_in_yml"] == expected_det)
    rec_ok = (load_info["loaded_rec_model_name"] == expected_rec
              and load_info["loaded_rec_model_name_in_yml"] == expected_rec)
    if not det_ok or not rec_ok:
        raise OcrConfigurationError(f"實際載入的模型與設定不同，停止執行：{load_info}")

    return ocr, load_info


# ============================================================
# 2-1. 記錄偵測模型的實際輸入尺寸（從執行流程讀出，不自行推算）
# ============================================================

def install_det_input_recorder(ocr):
    """
    在 PaddleX 偵測模型的縮放前處理（DetResizeForTest）外面包一層「記錄器」。
    每次 predict 時，把 PaddleX 實際使用的數值存進一個 dict：
        - original_height／original_width、ratio_h／ratio_w：
          PaddleX 縮放後回傳、後處理用來把偵測框換回原圖座標的那組數字
        - input_height／input_width：縮放後、實際送進偵測模型的影像高、寬
        - padded_height／padded_width：PaddleX 在「高 + 寬 < 64 px」時會先把圖補黑邊
          （補到至少 32×32）再縮放；有補邊時才會記錄
    記錄器只讀取、不修改任何數值，所以不影響 OCR 結果。
    （paddlex 3.7.2 的內部結構；已實測 5 張圖：縮放後尺寸 = 實際送進模型的張量尺寸）

    輸入：
        ocr：create_ocr_engine() 建立的 PaddleOCR 物件
    輸出：
        dict：每次 predict 前先 clear()，predict 後讀取
    """
    det_model = ocr.paddlex_pipeline._pipeline.text_det_model
    resize_op = det_model.pre_tfs["Resize"]
    record = {}

    original_padding = resize_op.image_padding

    def recording_padding(image, value=0):
        """呼叫 PaddleX 原本的補邊函式，並記錄補邊後的尺寸。"""
        padded = original_padding(image, value)
        record["padded_height"] = int(padded.shape[0])
        record["padded_width"] = int(padded.shape[1])
        return padded

    def recording_resize(imgs, **kwargs):
        """呼叫 PaddleX 原本的縮放前處理，並記錄它的輸出。"""
        resized_images, shapes = resize_op(imgs=imgs, **kwargs)
        record["image_count"] = len(resized_images)
        record["input_height"] = int(resized_images[0].shape[0])
        record["input_width"] = int(resized_images[0].shape[1])
        # PaddleX 回傳的 shape = [原圖高, 原圖寬, 高方向縮放比例, 寬方向縮放比例]
        record["original_height"] = int(shapes[0][0])
        record["original_width"] = int(shapes[0][1])
        record["ratio_h"] = float(shapes[0][2])
        record["ratio_w"] = float(shapes[0][3])
        return resized_images, shapes

    resize_op.image_padding = recording_padding
    det_model.pre_tfs["Resize"] = recording_resize
    return record


def build_det_input_fields(det_record, image_height, image_width):
    """
    把記錄器讀到的數值整理成 ocr_results.csv 的欄位。

    det_scale_factor 的定義：原圖「短邊」方向的縮放比例
    （limit_type = min 就是以短邊為基準決定放大多少）；高、寬兩個方向的比例另外保留。
    兩個方向的比例會不同，因為縮放後的寬、高各自四捨五入到 32 的倍數。

    輸入：
        det_record：install_det_input_recorder() 的 dict（已經過一次 predict）
        image_height、image_width：image_io 讀出的影像尺寸（用來交叉檢查）
    輸出：
        dict（欄位見 DET_INPUT_COLUMNS）
    失敗時：
        丟出 OcrConfigurationError（讀不到數值，或原圖尺寸對不上 → 整批停止）
    """
    required = ["input_height", "input_width", "original_height", "original_width", "ratio_h", "ratio_w"]
    for name in required:
        if name not in det_record:
            raise OcrConfigurationError("沒有從 PaddleX 執行流程讀到偵測輸入尺寸（套件內部結構可能改變），停止執行")
    if det_record["image_count"] != 1:
        raise OcrConfigurationError("偵測前處理一次收到不只一張圖，無法對應到單張圖片，停止執行")
    if det_record["original_height"] != image_height or det_record["original_width"] != image_width:
        raise OcrConfigurationError("PaddleX 讀到的原圖尺寸與 image_io 的影像尺寸不同，停止執行")

    padded = "padded_height" in det_record
    fields = {
        "det_original_height": det_record["original_height"],
        "det_original_width": det_record["original_width"],
        "det_padded": padded,
        "det_padded_height": det_record.get("padded_height"),   # 沒有補邊時為 NA
        "det_padded_width": det_record.get("padded_width"),
        "det_input_height": det_record["input_height"],
        "det_input_width": det_record["input_width"],
        "det_scale_factor_h": det_record["ratio_h"],
        "det_scale_factor_w": det_record["ratio_w"],
    }
    if image_height <= image_width:
        fields["det_scale_factor"] = det_record["ratio_h"]
    else:
        fields["det_scale_factor"] = det_record["ratio_w"]
    return fields


# ============================================================
# 2-2. 記錄辨識前每個裁切圖是否被旋轉（從執行流程讀出，不自行推算）
# ============================================================

def install_rec_rotation_recorder(ocr):
    """
    記錄 PaddleX 在辨識前，是否把某個文字框的裁切圖旋轉 90 度。

    PaddleX 3.7.2 的流程（crop_image_regions.py 的 CropByPolys）：
        get_minarea_rect_crop()：每個偵測框呼叫一次，從原圖裁切
          └ get_rotate_crop_image()：透視裁切後，若「高 / 寬 ≥ 1.5」就呼叫 np.rot90() 旋轉 90 度
    記錄方式（只讀取、不修改任何數值，所以不影響 OCR 結果）：
        1. 包住 get_minarea_rect_crop：每個偵測框開始裁切時，新增一筆紀錄（多邊形、rotated = False）
        2. 只在 crop_image_regions 模組裡，把 np.rot90 換成「先記錄、再呼叫原本的 np.rot90」
           → PaddleX 真的呼叫了 rot90，才會把這筆紀錄改成 rotated = True
    （PaddleX 判斷要不要旋轉的公式完全沒有在本專案重寫。）

    輸入：
        ocr：create_ocr_engine() 建立的 PaddleOCR 物件
    輸出：
        dict：{"crops": [{"polygon": 偵測框四點, "rotated": True／False}, ...]}
              每次 predict 前先呼叫 clear_rotation_record()，predict 後讀取
    """
    import sys
    import types

    crop_op = ocr.paddlex_pipeline._pipeline._crop_by_polys
    crop_module = sys.modules[type(crop_op).__module__]
    record = {"crops": [], "inside_crop": False}

    original_crop = crop_op.get_minarea_rect_crop

    def recording_crop(image, points):
        """呼叫 PaddleX 原本的裁切函式，並記錄這個偵測框。"""
        polygon = [[float(point[0]), float(point[1])] for point in points]
        record["crops"].append({"polygon": polygon, "rotated": False})
        record["inside_crop"] = True
        try:
            return original_crop(image, points)
        finally:
            record["inside_crop"] = False

    def recording_rot90(array, *args, **kwargs):
        """PaddleX 呼叫 np.rot90 時：記錄「目前這個框被旋轉」，再呼叫原本的 np.rot90。"""
        if record["inside_crop"]:
            record["crops"][-1]["rotated"] = True
        return np.rot90(array, *args, **kwargs)

    # 複製一份 numpy 的名稱表，只把 rot90 換掉，再只給 crop_image_regions 模組使用
    recording_numpy = types.ModuleType("numpy")
    recording_numpy.__dict__.update(np.__dict__)
    recording_numpy.rot90 = recording_rot90
    crop_module.np = recording_numpy
    crop_op.get_minarea_rect_crop = recording_crop
    return record


def clear_rotation_record(rotation_record):
    """
    每次 predict 前清空旋轉紀錄。

    輸入：
        rotation_record：install_rec_rotation_recorder() 的 dict
    輸出：無
    """
    rotation_record["crops"] = []
    rotation_record["inside_crop"] = False


def attach_rotation_to_regions(regions, rotation_record):
    """
    把旋轉紀錄對應到每個文字區域：用多邊形座標完全相同來對應
    （PaddleX 的 rec_polys 就是裁切時用的偵測框）。
    在每個 region 加上 "rotated_before_rec"：True／False；對應不到時為 None（寫出時是 null）。

    輸入：
        regions：parse_ocr_result() 的 regions（會直接加上欄位）
        rotation_record：install_rec_rotation_recorder() 的 dict（已經過一次 predict）
    輸出：
        對應不到的區域數（正常應該是 0）
    """
    unmatched_count = 0
    for region in regions:
        region_polygon = np.array(region["polygon"], dtype=np.float64)
        matches = []
        for crop in rotation_record["crops"]:
            crop_polygon = np.array(crop["polygon"], dtype=np.float64)
            if crop_polygon.shape == region_polygon.shape and np.array_equal(crop_polygon, region_polygon):
                matches.append(crop["rotated"])
        # 對應到一個以上、但結果不一致時，無法判斷 → None
        if len(matches) > 0 and all(value == matches[0] for value in matches):
            region["rotated_before_rec"] = matches[0]
        else:
            region["rotated_before_rec"] = None
            unmatched_count = unmatched_count + 1
    return unmatched_count


def count_rotated_regions(regions):
    """
    計算辨識前被旋轉 90 度的區域數。任何一個區域無法判斷時回傳 None（NA）。

    輸入：
        regions：已經過 attach_rotation_to_regions() 的 regions
    輸出：
        int 或 None
    """
    rotated_count = 0
    for region in regions:
        value = region.get("rotated_before_rec")
        if value is None:
            return None
        if value:
            rotated_count = rotated_count + 1
    return rotated_count


# ============================================================
# 3. 解析結果與文字區域尺寸（第 6.5 節）
# ============================================================

def distance_between(point_a, point_b):
    """
    兩點之間的直線距離：sqrt((x2 − x1)² + (y2 − y1)²)。

    輸入：
        point_a、point_b：[x, y]
    輸出：
        float
    """
    dx = float(point_b[0]) - float(point_a[0])
    dy = float(point_b[1]) - float(point_a[1])
    return math.sqrt(dx * dx + dy * dy)


def polygon_area(polygon):
    """
    用 Shoelace（鞋帶）公式計算多邊形面積：
    Area = |Σ(x_i × y_(i+1) − x_(i+1) × y_i)| / 2

    輸入：
        polygon：[[x, y], ...]
    輸出：
        面積（px²）
    """
    total = 0.0
    point_count = len(polygon)
    for index in range(point_count):
        x_current = float(polygon[index][0])
        y_current = float(polygon[index][1])
        x_next = float(polygon[(index + 1) % point_count][0])
        y_next = float(polygon[(index + 1) % point_count][1])
        total = total + (x_current * y_next - x_next * y_current)
    return abs(total) / 2.0


def compute_region_size(polygon):
    """
    計算一個四點偵測多邊形的寬、高、面積。
    PaddleOCR 的四個點依序是：左上、右上、右下、左下。

        Width  = (上邊長 + 下邊長) / 2
        Height = (左邊長 + 右邊長) / 2
        Area   = Shoelace 公式

    輸入：
        polygon：[[x, y], [x, y], [x, y], [x, y]]
    輸出：
        dict：width、height、area；不是四點時 width、height 為 None
    """
    area = polygon_area(polygon)
    if len(polygon) != 4:
        return {"width": None, "height": None, "area": area}

    top_left = polygon[0]
    top_right = polygon[1]
    bottom_right = polygon[2]
    bottom_left = polygon[3]

    top_length = distance_between(top_left, top_right)
    bottom_length = distance_between(bottom_left, bottom_right)
    left_length = distance_between(top_left, bottom_left)
    right_length = distance_between(top_right, bottom_right)

    width = (top_length + bottom_length) / 2.0
    height = (left_length + right_length) / 2.0
    return {"width": width, "height": height, "area": area}


def summarize_region_sizes(regions):
    """
    每張圖片的偵測區域尺寸統計：Median／Min／Max Height、Median Short Side、Median／Max Area。

    Short Side（PROGRESS.md D17）：每個偵測框取 min(Width, Height)，再取中位數。
    橫書的框，短邊 ≈ 字高；直書的框，短邊 ≈ 字寬（Height 則是整欄長度）。

    輸入：
        regions：list，每個元素包含 "polygon"
    輸出：
        dict；沒有任何區域時全部為 None，並說明原因
    """
    heights = []
    short_sides = []
    areas = []
    for region in regions:
        size = compute_region_size(region["polygon"])
        if size["height"] is not None:
            heights.append(size["height"])
            # 短邊 = 寬、高中較小的那一個
            short_sides.append(min(size["width"], size["height"]))
        areas.append(size["area"])

    summary = {
        "detection_region_height_median": None,
        "detection_region_height_min": None,
        "detection_region_height_max": None,
        "detection_region_short_side": None,
        "detection_region_area_median": None,
        "detection_region_area_max": None,
        "region_size_na_reason": "",
    }
    if len(areas) == 0:
        summary["region_size_na_reason"] = "OCR 沒有輸出任何文字區域"
        return summary

    if len(heights) > 0:
        summary["detection_region_height_median"] = statistics.median(heights)
        summary["detection_region_height_min"] = min(heights)
        summary["detection_region_height_max"] = max(heights)
        summary["detection_region_short_side"] = statistics.median(short_sides)
    else:
        summary["region_size_na_reason"] = "偵測多邊形不是四點，無法計算高度"
    summary["detection_region_area_median"] = statistics.median(areas)
    summary["detection_region_area_max"] = max(areas)
    return summary


def parse_ocr_result(result_json):
    """
    把 PaddleOCR 的結果（result.json["res"]）整理成本專案的格式。

    rec_texts、rec_scores、rec_polys 一一對應；rec_polys 是原圖座標的四點多邊形。

    輸入：
        result_json：dict（result.json["res"]）
    輸出：
        dict：regions（[{text, score, polygon}]）、detected_region_count、
              text_det_params、text_rec_score_thresh
    """
    texts = result_json.get("rec_texts", [])
    scores = result_json.get("rec_scores", [])
    polygons = result_json.get("rec_polys", [])

    regions = []
    for index in range(len(texts)):
        regions.append({
            "text": str(texts[index]),
            "score": float(scores[index]),
            "polygon": [[float(point[0]), float(point[1])] for point in polygons[index]],
        })

    return {
        "regions": regions,
        "detected_region_count": len(result_json.get("dt_polys", [])),
        "text_det_params": result_json.get("text_det_params", {}),
        "text_rec_score_thresh": result_json.get("text_rec_score_thresh"),
    }


def check_applied_parameters(parsed):
    """
    確認結果中實際使用的偵測參數和 settings.py 相同；不同就停止。

    輸入：
        parsed：parse_ocr_result() 的結果
    輸出：
        無（不同時丟出 RuntimeError）
    """
    applied = parsed["text_det_params"]
    expected = {
        "limit_side_len": settings.OCR_TEXT_DET_LIMIT_SIDE_LEN,
        "limit_type": settings.OCR_TEXT_DET_LIMIT_TYPE,
        "thresh": settings.OCR_TEXT_DET_THRESH,
        "max_side_limit": settings.OCR_EXPECTED_TEXT_DET_MAX_SIDE_LIMIT,
        "box_thresh": settings.OCR_TEXT_DET_BOX_THRESH,
        "unclip_ratio": settings.OCR_TEXT_DET_UNCLIP_RATIO,
    }
    for name in expected:
        if applied.get(name) != expected[name]:
            raise OcrConfigurationError(
                f"實際使用的 {name} = {applied.get(name)}，與設定 {expected[name]} 不同，停止執行")
    if parsed["text_rec_score_thresh"] != settings.OCR_TEXT_REC_SCORE_THRESH:
        raise OcrConfigurationError(
            f"實際使用的 text_rec_score_thresh = {parsed['text_rec_score_thresh']}，與設定不同，停止執行")


def save_visualization(image, regions, image_id):
    """
    把偵測框畫在影像複本上，存到 results/visualizations/（只供人工檢查，絕不拿來重新 OCR）。

    輸入：
        image：BGR 影像（不會被修改）
        regions：文字區域
        image_id：圖片 ID
    輸出：
        無
    """
    canvas = image.copy()
    for region in regions:
        points = np.array(region["polygon"], dtype=np.int32).reshape(-1, 1, 2)
        cv2.polylines(canvas, [points], isClosed=True, color=(0, 0, 255), thickness=1)
    output_path = settings.VISUALIZATIONS_DIR / f"{image_id}.ocr.png"
    image_io.write_image(output_path, canvas, ".png")


# ============================================================
# 4. 階段入口：ocr
# ============================================================

def build_row_from_record(record, run_id, image_id):
    """
    把一張圖片的 OCR 紀錄（JSON）轉成 ocr_results.csv 的一列。

    輸入：
        record：OCR 紀錄 dict（存在 results/ocr_json/）
        run_id：這次的 Run ID
        image_id：圖片 ID
    輸出：
        dict
    """
    row = {
        "run_id": run_id,
        "computed_in_run_id": record.get("computed_in_run_id"),
        "image_id": image_id,
        "sha256": record.get("sha256"),
        "ocr_status": record.get("ocr_status"),
        "error_message": record.get("error_message", ""),
        "text_detection_model": settings.OCR_TEXT_DETECTION_MODEL_NAME,
        "text_recognition_model": settings.OCR_TEXT_RECOGNITION_MODEL_NAME,
        "paddleocr_version": record.get("versions", {}).get("paddleocr"),
        "paddlex_version": record.get("versions", {}).get("paddlex"),
        "paddlepaddle_version": record.get("versions", {}).get("paddlepaddle"),
        "device": record.get("device"),
    }

    if record.get("ocr_status") != "success":
        row["region_size_na_reason"] = "OCR 執行失敗"
        return row

    regions = record["regions"]
    row["region_count"] = len(regions)
    row["detected_region_count"] = record["detected_region_count"]

    # 模型可能輸出「文字是空字串」的區域（分數通常是 0）：照實保留，另外計數。
    # has_text 只看有沒有「非空白」的文字，才能正確分辨「成功但沒有輸出文字」。
    empty_text_count = 0
    for region in regions:
        if region["text"].strip() == "":
            empty_text_count = empty_text_count + 1
    row["empty_text_region_count"] = empty_text_count
    row["has_text"] = (len(regions) - empty_text_count) > 0

    # 辨識前被 PaddleX 旋轉 90 度的區域數（每個區域的 True／False 在 regions_json 的 rotated_before_rec）
    row["rec_rotated_region_count"] = count_rotated_regions(regions)
    row["ocr_time_seconds"] = record["ocr_time_seconds"]

    # 偵測順序的文字（方便在 Excel 閱讀；評估時會重新排序）
    texts = []
    scores = []
    for region in regions:
        texts.append(region["text"])
        scores.append(region["score"])
    row["region_texts"] = " | ".join(texts)
    row["regions_json"] = json.dumps(regions, ensure_ascii=False)

    # Average Confidence = 模型輸出的所有 region confidence 的平均（含空字串區域；不是每個字的 confidence）
    if len(scores) > 0:
        row["average_confidence"] = sum(scores) / len(scores)
    else:
        row["average_confidence"] = None

    row.update(summarize_region_sizes(regions))
    row.update(record.get("det_input", {}))
    return row


def run_ocr(run_id):
    """
    階段 ocr：對全部圖片執行 PP-OCRv5 Mobile，輸出 results/ocr_json/ 與 results/csv/ocr_results.csv。

    輸入：
        run_id：Run ID
    輸出：
        dict：success、failed、no_text、cached、load_info（寫入 run_info 用）
    """
    images = image_io.list_images()
    total = len(images)
    versions = get_ocr_versions()
    print(f"[ocr] 共 {total} 張圖片；建立 PP-OCRv5 Mobile（{settings.OCR_DEVICE}）...")

    ocr, load_info = create_ocr_engine()
    print(f"[ocr] 已載入：{load_info['loaded_det_model_name']}、{load_info['loaded_rec_model_name']}")
    det_record = install_det_input_recorder(ocr)
    rotation_record = install_rec_rotation_recorder(ocr)

    warmed_up = False
    rows = []
    success_count = 0
    failed_count = 0
    no_text_count = 0
    cached_count = 0
    first_applied_params = None

    for index, (image_id, image_path) in enumerate(images, start=1):
        json_path = settings.OCR_JSON_DIR / f"{image_id}.json"
        try:
            image_sha256 = image_io.compute_image_sha256(image_path)
            cache_key = make_cache_key(image_sha256)
            record = file_utils.read_json(json_path)

            # 只重複使用「成功」的快取；失敗的圖片每次都重新嘗試
            use_cache = (record is not None
                         and record.get("cache_key") == cache_key
                         and record.get("ocr_status") == "success")
            if use_cache:
                cached_count = cached_count + 1
                print(f"[ocr] {index}/{total} {image_id} 使用快取")
            else:
                read_result = image_io.read_image(image_path)
                image = read_result["image"]

                # warm-up：只在第一張需要辨識的圖片前做，不計時、不保存
                if not warmed_up:
                    for _ in range(settings.OCR_WARMUP_RUNS):
                        ocr.predict(image)
                    warmed_up = True

                record = {
                    "cache_key": cache_key,
                    "computed_in_run_id": run_id,
                    "image_id": image_id,
                    "sha256": read_result["sha256"],
                    "versions": versions,
                    "device": settings.OCR_DEVICE,
                    "parameters": get_ocr_parameters(),
                }
                try:
                    # OCR 時間：只計算 predict 呼叫本身
                    det_record.clear()
                    clear_rotation_record(rotation_record)
                    start_time = time.perf_counter()
                    results = ocr.predict(image)
                    elapsed_seconds = time.perf_counter() - start_time

                    result_json = results[0].json["res"]
                    parsed = parse_ocr_result(result_json)
                    check_applied_parameters(parsed)
                    record["det_input"] = build_det_input_fields(det_record, image.shape[0], image.shape[1])
                    unmatched = attach_rotation_to_regions(parsed["regions"], rotation_record)
                    if unmatched > 0:
                        file_utils.log_error(run_id, image_id, "ocr_rotation_record",
                                             f"{unmatched} 個區域對應不到裁切紀錄，rotated_before_rec 為 NA")
                    if first_applied_params is None:
                        first_applied_params = {
                            "text_det_params": parsed["text_det_params"],
                            "text_rec_score_thresh": parsed["text_rec_score_thresh"],
                        }

                    record["ocr_status"] = "success"
                    record["error_message"] = ""
                    record["ocr_time_seconds"] = elapsed_seconds
                    record["regions"] = parsed["regions"]
                    record["detected_region_count"] = parsed["detected_region_count"]
                    record["text_det_params"] = parsed["text_det_params"]
                    record["text_rec_score_thresh"] = parsed["text_rec_score_thresh"]
                    record["raw_result"] = result_json
                except OcrConfigurationError:
                    # 參數或模型與設定不同：整批停止，不可默默繼續
                    raise
                except Exception as error:
                    record["ocr_status"] = "failed"
                    record["error_message"] = f"{type(error).__name__}: {error}"

                file_utils.write_json(json_path, record)
                print(f"[ocr] {index}/{total} {image_id} {record['ocr_status']}")

                # 視覺化失敗不影響 OCR 結果，只記錄錯誤
                if settings.OCR_SAVE_VISUALIZATION and record["ocr_status"] == "success":
                    try:
                        save_visualization(image, record["regions"], image_id)
                    except Exception as error:
                        file_utils.log_error(run_id, image_id, "ocr_visualization", error)

            row = build_row_from_record(record, run_id, image_id)
        except OcrConfigurationError:
            raise
        except Exception as error:
            # 讀圖失敗等：記錄後繼續下一張
            row = {"run_id": run_id, "computed_in_run_id": run_id, "image_id": image_id,
                   "ocr_status": "failed", "error_message": str(error),
                   "region_size_na_reason": "OCR 執行失敗"}
            print(f"[ocr] {index}/{total} {image_id} failed：{error}")

        if row["ocr_status"] == "success":
            success_count = success_count + 1
            if row["has_text"] is False:
                no_text_count = no_text_count + 1
        else:
            failed_count = failed_count + 1
            file_utils.log_error(run_id, image_id, "ocr", row.get("error_message", ""))
        rows.append(row)

    file_utils.write_csv_rows(OCR_RESULTS_CSV, OCR_RESULTS_COLUMNS, rows)

    print(f"[ocr] 成功 {success_count}（其中沒有輸出文字 {no_text_count}），失敗 {failed_count}，使用快取 {cached_count}")
    print(f"[ocr] 輸出：{OCR_RESULTS_CSV}")

    load_info["versions"] = versions
    load_info["parameters"] = get_ocr_parameters()
    load_info["applied_params_from_result"] = first_applied_params
    load_info["warmup_runs"] = settings.OCR_WARMUP_RUNS if warmed_up else 0
    return {"success": success_count, "failed": failed_count, "no_text": no_text_count,
            "cached": cached_count, "load_info": load_info}
