# sign_64.png

## 1. 影像品質（全圖）

- SHA256：`05a5e5381e4273f4daa7d5c4c19abe1b319b5911196687a44233d3296021e9ec`
- 產生於 Run ID：RUN_20261128_231709

### 基本資訊

| 指標 | 中文名稱 | 數值 | 單位 | 人話解釋 |
|---|---|---|---|---|
| `width` | 寬度 | 26 | px | 圖片橫向有幾個像素 |
| `height` | 高度 | 62 | px | 圖片縱向有幾個像素 |
| `total_pixels` | 總像素數（Resolution） | 1612 | px | 圖片一共有多少個像素點 |
| `aspect_ratio` | 長寬比 | 0.4194 | 無單位 | 大於 1 是橫長的圖，小於 1 是直長的圖 |
| `file_size_bytes` | 檔案大小 | 3335 | bytes | 檔案佔用多少儲存空間 |
| `original_channels` | 原始通道數 | 4 | 個 | 原檔是灰階、彩色，還是有透明度的彩色圖 |
| `original_bit_depth` | 原始位元深度 | 8 | bit | 原檔每個顏色可以分成幾階（8 bit = 256 階） |
| `file_format` | 檔案格式 | PNG | 無 | 檔案實際是什麼格式（不看副檔名） |
| `exif_orientation` | EXIF 方向 | 1 | 無 | 相機記錄的拍攝方向；1 代表不需要旋轉 |
| `alpha_all_opaque` | Alpha 是否全部不透明 | yes | yes／no／NA | yes 代表去掉透明度不會改變圖片外觀 |

### 品質指標

本專案的 ROI 等於整張裁切圖，所以這裡的數值同時就是 ROI 指標（見 docs/PROGRESS.md）。數值沒有「好／壞」門檻，只用來和其他圖片比較。

| 指標 | 中文名稱 | 數值 | 單位 | 人話解釋 |
|---|---|---|---|---|
| `rgb_r_mean` | 紅色通道平均 | 52.0670 | 0～255 | 整張圖偏不偏紅 |
| `rgb_r_std` | 紅色通道標準差 | 24.2026 | 0～255 | 紅色在圖中是一致還是深淺差很多 |
| `rgb_g_mean` | 綠色通道平均 | 56.2804 | 0～255 | 整張圖偏不偏綠 |
| `rgb_g_std` | 綠色通道標準差 | 26.8486 | 0～255 | 綠色在圖中是一致還是深淺差很多 |
| `rgb_b_mean` | 藍色通道平均 | 57.0050 | 0～255 | 整張圖偏不偏藍 |
| `rgb_b_std` | 藍色通道標準差 | 26.2568 | 0～255 | 藍色在圖中是一致還是深淺差很多 |
| `hsv_h_circular_mean` | 色相環狀平均 | 94.0100 | 0～179（OpenCV） | 圖中鮮豔部分的主要顏色（約 0 紅、30 黃、60 綠、120 藍） |
| `hue_valid_pixel_ratio` | 色相有效像素比例 | 0.1123 | 0～1 | 圖中有多少比例是夠鮮豔、夠亮、能判斷顏色的像素 |
| `hsv_s_mean` | 飽和度平均 | 35.2252 | 0～255 | 整張圖的飽和度高不高 |
| `hsv_s_std` | 飽和度標準差 | 26.7118 | 0～255 | 圖中飽和度的差異大不大 |
| `hsv_v_mean` | 明度平均 | 57.9411 | 0～255 | 整張圖的明度高不高 |
| `hsv_v_std` | 明度標準差 | 25.7866 | 0～255 | 圖中明度的差異大不大 |
| `lab_l_mean` | Lab L* 平均 | 22.9156 | L*：0～100；a*、b*：約 −128～127 | 整張圖在「感知亮度（0 黑～100 白）」上的平均位置 |
| `lab_l_std` | Lab L* 標準差 | 11.7913 | 同平均 | 圖中「感知亮度（0 黑～100 白）」的差異大不大 |
| `lab_a_mean` | Lab a* 平均 | -1.5813 | L*：0～100；a*、b*：約 −128～127 | 整張圖在「綠（負）到紅（正）的色彩軸」上的平均位置 |
| `lab_a_std` | Lab a* 標準差 | 2.3405 | 同平均 | 圖中「綠（負）到紅（正）的色彩軸」的差異大不大 |
| `lab_b_mean` | Lab b* 平均 | -1.0440 | L*：0～100；a*、b*：約 −128～127 | 整張圖在「藍（負）到黃（正）的色彩軸」上的平均位置 |
| `lab_b_std` | Lab b* 標準差 | 1.0567 | 同平均 | 圖中「藍（負）到黃（正）的色彩軸」的差異大不大 |
| `brightness` | 亮度 | 55.1086 | 0～255 | 整張圖平均來說有多亮 |
| `gray_std` | 灰階標準差（整體對比） | 25.9150 | 0～255 | 整張圖亮暗差異大不大 |
| `gray_p5` | 灰階第 5 百分位數 | 17.0000 | 0～255 | 圖中「偏暗部分」的亮度 |
| `gray_p95` | 灰階第 95 百分位數 | 96.0000 | 0～255 | 圖中「偏亮部分」的亮度 |
| `dynamic_range` | 動態範圍 | 79.0000 | 0～255 | 最亮和最暗（排除極端值）差多少 |
| `local_contrast_mean` | 局部對比平均 | NA | 0～255 | 在小範圍內，亮暗變化平均有多大（文字筆畫和底色的差異會讓它變大） |
| `local_contrast_median` | 局部對比中位數 | NA | 0～255 | 一般區塊的局部對比，不受少數特別高的區塊影響 |
| `local_contrast_std` | 局部對比標準差 | NA | 0～255 | 有些區塊對比很高、有些很低，差異大不大 |
| `local_contrast_block_count` | 局部對比區塊數 | NA | 個 | 局部對比是由幾個區塊算出來的 |
| `sharpness_laplacian_var` | 清晰度（Laplacian 變異數） | 13110.6816 | 灰階值² | 邊緣越銳利、細節越多，這個值越大；模糊的圖這個值小 |
| `tenengrad` | Tenengrad 梯度能量 | 12203.6427 | 灰階值² | 亮暗變化有多陡；邊緣越清楚越大 |
| `edge_density` | 邊緣密度 | 0.2413 | 0～1 | 畫面中有多少比例是「邊」 |
| `noise_estimate` | 高頻雜訊代理值（Estimated High-frequency Noise Proxy） | 9.1408 | 灰階值 | 細小、快速的亮暗跳動有多大 |
| `snr_db` | 訊雜比 | 9.0513 | dB | 畫面的亮暗差異相對於細小跳動有多大 |
| `fft_high_frequency_ratio` | 高頻能量比例 | NA | 0～1 | 畫面中細小變化佔全部變化的比例 |
| `fft_spectral_centroid` | 頻譜重心 | NA | cycles/pixel | 畫面的變化「平均」偏細還是偏粗 |

**NA 原因**：local_contrast_mean, local_contrast_median, local_contrast_std, local_contrast_block_count, fft_high_frequency_ratio, fft_spectral_centroid：影像短邊 26 px < 32 px

## 2. OCR 結果（PP-OCRv5 Mobile，CPU）

- OCR 文字（由上到下、同一行由左到右串接）：工速限
- 文字區域數：1（其中文字為空字串：0）
- 平均 region confidence：0.2960（Confidence 不等於正確率，也不是每個字的信心分數）
- OCR 時間：0.1301 秒（只計 predict，不含模型載入與 warm-up）
- 偵測模型輸入（從 PaddleX 執行流程記錄）：原圖 26×62 px → 實際輸入 64×160 px；放大倍率（短邊方向）2.4615（高 2.5806、寬 2.4615）；沒有補邊
- Detection Region Height（偵測區域高度，估計值）中位數／最小／最大：40.3／40.3／40.3 px
- Detection Region Short Side（每個偵測框的短邊，取中位數；橫書 ≈ 字高、直書 ≈ 字寬）：10.5 px
- 辨識前被旋轉 90 度的區域數（從 PaddleX 執行流程記錄）：1
- Detection Region Area 中位數／最大：424.5／424.5 px²
- 注意：偵測框經過 unclip 擴張（unclip_ratio = 1.5），偵測區域高度不是字高。

| 閱讀順序 | 文字 | Region Confidence | 偵測區域高度（px） |
|---|---|---|---|
| 1 | 工速限 | 0.2960 | 40.3 |

## 3. Ground Truth 與正式評估

- 審核狀態（review_status）：verified
- 可讀性分類（readability_status）：CLEAR
- 圖片檔案狀態（file_status）：present
- Ground Truth：工區速限
- 評估狀態：evaluated
- N／S／D／I：4／0／1／0
- CER：25.00%；Character Hit Rate：75.00%；Exact Match：0
- 人工備註（human_notes）：GT 由使用者授權修正：公→工（框選時確認）
- AI 草稿：沒有（VISION_API_MODE = off）

## 4. ROI 與字元尺寸

### ROI（sign_roi.csv）

- ROI 範圍：整張裁切圖（x 0～26、y 0～62，max 不含；26×62 px）。ROI 指標 = 第 1 節的全圖品質指標。
- 路牌類型（roi_type）：SINGLE
- 文字方向（text_direction）：V

### 字元尺寸（人工字元框）

> Pilot 資料用於工具驗證與初步探索，**不代表整個資料集**；選樣時參考了 OCR 結果，也排除了字糊掉的圖。字元尺寸與 CER／Hit Rate 的關係**只能描述，不可推論**（PROGRESS.md D15）。

- verified 框 4 個（draft 0、SHA256 不符 0、內容不合理 0）；其中 `?` 框 0 個、其他（未納入）0 個

| 組別 | 用途 | 框數 | 高 最小／中位數／平均／最大（px） | 寬 中位數／平均（px） | 面積 中位數／平均（px²） |
|---|---|---|---|---|---|
| `chinese_only` | 主要字元尺寸指標（分析 B） | 4 | 9／9.00／9.25／10 | 11.00／10.75 | 99.00／99.50 |
| `all_boxes` | 中文字 + 數字 + ?（分析 A） | 4 | 9／9.00／9.25／10 | 11.00／10.75 | 99.00／99.50 |
| `digits` | 數字（另外列出） | 0 | NA／NA／NA／NA | NA／NA | NA／NA |

- 面積是框的面積（寬 × 高），不是筆畫實際佔用的像素數。
- Character Box Coverage：100.00%（分子 4 = 中文字 + 數字 + ? 框；分母 4 = verified Ground Truth 中的中文字 4 + 數字 0 + ? 0）
- 假設：Coverage 的分母包含 Ground Truth 中的 ?，假設這些 ? 都代表中文字或數字（目前 Pilot 符合；非 Pilot 的 sign_17 中 ? 代表英文 g，不符合這個假設）。
- NA 原因：沒有 verified 的數字框，digits 為 NA
