"""
用人工合成圖測試影像指標（不需要真實資料）。
"""

import math

import cv2
import numpy as np
import pytest

import image_metrics as im


def test_uniform_gray_image():
    image = np.full((64, 64, 3), 128, dtype=np.uint8)
    metrics, na_reasons = im.compute_quality_metrics(image)
    assert metrics["brightness"] == 128
    assert metrics["gray_std"] == 0
    assert metrics["dynamic_range"] == 0
    assert metrics["sharpness_laplacian_var"] == 0      # 純色圖的 Laplacian = 0
    assert metrics["tenengrad"] == 0
    assert metrics["edge_density"] == 0
    assert metrics["local_contrast_mean"] == 0
    assert metrics["noise_estimate"] == 0
    # 分母為 0 → NA，並記錄原因
    assert metrics["snr_db"] is None
    assert "snr_db" in na_reasons
    # 沒有亮度變化 → FFT 能量為 0 → NA
    assert metrics["fft_high_frequency_ratio"] is None
    assert "fft_high_frequency_ratio" in na_reasons
    # 灰色沒有飽和度 → 沒有有效色相像素
    assert metrics["hue_valid_pixel_ratio"] == 0
    assert metrics["hsv_h_circular_mean"] is None


def test_pure_red_image_color_metrics():
    image = np.zeros((40, 40, 3), dtype=np.uint8)
    image[:, :, 2] = 255   # BGR 的第 2 個通道是 R
    metrics, _ = im.compute_quality_metrics(image)
    assert metrics["rgb_r_mean"] == 255
    assert metrics["rgb_g_mean"] == 0
    assert metrics["rgb_b_mean"] == 0
    assert metrics["rgb_r_std"] == 0
    assert metrics["hue_valid_pixel_ratio"] == 1
    assert metrics["hsv_h_circular_mean"] == pytest.approx(0, abs=1e-9)
    # Lab 換算：OpenCV 紅色 L=136、a=208、b=195（8-bit 編碼）
    lab = cv2.cvtColor(image[:1, :1], cv2.COLOR_BGR2Lab)[0, 0]
    assert metrics["lab_l_mean"] == pytest.approx(float(lab[0]) * 100 / 255)
    assert metrics["lab_a_mean"] == pytest.approx(float(lab[1]) - 128)
    assert metrics["lab_b_mean"] == pytest.approx(float(lab[2]) - 128)


def test_hue_circular_mean_wraps_around():
    # 一半 H = 2、一半 H = 178：一般平均會得到 90（綠色，錯誤），環狀平均應接近 0（紅色）
    hsv = np.zeros((40, 40, 3), dtype=np.uint8)
    hsv[:, :20, 0] = 2
    hsv[:, 20:, 0] = 178
    hsv[:, :, 1] = 255
    hsv[:, :, 2] = 255
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    metrics, _ = im.compute_quality_metrics(bgr)
    mean_hue = metrics["hsv_h_circular_mean"]
    distance_to_red = min(mean_hue, 180 - mean_hue)
    assert distance_to_red < 1.5


def test_small_image_local_contrast_and_fft_are_na():
    image = np.random.default_rng(0).integers(0, 256, (20, 40, 3), dtype=np.uint8)
    metrics, na_reasons = im.compute_quality_metrics(image)
    for name in ["local_contrast_mean", "local_contrast_median", "local_contrast_std",
                 "fft_high_frequency_ratio", "fft_spectral_centroid"]:
        assert metrics[name] is None
        assert "短邊 20 px" in na_reasons[name]
    # 其他指標照常計算
    assert metrics["sharpness_laplacian_var"] > 0


def test_local_contrast_partial_blocks():
    rng = np.random.default_rng(1)
    gray_36 = rng.integers(0, 256, (36, 36), dtype=np.uint8)   # 16 + 16 + 4 → 3 × 3 = 9 塊
    assert im.compute_local_contrast(gray_36)["local_contrast_block_count"] == 9
    gray_35 = rng.integers(0, 256, (35, 35), dtype=np.uint8)   # 最後 3 px < 4 → 略過 → 2 × 2 = 4 塊
    assert im.compute_local_contrast(gray_35)["local_contrast_block_count"] == 4


def test_local_contrast_value():
    # 左半 0、右半 255 的 16×16 區塊：std = 127.5；另一塊純色：std = 0
    gray = np.zeros((16, 32), dtype=np.uint8)
    gray[:, 8:16] = 255
    result = im.compute_local_contrast(gray)
    assert result["local_contrast_block_count"] == 2
    assert result["local_contrast_mean"] == pytest.approx(127.5 / 2)


def test_checkerboard_is_high_frequency():
    tile = np.indices((64, 64)).sum(axis=0) % 2
    gray = (tile * 255).astype(np.uint8)
    image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    metrics, _ = im.compute_quality_metrics(image)
    assert metrics["fft_high_frequency_ratio"] > 0.9
    assert metrics["edge_density"] > 0


def test_laplacian_ksize3_is_blind_to_1px_checkerboard():
    # 已知限制（寫在指標說明）：OpenCV ksize=3 的 Laplacian 核是 [[2,0,2],[0,-8,0],[2,0,2]]，
    # 1 px 棋盤格的斜角鄰居和中心相同，所以結果剛好是 0；2 px 棋盤格就不是 0
    one_pixel = (np.indices((64, 64)).sum(axis=0) % 2 * 255).astype(np.uint8)
    assert im.compute_sharpness_metrics(one_pixel)["sharpness_laplacian_var"] == 0
    two_pixel = ((np.indices((64, 64)) // 2).sum(axis=0) % 2 * 255).astype(np.uint8)
    assert im.compute_sharpness_metrics(two_pixel)["sharpness_laplacian_var"] > 0


def test_blur_lowers_sharpness():
    rng = np.random.default_rng(2)
    gray = rng.integers(0, 256, (64, 64), dtype=np.uint8)
    sharp = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    blurred = cv2.GaussianBlur(sharp, (0, 0), 2)
    sharp_metrics, _ = im.compute_quality_metrics(sharp)
    blurred_metrics, _ = im.compute_quality_metrics(blurred)
    assert blurred_metrics["sharpness_laplacian_var"] < sharp_metrics["sharpness_laplacian_var"]
    assert blurred_metrics["fft_spectral_centroid"] < sharp_metrics["fft_spectral_centroid"]


def test_snr_formula():
    rng = np.random.default_rng(3)
    gray = rng.integers(0, 256, (48, 48), dtype=np.uint8)
    metrics = im.compute_noise_metrics(gray, {})
    gray_std = float(np.std(gray.astype(np.float64)))
    expected = 20 * math.log10(gray_std / metrics["noise_estimate"])
    assert metrics["snr_db"] == pytest.approx(expected)


def test_basic_info():
    read_result = {"image": np.zeros((10, 40, 3), dtype=np.uint8), "file_size_bytes": 123,
                   "original_channels": 4, "original_bit_depth": 8, "file_format": "PNG",
                   "exif_orientation": 1, "alpha_all_opaque": True}
    info = im.compute_basic_info(read_result)
    assert info["width"] == 40
    assert info["height"] == 10
    assert info["total_pixels"] == 400
    assert info["aspect_ratio"] == 4


def test_every_metric_has_a_definition():
    definitions = im.get_metric_definition_map()
    for name in im.BASIC_INFO_COLUMNS + im.QUALITY_METRIC_COLUMNS:
        assert name in definitions, f"{name} 缺少指標說明"
        for field in im.METRIC_DICTIONARY_COLUMNS:
            assert definitions[name][field] != "", f"{name} 的 {field} 是空的"
