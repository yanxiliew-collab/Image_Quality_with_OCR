"""
測試 OCR 結果解析與文字區域尺寸（不需要載入 PaddleOCR）。
"""

import math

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
