"""
測試逐字框選工具（FINAL_DEV_PROMPT.md 第 9.1、9.3 節）：
    - 座標「原圖 → 顯示 → 原圖」來回換算（多種縮放倍率，包含非整數倍率）
    - 顯示影像與滑鼠換算使用同一個公式
    - character_boxes.csv 寫入規則（只替換該圖片的列、保留使用者欄位、先備份）
    - 實際開啟 Tkinter 視窗，用模擬滑鼠事件畫框、調整邊緣、儲存、重新開啟
"""

import random

import numpy as np
import pytest

from config import settings
import character_annotation as ca
import file_utils
import image_io


# 測試用倍率：工具內建的全部倍率，加上幾個任意的非整數倍率（例如「適合視窗」可能出現的值）
TEST_ZOOMS = list(settings.CHARACTER_TOOL_ZOOM_LEVELS) + [1.1, 1.333, 1.75, 2.7, 3.3, 7.3]
TEST_SIZES = [1, 2, 17, 37, 100, 427]


# ---------- 1. 座標換算 ----------

def test_display_image_and_click_use_same_formula():
    """每個螢幕像素「顯示的原始像素」= 滑鼠點在那裡時「記錄的原始像素」。"""
    for size in TEST_SIZES:
        for zoom in TEST_ZOOMS:
            indices = ca.make_display_index(size, zoom)
            assert len(indices) == ca.get_display_size(size, zoom)
            for display_pixel in range(len(indices)):
                for offset in [0.0, 0.3, 0.99]:      # 同一個螢幕像素內的任何位置
                    assert ca.display_to_pixel(display_pixel + offset, zoom, size) == indices[display_pixel]


def test_every_original_pixel_is_visible():
    """放大後，每個原始像素都至少顯示在一個螢幕像素上（不會有像素被跳過）。"""
    for size in TEST_SIZES:
        for zoom in TEST_ZOOMS:
            indices = ca.make_display_index(size, zoom)
            assert set(indices.tolist()) == set(range(size))


def test_pixel_center_round_trip_is_exact():
    """原始像素 → 顯示（該像素在畫面上的中心）→ 原始像素：誤差 0。"""
    for size in TEST_SIZES:
        for zoom in TEST_ZOOMS:
            for pixel in range(size):
                display_center = (pixel + 0.5) * zoom
                assert ca.display_to_pixel(display_center, zoom, size) == pixel


def test_box_edge_round_trip():
    """
    原始框 → 畫面上的矩形邊線 → 滑鼠放在邊線上換回原始邊界：
    左、上邊線誤差 0；右、下邊線（滑鼠在線內側）誤差 0；滑鼠正好壓在右、下邊線上誤差 ≤ 1 px。
    """
    random.seed(0)
    width, height = 150, 97
    for zoom in TEST_ZOOMS:
        for _ in range(200):
            x_min = random.randint(0, width - 1)
            x_max = random.randint(x_min + 1, width)
            y_min = random.randint(0, height - 1)
            y_max = random.randint(y_min + 1, height)
            left, top, right, bottom = ca.pixel_box_to_display((x_min, y_min, x_max, y_max), zoom)
            assert ca.display_to_boundary(left, zoom, width, "start") == x_min
            assert ca.display_to_boundary(top, zoom, height, "start") == y_min
            assert ca.display_to_boundary(right - 0.01, zoom, width, "end") == x_max
            assert ca.display_to_boundary(bottom - 0.01, zoom, height, "end") == y_max
            assert abs(ca.display_to_boundary(right, zoom, width, "end") - x_max) <= 1
            assert abs(ca.display_to_boundary(bottom, zoom, height, "end") - y_max) <= 1


def test_grabbing_an_edge_without_moving_keeps_the_box():
    """抓住邊線但不移動（滑鼠在線的兩側 1 個螢幕像素內），框不改變（倍率 ≥ 2 時）。"""
    width, height = 150, 97
    box = (10, 20, 15, 31)
    for zoom in TEST_ZOOMS:
        if zoom < 2:
            continue
        left, top, right, bottom = ca.pixel_box_to_display(box, zoom)
        for offset in [-1, 0, 0.5]:
            assert ca.resize_box_edges(box, {"left", "top"}, left + offset, top + offset,
                                       zoom, width, height) == box
            assert ca.resize_box_edges(box, {"right", "bottom"}, right + offset, bottom + offset,
                                       zoom, width, height) == box


def test_drag_over_displayed_pixels_gives_exact_box():
    """從框左上角像素的第一個螢幕像素，拖到右下角像素的最後一個螢幕像素 → 得到完全相同的框。"""
    random.seed(1)
    width, height = 150, 97
    for zoom in TEST_ZOOMS:
        column_index = ca.make_display_index(width, zoom)
        row_index = ca.make_display_index(height, zoom)
        for _ in range(100):
            x_min = random.randint(0, width - 1)
            x_max = random.randint(x_min + 1, width)
            y_min = random.randint(0, height - 1)
            y_max = random.randint(y_min + 1, height)
            start_x = int(np.flatnonzero(column_index == x_min)[0])
            start_y = int(np.flatnonzero(row_index == y_min)[0])
            end_x = int(np.flatnonzero(column_index == x_max - 1)[-1])
            end_y = int(np.flatnonzero(row_index == y_max - 1)[-1])
            box = ca.drag_to_pixel_box(start_x, start_y, end_x, end_y, zoom, width, height)
            assert box == (x_min, y_min, x_max, y_max)
            # 反方向拖曳結果相同
            assert ca.drag_to_pixel_box(end_x, end_y, start_x, start_y, zoom, width, height) == box


def test_drag_single_pixel_and_outside_image():
    # 4 倍時，螢幕 12～15 都是原始像素 3
    assert ca.drag_to_pixel_box(12, 20, 15, 23, 4, 10, 10) == (3, 5, 4, 6)
    # 拖到圖片外面 → 限制在圖片範圍內
    assert ca.drag_to_pixel_box(-30, -30, 999, 999, 4, 10, 8) == (0, 0, 10, 8)


def test_resize_edges_and_minimum_size():
    box = (3, 3, 6, 6)          # 4 倍時，邊界 b 在畫面上的位置是 4b
    # 右邊拖到邊界 8 附近 → x_max = 8
    assert ca.resize_box_edges(box, {"right"}, 8 * 4 + 1, 0, 4, 20, 20) == (3, 3, 8, 6)
    # 左邊拖到邊界 1 附近 → x_min = 1
    assert ca.resize_box_edges(box, {"left"}, 1 * 4 - 1, 0, 4, 20, 20) == (1, 3, 6, 6)
    # 左邊拖過右邊 → 至少保留 1 px
    assert ca.resize_box_edges(box, {"left"}, 15 * 4, 0, 4, 20, 20) == (5, 3, 6, 6)
    # 左上角一起拖
    assert ca.resize_box_edges(box, {"left", "top"}, 0, 0, 4, 20, 20) == (0, 0, 6, 6)
    # 拖到圖片外 → 限制在圖片範圍
    assert ca.resize_box_edges(box, {"right", "bottom"}, 999, 999, 4, 20, 10) == (3, 3, 20, 10)
    # 1 倍時，右邊拖到某個像素上 → 那個像素包含在框內（和畫新框的規則一致）
    assert ca.resize_box_edges(box, {"right"}, 9, 0, 1, 20, 20) == (3, 3, 10, 6)
    assert ca.resize_box_edges(box, {"left"}, 1, 0, 1, 20, 20) == (1, 3, 6, 6)


def test_find_edges_and_box_at():
    box = (10, 10, 20, 20)   # 4 倍時畫面上是 40～80
    assert ca.find_edges_near(box, 4, 40, 60, 6) == {"left"}
    assert ca.find_edges_near(box, 4, 81, 79, 6) == {"right", "bottom"}
    assert ca.find_edges_near(box, 4, 60, 60, 6) == set()       # 框中央
    boxes = [{"x_min": 0, "y_min": 0, "x_max": 30, "y_max": 30},
             {"x_min": 10, "y_min": 10, "x_max": 20, "y_max": 20}]
    assert ca.find_box_at(boxes, 4, 60, 60) == 1                 # 兩個框都包含 → 選小的
    assert ca.find_box_at(boxes, 4, 10, 10) == 0
    assert ca.find_box_at(boxes, 4, 200, 200) is None


def test_display_image_keeps_pixel_values():
    image = np.zeros((2, 3, 3), dtype=np.uint8)
    image[0, 1] = [10, 20, 30]          # BGR
    display = ca.make_display_image(image, 4)
    assert display.shape == (8, 12, 3)
    assert display[0:4, 4:8].tolist() == [[[30, 20, 10]] * 4] * 4   # RGB，一整塊 4×4
    assert display[4:8, 4:8].max() == 0


def test_zoom_levels_respect_display_limit():
    allowed = ca.allowed_zoom_levels(427, 356, [1, 2, 8, 10, 12], 4000)
    assert allowed == [1, 2, 8]          # 427 × 10 = 4270 > 4000
    assert ca.choose_fit_zoom(37, 17, 900, 600, [1, 2, 8, 16, 24, 32], 4000) == 24
    assert ca.choose_fit_zoom(2000, 2000, 900, 600, [1, 2], 4000) == 1   # 最小 1 倍


# ---------- 2. CSV ----------

def make_box(x_min, y_min, x_max, y_max, text="字", status="draft"):
    return {"char_text": text, "x_min": x_min, "y_min": y_min, "x_max": x_max, "y_max": y_max,
            "box_status": status, "annotator": "A", "notes": "", "extra": {}}


def test_box_to_row_size_and_area():
    row = ca.box_to_row("a.png", "sha", 1, make_box(3, 5, 4, 6))
    assert (row["width_px"], row["height_px"], row["area_px2"]) == (1, 1, 1)
    row = ca.box_to_row("a.png", "sha", 2, make_box(10, 20, 17, 31))
    assert (row["width_px"], row["height_px"], row["area_px2"]) == (7, 11, 77)


def test_validate_box():
    assert ca.validate_box(make_box(0, 0, 10, 8), 10, 8) == []
    assert len(ca.validate_box(make_box(0, 0, 11, 8), 10, 8)) == 1
    assert len(ca.validate_box(make_box(5, 0, 5, 8), 10, 8)) == 1
    assert len(ca.validate_box(make_box(0, 0, 1, 1, text="", status="verified"), 10, 8)) == 1
    assert len(ca.validate_box(make_box(0, 0, 1, 1, status="done"), 10, 8)) == 1


def test_replace_image_rows_keeps_other_images_in_place():
    rows = [{"image_id": "a.png", "char_index": "1"}, {"image_id": "b.png", "char_index": "1"},
            {"image_id": "b.png", "char_index": "2"}, {"image_id": "c.png", "char_index": "1"}]
    new_rows = [{"image_id": "b.png", "char_index": 1}]
    merged = ca.replace_image_rows(rows, "b.png", new_rows)
    assert [row["image_id"] for row in merged] == ["a.png", "b.png", "c.png"]
    assert merged[0] is rows[0] and merged[2] is rows[3]
    assert ca.replace_image_rows(rows, "d.png", new_rows)[-1] is new_rows[0]


def test_save_and_reload_boxes(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    path = tmp_path / "character_boxes.csv"
    # 既有檔案：另一張圖片的資料 + 使用者自己加的欄位
    other = {"image_id": "other.png", "sha256": "s", "char_index": "1", "char_text": "前",
             "x_min": "1", "y_min": "1", "x_max": "3", "y_max": "3", "width_px": "2", "height_px": "2",
             "area_px2": "4", "box_status": "verified", "annotator": "B", "notes": "", "my_col": "keep"}
    file_utils.write_csv_rows(path, ca.CHARACTER_BOX_COLUMNS + ["my_col"], [other])

    boxes = [make_box(10, 20, 17, 31, "方"), make_box(0, 0, 1, 1, "?")]
    backup_path = ca.save_image_boxes(path, "a.png", "sha_a", boxes)
    assert backup_path is not None and backup_path.exists()

    fieldnames, rows = file_utils.read_csv_rows(path)
    assert fieldnames[-1] == "my_col"
    assert rows[0] == other                               # 其他圖片一個字都不變
    assert rows[1]["char_index"] == "1" and rows[1]["char_text"] == "方"
    assert rows[1]["width_px"] == "7" and rows[1]["area_px2"] == "77"
    assert rows[1]["my_col"] == ""                        # 新框的使用者欄位留空白
    assert rows[2]["char_index"] == "2"

    loaded, problems = ca.rows_to_boxes(rows, "a.png")
    assert problems == []
    assert [ca.box_coordinates(box) for box in loaded] == [(10, 20, 17, 31), (0, 0, 1, 1)]
    assert loaded[0]["stored_sha256"] == "sha_a"


def test_rows_with_bad_numbers_are_reported():
    rows = [{"image_id": "a.png", "char_index": "1", "x_min": "1.5", "y_min": "0", "x_max": "3", "y_max": "3"},
            {"image_id": "a.png", "char_index": "2", "x_min": "1", "y_min": "0", "x_max": "3", "y_max": "3"}]
    boxes, problems = ca.rows_to_boxes(rows, "a.png")
    assert len(boxes) == 1 and len(problems) == 1


def test_sort_reading_order_matches_ocr_rule():
    # 第二行在下面；第一行兩個字左右相反輸入
    boxes = [make_box(20, 0, 30, 10, "B"), make_box(0, 0, 10, 10, "A"), make_box(0, 20, 10, 30, "C")]
    assert [box["char_text"] for box in ca.sort_boxes_reading_order(boxes)] == ["A", "B", "C"]


def test_pilot_ids_missing_file(tmp_path):
    assert ca.load_pilot_image_ids(tmp_path / "missing.csv") == []


def test_latin_letters_are_detected():
    """PROGRESS.md D16：英文字母不框選，工具會提醒。"""
    assert ca.contains_latin_letter("R")
    assert ca.contains_latin_letter("ｄ")          # 全形字母，NFKC 後是 d
    assert not ca.contains_latin_letter("路")
    assert not ca.contains_latin_letter("5")
    assert not ca.contains_latin_letter("?")


# ---------- 3. 實際開啟 Tkinter 視窗（模擬滑鼠） ----------

def press_drag_release(app, start, end):
    """在畫布上模擬：在 start 按下左鍵 → 拖到 end → 放開（座標是畫布座標，會換成視窗座標）。"""
    canvas = app.canvas
    offset_x = canvas.canvasx(0)
    offset_y = canvas.canvasy(0)
    start_x, start_y = int(start[0] - offset_x), int(start[1] - offset_y)
    end_x, end_y = int(end[0] - offset_x), int(end[1] - offset_y)
    canvas.event_generate("<ButtonPress-1>", x=start_x, y=start_y)
    canvas.event_generate("<B1-Motion>", x=end_x, y=end_y, state=0x100)
    canvas.event_generate("<ButtonRelease-1>", x=end_x, y=end_y, state=0x100)
    app.root.update()


def scroll_to_show(app, display_x, display_y):
    """捲動畫布，讓畫布座標 (display_x, display_y) 出現在可見範圍左上方附近。"""
    display_width = ca.get_display_size(app.width, app.zoom)
    display_height = ca.get_display_size(app.height, app.zoom)
    app.canvas.xview_moveto(max(0.0, (display_x - 20) / display_width))
    app.canvas.yview_moveto(max(0.0, (display_y - 20) / display_height))
    app.root.update()


def test_tk_window_draw_resize_save_reload(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"無法建立 Tk 視窗：{error}")

    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    csv_path = tmp_path / "character_boxes.csv"
    image_id = "sign_30.png"          # 實際資料：150 × 97 px
    try:
        app = ca.CharacterAnnotationApp(root, [image_id, "sign_01.png"], csv_path, "test")
        app.ask_yes_no = lambda title, message: True
        assert app.opened
        assert (app.width, app.height) == (150, 97)
        # 工具顯示的陣列 = image_io 讀出的陣列
        expected_image = image_io.read_image(image_io.image_id_to_path(image_id))["image"]
        assert np.array_equal(app.image, expected_image)

        expected_boxes = []
        test_cases = [(1, (10, 20, 15, 31)), (1.25, (0, 0, 3, 4)), (2.5, (40, 50, 47, 61)),
                      (8, (60, 10, 66, 18)), (24, (140, 90, 150, 97)),
                      (16, (5, 7, 6, 8))]       # 在同一個方格內拖曳 → 1 × 1 的框（USER_GUIDE DPI 測試第 5 步）
        for zoom, box in test_cases:
            app.set_zoom(zoom)
            column_index = ca.make_display_index(app.width, zoom)
            row_index = ca.make_display_index(app.height, zoom)
            start = (int(np.flatnonzero(column_index == box[0])[0]), int(np.flatnonzero(row_index == box[1])[0]))
            end = (int(np.flatnonzero(column_index == box[2] - 1)[-1]),
                   int(np.flatnonzero(row_index == box[3] - 1)[-1]))
            # 大倍率時需要捲動畫布（測試 canvasx／canvasy 的換算）
            scroll_to_show(app, start[0], start[1])
            # 按住 Shift 以外的方式：先取消選取，避免按在前一個框的邊緣
            app.select_box(None)
            press_drag_release(app, start, end)
            assert ca.box_coordinates(app.boxes[-1]) == box, f"zoom={zoom}"
            app.char_var.set(f"z{zoom}")
            app.apply_text()
            expected_boxes.append(box)

        # 拖曳右邊緣：8 倍時把第 1 個框的右邊往右拖 2 個原始像素
        app.set_zoom(8)
        scroll_to_show(app, 0, 0)
        app.select_box(0)
        right_edge = 15 * 8
        middle_y = (20 + 31) / 2 * 8
        press_drag_release(app, (right_edge, middle_y), (right_edge + 2 * 8 + 3, middle_y))
        assert ca.box_coordinates(app.boxes[0]) == (10, 20, 17, 31)
        expected_boxes[0] = (10, 20, 17, 31)

        # 沒有填標註者 → 不儲存
        app.show_warning = lambda title, message: None
        assert app.save() is False
        app.annotator_var.set("tester")
        assert app.save() is True
        assert app.dirty is False

        _, rows = file_utils.read_csv_rows(csv_path)
        saved = [(int(row["x_min"]), int(row["y_min"]), int(row["x_max"]), int(row["y_max"])) for row in rows]
        assert saved == expected_boxes
        assert rows[0]["width_px"] == "7" and rows[0]["height_px"] == "11" and rows[0]["area_px2"] == "77"
        assert all(row["sha256"] == app.sha256 for row in rows)
        assert all(row["annotator"] == "tester" for row in rows)

        # 換到下一張再回來：重新從 CSV 讀出相同的框
        app.go_next()
        assert app.image_id == "sign_01.png" and app.boxes == []
        app.go_previous()
        assert [ca.box_coordinates(box) for box in app.boxes] == expected_boxes
    finally:
        root.destroy()
