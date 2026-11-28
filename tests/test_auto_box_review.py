"""
測試自動框的人工修正量統計（auto_box_review.py）：
    - IoU、寬高差、四條邊的位移
    - verified 框中 auto_draft／auto_edited／manual 的數量與比例
    - draft 框、SHA256 不同的框不納入
"""

import cv2
import numpy as np

from config import settings
import auto_box_review as review
import character_annotation as ca
import file_utils
import image_io


def test_compute_iou():
    assert review.compute_iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert review.compute_iou((0, 0, 10, 10), (10, 0, 20, 10)) == 0.0          # 只接邊，沒有重疊
    # 交集 5×10 = 50；聯集 100 + 100 − 50 = 150
    assert abs(review.compute_iou((0, 0, 10, 10), (5, 0, 15, 10)) - 50 / 150) < 1e-12


def test_compare_auto_and_final():
    box = {"x_min": 9, "y_min": 20, "x_max": 18, "y_max": 31,
           "auto_x_min": 10, "auto_y_min": 20, "auto_x_max": 17, "auto_y_max": 30}
    result = review.compare_auto_and_final(box)
    assert (result["auto_width_px"], result["final_width_px"], result["width_diff_px"]) == (7, 9, 2)
    assert (result["auto_height_px"], result["final_height_px"], result["height_diff_px"]) == (10, 11, 1)
    assert (result["left_shift_px"], result["top_shift_px"], result["right_shift_px"],
            result["bottom_shift_px"]) == (-1, 0, 1, 1)
    # 自動框完全在最終框內：IoU = 70 / 99
    assert abs(result["iou"] - 70 / 99) < 1e-12


def make_row(image_id, sha, index, box, status, method, flag="NA", auto_box=None):
    row = {"image_id": image_id, "sha256": sha, "char_index": index, "char_text": "字",
           "x_min": box[0], "y_min": box[1], "x_max": box[2], "y_max": box[3],
           "box_status": status, "annotator": "y", "notes": "", "annotation_method": method,
           "confidence_flag": flag, "auto_reason": "NA"}
    for position, name in enumerate(ca.AUTO_COORDINATE_NAMES):
        row[name] = auto_box[position] if auto_box is not None else None
    return row


def test_run_auto_box_review_end_to_end(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw_images"
    raw_dir.mkdir()
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "ERROR_LOG_CSV", tmp_path / "error_log.csv")
    cv2.imwrite(str(raw_dir / "a.png"), np.full((40, 60, 3), 128, dtype=np.uint8))
    sha = image_io.read_image(raw_dir / "a.png")["sha256"]

    rows = [
        make_row("a.png", sha, 1, (10, 10, 20, 20), "verified", "auto_draft", "normal", (10, 10, 20, 20)),
        make_row("a.png", sha, 2, (21, 9, 31, 21), "verified", "auto_edited", "low_confidence", (22, 10, 31, 20)),
        make_row("a.png", sha, 3, (40, 10, 50, 20), "verified", "manual"),
        make_row("a.png", sha, 4, (1, 1, 5, 5), "draft", "auto_draft", "normal", (1, 1, 5, 5)),     # draft 不納入
        make_row("a.png", "old", 5, (1, 1, 5, 5), "verified", "auto_draft", "normal", (1, 1, 5, 5)),  # SHA256 不同
    ]
    boxes_csv = tmp_path / "character_boxes.csv"
    file_utils.write_csv_rows(boxes_csv, ca.CHARACTER_BOX_COLUMNS, rows)

    result = review.run_auto_box_review("RUN_TEST", boxes_csv=boxes_csv,
                                        boxes_output=tmp_path / "boxes.csv", summary_output=tmp_path / "summary.csv")
    assert result["verified_boxes"] == 3
    assert result["auto_verified_boxes"] == 2
    assert result["by_method"] == {"auto_draft": 1, "auto_edited": 1, "manual": 1}

    _, box_rows = file_utils.read_csv_rows(tmp_path / "boxes.csv")
    assert [row["annotation_method"] for row in box_rows] == ["auto_draft", "auto_edited"]
    assert box_rows[0]["iou"] == "1.0" and box_rows[0]["width_diff_px"] == "0"
    assert (box_rows[1]["width_diff_px"], box_rows[1]["height_diff_px"]) == ("1", "2")

    _, summary_rows = file_utils.read_csv_rows(tmp_path / "summary.csv")
    summary = {(row["group"], row["item"]): row["value"] for row in summary_rows}
    assert summary[("verified_boxes", "total")] == "3"
    assert abs(float(summary[("verified_boxes", "auto_draft_percent")]) - 100 / 3) < 1e-9
    assert summary[("verified_boxes", "excluded_count")] == "1"
    assert summary[("draft_boxes", "auto_draft_count")] == "1"
    assert summary[("auto_all", "box_count")] == "2"
    assert summary[("auto_all", "unchanged_coordinate_count")] == "1"
    assert summary[("auto_low_confidence", "box_count")] == "1"
    assert summary[("auto_normal", "iou_mean")] == "1.0"
    # 沒有框的組：NA
    empty = review.build_summary_rows("R", [], [], {"draft_by_method": {}, "excluded": 0})
    values = {(row["group"], row["item"]): row["value"] for row in empty}
    assert values[("verified_boxes", "manual_percent")] is None
    assert values[("auto_all", "iou_mean")] is None
