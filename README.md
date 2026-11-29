# Image_Quality_with_OCR

道路路牌圖片品質分析與 PP-OCRv5 Mobile 辨識評估系統

> 第一版（Phase 1～4）已完成。原始開發規格是 [docs/DEVELOPMENT_SPEC.md](docs/DEVELOPMENT_SPEC.md)；
> 開發過程中使用者確認過的決定記錄在 [docs/PROGRESS.md](docs/PROGRESS.md)，**兩者不同時以 PROGRESS.md 為準**（第 12 節摘要）。

## 目錄

1. [專案簡介](#1-專案簡介)
2. [研究問題](#2-研究問題)
3. [主要研究結果（摘要）](#3-主要研究結果摘要)
4. [模型選擇說明](#4-模型選擇說明)
5. [架構](#5-架構)
6. [安裝](#6-安裝)
7. [執行方式](#7-執行方式)
8. [輸出檔說明](#8-輸出檔說明)
9. [哪些檔案進 Git](#9-哪些檔案進-git)
10. [Ground Truth 與字元框選流程](#10-ground-truth-與字元框選流程)
11. [新增資料的流程](#11-新增資料的流程)
12. [與原規格不同的決定（PROGRESS.md 摘要）](#12-與原規格不同的決定progressmd-摘要)
13. [限制](#13-限制)
14. [文件索引](#14-文件索引)

---

## 1. 專案簡介

本專案分析 **67 張從行車影片截出的道路路牌裁切圖**（PNG，共約 2.1 MB，放在 `data/raw_images/`），做三件事：

1. **計算影像品質指標**：亮度、對比、清晰度（Sharpness）、雜訊、頻譜等（說明見 [docs/METRICS.md](docs/METRICS.md)）。
2. **用固定的 OCR（Optical Character Recognition，光學文字辨識）模型辨識路牌文字**：PP-OCRv5 Mobile（百度 PaddleOCR 的輕量版模型），
   並和使用者人工確認過的正確答案 **Ground Truth（人工確認的正確答案）** 比較，計算 **CER（Character Error Rate，字元錯誤率）** 等指標。
3. **統計分析**：影像品質、文字大小與 OCR 正確率、人類可讀性之間的關係（只描述相關，不推論因果）。

設計原則（規格第 0 節）：
- **保護原始資料**：原始圖片永遠不修改；人工填寫的 CSV 程式只新增列、不改人工欄位，寫入前先備份。
- **數據可信度優先**：不能計算的值填 `NA`（Not Available，無法計算），不補 0、不編造門檻。
- **OCR 前不做任何影像增強**（不放大、不銳化、不裁切後再 OCR）；只有 PaddleOCR 模型內部必要的縮放。
- **程式碼以 Python 初學者能讀懂為優先**：每個函式都有繁體中文說明。

本專案**不做**（規格第 1 節）：YOLO 訓練、即時影片 OCR、OCR 前影像增強、PP-OCRv6 或其他模型比較、OCR 分段計時、多變量迴歸或機器學習預測模型。
（原規格的「不做自動中文字分割」已由 PROGRESS.md D25 修改，見第 12 節。）

---

## 2. 研究問題

1. 這張圖片（全圖與路牌區域）的品質如何？
2. 圖片裡的文字有多大（像素）？
3. PP-OCRv5 Mobile 能不能正確辨識？
4. 影像品質、文字像素大小與 OCR 正確率、人類可讀性之間有什麼關係？

---

## 3. 主要研究結果（摘要）

> 以下數字來自 `results/reports/correlation_analysis.md`（分析 B）、`readability_analysis.md`（分析 A）與 `dataset_summary.md`，
> 詳細表格與圖表請看原報告。**全部只是描述相關，不代表因果**；樣本小（主要樣本 40 張），所有結果都應視為初步描述。

### 3.1 資料與整體 OCR 表現

| 項目 | 結果 |
|---|---|
| 圖片 | 67 張，全部由使用者審核為 verified（已確認）：CLEAR（全部文字都能確定）45、PARTIAL（部分字無法確定）19、UNREADABLE（沒有字能可靠辨識）3 |
| 路牌類型 | SINGLE（單一路牌）57、COMPOSITE（多個分開的路牌）10；文字方向 H（橫書）29、V（直書）31、MIXED（兩者都有）7 |
| OCR 執行 | 67／67 成功，0 失敗；其中 10 張沒有輸出任何文字（沒有偵測到文字區域） |
| 正式評估（CLEAR 45 張，含 COMPOSITE） | Micro CER（全部錯誤字數 ÷ 全部正確字數）34.31%、Macro CER（每張 CER 的平均）31.64%；Character Hit Rate（字元命中率）72.04%；完全正確 10／45 張（22.2%） |
| 主要樣本（CLEAR 且 SINGLE，40 張） | Micro CER 31.44%、Macro CER 30.44%、CER 中位數 20.71% |
| OCR 時間（CPU，不含模型載入） | 平均 0.238 秒／張；**時間會隨電腦當下負載變動**（Phase 4 重現性檢查在同一台電腦量到 0.374 秒），跨次比較要謹慎 |

### 3.2 結論（用詞依 correlation_analysis.md 第 1 節）

1. **影像品質指標與 CER 的相關都很弱**：主要家族 3 組 ROI 指標（Sharpness、Local Contrast、Noise Estimate）的 Spearman ρ（等級相關係數）介於 −0.287～−0.091，
   BH（Benjamini–Hochberg，多重比較校正）Q 值介於 0.241～0.578；主要樣本所有家族（23 組）的 Q 最小 0.079，係數絕對值最大的是全圖 Brightness（亮度）× CER（−0.361）。都沒有達到常見參考值 0.05。
   - **未達顯著代表「本樣本未能偵測到」關係，不代表沒有關係。**
   - **檢定力不足**：N = 40 時，若母體 Spearman ρ = 0.3，雙尾 α = 0.05 的近似檢定力只有 0.45（還沒算 BH 校正）；要達到 0.8 約需 N ≈ 89。
     即使真的有 ρ ≈ 0.3 的關係，本樣本有一半以上的機會看不出來。

2. **文字方向是目前最明顯的差異，但與辨識前旋轉高度重疊，無法分開**：SINGLE 中 CER 中位數 H 11.1%（n = 11）、V 25.0%（n = 27）；Macro CER H 26.7%、V 32.3%。
   - 有旋轉區域的 27 張中 V 佔 24 張；沒有旋轉區域的 10 張中 H 佔 9 張。無法判斷差異來自文字方向、旋轉，還是兩者一起（以及版面、字數等）。
   - 這個差異只出現在中位數與 Macro；**Micro CER 兩個方向幾乎相同**（H 32.3%、V 31.1%），因為 H 組 54 個錯誤字元中有 63% 來自 sign_59 一張圖。
     **所以「文字方向差異」的大小取決於用哪一種彙整方式**（中位數、Macro 或 Micro）。

3. **OCR 沒有輸出，主要和人類可讀性有關（只描述）**：
   - 沒有輸出文字的 10 張中，**7 張是人工判定為 PARTIAL 或 UNREADABLE 的圖**（PARTIAL 4、UNREADABLE 3），也就是連人都無法完整辨識的圖；CLEAR 只有 3 張（sign_28、sign_57、sign_58）。
     依可讀性分開：CLEAR 3／45、PARTIAL 4／19、UNREADABLE 3／3 沒有輸出（`ocr_results.csv` 與 `image_review.csv` 計算）。
   - 短邊 < 64 px 的小圖：沒有輸出的 10 張中 5 張是小圖，但其中 4 張是 PARTIAL 或 UNREADABLE（≥ 64 px 的 5 張中是 3 張）。
     只看 CLEAR 圖片時，偵測失敗率的差異不明顯（短邊 < 64 px 1／9 = 11.1%、≥ 64 px 2／31 = 6.5%，各只有 1、2 張失敗）。
     應該參照分析 A 一起解讀；**不可推論 OCR 特別不擅長小圖**。
   - 主要樣本 40 張 CLEAR 中 3 張（7.5%）完全沒有偵測到文字區域，佔全部錯誤字元的 18.1%；排除後 Micro CER 31.4% → 27.3%、Macro CER 30.4% → 24.8%。

4. **清晰度指標和圖片大小互相影響**：ROI Height（圖片高度）與 ROI Sharpness 的 Spearman ρ = −0.444（N = 40）；短邊 < 64 px 的小圖 Sharpness 都偏高。
   所以 Sharpness 與 CER 的關係可能混入大小的影響；第一版不做多變量模型。

5. **Pilot（試做樣本）的字元尺寸只能描述，不可推論**（選樣有偏誤，D15、D29）；**COMPOSITE** 的 CER 含排序差異造成的偏高（D32），不放進主要分析。

### 3.3 分析 A（影像品質與人類可讀性，只描述）

- SINGLE 57 張：CLEAR 40、PARTIAL 15、UNREADABLE 2。**UNREADABLE 只有 2 張，分布幾乎無法描述。**
- ROI Height 中位數：CLEAR 161 px、PARTIAL 87 px、UNREADABLE 64.5 px；Noise Estimate（高頻雜訊代理值）中位數：CLEAR 2.01、PARTIAL 3.25、UNREADABLE 8.01。
- ROI Sharpness 中位數反而是 PARTIAL（7174.9）、UNREADABLE（15978.1）高於 CLEAR（4957.6）：小圖的 Laplacian Variance 偏高，**看不清楚的小圖也可能有很高的 Sharpness**。
- 只做描述統計，不做顯著性檢定（規格 10.1）；中位數的差異不代表可讀性是由這個指標造成的。

---

## 4. 模型選擇說明

> 本專題第一階段選擇 PP-OCRv5 Mobile 作為固定的 OCR Baseline，以確保實驗條件一致、可重複比較。PaddleOCR 已發布針對端側與行動裝置的 PP-OCRv6 Tiny／Small，未來將另外評估其在 RK3588 上的部署可行性、推論速度與辨識效能。選擇 v5 作為 Baseline，不代表 v6 不適合部署。

（Baseline：基準線，之後的比較都以它為參考；RK3588：一款嵌入式 ARM 處理器，是未來預計的部署平台。）

實作上的固定條件（詳見 [docs/OCR_GUIDE.md](docs/OCR_GUIDE.md)）：

| 項目 | 設定 |
|---|---|
| 文字偵測（Detection）模型 | `PP-OCRv5_mobile_det` |
| 文字辨識（Recognition）模型 | `PP-OCRv5_mobile_rec` |
| 套件版本 | PaddleOCR 3.7.0、PaddleX 3.7.2、PaddlePaddle 3.2.0（CPU 版） |
| 為什麼明確指定模型名稱 | PaddleOCR 3.7 起預設模型已是 PP-OCRv6；程式明確指定 v5 mobile，**每次執行都確認實際載入的模型，不是 v5 mobile 就整批停止** |
| 關閉的額外模組 | 文件方向分類、文件矯正、文字行方向分類 |
| 固定參數 | `text_det_limit_side_len` 64、`text_det_limit_type` min、`text_det_thresh` 0.3、`text_det_box_thresh` 0.6、`text_det_unclip_ratio` 1.5、`text_rec_score_thresh` 0.0（從已安裝版本讀出，寫死在 `config/settings.py`） |
| 執行裝置 | CPU（Baseline 的 OCR 時間一律在 CPU 上量測） |

---

## 5. 架構

```text
Image_Quality_with_OCR/
├── README.md                 本檔
├── requirements.txt          直接相依套件（版本鎖定）
├── requirements-lock.txt     完整套件版本（pip freeze）
├── .gitignore／.gitattributes／.env.example
├── config/settings.py        所有路徑與參數集中在這裡
├── data/
│   ├── raw_images/           原始圖片（唯一正式來源，67 張）
│   ├── annotations/          人工資料（image_manifest、image_review、sign_roi、character_boxes、pilot_images）
│   │   └── backup/           寫入人工 CSV 前的自動備份（不進 Git）
│   └── templates/            各人工 CSV 的空白範例（只有欄位名稱）
├── src/                      程式（見下表）
├── tests/                    單元測試（pytest）
├── scripts/import_raw_images.py   第一次匯入原始圖片（已完成，不需要再執行）
├── docs/                     說明文件
├── results/                  程式自動產生（刪除後可重跑）
│   ├── csv/  reports/  charts/  run_info.txt      進 Git
│   └── ocr_json/  visualizations/  cache/         不進 Git
└── logs/                     執行紀錄（不進 Git）
```

| 模組（`src/`） | 用途 |
|---|---|
| `main.py` | 命令列入口（`--stage`） |
| `image_io.py` | 統一讀圖：中文路徑、EXIF（相片附帶的拍攝資訊，含方向）校正、SHA256（檔案內容的指紋） |
| `image_metrics.py` | 全圖與 ROI 共用的影像品質指標 |
| `ocr_engine.py` | PP-OCRv5 Mobile 辨識、文字區域尺寸、偵測輸入尺寸與辨識前旋轉的紀錄 |
| `ground_truth.py` | `image_review.csv` 的建立與合併；Vision API（預設關閉） |
| `ocr_evaluation.py` | 文字排序、正規化、Levenshtein（編輯距離）、CER 等指標 |
| `roi_analysis.py`、`sign_roi.py` | ROI 指標（ROI = 整張圖）與 `sign_roi.csv` 維護 |
| `character_annotation.py` | Tkinter（Python 內建視窗工具）逐字框選工具 |
| `auto_character_boxes.py` | 字元框自動草稿（傳統影像處理，只產生 draft） |
| `character_stats.py`、`auto_box_review.py` | 字元尺寸統計與 Coverage、自動框的人工修正量 |
| `correlation.py` | 分析 A、分析 B、BH 校正、圖表 |
| `report.py`、`analysis_report.py` | 每張圖片報告、資料集摘要、Phase 3 兩份分析報告 |
| `run_info.py`、`file_utils.py`、`manifest.py` | Run ID 與環境紀錄、CSV／備份／錯誤紀錄、`image_manifest.csv` |

資料流程：

```text
data/raw_images ──► image_analysis ──► image_metrics.csv
               ├──► ocr ─────────────► ocr_results.csv（+ ocr_json/）
               └──► roi_analysis ────► roi_metrics.csv（讀 sign_roi.csv）
data/annotations（人工）──► evaluation ──► ocr_evaluation_verified.csv、character_stats.csv、auto_box_review_*.csv
以上全部 ──► correlation ──► correlation_results.csv、analysis_a_readability.csv、charts/
以上全部 ──► report ──────► reports/（每張圖片報告與三份整體報告）
```

---

## 6. 安裝

完整步驟（含常見問題）見 [docs/INSTALLATION.md](docs/INSTALLATION.md)。摘要（Windows 11、PowerShell、Python 3.12.4 64-bit）：

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install --upgrade pip
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
.venv\Scripts\python.exe -m pytest -q
```

- PaddlePaddle 固定 3.2.0（3.3.1 CPU 版會讓 PP-OCRv5 偵測模型出錯，見 INSTALLATION.md）；只能安裝一個 OpenCV 套件（`opencv-contrib-python`）。
- 模型權重第一次執行 OCR 時自動下載到 `%USERPROFILE%\.paddlex\official_models\`，不進 Git。

---

## 7. 執行方式

在專案根目錄執行：

```powershell
.venv\Scripts\python.exe src\main.py --stage all
```

| 階段 | 做什麼 | 包含在 `all` |
|---|---|---|
| `image_analysis` | 全圖影像品質指標 → `image_metrics.csv`、`metrics_dictionary.csv` | 是 |
| `ocr` | PP-OCRv5 Mobile 辨識 → `ocr_results.csv` | 是 |
| `ground_truth` | 建立／合併 `image_review.csv`（Vision API 預設 off，不呼叫） | 是 |
| `roi_analysis` | ROI 指標 → `roi_metrics.csv` | 是 |
| `evaluation` | OCR 評估、字元尺寸統計與 Coverage、自動框修正量 | 是 |
| `correlation` | 分析 A、分析 B、BH 校正、圖表 | 是 |
| `report` | 每張圖片報告與整體報告 | 是 |
| `auto_boxes` | Pilot 圖片的字元框自動草稿（**會寫入人工資料** `character_boxes.csv`，只在需要時執行） | 否 |
| `character_tool` | 逐字框選工具（Tkinter 視窗） | 否 |

修改人工資料後只需重跑部分階段：

| 你改了什麼 | 需要重跑的階段 |
|---|---|
| `image_review.csv`（Ground Truth、可讀性、審核狀態） | `evaluation`、`correlation`、`report` |
| `sign_roi.csv`（roi_type、text_direction） | `roi_analysis`、`correlation`、`report` |
| `character_boxes.csv`（字元框） | `evaluation`、`correlation`、`report`（不需要重跑 OCR） |
| `image_manifest.csv` 的 `group_id` | `correlation`、`report` |
| 新增或替換圖片 | `all` |

- 每次執行產生一個 **Run ID**（執行編號，例如 `RUN_20261129_141703`），所有結果 CSV 都有 `run_id` 欄位，`results/run_info.txt` 記錄每次執行的環境、版本、參數與人工 CSV 的 SHA256。
- 影像指標與 OCR 有快取（`results/cache/`）：圖片、參數、套件版本都沒變時不重算。
- 刪除整個 `results/` 後執行 `all`，可以完全重新產生所有結果。Phase 4 已在全新的虛擬環境驗證（同一台電腦）：
  除了 Run ID 與 OCR 時間，18 個 CSV、70 份報告、16 張圖表都和已提交的版本完全相同（INSTALLATION.md 第 8 節、PROGRESS.md 第 5 節「Phase 4」）。
- 操作細節見 [docs/USER_GUIDE.md](docs/USER_GUIDE.md)。

---

## 8. 輸出檔說明

### `results/csv/`

| 檔案 | 內容 |
|---|---|
| `image_metrics.csv` | 每張圖的全圖指標（基本資訊、色彩、亮度與對比、清晰度、雜訊、FFT） |
| `metrics_dictionary.csv` | 每個指標的中文名稱、單位、公式、人話解釋、限制 |
| `ocr_results.csv` | OCR 狀態、各區域文字與信心分數、偵測區域尺寸、偵測輸入尺寸、辨識前旋轉、模型與版本、OCR 時間 |
| `roi_metrics.csv` | ROI 指標（ROI = 整張圖，數值和全圖相同）與 `roi_type`、`text_direction` |
| `ocr_evaluation_verified.csv` | **正式評估**：只用 verified 的 Ground Truth；S（替換）、D（漏字）、I（多字）、CER、Hit Rate、Exact Match |
| `ocr_evaluation_ai_pseudo.csv` | AI Pseudo Ground Truth（AI 草稿答案）的評估，**不是正式結果**；Vision API 關閉，所以只有欄位名稱 |
| `dataset_summary.csv` | 資料集層級的數量、Micro／Macro CER 等 |
| `character_stats.csv` | Pilot 圖片的字元尺寸（chinese_only／all_boxes／digits）與 Coverage |
| `auto_box_review_boxes.csv`、`auto_box_review_summary.csv` | 自動字元框與最終 verified 框的差異（人工修正量） |
| `analysis_dataset.csv` | 每張圖片一列的分析資料（分析用到的所有 X、Y、分組） |
| `analysis_a_readability.csv` | 分析 A：各可讀性分類的 n、中位數、Q1、Q3 |
| `correlation_results.csv` | 分析 B：各家族的係數、Raw P、BH Q、N、group 數、中文解釋 |
| `cer_by_group.csv` | CER 依文字方向、辨識前旋轉、roi_type 分開的描述統計 |
| `detection_failure.csv` | CLEAR 圖片的偵測失敗與其他錯誤、排除偵測失敗後的 CER |
| `unrotated_short_vertical_regions.csv` | 直書圖片中 1～2 字、辨識前沒有旋轉的偵測區域（候選清單） |
| `power_reference.csv` | 檢定力參考值 |
| `error_log.csv` | 執行錯誤紀錄（目前只有欄位名稱：沒有錯誤） |

### `results/reports/`、`results/charts/`、`results/run_info.txt`

| 檔案 | 內容 |
|---|---|
| `reports/per_image/<image_id>.md` | 每張圖片的所有指標、人話解釋、OCR 文字、Ground Truth、CER、ROI 與字元尺寸；NA 都附原因 |
| `reports/dataset_summary.md` | 整體結果、限制與注意事項 |
| `reports/readability_analysis.md` | 分析 A（影像品質與人類可讀性） |
| `reports/correlation_analysis.md` | 分析 B（影像品質、字元尺寸與 OCR 正確率）、文字方向、旋轉、偵測失敗、Pilot、自動框修正量 |
| `charts/*.png` | 16 張圖：分析 A 盒鬚圖、分析 B 散佈圖、混淆說明、CER 依方向與旋轉 |
| `run_info.txt` | 每次執行附加一段：Run ID、Git Commit、套件版本、實際載入的模型、OCR 參數、資料集雜湊、人工 CSV 的 SHA256 |

---

## 9. 哪些檔案進 Git

| 位置 | 內容 | 是否追蹤 |
|---|---|---|
| `src/`、`config/`、`tests/`、`docs/`、`scripts/`、`README.md` | 程式與文件 | 是 |
| `requirements.txt`、`requirements-lock.txt`、`.gitignore`、`.gitattributes`、`.env.example` | 環境與 Git 設定 | 是 |
| `data/raw_images/` | 原始圖片 67 張（一般 Git，不使用 Git LFS：總計約 2.1 MB，未達專案的 LFS 門檻，D8） | **是** |
| `data/annotations/*.csv` | 人工資料（manifest、審核、ROI 標記、字元框、Pilot 名單） | **是** |
| `data/templates/*.csv` | 人工 CSV 的空白範例 | 是 |
| `results/csv/`、`results/reports/`、`results/charts/`、`results/run_info.txt` | 小型結果與報告（`run_info.txt` 依 D7 進 Git） | 是 |
| `data/annotations/backup/` | 自動備份 | 否 |
| `results/ocr_json/`、`results/visualizations/`、`results/cache/` | 大量中間檔（可重新產生） | 否 |
| `logs/`、`.venv/`、`__pycache__/`、`*.pyc` | 執行環境 | 否 |
| `.env`、`.env.*`（`.env.example` 除外）、任何 API Key | 機密 | **絕對不可** |
| 模型權重 | 由 PaddleOCR 自動下載 | 否 |

- `.gitattributes` 設定 `*.csv -text`：CSV 原樣保存，不轉換換行字元，讓不同電腦 checkout 後的 SHA256 一致。
- 若之後使用 Vision API，送出紀錄 `data/annotations/vision_api_log.csv` 會進 Git（隱私稽核資料，B13）。

---

## 10. Ground Truth 與字元框選流程

操作細節見 [docs/USER_GUIDE.md](docs/USER_GUIDE.md)。用 Excel 編輯 CSV 後，一定要另存為「**CSV UTF-8**」。

1. **審核 Ground Truth**（`data/annotations/image_review.csv`）：填 `final_ground_truth_text`（依「由上到下、同一行由左到右」輸入；COMPOSITE 是「一塊路牌讀完再讀下一塊」）、
   `readability_status`（CLEAR／PARTIAL／UNREADABLE／NO_TEXT／NOT_A_SIGN），確認後把 `review_status` 改成 `verified`。
   - `?` = **一個**認不出的字（字數已知）；`*` = **字數不明的段落**（D31）。CLEAR 的 Ground Truth 不可以有 `?` 或 `*`。
   - 正式結果**只使用 verified** 的資料。
2. **標記路牌類型與文字方向**（`data/annotations/sign_roi.csv`）：`roi_type` = SINGLE／COMPOSITE；`text_direction` = H／V／MIXED。
3. **分組**（`data/annotations/image_manifest.csv`）：同一塊實體路牌的不同影格填相同的 `group_id`（D13）。
4. **字元框（只有 Pilot 12 張）**：
   1. `--stage auto_boxes`：程式依原始圖片、verified Ground Truth、`text_direction` 自動產生字元框草稿（**全部 draft**，不使用任何 OCR 結果）。
   2. `--stage character_tool`：在框選工具中**逐框**檢查、拖曳修正，確認後才標為 verified；自動結果太差時刪掉手動重框。
   3. 只框中文字與數字，英文字母不框（D16）；看得出字形但不確定的字填 `?`。
5. 重跑 `evaluation`、`correlation`、`report`。

本次資料：67 張 Ground Truth 全部 verified；Pilot 12 張共 73 個 verified 字元框（auto_draft 21、auto_edited 48、manual 4），Coverage 12 張全部 100%。

---

## 11. 新增資料的流程

> 加入新圖片之前，先看 11.1 確認新資料符合本專案的資料前提；**不符合時不能直接加進來和現有結果一起分析**。

### 11.1 本專案的資料前提

| 前提 | 目前的處理 | 不符合時需要的調整 |
|---|---|---|
| 圖片是從影片截出、**已經裁切好的路牌**（畫面以目標路牌為主，背景約 0～25%，主要來自路牌歪斜） | **ROI = 整張圖**（D9）；沒有 ROI 框選工具；`roi_analysis.get_roi_box()` 固定回傳整張圖 | 如果是整張行車畫面、或背景很多：<br>① ROI 指標會被背景主導 → 要恢復規格 9.2 的 ROI 框選（`sign_roi.csv` 加回 `x_min`～`y_max` 等欄位、框選工具、`get_roi_box()` 改成讀這些座標）。<br>② OCR 依規格 6.3 一律輸入完整原圖，會讀到車牌、店招等非目標文字，變成「多字」，CER 偏高 → 要先決定評估規則（例如只評估 ROI 內的 OCR 區域），這是研究設計的改變。<br>③ 這類圖片的結果**不可和現有 67 張合併**比較。<br>以上都要先在 PROGRESS.md 記錄決定、經確認後才實作 |
| 目標文字來自一塊路牌（SINGLE）或多塊分開的路牌（COMPOSITE） | 使用者在 `sign_roi.csv` 標記；主要分析只用 SINGLE（D32） | 新圖片同樣要標記；COMPOSITE 的 Ground Truth 依「一塊路牌讀完再讀下一塊」輸入 |
| 文字是繁體中文、英文、數字 | PP-OCRv5 mobile rec 支援這些字 | 其他語言要先確認模型是否支援；字元分類（中文字／數字）也要重新檢查 |
| 圖片格式 | 支援 JPG、JPEG、PNG、BMP、TIF、TIFF、WEBP（含灰階、Alpha、16-bit；`image_io.py` 統一轉成 8-bit BGR） | 其他格式不會被列入分析；**不要自己轉檔或壓縮**，原始檔原樣保存 |
| 同一塊實體路牌可能有多張影格 | `group_id` 由使用者手動合併（D6、D13） | 新批次也要檢查有沒有和舊圖片拍到同一塊路牌 |

### 11.2 放置新圖片

1. **建議每一批放一個子資料夾**：`data/raw_images/<批次名稱>/`，例如 `data/raw_images/batch_2026_12/`。
   - `image_id` 會是 `batch_2026_12/xxx.png`（用 `/` 分隔），每張圖片報告會放在 `results/reports/per_image/batch_2026_12/`。
   - Phase 4 已用一張測試圖確認子資料夾流程可以正常執行（新增列、OCR、報告都正常，舊圖片的資料不受影響）。
2. **不要移動、改名或修改現有的 67 張**（它們在 `data/raw_images/` 根目錄）。`image_id` 就是路徑：路徑一改，程式會把它當成「舊圖消失 + 一張新圖」，
   你已經填好的審核、標記、字元框都對不上（舊列標成 `missing` 保留，不會刪除）。
3. 原始檔**原樣複製**（不壓縮、不轉檔、不改檔名以外的任何東西）；建議複製後和來源比對 SHA256。
4. `scripts/import_raw_images.py` 只用於第一次匯入（來源寫死為 `C:\roadocr\test_images`，而且複製到根目錄），新批次**不要**用它，手動複製即可。
5. 程式不會自動找出重複圖片（內容完全相同的圖）；需要時可以比對 `image_manifest.csv` 的 `sha256` 欄。

### 11.3 要執行的命令

1. 先確認圖片總量有沒有超過 LFS 門檻（11.6）：

```powershell
Get-ChildItem data\raw_images -Recurse -File | Measure-Object -Property Length -Sum -Maximum | Select-Object Count, @{n='TotalMB';e={[math]::Round($_.Sum/1MB,2)}}, @{n='MaxMB';e={[math]::Round($_.Maximum/1MB,2)}}
```

2. 執行全部階段：

```powershell
.venv\Scripts\python.exe src\main.py --stage all
```

   - 新圖片會自動新增到 `image_manifest.csv`、`sign_roi.csv`、`image_review.csv`（`review_status = pending`），既有的列不改；寫入前自動備份。
   - 計算新圖片的影像指標與 OCR（舊圖片使用快取）。
   - 新圖片**還不會**進入評估與統計（還不是 verified），報告中顯示為未審核。
3. 依 11.4 填寫人工欄位（用 Excel 編輯後另存「CSV UTF-8」）。
4. 填好後重跑（或直接再跑一次 `all`）：

```powershell
.venv\Scripts\python.exe src\main.py --stage roi_analysis
```

```powershell
.venv\Scripts\python.exe src\main.py --stage evaluation
```

```powershell
.venv\Scripts\python.exe src\main.py --stage correlation
```

```powershell
.venv\Scripts\python.exe src\main.py --stage report
```

5. 如果新圖片也要做字元框（擴大 Pilot）：先在 `pilot_images.csv` 手動加列（`in_pilot = yes`，選樣理由寫在 `selection_reason`），
   再執行 `--stage auto_boxes`、`--stage character_tool` 逐框檢查，最後重跑 `evaluation`、`correlation`、`report`。
   **Pilot 的選樣方式是研究設計的一部分**（D15、D29），擴大前先在 PROGRESS.md 記錄。
6. 提交前用 `git status` 確認：新增的是圖片、`data/annotations/*.csv` 與 `results/`；沒有 `backup/`、`logs/`、`.env`。

### 11.4 需要人工填寫的欄位

| 檔案 | 你要填的欄位 | 說明 |
|---|---|---|
| `image_review.csv` | `final_ground_truth_text`、`readability_status`、`review_status`（確認後改成 `verified`）、`human_notes`（選填） | 規則見第 10 節；只有 verified 會進入正式結果 |
| `sign_roi.csv` | `roi_type`（SINGLE／COMPOSITE）、`text_direction`（H／V／MIXED）、`notes`（選填） | 空白或值不正確時，該圖的標記為 NA，不進入以 SINGLE 為主的分析 |
| `image_manifest.csv` | `group_id`（預設 = `image_id`；同一塊實體路牌改成相同的值）、`source_video`、`capture_session`（知道就填）、`notes` | 程式不會猜分組 |
| `pilot_images.csv` | 整列（`image_id`、`sha256`、`selection_reason`、`annotation_minutes`、`notes`、`in_pilot`） | **只有擴大 Pilot 時**；程式不會自動新增這個檔案的列；`sha256` 從 `image_manifest.csv` 複製 |
| `character_boxes.csv` | 用框選工具操作，不要直接編輯 | 逐框檢查後才標 verified（USER_GUIDE.md 第 7 節） |

不要改程式欄位：`sha256`、`previous_sha256`、`file_status`、`ai_*`、字元框的 `annotation_method`、`auto_*` 等。

> **注意**：新增圖片時程式會重寫人工 CSV（寫入前有備份）。如果用 Excel 編輯時在某列行尾多留了逗號（比欄位名稱多一個空欄位），
> 重寫時這個沒有欄位名稱的空值會被移除，`git diff` 會看到那幾列改變；有名稱的欄位與內容不變。
> （Phase 4 已經依使用者授權清除 `image_manifest.csv` 中這樣的 5 列，PROGRESS.md D36。）

### 11.5 不可任意升級套件或修改 OCR 參數

- 套件版本鎖定在 `requirements.txt`、`requirements-lock.txt`；OCR 模型名稱、6 個固定參數、`device`／`enable_mkldnn`／`cpu_threads` 寫死在 `config/settings.py` 第 5 節。
- **任何一項改變都會讓新舊結果不可比較**：OCR 的快取鍵包含參數與套件版本，改了就會全部重新辨識，文字、分數、偵測框都可能不同，等於換了一個研究條件。
  影像指標參數（`settings.py` 第 4 節，例如 HSV 門檻、Laplacian 核大小）、統計設定（第 10 節）也一樣。
- 已知例子：PaddlePaddle 3.3.1 會讓 PP-OCRv5 偵測模型出錯（B1）；PaddleOCR 3.7 起預設模型是 PP-OCRv6（所以程式明確指定 v5，載入的不是 v5 mobile 就停止）。
- 程式會檢查實際使用的 OCR 參數，和 `settings.py` 不同就停止；每次執行的版本與參數都記錄在 `results/run_info.txt`，可以用來確認新舊結果的條件是否相同。
- **真的需要升級或改參數時**：當成新的實驗條件 → 先在 PROGRESS.md 記錄決定 → 在另一個分支或資料夾執行、全部圖片重跑 → 報告註明條件，不和舊結果放在同一張表比較。
- OCR 時間只在同一台電腦、同一次執行內比較（Phase 4 同一台電腦兩次執行的平均就差約 57%）。

### 11.6 圖片總量超過 LFS 門檻時

- 本專案的規則（**專案內部規則，不是 GitHub 官方規定**；`config/settings.py` 第 3 節）：**任一圖片 > 50 MB，或 `data/raw_images/` 合計 > 500 MB** → 使用 Git LFS。目前 67 張約 2.1 MB，用一般 Git（D8）。
- 超過時：
  1. **先停下來**，到 GitHub 帳號的 Billing 頁面查看目前的 LFS 免費儲存與頻寬額度（不要用記憶中的數字）；預估會超過就先不要提交，決定要付費、縮小範圍或把圖片另外存放。
  2. 安裝並啟用 Git LFS，**只追蹤新批次的圖片資料夾**（不要用 `*.png` 這種全域規則，否則 `results/charts/*.png` 也會變成 LFS）：

```powershell
git lfs install
```

```powershell
git lfs track "data/raw_images/batch_2026_12/**"
```

  3. **先提交 `.gitattributes`**，之後才 `git add` 新圖片（規格 2.5）。`.gitattributes` 原有的 `*.csv -text` 要保留。
  4. **不可以**用 `git lfs migrate` 把已經提交的 67 張改成 LFS：那會改寫 Git 歷史（規格 2.3 禁止）。已提交的圖片維持一般 Git，只有新圖片用 LFS。
  5. Push 後到 GitHub 點開新圖片，確認看得到圖片（並標示 Stored with Git LFS），不是只有 pointer 文字。
  6. 其他電腦 clone 前要先安裝 Git LFS；否則拿到的是 pointer 文字檔，程式讀圖會失敗（記錄在 `results/csv/error_log.csv`）。
  7. 在 PROGRESS.md 記錄 LFS 的決定與額度確認結果。

---

## 12. 與原規格不同的決定（PROGRESS.md 摘要）

完整內容與理由見 [docs/PROGRESS.md](docs/PROGRESS.md)（編號 D = 使用者確認的決定；B、C、P = 開發者提出、使用者確認的決定）。

### 12.1 主要改變

| 編號 | 原規格 | 改成 | 影響 |
|---|---|---|---|
| D9 | 用 Tkinter 框選每張圖的路牌 ROI（Region of Interest，分析區域） | **不做 ROI 框選工具，ROI = 整張裁切圖**；`sign_roi.csv` 只記錄 `roi_type`、`text_direction`、`notes`；沒有 `roi_tool` 階段 | ROI 指標 = 全圖指標；ROI 含約 0～25% 背景（使用者目視估計），未使用多邊形遮罩 |
| D15、D29 | Pilot 10～20 張，字元尺寸進入分析 B 的 BH 校正 | Pilot 先確認 17 張，Ground Truth 含 `*` 的 5 張移出（`in_pilot = no`，不刪列）→ **Pilot 12 張**；**字元尺寸結果只描述，不計算 P 值與 Q 值** | 選樣有偏誤（參考了 OCR 結果、排除字糊掉的圖、排除含 `*` 的 PARTIAL），不代表整個資料集 |
| D25、D26、D28、D30 | 不做自動中文字分割，字元尺寸只用人工框選 | **程式自動產生字元框草稿（draft），使用者逐框檢查修正**；只有 verified 的框進入統計；新增 `annotation_method`、`confidence_flag`、`auto_*` 原始座標等欄位 | 自動框準確度以人工修正量為準；邊緣門檻用 sign_01 校準，不是獨立驗證；可能有錨定效應等系統誤差（METRICS.md 第 13 節） |
| D32、P2 | ROI 指標的主要分析只用 SINGLE | **分析 A、分析 B 的所有家族、方向與旋轉的描述，主要分析都只用 SINGLE**；包含 COMPOSITE 的結果另外列出 | COMPOSITE 的 Ground Truth 順序（一塊路牌讀完再讀下一塊）和程式的整張圖排序不同，CER 會偏高 |
| D16、D22、D27 | Coverage = verified 框數 / Ground Truth 字元數；所有字都框 | **只框中文字與數字**（英文字母不框）；Coverage = (verified 中文字 + 數字 + `?` 框數) / Ground Truth 中「中文字 + 數字 + `?`」數量 × 100% | 假設 Ground Truth 的 `?` 都代表中文字或數字（Pilot 符合；非 Pilot 的 sign_17 不符合）；主要字元尺寸指標只用中文字（chinese_only） |
| D31 | 規格只定義 `?` | `?` = **一個**認不出的字；`*` = **字數不明的段落**，**不可當成一般字元納入任何統計**（N、CER、Hit Rate、Coverage 分母都不可以） | CLEAR 的 Ground Truth 含 `?` 或 `*` 時不計算並警告（目前 0 張）；Ground Truth 含 `*` 時 Coverage 為 NA |
| D17（取代 D4） | 探索家族使用 Detection Region Height | 改用 **Detection Region Short Side**（偵測框短邊中位數） | 直書的偵測框 Height 是整欄長度，不能和橫書字高比較 |
| P1 | 主要家族 6 組一起做 BH | 因 D15，**BH 只在 3 組 ROI 指標之間進行（m = 3）**，另列 6 組的保守上限 | 透明呈現 Q 值可能偏小的程度 |

### 12.2 其他改變與補充

| 編號 | 內容 |
|---|---|
| D1、D2 | `image_review.csv` 新增程式欄位 `file_status`（present／missing／hash_changed）與 `previous_sha256`；圖片消失時不在 `human_notes` 寫字。SHA256 改變是程式**唯一**會改 `review_status`（→ needs_recheck）的情況 |
| D3 | 32 px 規則（Local Contrast、FFT 填 NA）也套用到全圖，不只 ROI |
| D5 | PARTIAL 的 CER、Hit Rate、Exact Match、Unordered Hit Rate 全部 NA |
| D6、D13 | manifest 預設 `group_id = image_id`（每張自成一組，使用者再手動合併）；同一塊實體路牌就同組，分組可連鎖 |
| D7 | `results/run_info.txt` 進 Git |
| D10、B1 | Baseline 一律 CPU；PaddlePaddle 用 3.2.0（不是最新的 3.3.1）；只裝 `opencv-contrib-python` |
| D12、B13 | Vision API 維持 off；`sample` 模式也要輸入 YES 確認；送出紀錄寫在 `data/annotations/vision_api_log.csv` |
| D14、D18、D23 | 新增偵測模型實際輸入尺寸與放大倍率、辨識前是否旋轉 90 度的紀錄（從 PaddleX 執行流程讀出，不推算）；CER 依旋轉分開描述 |
| D19、D20 | `sign_roi.csv` 新增 `text_direction`；CER 依文字方向分開描述 |
| D21 | DPI（螢幕縮放）測試：使用者常用的 125% 已實測，100%、150% 改為選用 |
| D24 | Coverage > 100% 時在終端機與報告警告（不截斷） |
| D33 | `annotation_minutes`（框選時間）沒有逐張記錄，維持空白；使用者估計檢查自動框約 1 分鐘／張（**估計值**） |
| B4 | OCR warm-up：在第一張圖前多跑 1 次 predict（不計時、不保存），所以 67 張都有自己的計時 |
| B9 | 結果 CSV 另有 `computed_in_run_id`（使用快取時，實際計算的那次執行） |
| B16 | 4 通道圖片直接去掉 Alpha（本資料 Alpha 全部 = 255） |

### 12.3 經使用者授權的人工資料修改

| 編號 | 內容 |
|---|---|
| D34 | sign_64 的 `final_ground_truth_text` 由「公區速限」改為「工區速限」（使用者框選時確認，不是根據 OCR 結果）；`human_notes` 加註 |
| D35 | 刪除 sign_45 誤填的 `human_notes`（實為 sign_44 的備註）；不影響任何數值 |
| D36 | 清除 `image_manifest.csv` 中 sign_24、29、35、58、65 行尾多出的空欄位（格式修正，只移除 5 個逗號）；不影響任何數值 |

---

## 13. 限制

- **樣本小、不是隨機樣本**：67 張是從影片截出的路牌裁切圖，主要分析樣本只有 40 張（CLEAR 且 SINGLE），不代表所有道路路牌。
- **相關不代表因果**；未達顯著只代表本樣本未能偵測到關係；檢定力不足（第 3.2 節）。
- **ROI = 整張裁切圖**：含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。
- **Pilot 字元框不代表整個資料集**：只有 12 張、選樣有偏誤，字元尺寸只能描述。
- **自動字元框**：最終框雖經使用者逐框確認，仍可能受自動草稿影響（錨定效應等）；修正量統計不含被刪除重框的 2 個自動框，所以偏樂觀。
- **偵測模型會放大小圖**（短邊 < 64 px 放大到 64 px）；放大倍率和圖片大小、文字大小高度相關，不是獨立因素。
- **Sharpness 和圖片大小互相影響**；**Noise Estimate 是高頻雜訊代理值**（含文字邊緣，不是感測器雜訊）；**FFT 統計不是 MTF**（光學解析度）。
- **Confidence（模型信心分數）不等於 Accuracy（正確率）**；**偵測區域高度不是字高**（偵測框經過 unclip 擴張）。
- **Hit Rate 不等於 1 − CER**，兩者高度相關，不能當成兩份獨立證據。
- **COMPOSITE 的 CER 偏高**（排序規則不同），不放進主要分析。
- **group**：同一塊路牌的多張圖片不是獨立樣本，分組由使用者手動決定（3 個 group 各有 2 張）。文字相同的 sign_24 與 sign_29、sign_35、sign_58、sign_65，
  使用者已在 `image_manifest.csv` 的 `notes` 註明「已確認為不同實體路牌」，所以 `group_id` 各自獨立。
- **多重比較**：BH 只在各家族內校正；跨家族、跨樣本範圍比較要更保守。
- **OCR 時間**只在一台 Windows 電腦的 CPU 上量測，會隨當下負載變動；不可和 GPU 或其他電腦的時間直接比較。
- **框選工具的 Tk 視窗測試偶爾 skip**（「Can't find a usable tk.tcl」，原因未查明；測試設計是無法建立視窗時 skip）。

---

## 14. 文件索引

| 文件 | 內容 |
|---|---|
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | 安裝、確認安裝成功、重現性檢查、常見問題 |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | 執行流程、Excel 編輯 CSV、Ground Truth 審核、分組、路牌標記、框選工具、自動字元框檢查、Phase 3 報告 |
| [docs/METRICS.md](docs/METRICS.md) | 每個影像品質指標的公式與限制、偵測與辨識的輸入尺寸、字元尺寸與 Coverage、自動字元框 |
| [docs/OCR_GUIDE.md](docs/OCR_GUIDE.md) | OCR 模型、固定參數、輸入輸出、文字區域尺寸、辨識前旋轉、快取 |
| [docs/CODE_TOUR.md](docs/CODE_TOUR.md) | 給第一次讀程式碼的人：資料流程圖、每個檔案的用途與閱讀優先度、閱讀順序、核心計算在哪個函式 |
| [docs/PROGRESS.md](docs/PROGRESS.md) | 開發進度與所有已確認的決定（**優先於規格**） |
| [docs/DEVELOPMENT_SPEC.md](docs/DEVELOPMENT_SPEC.md) | 原始開發規格（不修改） |
