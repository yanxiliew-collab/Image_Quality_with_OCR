"""
用合成資料測試 ROI 品質分析（FINAL_DEV_PROMPT.md 第 9.4 節 + PROGRESS.md D9、D19）。
"""

import cv2
import numpy as np

from config import settings
import file_utils
import image_io
import image_metrics
import roi_analysis


def write_png(folder, name, image):
    """把合成影像存成 PNG（測試用的暫存 raw_images 資料夾），回傳 SHA256。"""
    path = folder / name
    success, encoded = cv2.imencode(".png", image)
    assert success
    encoded.tofile(str(path))
    return image_io.compute_image_sha256(path)


def setup_folders(tmp_path, monkeypatch):
    """建立暫存的 raw_images 與 error_log，避免碰到正式資料。"""
    raw_dir = tmp_path / "raw_images"
    raw_dir.mkdir()
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "ERROR_LOG_CSV", tmp_path / "error_log.csv")
    return raw_dir


def test_roi_metrics_equal_whole_image_metrics(tmp_path, monkeypatch):
    raw_dir = setup_folders(tmp_path, monkeypatch)
    random_generator = np.random.default_rng(0)
    image = random_generator.integers(0, 256, size=(40, 50, 3), dtype=np.uint8)
    sha = write_png(raw_dir, "a.png", image)

    sign_roi_csv = tmp_path / "sign_roi.csv"
    file_utils.write_csv_rows(sign_roi_csv, ["image_id", "sha256", "roi_type", "text_direction", "notes"],
                              [{"image_id": "a.png", "sha256": sha, "roi_type": "SINGLE",
                                "text_direction": "H", "notes": ""}])
    output_csv = tmp_path / "roi_metrics.csv"
    result = roi_analysis.run_roi_analysis("RUN_TEST", sign_roi_csv, output_csv)
    assert result["success"] == 1 and result["failed"] == 0

    _, rows = file_utils.read_csv_rows(output_csv)
    row = rows[0]
    assert row["roi_type"] == "SINGLE" and row["text_direction"] == "H" and row["label_na_reason"] == ""
    assert row["roi_definition"] == "whole_image"
    assert (row["roi_x_min"], row["roi_y_min"], row["roi_x_max"], row["roi_y_max"]) == ("0", "0", "50", "40")
    assert (row["roi_width"], row["roi_height"], row["roi_area"]) == ("50", "40", "2000")

    # ROI = 整張圖 → 數值和全圖指標函式的結果完全相同（同一個函式、同一份陣列）
    expected, _ = image_metrics.compute_quality_metrics(image_io.read_image(raw_dir / "a.png")["image"])
    for name in image_metrics.QUALITY_METRIC_COLUMNS:
        assert row[name] == file_utils.to_csv_value(expected[name]), name


def test_labels_are_cleaned_without_touching_sign_roi(tmp_path, monkeypatch):
    raw_dir = setup_folders(tmp_path, monkeypatch)
    image = np.full((40, 40, 3), 128, dtype=np.uint8)
    sha = write_png(raw_dir, "a.png", image)
    rows = [
        {"image_id": "a.png", "sha256": sha, "roi_type": "", "text_direction": "V", "notes": ""},
        {"image_id": "a.png", "sha256": sha, "roi_type": "single", "text_direction": "MIXED", "notes": ""},
        {"image_id": "a.png", "sha256": "old_sha", "roi_type": "COMPOSITE", "text_direction": "H", "notes": ""},
    ]
    sign_roi_csv = tmp_path / "sign_roi.csv"
    file_utils.write_csv_rows(sign_roi_csv, ["image_id", "sha256", "roi_type", "text_direction", "notes"], rows)
    before = sign_roi_csv.read_bytes()

    output_csv = tmp_path / "roi_metrics.csv"
    roi_analysis.run_roi_analysis("RUN_TEST", sign_roi_csv, output_csv)
    _, output = file_utils.read_csv_rows(output_csv)

    assert output[0]["roi_type"] == "NA" and output[0]["text_direction"] == "V"
    assert "roi_type 尚未填寫" in output[0]["label_na_reason"]
    assert output[1]["roi_type"] == "NA" and output[1]["text_direction"] == "MIXED"
    assert "single" in output[1]["label_na_reason"]
    assert output[2]["roi_type"] == "NA" and output[2]["text_direction"] == "NA"   # SHA256 不同 → 兩個都 NA
    assert "SHA256" in output[2]["label_na_reason"]
    assert sign_roi_csv.read_bytes() == before                                      # 人工資料不修改


def test_small_roi_uses_32px_rule_and_missing_image_fails(tmp_path, monkeypatch):
    raw_dir = setup_folders(tmp_path, monkeypatch)
    random_generator = np.random.default_rng(1)
    sha = write_png(raw_dir, "small.png", random_generator.integers(0, 256, size=(20, 30, 3), dtype=np.uint8))
    sign_roi_csv = tmp_path / "sign_roi.csv"
    file_utils.write_csv_rows(sign_roi_csv, ["image_id", "sha256", "roi_type", "text_direction", "notes"],
                              [{"image_id": "small.png", "sha256": sha, "roi_type": "SINGLE",
                                "text_direction": "H", "notes": ""},
                               {"image_id": "gone.png", "sha256": "x", "roi_type": "SINGLE",
                                "text_direction": "H", "notes": ""}])
    output_csv = tmp_path / "roi_metrics.csv"
    result = roi_analysis.run_roi_analysis("RUN_TEST", sign_roi_csv, output_csv)
    assert result["success"] == 1 and result["failed"] == 1

    _, output = file_utils.read_csv_rows(output_csv)
    assert output[0]["local_contrast_mean"] == "NA" and output[0]["fft_spectral_centroid"] == "NA"
    assert "20 px < 32 px" in output[0]["na_reasons"]
    assert output[0]["sharpness_laplacian_var"] != "NA"
    assert output[1]["status"] == "failed" and output[1]["sharpness_laplacian_var"] == "NA"
    _, errors = file_utils.read_csv_rows(tmp_path / "error_log.csv")
    assert errors[0]["image_id"] == "gone.png" and errors[0]["stage"] == "roi_analysis"
