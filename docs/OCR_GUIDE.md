# OCR 說明（OCR_GUIDE.md）

Phase 1 初版；停止點 C2 新增偵測框短邊（第 5 節）與辨識前旋轉（第 6 節）。

## 1. 模型

| 項目 | 設定 |
|---|---|
| 文字偵測（Detection）模型 | `PP-OCRv5_mobile_det` |
| 文字辨識（Recognition）模型 | `PP-OCRv5_mobile_rec`（支援繁體中文、英文、數字） |
| PaddleOCR／PaddleX／PaddlePaddle | 3.7.0／3.7.2／3.2.0（CPU） |
| 額外模組 | 文件方向分類、文件矯正、文字行方向分類全部關閉 |

PaddleOCR 3.7 起預設模型已經是 PP-OCRv6，所以程式**明確指定**模型名稱，不傳 `lang` 與 `ocr_version`。
每次執行時，程式會從 pipeline 讀出實際載入的模型名稱，並和模型資料夾 `inference.yml` 的 `model_name` 交叉比對；
**只要不是 PP-OCRv5 mobile det/rec 就整批停止**，不會默默改用其他模型。結果寫在 `results/run_info.txt`。

## 2. 固定參數（從已安裝版本讀出，寫死在 config/settings.py）

| 參數 | 值 | 意義 |
|---|---|---|
| `text_det_limit_side_len` | 64 | 偵測前縮放的基準邊長 |
| `text_det_limit_type` | `min` | 短邊小於 64 px 時，**放大**到短邊 = 64 px |
| `text_det_thresh` | 0.3 | 像素被視為文字的機率門檻 |
| `text_det_box_thresh` | 0.6 | 文字框的平均分數門檻 |
| `text_det_unclip_ratio` | 1.5 | 偵測框向外擴張的比例 |
| `text_rec_score_thresh` | 0.0 | 辨識分數門檻（0 = 不過濾） |
| `max_side_limit`（只能檢查，無法設定） | 4000 | 縮放後最長邊上限 |
| `device`／`enable_mkldnn`／`cpu_threads` | `cpu`／True／10 | 執行環境（影響 OCR 時間） |

來源：`paddlex/configs/pipelines/OCR.yaml`（PaddleX 3.7.2）與 `paddleocr/_constants.py`（PaddleOCR 3.7.0）。
程式會檢查每張圖結果中的 `text_det_params`，和設定不同就停止。

### `limit_side_len`／`limit_type` 為什麼重要
這兩個參數決定**模型內部的縮放**，會直接影響小字能不能被偵測到，是研究條件的一部分。
本資料最小的圖是 37×17 px，偵測前會被放大到短邊 64 px，再把寬高各自四捨五入到 32 的倍數。
這是 PaddleOCR 內部必要的 resize，**本專案沒有做任何額外的影像增強**（不放大、不銳化、不裁切後再 OCR）。

## 3. 輸入

一律輸入 `image_io.read_image()` 讀出的**完整原始影像陣列**（EXIF 校正後的 8-bit BGR）。
已實測：輸入陣列與直接輸入檔案路徑的結果完全相同（sign_01：文字、分數、多邊形都一致）。

## 4. 輸出

| 檔案 | 內容 |
|---|---|
| `results/ocr_json/<image_id>.json` | 每張圖完整紀錄（含 PaddleOCR 原始結果、參數、版本、快取鍵），不進 Git |
| `results/csv/ocr_results.csv` | 彙整表 |
| `results/visualizations/<image_id>.ocr.png` | 畫上偵測框的圖，只供人工檢查，不進 Git，**絕不拿來重新 OCR** |

`ocr_results.csv` 主要欄位：

| 欄位 | 說明 |
|---|---|
| `ocr_status` | `success` 或 `failed`（執行時發生例外） |
| `has_text` | 成功時是否有輸出「非空白」文字。「成功但沒有輸出文字」與「執行失敗」分開記錄 |
| `region_count`／`detected_region_count` | 辨識結果的區域數（rec_polys）／偵測到的區域數（dt_polys） |
| `empty_text_region_count` | 模型偵測到區域、但辨識出的文字是空字串的數量（分數通常是 0）。照實保留，不過濾 |
| `rec_rotated_region_count` | 辨識前被 PaddleX 旋轉 90 度的區域數（第 6 節）；任何一個區域無法判斷時為 NA |
| `region_texts` | 各區域文字（偵測順序，用 ` \| ` 分隔，方便閱讀；評估時會重新排序） |
| `regions_json` | 每個區域的文字、region confidence、四點多邊形（原圖座標）、`rotated_before_rec`（辨識前是否被旋轉，true／false） |
| `average_confidence` | 各 region confidence 的平均 |
| `ocr_time_seconds` | 只計算 predict 呼叫本身（不含模型載入、不含 warm-up） |
| `detection_region_height_*`／`detection_region_short_side`／`detection_region_area_*` | 偵測區域尺寸（見第 5 節） |
| `det_original_*`／`det_padded*`／`det_input_*`／`det_scale_factor*` | 偵測模型實際輸入尺寸與放大倍率，從 PaddleX 執行流程記錄（說明見 docs/METRICS.md 第 8 節） |

### OCR 時間
- 只計 `predict()` 本身，用 `time.perf_counter()` 量測。
- 第一次 predict 比較慢（實測約 0.29 秒，之後約 0.04 秒），所以在第一張需要辨識的圖片前先做 1 次 warm-up，不計時、不保存。
- 全部在 CPU 上量測。

### Confidence 不等於 Accuracy
`average_confidence` 是模型輸出的**所有文字區域**（包含空字串區域）信心分數的平均，不是正確率，也不是每個字的信心分數。

## 5. 文字區域尺寸（偵測框）

PaddleOCR 的四點多邊形依序是左上、右上、右下、左下（原圖座標）：
- Width = (上邊長 + 下邊長) / 2
- Height = (左邊長 + 右邊長) / 2
- Area：Shoelace（鞋帶）公式

每張圖片輸出：Region Count、Median／Min／Max Region Height、Median Region Short Side、Median／Max Region Area。

- **Region Short Side**（`detection_region_short_side`，PROGRESS.md D17）：每個框取 min(Width, Height)，再取中位數。
  橫書時 ≈ 字高；直書時 ≈ 字寬。直書框的 Height 是整欄長度，所以 Phase 3 探索家族改用 Short Side（說明見 METRICS.md 第 10 節）。

**偵測框會經過 unclip 擴張（unclip_ratio = 1.5），所以命名為 Detection Region Height（偵測區域高度，估計值），不是字高。**
真實字高只來自 Phase 2 的人工字元框。

## 6. 辨識前的旋轉（PROGRESS.md D18）

### 已安裝版本的規則（從原始碼確認，paddlex 3.7.2）

檔案：`.venv\Lib\site-packages\paddlex\inference\pipelines\components\common\crop_image_regions.py`，`CropByPolys` 類別。

1. `get_minarea_rect_crop()`：每個偵測框取最小外接旋轉矩形，交給下一步。
2. `get_rotate_crop_image()`：從**原圖**透視裁切（`cv2.warpPerspective`）。裁切寬 = 上下兩邊較長者、裁切高 = 左右兩邊較長者（取整數）。接著：
   ```python
   dst_img_height, dst_img_width = dst_img.shape[0:2]
   if dst_img_height * 1.0 / dst_img_width >= 1.5:
       dst_img = np.rot90(dst_img)
   ```
   - **門檻：裁切圖的高 / 寬 ≥ 1.5** 就旋轉。
   - `np.rot90` 是**逆時針 90 度**：直書的一欄字轉成一行，原本最上面的字變成最左邊，由左到右讀就是由上到下。
3. 文字行方向分類（`use_textline_orientation`，用來判斷是否要轉 180 度）本專案**關閉**；PaddleX 3.7.2 OCR pipeline（`pipelines/ocr/pipeline.py`）在關閉時把角度全部設為 −1，不做 180 度旋轉。

### 記錄方式（從實際流程讀出，不推算）

`ocr_engine.install_rec_rotation_recorder()` 在 PaddleX 的流程外面包一層「只讀取」的記錄器：
- 每個偵測框開始裁切時記下一筆（多邊形、rotated = false）。
- 只在 `crop_image_regions` 這個模組裡，把 `np.rot90` 換成「先記錄 rotated = true，再呼叫原本的 `np.rot90`」。
  所以**只有 PaddleX 真的呼叫了旋轉**，才會記成 true；本專案沒有重寫 1.5 的判斷公式。
- 用多邊形座標完全相同，把紀錄對應到每個區域；對應不到時 `rotated_before_rec` 為 null（CSV 的 `rec_rotated_region_count` 為 NA），並寫入 `error_log.csv`。
- 記錄器不修改任何數值：加裝前後 67 張的文字、分數、多邊形完全相同（RUN_20261129_001020 與前一次比較）。
- 已用 5 張圖交叉確認：記錄為旋轉的框，送進辨識模型的影像都是寬大於高（例：sign_01 偵測框寬 26 × 高 65 → 辨識輸入高 26 × 寬 65）。

### 實際結果（RUN_20261129_001020）

- 176 個區域中 **57 個**在辨識前被旋轉，35 張圖至少有 1 個旋轉區域。
- **短的直書片段不會被旋轉**：只有 1～2 個字的直書框，高 / 寬可能 < 1.5，會被當成橫書辨識。
  例：sign_62 的「馬史」框（寬 28 × 高 24 px）、「减」框（寬 30 × 高 23 px）都沒有旋轉。
- 文字方向可能影響 OCR 正確率，也可能干擾品質指標與 OCR 的相關性；Phase 3 會依 `sign_roi.csv` 的 `text_direction` 分開描述（PROGRESS.md D20）。

## 7. 快取

快取鍵 = 圖片 SHA256 + 全部 OCR 參數 + PaddleOCR／PaddleX／PaddlePaddle 版本。任一項改變就重新辨識。
只有成功的結果會被重複使用；失敗的圖片每次都會重試。
