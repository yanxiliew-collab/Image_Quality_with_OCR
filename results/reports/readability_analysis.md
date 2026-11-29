# 分析 A：影像品質與人類可讀性

- 報告產生的 Run ID：RUN_20261129_180257；統計值來自 `results/csv/analysis_a_readability.csv`（run_id 欄位是產生該 CSV 的 correlation 階段）。
- **只做描述統計，不做顯著性檢定**（規格 10.1）。數值沒有「好／壞」門檻。
- 分析單位是圖片；字元高度先彙整成每張圖片的中位數（character_stats.csv）。

## 1. 樣本

樣本：`review_status = verified`，且可讀性是 CLEAR、PARTIAL、UNREADABLE（不納入：NO_TEXT 0 張、NOT_A_SIGN 0 張）。ROI 指標的主要分析只用 `roi_type = SINGLE`；包含 COMPOSITE 的結果放在第 3 節作比較（規格第 10 節）。

| 樣本範圍 | CLEAR | PARTIAL | UNREADABLE | 合計 | 不同 group 數 | group_id 為 NA |
|---|---|---|---|---|---|---|
| SINGLE | 40 | 15 | 2 | 57 | 55 | 0 |
| SINGLE+COMPOSITE | 45 | 19 | 3 | 67 | 64 | 0 |

- COMPOSITE 10 張：sign_13.png、sign_18.png、sign_19.png、sign_20.png、sign_25.png、sign_42.png、sign_44.png、sign_46.png、sign_52.png、sign_63.png。COMPOSITE 的 ROI（= 整張圖）包含路牌之間的背景，品質數值會受污染。
- 「不同 group 數」小於圖片數，代表有同一塊路牌的多張圖片在同一分類（D13）。

## 2. 主要結果（roi_type = SINGLE）

### ROI Sharpness（Laplacian Variance）

| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |
|---|---|---|---|---|---|---|---|---|---|
| CLEAR | 40 | 0 | 40（0） | 4957.60 | 1984.69 | 14152.08 | 569.69 | 44179.96 |  |
| PARTIAL | 15 | 0 | 14（0） | 7174.85 | 3684.14 | 18000.77 | 885.91 | 30248.16 |  |
| UNREADABLE | 2 | 0 | 2（0） | 15978.11 | 8657.97 | 23298.24 | 1337.83 | 30618.38 | 樣本極少（n = 2） |

![roi_sharpness 盒鬚圖](../charts/analysis_a_roi_sharpness.png)

### ROI Local Contrast Mean

| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |
|---|---|---|---|---|---|---|---|---|---|
| CLEAR | 38 | 2 | 38（0） | 20.11 | 15.78 | 24.38 | 8.26 | 43.03 | 2 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons） |
| PARTIAL | 14 | 1 | 14（0） | 19.15 | 15.59 | 25.72 | 15.37 | 46.74 | 1 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons） |
| UNREADABLE | 1 | 1 | 1（0） | 11.63 | 11.63 | 11.63 | 11.63 | 11.63 | 樣本極少（n = 1）；1 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons） |

![roi_local_contrast_mean 盒鬚圖](../charts/analysis_a_roi_local_contrast_mean.png)

### ROI Noise Estimate（高頻雜訊代理值）

| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |
|---|---|---|---|---|---|---|---|---|---|
| CLEAR | 40 | 0 | 40（0） | 2.01 | 1.22 | 4.97 | 0.91 | 10.02 |  |
| PARTIAL | 15 | 0 | 14（0） | 3.25 | 1.61 | 6.10 | 1.04 | 12.50 |  |
| UNREADABLE | 2 | 0 | 2（0） | 8.01 | 4.26 | 11.77 | 0.50 | 15.52 | 樣本極少（n = 2） |

![roi_noise_estimate 盒鬚圖](../charts/analysis_a_roi_noise_estimate.png)

### ROI SNR（dB）

| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |
|---|---|---|---|---|---|---|---|---|---|
| CLEAR | 40 | 0 | 40（0） | 23.86 | 16.60 | 29.60 | 8.59 | 34.17 |  |
| PARTIAL | 15 | 0 | 14（0） | 19.21 | 13.77 | 23.54 | 10.15 | 31.56 |  |
| UNREADABLE | 2 | 0 | 2（0） | 20.39 | 14.72 | 26.05 | 9.06 | 31.72 | 樣本極少（n = 2） |

![roi_snr_db 盒鬚圖](../charts/analysis_a_roi_snr_db.png)

### ROI Height（px；ROI = 整張圖，等於圖片高度）

| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |
|---|---|---|---|---|---|---|---|---|---|
| CLEAR | 40 | 0 | 40（0） | 161.00 | 95.75 | 225.75 | 27.00 | 377.00 |  |
| PARTIAL | 15 | 0 | 14（0） | 87.00 | 49.50 | 122.00 | 30.00 | 220.00 |  |
| UNREADABLE | 2 | 0 | 2（0） | 64.50 | 40.75 | 88.25 | 17.00 | 112.00 | 樣本極少（n = 2） |

![roi_height 盒鬚圖](../charts/analysis_a_roi_height.png)

### 字元高度中位數（all_boxes：中文字 + 數字 + ?，px）

> **只有 Pilot 圖片，描述性結果，不可推論。** 使用 all_boxes 組（中文字 + 數字 + `?` 框，D22）。UNREADABLE 沒有 Pilot 圖片，所以 n = 0（NA）。

| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |
|---|---|---|---|---|---|---|---|---|---|
| CLEAR | 9 | 0 | 9（0） | 20.00 | 17.00 | 21.00 | 9.00 | 59.50 | 只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29） |
| PARTIAL | 3 | 0 | 3（0） | 15.00 | 14.00 | 17.00 | 13.00 | 19.00 | 只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29）；樣本極少（n = 3） |
| UNREADABLE | 0 | 0 | 0（0） | NA | NA | NA | NA | NA | 只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29）；樣本極少（n = 0） |

![char_all_boxes_height_median 盒鬚圖](../charts/analysis_a_char_all_boxes_height_median.png)

## 3. 比較：包含 COMPOSITE

| 指標 | 可讀性 | n | Median | Q1 | Q3 | 備註 |
|---|---|---|---|---|---|---|
| `roi_sharpness` | CLEAR | 45 | 4722.98 | 1899.69 | 14102.86 |  |
| `roi_sharpness` | PARTIAL | 19 | 7174.85 | 3684.14 | 15010.77 |  |
| `roi_sharpness` | UNREADABLE | 3 | 30618.38 | 15978.11 | 31792.82 | 樣本極少（n = 3） |
| `roi_local_contrast_mean` | CLEAR | 43 | 19.84 | 15.03 | 24.34 | 2 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons） |
| `roi_local_contrast_mean` | PARTIAL | 18 | 18.64 | 15.59 | 24.77 | 1 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons） |
| `roi_local_contrast_mean` | UNREADABLE | 1 | 11.63 | 11.63 | 11.63 | 樣本極少（n = 1）；2 張是 NA（原因見各圖片報告或 roi_metrics.csv 的 na_reasons） |
| `roi_noise_estimate` | CLEAR | 45 | 1.72 | 1.10 | 2.91 |  |
| `roi_noise_estimate` | PARTIAL | 19 | 3.06 | 1.21 | 5.23 |  |
| `roi_noise_estimate` | UNREADABLE | 3 | 10.41 | 5.46 | 12.96 | 樣本極少（n = 3） |
| `roi_snr_db` | CLEAR | 45 | 24.52 | 18.01 | 30.00 |  |
| `roi_snr_db` | PARTIAL | 19 | 19.22 | 15.07 | 26.45 |  |
| `roi_snr_db` | UNREADABLE | 3 | 13.33 | 11.19 | 22.52 | 樣本極少（n = 3） |
| `roi_height` | CLEAR | 45 | 163.00 | 97.00 | 247.00 |  |
| `roi_height` | PARTIAL | 19 | 100.00 | 61.00 | 142.00 |  |
| `roi_height` | UNREADABLE | 3 | 52.00 | 34.50 | 82.00 | 樣本極少（n = 3） |
| `char_all_boxes_height_median` | CLEAR | 9 | 20.00 | 17.00 | 21.00 | 只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29） |
| `char_all_boxes_height_median` | PARTIAL | 3 | 15.00 | 14.00 | 17.00 | 只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29）；樣本極少（n = 3） |
| `char_all_boxes_height_median` | UNREADABLE | 0 | NA | NA | NA | 只有 Pilot 圖片（描述性，不可推論；選樣偏誤見 PROGRESS.md D15、D29）；樣本極少（n = 0） |

## 4. Pilot（字元高度）的選樣偏誤

- Pilot 不是隨機樣本：選樣時**參考了 OCR 結果**（刻意涵蓋 OCR 正確、有錯字、沒有輸出的圖），也**排除了字糊掉的圖**（sign_04、sign_19、sign_22）（PROGRESS.md D15）。
- Ground Truth 含 `*`（字數不明的段落）的 5 張（sign_03、sign_10、sign_14、sign_16、sign_32）已移出 Pilot；剩下的 PARTIAL（sign_29、sign_15、sign_05）都是字數已知、只有個別字無法確定的圖（PROGRESS.md D29）。
- 所以 Pilot 的字元尺寸與 CER／Hit Rate 的結果**只能描述，不可推論**：不寫顯著性，不寫成因果或一般趨勢。

## 5. AI 分類的版本

沒有。VISION_API_MODE = off，沒有 AI 可讀性分類（AI Pseudo Ground Truth）可以比較。

## 6. 解讀時要注意

- **只描述**：不同分類的中位數差異，不代表可讀性是由這個指標造成的。樣本極少的分類：SINGLE 的 UNREADABLE（n = 2）、SINGLE+COMPOSITE 的 UNREADABLE（n = 3），分布幾乎無法描述。
- **ROI = 整張裁切圖**（含約 0～25% 背景，使用者目視估計；未使用多邊形遮罩）。ROI Height 就是圖片高度：直書路牌的圖通常比較高，所以 ROI Height 也反映版面方向（D20），不只是解析度。
- **Sharpness 和圖片大小互相影響**：短邊 < 64 px 的小圖 Laplacian Variance 都偏高（PROGRESS.md 第 4 節），看不清楚的小圖也可能有很高的 Sharpness。
- **Noise Estimate 是高頻雜訊代理值**：文字邊緣也會進入高頻殘差，不是感測器雜訊。
- **Local Contrast**：短邊 < 32 px 的圖片是 NA（D3），表中的 NA 欄位列出數量。
- **group**：同一塊路牌的多張圖片不是獨立樣本；分組由使用者手動填寫（D13），程式不會合併。文字相同的 sign_24 與 sign_29，以及 sign_35、sign_58、sign_65，使用者已確認為**不同實體路牌**（`image_manifest.csv` 的 notes），所以 group_id 各自獨立。
