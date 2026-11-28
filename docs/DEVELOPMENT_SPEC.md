# 最終開發 Prompt：Image_Quality_with_OCR

道路路牌圖片品質分析與 PP-OCRv5 Mobile 辨識評估系統

---

## 0. 你的角色與最高原則

你是本專案的開發 agent。請依照本文件逐個 Phase 開發。

最高原則（衝突時以此為準）：

1. **保護既有 Repository 與人工資料**：不可覆蓋、刪除或改寫既有檔案、Git 歷史及人工標註。
2. **數據可信度優先於完成速度**：不能計算的值填 NA，不可補 0，不可編造門檻或結果。
3. **程式碼以 Python 初學者能讀懂為第一優先**（細節見第 13 節）。
4. **每個 Phase（及第 12 節列出的停止點）完成後必須停止**，按第 14 節格式回報，等我確認後才能繼續。
5. **不可假裝成功**：回報時必須分開列出「已實作」、「已測試」、「已用真實資料跑過」、「尚未驗證」。

專案範圍只回答四個問題：

1. 這張圖片（全圖與路牌區域）的品質如何？
2. 圖片裡的文字有多大（像素）？
3. PP-OCRv5 Mobile 能不能正確辨識？
4. 影像品質、文字像素大小與 OCR 正確率、人類可讀性之間有什麼關係？

新增任何功能前先問：「這能不能幫助解釋上述關係？」不能就不做。

---

## 1. 明確不做的項目（第一版）

| 項目 | 決定 |
|---|---|
| 自動中文字分割 | 不做，字元尺寸只用人工框選 |
| YOLO 訓練、即時影片 OCR | 不做 |
| 任何 OCR 前影像增強（CLAHE、Gamma、銳化、去雜訊、Deblur、Super Resolution、放大、透視校正、多幀融合、裁切後再 OCR） | 不做 |
| PP-OCRv6 或其他 OCR 模型比較 | 不做（README 說明理由，見 6.6） |
| OCR 分段計時（Detection／Recognition 分開） | 不做，只記錄整體時間 |
| 多變量迴歸、機器學習預測模型 | 不做 |
| 複雜標註平台、實驗追蹤平台 | 不做 |

---

## 2. Repository 與 Git 規則

### 2.1 基本資訊

- Repository：`https://github.com/yanxiliew-collab/Image_Quality_with_OCR`（Private）
- 本機根目錄：`C:\roadocr\Image_Quality_with_OCR`
- 原始圖片來源（只在第一次匯入時使用）：`C:\roadocr\test_images`

所有程式、設定、文件、資料與結果都放在這個 Repository 內，不可另建其他專案資料夾。

### 2.2 開始前檢查

1. 確認工作目錄、`.git` 是否存在、remote URL 是否正確、目前分支、是否有未提交修改、Repository 內既有內容。
2. 本機資料夾不存在時才 `git clone`。
3. 認證使用 Git Credential Manager、GitHub CLI 或 SSH。**不可要求我把 Token 貼在對話、程式或設定檔。**
4. 無法存取時如實回報，不可假裝 Clone／Push 成功，不可改用其他 Repository。
5. 如果 Repository 內有不是本專案產生的既有內容，先列出來並停下來問我。

### 2.3 禁止的 Git 操作

`git push --force`、`git reset --hard`、`git clean -fd`、任何 History Rewrite（包含 `git lfs migrate`）、覆蓋未提交的使用者修改。

### 2.4 哪些檔案進 Git

| 位置 | 內容 | 是否追蹤 |
|---|---|---|
| `src/`、`config/`、`tests/`、`docs/`、`scripts/` | 程式與文件 | 是 |
| `data/raw_images/` | 原始測試圖片 | **是（必須 Push）** |
| `data/annotations/*.csv` | 人工審核、ROI、字元框、manifest | **是** |
| `data/annotations/backup/` | 自動備份 | 否 |
| `results/csv/`、`results/reports/`、`results/charts/` | 小型結果與報告 | 是 |
| `results/ocr_json/`、`results/visualizations/`、`results/cache/` | 大量中間檔 | 否 |
| `logs/`、`.venv/`、`venv/`、`__pycache__/`、`*.pyc` | 執行環境 | 否 |
| `.env`、`.env.*`（`.env.example` 除外）、任何 API Key | 機密 | **絕對不可** |
| 模型權重 | 由 PaddleOCR 自動下載 | 否 |

### 2.5 原始圖片匯入與 Git LFS（第一次提交圖片前決定）

1. 將 `C:\roadocr\test_images` 全部內容（含子資料夾）複製到 `data/raw_images/`，保留檔名與資料夾結構。
2. 不可修改、壓縮、轉檔原始圖片；不可刪除或改動 `C:\roadocr\test_images`。
3. 複製後逐檔比對 SHA256，確認數量與內容一致。
4. 之後所有分析都以 `data/raw_images/` 為唯一正式來源；不要每次執行都重新複製。
5. 統計：圖片總數、總大小、最大檔案、格式分布、子資料夾分布、重複圖片（相同 SHA256）。
6. LFS 判斷規則（專案內部規則，不是 GitHub 官方規定）：
   - 任一圖片超過 50 MB，或全部圖片超過 500 MB → 使用 Git LFS。
   - 否則使用一般 Git。
   - 若使用 LFS，先查看我 GitHub 帳號 Billing 頁面上目前的 LFS 免費儲存與頻寬額度（不要使用記憶中的數字）；預估會超過就停止並回報。
7. 若使用 LFS：先執行 `git lfs install`、建立 `.gitattributes` 追蹤圖片副檔名，並提交 `.gitattributes`，**之後**才加入圖片。
8. **在第一次 commit 圖片前停止**，回報統計結果與 LFS 決定，等我確認（見 Phase 1 停止點 A）。

### 2.6 Commit 與 Push

- 每個 Phase 結束時：檢查 `git status`、確認沒有機密與不該追蹤的檔案、執行測試、用清楚的英文 commit message 提交到目前分支並 Push。
- Push 失敗時如實回報原因，保留本機成果。
- Phase 4 必須確認遠端 Repository 內確實可以看到原始圖片（LFS 圖片要確認是實際檔案，不只是 pointer）。

---

## 3. 專案結構

```text
Image_Quality_with_OCR/
├── README.md
├── requirements.txt
├── .gitignore
├── .gitattributes            （使用 LFS 時）
├── .env.example
├── config/
│   └── settings.py           （所有路徑、參數集中在這裡）
├── data/
│   ├── raw_images/           （原始圖片，唯一正式來源）
│   ├── annotations/          （人工資料，程式不可任意覆蓋）
│   │   ├── image_manifest.csv
│   │   ├── image_review.csv
│   │   ├── sign_roi.csv
│   │   ├── character_boxes.csv
│   │   ├── pilot_images.csv
│   │   └── backup/           （不追蹤）
│   └── templates/            （各 CSV 的空白範例）
├── src/
│   ├── main.py               （命令列入口）
│   ├── image_io.py           （統一讀圖：中文路徑、EXIF、SHA256）
│   ├── image_metrics.py      （全圖與 ROI 共用的品質指標）
│   ├── ocr_engine.py         （PP-OCRv5 Mobile 與文字區域尺寸）
│   ├── ground_truth.py       （Vision AI 草稿與 image_review.csv 合併）
│   ├── ocr_evaluation.py     （文字排序、正規化、Levenshtein、CER）
│   ├── roi_annotation.py     （Tkinter 路牌 ROI 框選）
│   ├── character_annotation.py（Tkinter 逐字框選）
│   ├── correlation.py        （分析 A、B 與 BH 校正）
│   ├── report.py             （每張圖片報告與整體摘要）
│   └── run_info.py           （Run ID 與環境紀錄）
├── tests/
├── docs/
│   ├── INSTALLATION.md
│   ├── METRICS.md
│   ├── OCR_GUIDE.md
│   └── USER_GUIDE.md         （審核 CSV、框選工具、執行流程）
├── results/                  （程式自動產生）
│   ├── csv/
│   ├── reports/
│   │   └── per_image/
│   ├── charts/
│   ├── ocr_json/             （不追蹤）
│   ├── visualizations/       （不追蹤）
│   └── cache/                （不追蹤）
└── logs/                     （不追蹤）
```

原則：**人工產生的資料放 `data/annotations/`，程式產生的結果放 `results/`。** 刪除整個 `results/` 後重跑，必須能完全重新產生。

---

## 4. 共用資料規則

### 4.1 圖片識別

- `image_id`：圖片相對於 `data/raw_images/` 的路徑，使用 `/` 分隔（例如 `videoA/frame001.png`）。
- 每張圖片同時記錄 `sha256`。
- 支援 JPG、JPEG、PNG、BMP、TIF、TIFF、WEBP，包含子資料夾。

### 4.2 統一讀圖（`image_io.py`）

所有模組（品質分析、OCR、Tkinter 顯示）都必須使用同一個讀圖函式取得同一份影像陣列：

1. 使用 `np.fromfile` + `cv2.imdecode` 讀取，避免中文路徑問題；寫圖使用 `cv2.imencode` + `tofile`。
2. 統一處理 EXIF Orientation：所有分析、OCR 與框選座標都使用「EXIF 校正後」的座標系統。Tkinter 顯示不可另外用 Pillow 讀原檔造成方向不一致。
3. 處理灰階圖、含 Alpha 通道圖、16-bit 圖：轉成 8-bit BGR，並在結果中記錄原始通道數與位元深度。
4. 原始圖片檔案永遠不修改。
5. 讀取失敗：記錄到 `error_log.csv`，繼續下一張。

### 4.3 CSV 規則

- 寫出一律 `encoding="utf-8-sig"`，使用 `csv` 模組或 pandas，不可用字串串接欄位。
- 讀取使用 `utf-8-sig`。若解碼失敗（可能被 Excel 存成 ANSI／Big5），停止並提示我用「CSV UTF-8」重新儲存，不可猜測編碼。
- 寫入人工資料 CSV 前，先複製一份到 `data/annotations/backup/`（檔名加時間戳）。
- 寫入時遇到 PermissionError，提示「請先關閉 Excel 中的檔案」。
- 無效值一律寫 `NA`，不可寫 0。
- `docs/USER_GUIDE.md` 要說明：用 Excel 編輯後要另存為「CSV UTF-8」。

### 4.4 image_manifest.csv

程式自動建立，新圖片自動新增一列，既有列不覆蓋。

欄位：`image_id, sha256, group_id, source_video, capture_session, notes`

- `group_id`：同一段影片或同一個路牌的連續影格要用同一個 group_id。
- 不知道就填 `NA`，**程式不可自行猜測分組**。

### 4.5 快取與 Run 紀錄

- 快取鍵 = 圖片 SHA256 + 該階段參數的雜湊 + 模型／套件版本。任一項改變就重新計算該階段。
- 每次執行產生 Run ID（例如 `RUN_20261128_221500`），寫入 `results/run_info.txt`：
  Run ID、時間、Git Commit ID、Python／OpenCV／NumPy／PaddlePaddle／PaddleOCR 版本、CPU 或 GPU、實際載入的偵測與辨識模型、全部 OCR 參數、資料集雜湊（全部圖片 SHA256 排序後再雜湊）、各人工 CSV 的 SHA256、Vision API 模型名稱與 prompt 版本。
- 所有結果 CSV 都要有 `run_id` 欄位。

---

## 5. 影像品質指標規格（`image_metrics.py`）

同一組函式用於「全圖」與「Sign ROI」。ROI 直接從原始陣列裁切，**不縮放**。

ROI 寬或高小於 32 px 時，Local Contrast 與 FFT 指標填 NA，並記錄原因。

### 5.1 基本資訊（僅全圖）

Width、Height、Total Pixels、Aspect Ratio、File Size（bytes）、Channels、Bit Depth、Format、SHA256。

### 5.2 色彩

OpenCV 讀進來是 BGR，必須明確轉換後再用 RGB 名稱輸出。

- **RGB**：R／G／B 的 Mean 與 Std。
- **HSV**（OpenCV：H 0～179，S、V 0～255）：
  - Hue 使用 **Circular Mean**：θ = 2π × H / 180，Mean = atan2(Σsinθ, Σcosθ)，再換回 0～179。
  - 只對 S ≥ 40 且 V ≥ 40 的像素計算 Hue（門檻放在 `settings.py`，文件說明這是本專案的操作性設定，不是標準）。
  - 另外輸出 `hue_valid_pixel_ratio`。有效像素為 0 時 Hue 填 NA。
  - S、V 使用一般 Mean 與 Std。
- **Lab**（OpenCV 8-bit 編碼）：輸出換算後的值
  - L* = L_opencv × 100 / 255
  - a* = a_opencv − 128
  - b* = b_opencv − 128
  - 文件需說明換算原因。

### 5.3 亮度與對比

- Brightness = 灰階平均（0～255）。
- Global Contrast：Gray Std、P5、P95、Dynamic Range = P95 − P5。
- Local Contrast：把灰階圖切成不重疊的 16×16 區塊，計算每塊的 Std，輸出 Mean／Median／Std。邊界不完整區塊也納入，但寬或高小於 4 px 的殘塊略過，並在文件中說明。

### 5.4 清晰度與邊緣

- **Sharpness（Laplacian Variance）**：`cv2.Laplacian(gray, cv2.CV_64F, ksize=3).var()`。只保留這一個 Sharpness 指標。
- **Tenengrad**：Sobel X、Y 都使用 `cv2.CV_64F`、ksize=3，計算 Gx² + Gy² 的平均。
- **Edge Density**：直接對 uint8 灰階圖做 Canny(100, 200)，不先模糊；Edge Density = 邊緣像素數 / 總像素數。

### 5.5 雜訊與 SNR

1. 灰階轉 float64。
2. `cv2.GaussianBlur(gray, (0, 0), sigmaX=1)`。
3. Residual = Gray − Blurred。
4. MAD = Median(|Residual − Median(Residual)|)。
5. Noise Estimate = MAD / 0.6745，名稱必須是 **Estimated High-frequency Noise Proxy**，不可宣稱是感測器雜訊。
6. SNR(dB) = 20 × log10(Gray Std / Noise Estimate)；分母 ≤ 0 時填 NA。

文件需說明：文字邊緣也會進入高頻殘差。

### 5.6 FFT

1. 灰階轉 float64，減去平均值。
2. 乘上 2D Hann Window（`np.outer(np.hanning(h), np.hanning(w))`）。
3. `np.fft.fft2`，Power = |F|²。
4. 頻率用 `np.fft.fftfreq`（cycles/pixel），r = sqrt(fx² + fy²)。
5. **排除 DC（r = 0）**後計算：
   - High Frequency Ratio = Σ Power(r ≥ 0.25) / Σ Power(r > 0)
   - Spectral Centroid = Σ(r × Power) / Σ Power（r > 0）

文件必須說明：FFT 統計不是 MTF，也不是真實光學解析度；不同大小 ROI 的頻率解析度不同，ROI 之間比較要謹慎。

### 5.7 指標說明

建立 `results/csv/metrics_dictionary.csv` 與 `docs/METRICS.md`。每個指標都要有：
Metric Name、中文名稱、Unit、Meaning、Formula、Calculation Method、人話解釋、數值高代表什麼、數值低代表什麼、Limitation。

不可編造沒有根據的「好／壞」門檻。

---

## 6. OCR 規格（`ocr_engine.py`）

### 6.1 模型與版本

- 先查詢**已安裝版本**的 PaddleOCR 官方文件，確認 API 與參數名稱。
- 注意：PaddleOCR 3.7 起預設模型已是 PP-OCRv6，所以**必須明確指定**模型名稱：
  - `text_detection_model_name="PP-OCRv5_mobile_det"`
  - `text_recognition_model_name="PP-OCRv5_mobile_rec"`
- 不傳 `lang` 與 `ocr_version`，讓模型名稱決定一切。PP-OCRv5 辨識模型本身支援繁體中文、英文與數字。
- 關閉額外模組（以官方文件的參數名稱為準）：`use_doc_orientation_classify=False`、`use_doc_unwarping=False`、`use_textline_orientation=False`。
- 用一張圖測試，從輸出或 log 確認實際載入的是 v5 mobile det/rec，結果寫入 run_info。
- 不可默默改用 v6、server 版或其他模型。

### 6.2 固定參數

讀出已安裝版本中以下參數的預設值，**把具體數值明確寫進 `settings.py`**，避免套件升級時悄悄改變：

`text_det_limit_side_len`、`text_det_limit_type`、`text_det_thresh`、`text_det_box_thresh`、`text_det_unclip_ratio`、`text_rec_score_thresh`

這些參數全部寫入 run_info。文件需說明：`limit_side_len`／`limit_type` 決定模型內部縮放，會影響小字，屬於研究條件的一部分。

### 6.3 輸入

- 一律輸入 `image_io` 讀出的同一份完整原始影像陣列（EXIF 校正後）。
- 不裁切 ROI，不做任何增強。模型內部必要的 resize 與 normalize 照常。
- 有文字框的視覺化圖片可以輸出到 `results/visualizations/`，但絕不可拿來重新 OCR。

### 6.4 輸出

每張圖片存 JSON（`results/ocr_json/`），並彙整到 `results/csv/ocr_results.csv`：

image_id、OCR 狀態（success／failed）、錯誤訊息、各 region 文字、region confidence、region 多邊形座標（原圖座標）、Region Count、Average Confidence、OCR 時間、模型名稱、PaddleOCR 版本、裝置。

- **OCR 時間**：只計算 predict 呼叫本身，不含模型載入；第一張 warm-up 不計入統計。記錄是用 CPU 還是 GPU。
- Confidence 不等於 Accuracy；不可把 region confidence 當成每個字的 confidence。
- 「OCR 執行失敗（例外）」與「成功但沒有輸出文字」要分開記錄。

### 6.5 文字區域尺寸（偵測框）

使用偵測多邊形（四點，原圖座標）：

- Width = (上邊長 + 下邊長) / 2，Height = (左邊長 + 右邊長) / 2。
- Area 使用 Shoelace 公式。
- 每張圖片輸出：Region Count、Median／Min／Max Region Height、Median／Max Region Area。

偵測框會經過 unclip 擴張，所以命名必須是 **Detection Region Height（偵測區域高度，估計值）**，不可稱為字高。真實字高只來自人工字元框。

### 6.6 README 必須寫的模型選擇說明

> 本專題第一階段選擇 PP-OCRv5 Mobile 作為固定的 OCR Baseline，以確保實驗條件一致、可重複比較。PaddleOCR 已發布針對端側與行動裝置的 PP-OCRv6 Tiny／Small，未來將另外評估其在 RK3588 上的部署可行性、推論速度與辨識效能。選擇 v5 作為 Baseline，不代表 v6 不適合部署。

---

## 7. AI 參考答案與人工審核（`ground_truth.py`）

### 7.1 Vision API

- 預設使用 OpenAI Vision API。`.env` 設定 `OPENAI_API_KEY`、`OPENAI_VISION_MODEL`；`.env.example` 只放欄位名稱。
- 依官方最新文件確認呼叫方式。API Key 不可出現在程式或 log 中。
- `settings.py` 設定 `VISION_API_MODE`：
  - `off`（預設）：完全不呼叫。
  - `sample`：只處理 `VISION_SAMPLE_LIMIT` 張（預設 3）。
  - `batch`：全部未處理圖片。
- **開發過程中，任何真實 API 呼叫都要先經過我同意。** 執行 `batch` 前，程式先列出將送出的圖片數量並要求在終端機輸入確認。
- 隱私：道路圖片可能含車牌或行人。記錄每次送出的圖片 SHA256；若我提供遮蔽版本，記錄送出的是哪個版本。PP-OCR 一律使用原始圖片。
- 快取鍵 = 圖片 SHA256 + 模型名稱 + prompt 版本。
- 沒有 API Key 或 API 失敗時，其他分析照常執行。

### 7.2 給 Vision AI 的要求

- 每次只看一張圖；不可提供 OCR 結果或其他圖片。
- 忠實辨識，保留繁體中文、英文、數字、標點，按「由上到下、同一行由左到右」輸出。
- 看不清楚的字要列在 uncertain_parts，**不可根據常見路牌內容猜測**。
- 回傳 JSON：

```json
{
  "image_id": "videoA/frame001.png",
  "transcription": "前方500公尺出口",
  "uncertain_parts": [],
  "readability_status": "CLEAR",
  "unreadable_reason": "",
  "notes": ""
}
```

### 7.3 可讀性分類定義

| 分類 | 定義 |
|---|---|
| CLEAR | 目標路牌上的所有目標文字都能確定辨識 |
| PARTIAL | 至少一個字能確定，但有字無法確定 |
| UNREADABLE | 有目標路牌，但沒有任何字能可靠辨識 |
| NO_TEXT | 有路牌，但上面沒有文字（例如純圖形標誌） |
| NOT_A_SIGN | 畫面中沒有目標路牌 |

### 7.4 image_review.csv（`data/annotations/`）

欄位：

`image_id, sha256, ai_draft_text, ai_uncertain_parts, ai_readability_status, ai_model, ai_prompt_version, ai_generated_at, final_ground_truth_text, readability_status, review_status, human_notes`

- `ai_*` 欄位：AI 產生，只在明確重新產生時更新。
- `final_ground_truth_text`、`readability_status`、`review_status`、`human_notes`：**只有我可以改**。
- `review_status`：`pending`（初始）、`verified`、`needs_recheck`。

合併規則（重跑時）：

1. 新圖片 → 新增一列，`review_status = pending`；`final_ground_truth_text` 留空，不預先複製 AI 草稿。
2. 既有圖片 → 只能更新 `ai_*` 欄位，人工欄位一個字都不可改；`verified` 不可改回 `pending`。
3. 圖片 SHA256 改變 → `review_status` 改為 `needs_recheck`，保留舊答案，不刪除。
4. 圖片從資料夾消失 → 保留該列，在 notes 加註 missing，不刪除。
5. 寫入前先備份（見 4.3）。

正式結果只使用 `review_status = verified` 的人工資料。AI 草稿只能稱為 **AI Pseudo Ground Truth**，結果另外存檔，不可與正式結果混用。

---

## 8. OCR 評估（`ocr_evaluation.py`）

### 8.1 文字排序

OCR 各 region 串接前要先排序：

1. 先把 region 分行：兩個框在垂直方向的重疊長度 ≥ 較矮框高度的 50% → 同一行。
2. 行與行之間依平均中心 Y 由上到下排序；同一行內依左邊界 X 由左到右排序。
3. 依序直接串接，不加分隔符號。

人工 Ground Truth 也按「由上到下、同一行由左到右」輸入（寫進 USER_GUIDE）。

### 8.2 正規化

- 保存原始文字與正規化後文字。
- 正規化：Unicode NFKC → 移除所有空白與換行。
- 不做簡繁轉換、不改大小寫、不移除標點、不做任何其他修改。
- 主要指標使用正規化文字；另外輸出原始文字的 CER 作參考。

### 8.3 Levenshtein 與指標

用簡單的 Python 動態規劃實作，**回溯優先順序固定為：Match → Substitution → Deletion → Insertion**。

N = 正規化後 Ground Truth 字元數。N = 0 時以下全部填 NA。

| 指標 | 公式 |
|---|---|
| Substitution (S) | 替換字元數 |
| Deletion (D) | 漏字數 |
| Insertion (I) | 多字數 |
| CER | (S + D + I) / N，可以大於 100%，不可截斷 |
| Character Hit Count | N − S − D |
| Character Hit Rate | Hit Count / N × 100% |
| Exact Match | 正規化後完全相同 = 1，否則 0 |
| Unordered Hit Rate | Σ min(各字元在 GT 的次數, 在 OCR 的次數) / N × 100%，**只作輔助** |

程式內要檢查：S + D + I = Edit Distance。

報告必須說明：Hit Rate 不等於 1 − CER（CER 還包含多出來的字），兩者高度相關，不能當成兩份獨立證據；Unordered Hit Rate 即使 100% 也不代表順序正確。

### 8.4 各分類的處理

| 分類 | 處理 |
|---|---|
| CLEAR + verified | 正式評估 |
| PARTIAL | OCR 照常執行與保存；CER 填 NA；另外統計數量 |
| UNREADABLE | OCR 照常執行與保存；CER 與命中率填 NA（**不可填 100% 或 0%**） |
| NO_TEXT | 統計 OCR 誤輸出文字的圖片數與比例 |
| NOT_A_SIGN | 排除於路牌 OCR 統計，只計數 |

- CLEAR 圖片 OCR 成功但沒有輸出文字 → 正常計算（CER = 100%，全部是 Deletion）。
- CLEAR 圖片 OCR 執行失敗（例外）→ CER 填 NA，但要計入失敗數並列出檔名，**不可默默刪除**。

### 8.5 輸出

- `results/csv/ocr_evaluation_verified.csv`（正式）
- `results/csv/ocr_evaluation_ai_pseudo.csv`（參考，不可當正式結果）
- `results/csv/dataset_summary.csv`：總圖片數、OCR 成功／失敗數、各可讀性分類數量與比例、已審核比例、有效評估圖片數、ΣN、ΣS、ΣD、ΣI、ΣHit、Exact Match 數與比例、平均 Confidence、平均 OCR 時間。
  - **Micro**：Dataset CER = Σ(S + D + I) / ΣN；Dataset Hit Rate = ΣHit / ΣN。
  - **Macro**：每張有效圖片 CER 的平均。
  - 不可把各圖片 CER 相加後平均，當成 Micro。

---

## 9. 人工框選工具（Tkinter）

### 9.1 共同要求

- 建立主視窗前，在 Windows 設定 DPI Awareness（`ctypes.windll.shcore.SetProcessDpiAwareness`，失敗時有備援）。
- 顯示使用 `image_io` 讀出的同一份陣列。
- 支援縮放檢視；**儲存的座標一律換算回原始圖片像素座標**（整數，x_min／y_min 含、x_max／y_max 不含，在文件中寫清楚）。
- 支援新增、修改、刪除框，上一張／下一張，重新開啟既有標註，儲存。
- 寫入前備份；不可覆蓋其他圖片的資料。
- 測試：座標「原圖 → 顯示 → 原圖」來回換算誤差 ≤ 1 px，涵蓋多種縮放倍率。在 USER_GUIDE 中請我在 100%、125%、150% 顯示縮放下實測。

### 9.2 路牌 ROI（`roi_annotation.py` → `sign_roi.csv`）

- 範圍：**所有**可讀性為 CLEAR、PARTIAL、UNREADABLE、NO_TEXT 的圖片。
- 每張圖片一個軸對齊矩形，框住目標路牌（包含文字與底色）。
- `roi_type`：
  - `SINGLE`：一個連續的路牌（可以有多行文字）。
  - `COMPOSITE`：目標文字分布在多個實際分開的路牌，框住涵蓋它們的最小外接矩形。這類 ROI 會包含路牌之間的背景，品質數值會受污染。
- 欄位：`image_id, sha256, x_min, y_min, x_max, y_max, roi_width, roi_height, roi_area, roi_type, roi_status (draft/verified), notes`

### 9.3 逐字框選（`character_annotation.py` → `character_boxes.csv`）

- 範圍：**只做 Pilot 圖片**（`pilot_images.csv`）。
- Pilot 選擇：由你依全圖 Sharpness、偵測區域高度、group_id 分布，**提出** 10～20 張涵蓋不同清晰度、字體大小與來源的候選名單，由我確認後寫入 `pilot_images.csv`。
- 每個字一個軸對齊矩形，緊貼該字筆畫的外緣。
- 看得出字形但無法確定是什麼字時，`char_text` 填 `?`。
- 欄位：`image_id, sha256, char_index, char_text, x_min, y_min, x_max, y_max, width_px, height_px, area_px2, box_status (draft/verified), annotator, notes`
- Width = x_max − x_min，Height = y_max − y_min，Area = Width × Height。
- 文件需說明：Area 是框的面積，不是筆畫實際佔用的像素數。
- 每張圖片統計（只用 verified 框）：Character Count、Min／Median／Mean／Max Height、Median／Mean Width、Median／Mean Area。
- **Character Box Coverage** = verified 字元框數 / 正規化後 verified Ground Truth 字元數 × 100%；沒有 verified Ground Truth 時填 NA。
- 報告中標註：Pilot 資料用於工具驗證與初步探索，**不代表整個資料集**。
- USER_GUIDE 要請我記錄每張圖片的框選時間，供決定是否擴大範圍。

### 9.4 ROI 品質分析

依 `sign_roi.csv` 裁切，對每個 ROI 計算第 5 節全部指標（不含 5.1），輸出 `results/csv/roi_metrics.csv`。

---

## 10. 統計分析（`correlation.py`）

所有分析都要報告樣本數，以及樣本涵蓋多少個不同的 group_id（NA 另計）。

共同規則：

- **分析單位是「圖片」**。字元尺寸要先彙整成每張圖片的中位數、最小值等數值，才能進入相關性分析；不可把一張圖片中的多個字元當成多筆獨立樣本。
- **ROI 指標的主要分析只使用 `roi_type = SINGLE`**。報告中列出 COMPOSITE 的數量，並另外附上「包含 COMPOSITE」的結果作為比較。

### 10.1 分析 A：影像品質與人類可讀性

- 樣本：`readability_status` 為 CLEAR、PARTIAL、UNREADABLE，且 `review_status = verified`。
- 按三個分類輸出每個指標的 n、Median、Q1、Q3，並畫盒鬚圖：
  - ROI Sharpness、ROI Local Contrast Mean、ROI Noise Estimate、ROI SNR、ROI Height。
  - 字元高度（只用 Pilot，樣本極少時照實標示）。
- 只做描述統計，不做顯著性檢定。
- AI 分類的版本可以另外附上，但必須標明「未經人工確認」。

### 10.2 分析 B：影像品質與 OCR 正確率

- 樣本：CLEAR、verified，OCR 成功，且 X 不是 NA。
- **主要研究家族**（6 組，主要 Y = CER）：

| X | 主要 Y | 輔助 Y |
|---|---|---|
| ROI Sharpness | CER | Character Hit Rate |
| ROI Local Contrast Mean | CER | Character Hit Rate |
| ROI Noise Estimate | CER | Character Hit Rate |
| Median Character Height | CER | Character Hit Rate |
| Min Character Height | CER | Character Hit Rate |
| Median Character Area | CER | Character Hit Rate |

- 方法：Spearman 為主，Pearson 為輔；Exact Match 使用 Point-Biserial 作輔助。
- 每組輸出：X、Y、方法、係數、Raw P、BH 校正後的 Q 值、N、group 數、方向、中文解釋。
- **Benjamini–Hochberg 校正**分家族進行：
  1. 主要家族：6 組 × CER × Spearman。
  2. 輔助家族：Hit Rate、Pearson、Point-Biserial 各自一族。
  3. 探索家族：全圖指標（Sharpness、Tenengrad、Edge Density、Local Contrast、Noise、SNR、FFT 兩項、Brightness、Resolution、Detection Region Height）× CER。
- N < 5 → 填 NA；N < 30 → 標示「探索性結果」。指標沒有變異 → 填 NA。
- **字元尺寸相關的 X 只有 Pilot 資料，很可能 N < 5 而全部為 NA。這是預期結果，如實回報，不可為了產生數字而擴大樣本或改用估計值。**
- Group 分析：若已知的 group 中有包含多張圖片者，且不同 group 數 ≥ 5，另外用每個 group 的中位數做一次 Spearman，與逐張結果並列。
- 混淆說明：另外輸出「字元高度 vs ROI Sharpness」與「ROI Height vs ROI Sharpness」的 Spearman，並在報告中說明字元大小與清晰度指標可能互相影響。第一版不做多變量模型。
- AI Pseudo Ground Truth 的相關性如需輸出，另存檔案並標明不是正式結果。
- **不可把相關性寫成因果關係。**

### 10.3 圖表

`results/charts/`：每張散佈圖標示 X、Y、N、group 數、Spearman ρ、Q 值、資料來源（Verified／AI Pseudo），趨勢線僅供視覺參考。分析 A 輸出盒鬚圖。

---

## 11. 報告（`report.py`）

- `results/reports/per_image/<image_id>.md`：該圖片所有指標的實際數值，加上指標說明中的人話解釋；OCR 文字、Ground Truth、CER 等評估結果；可讀性與審核狀態；ROI 與字元尺寸（如有）。
- `results/reports/dataset_summary.md`、`readability_analysis.md`、`correlation_analysis.md`：整體結果、限制與注意事項。
- 報告中所有 NA 都要說明原因。

---

## 12. 開發 Phase 與停止點

### Phase 1：Baseline

**停止點 A（在第一次提交圖片之前）**

1. 完成 2.2 的 Repository 檢查。
2. 建立目錄結構、`.gitignore`、`settings.py`、`requirements.txt` 初版。
3. 複製圖片並驗證 SHA256（2.5）。
4. 回報：Repository 狀態、圖片統計、LFS 決定與理由、預計提交的檔案清單。**停止，等我確認。**

**停止點 B（Phase 1 完成）**

1. 依確認的方式提交並 Push 圖片（LFS 先提交 `.gitattributes`）。
2. 確認環境：先查 PaddlePaddle 在 Windows 上支援的 Python 版本，再選定 Python、PaddlePaddle、PaddleOCR 版本，鎖定到 `requirements.txt`；CPU 必須能跑，GPU 可選。
3. 完成 `image_io`、`image_metrics`（全圖）、`ocr_engine`（含文字區域尺寸）、`ground_truth`（預設 off，**未經我同意不實際呼叫 API**）、`ocr_evaluation`、`run_info`、`report`（初版）、`image_manifest.csv` 自動建立。
4. 核心單元測試（Phase 1 就要完成並通過）：
   - Levenshtein／S／D／I／CER／Hit Count：完全相同、全錯、只有插入、只有刪除、重複字元、插入與刪除同時出現、空字串。
   - 回溯優先順序的結果固定。
   - 文字排序：單行、多行、高度不同的框。
   - NFKC 正規化。
   - `image_review.csv` 合併規則：不覆蓋人工欄位、verified 不回退、SHA256 改變時標記 needs_recheck。
   - 影像指標：用人工合成圖測試（例如純色圖的 Laplacian = 0、Std = 0）。
5. 對全部圖片實際執行全圖指標與 OCR。
6. Commit、Push，回報。**停止。**

### Phase 2：ROI 與字元尺寸

1. `roi_annotation.py`、`character_annotation.py`、座標換算測試。
2. ROI 品質分析流程（我框好之後可以執行）。
3. 提出 Pilot 候選名單（10～20 張），等我確認。
4. 字元尺寸統計與 Coverage。
5. 更新 USER_GUIDE（框選操作、DPI 測試、記錄框選時間）。
6. Commit、Push，回報。**停止。**（框選由我自己完成。）

### Phase 3：統計分析

1. 用我已審核的資料重新計算正式評估。
2. 分析 A、分析 B、BH 校正、Group 分析、混淆說明、圖表。
3. 三份整體報告。
4. Commit、Push，回報。**停止。**

### Phase 4：文件與驗收

1. README：專案簡介、研究問題、架構、安裝、模型選擇理由（6.6）、執行方式、輸出檔說明、哪些檔案進 Git、Ground Truth 與框選流程、限制。
2. `docs/` 四份文件完整，全部使用繁體中文；英文專有名詞第一次出現時加上中文解釋；說明「怎麼操作」，不只列功能名稱。
3. 全部測試通過。
4. 重現性檢查：在新的虛擬環境依 `INSTALLATION.md` 安裝，刪除 `results/` 後重跑，確認結果一致（在 OCR 浮點誤差範圍內）。
5. 確認遠端 Repository 有原始圖片與人工 CSV，且沒有機密。
6. Commit、Push，提交最終回報。

---

## 13. 程式碼規範

- 使用簡單、易讀的 Python；每個 Function 都要有繁體中文 docstring，說明用途、輸入與輸出。
- 每個公式旁邊用繁體中文註解。
- 變數名稱要有意義；一行只做一件事。
- 不使用不必要的 Class、非同步、多執行緒或高階技巧。
- 單張圖片失敗不可中斷整批處理；每張圖片完成時顯示進度；結束時顯示成功數與失敗數。
- 所有錯誤寫入 `results/csv/error_log.csv`（image_id、階段、錯誤訊息、時間）。
- `.env`、API Key 不可寫進程式或 log。

### 命令列

```bash
python src/main.py --stage image_analysis
python src/main.py --stage ocr
python src/main.py --stage ground_truth
python src/main.py --stage roi_tool
python src/main.py --stage roi_analysis
python src/main.py --stage character_tool
python src/main.py --stage evaluation
python src/main.py --stage correlation
python src/main.py --stage report
python src/main.py --stage all
```

各階段必須能獨立執行：修改 Ground Truth 只需重跑 evaluation 之後的階段；修改字元框不需要重跑 OCR；修改統計設定不需要重算影像指標。`all` 不包含兩個 Tkinter 工具。

---

## 14. 每個停止點的回報格式

1. 本階段目標與完成狀態。
2. 四種狀態分開列出：已實作／已測試（附測試結果）／已用真實資料跑過（附數量）／尚未驗證。
3. 新增及修改的檔案清單與用途。
4. 執行命令與實際輸出摘要（成功數、失敗數、NA 數及原因）。
5. Git Commit ID、Push 狀態。
6. 遇到的問題、你自行做的決定與理由。
7. 需要我確認或提供的事項。

**不可假裝功能已成功執行。**
