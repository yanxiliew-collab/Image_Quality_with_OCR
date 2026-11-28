"""
測試字元框自動草稿（auto_character_boxes.py，PROGRESS.md D25）。

全部使用合成圖片：用幾個長方形「筆畫」組成多筆畫的方塊字，放在已知位置，
所以每個字的正確外接矩形是已知的。驗證：
    - 橫書、直書（兩欄）、亮字暗底、暗字亮底
    - 多筆畫（上下分開、左右分開、口中有點）合成一個框
    - 數字（橫書並排、直書橫排在同一格）每個數字一個框
    - 中英混合：英文行不被框選
    - 框的誤差 ≤ 1 px（清晰圖片、模糊加雜訊圖片）
    - 閱讀順序與指定的字
    - 字數不一致時標記 low_confidence；自動框一律 draft
    - 寫入 character_boxes.csv 的規則（跳過條件、備份、不改其他圖片）
"""

import cv2
import numpy as np
import pytest

from config import settings
import auto_character_boxes as acb
import character_annotation as ca
import file_utils
import image_io


# ============================================================
# 合成圖片工具
# ============================================================

# 在 20 × 20 的格子內，每種「字」由幾個長方形筆畫組成（x0, y0, x1, y1，max 不含）
SHAPES = {
    # 三條橫線，上下分開（3 個連通元件）
    "three": [(2, 2, 18, 5), (4, 9, 16, 12), (1, 15, 19, 18)],
    # 三條直線，左右分開（橫書時是 3 段，要合成一個字）
    "river": [(2, 3, 5, 18), (8, 1, 11, 19), (15, 3, 18, 17)],
    # 口字框，中間一個點（2 個連通元件）
    "mouth": [(3, 3, 17, 5), (3, 15, 17, 17), (3, 3, 5, 17), (15, 3, 17, 17), (9, 9, 11, 11)],
    # 左右兩個部件（中間有 2 px 空隙）
    "split": [(1, 2, 7, 18), (9, 2, 19, 4), (9, 9, 19, 11), (9, 16, 19, 18), (13, 2, 15, 18)],
    # 十字（1 個連通元件）
    "cross": [(1, 9, 19, 11), (9, 1, 11, 19)],
    # 日字
    "sun": [(4, 1, 16, 3), (4, 9, 16, 11), (4, 17, 16, 19), (4, 1, 6, 19), (14, 1, 16, 19)],
}

# 數字（14 px 高，比字窄）
DIGIT_SHAPES = {
    "1": [(3, 0, 6, 14)],
    "2": [(0, 0, 8, 2), (6, 0, 8, 8), (0, 6, 8, 8), (0, 6, 2, 14), (0, 12, 8, 14)],
    "0": [(0, 0, 8, 2), (0, 12, 8, 14), (0, 0, 2, 14), (6, 0, 8, 14)],
    "5": [(0, 0, 8, 2), (0, 0, 2, 8), (0, 6, 8, 8), (6, 6, 8, 14), (0, 12, 8, 14)],
}

# 英文字母（10 px 高，約字高一半）
LETTER_SHAPE = [(0, 0, 2, 10), (0, 0, 5, 2), (0, 8, 5, 10), (4, 1, 6, 9)]


def draw_shape(image, strokes, left, top, value):
    """在 (left, top) 畫一組筆畫，回傳筆畫的外接矩形（x_min, y_min, x_max, y_max）。"""
    x_values = []
    y_values = []
    for x0, y0, x1, y1 in strokes:
        image[top + y0:top + y1, left + x0:left + x1] = value
        x_values += [left + x0, left + x1]
        y_values += [top + y0, top + y1]
    return (min(x_values), min(y_values), max(x_values), max(y_values))


def make_sign(width, height, dark_text):
    """建立一張有邊框的路牌底圖（BGR），回傳 (image, 字的顏色值)。"""
    background = 210 if dark_text else 40
    text_value = 30 if dark_text else 225
    image = np.full((height, width, 3), background, dtype=np.uint8)
    # 路牌邊框：離圖片邊緣 1 px、2 px 寬（和字一樣的顏色，模擬真實路牌）
    cv2.rectangle(image, (1, 1), (width - 2, height - 2), (text_value,) * 3, 2)
    return image, text_value


def box_tuple(box):
    return (box["x_min"], box["y_min"], box["x_max"], box["y_max"])


def assert_boxes_close(result_boxes, expected, tolerance=1):
    """逐框比對：字相同，四條邊誤差 ≤ tolerance px。"""
    assert len(result_boxes) == len(expected)
    for box, (text, expected_box) in zip(result_boxes, expected):
        assert box["char_text"] == text
        for actual_value, expected_value in zip(box_tuple(box), expected_box):
            assert abs(actual_value - expected_value) <= tolerance, (text, box_tuple(box), expected_box)


def make_horizontal_line(dark_text):
    """橫書一行 4 個多筆畫字：三 川 口 以（形狀 three、river、mouth、split）。"""
    image, value = make_sign(112, 40, dark_text)
    expected = []
    for index, (text, shape) in enumerate([("三", "three"), ("川", "river"), ("口", "mouth"), ("以", "split")]):
        box = draw_shape(image, SHAPES[shape], 10 + index * 24, 10, value)
        expected.append((text, box))
    return image, expected


# ============================================================
# 1. Ground Truth → 要框的字
# ============================================================

def test_build_slots_groups_digits_and_drops_letters():
    slots = acb.build_slots("禁止15噸以上大??左轉")
    assert [("".join(slot["chars"]), slot["kind"]) for slot in slots][:4] == [
        ("禁", "chinese"), ("止", "chinese"), ("15", "digits"), ("噸", "chinese")]
    assert acb.count_slot_characters(slots) == 12
    assert [slot["kind"] for slot in slots].count("question") == 2

    assert acb.count_target_characters("三? Sanyi") == 2          # 英文字母不框
    assert acb.count_target_characters("大德路DadeRd") == 3
    assert acb.count_target_characters("１５公尺") == 4            # 全形數字 NFKC 後是 15
    # 英文字母把數字隔開時，是兩串數字
    assert [slot["kind"] for slot in acb.build_slots("A1B2")] == ["digits", "digits"]
    assert acb.count_target_characters("") == 0


# ============================================================
# 2. 合成圖片：框的位置與字
# ============================================================

@pytest.mark.parametrize("dark_text", [True, False])
def test_horizontal_multi_stroke_characters(dark_text):
    image, expected = make_horizontal_line(dark_text)
    result = acb.generate_boxes(image, "H", "三川口以")
    assert result["polarity"] == ("dark_text" if dark_text else "light_text")
    assert_boxes_close(result["boxes"], expected, tolerance=1)
    # 清晰的合成圖片：完全貼合
    assert [box_tuple(box) for box in result["boxes"]] == [box for _, box in expected]
    assert all(box["confidence_flag"] == "normal" for box in result["boxes"])


@pytest.mark.parametrize("dark_text", [True, False])
def test_vertical_two_columns_reading_order(dark_text):
    """直書兩欄：每欄由上到下、欄與欄由左到右。"""
    image, value = make_sign(70, 90, dark_text)
    expected = []
    layout = [("三", "three", 10, 8), ("川", "river", 10, 34), ("口", "mouth", 10, 60),
              ("日", "sun", 40, 8), ("十", "cross", 40, 34), ("以", "split", 40, 60)]
    for text, shape, left, top in layout:
        expected.append((text, draw_shape(image, SHAPES[shape], left, top, value)))
    result = acb.generate_boxes(image, "V", "三川口日十以")
    assert_boxes_close(result["boxes"], expected, tolerance=1)
    assert [box_tuple(box) for box in result["boxes"]] == [box for _, box in expected]


def test_vertical_digits_side_by_side():
    """直書中的「20」橫排在同一格：切成兩個數字框。"""
    image, value = make_sign(42, 90, True)
    expected = [("大", draw_shape(image, SHAPES["cross"], 11, 8, value))]
    expected.append(("2", draw_shape(image, DIGIT_SHAPES["2"], 11, 37, value)))
    expected.append(("0", draw_shape(image, DIGIT_SHAPES["0"], 22, 37, value)))
    expected.append(("噸", draw_shape(image, SHAPES["mouth"], 11, 62, value)))
    result = acb.generate_boxes(image, "V", "大20噸")
    assert_boxes_close(result["boxes"], expected, tolerance=1)


def test_horizontal_digits_in_line():
    image, value = make_sign(100, 40, True)
    expected = [("禁", draw_shape(image, SHAPES["sun"], 10, 10, value)),
                ("1", draw_shape(image, DIGIT_SHAPES["1"], 32, 13, value)),
                ("5", draw_shape(image, DIGIT_SHAPES["5"], 42, 13, value)),
                ("止", draw_shape(image, SHAPES["cross"], 56, 10, value))]
    result = acb.generate_boxes(image, "H", "禁15止")
    assert_boxes_close(result["boxes"], expected, tolerance=1)


@pytest.mark.parametrize("dark_text", [True, False])
def test_chinese_and_english_lines(dark_text):
    """中英混合：英文行（字高約中文一半）不框；只框 3 個中文字。"""
    image, value = make_sign(110, 56, dark_text)
    expected = []
    for index, (text, shape) in enumerate([("大", "cross"), ("德", "split"), ("路", "mouth")]):
        expected.append((text, draw_shape(image, SHAPES[shape], 14 + index * 30, 8, value)))
    letter_boxes = []
    for index in range(7):
        letter_boxes.append(draw_shape(image, LETTER_SHAPE, 12 + index * 9, 36, value))
    result = acb.generate_boxes(image, "H", "大德路 Dade Rd")
    assert_boxes_close(result["boxes"], expected, tolerance=1)
    assert result["excluded_line_count"] >= 1
    # 沒有任何框碰到英文那一行
    for box in result["boxes"]:
        assert box["y_max"] <= 36


def test_blurred_noisy_image_within_one_pixel():
    """模糊（σ = 0.7）加雜訊後，四條邊仍在 1 px 以內。"""
    for dark_text in [True, False]:
        image, expected = make_horizontal_line(dark_text)
        blurred = cv2.GaussianBlur(image, (0, 0), 0.7)
        noise = np.random.RandomState(0).normal(0, 3, blurred.shape)
        noisy = np.clip(blurred.astype(np.float64) + noise, 0, 255).astype(np.uint8)
        result = acb.generate_boxes(noisy, "H", "三川口以")
        assert_boxes_close(result["boxes"], expected, tolerance=1)


def test_count_mismatch_is_low_confidence_and_never_verified():
    image, expected = make_horizontal_line(True)
    # Ground Truth 多一個字（圖上只有 4 個字）
    result = acb.generate_boxes(image, "H", "三川口以王")
    assert len(result["boxes"]) == 4
    assert all(box["confidence_flag"] == "low_confidence" for box in result["boxes"])
    assert any("不一致" in reason for reason in result["image_reasons"])
    for csv_box in acb.boxes_to_csv_boxes(result["boxes"]):
        assert csv_box["box_status"] == "draft"
        assert csv_box["annotation_method"] == "auto_draft"


def test_mixed_direction_is_low_confidence():
    image, expected = make_horizontal_line(True)
    result = acb.generate_boxes(image, "MIXED", "三川口以")
    assert_boxes_close(result["boxes"], expected, tolerance=1)
    assert all(box["confidence_flag"] == "low_confidence" for box in result["boxes"])


def test_split_digits_counts_pieces():
    mask = np.zeros((10, 20), dtype=bool)
    mask[1:9, 2:5] = True
    mask[1:9, 8:12] = True
    pieces, forced = acb.split_digits(mask, 2)
    assert [acb.mask_bounding_box(piece) for piece in pieces] == [(2, 1, 5, 9), (8, 1, 12, 9)]
    assert forced is False
    # 黏在一起：強制切開
    joined = np.zeros((10, 20), dtype=bool)
    joined[1:9, 2:14] = True
    pieces, forced = acb.split_digits(joined, 2)
    assert len(pieces) == 2 and forced is True


# ============================================================
# 3. 寫入 character_boxes.csv
# ============================================================

def write_image(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    assert cv2.imwrite(str(path), image)


def test_run_auto_boxes_skip_rules_and_csv(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw_images"
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    monkeypatch.setattr(settings, "ERROR_LOG_CSV", tmp_path / "error_log.csv")

    image, expected = make_horizontal_line(True)
    names = ["ok.png", "star.png", "empty.png", "manual.png", "auto.png"]
    sha = {}
    for name in names:
        write_image(raw_dir / name, image)
        sha[name] = image_io.read_image(raw_dir / name)["sha256"]

    pilot_csv = tmp_path / "pilot_images.csv"
    file_utils.write_csv_rows(pilot_csv, ["image_id", "sha256"], [{"image_id": n, "sha256": sha[n]} for n in names])
    review_csv = tmp_path / "image_review.csv"
    texts = {"ok.png": "三川口以", "star.png": "三川*", "empty.png": "", "manual.png": "三川口以", "auto.png": "三川口以"}
    file_utils.write_csv_rows(review_csv, ["image_id", "sha256", "final_ground_truth_text", "review_status"],
                              [{"image_id": n, "sha256": sha[n], "final_ground_truth_text": texts[n],
                                "review_status": "verified"} for n in names])
    roi_csv = tmp_path / "sign_roi.csv"
    file_utils.write_csv_rows(roi_csv, ["image_id", "sha256", "roi_type", "text_direction", "notes"],
                              [{"image_id": n, "sha256": sha[n], "roi_type": "SINGLE", "text_direction": "H",
                                "notes": ""} for n in names])

    # 既有的框：manual.png 有手動 verified 框（舊版欄位）；auto.png 有沒改過的自動草稿
    boxes_csv = tmp_path / "character_boxes.csv"
    old_columns = ["image_id", "sha256", "char_index", "char_text", "x_min", "y_min", "x_max", "y_max",
                   "width_px", "height_px", "area_px2", "box_status", "annotator", "notes"]
    manual_row = {"image_id": "manual.png", "sha256": sha["manual.png"], "char_index": "1", "char_text": "三",
                  "x_min": "11", "y_min": "12", "x_max": "29", "y_max": "28", "width_px": "18", "height_px": "16",
                  "area_px2": "288", "box_status": "verified", "annotator": "y", "notes": "手動"}
    file_utils.write_csv_rows(boxes_csv, old_columns, [manual_row])
    auto_rows = []
    for index, box in enumerate(acb.boxes_to_csv_boxes([{"char_text": "三", "x_min": 1, "y_min": 1, "x_max": 5,
                                                          "y_max": 5, "confidence_flag": "normal", "reasons": []}])):
        auto_rows.append(ca.box_to_row("auto.png", sha["auto.png"], index + 1, box))
    ca.save_image_boxes(boxes_csv, "auto.png", sha["auto.png"], ca.rows_to_boxes(auto_rows, "auto.png")[0])

    result = acb.run_auto_boxes("RUN_TEST", boxes_csv=boxes_csv, pilot_csv=pilot_csv,
                                review_csv=review_csv, roi_csv=roi_csv)
    status = {item["image_id"]: item for item in result["images"]}
    assert status["ok.png"]["status"] == "generated"
    assert status["ok.png"]["box_count"] == 4 and status["ok.png"]["expected_count"] == 4
    assert "*" in status["star.png"]["reasons"][0]
    assert "空的" in status["empty.png"]["reasons"][0]
    assert "手動 verified" in status["manual.png"]["reasons"][0]
    assert "不覆蓋" in status["auto.png"]["reasons"][0]
    assert result["backup_path"] is not None

    _, rows = file_utils.read_csv_rows(boxes_csv)
    manual_after = [row for row in rows if row["image_id"] == "manual.png"]
    assert len(manual_after) == 1
    for name, value in manual_row.items():
        assert manual_after[0][name] == value                     # 手動框一個字都不變
    assert manual_after[0]["annotation_method"] == "manual"
    assert manual_after[0]["auto_x_min"] == "NA"

    ok_rows = [row for row in rows if row["image_id"] == "ok.png"]
    assert [row["char_text"] for row in ok_rows] == ["三", "川", "口", "以"]
    for row, (_, expected_box) in zip(ok_rows, expected):
        assert row["box_status"] == "draft"                       # 絕對不會是 verified
        assert row["annotation_method"] == "auto_draft"
        assert row["annotator"] == "auto"
        assert (int(row["x_min"]), int(row["y_min"]), int(row["x_max"]), int(row["y_max"])) == expected_box
        assert (row["auto_x_min"], row["auto_y_min"], row["auto_x_max"], row["auto_y_max"]) == (
            row["x_min"], row["y_min"], row["x_max"], row["y_max"])
    assert len([row for row in rows if row["image_id"] == "auto.png"]) == 1

    # 第二次執行：ok.png 已經有框 → 跳過，CSV 不變
    before = boxes_csv.read_bytes()
    second = acb.run_auto_boxes("RUN_TEST2", boxes_csv=boxes_csv, pilot_csv=pilot_csv,
                                review_csv=review_csv, roi_csv=roi_csv)
    assert second["generated"] == 0 and boxes_csv.read_bytes() == before

    # 指定重新產生「沒改過的自動草稿」：auto.png（只有 auto_draft／draft）會重新產生；ok.png 也會
    third = acb.run_auto_boxes("RUN_TEST3", regenerate_untouched=True, boxes_csv=boxes_csv, pilot_csv=pilot_csv,
                               review_csv=review_csv, roi_csv=roi_csv)
    regenerated = {item["image_id"] for item in third["images"] if item["status"] == "generated"}
    assert regenerated == {"ok.png", "auto.png"}
    _, rows = file_utils.read_csv_rows(boxes_csv)
    assert len([row for row in rows if row["image_id"] == "auto.png"]) == 4


def test_regenerate_never_touches_edited_or_verified_boxes():
    edited = {"annotation_method": "auto_edited", "box_status": "draft"}
    verified_auto = {"annotation_method": "auto_draft", "box_status": "verified"}
    review = {"review_status": "verified", "sha256": "s", "final_ground_truth_text": "三"}
    for boxes in [[edited], [verified_auto]]:
        reason = acb.decide_skip_reason(review, None, "s", boxes, [], regenerate_untouched=True)
        assert reason is not None and "不覆蓋" in reason
    assert acb.decide_skip_reason({"review_status": "pending", "sha256": "s"}, None, "s", [], [], False) \
        == "Ground Truth 尚未 verified"
    assert "SHA256" in acb.decide_skip_reason(review, None, "other", [], [], False)
