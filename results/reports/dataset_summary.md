# 資料集摘要

- 報告產生的 Run ID：RUN_20261129_180257
- 各數值來源的 Run ID 請看 results/csv/ 各檔案的 run_id、computed_in_run_id 欄位，以及 results/run_info.txt。

## 1. OCR 與審核摘要（dataset_summary.csv）

| 項目 | 數值 | 說明 |
|---|---|---|
| `total_images` | 67 | data/raw_images/ 目前的圖片數 |
| `ocr_success_count` | 67 | OCR 執行成功的圖片數（含沒有輸出文字） |
| `ocr_failed_count` | 0 | OCR 執行失敗（例外）的圖片數 |
| `ocr_success_but_no_text_count` | 10 | OCR 成功但沒有輸出任何文字 |
| `average_confidence` | 0.7896 | 有文字區域的 57 張圖片，各自平均 region confidence 的平均；Confidence 不等於 Accuracy |
| `average_ocr_time_seconds` | 0.2382 | 67 張成功圖片的 predict 時間平均（CPU，不含模型載入與 warm-up） |
| `verified_count` | 67 | review_status = verified |
| `pending_count` | 0 | review_status = pending |
| `needs_recheck_count` | 0 | review_status = needs_recheck |
| `missing_image_count` | 0 | image_review.csv 中 file_status = missing |
| `reviewed_ratio_percent` | 100.0000 | verified 數 / 總圖片數 × 100% |
| `readability_CLEAR_count` | 45 | verified 圖片中的數量 |
| `readability_CLEAR_ratio_percent` | 67.1642 | 佔 verified 圖片的比例；沒有 verified 資料時為 NA |
| `readability_PARTIAL_count` | 19 | verified 圖片中的數量 |
| `readability_PARTIAL_ratio_percent` | 28.3582 | 佔 verified 圖片的比例；沒有 verified 資料時為 NA |
| `readability_UNREADABLE_count` | 3 | verified 圖片中的數量 |
| `readability_UNREADABLE_ratio_percent` | 4.4776 | 佔 verified 圖片的比例；沒有 verified 資料時為 NA |
| `readability_NO_TEXT_count` | 0 | verified 圖片中的數量 |
| `readability_NO_TEXT_ratio_percent` | 0.0000 | 佔 verified 圖片的比例；沒有 verified 資料時為 NA |
| `readability_NOT_A_SIGN_count` | 0 | verified 圖片中的數量 |
| `readability_NOT_A_SIGN_ratio_percent` | 0.0000 | 佔 verified 圖片的比例；沒有 verified 資料時為 NA |
| `no_text_false_output_count` | 0 | NO_TEXT 圖片中 OCR 誤輸出文字的數量 |
| `no_text_false_output_ratio_percent` | NA | NO_TEXT 圖片中誤輸出文字的比例 |
| `clear_ocr_failed_count` | 0 |  |
| `clear_invalid_ground_truth_count` | 0 | CLEAR 但 Ground Truth 含 ? 或 *，不計算（D31）： |
| `valid_evaluation_image_count` | 45 | CLEAR + verified + OCR 成功 + N > 0 |
| `sum_N` | 583 | 正規化後 Ground Truth 字元數總和 |
| `sum_S` | 62 | 替換字元數總和 |
| `sum_D` | 101 | 漏字數總和 |
| `sum_I` | 37 | 多字數總和 |
| `sum_hit` | 420 | 命中字元數總和（N − S − D） |
| `exact_match_count` | 10 |  |
| `exact_match_ratio_percent` | 22.2222 |  |
| `micro_cer_percent` | 34.3053 | Micro：Σ(S + D + I) / ΣN |
| `micro_hit_rate_percent` | 72.0412 | Micro：ΣHit / ΣN；不等於 1 − CER |
| `macro_cer_percent` | 31.6381 | Macro：每張有效圖片 CER 的平均 |

NA 的原因：比例類項目在分母為 0 時（例如還沒有任何 verified 資料）填 NA，不填 0。

## 2. OCR 執行失敗的圖片

沒有。

## 3. 偵測模型的輸入尺寸與放大倍率（研究條件）

- 有紀錄的圖片：67 張
- 原圖短邊 < 64 px：19 張（limit_type = min，這些圖會被放大）
- 縮放前先補黑邊：1 張（PaddleX 在高 + 寬 < 64 px 時補邊）
- det_scale_factor（短邊方向）> 1：40 張；< 1：26 張；= 1：1 張
- det_scale_factor 中位數 1.0435，最小 0.8000，最大 2.4615
- 短邊 ≥ 64 px 的圖也可能被縮小或放大，因為縮放後的寬、高會各自四捨五入到 32 的倍數。
- 放大倍率是研究條件之一，可能和 OCR 表現有關（見 docs/METRICS.md）。

## 4. 全圖影像指標的分布（描述統計，不代表好壞）

| 指標 | 中文名稱 | 有效 N | NA 數 | 中位數 | 最小 | 最大 |
|---|---|---|---|---|---|---|
| `rgb_r_mean` | 紅色通道平均 | 67 | 0 | 71.4172 | 18.1275 | 169.4720 |
| `rgb_r_std` | 紅色通道標準差 | 67 | 0 | 33.5946 | 16.7703 | 71.1023 |
| `rgb_g_mean` | 綠色通道平均 | 67 | 0 | 86.3155 | 36.3486 | 169.3089 |
| `rgb_g_std` | 綠色通道標準差 | 67 | 0 | 36.1391 | 13.6445 | 96.7767 |
| `rgb_b_mean` | 藍色通道平均 | 67 | 0 | 78.5796 | 23.4555 | 181.2024 |
| `rgb_b_std` | 藍色通道標準差 | 67 | 0 | 37.6673 | 10.3748 | 72.8907 |
| `hsv_h_circular_mean` | 色相環狀平均 | 67 | 0 | 88.1079 | 6.5162 | 177.3424 |
| `hue_valid_pixel_ratio` | 色相有效像素比例 | 67 | 0 | 0.8167 | 0.1123 | 0.9998 |
| `hsv_s_mean` | 飽和度平均 | 67 | 0 | 96.4217 | 20.3232 | 183.9806 |
| `hsv_s_std` | 飽和度標準差 | 67 | 0 | 42.4879 | 11.9162 | 96.9447 |
| `hsv_v_mean` | 明度平均 | 67 | 0 | 97.1433 | 40.0268 | 182.3143 |
| `hsv_v_std` | 明度標準差 | 67 | 0 | 38.3855 | 15.9974 | 95.7575 |
| `lab_l_mean` | Lab L* 平均 | 67 | 0 | 35.8928 | 13.7777 | 69.7182 |
| `lab_l_std` | Lab L* 標準差 | 67 | 0 | 14.5114 | 6.4674 | 34.8031 |
| `lab_a_mean` | Lab a* 平均 | 67 | 0 | -3.9291 | -29.2591 | 23.7207 |
| `lab_a_std` | Lab a* 標準差 | 67 | 0 | 4.3710 | 0.9765 | 26.9553 |
| `lab_b_mean` | Lab b* 平均 | 67 | 0 | 0.0031 | -12.7779 | 32.9846 |
| `lab_b_std` | Lab b* 標準差 | 67 | 0 | 6.0200 | 1.0567 | 25.3690 |
| `brightness` | 亮度 | 67 | 0 | 81.0313 | 31.6415 | 170.7149 |
| `gray_std` | 灰階標準差（整體對比） | 67 | 0 | 35.2299 | 14.5537 | 68.9402 |
| `gray_p5` | 灰階第 5 百分位數 | 67 | 0 | 39.0000 | 8.0000 | 147.0000 |
| `gray_p95` | 灰階第 95 百分位數 | 67 | 0 | 156.0000 | 62.0000 | 254.0000 |
| `dynamic_range` | 動態範圍 | 67 | 0 | 118.0000 | 41.0000 | 213.0000 |
| `local_contrast_mean` | 局部對比平均 | 62 | 5 | 19.2393 | 8.2578 | 46.7383 |
| `local_contrast_median` | 局部對比中位數 | 62 | 5 | 14.4966 | 3.9469 | 52.6711 |
| `local_contrast_std` | 局部對比標準差 | 62 | 5 | 12.7381 | 3.8859 | 23.3080 |
| `local_contrast_block_count` | 局部對比區塊數 | 62 | 5 | 64.5000 | 10.0000 | 621.0000 |
| `sharpness_laplacian_var` | 清晰度（Laplacian 變異數） | 67 | 0 | 5078.8854 | 569.6856 | 44179.9631 |
| `tenengrad` | Tenengrad 梯度能量 | 67 | 0 | 9439.1871 | 1597.4107 | 47240.1883 |
| `edge_density` | 邊緣密度 | 67 | 0 | 0.0852 | 0.0061 | 0.3116 |
| `noise_estimate` | 高頻雜訊代理值（Estimated High-frequency Noise Proxy） | 67 | 0 | 2.1478 | 0.5038 | 15.5224 |
| `snr_db` | 訊雜比 | 67 | 0 | 23.4673 | 8.5857 | 38.5813 |
| `fft_high_frequency_ratio` | 高頻能量比例 | 62 | 5 | 0.0243 | 0.0014 | 0.2978 |
| `fft_spectral_centroid` | 頻譜重心 | 62 | 5 | 0.0650 | 0.0111 | 0.1767 |

### NA 原因彙整

| NA 的指標與原因 | 圖片數 |
|---|---|
| local_contrast_mean, local_contrast_median, local_contrast_std, local_contrast_block_count, fft_high_frequency_ratio, fft_spectral_centroid：影像短邊 17 px < 32 px | 1 |
| local_contrast_mean, local_contrast_median, local_contrast_std, local_contrast_block_count, fft_high_frequency_ratio, fft_spectral_centroid：影像短邊 26 px < 32 px | 1 |
| local_contrast_mean, local_contrast_median, local_contrast_std, local_contrast_block_count, fft_high_frequency_ratio, fft_spectral_centroid：影像短邊 27 px < 32 px | 1 |
| local_contrast_mean, local_contrast_median, local_contrast_std, local_contrast_block_count, fft_high_frequency_ratio, fft_spectral_centroid：影像短邊 28 px < 32 px | 1 |
| local_contrast_mean, local_contrast_median, local_contrast_std, local_contrast_block_count, fft_high_frequency_ratio, fft_spectral_centroid：影像短邊 30 px < 32 px | 1 |

## 5. ROI 標記與字元框（Phase 2）

- roi_type：{'SINGLE': 57, 'COMPOSITE': 10}（NA = 尚未填寫、值不正確或圖片改變過，原因見 roi_metrics.csv 的 label_na_reason）
- text_direction：{'V': 31, 'H': 29, 'MIXED': 7}
- ROI = 整張裁切圖，所以 ROI 指標和全圖指標相同；ROI 指標的主要分析只用 SINGLE。

- 字元框統計的圖片：12 張；有可用 verified 框的圖片 12 張；有 Coverage（有 verified Ground Truth）的圖片 12 張
- verified 框 73 個：中文字 65、數字 4、? 4、其他（未納入）0
- 主要字元尺寸指標是 chinese_only（分析 B）；all_boxes（含 ?）給分析 A；數字另外列出（PROGRESS.md D22）。
- Coverage 分母 = verified Ground Truth 的中文字 + 數字 + ?（PROGRESS.md D27）。假設：Coverage 的分母包含 Ground Truth 中的 ?，假設這些 ? 都代表中文字或數字（目前 Pilot 符合；非 Pilot 的 sign_17 中 ? 代表英文 g，不符合這個假設）。
- verified 框的來源：auto_draft 21 個（28.8%）、auto_edited 48 個（65.8%）、manual 4 個（5.5%）。
- 自動框的人工修正量（69 個有自動座標的 verified 框；最終 − 自動）：高度差平均 -1.45 px、寬度差平均 -1.36 px、IoU 中位數 0.909（最小 0.318）。被使用者刪除的自動框不在統計中，詳見 correlation_analysis.md 第 13 節（D30）。
- 檢查時間：使用者估計檢查自動框平均約 1 分鐘／張（**估計值**，未逐張計時；是檢查草稿的時間，不是從頭手動框選的時間，D33）。

## 6. 限制與注意事項

- **Pilot 字元框不代表整個資料集**：Pilot 選樣參考了 OCR 結果，也排除了字糊掉的圖；字元尺寸與 CER／Hit Rate 的關係只能描述，不可推論（PROGRESS.md D15）。
- **ROI 為整張裁切圖**：本資料是從影片截出的路牌裁切圖。ROI 一律等於整張圖，含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。部分圖片包含多個路牌（COMPOSITE），Phase 2 由使用者標記，主要分析只用 SINGLE。
- **影像很小**：多張圖片短邊小於 32 px，這些圖片的 Local Contrast 與 FFT 指標填 NA。PaddleOCR 偵測前會把短邊小於 64 px 的圖片放大到 64 px（text_det_limit_type = min），這是模型內部的縮放，屬於研究條件的一部分，本專案沒有做任何額外的影像增強。
- **Confidence 不等於 Accuracy**：平均 confidence 是各文字區域的平均，不是每個字的信心分數。
- **偵測區域高度不是字高**：偵測框經過 unclip 擴張；真實字高只來自 Phase 2 的人工字元框。
- **Noise Estimate 是高頻雜訊代理值**：文字邊緣也會進入高頻殘差，不是感測器雜訊。
- **FFT 統計不是 MTF**：不同大小的影像頻率解析度不同，比較要謹慎。
- **正式結果只使用 verified 的人工資料**；AI 草稿只能稱為 AI Pseudo Ground Truth，另外存檔。
- **Hit Rate 不等於 1 − CER**：CER 還包含多出來的字，兩者高度相關，不能當成兩份獨立證據。
- **Ground Truth 的 `?` 與 `*`**：`?` 是一個認不出的字，`*` 是字數不明的段落；`*` 不會被當成一般字元納入任何統計（PROGRESS.md D31）。
- **COMPOSITE 的 CER 會偏高**：COMPOSITE 的 Ground Truth 是一塊路牌讀完再讀下一塊，和程式的整張圖排序規則不同；上面的 Micro／Macro CER 包含 COMPOSITE，分析 B 的主要分析只用 SINGLE（PROGRESS.md D32）。

## 7. Phase 3 報告

- [readability_analysis.md](readability_analysis.md)：分析 A（影像品質與人類可讀性，只描述）。
- [correlation_analysis.md](correlation_analysis.md)：分析 B（影像品質、字元尺寸與 OCR 正確率）、文字方向與旋轉的描述、Pilot 字元尺寸、自動字元框的修正量。
