"""
測試 OCR 結果解析與文字區域尺寸（不需要載入 PaddleOCR）。
"""

import math

import numpy as np
import pytest

import ocr_engine


def test_polygon_area_shoelace():
    square = [[0, 0], [10, 0], [10, 10], [0, 10]]
    assert ocr_engine.polygon_area(square) == 100
    triangle = [[0, 0], [4, 0], [0, 3]]
    assert ocr_engine.polygon_area(triangle) == 6


def test_axis_aligned_region_size():
    size = ocr_engine.compute_region_size([[5, 5], [25, 5], [25, 15], [5, 15]])
    assert size["width"] == 20
    assert size["height"] == 10
    assert size["area"] == 200


def test_rotated_region_size():
    # 寬 20、高 10 的矩形旋轉 30 度：寬高面積都不變
    angle = math.radians(30)
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)
    corners = [(0, 0), (20, 0), (20, 10), (0, 10)]
    polygon = [[x * cos_a - y * sin_a, x * sin_a + y * cos_a] for x, y in corners]
    size = ocr_engine.compute_region_size(polygon)
    assert size["width"] == pytest.approx(20)
    assert size["height"] == pytest.approx(10)
    assert size["area"] == pytest.approx(200)


def test_trapezoid_uses_average_of_sides():
    # 上邊 10、下邊 20、左右邊都是高 10 的斜邊
    polygon = [[5, 0], [15, 0], [20, 10], [0, 10]]
    size = ocr_engine.compute_region_size(polygon)
    assert size["width"] == 15
    assert size["height"] == pytest.approx(math.sqrt(125))


def test_summary_without_regions_is_na():
    summary = ocr_engine.summarize_region_sizes([])
    assert summary["detection_region_height_median"] is None
    assert summary["region_size_na_reason"] != ""


def test_summary_statistics():
    regions = [
        {"polygon": [[0, 0], [10, 0], [10, 10], [0, 10]]},
        {"polygon": [[0, 0], [10, 0], [10, 20], [0, 20]]},
        {"polygon": [[0, 0], [10, 0], [10, 30], [0, 30]]},
    ]
    summary = ocr_engine.summarize_region_sizes(regions)
    assert summary["detection_region_height_median"] == 20
    assert summary["detection_region_height_min"] == 10
    assert summary["detection_region_height_max"] == 30
    assert summary["detection_region_area_median"] == 200
    assert summary["detection_region_area_max"] == 300
    assert summary["detection_region_short_side"] == 10


def test_short_side_handles_vertical_text():
    """直書的框：Height 是整欄長度，短邊才接近字寬（PROGRESS.md D17）。"""
    regions = [
        {"polygon": [[0, 0], [40, 0], [40, 10], [0, 10]]},     # 橫書：寬 40、高 10 → 短邊 10
        {"polygon": [[0, 0], [14, 0], [14, 60], [0, 60]]},     # 直書：寬 14、高 60 → 短邊 14
        {"polygon": [[0, 0], [16, 0], [16, 80], [0, 80]]},     # 直書：寬 16、高 80 → 短邊 16
    ]
    summary = ocr_engine.summarize_region_sizes(regions)
    assert summary["detection_region_height_median"] == 60
    assert summary["detection_region_short_side"] == 14
    assert ocr_engine.summarize_region_sizes([])["detection_region_short_side"] is None


# 模擬 PaddleX 的 CropByPolys：裁切後若「高 / 寬 ≥ 1.5」就呼叫模組裡的 np.rot90
FAKE_CROP_SOURCE = '''
import numpy as np


class FakeCropByPolys:
    def get_minarea_rect_crop(self, img, points):
        x_values = [point[0] for point in points]
        y_values = [point[1] for point in points]
        crop = img[int(min(y_values)):int(max(y_values)), int(min(x_values)):int(max(x_values))]
        if crop.shape[0] * 1.0 / crop.shape[1] >= 1.5:
            crop = np.rot90(crop)
        return crop
'''


def make_fake_crop_ocr(monkeypatch):
    """建立有 paddlex_pipeline._pipeline._crop_by_polys 結構的假物件（放在獨立的假模組裡）。"""
    import sys
    import types
    from types import SimpleNamespace
    module = types.ModuleType("fake_crop_module")
    monkeypatch.setitem(sys.modules, "fake_crop_module", module)
    exec(FAKE_CROP_SOURCE, module.__dict__)
    crop_op = module.FakeCropByPolys()
    fake_ocr = SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=SimpleNamespace(_crop_by_polys=crop_op)))
    return fake_ocr, crop_op


def test_rotation_recorder_reads_rot90_calls_from_flow(monkeypatch):
    fake_ocr, crop_op = make_fake_crop_ocr(monkeypatch)
    record = ocr_engine.install_rec_rotation_recorder(fake_ocr)
    image = np.arange(100 * 100 * 3, dtype=np.uint8).reshape(100, 100, 3)
    wide = [[0, 0], [40, 0], [40, 10], [0, 10]]
    tall = [[50, 0], [60, 0], [60, 40], [50, 40]]
    other = [[70, 70], [80, 70], [80, 80], [70, 80]]

    ocr_engine.clear_rotation_record(record)
    wide_crop = crop_op.get_minarea_rect_crop(image, np.array(wide))
    tall_crop = crop_op.get_minarea_rect_crop(image, np.array(tall))
    # 記錄器不改變裁切結果：旋轉仍由「PaddleX」執行
    assert wide_crop.shape[:2] == (10, 40)
    assert np.array_equal(tall_crop, np.rot90(image[0:40, 50:60]))
    assert [crop["rotated"] for crop in record["crops"]] == [False, True]

    regions = [{"text": "a", "polygon": [[float(x), float(y)] for x, y in tall]},
               {"text": "b", "polygon": [[float(x), float(y)] for x, y in wide]},
               {"text": "c", "polygon": [[float(x), float(y)] for x, y in other]}]
    assert ocr_engine.attach_rotation_to_regions(regions, record) == 1
    assert regions[0]["rotated_before_rec"] is True
    assert regions[1]["rotated_before_rec"] is False
    assert regions[2]["rotated_before_rec"] is None          # 沒有裁切紀錄 → NA，不推算
    assert ocr_engine.count_rotated_regions(regions[:2]) == 1
    assert ocr_engine.count_rotated_regions(regions) is None

    ocr_engine.clear_rotation_record(record)
    assert record["crops"] == []


def test_build_row_counts_rotated_regions():
    square = [[0, 0], [10, 0], [10, 10], [0, 10]]
    record = {"ocr_status": "success", "detected_region_count": 2, "ocr_time_seconds": 0.05, "versions": {},
              "regions": [{"text": "岔路", "score": 0.9, "polygon": square, "rotated_before_rec": True},
                          {"text": "EXIT", "score": 0.9, "polygon": square, "rotated_before_rec": False}]}
    row = ocr_engine.build_row_from_record(record, "RUN", "d.png")
    assert row["rec_rotated_region_count"] == 1
    assert '"rotated_before_rec": true' in row["regions_json"]


SAMPLE_RESULT = {
    "dt_polys": [[[14, 18], [40, 16], [47, 80], [21, 83]]],
    "text_det_params": {"limit_side_len": 64, "limit_type": "min", "thresh": 0.3,
                        "max_side_limit": 4000, "box_thresh": 0.6, "unclip_ratio": 1.5},
    "text_rec_score_thresh": 0.0,
    "rec_texts": ["岔路"],
    "rec_scores": [0.92],
    "rec_polys": [[[14, 18], [40, 16], [47, 80], [21, 83]]],
}


def test_parse_ocr_result():
    parsed = ocr_engine.parse_ocr_result(SAMPLE_RESULT)
    assert parsed["detected_region_count"] == 1
    assert parsed["regions"][0]["text"] == "岔路"
    assert parsed["regions"][0]["score"] == 0.92
    assert parsed["regions"][0]["polygon"][2] == [47.0, 80.0]


def test_applied_parameters_match_settings():
    parsed = ocr_engine.parse_ocr_result(SAMPLE_RESULT)
    ocr_engine.check_applied_parameters(parsed)   # 不應丟出錯誤


def test_applied_parameters_mismatch_stops():
    changed = dict(SAMPLE_RESULT)
    changed["text_det_params"] = dict(SAMPLE_RESULT["text_det_params"], limit_side_len=960)
    parsed = ocr_engine.parse_ocr_result(changed)
    with pytest.raises(ocr_engine.OcrConfigurationError):
        ocr_engine.check_applied_parameters(parsed)


def test_build_row_separates_failure_and_no_text():
    failed = ocr_engine.build_row_from_record(
        {"ocr_status": "failed", "error_message": "boom", "versions": {}}, "RUN", "a.png")
    assert failed["ocr_status"] == "failed"
    assert failed.get("has_text") is None

    empty = ocr_engine.build_row_from_record(
        {"ocr_status": "success", "regions": [], "detected_region_count": 0,
         "ocr_time_seconds": 0.05, "versions": {}}, "RUN", "b.png")
    assert empty["ocr_status"] == "success"
    assert empty["has_text"] is False
    assert empty["average_confidence"] is None


class FakeResizeOp:
    """模擬 PaddleX 的 DetResizeForTest：高 + 寬 < 64 時補邊，再放大 2 倍。"""

    def image_padding(self, image, value=0):
        padded = np.zeros((max(32, image.shape[0]), max(32, image.shape[1]), 3), dtype=np.uint8)
        padded[:image.shape[0], :image.shape[1]] = image
        return padded

    def __call__(self, imgs, **kwargs):
        image = imgs[0]
        source_height, source_width = image.shape[:2]
        if source_height + source_width < 64:
            image = self.image_padding(image)
        resized = np.zeros((image.shape[0] * 2, image.shape[1] * 2, 3), dtype=np.uint8)
        return [resized], [np.array([source_height, source_width, 2.0, 2.0])]


def make_fake_ocr():
    """建立有 paddlex_pipeline._pipeline.text_det_model.pre_tfs 結構的假物件。"""
    from types import SimpleNamespace
    det_model = SimpleNamespace(pre_tfs={"Resize": FakeResizeOp()})
    return SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=SimpleNamespace(text_det_model=det_model)))


def test_det_input_recorder_reads_values_from_flow():
    fake_ocr = make_fake_ocr()
    record = ocr_engine.install_det_input_recorder(fake_ocr)
    resize = fake_ocr.paddlex_pipeline._pipeline.text_det_model.pre_tfs["Resize"]

    # 一般圖片：不補邊
    record.clear()
    resize(imgs=[np.zeros((40, 50, 3), dtype=np.uint8)])
    fields = ocr_engine.build_det_input_fields(record, 40, 50)
    assert (fields["det_input_height"], fields["det_input_width"]) == (80, 100)
    assert fields["det_padded"] is False
    assert fields["det_padded_height"] is None
    assert fields["det_scale_factor"] == 2.0

    # 很小的圖片：會先補邊，記錄補邊後尺寸
    record.clear()
    resize(imgs=[np.zeros((17, 37, 3), dtype=np.uint8)])
    fields = ocr_engine.build_det_input_fields(record, 17, 37)
    assert fields["det_padded"] is True
    assert (fields["det_padded_height"], fields["det_padded_width"]) == (32, 37)
    assert (fields["det_original_height"], fields["det_original_width"]) == (17, 37)


def test_det_input_fields_stop_when_missing_or_mismatched():
    with pytest.raises(ocr_engine.OcrConfigurationError):
        ocr_engine.build_det_input_fields({}, 10, 10)
    record = {"image_count": 1, "input_height": 64, "input_width": 64, "original_height": 20,
              "original_width": 30, "ratio_h": 3.2, "ratio_w": 2.1}
    with pytest.raises(ocr_engine.OcrConfigurationError):
        ocr_engine.build_det_input_fields(record, 21, 30)
    # 短邊是高 → 取高方向的比例；短邊是寬 → 取寬方向的比例
    assert ocr_engine.build_det_input_fields(record, 20, 30)["det_scale_factor"] == 3.2
    tall = dict(record, original_height=30, original_width=20)
    assert ocr_engine.build_det_input_fields(tall, 30, 20)["det_scale_factor"] == 2.1


def test_only_empty_text_regions_means_no_text():
    square = [[0, 0], [10, 0], [10, 10], [0, 10]]
    record = {"ocr_status": "success", "detected_region_count": 2, "ocr_time_seconds": 0.05,
              "versions": {}, "regions": [{"text": "", "score": 0.0, "polygon": square},
                                          {"text": " ", "score": 0.0, "polygon": square}]}
    row = ocr_engine.build_row_from_record(record, "RUN", "c.png")
    assert row["region_count"] == 2
    assert row["empty_text_region_count"] == 2
    assert row["has_text"] is False
    assert row["average_confidence"] == 0.0   # 照實計算，不過濾
