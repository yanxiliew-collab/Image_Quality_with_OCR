# 影像品質指標說明（METRICS.md）

本文件說明 `src/image_metrics.py` 計算的每個指標。每個指標的完整欄位（中文名稱、單位、意義、公式、計算方式、人話解釋、數值高／低代表什麼、限制）
也輸出在 `results/csv/metrics_dictionary.csv`（執行 `python src/main.py --stage image_analysis` 時產生），兩者內容來自同一份程式。

> **本專案不提供任何「好／壞」門檻。** 指標只用來描述圖片、和其他圖片比較，以及在 Phase 3 和 OCR 正確率、人類可讀性做相關分析。

Phase 1 初版；之後各停止點補上第 8～14 節；Phase 4 新增第 0 節（名詞解釋）與第 15 節（怎麼查看與重算指標）。

---

## 0. 名詞解釋

| 名詞 | 中文解釋 |
|---|---|
| ROI（Region of Interest） | 分析區域；本專案 ROI = 整張裁切圖（PROGRESS.md D9） |
| CLEAR、PARTIAL、SINGLE、COMPOSITE | 可讀性分類（全部字都能確定／部分字無法確定）、路牌類型（單一路牌／多個路牌），見 USER_GUIDE.md |
| PP-OCRv5、PaddleOCR、PaddleX | 本專案的 OCR 模型與執行它的工具組（OCR_GUIDE.md） |
| Vision API | OpenAI 的影像辨識雲端服務（本專案預設關閉） |
| SHA256 | 檔案內容的「指紋」，內容改變就會不同 |
| CSV、Excel | 逗號分隔的純文字表格、可以開啟它的試算表軟體 |
| Mean、Median、Std | 平均、中位數、標準差 |
| Gray、Residual、Power | 灰階影像、殘差（原圖 − 模糊後的圖）、頻譜能量 |
| Brightness、Local Contrast、Sharpness | 亮度、局部對比、清晰度（第 4、5 節） |
| Noise Estimate | 高頻雜訊代理值（第 6 節） |
| Resolution | 解析度；本專案 = 總像素數（第 2 節） |
| Detection Region Height、Short Side | OCR 偵測框的高度、短邊（含 unclip 擴張，不是真實字高；第 10 節） |
| NA（Not Available） | 無法計算或不適用；不會用 0 代替 |
| px（pixel） | 像素 |
| EXIF Orientation | 相片附帶的拍攝方向資訊；讀圖時先依它把圖轉正 |
| OpenCV | 影像處理函式庫 |
| RGB、BGR | 紅綠藍三個色彩通道；OpenCV 讀進來的順序是 BGR（藍、綠、紅） |
| Alpha | 透明度通道 |
| HSV | 色相（Hue）、飽和度（Saturation）、明度（Value）三個數值表示的色彩 |
| Lab（L\*a\*b\*） | 接近人眼感受的色彩空間：L\* 亮度、a\* 紅綠、b\* 黃藍 |
| sRGB、D65 | 一般螢幕的標準色彩空間、標準日光白點 |
| uint8、float64 | 0～255 的整數格式、高精度小數格式 |
| Percentile（百分位數，P5、P95） | 由小到大排列後，第 5%、第 95% 位置的值 |
| Laplacian Variance | 拉普拉斯運算（找亮度急遽變化的地方）結果的變異數，本專案的 Sharpness（清晰度）指標 |
| Sobel、Tenengrad | 計算水平、垂直亮度梯度的運算；Tenengrad = 梯度能量平均 |
| Canny | 一種邊緣偵測方法 |
| Gaussian Blur（高斯模糊） | 用常態分布權重平均附近像素，讓影像變平滑 |
| MAD（Median Absolute Deviation） | 中位數絕對離差，一種不受極端值影響的離散程度 |
| SNR（Signal-to-Noise Ratio）、dB | 訊雜比；dB（分貝）是取對數後的單位 |
| FFT（Fast Fourier Transform） | 快速傅立葉轉換：把影像分解成不同頻率（粗細變化）的成分 |
| Hann Window | 漢寧窗：FFT 前讓影像邊緣漸弱，減少邊界造成的假高頻 |
| DC | 頻率 0 的成分（整張圖的平均亮度） |
| MTF（Modulation Transfer Function） | 調制轉換函數，光學系統解析度的標準量測；**本專案的 FFT 統計不是 MTF** |
| cycles/pixel | 頻率單位：每個像素經過幾個亮暗週期 |
| Unclip | OCR 偵測框向外擴張（本專案比例 1.5） |
| Padding（補邊） | 在影像邊緣補上黑色像素 |
| Unicode、NFKC、CJK | 文字編碼標準、一種統一全形半形等寫法的正規化方式、中日韓漢字區 |
| Pilot | 試做樣本：只有這 12 張做逐字框選（PROGRESS.md D15、D29） |
| Ground Truth | 人工確認的正確答案 |
| Coverage | 字元框涵蓋率：框數 ÷ 正確答案中應該框的字數（第 12 節） |
| draft、verified、low_confidence | 草稿、已確認、程式自己標記的「不確定」 |
| Closing、Opening | 形態學運算：抹掉比核小的暗（closing）或亮（opening）細節 |
| IoU（Intersection over Union） | 兩個框的交集面積 ÷ 聯集面積，1 = 完全重疊 |
| CER、Hit Rate | 字元錯誤率、字元命中率（USER_GUIDE.md 第 0 節） |

---

## 1. 共同規則

| 規則 | 說明 |
|---|---|
| 讀圖 | 全部透過 `image_io.read_image()`：EXIF 方向校正後，轉成 8-bit BGR。原始圖片不修改。 |
| 全圖與 ROI | 同一組函式。本專案 ROI 等於整張裁切圖（PROGRESS.md D9），所以 ROI 指標 = 全圖指標。ROI 結果在 `results/csv/roi_metrics.csv`（第 11 節）。 |
| 不縮放 | 所有指標都在原始像素尺寸上計算，不放大、不縮小、不做任何增強。 |
| 32 px 規則 | 影像短邊 < 32 px 時，Local Contrast 與 FFT 指標填 NA，原因寫在 `na_reasons` 欄位（全圖也適用，PROGRESS.md D3）。 |
| NA | 無法計算的值寫 `NA`，不寫 0；原因寫在 `na_reasons`。 |
| 標準差 | 一律使用母體標準差（`np.std`，ddof = 0）。 |
| 百分位數 | `np.percentile` 的預設線性內插。 |

---

## 2. 基本資訊（只有全圖）

| 指標 | 說明 |
|---|---|
| `width`、`height` | EXIF 校正後的寬、高（px） |
| `total_pixels` | 寬 × 高。第 10 節探索家族的 **Resolution** 就是這個值（PROGRESS.md D4） |
| `aspect_ratio` | 寬 / 高 |
| `file_size_bytes` | 原始檔案大小 |
| `original_channels` | OpenCV 以 `IMREAD_UNCHANGED` 解碼後的通道數（1 灰階、3 彩色、4 含 Alpha） |
| `original_bit_depth` | 8 或 16。16-bit 以 `round(value / 257)` 轉成 8-bit |
| `file_format` | 依檔案簽章（開頭位元組）判斷，不看副檔名 |
| `exif_orientation` | EXIF Orientation（1～8），沒有時為 1 |
| `alpha_all_opaque` | 4 通道時 Alpha 是否全部 = 最大值。分析時 Alpha 直接去掉，不和背景混色 |

---

## 3. 色彩

### RGB
OpenCV 讀進來的通道順序是 **B、G、R**。程式先明確取出對應通道（R = 第 2 個通道），再以 RGB 名稱輸出 `rgb_r_mean`、`rgb_r_std` 等。

### HSV（OpenCV 範圍：H 0～179，S、V 0～255）
- **色相要用環狀平均（Circular Mean）**：色相是一個圓，H = 2 和 H = 178 其實都是紅色，一般平均會得到 90（綠色），是錯的。
  - θ = 2π × H / 180
  - Mean = atan2(Σsin θ, Σcos θ)，再換回 0～179
- **只對 S ≥ 40 且 V ≥ 40 的像素計算色相**（太灰或太暗的像素，色相沒有意義）。
  這兩個門檻放在 `config/settings.py`，**是本專案的操作性設定，不是標準**。
- `hue_valid_pixel_ratio`：有效像素佔全部像素的比例。有效像素為 0 → 色相填 NA。
- 若有效像素的色相平均分布在整個圓上（平均向量長度 ≈ 0），平均方向沒有定義 → 填 NA。
- S、V 使用一般平均與標準差（全部像素）。

### Lab
OpenCV 的 8-bit Lab 為了存進 0～255 的 uint8，會把 L 放大、把 a、b 加上 128。**程式輸出換算回標準單位的值**：
- L* = L_opencv × 100 / 255（範圍 0～100）
- a* = a_opencv − 128
- b* = b_opencv − 128

不換算的話，L 的數值無法和文獻中的 L*（0～100）對照，a*、b* 的正負號（偏紅／偏綠、偏黃／偏藍）也會消失。
限制：OpenCV 假設輸入是 sRGB、D65 白點；相機的實際色彩空間沒有校正。

---

## 4. 亮度與對比

| 指標 | 公式 |
|---|---|
| `brightness` | 灰階平均（0～255） |
| `gray_std` | 灰階標準差（整體對比） |
| `gray_p5`、`gray_p95` | 灰階第 5、第 95 百分位數 |
| `dynamic_range` | P95 − P5 |
| `local_contrast_mean／median／std` | 把灰階圖切成不重疊的 16×16 區塊，計算每塊的標準差，再取平均／中位數／標準差 |
| `local_contrast_block_count` | 實際納入計算的區塊數 |

**Local Contrast 的邊界處理**：圖片寬高通常不是 16 的倍數，最右邊和最下面會有不完整的區塊。
這些不完整區塊**也納入**；但寬或高小於 4 px 的殘塊**略過**，因為只有 1～3 px 寬的區塊，標準差主要反映少數幾個像素，數值不穩定。
例：36×36 的圖 → 16、16、4 → 3 × 3 = 9 塊；35×35 的圖 → 最後只剩 3 px → 略過 → 2 × 2 = 4 塊。

---

## 5. 清晰度與邊緣

| 指標 | 計算方式 |
|---|---|
| `sharpness_laplacian_var` | `cv2.Laplacian(gray, cv2.CV_64F, ksize=3).var()`。本專案只保留這一個 Sharpness 指標 |
| `tenengrad` | Sobel X、Y（`CV_64F`、ksize = 3），計算 Gx² + Gy² 的平均 |
| `edge_density` | 直接對 uint8 灰階圖做 `Canny(100, 200)`，不先模糊；邊緣像素數 / 總像素數 |

限制：
- 三個指標都對雜訊敏感，也受內容影響（文字越多、背景越複雜，數值越大），不同內容的圖片不能單純用數值大小判斷誰比較清楚。
- OpenCV `ksize=3` 的 Laplacian 核是 `[[2,0,2],[0,-8,0],[2,0,2]]`，對 1 px 交錯的棋盤格紋理反應為 0（單元測試已確認）。

---

## 6. 雜訊與 SNR

1. 灰階轉 float64
2. `cv2.GaussianBlur(gray, (0, 0), sigmaX=1)`
3. Residual = Gray − Blurred
4. MAD = Median(|Residual − Median(Residual)|)
5. `noise_estimate` = MAD / 0.6745
6. `snr_db` = 20 × log10(Gray Std / Noise Estimate)；Noise Estimate ≤ 0 或 Gray Std = 0 時填 NA

**名稱是 Estimated High-frequency Noise Proxy（高頻雜訊代理值），不是感測器雜訊。**
高斯模糊會把所有細小的亮暗變化去掉，所以**文字邊緣也會進入高頻殘差**，讓這個值變大。
另外，大面積純色的圖片，殘差多數是 0，MAD 可能等於 0，此時 SNR 填 NA。

---

## 7. FFT 頻譜統計

1. 灰階轉 float64，減去平均值
2. 乘上 2D Hann Window：`np.outer(np.hanning(h), np.hanning(w))`（減少邊界不連續造成的假高頻）
3. `np.fft.fft2`，Power = |F|²
4. 頻率用 `np.fft.fftfreq`（cycles/pixel），r = sqrt(fx² + fy²)
5. 排除 DC（r = 0）後計算：
   - `fft_high_frequency_ratio` = Σ Power(r ≥ 0.25) / Σ Power(r > 0)
   - `fft_spectral_centroid` = Σ(r × Power) / Σ Power（r > 0）

**FFT 統計不是 MTF，也不是真實光學解析度。**
不同大小的影像，頻率解析度（每個頻率格子的間距 = 1 / 影像邊長）不同，ROI 或圖片之間的比較要謹慎。
排除 DC 後總能量為 0（影像沒有任何亮度變化）時填 NA。

---

## 8. OCR 偵測模型的輸入尺寸與放大倍率（研究條件）

這組數值不是影像品質指標，而是 **OCR 的研究條件**：PP-OCRv5 偵測模型看到的不是原圖，而是 PaddleOCR 內部縮放後的圖。
欄位在 `results/csv/ocr_results.csv`，**全部從 PaddleX 的實際執行流程記錄，不是用公式自行推算**
（程式在 PaddleX 的縮放前處理外面包一層只讀取、不修改的記錄器，見 `ocr_engine.install_det_input_recorder()`）。

| 欄位 | 說明 |
|---|---|
| `det_original_height`、`det_original_width` | PaddleX 收到的原圖高、寬（程式會檢查和 image_io 讀出的尺寸相同） |
| `det_padded` | PaddleX 是否在縮放前先補黑邊。PaddleX 的規則：高 + 寬 < 64 px 時，補到至少 32×32 |
| `det_padded_height`、`det_padded_width` | 補邊後的尺寸；`det_padded = no` 時為 NA（沒有補邊，不適用） |
| `det_input_height`、`det_input_width` | 實際送進偵測模型的影像高、寬 |
| `det_scale_factor_h`、`det_scale_factor_w` | PaddleX 回傳的高、寬方向縮放比例（後處理用它把偵測框換回原圖座標）。大於 1 = 放大 |
| `det_scale_factor` | **原圖短邊方向**的縮放比例（`limit_type = min` 以短邊為基準決定放大多少）。短邊是高就取 `det_scale_factor_h`，短邊是寬就取 `det_scale_factor_w` |

縮放規則（`text_det_limit_side_len = 64`、`text_det_limit_type = min`）：
- 原圖短邊 < 64 px：放大到短邊約 64 px。
- 縮放後的寬、高再各自四捨五入到 32 的倍數，所以**高、寬兩個方向的比例通常不同**；短邊 ≥ 64 px 的圖也可能被放大或縮小（例如 427×356 → 416×352，比例約 0.97～0.99；143×80 → 128×64，比例 0.80）。
- 補邊時，比例是相對於補邊後的圖計算，但補的黑邊在右邊和下面，原圖內容實際被放大的倍數就是這個比例。

**為什麼重要**：小圖被放大後，文字筆畫會變粗、變模糊（內插），也可能讓原本偵測不到的小字被偵測到。
放大倍率是研究條件之一，**可能和 OCR 表現有關**；Phase 3 分析影像品質與 OCR 正確率的關係時，要注意它和圖片大小、文字大小高度相關，不能當成獨立的因素。

**`det_scale_factor` 只影響偵測階段**（找出文字框的位置）。辨識階段（讀出文字）的縮放方式不同，見第 9 節。

---

## 9. OCR 辨識模型的輸入尺寸（研究條件）

PP-OCRv5 的辨識模型**不是**讀偵測階段放大後的圖，而是：

1. **從原圖裁切文字框**：偵測框的座標先換回原圖座標，再用偵測框的最小外接旋轉矩形，從**原圖**（不是偵測用的放大圖）做透視裁切（`cv2.warpPerspective`，`INTER_CUBIC`，邊界用 `BORDER_REPLICATE`）。
   裁切結果的高 / 寬 ≥ 1.5 時（例如直書文字），會先旋轉 90 度再辨識。
2. **縮放到固定高度 48 px**：每個裁切圖等比例縮放，讓高度 = 48 px（`cv2.resize`，預設雙線性內插）。
   - 縮放後寬度 = ⌈48 × 裁切寬 / 裁切高⌉。
   - 寬度不足 320 px 時，右邊補 0 到 320 px；寬高比 > 320 / 48（約 6.67）時，寬度 = 48 × 寬高比（不補到 320），上限 3200 px。
   - 同一批（一批最多 6 個裁切圖）會再補 0 到該批最寬的寬度。
3. 所以辨識階段的放大倍率 = **48 / 裁切圖高度**，和 `det_scale_factor` 無關。

| 項目 | 數值 | 來源（已安裝版本，2026-11-28 讀取） |
|---|---|---|
| 辨識輸入尺寸 `image_shape` | **[3, 48, 320]**（通道、高、寬） | `C:\Users\User\.paddlex\official_models\PP-OCRv5_mobile_rec\inference.yml` 的 `PreProcess` → `RecResizeImg.image_shape` |
| 執行時實際使用的值 | `rec_image_shape = [3, 48, 320]`、`input_shape = None`（不使用固定尺寸模式）、`max_imgW = 3200` | 建立 PaddleOCR 後讀取 paddlex 3.7.2 `OCRReisizeNormImg` 物件 |
| 每批裁切圖數 | 6 | 同上，辨識模型的 `batch_sampler.batch_size` |
| 裁切方式 | `det_box_type = quad`（四點框，最小外接矩形裁切） | 同上，`CropByPolys` |

實測（sign_30.png，97×150 px）：3 個裁切圖 12×24、16×39、32×123 px，送進辨識模型的張量都是 3×48×320
（12 px 高的裁切圖在辨識階段被放大 4 倍；同一張圖在偵測階段的 `det_scale_factor` = 0.9897，`ocr_results.csv` RUN_20261128_231709）。

**注意**：
- 裁切圖來自偵測框，偵測框經過 unclip 擴張（`text_det_unclip_ratio = 1.5`），所以裁切圖高度 ≠ 字高。
- 本專案**沒有**把每個裁切圖的尺寸寫進結果 CSV；上表數值只用來說明研究條件。
- 每個區域辨識前**是否被旋轉 90 度**有記錄（`regions_json` 的 `rotated_before_rec`、每張圖的 `rec_rotated_region_count`），從 PaddleX 執行流程讀出，說明見 OCR_GUIDE.md 第 6 節。

---

## 10. 偵測區域短邊 `detection_region_short_side`（PROGRESS.md D17）

欄位在 `results/csv/ocr_results.csv`。

| 項目 | 說明 |
|---|---|
| 公式 | 每個偵測框先算 Width = (上邊長 + 下邊長) / 2、Height = (左邊長 + 右邊長) / 2（同 OCR_GUIDE.md 第 5 節），取 **min(Width, Height)**；再取這張圖所有偵測框的**中位數** |
| 單位 | px（原圖座標） |
| 人話解釋 | 文字框比較窄的那一邊有多長，用來粗略估計文字大小 |
| 橫書 | 短邊 ≈ **字高** |
| 直書 | 短邊 ≈ **字寬**（直書框的 Height 是整欄長度，例：sign_38「檳榔」Height 133.0 px、短邊 88.0 px） |
| NA | OCR 沒有輸出任何文字區域時（原因寫在 `region_size_na_reason`） |
| 限制 | 偵測框經過 unclip 擴張（1.5），**不是真實字高／字寬**；只有 1 個字的框，寬高接近，短邊和方向無關；中文字寬高大致相同，但英文、數字的字寬比字高小，混在同一張圖時會拉低中位數 |

為什麼要有這個欄位：本資料很多路牌是直書，`detection_region_height_median` 在直書時量到的是整欄長度，和橫書的字高不能比較。
Phase 3 探索家族改用 `detection_region_short_side`（取代 Detection Region Height）；`detection_region_height_*` 保留在 CSV 中。

實際結果（RUN_20261129_001020）：57 張有值，中位數 27.3 px（最小 10.0、最大 88.0）；同一批圖的 height 中位數 43.2 px（最大 329.3）。

---

## 11. ROI 指標 `roi_metrics.csv`（`--stage roi_analysis`）

- ROI = 整張裁切圖（PROGRESS.md D9）：`roi_x_min = 0`、`roi_y_min = 0`、`roi_x_max = 寬`、`roi_y_max = 高`（max 不含），`roi_area = 寬 × 高`。
- 指標欄位名稱和 `image_metrics.csv` 相同（第 3～7 節，不含第 2 節的基本資訊），用同一個函式、同一份陣列計算，所以數值相同。
- `roi_type`、`text_direction`：從 `sign_roi.csv` 讀取。空白、值不正確、或圖片 SHA256 和 `sign_roi.csv` 記錄不同時輸出 NA，原因在 `label_na_reason`。
- ROI 指標的主要分析只用 `roi_type = SINGLE`；COMPOSITE 列出數量並另附比較（規格第 10 節）。
- 限制：ROI 含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。

---

## 12. 人工字元框統計與 Coverage `character_stats.csv`（`--stage evaluation`）

逐字框（只有 Pilot 圖片）的統計。**這是真實字高、字寬的唯一來源**（偵測框尺寸都包含 unclip 擴張）。
框可能是手動畫的，或是自動草稿經使用者逐框確認的（第 13 節）；**兩種都只有 verified 的框才納入**。

### 哪些框會納入
- 只用 `box_status = verified` 的框；draft 只計數。
- 框記錄的 SHA256 和目前圖片不同（`stale_box_count`）、座標超出圖片或寬高 < 1（`invalid_box_count`）→ 不納入，只計數。
- 字元分類（PROGRESS.md D22）：**中文字** = Unicode 漢字（CJK 統一表意文字，含擴充區與相容表意文字）；**數字** = NFKC 後的 0～9；`?`；**其他**（英文字母、標點、多個字元等，依 D16 不應出現，不納入，`other_box_count` 計數）。

### 三組統計

| 組（欄位前綴） | 包含 | 用途 |
|---|---|---|
| `chinese_only_*` | 中文字 | **主要字元尺寸指標**；分析 B（CLEAR 的 CER 相關性） |
| `all_boxes_*` | 中文字 + 數字 + `?` | 分析 A（可讀性比較） |
| `digits_*` | 數字 | 另外列出 |

每組：`count`、`height_min／median／mean／max`、`width_median／mean`、`area_median／mean`。
- Width = x_max − x_min、Height = y_max − y_min（px，座標 max 不含，所以相減就是像素數）。
- Area = Width × Height：**框的面積，不是筆畫實際佔用的像素數**。
- 沒有框的組：`count = 0`，其餘為 NA（原因在 `na_reason`）。`?` 框數量另外在 `question_box_count`。

### Character Box Coverage

```
Coverage = (中文字 + 數字 + ? 框數) / verified Ground Truth（正規化後）中「中文字 + 數字 + ?」的數量 × 100%
```
- 分子 `coverage_numerator`、分母 `coverage_denominator`（= `gt_chinese_count` + `gt_digit_count` + `gt_question_count`）分開記錄。
- **分母包含 Ground Truth 中的 `?`（PROGRESS.md D27，取代 D22 的分母）。假設：Ground Truth 中的 `?` 都代表中文字或數字**
  （目前 Pilot 符合；非 Pilot 的 sign_17 中 `?` 代表英文 g，不符合這個假設）。每張圖片報告與資料集摘要都會註明這個假設。
- Ground Truth 的正規化和 OCR 評估相同（NFKC → 移除空白）；英文字母、標點、符號不計入分母。
- 沒有 verified Ground Truth，或分母為 0 → NA。可以超過 100%（框比字多），不截斷；**超過 100% 時終端機與報告會警告並列出圖片名稱**：「可能有重複框或框錯字，請檢查標註」（PROGRESS.md D24）。

### 限制
- **Pilot 不代表整個資料集**：選樣參考了 OCR 結果，也排除了字糊掉的圖（PROGRESS.md D15）。
- Pilot 的字元尺寸與 CER／Hit Rate 的關係**即使 N ≥ 5 也只能描述，不可推論**。
- 字元框是人工判斷「緊貼筆畫外緣」，小圖（例如短邊 < 32 px）的框邊界誤差相對較大。
- 字元框的來源（手動、自動草稿後人工確認）記錄在 `annotation_method`；自動輔助可能帶來的系統誤差見第 13 節。

---

## 13. 字元框的產生方式與人工確認原則（PROGRESS.md D25、D26）

### 產生方式
字元框有兩種來源（`character_boxes.csv` 的 `annotation_method`）：

| 來源 | 說明 |
|---|---|
| `manual` | 使用者在框選工具中手動畫的框 |
| `auto_draft` | 程式自動產生（`--stage auto_boxes`），使用者檢查後沒有改邊界或字 |
| `auto_edited` | 程式自動產生，使用者拖曳過邊界或改過字 |

自動草稿（`src/auto_character_boxes.py`）只用三種輸入：原始圖片、verified 的 Ground Truth（中文字、數字、`?`，決定框數 N 與每個框的字）、
`sign_roi.csv` 的 `text_direction`。**不使用任何 OCR 結果**，也不使用深度學習模型或 Vision API。步驟：

1. **文字強度**：灰階圖與「把字抹掉的背景」的亮度差。背景用形態學 closing（暗字亮底）或 opening（亮字暗底）估計：比核小的筆畫被抹掉，比核大的底板、陰影留在背景。
2. **二值化**：在強度的幾個百分位數中，選「不碰圖片邊緣的連通元件總面積最大」的門檻；和路牌邊框連在一起的字，再逐步提高門檻分離出來（只採用落在文字行內的部分）。
3. **分行**（直書是分欄）；行高 < 最大行高 × 0.72 的行視為英文（或其他小字），整行不框；0.72～0.85 之間的行照框但標記 low_confidence。
4. **切字與配字**：同一行內，閱讀方向重疊的筆畫合成一段，並在投影的山谷先切開；
   再用動態規劃把段依閱讀順序配給 Ground Truth 的字（一個字可由幾段合成；雜點、箭頭可略過；某個字找不到時記為缺字）。
   配對罰分 = 合成後沿閱讀方向的長度與「預期字大小」的差距（預期字大小 = 行高 × 0.95，再依這張圖實際配到的字形比例校正一次）。
5. **亮暗與尺度**：暗字／亮字 × 7 種背景核大小（9～79 px）全部試，取總罰分最低的組合。
6. **貼緊筆畫**：每個字在自己的小範圍內（不超過前後字、離初步筆畫 ≤ 行高 × 0.1），
   以「這個字筆畫強度第 90 百分位數的一半」為邊緣門檻（半高寬），取筆畫像素的外接矩形。這一步用的背景核 = 最大行高 × 2。
7. **數字**：一串連續數字先當成一格，再依左右的空隙切成每個數字一個框（橫書、直書的數字都是左右並排）。

所有參數都在 `config/settings.py` 第 9 節（`AUTO_BOX_*`），是依 Pilot 與合成圖片調整的**操作性設定，不是標準**。
合成圖片測試（`tests/test_auto_character_boxes.py`）：清晰圖片四條邊誤差 0 px，模糊（σ = 0.7）加雜訊後 ≤ 1 px。
真實圖片唯一的人工參考是使用者手動框的 sign_01 兩個字：8 條邊中 4 條相同、4 條差 1 px（自動框略小）。
**邊緣門檻 0.5 是用這兩個手動框校準的（PROGRESS.md C30、D30），所以這個比較不是獨立驗證。
自動框的準確度以使用者檢查完成後的修正量統計（第 14 節）為準。**

程式**不確定時一律標記 `low_confidence`**（原因寫在 `auto_reason`，見 USER_GUIDE 7.5），不猜。

### 人工確認原則
- 自動框一律存成 **draft**，程式不會設成 verified。
- **字元尺寸統計（第 12 節）只用 verified 的框**；verified 代表使用者已經**逐框**檢查過字與四條邊。
- 不可以沒看就整張 verified（工具在還有 draft 自動框時按「本張全部 → verified」會再要求確認）。
- 自動結果太差時，使用者可以刪掉重新手動框選（新框為 `manual`）。

### 自動輔助可能帶來的系統誤差（解讀字元尺寸時要注意）
1. **錨定效應**：使用者看到現成的框，傾向「差不多就接受」。自動框若系統性偏小（或偏大）1 px，最終的 verified 框可能也跟著偏。
   對小字（例如 10～15 px 高）1 px 就是 7～10% 的字高。
2. **邊緣定義不同**：程式用「筆畫對比的一半」當邊緣；人眼看模糊的字時，可能把淡淡的邊緣也算進去（或不算）。
   同一張圖中，自動框（被接受的）與手動框可能用了不同的邊緣標準。
3. **錯誤不是隨機的**：自動草稿在模糊、低對比、字和邊框黏在一起、直書多欄、有陰影的圖片比較容易出錯（low_confidence 也集中在這些圖）。
   這些圖的人工修正量較大，若修正不完整，誤差會和影像品質相關，進而影響「字元尺寸 vs 影像品質／CER」的描述。
4. **選樣**：含 `*` 或空白 Ground Truth 的圖片沒有自動草稿；已有手動框的圖片也沒有。不同圖片的框來源不同。
5. **一致性**：同一套規則產生的框比人工更一致（變異較小），所以 auto_draft 比例高時，字元尺寸的變異可能被低估。

**怎麼量化**：用第 14 節的修正量統計（`auto_draft` 被直接接受的比例、寬高差、IoU，normal 與 low_confidence 分開），
Phase 3 報告必須同時列出每種來源的框數與比例，並說明以上限制。

---

## 14. 自動框的人工修正量 `auto_box_review_*.csv`（`--stage evaluation`）

使用者檢查完成後，比較每個自動框「產生時的座標（`auto_*`）」與「最終 verified 的座標」。

- 納入：`box_status = verified`、SHA256 和目前圖片相同、座標合理的框（同第 12 節）。draft 框只計數。
- `auto_box_review_boxes.csv`：每個「自動產生且已 verified」的框一列：
  - `width_diff_px` = 最終寬 − 自動寬；`height_diff_px` = 最終高 − 自動高（正值 = 使用者把框放大）。
  - `left_shift_px`、`top_shift_px`、`right_shift_px`、`bottom_shift_px` = 最終 − 自動（正值 = 往右或往下移）。
  - `iou` = 交集面積 / 聯集面積（1 = 完全沒改）。
- `auto_box_review_summary.csv`（欄位 `group, item, value, note`）：
  - `verified_boxes`：verified 框總數，`auto_draft`／`auto_edited`／`manual` 的數量與百分比。
  - `draft_boxes`：還沒 verified 的框數（依來源）。
  - `auto_all`、`auto_normal`、`auto_low_confidence`：框數、座標完全沒改的數量、各差異的平均／中位數／最小／最大、|寬度差|與|高度差|的平均。
- 限制：被刪除的自動框不會留下紀錄（刪掉重畫的算 `manual`），所以 `auto_edited` 的修正量只代表「保留下來的自動框」。
  Pilot 有選樣偏誤，這些數字只描述這次 Pilot 的修正量。

---

## 15. 怎麼查看與重算指標

1. 只重算影像指標（不跑 OCR）：

```powershell
.venv\Scripts\python.exe src\main.py --stage image_analysis
```

```powershell
.venv\Scripts\python.exe src\main.py --stage roi_analysis
```

2. 結果：全圖指標在 `results/csv/image_metrics.csv`，ROI 指標在 `results/csv/roi_metrics.csv`，每個指標的完整說明在 `results/csv/metrics_dictionary.csv`（可以用 Excel 開啟）。
3. NA 的原因寫在同一列的 `na_reasons`（ROI 標記的 NA 寫在 `label_na_reason`）。
4. 單張圖片：打開 `results/reports/per_image/<圖片名稱>.md`，每個指標旁邊有人話解釋與 NA 原因。
5. 指標有快取：圖片內容（SHA256）、計算參數、套件版本都沒變時直接使用快取；`computed_in_run_id` 欄位是實際計算的那次執行。
   想強制全部重算，刪除 `results/cache/` 後再執行。
6. 不要用「數值大／小」直接判斷圖片好壞：本專案沒有好壞門檻，而且 Sharpness 等指標會受圖片大小與內容影響（第 5 節、PROGRESS.md 第 4 節）。
