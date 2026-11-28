"""
專案設定檔（初版）。

用途：
    把本專案所有「路徑」與「參數」集中在這一個檔案，
    其他程式一律從這裡讀取，不在各模組裡另外寫死數值。

說明：
    - 這是 Phase 1 停止點 A 的初版。
    - OCR 的固定參數（第 6.2 節）要在停止點 B 從「已安裝版本」讀出預設值後
      才填入具體數值，目前先寫 None，表示「尚未決定」，不可當成真正的設定使用。
    - 本檔中的門檻（例如 Hue 的 S、V 門檻）是本專案的操作性設定，
      不是任何國際標準。
"""

from pathlib import Path


# ============================================================
# 1. 路徑設定
# ============================================================

# 專案根目錄：本檔案在 config/ 底下，所以往上一層就是專案根目錄
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 原始圖片來源（只在第一次匯入時使用，之後不再讀取）
RAW_IMAGE_SOURCE_DIR = Path(r"C:\roadocr\test_images")

# ---------- data/ ----------
DATA_DIR = PROJECT_ROOT / "data"

# 原始圖片（唯一正式來源）
RAW_IMAGES_DIR = DATA_DIR / "raw_images"

# 人工資料（程式不可任意覆蓋）
ANNOTATIONS_DIR = DATA_DIR / "annotations"
ANNOTATIONS_BACKUP_DIR = ANNOTATIONS_DIR / "backup"
IMAGE_MANIFEST_CSV = ANNOTATIONS_DIR / "image_manifest.csv"
IMAGE_REVIEW_CSV = ANNOTATIONS_DIR / "image_review.csv"
SIGN_ROI_CSV = ANNOTATIONS_DIR / "sign_roi.csv"
CHARACTER_BOXES_CSV = ANNOTATIONS_DIR / "character_boxes.csv"
PILOT_IMAGES_CSV = ANNOTATIONS_DIR / "pilot_images.csv"

# 各 CSV 的空白範例
TEMPLATES_DIR = DATA_DIR / "templates"

# ---------- results/（全部由程式自動產生，刪除後可重跑） ----------
RESULTS_DIR = PROJECT_ROOT / "results"
RESULTS_CSV_DIR = RESULTS_DIR / "csv"
REPORTS_DIR = RESULTS_DIR / "reports"
PER_IMAGE_REPORTS_DIR = REPORTS_DIR / "per_image"
CHARTS_DIR = RESULTS_DIR / "charts"
OCR_JSON_DIR = RESULTS_DIR / "ocr_json"            # 不進 Git
VISUALIZATIONS_DIR = RESULTS_DIR / "visualizations"  # 不進 Git
CACHE_DIR = RESULTS_DIR / "cache"                    # 不進 Git
RUN_INFO_TXT = RESULTS_DIR / "run_info.txt"
ERROR_LOG_CSV = RESULTS_CSV_DIR / "error_log.csv"

# ---------- logs/（不進 Git） ----------
LOGS_DIR = PROJECT_ROOT / "logs"


# ============================================================
# 2. 共用資料規則（第 4 節）
# ============================================================

# 支援的圖片副檔名（比對時一律轉成小寫）
SUPPORTED_IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"]

# CSV 一律使用 utf-8-sig（Excel 開啟時中文不會亂碼）
CSV_ENCODING = "utf-8-sig"

# 無法計算的值一律寫 NA，不可寫 0
NA_VALUE = "NA"


# ============================================================
# 3. 原始圖片匯入與 Git LFS 判斷（第 2.5 節）
#    這是本專案的內部規則，不是 GitHub 官方規定。
# ============================================================

# 任一圖片超過這個大小（MB）就使用 Git LFS
LFS_SINGLE_FILE_LIMIT_MB = 50

# 全部圖片合計超過這個大小（MB）就使用 Git LFS
LFS_TOTAL_SIZE_LIMIT_MB = 500


# ============================================================
# 4. 影像品質指標參數（第 5 節）
# ============================================================

# ROI 寬或高小於這個值（px）時，Local Contrast 與 FFT 指標填 NA
ROI_MIN_SIDE_FOR_LOCAL_AND_FFT = 32

# Hue 只對「夠鮮豔、夠亮」的像素計算（OpenCV 的 S、V 範圍是 0～255）
# 這是本專案的操作性設定，不是標準
HUE_MIN_SATURATION = 40
HUE_MIN_VALUE = 40

# Local Contrast：不重疊區塊的邊長（px）
LOCAL_CONTRAST_BLOCK_SIZE = 16

# Local Contrast：邊界殘塊的寬或高小於這個值（px）就略過
LOCAL_CONTRAST_MIN_PARTIAL_BLOCK_SIDE = 4

# Sharpness（Laplacian Variance）與 Tenengrad（Sobel）的 kernel 大小
LAPLACIAN_KSIZE = 3
SOBEL_KSIZE = 3

# Edge Density：Canny 的兩個門檻（不先模糊）
CANNY_LOW_THRESHOLD = 100
CANNY_HIGH_THRESHOLD = 200

# 雜訊估計：高斯模糊的 sigma
NOISE_GAUSSIAN_SIGMA = 1.0

# MAD 換算成標準差的常數（常態分布下 MAD / 0.6745 ≈ 標準差）
MAD_TO_STD_CONSTANT = 0.6745

# FFT：頻率 r ≥ 這個值（cycles/pixel）算高頻
FFT_HIGH_FREQUENCY_CUTOFF = 0.25


# ============================================================
# 5. OCR 設定（第 6 節）
# ============================================================

# 必須明確指定模型名稱（PaddleOCR 3.7 起預設已是 PP-OCRv6）
# 不傳 lang 與 ocr_version，讓模型名稱決定一切
OCR_TEXT_DETECTION_MODEL_NAME = "PP-OCRv5_mobile_det"
OCR_TEXT_RECOGNITION_MODEL_NAME = "PP-OCRv5_mobile_rec"

# 關閉額外模組（參數名稱在停止點 B 依已安裝版本的官方文件再確認一次）
OCR_USE_DOC_ORIENTATION_CLASSIFY = False
OCR_USE_DOC_UNWARPING = False
OCR_USE_TEXTLINE_ORIENTATION = False

# 固定參數（第 6.2 節）
# 停止點 B 會從已安裝版本讀出預設值，再把具體數值寫在這裡。
# 目前是 None = 尚未決定。程式不可在 None 的狀態下執行正式 OCR。
OCR_TEXT_DET_LIMIT_SIDE_LEN = None
OCR_TEXT_DET_LIMIT_TYPE = None
OCR_TEXT_DET_THRESH = None
OCR_TEXT_DET_BOX_THRESH = None
OCR_TEXT_DET_UNCLIP_RATIO = None
OCR_TEXT_REC_SCORE_THRESH = None


# ============================================================
# 6. Vision API（第 7 節）
# ============================================================

# off（預設）：完全不呼叫
# sample：只處理 VISION_SAMPLE_LIMIT 張
# batch：全部未處理圖片（執行前會在終端機要求確認）
VISION_API_MODE = "off"
VISION_SAMPLE_LIMIT = 3


# ============================================================
# 7. OCR 評估（第 8 節）
# ============================================================

# 兩個框的垂直重疊長度 ≥ 較矮框高度 × 這個比例 → 視為同一行
SAME_LINE_MIN_OVERLAP_RATIO = 0.5


# ============================================================
# 8. 統計分析（第 10 節）
# ============================================================

# 樣本數小於這個值 → 相關係數填 NA
CORRELATION_MIN_SAMPLE_SIZE = 5

# 樣本數小於這個值 → 標示「探索性結果」
CORRELATION_EXPLORATORY_SAMPLE_SIZE = 30

# 不同 group 數至少要這麼多，才做 group 中位數的 Spearman
GROUP_ANALYSIS_MIN_GROUP_COUNT = 5
