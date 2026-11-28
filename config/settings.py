"""
專案設定檔。

用途：
    把本專案所有「路徑」與「參數」集中在這一個檔案，
    其他程式一律從這裡讀取，不在各模組裡另外寫死數值。

說明：
    - OCR 的固定參數（第 6.2 節）是從已安裝的 paddlex 3.7.2
      （paddlex/configs/pipelines/OCR.yaml）讀出的預設值，並用實際執行結果的
      text_det_params 再確認一次。明確寫在這裡，避免套件升級時悄悄改變。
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

# 影像（全圖或 ROI）寬或高小於這個值（px）時，Local Contrast 與 FFT 指標填 NA
# （PROGRESS.md 決定 4：全圖也套用同一條規則）
MIN_SIDE_FOR_LOCAL_AND_FFT = 32

# 影像指標程式的版本：公式或程式邏輯改變時要加 1，讓快取失效、重新計算
IMAGE_METRICS_CODE_VERSION = 1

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

# 關閉額外模組（參數名稱已用 paddleocr 3.7.0 的 PaddleOCR.__init__ 確認）
OCR_USE_DOC_ORIENTATION_CLASSIFY = False
OCR_USE_DOC_UNWARPING = False
OCR_USE_TEXTLINE_ORIENTATION = False

# 固定參數（第 6.2 節）：已安裝版本的預設值，明確寫死
# limit_side_len 與 limit_type 決定模型內部縮放，會影響小字，屬於研究條件的一部分：
#   limit_type = "min" 表示「短邊小於 limit_side_len 時，把圖片放大到短邊 = limit_side_len」。
#   本資料最小的圖是 37×17 px，偵測前會被放大到短邊 64 px（再對齊到 32 的倍數）。
OCR_TEXT_DET_LIMIT_SIDE_LEN = 64
OCR_TEXT_DET_LIMIT_TYPE = "min"
OCR_TEXT_DET_THRESH = 0.3
OCR_TEXT_DET_BOX_THRESH = 0.6
OCR_TEXT_DET_UNCLIP_RATIO = 1.5
OCR_TEXT_REC_SCORE_THRESH = 0.0

# max_side_limit 無法從 PaddleOCR() 參數設定（只存在 OCR.yaml）。
# 程式會檢查實際結果中的值，和這裡不同就停止，避免套件升級後悄悄改變。
OCR_EXPECTED_TEXT_DET_MAX_SIDE_LIMIT = 4000

# 執行環境：Baseline 一律使用 CPU（PROGRESS.md 環境決定）
OCR_DEVICE = "cpu"

# oneDNN（舊稱 MKL-DNN）CPU 加速：已安裝版本預設 True
OCR_ENABLE_MKLDNN = True

# CPU 執行緒數：已安裝版本預設 10。會影響 OCR 時間，所以固定下來
OCR_CPU_THREADS = 10

# warm-up 次數：開始計時前，先用第一張要辨識的圖片跑幾次 predict（結果不保存、不計時）
OCR_WARMUP_RUNS = 1

# 是否輸出畫上偵測框的視覺化圖片到 results/visualizations/（只供人工檢查，絕不拿來重新 OCR）
OCR_SAVE_VISUALIZATION = True

# OCR 紀錄格式的版本：OCR JSON 新增或修改記錄欄位時要加 1，讓舊快取失效、重新辨識
# 版本 2：新增偵測模型實際輸入尺寸與放大倍率
# 版本 3：新增每個區域辨識前是否被旋轉（rotated_before_rec）
OCR_RECORD_CODE_VERSION = 3


# ============================================================
# 6. Vision API（第 7 節）
# ============================================================

# off（預設）：完全不呼叫
# sample：只處理 VISION_SAMPLE_LIMIT 張
# batch：全部未處理圖片（執行前會在終端機要求確認）
VISION_API_MODE = "off"
VISION_SAMPLE_LIMIT = 3

# 提示文字（prompt）的版本；修改 ground_truth.build_vision_prompt() 時要改版本號
VISION_PROMPT_VERSION = "v1"

# 送圖的解析度設定（OpenAI 文件：low／high／original／auto）
VISION_IMAGE_DETAIL = "high"

# 若使用者提供遮蔽車牌、行人的版本，放在這裡（相同的 image_id 路徑），會改送這個版本
VISION_MASKED_IMAGES_DIR = DATA_DIR / "masked_images"


# ============================================================
# 7. OCR 評估（第 8 節）
# ============================================================

# 兩個框的垂直重疊長度 ≥ 較矮框高度 × 這個比例 → 視為同一行
SAME_LINE_MIN_OVERLAP_RATIO = 0.5


# ============================================================
# 8. 逐字框選工具（第 9.1、9.3 節）
# ============================================================

# 可選的縮放倍率（最小 1 倍：不縮小，每個原始像素至少佔 1 個螢幕像素）
# 包含非整數倍率，用來測試座標換算
CHARACTER_TOOL_ZOOM_LEVELS = [1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32]

# 放大後的顯示影像最長邊上限（px）：避免大圖放太大時用掉太多記憶體
CHARACTER_TOOL_MAX_DISPLAY_SIDE = 4000

# 滑鼠離框的邊緣多近（螢幕 px）時，拖曳會調整那條邊
CHARACTER_TOOL_EDGE_GRAB_PX = 6

# 測試模式（python src/character_annotation.py --test-images ...）的輸出檔：
# 放在 logs/（不進 Git），不會寫進正式的 character_boxes.csv
CHARACTER_TOOL_TEST_CSV = LOGS_DIR / "character_boxes_test.csv"


# ============================================================
# 9. 字元框自動草稿（PROGRESS.md D25）
#    以下全部是本專案的操作性設定（依 Pilot 圖片與合成圖片調整），不是任何標準。
#    自動框一律存成 draft，必須由使用者逐框檢查後才能改成 verified。
# ============================================================

# 背景估計用的方形核大小（px）：程式會逐一嘗試，選出和 Ground Truth 字數最吻合的結果
# （核要比一個字大，才能把整個字當成「比背景暗（或亮）的小東西」找出來）
AUTO_BOX_KERNEL_SIZES = [9, 13, 19, 27, 39, 55, 79]

# 偵測用門檻的候選值：文字強度（和背景的亮度差）在整張圖的百分位數
AUTO_BOX_THRESHOLD_PERCENTILES = [40, 50, 60, 65, 70, 75, 80, 84, 88, 91, 94, 96, 98, 99]

# 面積小於這個值（px）的連通元件視為雜點，不參與分行
AUTO_BOX_MIN_COMPONENT_AREA = 3

# 連通元件的寬或高 ≥ 圖片寬或高 × 這個比例 → 視為路牌邊框或底板，不是字
AUTO_BOX_HUGE_COMPONENT_RATIO = 0.9

# 分行（直書是分欄）時，跨行方向的長度 > 一般元件 × 這個倍數 → 視為箭頭等大型符號，不參與分行
AUTO_BOX_OVERSIZE_CROSS_RATIO = 1.6

# 兩個元件在跨行方向的重疊 ≥ 較短者 × 這個比例 → 同一行（同一欄）
AUTO_BOX_SAME_LINE_OVERLAP = 0.3

# 行高（直書是欄寬）< 最大行高 × 這個比例 → 視為英文或其他小字，整行不框
AUTO_BOX_SMALL_LINE_RATIO = 0.72

# 行高介於 SMALL_LINE_RATIO 與這個比例之間 → 仍然框，但標記 low_confidence（可能是英文）
AUTO_BOX_UNCERTAIN_LINE_RATIO = 0.85

# 一段連在一起的筆畫，沿閱讀方向的長度 > 行高 × 這個倍數 → 可能是幾個字黏在一起，強制切開（標記 low_confidence）
AUTO_BOX_FORCED_SPLIT_RATIO = 1.35

# 過切分：長度 > 行高 × VALLEY_MIN_LENGTH_RATIO 的段，在投影 ≤ 最大投影 × VALLEY_RATIO 的山谷先切開；
# 切開後每段至少 行高 × MIN_PIECE_RATIO（之後由動態規劃決定要不要合併回來）
AUTO_BOX_VALLEY_MIN_LENGTH_RATIO = 0.9
AUTO_BOX_VALLEY_RATIO = 0.35
AUTO_BOX_MIN_PIECE_RATIO = 0.25

# 一個字最多由幾段合併而成（左右或上下分開的部件、過切分的片段）
AUTO_BOX_MAX_SEGMENTS_PER_CHARACTER = 6

# 中文字沿閱讀方向的長度 ≈ 行高 × 這個比例（字大致是方的）；容許誤差
AUTO_BOX_CHINESE_EXPECTED_RATIO = 0.95
AUTO_BOX_CHINESE_TOLERANCE = 0.25

# 數字：橫書時每個數字寬 ≈ 行高 × 這個比例；直書時一串數字通常橫排在同一格，高 ≈ 欄寬 × 這個比例
AUTO_BOX_DIGIT_WIDTH_RATIO_H = 0.5
AUTO_BOX_DIGIT_ROW_RATIO_V = 0.8
AUTO_BOX_DIGIT_TOLERANCE = 0.3

# 同一個字內部的空隙通常 < 行高 × 這個比例；超過時加罰分
AUTO_BOX_MAX_INNER_GAP_RATIO = 0.25

# 字形比例校正的範圍（影片畫面被拉寬或壓扁時，字不是方的；見 calibrate_aspect_scale()）
AUTO_BOX_ASPECT_SCALE_MIN = 0.65
AUTO_BOX_ASPECT_SCALE_MAX = 1.35

# 動態規劃的罰分：略過一段（小雜點／字大小的東西）、略過的位置在一行中間時再加、某個字找不到對應、
# 單一字的配對罰分上限（避免一個字偵測不好就讓整串字錯開）
AUTO_BOX_SKIP_SMALL_COST = 0.15
AUTO_BOX_SKIP_LARGE_COST = 1.0
AUTO_BOX_SKIP_INTERIOR_EXTRA_COST = 0.5
AUTO_BOX_MISSING_CHARACTER_COST = 1.6
AUTO_BOX_MAX_MATCH_COST = 3.0

# 一段的長、寬都 < 行高 × 這個比例 → 算「小雜點」（略過的罰分低）
AUTO_BOX_SMALL_SEGMENT_RATIO = 0.35

# 單一字的配對罰分超過這個值 → 這個框標記 low_confidence（形狀和預期差很多）
AUTO_BOX_LOW_CONFIDENCE_MATCH_COST = 1.0

# 中文字框的寬或高 > 這張圖中文字框中位數 × LARGE，或 < × SMALL → low_confidence（見 flag_size_outliers()）
AUTO_BOX_OUTLIER_LARGE_RATIO = 1.25
AUTO_BOX_OUTLIER_SMALL_RATIO = 0.6

# 框的邊緣：筆畫強度 ≥ 這個字的筆畫強度（第 90 百分位數）× 這個比例 → 算筆畫（0.5 = 半高寬）
AUTO_BOX_EDGE_FRACTION = 0.5

# 修整框（找筆畫邊緣）時，背景核 = 最大行高 × 這個倍數（至少和偵測用的核一樣大）：
# 核要比字大，整個字的筆畫強度才不會被低估
AUTO_BOX_REFINE_KERNEL_RATIO = 2.0

# 修整框時，在初步框外多看幾個像素（行高 × 比例，至少 MIN_PX）
AUTO_BOX_REFINE_MARGIN_RATIO = 0.2
AUTO_BOX_REFINE_MARGIN_MIN_PX = 2

# 修整框時，筆畫邊緣最多離初步筆畫幾個像素（行高 × 比例，至少 MIN_PX）：
# 避免沿著模糊的邊緣一路長進路牌邊框或隔壁的字
AUTO_BOX_REFINE_HALO_RATIO = 0.1
AUTO_BOX_REFINE_HALO_MIN_PX = 2

# 亮字暗底與暗字亮底的分數差距 < 這個比例 → 判斷不確定，整張圖的框都標記 low_confidence
AUTO_BOX_POLARITY_MARGIN = 0.15


# ============================================================
# 10. 統計分析（第 10 節）
# ============================================================

# 樣本數小於這個值 → 相關係數填 NA
CORRELATION_MIN_SAMPLE_SIZE = 5

# 樣本數小於這個值 → 標示「探索性結果」
CORRELATION_EXPLORATORY_SAMPLE_SIZE = 30

# 不同 group 數至少要這麼多，才做 group 中位數的 Spearman
GROUP_ANALYSIS_MIN_GROUP_COUNT = 5
