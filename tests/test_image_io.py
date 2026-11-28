"""
測試統一讀圖：中文路徑、EXIF 方向、灰階、Alpha、16-bit、不可寫入原始圖片資料夾。
"""

import hashlib

import cv2
import numpy as np
import pytest
from PIL import Image, ImageOps

from config import settings
import image_io


def write_png(path, image):
    """用 cv2.imencode + tofile 寫測試圖片（支援中文路徑）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    encoded.tofile(str(path))


def test_chinese_path_and_sha256(tmp_path):
    path = tmp_path / "中文資料夾" / "路牌測試.png"
    image = np.zeros((10, 20, 3), dtype=np.uint8)
    image[:, :10] = (255, 0, 0)
    write_png(path, image)
    result = image_io.read_image(path)
    assert result["image"].shape == (10, 20, 3)
    assert np.array_equal(result["image"], image)
    assert result["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["file_format"] == "PNG"
    assert result["original_channels"] == 3
    assert result["original_bit_depth"] == 8


def test_gray_image_becomes_bgr(tmp_path):
    path = tmp_path / "gray.png"
    gray = np.arange(0, 200, dtype=np.uint8).reshape(10, 20)
    write_png(path, gray)
    result = image_io.read_image(path)
    assert result["original_channels"] == 1
    assert result["image"].shape == (10, 20, 3)
    assert np.array_equal(result["image"][:, :, 0], gray)


def test_alpha_channel(tmp_path):
    opaque = np.zeros((8, 8, 4), dtype=np.uint8)
    opaque[:, :, 3] = 255
    write_png(tmp_path / "opaque.png", opaque)
    result = image_io.read_image(tmp_path / "opaque.png")
    assert result["original_channels"] == 4
    assert result["alpha_all_opaque"] is True
    assert result["image"].shape == (8, 8, 3)

    transparent = opaque.copy()
    transparent[0, 0, 3] = 0
    write_png(tmp_path / "transparent.png", transparent)
    assert image_io.read_image(tmp_path / "transparent.png")["alpha_all_opaque"] is False


def test_16bit_image(tmp_path):
    image16 = np.zeros((2, 3), dtype=np.uint16)
    image16[0] = [0, 257, 65535]
    image16[1] = [128, 32896, 65280]
    write_png(tmp_path / "deep.png", image16)
    result = image_io.read_image(tmp_path / "deep.png")
    assert result["original_bit_depth"] == 16
    assert result["image"].dtype == np.uint8
    # round(value / 257)
    assert list(result["image"][0, :, 0]) == [0, 1, 255]
    assert list(result["image"][1, :, 0]) == [0, 128, 254]


@pytest.mark.parametrize("orientation", [1, 2, 3, 4, 5, 6, 7, 8])
def test_exif_orientation_matches_pillow(tmp_path, orientation):
    # 不對稱的圖片：每個像素值都不同，方向錯了一定看得出來
    rgb = np.arange(4 * 6 * 3, dtype=np.uint8).reshape(4, 6, 3) * 2
    pil_image = Image.fromarray(rgb, mode="RGB")
    exif = Image.Exif()
    exif[image_io.EXIF_ORIENTATION_TAG] = orientation
    path = tmp_path / f"orientation_{orientation}.png"
    pil_image.save(path, exif=exif)

    result = image_io.read_image(path)
    assert result["exif_orientation"] == orientation

    with Image.open(path) as reopened:
        expected_rgb = np.array(ImageOps.exif_transpose(reopened).convert("RGB"))
    expected_bgr = cv2.cvtColor(expected_rgb, cv2.COLOR_RGB2BGR)
    assert np.array_equal(result["image"], expected_bgr)


def test_unreadable_file_raises(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not an image")
    with pytest.raises(image_io.ImageReadError):
        image_io.read_image(path)


def test_write_image_refuses_raw_images_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", tmp_path / "raw")
    with pytest.raises(ValueError):
        image_io.write_image(tmp_path / "raw" / "x.png", np.zeros((2, 2, 3), dtype=np.uint8))


def test_list_images_with_subfolders(tmp_path):
    write_png(tmp_path / "videoA" / "frame001.PNG", np.zeros((2, 2, 3), dtype=np.uint8))
    write_png(tmp_path / "b.png", np.zeros((2, 2, 3), dtype=np.uint8))
    (tmp_path / "notes.txt").write_text("not an image")
    images = image_io.list_images(tmp_path)
    assert [image_id for image_id, _ in images] == ["b.png", "videoA/frame001.PNG"]


def test_detect_file_format():
    assert image_io.detect_file_format(b"\x89PNG\r\n\x1a\n0000") == "PNG"
    assert image_io.detect_file_format(b"\xff\xd8\xff\xe0") == "JPEG"
    assert image_io.detect_file_format(b"RIFF1234WEBP") == "WEBP"
    assert image_io.detect_file_format(b"hello") == "UNKNOWN"
