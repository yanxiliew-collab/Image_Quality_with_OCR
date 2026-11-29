# 程式碼導覽（CODE_TOUR.md）

給**第一次讀這個專案程式碼**的人。先看 README.md 知道專案在做什麼，再用這份文件決定「先讀哪裡、哪裡可以先跳過」。

- 行數與行號是 2026-11-29（Phase 4）的版本，之後修改程式可能會變；**用函式名稱搜尋為準**（VS Code：`Ctrl + Shift + F`）。
- 每個函式都有繁體中文 docstring（函式開頭的說明文字），寫了用途、輸入與輸出；先讀 docstring，再讀程式本體。

## 0. 名詞解釋

| 名詞 | 中文解釋 |
|---|---|
| 模組（module） | 一個 `.py` 檔案 |
| 函式（function） | 用 `def` 定義、可以重複呼叫的一段程式 |
| 階段（stage） | `main.py --stage` 後面接的名稱，例如 `ocr`、`evaluation`；每個階段對應一個 `run_*` 函式 |
| 入口函式 | 每個模組中被 `main.py` 呼叫的那一個函式（名稱都是 `run_*`） |
| docstring | 函式開頭用三個引號包起來的說明文字 |
| 快取（cache） | 算過的結果存起來，輸入沒變時直接使用 |
| 防呆 | 偵測到不合理的輸入或狀態時停止或警告，避免產生錯誤結果 |
| CSV、Ground Truth、CER、ROI、Pilot、SHA256 | 見 USER_GUIDE.md 第 0 節 |
| Spearman、BH、Q 值 | 見 USER_GUIDE.md 第 0 節 |

---

## 1. 資料流程圖

```text
                         ┌──────────────────────────────────────────────┐
  每次執行 main.py 開始時 │ manifest.update_manifest()                   │──► data/annotations/image_manifest.csv（新增新圖片的列）
  （任何階段都會先做）     │ sign_roi.update_sign_roi()                   │──► data/annotations/sign_roi.csv（新增新圖片的列）
                         └──────────────────────────────────────────────┘

 data/raw_images/（原始圖片，唯一來源；所有模組都用 image_io.read_image() 讀）
   │
   ├─[image_analysis]  image_metrics.py ──────► results/csv/image_metrics.csv、metrics_dictionary.csv
   │
   ├─[ocr]             ocr_engine.py ─────────► results/csv/ocr_results.csv（+ ocr_json/、visualizations/，不進 Git）
   │
   ├─[ground_truth]    ground_truth.py ───────► data/annotations/image_review.csv（新增列；Vision API 預設 off）
   │                                             ▲ 使用者人工填寫：Ground Truth、可讀性、verified
   │
   ├─[roi_analysis]    roi_analysis.py ───────► results/csv/roi_metrics.csv
   │                     讀 sign_roi.csv（使用者填 roi_type、text_direction）
   │
   └─[auto_boxes]      auto_character_boxes.py ► data/annotations/character_boxes.csv（只產生 draft；不在 all 裡）
     [character_tool]  character_annotation.py ► data/annotations/character_boxes.csv（使用者逐框檢查 → verified）
                         讀 pilot_images.csv、image_review.csv、sign_roi.csv

 [evaluation]
   ocr_evaluation.py   image_review.csv + ocr_results.csv ──► ocr_evaluation_verified.csv、ocr_evaluation_ai_pseudo.csv、dataset_summary.csv
   character_stats.py  character_boxes.csv + pilot_images.csv + image_review.csv ──► character_stats.csv
   auto_box_review.py  character_boxes.csv ──► auto_box_review_boxes.csv、auto_box_review_summary.csv

 [correlation]
   correlation.py      image_metrics + roi_metrics + ocr_results + ocr_evaluation_verified + character_stats
                       + image_review + image_manifest（group_id）
                         ──► analysis_dataset.csv（每張圖片一列）
                         ──► analysis_a_readability.csv、correlation_results.csv、cer_by_group.csv、
                             detection_failure.csv、unrotated_short_vertical_regions.csv、power_reference.csv
                         ──► results/charts/*.png

 [report]
   report.py           ──► results/reports/per_image/<image_id>.md、dataset_summary.md
   analysis_report.py  ──► results/reports/readability_analysis.md、correlation_analysis.md

 每次執行結束：run_info.py ──► results/run_info.txt（附加 Run ID、Git Commit、版本、模型、參數、資料集雜湊）
 任何錯誤：file_utils.log_error() ──► results/csv/error_log.csv
```

`--stage all` = image_analysis → ocr → ground_truth → roi_analysis → evaluation → correlation → report（不含 auto_boxes、character_tool）。

---

## 2. `src/` 每個檔案

標記：**必讀** = 了解研究結果怎麼算出來一定要讀；**選讀** = 需要時再讀；**可略過** = 第一次可以完全跳過。

| 檔案 | 行數 | 用途（一句話） | 標記 |
|---|---|---|---|
| `main.py` | 161 | 命令列入口：依 `--stage` 呼叫各模組的 `run_*` 函式 | **必讀** |
| `image_io.py` | 333 | 全專案唯一的讀圖方式（中文路徑、EXIF 轉正、轉成 8-bit BGR、SHA256） | **必讀** |
| `image_metrics.py` | 997 | 影像品質指標（色彩、亮度對比、Sharpness、雜訊、FFT）；後半約 350 行是指標說明表的文字 | **必讀**（前 450 行） |
| `ocr_engine.py` | 841 | 建立 PP-OCRv5 Mobile、逐張辨識、整理結果、計算偵測框尺寸 | **必讀**（研究條件紀錄的部分可先跳過，見第 5 節） |
| `ocr_evaluation.py` | 809 | OCR 文字排序、正規化、Levenshtein、CER 等指標、Micro／Macro 摘要 | **必讀** |
| `correlation.py` | 1680 | 分析 A、分析 B（Spearman 等）、BH 校正、文字方向／旋轉／偵測失敗描述、檢定力、圖表 | **必讀**（前 1000 行；畫圖部分選讀） |
| `ground_truth.py` | 568 | `image_review.csv` 的合併規則（不改人工欄位）；Vision API（預設關閉） | 選讀（合併規則）；Vision API 可略過 |
| `roi_analysis.py` | 213 | ROI 指標（本專案 ROI = 整張圖，所以數值等於全圖指標） | 選讀 |
| `character_stats.py` | 403 | Pilot 字元框的尺寸統計（中文字／數字／`?` 分組）與 Coverage | 選讀 |
| `report.py` | 629 | 每張圖片報告與資料集摘要（把 CSV 轉成 Markdown 文字） | 選讀 |
| `analysis_report.py` | 1150 | Phase 3 兩份分析報告的文字（結論段落從 CSV 讀數字） | 選讀 |
| `file_utils.py` | 316 | 共用工具：CSV 讀寫規則、人工 CSV 備份、JSON、雜湊、錯誤紀錄 | 選讀 |
| `manifest.py` | 105 | 維護 `image_manifest.csv`：只新增新圖片的列 | 選讀 |
| `sign_roi.py` | 155 | 維護 `sign_roi.csv`：只新增新圖片的列、檢查標記值 | 選讀 |
| `auto_box_review.py` | 276 | 自動字元框與最終 verified 框的差異（IoU、寬高差） | 可略過 |
| `run_info.py` | 260 | Run ID 與 `run_info.txt` 的環境紀錄 | 可略過 |
| `auto_character_boxes.py` | 1651 | 字元框自動草稿（傳統影像處理）；只產生 draft，統計只用使用者 verified 的框 | 可略過 |
| `character_annotation.py` | 1844 | Tkinter 逐字框選工具（視窗、滑鼠操作、儲存） | 可略過（要改框選工具時才讀） |

其他檔案：

| 檔案 | 行數 | 用途 | 標記 |
|---|---|---|---|
| `config/settings.py` | 334 | 所有路徑與參數（沒有函式，只有常數），分 10 節 | **必讀**（第 1、4、5、10 節） |
| `scripts/import_raw_images.py` | 428 | 第一次匯入原始圖片、比對 SHA256、LFS 判斷（已完成，不需要再執行） | 可略過 |
| `tests/test_*.py` | — | pytest 單元測試；每個模組一個測試檔，是「這個函式該怎麼用」的最好範例 | 選讀 |

---

## 3. 建議閱讀順序

每一步列出最值得看的 1～3 個函式（`檔案:行號`）。

| 步驟 | 讀什麼 | 最值得看的函式 | 讀完你會知道 |
|---|---|---|---|
| 1 | `src/main.py` | `main`（112）、`run_one_stage`（54） | 有哪些階段、`all` 包含哪些、每個階段呼叫哪個模組 |
| 2 | `config/settings.py` 第 1、4、5、10 節 | （常數）`RAW_IMAGES_DIR`、`OCR_TEXT_DETECTION_MODEL_NAME`、`OCR_TEXT_DET_LIMIT_SIDE_LEN`、`CORRELATION_MIN_SAMPLE_SIZE` | 檔案放在哪、OCR 用什麼模型與參數、統計的 N 門檻 |
| 3 | `src/image_io.py` | `read_image`（261）、`convert_to_8bit_bgr`（195）、`list_images`（64） | 圖片怎麼讀進來、`image_id` 怎麼來、為什麼所有模組用同一個讀圖函式 |
| 4 | `src/image_metrics.py` | `compute_quality_metrics`（385）、`compute_sharpness_metrics`（258）、`compute_noise_metrics`（285） | 每個品質指標的實際公式（對照 METRICS.md） |
| 5 | `src/ocr_engine.py` | `create_ocr_engine`（166）、`run_ocr`（705）、`compute_region_size`（475） | OCR 怎麼呼叫、怎麼確認模型是 v5 mobile、偵測框尺寸怎麼算 |
| 6 | `src/ground_truth.py` | `merge_review_rows`（106）、`build_new_review_row`（85） | 程式怎麼保護人工欄位（新圖片、SHA256 改變、圖片消失的處理） |
| 7 | `src/ocr_evaluation.py` | `sort_regions`（112）、`levenshtein_alignment`（211）、`compute_text_metrics`（320） | OCR 文字怎麼排序、S／D／I 怎麼算、CER 與 Hit Rate 的公式；再看 `evaluate_one_image`（443）的分類規則與 `build_dataset_summary`（605）的 Micro／Macro |
| 8 | `src/roi_analysis.py`、`src/character_stats.py` | `analyze_one_roi`（91）、`build_character_stats_row`（223）、`classify_box_text`（136） | ROI 指標、字元尺寸與 Coverage 怎麼算 |
| 9 | `src/correlation.py` | `build_analysis_dataset`（264）、`compute_correlation`（600）、`benjamini_hochberg`（503） | 分析資料表怎麼組成、相關係數與 Q 值怎麼算；再看 `run_correlation_families`（792）了解有哪些家族與樣本範圍 |
| 10 | `src/analysis_report.py`、`src/report.py` | `build_conclusion_lines`（579）、`build_per_image_report`（104） | 報告中的數字和文字從哪裡來 |

讀的時候可以搭配：
- 打開 `results/csv/analysis_dataset.csv`（每張圖片一列），對照 `correlation.py` 看每個欄位怎麼來。
- 打開 `tests/test_ocr_evaluation.py`，看 `levenshtein_alignment` 在各種例子（完全相同、只有插入、只有刪除……）的預期結果。

---

## 4. 核心計算在哪裡

| 計算 | 檔案 | 函式 | 說明文件 |
|---|---|---|---|
| 讀圖、EXIF 轉正 | `image_io.py` | `read_image`、`apply_exif_orientation` | METRICS.md 第 1 節 |
| 灰階／Alpha／16-bit 轉 8-bit BGR | `image_io.py` | `convert_to_8bit_bgr` | METRICS.md 第 2 節 |
| 圖片 SHA256 | `image_io.py` | `compute_image_sha256` | — |
| RGB、HSV（Hue 環狀平均）、Lab | `image_metrics.py` | `compute_color_metrics` | METRICS.md 第 3 節 |
| Brightness、Gray Std、P5／P95、Dynamic Range | `image_metrics.py` | `compute_brightness_contrast` | METRICS.md 第 4 節 |
| Local Contrast（16×16 區塊） | `image_metrics.py` | `compute_local_contrast` | METRICS.md 第 4 節 |
| **Laplacian Variance（Sharpness）**、Tenengrad、Edge Density（Canny） | `image_metrics.py` | `compute_sharpness_metrics` | METRICS.md 第 5 節 |
| Noise Estimate（MAD / 0.6745）、SNR | `image_metrics.py` | `compute_noise_metrics` | METRICS.md 第 6 節 |
| FFT（Hann Window、High Frequency Ratio、Spectral Centroid） | `image_metrics.py` | `compute_fft_metrics` | METRICS.md 第 7 節 |
| 32 px 規則（Local Contrast、FFT 填 NA） | `image_metrics.py` | `compute_quality_metrics` | METRICS.md 第 1 節 |
| ROI 範圍（= 整張圖）與裁切 | `roi_analysis.py` | `get_roi_box`、`crop_roi` | METRICS.md 第 11 節 |
| 建立 OCR、確認模型是 v5 mobile | `ocr_engine.py` | `create_ocr_engine`、`read_model_name_from_dir` | OCR_GUIDE.md 第 1 節 |
| 整理 OCR 結果（文字、分數、多邊形） | `ocr_engine.py` | `parse_ocr_result` | OCR_GUIDE.md 第 4 節 |
| 偵測框寬、高、面積（Shoelace）、短邊 | `ocr_engine.py` | `compute_region_size`、`polygon_area`、`summarize_region_sizes` | OCR_GUIDE.md 第 5 節 |
| OCR 文字排序（分行、由上到下、由左到右） | `ocr_evaluation.py` | `is_same_line`、`sort_regions` | 規格 8.1 |
| 正規化（NFKC、去空白） | `ocr_evaluation.py` | `normalize_text` | 規格 8.2 |
| **Levenshtein 與 S／D／I 回溯** | `ocr_evaluation.py` | `levenshtein_alignment` | 規格 8.3 |
| **CER**、Hit Count／Hit Rate、Exact Match | `ocr_evaluation.py` | `compute_text_metrics` | 規格 8.3 |
| Unordered Hit Rate | `ocr_evaluation.py` | `compute_unordered_hit_rate` | 規格 8.3 |
| 可讀性分類的處理（PARTIAL、UNREADABLE 填 NA 等） | `ocr_evaluation.py` | `evaluate_one_image` | 規格 8.4、D5、D31 |
| Micro／Macro CER | `ocr_evaluation.py` | `build_dataset_summary` | 規格 8.5 |
| 字元分類（中文字／數字／`?`／其他） | `character_stats.py` | `classify_box_text`、`is_chinese_character` | METRICS.md 第 12 節 |
| 字元尺寸統計、Coverage | `character_stats.py` | `summarize_boxes`、`build_character_stats_row` | METRICS.md 第 12 節 |
| IoU、自動框修正量 | `auto_box_review.py` | `compute_iou`、`compare_auto_and_final` | METRICS.md 第 14 節 |
| 分析樣本（分析 A、分析 B、SINGLE） | `correlation.py` | `select_analysis_a_sample`、`select_analysis_b_sample`、`matches_scope` | 規格 10.1、10.2、D32 |
| n、Median、Q1、Q3 | `correlation.py` | `describe_values` | P8 |
| **Spearman**、Pearson、Point-Biserial（scipy）與 N < 5、沒有變異的 NA 規則 | `correlation.py` | `compute_correlation` | 規格 10.2 |
| **BH 校正**（Q 值） | `correlation.py` | `benjamini_hochberg`、`apply_bh_to_family` | 規格 10.2、P1 |
| group 中位數分析 | `correlation.py` | `group_analysis_status`、`build_group_median_records` | P5 |
| CER 依文字方向、旋轉分組 | `correlation.py` | `classify_rotation`、`build_cer_group_row` | D20、D23 |
| 偵測失敗描述 | `correlation.py` | `build_detection_failure_row` | P15 |
| 檢定力 | `correlation.py` | `approximate_spearman_power`、`required_sample_size` | P16 |
| 畫布座標 ↔ 原始像素座標（框選工具） | `character_annotation.py` | `display_to_pixel`、`drag_to_pixel_box`、`pixel_box_to_display` | USER_GUIDE.md 第 6.4 節 |
| 字元框自動草稿 | `auto_character_boxes.py` | `generate_boxes`、`compute_text_strength`、`align_segments_to_slots` | METRICS.md 第 13 節 |
| Run ID、資料集雜湊 | `run_info.py` | `make_unique_run_id`、`compute_dataset_hash` | — |

---

## 5. 第一次讀可以先跳過的程式碼（防呆、紀錄、備份）

這些程式碼很重要（保護資料、讓結果可以追溯），但**不影響數值怎麼算**。第一次讀先跳過，知道「它們存在」就好。

### 5.1 防呆（偵測到問題就停止或警告）

| 位置 | 做什麼 |
|---|---|
| `ocr_engine.check_applied_parameters` | 實際使用的 OCR 參數和 `settings.py` 不同就整批停止 |
| `ocr_engine.create_ocr_engine` 的後半、`read_model_name_from_dir` | 載入的模型不是 PP-OCRv5 mobile det／rec 就停止 |
| `ocr_engine.build_det_input_fields` 中的檢查 | PaddleX 讀到的原圖尺寸和 `image_io` 不同就停止 |
| `ocr_evaluation.has_uncertain_marker`、`has_unknown_length_marker` | CLEAR 的 Ground Truth 含 `?` 或 `*` 時不計算並警告（D31） |
| `character_stats.is_coverage_over_100` | Coverage > 100% 時警告（D24） |
| `ground_truth.find_invalid_values`、`sign_roi.find_invalid_values` | 人工欄位填了不認得的值時提醒（不自動修改） |
| `file_utils.read_csv_rows` | CSV 不是 UTF-8（例如 Excel 存成 Big5）時停止並提示，不猜編碼 |
| `image_io.write_image` 開頭 | 禁止寫入 `data/raw_images/`（原始圖片永遠不修改） |
| `main.main` 中的 `except` | 某個階段發生無法繼續的錯誤時，記錄後停止後續階段 |
| `character_annotation.validate_box`、`fill_annotator_on_save` | 框選工具儲存前檢查座標、補上標註者 |
| `ground_truth.ask_user_confirmation` | Vision API 送出前要求輸入 YES |

### 5.2 紀錄（讓結果可以追溯，不影響數值）

| 位置 | 做什麼 |
|---|---|
| `run_info.py` 整個檔案 | Run ID、Git Commit、套件版本、模型、參數、資料集雜湊、人工 CSV 的 SHA256 |
| `ocr_engine.install_det_input_recorder`、`build_det_input_fields` | 記錄偵測模型實際輸入尺寸與放大倍率（D14） |
| `ocr_engine.install_rec_rotation_recorder`、`clear_rotation_record`、`attach_rotation_to_regions`、`count_rotated_regions` | 記錄辨識前是否旋轉 90 度（D18） |
| `ocr_engine.save_visualization` | 畫出偵測框的圖，只供人工檢查 |
| `file_utils.log_error`、`ensure_error_log_exists` | 錯誤寫入 `error_log.csv` |
| `ground_truth.append_vision_log` | Vision API 送出紀錄（隱私稽核） |
| `image_metrics.build_metric_dictionary`（約 350 行） | 每個指標的中文說明表（文字，不是計算） |
| 各模組的 `print(...)` | 終端機進度與摘要 |

### 5.3 備份與快取

| 位置 | 做什麼 |
|---|---|
| `file_utils.backup_file`、`write_human_csv` | 寫入人工 CSV 前先複製到 `data/annotations/backup/` |
| `image_metrics.make_cache_key`、`get_metric_parameters`、`analyze_one_image` 的快取部分 | 影像指標快取 |
| `ocr_engine.make_cache_key`、`get_ocr_parameters`、`get_ocr_versions`、`run_ocr` 的快取部分 | OCR 快取（圖片 SHA256 + 參數 + 版本） |
| `ground_truth.run_vision_api` 的快取部分 | Vision API 快取 |
| `character_annotation.replace_image_rows`、`save_image_boxes` | 只替換這張圖的列，不覆蓋其他圖片 |

### 5.4 整個檔案都可以先跳過

- `auto_character_boxes.py`：只產生草稿，研究結果只用使用者 verified 的框。
- `character_annotation.py`：框選工具的視窗程式（`CharacterAnnotationApp` 類別約 850 行）；只有要改工具時才讀。
- `correlation.py` 第 1240 行之後（`setup_matplotlib`～`draw_all_charts`）：畫圖。
- `ground_truth.py` 的 Vision API 部分（`build_vision_prompt`～`run_vision_api`）：預設關閉。
- `scripts/import_raw_images.py`：第一次匯入已完成。
