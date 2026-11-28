"""
影像品質指標（FINAL_DEV_PROMPT.md 第 5 節）。

用途：
    同一組函式同時用於「全圖」與「Sign ROI」。
    （依 PROGRESS.md 的決定，本專案的 ROI 等於整張裁切圖，所以 ROI 指標 = 全圖指標。）

重要規則：
    - 不能計算的值一律是 None（寫入 CSV 時變成 NA），並在 na_reasons 記錄原因。
    - 影像短邊 < 32 px 時，Local Contrast 與 FFT 指標填 NA（全圖與 ROI 都適用）。
    - 不編造任何「好／壞」門檻。
"""

import math
from importlib import metadata

import cv2
import numpy as np

from config import settings
import file_utils
import image_io


# ============================================================
# 1. 欄位順序
# ============================================================

# 基本資訊（只有全圖才有）
BASIC_INFO_COLUMNS = [
    "width",
    "height",
    "total_pixels",
    "aspect_ratio",
    "file_size_bytes",
    "original_channels",
    "original_bit_depth",
    "file_format",
    "exif_orientation",
    "alpha_all_opaque",
]

# 品質指標（全圖與 ROI 共用）
QUALITY_METRIC_COLUMNS = [
    "rgb_r_mean",
    "rgb_r_std",
    "rgb_g_mean",
    "rgb_g_std",
    "rgb_b_mean",
    "rgb_b_std",
    "hsv_h_circular_mean",
    "hue_valid_pixel_ratio",
    "hsv_s_mean",
    "hsv_s_std",
    "hsv_v_mean",
    "hsv_v_std",
    "lab_l_mean",
    "lab_l_std",
    "lab_a_mean",
    "lab_a_std",
    "lab_b_mean",
    "lab_b_std",
    "brightness",
    "gray_std",
    "gray_p5",
    "gray_p95",
    "dynamic_range",
    "local_contrast_mean",
    "local_contrast_median",
    "local_contrast_std",
    "local_contrast_block_count",
    "sharpness_laplacian_var",
    "tenengrad",
    "edge_density",
    "noise_estimate",
    "snr_db",
    "fft_high_frequency_ratio",
    "fft_spectral_centroid",
]

IMAGE_METRICS_CSV_COLUMNS = (
    ["run_id", "computed_in_run_id", "image_id", "sha256", "status", "error_message"]
    + BASIC_INFO_COLUMNS
    + QUALITY_METRIC_COLUMNS
    + ["na_reasons"]
)

IMAGE_METRICS_CSV = settings.RESULTS_CSV_DIR / "image_metrics.csv"
METRICS_DICTIONARY_CSV = settings.RESULTS_CSV_DIR / "metrics_dictionary.csv"
IMAGE_METRICS_CACHE_DIR = settings.CACHE_DIR / "image_metrics"


# ============================================================
# 2. 各類指標的計算
# ============================================================

def compute_color_metrics(bgr_image, na_reasons):
    """
    計算色彩指標：RGB、HSV（Hue 使用環狀平均）、Lab。

    輸入：
        bgr_image：8-bit BGR 影像
        na_reasons：dict，用來記錄無法計算的指標與原因（會被修改）
    輸出：
        dict：指標名稱 → 數值（無法計算時為 None）
    """
    metrics = {}

    # ---------- RGB ----------
    # OpenCV 的通道順序是 B、G、R，所以 R 是第 2 個通道、B 是第 0 個通道
    blue = bgr_image[:, :, 0].astype(np.float64)
    green = bgr_image[:, :, 1].astype(np.float64)
    red = bgr_image[:, :, 2].astype(np.float64)
    metrics["rgb_r_mean"] = float(np.mean(red))
    metrics["rgb_r_std"] = float(np.std(red))
    metrics["rgb_g_mean"] = float(np.mean(green))
    metrics["rgb_g_std"] = float(np.std(green))
    metrics["rgb_b_mean"] = float(np.mean(blue))
    metrics["rgb_b_std"] = float(np.std(blue))

    # ---------- HSV ----------
    # OpenCV 8-bit HSV：H 範圍 0～179，S、V 範圍 0～255
    hsv_image = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HSV)
    hue = hsv_image[:, :, 0].astype(np.float64)
    saturation = hsv_image[:, :, 1].astype(np.float64)
    value = hsv_image[:, :, 2].astype(np.float64)

    # 只對「夠鮮豔（S ≥ 40）且夠亮（V ≥ 40）」的像素計算 Hue
    valid_mask = (saturation >= settings.HUE_MIN_SATURATION) & (value >= settings.HUE_MIN_VALUE)
    valid_count = int(np.count_nonzero(valid_mask))
    total_count = hue.size

    # 有效像素比例 = 有效像素數 / 全部像素數
    metrics["hue_valid_pixel_ratio"] = valid_count / total_count

    if valid_count == 0:
        metrics["hsv_h_circular_mean"] = None
        na_reasons["hsv_h_circular_mean"] = "沒有 S ≥ 40 且 V ≥ 40 的有效像素"
    else:
        # 色相是一個圓（0 和 179 其實很接近），所以不能直接算平均，要用環狀平均：
        # θ = 2π × H / 180
        theta = 2.0 * math.pi * hue[valid_mask] / 180.0
        sum_sin = float(np.sum(np.sin(theta)))
        sum_cos = float(np.sum(np.cos(theta)))

        # 平均向量長度 = sqrt(Σsin² + Σcos²) / 像素數；接近 0 代表色相平均分布在整個圓上
        resultant_length = math.sqrt(sum_sin ** 2 + sum_cos ** 2) / valid_count
        if resultant_length < 1e-12:
            metrics["hsv_h_circular_mean"] = None
            na_reasons["hsv_h_circular_mean"] = "色相平均分布在整個色相環，平均方向無法定義"
        else:
            # Mean = atan2(Σsinθ, Σcosθ)，結果範圍 -π～π，先換成 0～2π
            mean_angle = math.atan2(sum_sin, sum_cos)
            if mean_angle < 0:
                mean_angle = mean_angle + 2.0 * math.pi
            # 再換回 OpenCV 的 0～179：H = 角度 × 180 / 2π
            mean_hue = mean_angle * 180.0 / (2.0 * math.pi)
            if mean_hue >= 180.0:
                mean_hue = mean_hue - 180.0
            metrics["hsv_h_circular_mean"] = mean_hue

    # S、V 使用一般平均與標準差（全部像素）
    metrics["hsv_s_mean"] = float(np.mean(saturation))
    metrics["hsv_s_std"] = float(np.std(saturation))
    metrics["hsv_v_mean"] = float(np.mean(value))
    metrics["hsv_v_std"] = float(np.std(value))

    # ---------- Lab ----------
    # OpenCV 8-bit Lab 把 L 放大到 0～255、a 和 b 加上 128，要換回標準單位：
    lab_image = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2Lab)
    lab_l = lab_image[:, :, 0].astype(np.float64)
    lab_a = lab_image[:, :, 1].astype(np.float64)
    lab_b = lab_image[:, :, 2].astype(np.float64)

    l_star = lab_l * 100.0 / 255.0   # L* = L_opencv × 100 / 255（範圍 0～100）
    a_star = lab_a - 128.0           # a* = a_opencv − 128
    b_star = lab_b - 128.0           # b* = b_opencv − 128

    metrics["lab_l_mean"] = float(np.mean(l_star))
    metrics["lab_l_std"] = float(np.std(l_star))
    metrics["lab_a_mean"] = float(np.mean(a_star))
    metrics["lab_a_std"] = float(np.std(a_star))
    metrics["lab_b_mean"] = float(np.mean(b_star))
    metrics["lab_b_std"] = float(np.std(b_star))

    return metrics


def compute_brightness_contrast(gray_image):
    """
    計算亮度與整體對比。

    輸入：
        gray_image：8-bit 灰階影像
    輸出：
        dict：brightness、gray_std、gray_p5、gray_p95、dynamic_range
    """
    gray = gray_image.astype(np.float64)
    metrics = {}

    # Brightness = 灰階平均（0～255）
    metrics["brightness"] = float(np.mean(gray))

    # Gray Std = 灰階標準差
    metrics["gray_std"] = float(np.std(gray))

    # P5、P95 = 第 5、第 95 百分位數（NumPy 預設的線性內插）
    metrics["gray_p5"] = float(np.percentile(gray, 5))
    metrics["gray_p95"] = float(np.percentile(gray, 95))

    # Dynamic Range = P95 − P5
    metrics["dynamic_range"] = metrics["gray_p95"] - metrics["gray_p5"]
    return metrics


def compute_local_contrast(gray_image):
    """
    計算局部對比：把灰階圖切成不重疊的 16×16 區塊，計算每塊的標準差，
    再輸出這些標準差的平均、中位數、標準差。

    邊界不完整的區塊也納入；但寬或高小於 4 px 的殘塊略過（太小的區塊標準差不穩定）。

    輸入：
        gray_image：8-bit 灰階影像
    輸出：
        dict：local_contrast_mean、local_contrast_median、local_contrast_std、
              local_contrast_block_count
    """
    gray = gray_image.astype(np.float64)
    height, width = gray.shape
    block_size = settings.LOCAL_CONTRAST_BLOCK_SIZE
    min_side = settings.LOCAL_CONTRAST_MIN_PARTIAL_BLOCK_SIDE

    block_stds = []
    for top in range(0, height, block_size):
        for left in range(0, width, block_size):
            block = gray[top:top + block_size, left:left + block_size]
            block_height = block.shape[0]
            block_width = block.shape[1]
            if block_height < min_side or block_width < min_side:
                continue
            block_stds.append(float(np.std(block)))

    metrics = {}
    metrics["local_contrast_block_count"] = len(block_stds)
    if len(block_stds) == 0:
        metrics["local_contrast_mean"] = None
        metrics["local_contrast_median"] = None
        metrics["local_contrast_std"] = None
        return metrics

    metrics["local_contrast_mean"] = float(np.mean(block_stds))
    metrics["local_contrast_median"] = float(np.median(block_stds))
    metrics["local_contrast_std"] = float(np.std(block_stds))
    return metrics


def compute_sharpness_metrics(gray_image):
    """
    計算清晰度與邊緣指標。

    輸入：
        gray_image：8-bit 灰階影像
    輸出：
        dict：sharpness_laplacian_var、tenengrad、edge_density
    """
    metrics = {}

    # Sharpness = Laplacian 結果的變異數（邊緣越銳利，Laplacian 的值變化越大）
    laplacian = cv2.Laplacian(gray_image, cv2.CV_64F, ksize=settings.LAPLACIAN_KSIZE)
    metrics["sharpness_laplacian_var"] = float(laplacian.var())

    # Tenengrad = mean(Gx² + Gy²)，Gx、Gy 是 Sobel 水平、垂直梯度
    gradient_x = cv2.Sobel(gray_image, cv2.CV_64F, 1, 0, ksize=settings.SOBEL_KSIZE)
    gradient_y = cv2.Sobel(gray_image, cv2.CV_64F, 0, 1, ksize=settings.SOBEL_KSIZE)
    metrics["tenengrad"] = float(np.mean(gradient_x ** 2 + gradient_y ** 2))

    # Edge Density = Canny 邊緣像素數 / 總像素數（直接對 uint8 灰階圖做，不先模糊）
    edges = cv2.Canny(gray_image, settings.CANNY_LOW_THRESHOLD, settings.CANNY_HIGH_THRESHOLD)
    edge_pixel_count = int(np.count_nonzero(edges))
    metrics["edge_density"] = edge_pixel_count / edges.size
    return metrics


def compute_noise_metrics(gray_image, na_reasons):
    """
    計算 Estimated High-frequency Noise Proxy（高頻雜訊代理值）與 SNR。

    注意：這不是感測器雜訊。文字邊緣也會進入高頻殘差，讓這個值變大。

    輸入：
        gray_image：8-bit 灰階影像
        na_reasons：dict，用來記錄無法計算的指標與原因（會被修改）
    輸出：
        dict：noise_estimate、snr_db
    """
    metrics = {}

    # 1. 灰階轉 float64
    gray = gray_image.astype(np.float64)

    # 2. 高斯模糊（sigma = 1）
    blurred = cv2.GaussianBlur(gray, (0, 0), sigmaX=settings.NOISE_GAUSSIAN_SIGMA)

    # 3. Residual = Gray − Blurred（留下高頻成分）
    residual = gray - blurred

    # 4. MAD = Median(|Residual − Median(Residual)|)
    residual_median = float(np.median(residual))
    mad = float(np.median(np.abs(residual - residual_median)))

    # 5. Noise Estimate = MAD / 0.6745
    noise_estimate = mad / settings.MAD_TO_STD_CONSTANT
    metrics["noise_estimate"] = noise_estimate

    # 6. SNR(dB) = 20 × log10(Gray Std / Noise Estimate)
    gray_std = float(np.std(gray))
    if noise_estimate <= 0:
        metrics["snr_db"] = None
        na_reasons["snr_db"] = "Noise Estimate = 0，分母不可為 0"
    elif gray_std <= 0:
        metrics["snr_db"] = None
        na_reasons["snr_db"] = "灰階標準差 = 0，log10(0) 無法計算"
    else:
        metrics["snr_db"] = 20.0 * math.log10(gray_std / noise_estimate)
    return metrics


def compute_fft_metrics(gray_image, na_reasons):
    """
    計算 FFT 頻譜統計：High Frequency Ratio 與 Spectral Centroid。

    注意：FFT 統計不是 MTF，也不是真實光學解析度。
    不同大小的影像頻率解析度不同，彼此比較要謹慎。

    輸入：
        gray_image：8-bit 灰階影像
        na_reasons：dict，用來記錄無法計算的指標與原因（會被修改）
    輸出：
        dict：fft_high_frequency_ratio、fft_spectral_centroid
    """
    metrics = {}

    # 1. 灰階轉 float64，減去平均值（去掉整體亮度）
    gray = gray_image.astype(np.float64)
    gray = gray - np.mean(gray)

    # 2. 乘上 2D Hann Window（減少影像邊界不連續造成的假高頻）
    height, width = gray.shape
    window = np.outer(np.hanning(height), np.hanning(width))
    windowed = gray * window

    # 3. FFT，Power = |F|²
    spectrum = np.fft.fft2(windowed)
    power = np.abs(spectrum) ** 2

    # 4. 每個頻率點的頻率（cycles/pixel）：r = sqrt(fx² + fy²)
    frequency_y = np.fft.fftfreq(height)
    frequency_x = np.fft.fftfreq(width)
    grid_x, grid_y = np.meshgrid(frequency_x, frequency_y)
    radius = np.sqrt(grid_x ** 2 + grid_y ** 2)

    # 5. 排除 DC（r = 0）後計算
    non_dc_mask = radius > 0
    total_power = float(np.sum(power[non_dc_mask]))
    if total_power <= 0:
        metrics["fft_high_frequency_ratio"] = None
        metrics["fft_spectral_centroid"] = None
        reason = "排除 DC 後的總能量為 0（影像沒有任何亮度變化）"
        na_reasons["fft_high_frequency_ratio"] = reason
        na_reasons["fft_spectral_centroid"] = reason
        return metrics

    # High Frequency Ratio = Σ Power(r ≥ 0.25) / Σ Power(r > 0)
    high_frequency_mask = radius >= settings.FFT_HIGH_FREQUENCY_CUTOFF
    high_frequency_power = float(np.sum(power[high_frequency_mask]))
    metrics["fft_high_frequency_ratio"] = high_frequency_power / total_power

    # Spectral Centroid = Σ(r × Power) / Σ Power（r > 0）
    weighted_sum = float(np.sum(radius[non_dc_mask] * power[non_dc_mask]))
    metrics["fft_spectral_centroid"] = weighted_sum / total_power
    return metrics


def compute_quality_metrics(bgr_image):
    """
    計算第 5.2～5.6 節的全部品質指標（全圖與 ROI 共用這個函式）。

    輸入：
        bgr_image：8-bit BGR 影像（ROI 時直接從原始陣列裁切，不縮放）
    輸出：
        (metrics, na_reasons)
        metrics：dict，指標名稱 → 數值（無法計算為 None）
        na_reasons：dict，指標名稱 → NA 的原因
    """
    metrics = {}
    na_reasons = {}

    gray_image = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    height, width = gray_image.shape
    short_side = min(height, width)

    metrics.update(compute_color_metrics(bgr_image, na_reasons))
    metrics.update(compute_brightness_contrast(gray_image))
    metrics.update(compute_sharpness_metrics(gray_image))
    metrics.update(compute_noise_metrics(gray_image, na_reasons))

    # 短邊 < 32 px：Local Contrast 與 FFT 填 NA（全圖與 ROI 都適用）
    min_side = settings.MIN_SIDE_FOR_LOCAL_AND_FFT
    if short_side < min_side:
        reason = f"影像短邊 {short_side} px < {min_side} px"
        for name in ["local_contrast_mean", "local_contrast_median",
                     "local_contrast_std", "local_contrast_block_count",
                     "fft_high_frequency_ratio", "fft_spectral_centroid"]:
            metrics[name] = None
            na_reasons[name] = reason
    else:
        metrics.update(compute_local_contrast(gray_image))
        metrics.update(compute_fft_metrics(gray_image, na_reasons))

    return metrics, na_reasons


def compute_basic_info(read_result):
    """
    計算全圖的基本資訊（第 5.1 節，ROI 不計算）。

    輸入：
        read_result：image_io.read_image() 的回傳值
    輸出：
        dict：width、height、total_pixels、aspect_ratio、file_size_bytes、
              original_channels、original_bit_depth、file_format、
              exif_orientation、alpha_all_opaque
    """
    image = read_result["image"]
    height = int(image.shape[0])
    width = int(image.shape[1])

    info = {
        "width": width,
        "height": height,
        "total_pixels": width * height,      # Total Pixels = 寬 × 高
        "aspect_ratio": width / height,      # Aspect Ratio = 寬 / 高
        "file_size_bytes": read_result["file_size_bytes"],
        "original_channels": read_result["original_channels"],
        "original_bit_depth": read_result["original_bit_depth"],
        "file_format": read_result["file_format"],
        "exif_orientation": read_result["exif_orientation"],
        "alpha_all_opaque": read_result["alpha_all_opaque"],
    }
    return info


def format_na_reasons(na_reasons):
    """
    把 NA 原因整理成一段文字，寫進 CSV 的 na_reasons 欄位。
    相同原因的指標合併成一組，例如「local_contrast_mean, fft_spectral_centroid：影像短邊 17 px < 32 px」。

    輸入：
        na_reasons：dict，指標名稱 → 原因
    輸出：
        字串；沒有任何 NA 時回傳空字串
    """
    metrics_by_reason = {}
    for metric_name in na_reasons:
        reason = na_reasons[metric_name]
        if reason not in metrics_by_reason:
            metrics_by_reason[reason] = []
        metrics_by_reason[reason].append(metric_name)

    parts = []
    for reason in metrics_by_reason:
        names = ", ".join(metrics_by_reason[reason])
        parts.append(f"{names}：{reason}")
    return " | ".join(parts)


# ============================================================
# 3. 快取
# ============================================================

def get_metric_parameters():
    """
    收集會影響影像指標結果的所有參數與套件版本（用於快取鍵）。

    輸入：無
    輸出：dict
    """
    return {
        "hue_min_saturation": settings.HUE_MIN_SATURATION,
        "hue_min_value": settings.HUE_MIN_VALUE,
        "local_contrast_block_size": settings.LOCAL_CONTRAST_BLOCK_SIZE,
        "local_contrast_min_partial_block_side": settings.LOCAL_CONTRAST_MIN_PARTIAL_BLOCK_SIDE,
        "min_side_for_local_and_fft": settings.MIN_SIDE_FOR_LOCAL_AND_FFT,
        "laplacian_ksize": settings.LAPLACIAN_KSIZE,
        "sobel_ksize": settings.SOBEL_KSIZE,
        "canny_low": settings.CANNY_LOW_THRESHOLD,
        "canny_high": settings.CANNY_HIGH_THRESHOLD,
        "noise_gaussian_sigma": settings.NOISE_GAUSSIAN_SIGMA,
        "mad_to_std_constant": settings.MAD_TO_STD_CONSTANT,
        "fft_high_frequency_cutoff": settings.FFT_HIGH_FREQUENCY_CUTOFF,
        "metric_code_version": settings.IMAGE_METRICS_CODE_VERSION,
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
        "pillow_version": metadata.version("pillow"),
    }


def make_cache_key(image_sha256):
    """
    快取鍵 = 圖片 SHA256 + 參數與套件版本的雜湊。

    輸入：
        image_sha256：圖片的 SHA256
    輸出：
        字串
    """
    parameter_hash = file_utils.hash_dict(get_metric_parameters())
    return f"{image_sha256}_{parameter_hash}"


# ============================================================
# 4. 指標說明（metrics_dictionary.csv 與報告共用）
# ============================================================

METRIC_DICTIONARY_COLUMNS = [
    "metric_name",
    "chinese_name",
    "unit",
    "meaning",
    "formula",
    "calculation_method",
    "plain_explanation",
    "high_value_means",
    "low_value_means",
    "limitation",
]


def build_metric_dictionary():
    """
    建立每個指標的說明（中文名稱、單位、公式、人話解釋、限制）。
    不寫任何「好／壞」門檻。

    輸入：無
    輸出：list，每個元素是一個指標的說明 dict
    """
    definitions = []

    # ---------- 基本資訊 ----------
    definitions.append({
        "metric_name": "width", "chinese_name": "寬度", "unit": "px",
        "meaning": "EXIF 校正後影像的寬度",
        "formula": "影像陣列的欄數",
        "calculation_method": "image_io.read_image() 讀出的陣列 shape[1]",
        "plain_explanation": "圖片橫向有幾個像素",
        "high_value_means": "橫向像素多", "low_value_means": "橫向像素少",
        "limitation": "像素多不等於文字清楚；本資料是裁切圖，寬度主要反映路牌在畫面中的大小",
    })
    definitions.append({
        "metric_name": "height", "chinese_name": "高度", "unit": "px",
        "meaning": "EXIF 校正後影像的高度",
        "formula": "影像陣列的列數",
        "calculation_method": "image_io.read_image() 讀出的陣列 shape[0]",
        "plain_explanation": "圖片縱向有幾個像素",
        "high_value_means": "縱向像素多", "low_value_means": "縱向像素少",
        "limitation": "同上",
    })
    definitions.append({
        "metric_name": "total_pixels", "chinese_name": "總像素數（Resolution）", "unit": "px",
        "meaning": "影像的總像素數；第 10 節探索家族中的 Resolution 即此值",
        "formula": "Width × Height",
        "calculation_method": "寬乘以高",
        "plain_explanation": "圖片一共有多少個像素點",
        "high_value_means": "畫面資訊量的上限較高", "low_value_means": "畫面資訊量的上限較低",
        "limitation": "不代表文字大小或清晰度",
    })
    definitions.append({
        "metric_name": "aspect_ratio", "chinese_name": "長寬比", "unit": "無單位",
        "meaning": "寬度除以高度",
        "formula": "Width / Height",
        "calculation_method": "寬除以高",
        "plain_explanation": "大於 1 是橫長的圖，小於 1 是直長的圖",
        "high_value_means": "圖片越橫長", "low_value_means": "圖片越直長",
        "limitation": "只描述形狀",
    })
    definitions.append({
        "metric_name": "file_size_bytes", "chinese_name": "檔案大小", "unit": "bytes",
        "meaning": "原始圖片檔案的位元組數",
        "formula": "檔案長度",
        "calculation_method": "np.fromfile 讀出的位元組數",
        "plain_explanation": "檔案佔用多少儲存空間",
        "high_value_means": "檔案較大", "low_value_means": "檔案較小",
        "limitation": "受壓縮格式影響很大，不能直接代表畫質",
    })
    definitions.append({
        "metric_name": "original_channels", "chinese_name": "原始通道數", "unit": "個",
        "meaning": "OpenCV 以 IMREAD_UNCHANGED 解碼後的通道數",
        "formula": "1 = 灰階、3 = 彩色、4 = 彩色含 Alpha",
        "calculation_method": "解碼後陣列的維度",
        "plain_explanation": "原檔是灰階、彩色，還是有透明度的彩色圖",
        "high_value_means": "不適用（分類值）", "low_value_means": "不適用（分類值）",
        "limitation": "分析時一律轉成 3 通道 BGR；Alpha 直接去掉，不和背景混色",
    })
    definitions.append({
        "metric_name": "original_bit_depth", "chinese_name": "原始位元深度", "unit": "bit",
        "meaning": "每個通道每個像素使用的位元數",
        "formula": "uint8 = 8、uint16 = 16",
        "calculation_method": "解碼後陣列的資料型別",
        "plain_explanation": "原檔每個顏色可以分成幾階（8 bit = 256 階）",
        "high_value_means": "原檔色階較細", "low_value_means": "原檔色階較粗",
        "limitation": "16-bit 會轉成 8-bit（除以 257 後四捨五入）再分析",
    })
    definitions.append({
        "metric_name": "file_format", "chinese_name": "檔案格式", "unit": "無",
        "meaning": "依檔案簽章（開頭位元組）判斷的實際格式",
        "formula": "比對 PNG／JPEG／BMP／TIFF／WEBP 的檔案簽章",
        "calculation_method": "image_io.detect_file_format()",
        "plain_explanation": "檔案實際是什麼格式（不看副檔名）",
        "high_value_means": "不適用（分類值）", "low_value_means": "不適用（分類值）",
        "limitation": "無",
    })
    definitions.append({
        "metric_name": "exif_orientation", "chinese_name": "EXIF 方向", "unit": "無",
        "meaning": "EXIF Orientation 欄位（1～8），沒有時視為 1",
        "formula": "讀取 EXIF 0x0112 欄位",
        "calculation_method": "Pillow 讀 EXIF 欄位，影像本身由 OpenCV 依此值轉正",
        "plain_explanation": "相機記錄的拍攝方向；1 代表不需要旋轉",
        "high_value_means": "不適用（分類值）", "low_value_means": "不適用（分類值）",
        "limitation": "所有座標都是轉正後的座標",
    })
    definitions.append({
        "metric_name": "alpha_all_opaque", "chinese_name": "Alpha 是否全部不透明", "unit": "yes／no／NA",
        "meaning": "4 通道圖片的 Alpha 是否全部是最大值（完全不透明）；沒有 Alpha 時為 NA",
        "formula": "min(Alpha) == 最大值",
        "calculation_method": "解碼後、去掉 Alpha 之前檢查",
        "plain_explanation": "yes 代表去掉透明度不會改變圖片外觀",
        "high_value_means": "不適用（分類值）", "low_value_means": "不適用（分類值）",
        "limitation": "no 時，去掉 Alpha 後被隱藏的像素會露出來，數值可能和肉眼看到的不同",
    })

    # ---------- RGB（三個通道的說明結構相同，用迴圈產生） ----------
    channels = [("r", "紅", 2), ("g", "綠", 1), ("b", "藍", 0)]
    for letter, chinese, bgr_index in channels:
        definitions.append({
            "metric_name": f"rgb_{letter}_mean", "chinese_name": f"{chinese}色通道平均",
            "unit": "0～255",
            "meaning": f"{chinese}色通道所有像素的平均值",
            "formula": f"mean({letter.upper()})",
            "calculation_method": f"OpenCV 讀進來是 BGR，{letter.upper()} 取第 {bgr_index} 個通道後計算",
            "plain_explanation": f"整張圖偏不偏{chinese}",
            "high_value_means": f"{chinese}色成分多", "low_value_means": f"{chinese}色成分少",
            "limitation": "受背景和路牌底色影響，不直接代表文字",
        })
        definitions.append({
            "metric_name": f"rgb_{letter}_std", "chinese_name": f"{chinese}色通道標準差",
            "unit": "0～255",
            "meaning": f"{chinese}色通道像素值的分散程度",
            "formula": f"std({letter.upper()})（母體標準差）",
            "calculation_method": "np.std",
            "plain_explanation": f"{chinese}色在圖中是一致還是深淺差很多",
            "high_value_means": f"{chinese}色深淺變化大", "low_value_means": f"{chinese}色很均勻",
            "limitation": "雜訊和文字筆畫都會讓它變大",
        })

    # ---------- HSV ----------
    definitions.append({
        "metric_name": "hsv_h_circular_mean", "chinese_name": "色相環狀平均", "unit": "0～179（OpenCV）",
        "meaning": "有效像素（S ≥ 40 且 V ≥ 40）的色相平均方向",
        "formula": "θ = 2π × H / 180；Mean = atan2(Σsinθ, Σcosθ)，換回 0～179",
        "calculation_method": "只用有效像素；沒有有效像素、或色相平均分布在整個圓上時填 NA",
        "plain_explanation": "圖中鮮豔部分的主要顏色（約 0 紅、30 黃、60 綠、120 藍）",
        "high_value_means": "色相是一個圓，數值大小沒有高低之分", "low_value_means": "同左",
        "limitation": "S、V ≥ 40 是本專案的操作性設定，不是標準；色相不可用一般平均",
    })
    definitions.append({
        "metric_name": "hue_valid_pixel_ratio", "chinese_name": "色相有效像素比例", "unit": "0～1",
        "meaning": "S ≥ 40 且 V ≥ 40 的像素佔全部像素的比例",
        "formula": "有效像素數 / 總像素數",
        "calculation_method": "OpenCV HSV（S、V 範圍 0～255）",
        "plain_explanation": "圖中有多少比例是夠鮮豔、夠亮、能判斷顏色的像素",
        "high_value_means": "色相平均的代表性較高", "low_value_means": "大多是灰白黑或很暗，色相平均參考價值低",
        "limitation": "門檻是本專案的操作性設定",
    })
    hsv_items = [("s", "飽和度", "顏色鮮豔程度"), ("v", "明度", "最亮通道的值")]
    for letter, chinese, meaning in hsv_items:
        definitions.append({
            "metric_name": f"hsv_{letter}_mean", "chinese_name": f"{chinese}平均", "unit": "0～255",
            "meaning": f"全部像素{meaning}的平均",
            "formula": f"mean({letter.upper()})",
            "calculation_method": "cv2.cvtColor(BGR2HSV) 後計算",
            "plain_explanation": f"整張圖的{chinese}高不高",
            "high_value_means": f"{chinese}高", "low_value_means": f"{chinese}低",
            "limitation": "全圖平均，包含背景",
        })
        definitions.append({
            "metric_name": f"hsv_{letter}_std", "chinese_name": f"{chinese}標準差", "unit": "0～255",
            "meaning": f"全部像素{meaning}的分散程度",
            "formula": f"std({letter.upper()})",
            "calculation_method": "cv2.cvtColor(BGR2HSV) 後計算",
            "plain_explanation": f"圖中{chinese}的差異大不大",
            "high_value_means": f"{chinese}差異大", "low_value_means": f"{chinese}均勻",
            "limitation": "全圖統計，包含背景",
        })

    # ---------- Lab ----------
    lab_items = [
        ("l", "L*", "感知亮度（0 黑～100 白）", "L* = L_opencv × 100 / 255"),
        ("a", "a*", "綠（負）到紅（正）的色彩軸", "a* = a_opencv − 128"),
        ("b", "b*", "藍（負）到黃（正）的色彩軸", "b* = b_opencv − 128"),
    ]
    for letter, name, meaning, conversion in lab_items:
        definitions.append({
            "metric_name": f"lab_{letter}_mean", "chinese_name": f"Lab {name} 平均",
            "unit": "L*：0～100；a*、b*：約 −128～127",
            "meaning": f"{meaning}的平均",
            "formula": conversion,
            "calculation_method": "OpenCV 8-bit Lab 會把 L 放大到 0～255、a 和 b 加 128 才能存成 uint8，所以要換算回標準單位",
            "plain_explanation": f"整張圖在「{meaning}」上的平均位置",
            "high_value_means": "L* 高 = 較亮；a* 高 = 偏紅；b* 高 = 偏黃",
            "low_value_means": "L* 低 = 較暗；a* 低 = 偏綠；b* 低 = 偏藍",
            "limitation": "OpenCV 假設輸入是 sRGB 且 D65 白點；相機實際色彩空間未校正",
        })
        definitions.append({
            "metric_name": f"lab_{letter}_std", "chinese_name": f"Lab {name} 標準差",
            "unit": "同平均",
            "meaning": f"{meaning}的分散程度",
            "formula": f"std({name})，先換算再計算",
            "calculation_method": "換算回標準單位後 np.std",
            "plain_explanation": f"圖中「{meaning}」的差異大不大",
            "high_value_means": "差異大", "low_value_means": "均勻",
            "limitation": "同平均",
        })

    # ---------- 亮度與對比 ----------
    definitions.append({
        "metric_name": "brightness", "chinese_name": "亮度", "unit": "0～255",
        "meaning": "灰階平均值",
        "formula": "mean(Gray)",
        "calculation_method": "cv2.cvtColor(BGR2GRAY) 後平均",
        "plain_explanation": "整張圖平均來說有多亮",
        "high_value_means": "畫面較亮", "low_value_means": "畫面較暗",
        "limitation": "平均亮度合適不代表文字和底色有對比",
    })
    definitions.append({
        "metric_name": "gray_std", "chinese_name": "灰階標準差（整體對比）", "unit": "0～255",
        "meaning": "灰階值的分散程度",
        "formula": "std(Gray)",
        "calculation_method": "np.std（母體標準差）",
        "plain_explanation": "整張圖亮暗差異大不大",
        "high_value_means": "亮暗差異大", "low_value_means": "整張圖灰濛濛、差異小",
        "limitation": "背景的亮暗也會影響",
    })
    definitions.append({
        "metric_name": "gray_p5", "chinese_name": "灰階第 5 百分位數", "unit": "0～255",
        "meaning": "有 5% 的像素比這個值暗",
        "formula": "percentile(Gray, 5)",
        "calculation_method": "np.percentile（線性內插）",
        "plain_explanation": "圖中「偏暗部分」的亮度",
        "high_value_means": "連暗部都不太暗", "low_value_means": "有夠暗的部分",
        "limitation": "用百分位數避免少數極端像素影響",
    })
    definitions.append({
        "metric_name": "gray_p95", "chinese_name": "灰階第 95 百分位數", "unit": "0～255",
        "meaning": "有 95% 的像素比這個值暗",
        "formula": "percentile(Gray, 95)",
        "calculation_method": "np.percentile（線性內插）",
        "plain_explanation": "圖中「偏亮部分」的亮度",
        "high_value_means": "有夠亮的部分", "low_value_means": "連亮部都不太亮",
        "limitation": "同上",
    })
    definitions.append({
        "metric_name": "dynamic_range", "chinese_name": "動態範圍", "unit": "0～255",
        "meaning": "亮部與暗部的差距",
        "formula": "P95 − P5",
        "calculation_method": "gray_p95 − gray_p5",
        "plain_explanation": "最亮和最暗（排除極端值）差多少",
        "high_value_means": "亮暗層次多", "low_value_means": "亮暗層次少、畫面偏平",
        "limitation": "整張圖的範圍，不保證文字附近也有對比",
    })
    definitions.append({
        "metric_name": "local_contrast_mean", "chinese_name": "局部對比平均", "unit": "0～255",
        "meaning": "16×16 區塊灰階標準差的平均",
        "formula": "mean(各區塊 std(Gray))",
        "calculation_method": "不重疊 16×16 區塊；邊界不完整區塊納入，寬或高 < 4 px 的殘塊略過；影像短邊 < 32 px 時填 NA",
        "plain_explanation": "在小範圍內，亮暗變化平均有多大（文字筆畫和底色的差異會讓它變大）",
        "high_value_means": "局部細節或對比多", "low_value_means": "局部平滑、對比少",
        "limitation": "雜訊也會提高局部標準差；區塊大小固定，不隨文字大小調整",
    })
    definitions.append({
        "metric_name": "local_contrast_median", "chinese_name": "局部對比中位數", "unit": "0～255",
        "meaning": "16×16 區塊灰階標準差的中位數",
        "formula": "median(各區塊 std(Gray))",
        "calculation_method": "同局部對比平均",
        "plain_explanation": "一般區塊的局部對比，不受少數特別高的區塊影響",
        "high_value_means": "多數區塊都有對比", "low_value_means": "多數區塊很平滑",
        "limitation": "同局部對比平均",
    })
    definitions.append({
        "metric_name": "local_contrast_std", "chinese_name": "局部對比標準差", "unit": "0～255",
        "meaning": "各區塊標準差之間的分散程度",
        "formula": "std(各區塊 std(Gray))",
        "calculation_method": "同局部對比平均",
        "plain_explanation": "有些區塊對比很高、有些很低，差異大不大",
        "high_value_means": "對比集中在部分區域", "low_value_means": "各區塊對比差不多",
        "limitation": "同局部對比平均",
    })
    definitions.append({
        "metric_name": "local_contrast_block_count", "chinese_name": "局部對比區塊數", "unit": "個",
        "meaning": "實際納入計算的區塊數",
        "formula": "計數",
        "calculation_method": "略過寬或高 < 4 px 的殘塊後的數量",
        "plain_explanation": "局部對比是由幾個區塊算出來的",
        "high_value_means": "統計樣本多", "low_value_means": "統計樣本少，數值較不穩定",
        "limitation": "無",
    })

    # ---------- 清晰度與邊緣 ----------
    definitions.append({
        "metric_name": "sharpness_laplacian_var", "chinese_name": "清晰度（Laplacian 變異數）", "unit": "灰階值²",
        "meaning": "Laplacian（二階導數）結果的變異數",
        "formula": "var(Laplacian(Gray, CV_64F, ksize=3))",
        "calculation_method": "cv2.Laplacian 後 .var()",
        "plain_explanation": "邊緣越銳利、細節越多，這個值越大；模糊的圖這個值小",
        "high_value_means": "邊緣銳利或細節多（也可能是雜訊多）", "low_value_means": "較模糊或畫面平滑",
        "limitation": ("對雜訊非常敏感；內容（文字多寡、背景複雜度）不同的圖不能直接比；不是光學解析度；"
                       "OpenCV ksize=3 的核是 [[2,0,2],[0,-8,0],[2,0,2]]，對 1 px 交錯的棋盤格紋理反應為 0"),
    })
    definitions.append({
        "metric_name": "tenengrad", "chinese_name": "Tenengrad 梯度能量", "unit": "灰階值²",
        "meaning": "Sobel 梯度平方和的平均",
        "formula": "mean(Gx² + Gy²)，Sobel CV_64F、ksize=3",
        "calculation_method": "cv2.Sobel 水平與垂直方向",
        "plain_explanation": "亮暗變化有多陡；邊緣越清楚越大",
        "high_value_means": "邊緣陡峭、對比強", "low_value_means": "邊緣平緩或畫面平滑",
        "limitation": "同時受對比和清晰度影響，無法區分兩者",
    })
    definitions.append({
        "metric_name": "edge_density", "chinese_name": "邊緣密度", "unit": "0～1",
        "meaning": "Canny 偵測到的邊緣像素比例",
        "formula": "邊緣像素數 / 總像素數；Canny(100, 200)",
        "calculation_method": "直接對 uint8 灰階圖做 Canny，不先模糊",
        "plain_explanation": "畫面中有多少比例是「邊」",
        "high_value_means": "邊緣多（文字、紋理或雜訊）", "low_value_means": "邊緣少、畫面平滑或模糊",
        "limitation": "門檻固定，對比低的邊緣可能偵測不到；雜訊會產生假邊緣",
    })

    # ---------- 雜訊 ----------
    definitions.append({
        "metric_name": "noise_estimate", "chinese_name": "高頻雜訊代理值（Estimated High-frequency Noise Proxy）",
        "unit": "灰階值",
        "meaning": "高斯模糊殘差的穩健標準差估計",
        "formula": "Residual = Gray − GaussianBlur(Gray, σ=1)；MAD = median(|Residual − median(Residual)|)；Noise = MAD / 0.6745",
        "calculation_method": "灰階轉 float64 後計算",
        "plain_explanation": "細小、快速的亮暗跳動有多大",
        "high_value_means": "高頻成分多（可能是雜訊，也可能是細小文字邊緣）",
        "low_value_means": "高頻成分少（平滑，或大面積純色）",
        "limitation": "不是感測器雜訊；文字邊緣也會進入高頻殘差；大面積純色區會讓 MAD 變成 0",
    })
    definitions.append({
        "metric_name": "snr_db", "chinese_name": "訊雜比", "unit": "dB",
        "meaning": "整體對比與高頻雜訊代理值的比值",
        "formula": "20 × log10(Gray Std / Noise Estimate)",
        "calculation_method": "Noise Estimate ≤ 0 或 Gray Std = 0 時填 NA",
        "plain_explanation": "畫面的亮暗差異相對於細小跳動有多大",
        "high_value_means": "整體對比相對高頻成分較大", "low_value_means": "高頻成分相對較多",
        "limitation": "分母是代理值，不是真正雜訊，所以不是嚴格定義的 SNR",
    })

    # ---------- FFT ----------
    definitions.append({
        "metric_name": "fft_high_frequency_ratio", "chinese_name": "高頻能量比例", "unit": "0～1",
        "meaning": "頻率 r ≥ 0.25 cycles/pixel 的能量佔全部（排除 DC）能量的比例",
        "formula": "Σ Power(r ≥ 0.25) / Σ Power(r > 0)；Power = |FFT(Hann × (Gray − mean))|²",
        "calculation_method": "np.fft.fft2、np.fft.fftfreq；影像短邊 < 32 px 時填 NA",
        "plain_explanation": "畫面中細小變化佔全部變化的比例",
        "high_value_means": "細節或雜訊佔比高", "low_value_means": "以大範圍、平緩的變化為主（可能較模糊）",
        "limitation": "不是 MTF，也不是光學解析度；不同大小影像的頻率解析度不同，比較要謹慎",
    })
    definitions.append({
        "metric_name": "fft_spectral_centroid", "chinese_name": "頻譜重心", "unit": "cycles/pixel",
        "meaning": "以能量加權的平均頻率（排除 DC）",
        "formula": "Σ(r × Power) / Σ Power（r > 0）",
        "calculation_method": "同高頻能量比例",
        "plain_explanation": "畫面的變化「平均」偏細還是偏粗",
        "high_value_means": "能量偏向高頻（細節或雜訊多）", "low_value_means": "能量偏向低頻（平滑或模糊）",
        "limitation": "同高頻能量比例",
    })

    return definitions


def get_metric_definition_map():
    """
    把指標說明整理成 dict（指標名稱 → 說明），方便報告查詢。

    輸入：無
    輸出：dict
    """
    definition_map = {}
    for definition in build_metric_dictionary():
        definition_map[definition["metric_name"]] = definition
    return definition_map


def write_metric_dictionary():
    """
    把指標說明寫到 results/csv/metrics_dictionary.csv。

    輸入：無
    輸出：無
    """
    file_utils.write_csv_rows(METRICS_DICTIONARY_CSV, METRIC_DICTIONARY_COLUMNS, build_metric_dictionary())


# ============================================================
# 5. 階段入口：image_analysis
# ============================================================

def analyze_one_image(image_path, run_id):
    """
    分析一張圖片：讀圖 → 基本資訊 → 品質指標（有快取時直接讀快取）。

    輸入：
        image_path：圖片路徑（Path）
        run_id：這次執行的 Run ID
    輸出：
        dict：一列 image_metrics.csv 的資料（不含 run_id、image_id）
    """
    image_sha256 = image_io.compute_image_sha256(image_path)
    cache_key = make_cache_key(image_sha256)
    cache_path = IMAGE_METRICS_CACHE_DIR / f"{image_sha256}.json"

    cached = file_utils.read_json(cache_path)
    if cached is not None and cached.get("cache_key") == cache_key:
        return cached["row"]

    read_result = image_io.read_image(image_path)
    basic_info = compute_basic_info(read_result)
    metrics, na_reasons = compute_quality_metrics(read_result["image"])

    row = {}
    row["computed_in_run_id"] = run_id
    row["sha256"] = read_result["sha256"]
    row["status"] = "success"
    row["error_message"] = ""
    row.update(basic_info)
    row.update(metrics)
    row["na_reasons"] = format_na_reasons(na_reasons)

    file_utils.write_json(cache_path, {"cache_key": cache_key, "row": row})
    return row


def run_image_analysis(run_id):
    """
    階段 image_analysis：對 data/raw_images/ 的全部圖片計算全圖指標，
    輸出 results/csv/image_metrics.csv 與 results/csv/metrics_dictionary.csv。

    單張圖片失敗不中斷，錯誤寫入 error_log.csv。

    輸入：
        run_id：這次執行的 Run ID
    輸出：
        dict：{"success": 成功數, "failed": 失敗數}
    """
    images = image_io.list_images()
    total = len(images)
    print(f"[image_analysis] 共 {total} 張圖片")

    rows = []
    success_count = 0
    failed_count = 0

    for index, (image_id, image_path) in enumerate(images, start=1):
        try:
            row = analyze_one_image(image_path, run_id)
            success_count = success_count + 1
            print(f"[image_analysis] {index}/{total} {image_id} 完成")
        except Exception as error:
            failed_count = failed_count + 1
            file_utils.log_error(run_id, image_id, "image_analysis", error)
            print(f"[image_analysis] {index}/{total} {image_id} 失敗：{error}")
            row = {"computed_in_run_id": run_id, "sha256": None,
                   "status": "failed", "error_message": str(error),
                   "na_reasons": "讀圖或計算失敗，全部指標為 NA"}

        row["run_id"] = run_id
        row["image_id"] = image_id
        rows.append(row)

    file_utils.write_csv_rows(IMAGE_METRICS_CSV, IMAGE_METRICS_CSV_COLUMNS, rows)
    write_metric_dictionary()

    print(f"[image_analysis] 成功 {success_count}，失敗 {failed_count}")
    print(f"[image_analysis] 輸出：{IMAGE_METRICS_CSV}")
    return {"success": success_count, "failed": failed_count}
