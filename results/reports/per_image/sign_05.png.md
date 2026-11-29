# sign_05.png

## 1. 影像品質（全圖）

- SHA256：`d4948c29b2799de396d816733b75b85ec29c2e6fa5708a3e424ed4bda20d1cce`
- 產生於 Run ID：RUN_20261128_231709

### 基本資訊

| 指標 | 中文名稱 | 數值 | 單位 | 人話解釋 |
|---|---|---|---|---|
| `width` | 寬度 | 117 | px | 圖片橫向有幾個像素 |
| `height` | 高度 | 100 | px | 圖片縱向有幾個像素 |
| `total_pixels` | 總像素數（Resolution） | 11700 | px | 圖片一共有多少個像素點 |
| `aspect_ratio` | 長寬比 | 1.1700 | 無單位 | 大於 1 是橫長的圖，小於 1 是直長的圖 |
| `file_size_bytes` | 檔案大小 | 13812 | bytes | 檔案佔用多少儲存空間 |
| `original_channels` | 原始通道數 | 4 | 個 | 原檔是灰階、彩色，還是有透明度的彩色圖 |
| `original_bit_depth` | 原始位元深度 | 8 | bit | 原檔每個顏色可以分成幾階（8 bit = 256 階） |
| `file_format` | 檔案格式 | PNG | 無 | 檔案實際是什麼格式（不看副檔名） |
| `exif_orientation` | EXIF 方向 | 1 | 無 | 相機記錄的拍攝方向；1 代表不需要旋轉 |
| `alpha_all_opaque` | Alpha 是否全部不透明 | yes | yes／no／NA | yes 代表去掉透明度不會改變圖片外觀 |

### 品質指標

本專案的 ROI 等於整張裁切圖，所以這裡的數值同時就是 ROI 指標（見 docs/PROGRESS.md）。數值沒有「好／壞」門檻，只用來和其他圖片比較。

| 指標 | 中文名稱 | 數值 | 單位 | 人話解釋 |
|---|---|---|---|---|
| `rgb_r_mean` | 紅色通道平均 | 100.8672 | 0～255 | 整張圖偏不偏紅 |
| `rgb_r_std` | 紅色通道標準差 | 30.1236 | 0～255 | 紅色在圖中是一致還是深淺差很多 |
| `rgb_g_mean` | 綠色通道平均 | 148.2166 | 0～255 | 整張圖偏不偏綠 |
| `rgb_g_std` | 綠色通道標準差 | 19.5529 | 0～255 | 綠色在圖中是一致還是深淺差很多 |
| `rgb_b_mean` | 藍色通道平均 | 159.5732 | 0～255 | 整張圖偏不偏藍 |
| `rgb_b_std` | 藍色通道標準差 | 21.7850 | 0～255 | 藍色在圖中是一致還是深淺差很多 |
| `hsv_h_circular_mean` | 色相環狀平均 | 96.4691 | 0～179（OpenCV） | 圖中鮮豔部分的主要顏色（約 0 紅、30 黃、60 綠、120 藍） |
| `hue_valid_pixel_ratio` | 色相有效像素比例 | 0.9831 | 0～1 | 圖中有多少比例是夠鮮豔、夠亮、能判斷顏色的像素 |
| `hsv_s_mean` | 飽和度平均 | 96.4217 | 0～255 | 整張圖的飽和度高不高 |
| `hsv_s_std` | 飽和度標準差 | 26.1732 | 0～255 | 圖中飽和度的差異大不大 |
| `hsv_v_mean` | 明度平均 | 159.5732 | 0～255 | 整張圖的明度高不高 |
| `hsv_v_std` | 明度標準差 | 21.7850 | 0～255 | 圖中明度的差異大不大 |
| `lab_l_mean` | Lab L* 平均 | 58.5884 | L*：0～100；a*、b*：約 −128～127 | 整張圖在「感知亮度（0 黑～100 白）」上的平均位置 |
| `lab_l_std` | Lab L* 標準差 | 7.8203 | 同平均 | 圖中「感知亮度（0 黑～100 白）」的差異大不大 |
| `lab_a_mean` | Lab a* 平均 | -12.7384 | L*：0～100；a*、b*：約 −128～127 | 整張圖在「綠（負）到紅（正）的色彩軸」上的平均位置 |
| `lab_a_std` | Lab a* 標準差 | 5.6823 | 同平均 | 圖中「綠（負）到紅（正）的色彩軸」的差異大不大 |
| `lab_b_mean` | Lab b* 平均 | -10.9242 | L*：0～100；a*、b*：約 −128～127 | 整張圖在「藍（負）到黃（正）的色彩軸」上的平均位置 |
| `lab_b_std` | Lab b* 標準差 | 1.2401 | 同平均 | 圖中「藍（負）到黃（正）的色彩軸」的差異大不大 |
| `brightness` | 亮度 | 135.3666 | 0～255 | 整張圖平均來說有多亮 |
| `gray_std` | 灰階標準差（整體對比） | 22.3335 | 0～255 | 整張圖亮暗差異大不大 |
| `gray_p5` | 灰階第 5 百分位數 | 114.0000 | 0～255 | 圖中「偏暗部分」的亮度 |
| `gray_p95` | 灰階第 95 百分位數 | 200.0000 | 0～255 | 圖中「偏亮部分」的亮度 |
| `dynamic_range` | 動態範圍 | 86.0000 | 0～255 | 最亮和最暗（排除極端值）差多少 |
| `local_contrast_mean` | 局部對比平均 | 15.5181 | 0～255 | 在小範圍內，亮暗變化平均有多大（文字筆畫和底色的差異會讓它變大） |
| `local_contrast_median` | 局部對比中位數 | 11.2815 | 0～255 | 一般區塊的局部對比，不受少數特別高的區塊影響 |
| `local_contrast_std` | 局部對比標準差 | 11.3144 | 0～255 | 有些區塊對比很高、有些很低，差異大不大 |
| `local_contrast_block_count` | 局部對比區塊數 | 56 | 個 | 局部對比是由幾個區塊算出來的 |
| `sharpness_laplacian_var` | 清晰度（Laplacian 變異數） | 3526.7019 | 灰階值² | 邊緣越銳利、細節越多，這個值越大；模糊的圖這個值小 |
| `tenengrad` | Tenengrad 梯度能量 | 4990.9530 | 灰階值² | 亮暗變化有多陡；邊緣越清楚越大 |
| `edge_density` | 邊緣密度 | 0.0357 | 0～1 | 畫面中有多少比例是「邊」 |
| `noise_estimate` | 高頻雜訊代理值（Estimated High-frequency Noise Proxy） | 1.0441 | 灰階值 | 細小、快速的亮暗跳動有多大 |
| `snr_db` | 訊雜比 | 26.6047 | dB | 畫面的亮暗差異相對於細小跳動有多大 |
| `fft_high_frequency_ratio` | 高頻能量比例 | 0.0119 | 0～1 | 畫面中細小變化佔全部變化的比例 |
| `fft_spectral_centroid` | 頻譜重心 | 0.0779 | cycles/pixel | 畫面的變化「平均」偏細還是偏粗 |

**NA 原因**：本圖片沒有 NA 的品質指標。

## 2. OCR 結果（PP-OCRv5 Mobile，CPU）

- OCR 文字（由上到下、同一行由左到右串接）：（沒有輸出文字）
- 文字區域數：0（其中文字為空字串：0）
- 平均 region confidence：NA（Confidence 不等於正確率，也不是每個字的信心分數）
- OCR 時間：0.0261 秒（只計 predict，不含模型載入與 warm-up）
- 偵測模型輸入（從 PaddleX 執行流程記錄）：原圖 117×100 px → 實際輸入 128×96 px；放大倍率（短邊方向）0.9600（高 0.9600、寬 1.0940）；沒有補邊
- Detection Region Height（偵測區域高度，估計值）中位數／最小／最大：NA／NA／NA px
- Detection Region Short Side（每個偵測框的短邊，取中位數；橫書 ≈ 字高、直書 ≈ 字寬）：NA px
- 辨識前被旋轉 90 度的區域數（從 PaddleX 執行流程記錄）：0
- Detection Region Area 中位數／最大：NA／NA px²
- 尺寸 NA 原因：OCR 沒有輸出任何文字區域
- 注意：偵測框經過 unclip 擴張（unclip_ratio = 1.5），偵測區域高度不是字高。

## 3. Ground Truth 與正式評估

- 審核狀態（review_status）：verified
- 可讀性分類（readability_status）：PARTIAL
- 圖片檔案狀態（file_status）：present
- Ground Truth：三? Sanyi
- 評估狀態：na_partial
- NA 原因：PARTIAL：Ground Truth 不完整，CER、Hit Rate、Exact Match、Unordered Hit Rate 不計算
- N／S／D／I：NA／NA／NA／NA
- CER：NA%；Character Hit Rate：NA%；Exact Match：NA
- AI 草稿：沒有（VISION_API_MODE = off）

## 4. ROI 與字元尺寸

### ROI（sign_roi.csv）

- ROI 範圍：整張裁切圖（x 0～117、y 0～100，max 不含；117×100 px）。ROI 指標 = 第 1 節的全圖品質指標。
- 路牌類型（roi_type）：SINGLE
- 文字方向（text_direction）：H

### 字元尺寸（人工字元框）

> Pilot 資料用於工具驗證與初步探索，**不代表整個資料集**；選樣時參考了 OCR 結果，也排除了字糊掉的圖。字元尺寸與 CER／Hit Rate 的關係**只能描述，不可推論**（PROGRESS.md D15）。

- verified 框 2 個（draft 0、SHA256 不符 0、內容不合理 0）；其中 `?` 框 1 個、其他（未納入）0 個

| 組別 | 用途 | 框數 | 高 最小／中位數／平均／最大（px） | 寬 中位數／平均（px） | 面積 中位數／平均（px²） |
|---|---|---|---|---|---|
| `chinese_only` | 主要字元尺寸指標（分析 B） | 1 | 17／17／17／17 | 18／18 | 306／306 |
| `all_boxes` | 中文字 + 數字 + ?（分析 A） | 2 | 17／19.00／19／21 | 18.50／18.50 | 352.50／352.50 |
| `digits` | 數字（另外列出） | 0 | NA／NA／NA／NA | NA／NA | NA／NA |

- 面積是框的面積（寬 × 高），不是筆畫實際佔用的像素數。
- Character Box Coverage：100.00%（分子 2 = 中文字 + 數字 + ? 框；分母 2 = verified Ground Truth 中的中文字 1 + 數字 0 + ? 1）
- 假設：Coverage 的分母包含 Ground Truth 中的 ?，假設這些 ? 都代表中文字或數字（目前 Pilot 符合；非 Pilot 的 sign_17 中 ? 代表英文 g，不符合這個假設）。
- NA 原因：沒有 verified 的數字框，digits 為 NA
