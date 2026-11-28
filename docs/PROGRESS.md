# 開發進度與已確認決定（PROGRESS.md）

> **PROGRESS.md 中已確認的決定，優先於 DEVELOPMENT_SPEC.md 的對應條文。**
> DEVELOPMENT_SPEC.md 是原始開發規格（FINAL_DEV_PROMPT.md 的複本，不修改）。
> 每個停止點完成後都會更新本檔。

---

## 1. 進度總覽

| 階段 | 狀態 | Commit |
|---|---|---|
| Phase 1 停止點 A（Repository 檢查、骨架、匯入圖片） | 完成，使用者已確認（2026-11-28） | `f7d1083` |
| Phase 1 停止點 B（環境、核心模組、測試、全部圖片跑全圖指標與 OCR） | 完成，使用者已確認（2026-11-28） | 程式 `e38295d`、結果 `d465e55` |
| 停止點 B 之後的補充（.gitattributes、偵測輸入尺寸、舊 GPU 實驗紀錄） | 完成 | 見第 3 節 S1～S5 |
| Phase 2 停止點 C（sign_roi.csv、逐字框選工具與座標測試、Pilot 候選名單） | 完成，**等待使用者確認 Pilot 名單**（2026-11-29） | 見第 5 節停止點 C |
| Phase 2 其餘（pilot_images.csv、ROI 指標、字元尺寸統計與 Coverage） | 未開始（Pilot 名單確認後） | — |
| Phase 3（統計分析） | 未開始 | — |
| Phase 4（文件與驗收） | 未開始 | — |

---

## 2. 使用者已確認的決定（2026-11-28）

### D1. image_review.csv 新增程式專用欄位 `file_status`
- 值：`present`（圖片存在且 SHA256 沒變）、`missing`（圖片從資料夾消失）、`hash_changed`（圖片內容改變）。
- `human_notes` 維持只有使用者能改；程式不在 `human_notes` 寫任何東西。
- 取代規格 7.4 規則 4「在 notes 加註 missing」。

### D2. 圖片 SHA256 改變時的處理
- `sha256` 欄更新為新值；舊值存到新欄位 `previous_sha256`；`review_status` 改為 `needs_recheck`；`file_status` 改為 `hash_changed`。
- **這是程式唯一可以修改 `review_status` 的情況。** 其他任何情況下，人工欄位（`final_ground_truth_text`、`readability_status`、`review_status`、`human_notes`）程式一個字都不改。
- 實作細節（開發者決定，見第 3 節）：`file_status = hash_changed` 會保留到使用者把 `review_status` 改離 `needs_recheck`（例如重新確認為 `verified`）之後的下一次執行，才變回 `present`。

### D3. 全圖也套用 32 px 規則（規格第 5 節原本只寫 ROI）
- 全圖短邊 < 32 px 時，Local Contrast 與 FFT 指標也填 NA，並記錄原因。

### D4. 第 10 節探索家族的定義
- Resolution = Total Pixels（`total_pixels`）
- Local Contrast = Mean（`local_contrast_mean`）
- Detection Region Height = Median（`detection_region_height_median`）

### D5. PARTIAL 的處理
- CER、Hit Rate、Exact Match、Unordered Hit Rate 全部填 NA，只統計數量。

### D6. group_id
- 圖片是從影片截出的路牌，少數幾張是同一個路牌的不同影格。
- manifest 建立時預設 `group_id = image_id`（每張自成一組）。這是使用者的明確規則，不算程式猜測。
- 使用者會手動把同一個路牌的圖改成相同的 `group_id`。`source_video`、`capture_session` 先填 NA。

### D7. `results/run_info.txt` 要進 Git
- 它是已提交結果的來源紀錄。

### D8. 原始圖片使用一般 Git，不使用 Git LFS
- 67 張 PNG，總計 2.09 MB，最大 0.143 MB，未達 LFS 門檻（50 MB／500 MB）。

### D9. 資料前提變更與 Phase 2 Sign ROI（Phase 2 才實作）
- 67 張是從影片截出的路牌裁切圖，有些包含多個路牌；路牌歪斜時，背景約佔 0～25%。
- **不做 ROI 框選工具**，ROI 一律等於整張圖（因此 `main.py` 沒有 `roi_tool` 階段）。
- `sign_roi.csv` 只保留 `image_id, sha256, roi_type, notes`，由使用者把每張圖標為 `SINGLE`（單一路牌）或 `COMPOSITE`（多個路牌）。
- ROI 指標等於全圖指標；主要分析只用 SINGLE。
- 報告限制段落需說明：ROI 為整張裁切圖，含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。
- 逐字框選工具與 Pilot 照原規格。

### D10. 環境
- 不修改 `C:\roadocr\.venv`（之前的實驗環境）。在 repo 內建立新的 `.venv`（已忽略）。
- Baseline 一律使用 CPU：`requirements.txt` 用 CPU 版 `paddlepaddle`；GPU 版只在 INSTALLATION.md 說明為選用。OCR 時間都在 CPU 上量測。
- PaddleOCR 使用 3.7.0（與之前的實驗一致）；PaddlePaddle 選一個與它相容的 CPU 版本並鎖定。
- 只保留一個 OpenCV 套件（`opencv-contrib-python`），不可同時安裝 `opencv-python`。
- 6 個 OCR 固定參數必須是從已安裝版本讀到的具體數值，不可以是 None。

### D11. 文件
- `C:\roadocr\FINAL_DEV_PROMPT.md` 複製為 `docs/DEVELOPMENT_SPEC.md`（內容完全相同）。
- 建立本檔，之後每個停止點都要更新。

### D12. Vision API
- 保持 `off`。開發過程中任何真實 API 呼叫都要先經過使用者同意。

### D13. group_id 分組規則（2026-11-28 確認）
- **只要兩張圖拍到同一塊實體路牌，就屬於同一組**，即使其中一張還包含其他路牌。
- **分組可以連鎖**：A、B 同組且 B、C 同組時，A、B、C 全部同一組。
- 分組由使用者手動填寫；程式不猜測、不自動合併（D6）。
- 使用者已修改並提交（commit `66dec9c`）：sign_09 → `sign_08.png`、sign_17 → `sign_16.png`、sign_20 → `sign_19.png`。
  提交前檢查：只有這 3 列的 `group_id` 改變；BOM、CRLF 換行與其他欄位和前一版逐位元組相同。
  目前 67 張圖共 **64 個 group**（3 個 group 各有 2 張）。

### D14. 偵測輸入尺寸欄位（S3、S4 於 2026-11-28 確認）
- `det_scale_factor` 以原圖**短邊方向**為準；`det_scale_factor_h`、`det_scale_factor_w` 保留。
- PaddleX 的補邊照實記錄（`det_padded*`）。
- `det_scale_factor` **只影響偵測階段**。辨識階段是從原圖裁切文字框，再縮放到固定高度 48 px（METRICS.md 第 9 節）。

---

## 3. 開發者在停止點 B 自行做的決定（等待使用者確認）

| # | 決定 | 理由 |
|---|---|---|
| B1 | **PaddlePaddle 使用 3.2.0（不是最新的 3.3.1）** | 3.3.1 CPU 版在預設開啟 oneDNN 時，PP-OCRv5 偵測模型執行 predict 會丟出 `NotImplementedError: ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]`（實測）。3.2.0 是 PaddleOCR 官方安裝文件寫的 CPU 版本，實測可正常執行。也可以改用 3.3.1 並關閉 oneDNN，但那會改變 PaddleOCR 的預設推論方式與速度，所以沒有採用。 |
| B2 | OCR 另外固定 `device=cpu`、`enable_mkldnn=True`、`cpu_threads=10` | 這三個會影響 OCR 時間（兩個是已安裝版本的預設值）；固定下來並寫入 run_info。 |
| B3 | `max_side_limit = 4000` 無法從 PaddleOCR() 參數設定，改為「執行時檢查」 | 每張圖的結果都會檢查實際使用的 6 個參數與 max_side_limit，和 settings.py 不同就整批停止。 |
| B4 | warm-up：在第一張需要辨識的圖片前，先多跑 1 次 predict（不計時、不保存） | 這樣 67 張都有自己的計時，而且全部不含 warm-up。實測第一次 predict 約 0.29 秒，之後約 0.04 秒。 |
| B5 | `run_info.txt` 每次執行「附加」一段，不覆蓋 | 各階段可以分開執行；保留每個 run_id 的環境紀錄，才能從結果 CSV 的 run_id 查回來源。 |
| B6 | Git Commit ID 旁邊記錄「程式碼是否有未提交修改」，只檢查 src、config、scripts、tests、requirements.txt | results/、data/annotations/ 本來就會在執行後改變。 |
| B7 | 新增 `requirements-lock.txt`（pip freeze 完整版本） | requirements.txt 只鎖直接相依；lock 檔可完整重現環境。 |
| B8 | 新增 `src/file_utils.py`（CSV、JSON、備份、錯誤紀錄）與 `src/manifest.py`（image_manifest.csv） | 規格結構沒有列，但所有模組共用同一套 CSV 規則比較不會出錯；manifest 獨立一個檔案比較好找。 |
| B9 | 結果 CSV 除了 `run_id`（產生這個 CSV 的執行）外，另有 `computed_in_run_id`（實際計算的那次執行） | 使用快取時，數值是先前某次執行算出來的，要能追溯。 |
| B10 | OCR 快取只重複使用「成功」的結果；失敗的圖片每次都會重試 | 避免暫時性錯誤被永久保存。 |
| B11 | `region_count` = 有辨識文字的區域數（rec_polys）；另記 `detected_region_count`（dt_polys） | text_rec_score_thresh = 0.0 時兩者應相同；分開記錄可以發現例外。 |
| B12 | 人工欄位「尚未填寫」留空白；程式欄位「不適用」寫 NA（例如沒有舊 SHA256 時 `previous_sha256 = NA`） | 避免把 NA 誤認為使用者填的答案。 |
| B13 | Vision API：`sample` 模式也要在終端機輸入 YES 確認（規格只要求 `batch`）；送圖 `detail = high`；送出紀錄寫到 `data/annotations/vision_api_log.csv`（進 Git） | 任何真實送出都要使用者同意；送出紀錄是隱私稽核資料，刪除 results/ 後無法重建，所以不放 results/。 |
| B14 | 若 `data/masked_images/<image_id>` 存在，Vision API 改送遮蔽版本並記錄 `sent_version = masked` | 規格 7.1「若我提供遮蔽版本，記錄送出的是哪個版本」。PP-OCR 一律使用原始圖片。 |
| B15 | OCR 視覺化（只畫偵測框）輸出到 `results/visualizations/`（不進 Git） | 方便人工檢查；絕不拿來重新 OCR。 |
| B16 | 4 通道圖片直接去掉 Alpha，不和背景混色；另外記錄 `alpha_all_opaque` | 本資料 67 張都是 RGBA 且 Alpha 全部 = 255，去掉 Alpha 不改變外觀。 |
| B17 | 16-bit 轉 8-bit 使用 `round(value / 257)` | 65535 / 257 = 255，剛好對應到 8-bit 的最大值。 |
| B18 | 模型輸出「文字是空字串」的區域（分數 0）照實保留，另記 `empty_text_region_count`；`has_text` 只看非空白文字；`average_confidence` 包含這些區域 | 實測 3 張圖共 5 個空字串區域（sign_13：3、sign_17：1、sign_36：1）。不過濾才能如實反映模型輸出。 |
| B19 | 同一秒內啟動兩次執行時，Run ID 加 `_2`、`_3` | 實測連續執行 evaluation 與 report 時兩次拿到相同 Run ID，已修正並加測試。 |

使用者已確認 PaddlePaddle 3.2.0 與 B2～B19（2026-11-28）。

### 停止點 B 之後的補充（2026-11-28，使用者要求）

| # | 內容 | 說明 |
|---|---|---|
| S1 | 新增 `.gitattributes`：`*.csv -text` | CSV 原樣保存，不轉換換行字元，讓不同作業系統 checkout 後的 SHA256 一致。已提交的 CSV 重新提交一次。 |
| S2 | `ocr_results.csv` 新增偵測模型實際輸入尺寸與放大倍率（`det_original_*`、`det_padded*`、`det_input_*`、`det_scale_factor_h／_w`、`det_scale_factor`） | 數值從 PaddleX 縮放前處理的實際輸出記錄（只讀取的記錄器），不自行推算。已用 5 張圖交叉確認：記錄到的縮放後尺寸 = 實際送進偵測模型的張量尺寸。說明見 METRICS.md 第 8 節。<br>實際結果（RUN_20261128_231709）：原圖短邊 < 64 px 共 **19 張**；補邊 1 張（sign_22）；det_scale_factor > 1：40 張、< 1：26 張、= 1：1 張；中位數 1.0435，最小 0.80（sign_28，143×80 → 128×64），最大 2.4615。沒有輸出文字的 10 張中，有 5 張短邊 < 64 px。 |
| S3 | （使用者已確認，見 D14）`det_scale_factor` = 原圖**短邊方向**的縮放比例 | PaddleX 高、寬方向的比例通常不同（各自四捨五入到 32 的倍數），只放一個欄位必須選一個方向；`limit_type = min` 以短邊為基準，所以取短邊方向。兩個方向的原始值另外保留在 `_h`、`_w`。 |
| S4 | （使用者已確認，見 D14）記錄 PaddleX 的「補邊」 | 實測發現：PaddleX 在高 + 寬 < 64 px 時，會先把圖補黑邊到至少 32×32 再縮放（本資料 sign_22，37×17 → 37×32）。這也是研究條件，所以一起記錄。 |
| S5 | OCR 紀錄格式版本 `OCR_RECORD_CODE_VERSION = 2` 加入快取鍵 | 舊的 OCR 快取沒有新欄位，必須重新辨識。 |

### 開發者在停止點 C 自行做的決定（2026-11-29，等待使用者確認）

| # | 決定 | 理由 |
|---|---|---|
| C1 | `sign_roi.csv` 和 manifest 一樣，在每次執行 `main.py` 開始時更新：只新增新圖片的列，既有列不改；SHA256 改變或圖片消失只提醒；`roi_type` 不是 SINGLE／COMPOSITE／空白時提醒 | 和 manifest 規則一致；`roi_type` 是人工欄位，程式不改。SHA256 改變時 ROI 分析如何處理，等實作 `roi_analysis` 時再提出 |
| C2 | 框選工具只放大不縮小（最小 1 倍），顯示用最近鄰放大；倍率 1、1.25、1.5、2、2.5、3、4、5、6、8、10、12、16、20、24、32（放大後最長邊 > 4000 px 的倍率不提供） | 本資料的圖都很小（最大 512 px）；最近鄰放大才看得到每個原始像素的邊界；4000 px 上限避免大圖放太大時記憶體不足 |
| C3 | 新增框：起點、終點所在的原始像素都包含在框內；只點一下不新增框。調整邊緣：邊線對齊到離滑鼠最近的像素邊界 | 自動測試發現「邊緣也用滑鼠所在像素」時，抓住右邊線稍微一動，框就會多 1 px；改成對齊最近邊界後，抓住不動框不變 |
| C4 | `char_index` 從 1 開始，等於框清單順序；「依閱讀順序重新排序」直接使用 `ocr_evaluation.sort_regions()` | 和 OCR 文字排序、Ground Truth 輸入順序同一個規則 |
| C5 | 儲存規則：只替換該圖片的列（其他圖片的順序不變）、保留使用者欄位、先備份；必須填標註者；沒填字的框可以存成 draft（會先詢問），verified 必須填字；`annotator` = 最後新增或修改該框的人 | 第 9.1 節「不可覆蓋其他圖片的資料」；verified 代表確認完成，不能缺字 |
| C6 | 圖片 SHA256 和 CSV 記錄不同時：開啟時警告，儲存時該圖所有框改回 draft；CSV 有無法讀取的列（座標不是整數）時該圖唯讀 | 參考 D2（SHA256 改變 → needs_recheck）；唯讀避免儲存時把無法讀取的列刪掉 |
| C7 | DPI：先試 `SetProcessDpiAwareness(2)`（Per-Monitor），失敗時改用 `SetProcessDPIAware()`；結果與 Tk 每英吋像素顯示在狀態列 | 規格 9.1；Per-Monitor 在多螢幕不同縮放時仍是 1:1 實際像素。實測本機：`SetProcessDpiAwareness(2)` 成功、Tk 每英吋像素 120.1（125%） |
| C8 | 測試模式 `python src/character_annotation.py --test-images ...`，結果寫到 `logs/character_boxes_test.csv`（不進 Git） | Pilot 名單確認前就能做 DPI 測試，而且不會把非 Pilot 圖片寫進正式的 `character_boxes.csv` |
| C9 | 狀態列顯示「本張已開啟 mm:ss」，但不自動存檔 | 規格要求由使用者記錄框選時間；計時只供參考 |
| C10 | 視窗大小最大 1280 × 820，但不超過螢幕；按鈕區固定在右下，視窗不夠高時壓縮的是框清單 | 實際截圖發現原本固定大小時，最下面的按鈕與狀態列被工作列擋住 |

---

## 4. 已知限制與待辦

- OpenCV `ksize=3` 的 Laplacian 核是 `[[2,0,2],[0,-8,0],[2,0,2]]`，對 1 px 交錯的棋盤格紋理反應為 0（測試發現，已寫進指標說明）。
- 本資料多數圖片很小（最小 37×17 px），PaddleOCR 偵測前會把短邊小於 64 px 的圖片放大到 64 px（再四捨五入到 32 的倍數）。這是模型內部縮放，屬於研究條件。
- `image_review.csv` 目前全部是 `pending`，所以正式評估（CER 等）全部是 NA，這是預期結果。
- README.md 在 Phase 4 撰寫（含規格 6.6 的模型選擇說明）。
- Phase 2 其餘：`pilot_images.csv`（名單確認後）、`roi_analysis`（ROI 指標）、字元尺寸統計與 Coverage。
- **直書文字的偵測區域高度是「整欄長度」，不是字高**（停止點 C 發現）：規格 6.5 的 Height = (左邊長 + 右邊長) / 2，直書的一欄文字會得到很大的值
  （例：sign_38「檳榔」兩字直書，`detection_region_height_median` = 133.0 px；同一個框的短邊 = 88.0 px）。
  本資料很多路牌是直書，所以 Detection Region Height（第 10 節探索家族）在橫書與直書之間不能直接比較。目前沒有修改任何定義，待使用者決定 Phase 3 如何處理。
- **小圖的 Laplacian Variance 都偏高**：短邊 < 64 px 的 19 張全部落在 Sharpness 的中、高三分位（沒有任何一張在低三分位）。Sharpness 和圖片大小互相影響，Phase 3 解讀時要注意。
- **可能是同一塊實體路牌、但 group_id 不同的圖片**（只是目視發現，程式不改分組，請使用者依 D13 判斷）：
  sign_24 與 sign_29（都是「禁止15噸以上 大貨車左轉」）；sign_35、sign_58、sign_65（都是「大型車併行 機車嚴禁」）。

---

## 5. 停止點紀錄

### 停止點 A（2026-11-28）
- Commit `f7d1083`：骨架、`.gitignore`、`settings.py`、`requirements.txt` 初版、`scripts/import_raw_images.py`、67 張原始圖片。
- 67/67 SHA256 一致；來源 `C:\roadocr\test_images` 未被修改。

### 停止點 B（2026-11-28）

**環境**：Python 3.12.4、paddlepaddle 3.2.0（CPU）、paddleocr 3.7.0、paddlex 3.7.2、opencv-contrib-python 4.10.0.84（唯一的 OpenCV）。
`paddle.utils.run_check()` 通過（CPU）。

**程式 Commit**：`6d3337f`（核心模組、測試、文件）→ `7ca987e`（空字串區域）→ `a089968`（摘要說明文字；同時刪除 2 個已不需要的 `.gitkeep`）→ `e38295d`（Run ID 不重複）。

**測試**：82 個單元測試全部通過。

**正式執行**：`python src/main.py --stage all`，Run ID `RUN_20261128_230844`，程式 Commit `e38295d`，執行時程式碼沒有未提交修改。
執行前先刪除整個 `results/`，所以這次也驗證了「刪除 results/ 後可完全重新產生」。

| 項目 | 結果 |
|---|---|
| 全圖指標 | 67 / 67 成功；5 張短邊 < 32 px（sign_16、19、22、56、64）的 Local Contrast 與 FFT 共 6 個指標為 NA，其餘沒有 NA |
| OCR | 67 / 67 執行成功，0 失敗；其中 10 張沒有輸出文字（sign_02、04、05、16、19、22、28、29、57、58） |
| 文字區域 | 共 176 個；每張中位數 2、最多 12；5 個空字串區域 |
| 偵測區域高度（每張中位數） | 57 張有值：中位數 43.2 px（最小 10.0、最大 329.3）；10 張沒有文字區域 → NA |
| 平均 region confidence | 0.7896（57 張有文字區域的圖片） |
| OCR 時間（CPU，不含載入與 warm-up） | 平均 0.286 秒、中位數 0.249 秒（最小 0.029、最大 1.036）。三次完整執行的平均分別是 0.231／0.207／0.286 秒（最多相差約 38%），**OCR 時間會隨電腦當下負載變動，跨次執行比較要謹慎** |
| 重現性 | 三次完整執行：67 張的 OCR 文字、分數、多邊形完全相同；全部影像指標完全相同 |
| 正式評估 | 0 張 verified → CER 等全部 NA（預期結果，等待人工審核） |
| 與之前 GPU 實驗比較（`C:\roadocr\test_output_mobile_v5`，只有 22 張） | **比較條件不明，不可引用**（見第 6 節）。僅供開發參考：22 張中 20 張文字相同、2 張不同（sign_06、sign_13） |
| 產生的人工資料檔 | `image_manifest.csv`（67 列，group_id = image_id）、`image_review.csv`（67 列，全部 pending） |

### 停止點 C（2026-11-29，Phase 2 第一部分）

**Commit**：`66dec9c`（使用者修改的 manifest group_id）→ `39cd48d`（D13、D14、METRICS.md 第 9 節）→ `14de860`（sign_roi.csv）→ `16749c4`（逐字框選工具、測試、USER_GUIDE、本節）。
**Push**：尚未 Push（本機 main 領先 origin/main；Push 由使用者執行）。

| 項目 | 結果 |
|---|---|
| manifest 檢查 | `git diff` 只有 3 列的 `group_id` 改變；BOM、CRLF、其他欄位逐位元組相同 → 已提交 |
| `sign_roi.csv` | 67 列，`roi_type` 全部空白（等使用者填寫）；SHA256 與 manifest 67/67 一致 |
| 辨識輸入尺寸 | 從已安裝的 `PP-OCRv5_mobile_rec/inference.yml` 與執行中的 paddlex 物件讀出：`[3, 48, 320]`，寫入 METRICS.md 第 9 節 |
| 逐字框選工具 | `src/character_annotation.py`；`--stage character_tool` 在 `pilot_images.csv` 不存在時提示並結束（實測） |
| 測試 | 107 個單元測試全部通過（新增 `test_sign_roi.py` 4 個、`test_character_annotation.py` 19 個） |
| 座標測試 | 16 種內建倍率 + 6 種任意非整數倍率 × 6 種圖片尺寸：顯示與點擊使用同一公式（每個螢幕像素逐一比對）、像素中心來回誤差 0、框邊線誤差 ≤ 1 px（線內側為 0）、拖曳結果與原框完全相同 |
| Tkinter 實測 | 在真的 Tk 視窗、真實圖片（sign_30.png）上以模擬滑鼠事件，於 1、1.25、2.5、8、16、24 倍（含捲動畫面）畫框、拖曳邊緣、儲存、切換圖片再讀回，座標完全相同 |
| DPI | 本機（125%）：`SetProcessDpiAwareness(2)` 成功，Tk 每英吋像素 120.1；已截圖確認畫面完整。**100%、150% 尚未實測（需使用者依 USER_GUIDE 6.5 測試）** |

#### Pilot 候選名單（17 張，等待使用者確認）

選擇方式：
1. 依原圖短邊分兩層：短邊 < 64 px（共 19 張）選 8 張、≥ 64 px（共 48 張）選 9 張。
2. 每層內涵蓋全圖 Sharpness 的三分位（67 張的切點：3367.5、11809.7）與不同的文字大小。
   - 文字大小同時看 `detection_region_height_median` 與「有文字區域的偵測框短邊中位數」（因為直書文字的 height 是整欄長度，見第 4 節）。短邊中位數只用於挑選，不是正式指標。
3. 每個 group 最多一張；第 4 節列出的「可能同一塊路牌」也各最多一張。
4. 包含 OCR 沒有輸出文字的圖片（3 張），以及 OCR 有錯字、完全正確的圖片；橫書與直書都有。
5. 目視確認每張都看得到字形（排除 sign_04：反光，看不到路牌文字；sign_22、sign_19：字形完全糊成色塊）。

| # | image_id | 尺寸（寬×高） | 短邊 | Sharpness（三分位） | 偵測區域高度中位數 | 偵測框短邊中位數 | OCR 輸出 | 中文／數字約幾個字 | 選入理由 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | sign_01.png | 55×100 | 55 | 10180.7（中） | 64.9 | 26.1 | 岔路 | 2 | 小圖、直書、OCR 正確 |
| 2 | sign_10.png | 48×212 | 48 | 9036.2（中） | 58.5 | 17.5 | 中｜央路 | 3 | 窄長直書、OCR 正確 |
| 3 | sign_56.png | 85×27 | 27 | 5078.9（中） | 19.0 | 19.0 | 削方道路缩减 | 6 | 短邊 < 32 px、OCR 有錯字 |
| 4 | sign_29.png | 96×41 | 41 | 6271.7（中） | NA | NA | （無） | 12 | 低對比、OCR 沒有輸出 |
| 5 | sign_64.png | 26×62 | 26 | 13110.7（高） | 40.3 | 10.5 | 工速限 | 4 | 最窄的圖（26 px）、OCR 漏字 |
| 6 | sign_16.png | 50×30 | 30 | 22805.6（高） | NA | NA | （無） | 3（＋英文） | 極小、OCR 沒有輸出（group sign_16，與 sign_17 同組） |
| 7 | sign_15.png | 97×42 | 42 | 23515.4（高） | 17.8 | 17.8 | 特殊时相甄话｜依难验行融 | 11 | 小字、OCR 多個錯字 |
| 8 | sign_14.png | 87×57 | 57 | 27441.4（高） | 18.6 | 18.6 | 南安路三段 | 5（＋英文） | 小圖但 OCR 正確 |
| 9 | sign_38.png | 102×140 | 102 | 1076.0（低） | 133.0 | 88.0 | 横榔 | 2 | 大字、模糊、OCR 1 個錯字 |
| 10 | sign_40.png | 85×162 | 85 | 1010.8（低） | 73.9 | 22.2 | 重2零以｜福 | 10 | 模糊、OCR 幾乎全錯（conf 0.264） |
| 11 | sign_32.png | 267×65 | 65 | 1478.3（低） | 27.8 | 27.8 | 新北市客家文化园區｜… | 9（＋英文） | 短邊 65（接近 64 分界）、橫書長字串 |
| 12 | sign_30.png | 150×97 | 97 | 1341.0（低） | 16.0 | 16.0 | 大德路｜Dode｜Rd | 3（＋英文） | 小字、中文正確但英文錯 |
| 13 | sign_05.png | 117×100 | 100 | 3526.7（中） | NA | NA | （無） | 2（＋英文） | 淡色低對比、OCR 沒有輸出 |
| 14 | sign_03.png | 117×103 | 103 | 7174.9（中） | 19.0 | 19.0 | 卓蘭奉天宫｜FaT | 5（＋英文） | 小字、繁簡字形差異（宮／宫） |
| 15 | sign_62.png | 110×172 | 110 | 7184.6（中） | 28.0 | 28.0 | 請｜前方道路缩｜明小心行｜馬史｜减 | 11 | 雙欄直書、OCR 部分錯誤 |
| 16 | sign_60.png | 67×88 | 67 | 14299.7（高） | 85.8 | 38.1 | 注意大車 | 4 | 大字、短邊 67（接近 64 分界）、OCR 正確 |
| 17 | sign_55.png | 212×117 | 117 | 30579.6（高） | 20.5 | 20.5 | 蘆竹市區｜Central Luzhu｜大華｜Dahua | 6（＋英文） | 清晰、中英混合、OCR 正確 |

- 涵蓋：短邊 < 64 px 8 張、≥ 64 px 9 張；Sharpness 低 4、中 7、高 6；17 個不同 group。
- **限制**：短邊 < 64 px 的圖沒有任何一張在 Sharpness 低三分位，所以「小圖 + 低 Sharpness」這個組合無法涵蓋。
- 工作量估計：中文與數字約 98 個框；若英文字母也要逐字框選，約再增加 80 個（大多很小）。
- 備選（若要替換）：sign_24（與 sign_29 同文字、較清晰、OCR 正確）、sign_27（類似 sign_30）、sign_48（直書 4 字、OCR 完全正確）、sign_09（sign_08 同組的大圖）。

---

## 6. 之前的 GPU 實驗（`C:\roadocr\test_output_mobile_v5`）：比較條件不明，不可引用

調查日期：2026-11-28。只讀取，沒有修改任何舊檔案或舊環境。

| 項目 | 找到的證據 | 能否確認 |
|---|---|---|
| 模型 | 輸出 JSON 沒有記錄模型名稱（只有 `model_settings`、`text_det_params` 等）。資料夾名稱是 `mobile_v5`；`PP-OCRv5_mobile_det／rec` 模型檔是 2026-11-22 15:55:36～40 第一次下載，與資料夾建立時間 15:55:42 吻合。但資料夾內 45 個檔案的修改時間全部是 16:17:32，晚於 PP-OCRv6 tiny 模型下載（15:59）與 `test_output_tiny_v6` 建立（16:01）；當時跑的設定無法得知。腳本 `C:\roadocr\test_signs.py` 在 16:26 又被修改過，目前內容是 PP-OCRv6 tiny，PP-OCRv5 mobile 的設定被註解掉（該設定含 `lang="chinese_cht"`，指定模型名稱時 PaddleOCR 會忽略 lang） | **無法確認** |
| PaddleOCR／PaddleX／PaddlePaddle 版本 | 舊環境 `C:\roadocr\.venv` 目前是 paddleocr 3.7.0、paddlex 3.7.2、paddlepaddle-gpu 3.3.1（安裝於 2026-10-31，之後沒有變動），但無法證明那次實驗就是用這個環境執行 | **無法確認** |
| 裝置 | 腳本的每一組設定都寫 `device="gpu:0"`，舊環境裝的是 GPU 版 PaddlePaddle；同上，無法證明當時執行的設定 | **無法確認** |
| 參數 | 輸出 JSON 記錄的偵測參數：limit_side_len 64、limit_type min、thresh 0.3、max_side_limit 4000、box_thresh 0.6、unclip_ratio 1.5、text_rec_score_thresh 0.0（和本專案相同） | 可確認（只限參數） |

**結論：比較條件不明，不可引用。** 本專案任何報告都不使用這批舊結果作為比較依據。
