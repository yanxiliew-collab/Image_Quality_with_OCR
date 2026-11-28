"""
統一讀圖模組（FINAL_DEV_PROMPT.md 第 4.1、4.2 節）。

用途：
    品質分析、OCR、之後的 Tkinter 框選工具，全部都用這裡的 read_image()
    取得「同一份」影像陣列，確保座標系統一致。

重點：
    1. 用 np.fromfile + cv2.imdecode 讀取，避免中文路徑讀不到。
    2. 統一處理 EXIF Orientation：所有座標都是「EXIF 校正後」的座標。
    3. 灰階、含 Alpha 通道、16-bit 的圖，一律轉成 8-bit BGR，
       並記錄原始通道數與位元深度。
    4. 原始圖片檔案永遠不修改（這個模組只讀不寫原始圖片）。
"""

import hashlib
import io

import cv2
import numpy as np
from PIL import Image

from config import settings

# EXIF 中 Orientation 欄位的編號（EXIF 標準規定的數字）
EXIF_ORIENTATION_TAG = 0x0112


class ImageReadError(Exception):
    """讀圖失敗時使用的錯誤類型（讓呼叫的人可以只攔截讀圖錯誤）。"""


def path_to_image_id(image_path, raw_images_dir=None):
    """
    把圖片路徑轉成 image_id：相對於 data/raw_images/ 的路徑，使用 / 分隔。

    輸入：
        image_path：圖片完整路徑（Path）
        raw_images_dir：原始圖片資料夾，預設為 settings.RAW_IMAGES_DIR
    輸出：
        image_id 字串，例如 "videoA/frame001.png"
    """
    if raw_images_dir is None:
        raw_images_dir = settings.RAW_IMAGES_DIR
    relative_path = image_path.relative_to(raw_images_dir)
    return relative_path.as_posix()


def image_id_to_path(image_id, raw_images_dir=None):
    """
    把 image_id 轉回圖片完整路徑。

    輸入：
        image_id：例如 "videoA/frame001.png"
        raw_images_dir：原始圖片資料夾，預設為 settings.RAW_IMAGES_DIR
    輸出：
        圖片完整路徑（Path）
    """
    if raw_images_dir is None:
        raw_images_dir = settings.RAW_IMAGES_DIR
    return raw_images_dir / image_id


def list_images(raw_images_dir=None):
    """
    列出資料夾（含子資料夾）裡所有支援格式的圖片，依 image_id 排序。

    輸入：
        raw_images_dir：原始圖片資料夾，預設為 settings.RAW_IMAGES_DIR
    輸出：
        清單，每個元素是 (image_id, 圖片路徑)
    """
    if raw_images_dir is None:
        raw_images_dir = settings.RAW_IMAGES_DIR

    images = []
    for path in raw_images_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in settings.SUPPORTED_IMAGE_EXTENSIONS:
            continue
        image_id = path_to_image_id(path, raw_images_dir)
        images.append((image_id, path))

    images.sort()
    return images


def compute_sha256_of_bytes(data_bytes):
    """
    計算一段位元組的 SHA256。

    輸入：
        data_bytes：bytes
    輸出：
        64 個字元的十六進位字串
    """
    return hashlib.sha256(data_bytes).hexdigest()


def compute_image_sha256(image_path):
    """
    計算圖片檔案的 SHA256（直接對檔案內容計算，不解碼圖片）。

    輸入：
        image_path：圖片路徑（Path）
    輸出：
        64 個字元的十六進位字串
    """
    data = np.fromfile(str(image_path), dtype=np.uint8)
    return compute_sha256_of_bytes(data.tobytes())


def detect_file_format(data_bytes):
    """
    依檔案開頭的位元組（檔案簽章）判斷實際格式，不相信副檔名。

    輸入：
        data_bytes：檔案內容（bytes）
    輸出：
        "PNG"、"JPEG"、"BMP"、"TIFF"、"WEBP" 或 "UNKNOWN"
    """
    header = data_bytes[:12]
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if header.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if header.startswith(b"BM"):
        return "BMP"
    if header.startswith(b"II*\x00") or header.startswith(b"MM\x00*"):
        return "TIFF"
    if header[0:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "WEBP"
    return "UNKNOWN"


def read_exif_orientation(data_bytes):
    """
    讀取 EXIF Orientation（1～8）。

    只用 Pillow「讀取 EXIF 欄位」，影像像素仍由 OpenCV 解碼，
    兩者讀的是同一份位元組，所以不會出現方向不一致的問題。

    輸入：
        data_bytes：檔案內容（bytes）
    輸出：
        1～8 的整數；沒有 EXIF 或讀不到時回傳 1（代表不需旋轉）
    """
    try:
        with Image.open(io.BytesIO(data_bytes)) as pil_image:
            exif = pil_image.getexif()
            orientation = exif.get(EXIF_ORIENTATION_TAG, 1)
    except Exception:
        return 1

    if orientation not in (1, 2, 3, 4, 5, 6, 7, 8):
        return 1
    return int(orientation)


def apply_exif_orientation(image, orientation):
    """
    依 EXIF Orientation 把影像轉正。對應方式與 Pillow 的 ImageOps.exif_transpose 相同。

    輸入：
        image：OpenCV 影像陣列
        orientation：1～8
    輸出：
        轉正後的影像陣列
    """
    if orientation == 2:
        # 左右鏡像
        return cv2.flip(image, 1)
    if orientation == 3:
        # 旋轉 180 度
        return cv2.rotate(image, cv2.ROTATE_180)
    if orientation == 4:
        # 上下鏡像
        return cv2.flip(image, 0)
    if orientation == 5:
        # 沿主對角線翻轉（x、y 互換）
        return cv2.transpose(image)
    if orientation == 6:
        # 順時針旋轉 90 度
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if orientation == 7:
        # 沿副對角線翻轉 = 先 x、y 互換，再旋轉 180 度
        return cv2.rotate(cv2.transpose(image), cv2.ROTATE_180)
    if orientation == 8:
        # 逆時針旋轉 90 度
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image


def convert_to_8bit_bgr(image):
    """
    把任何解碼後的影像轉成 8-bit、3 通道 BGR，並記錄原始資訊。

    處理方式：
        - 16-bit：每個值除以 257 後四捨五入（65535 / 257 = 255，剛好對應到 8-bit 最大值）
        - 灰階（1 通道）：複製成 3 個通道
        - 含 Alpha（4 通道）：直接去掉 Alpha，不和背景混色；
          另外記錄 Alpha 是否全部不透明，讓使用者知道去掉 Alpha 會不會改變外觀

    輸入：
        image：cv2.imdecode(..., IMREAD_UNCHANGED) 的結果
    輸出：
        (bgr_image, info)
        info = {"original_channels": int, "original_bit_depth": int,
                "alpha_all_opaque": True／False／None（沒有 Alpha 時為 None）}
    """
    # 原始位元深度
    if image.dtype == np.uint8:
        original_bit_depth = 8
        max_value = 255
    elif image.dtype == np.uint16:
        original_bit_depth = 16
        max_value = 65535
    else:
        raise ImageReadError(f"不支援的像素型別：{image.dtype}")

    # 原始通道數
    if image.ndim == 2:
        original_channels = 1
    else:
        original_channels = image.shape[2]

    # Alpha 是否全部不透明（只在 4 通道時檢查）
    alpha_all_opaque = None
    if original_channels == 4:
        alpha = image[:, :, 3]
        alpha_all_opaque = bool(alpha.min() == max_value)

    # 16-bit 轉 8-bit：value_8bit = round(value_16bit / 257)
    if original_bit_depth == 16:
        image = np.round(image.astype(np.float64) / 257.0).astype(np.uint8)

    # 通道轉換
    if original_channels == 1:
        if image.ndim == 3:
            image = image[:, :, 0]
        bgr_image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    elif original_channels == 3:
        bgr_image = image
    elif original_channels == 4:
        bgr_image = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    else:
        raise ImageReadError(f"不支援的通道數：{original_channels}")

    # 確保記憶體連續，避免後續 OpenCV 函式出錯
    bgr_image = np.ascontiguousarray(bgr_image)

    info = {
        "original_channels": original_channels,
        "original_bit_depth": original_bit_depth,
        "alpha_all_opaque": alpha_all_opaque,
    }
    return bgr_image, info


def read_image(image_path):
    """
    全專案唯一的讀圖函式。

    步驟：
        1. np.fromfile 讀出整個檔案的位元組（支援中文路徑）
        2. 由同一份位元組計算 SHA256、檔案大小、實際格式、EXIF Orientation
        3. cv2.imdecode(IMREAD_UNCHANGED) 解碼（這個模式下 OpenCV 不會自動旋轉）
        4. 依 EXIF Orientation 轉正
        5. 轉成 8-bit BGR

    輸入：
        image_path：圖片路徑（Path）
    輸出：
        dict：
            image：8-bit BGR 影像陣列（EXIF 校正後）
            sha256、file_size_bytes、file_format、exif_orientation、
            original_channels、original_bit_depth、alpha_all_opaque
    失敗時：
        丟出 ImageReadError
    """
    try:
        data = np.fromfile(str(image_path), dtype=np.uint8)
    except OSError as error:
        raise ImageReadError(f"無法讀取檔案：{error}")

    if data.size == 0:
        raise ImageReadError("檔案是空的")

    data_bytes = data.tobytes()
    decoded = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if decoded is None:
        raise ImageReadError("OpenCV 無法解碼這個檔案")

    orientation = read_exif_orientation(data_bytes)
    decoded = apply_exif_orientation(decoded, orientation)
    bgr_image, convert_info = convert_to_8bit_bgr(decoded)

    result = {
        "image": bgr_image,
        "sha256": compute_sha256_of_bytes(data_bytes),
        "file_size_bytes": int(data.size),
        "file_format": detect_file_format(data_bytes),
        "exif_orientation": orientation,
        "original_channels": convert_info["original_channels"],
        "original_bit_depth": convert_info["original_bit_depth"],
        "alpha_all_opaque": convert_info["alpha_all_opaque"],
    }
    return result


def write_image(image_path, image, extension=".png"):
    """
    寫出影像（只用於結果視覺化，絕不覆蓋原始圖片）。
    用 cv2.imencode + tofile，支援中文路徑。

    輸入：
        image_path：輸出路徑（Path）
        image：影像陣列
        extension：編碼格式，例如 ".png"
    輸出：
        無
    """
    resolved_path = image_path.resolve()
    raw_dir = settings.RAW_IMAGES_DIR.resolve()
    if raw_dir in resolved_path.parents:
        raise ValueError("不可以寫入 data/raw_images/（原始圖片永遠不修改）")

    success, encoded = cv2.imencode(extension, image)
    if not success:
        raise ValueError(f"無法編碼影像：{image_path}")
    image_path.parent.mkdir(parents=True, exist_ok=True)
    encoded.tofile(str(image_path))
