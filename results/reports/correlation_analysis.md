# 分析 B：影像品質、字元尺寸與 OCR 正確率

- 報告產生的 Run ID：RUN_20261129_180257；統計值來自 `results/csv/correlation_results.csv`、`cer_by_group.csv`、`analysis_dataset.csv`、`unrotated_short_vertical_regions.csv`、`detection_failure.csv`、`power_reference.csv`（run_id 欄位是產生該 CSV 的 correlation 階段）。

> **閱讀前請先看：**
> - **相關不代表因果**。本報告只描述「X 較高的圖片，CER 傾向較高或較低」。
> - **N < 30 的結果標示為探索性結果**；N ≥ 30 也只是小樣本，所有結果都應視為初步描述。
> - **Pilot 的字元尺寸只能描述，不可推論**（選樣有偏誤，D15、D29）：只列係數，不計算 P 值與 Q 值。
> - **主要分析只用 roi_type = SINGLE**；包含 COMPOSITE 的結果另外列出比較（D32）。

## 1. 結論（只描述，不是因果）

1. **影像品質指標與 CER 的相關都很弱**：主要家族 3 組 ROI 指標的 Spearman ρ 介於 -0.287～-0.091，BH Q 介於 0.241～0.578；主要樣本所有家族（23 組）的 Q 最小 0.079，係數絕對值最大的是 Brightness（全圖） × CER（%）（-0.361）。都沒有達到常見參考值 0.05。
   - **未達顯著代表「本樣本未能偵測到」關係，不代表沒有關係。**
   - **檢定力不足**：N = 40 時，如果母體 Spearman ρ = 0.3，雙尾 α = 0.05 的近似檢定力只有 0.45（還沒算 BH 校正，校正後更低）；要達到 0.8 約需 N ≈ 89。也就是說，即使真的有 ρ ≈ 0.3 的關係，本樣本有一半以上的機會看不出來（`power_reference.csv`；Fisher z 近似，開發時用模擬確認過）。

2. **文字方向是目前最明顯的差異，但與旋轉高度重疊，無法分開**：SINGLE 中 CER 中位數 H 11.1%（n = 11）、V 25.0%（n = 27）；Macro CER H 26.7%、V 32.3%。
   - 方向與辨識前旋轉高度重疊：（SINGLE）「有旋轉區域」27 張：H 1、V 24、MIXED 2；「沒有旋轉區域」10 張：H 9、V 1、MIXED 0。「橫書、沒有旋轉」9 張 CER 中位數 6.7%，「直書、有旋轉」24 張 20.7%。無法判斷差異來自文字方向、旋轉，還是兩者一起（以及版面、字數等）。
   - 這個差異只出現在中位數與 Macro；**Micro CER 兩個方向幾乎相同**（H 32.3%、V 31.1%，差 1.3 個百分點）；H 組 54 個錯誤字元中有 63% 來自 sign_59.png（43 字，34 個錯誤），一張字數多、錯很多的圖就能左右 Micro。所以「方向差異」的大小取決於用哪一種彙整方式。

3. **偵測失敗**：SINGLE 的 40 張 CLEAR 中有 3 張（7.5%）完全沒有偵測到文字區域（sign_28.png、sign_57.png、sign_58.png），佔全部錯誤字元的 18.1%；排除後 Micro CER 31.4% → 27.3%、Macro CER 30.4% → 24.8%。偵測失敗率：短邊 < 64 px 1／9（11.1%）、≥ 64 px 2／31（6.5%），張數太少，只描述（第 11 節）。
   - **小圖**：Phase 1 觀察到「沒有輸出文字（沒有偵測到文字區域）的 10 張中 5 張是短邊 < 64 px」（全部 67 張，不限可讀性）；但只看 CLEAR 圖片時，這個差異不明顯（11.1% vs 6.5%，各只有 1、2 張失敗）。短邊 < 64 px 的 5 張失敗中有 4 張是 PARTIAL 或 UNREADABLE（≥ 64 px 的 5 張中是 3 張），表示那些小圖大多連人都無法完整辨識，應該參照分析 A（readability_analysis.md）一起解讀；**不可推論 OCR 特別不擅長小圖**。

4. **清晰度指標和圖片大小互相影響**：ROI Height 與 ROI Sharpness 的 Spearman ρ = -0.444（N = 40），所以 Sharpness 與 CER 的關係可能混入大小的影響（第 8 節）。
5. **Pilot 字元尺寸**只能描述，不可推論（D15、D29）；**COMPOSITE** 的 CER 含排序差異造成的偏高（D32），不放進主要分析（第 6 節）。

## 2. 樣本與方法

**樣本**：`readability_status = CLEAR`、`review_status = verified`、OCR 執行成功且 N > 0（`ocr_evaluation_verified.csv` 的 `evaluation_status = evaluated`），且 X 不是 NA。

- 主要樣本（SINGLE）：40 張；包含 COMPOSITE：45 張（COMPOSITE 5 張）。每組相關的 N 與 group 數見各表（X 是 NA 的圖片不計入）。
- verified 圖片的分類與評估狀態：CLEAR／evaluated 45 張；PARTIAL／na_partial 19 張；UNREADABLE／na_unreadable 3 張。PARTIAL、UNREADABLE 的 CER 依規則是 NA（不是 0% 或 100%），不進入分析 B。
- **Ground Truth 的 `?` 與 `*`（D31）**：`?` 是一個認不出的字，`*` 是字數不明的段落；`*` 不會被當成一般字元統計。CLEAR 的 Ground Truth 若含 `?` 或 `*` 會被列為 `na_invalid_ground_truth`、不計算（目前 0 張）。
- **COMPOSITE 的排序差異（D32）**：COMPOSITE 圖片的 Ground Truth 是「一塊路牌讀完再讀下一塊」，但程式把整張圖的 OCR 文字「由上到下、同一行由左到右」串接，兩者規則不同，**排序差異會讓 COMPOSITE 的 CER 偏高**（不一定是辨識錯誤）。所以主要分析只用 SINGLE。
- **方法**：Spearman 為主（等級相關，不受極端值與非線性單調關係影響）；Pearson 為輔；Exact Match 用 Point-Biserial。係數與 P 值由 scipy 計算（`spearmanr`、`pearsonr`、`pointbiserialr`；Spearman 的 P 值用 t 分布近似）。
- **Benjamini–Hochberg 校正**分家族進行：主要家族（X × CER × Spearman）、三個輔助家族（Hit Rate、Pearson、Point-Biserial）、探索家族（全圖指標 × CER）。每個家族的 m = 該家族中有 P 值的組數。
- **NA 規則**：N < 5 或 X、Y 沒有變異 → NA（原因寫在「說明」欄）。本次 74 列中係數為 NA 的列數：0。
- 本報告**不以單一門檻宣告「顯著」**；Q 值是控制偽發現率後的參考值（0.05 是常見的參考值，不是本專案驗證過的門檻）。
- Hit Rate 不等於 1 − CER（CER 還包含多出來的字），兩者高度相關，**不能當成兩份獨立證據**。

## 3. 主要家族（SINGLE）：X × CER × Spearman

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | Q（6 組保守上限） | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | CER（%） | Spearman ρ | 40 | 40（0） | -0.177 | 0.2736 | 0.4103 | 0.8207 | 負 |  | 在這 40 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.177）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | CER（%） | Spearman ρ | 38 | 38（0） | -0.287 | 0.0803 | 0.2410 | 0.4821 | 負 |  | 在這 38 張圖中，ROI Local Contrast Mean較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.287）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | CER（%） | Spearman ρ | 40 | 40（0） | -0.091 | 0.5777 | 0.5777 | 1.0000 | 負 |  | 在這 40 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.091）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | CER（%） | Spearman ρ | 9 | 9（0） | 0.366 | NA | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.366）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | CER（%） | Spearman ρ | 9 | 9（0） | 0.298 | NA | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.298）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | CER（%） | Spearman ρ | 9 | 9（0） | 0.366 | NA | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.366）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

- **BH 校正只在 3 組 ROI 指標之間進行（m = 3）**：規格的主要家族是 6 組，但字元尺寸 3 組依 D15 只描述、不計算 P 值。為了透明，另列「Q（6 組保守上限）」：把 6 組都算進 BH、字元尺寸 3 組的 P 值以最保守的 1 代入時，ROI 3 組 Q 值的上限（真正的 6 組 Q 值不會比它大）。
- 字元尺寸 3 組（N = 9，Pilot 中在主要樣本的圖片）：**描述性結果，不可推論**；見第 12 節。
- 本專案的 ROI = 整張裁切圖，所以 ROI Sharpness 等指標和全圖指標數值相同（也出現在第 5 節探索家族）。

![roi_sharpness vs CER](../charts/analysis_b_roi_sharpness_vs_cer.png)

![roi_local_contrast_mean vs CER](../charts/analysis_b_roi_local_contrast_mean_vs_cer.png)

![roi_noise_estimate vs CER](../charts/analysis_b_roi_noise_estimate_vs_cer.png)

![char_height_median vs CER](../charts/analysis_b_char_height_median_vs_cer.png)

![char_height_min vs CER](../charts/analysis_b_char_height_min_vs_cer.png)

![char_area_median vs CER](../charts/analysis_b_char_area_median_vs_cer.png)

## 4. 輔助家族（SINGLE）

### 4.1 X × Character Hit Rate × Spearman

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | Character Hit Rate（%） | Spearman ρ | 40 | 40（0） | 0.169 | 0.2971 | 0.4457 | 正 |  | 在這 40 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，Hit Rate 傾向較高（Spearman ρ = 0.169）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | Character Hit Rate（%） | Spearman ρ | 38 | 38（0） | 0.325 | 0.0466 | 0.1397 | 正 |  | 在這 38 張圖中，ROI Local Contrast Mean較高的圖片，Hit Rate 傾向較高（Spearman ρ = 0.325）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | Character Hit Rate（%） | Spearman ρ | 40 | 40（0） | 0.091 | 0.5772 | 0.5772 | 正 |  | 在這 40 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，Hit Rate 傾向較高（Spearman ρ = 0.091）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | Character Hit Rate（%） | Spearman ρ | 9 | 9（0） | -0.281 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，Hit Rate 傾向較低（Spearman ρ = -0.281）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | Character Hit Rate（%） | Spearman ρ | 9 | 9（0） | -0.247 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，Hit Rate 傾向較低（Spearman ρ = -0.247）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | Character Hit Rate（%） | Spearman ρ | 9 | 9（0） | -0.281 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，Hit Rate 傾向較低（Spearman ρ = -0.281）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

### 4.2 X × CER × Pearson

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | CER（%） | Pearson r | 40 | 40（0） | -0.169 | 0.2962 | 0.4444 | 負 |  | 在這 40 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，CER 傾向較低（錯得較少）（Pearson r = -0.169）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | CER（%） | Pearson r | 38 | 38（0） | -0.177 | 0.2877 | 0.4444 | 負 |  | 在這 38 張圖中，ROI Local Contrast Mean較高的圖片，CER 傾向較低（錯得較少）（Pearson r = -0.177）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | CER（%） | Pearson r | 40 | 40（0） | -0.094 | 0.5638 | 0.5638 | 負 |  | 在這 40 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，CER 傾向較低（錯得較少）（Pearson r = -0.094）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | CER（%） | Pearson r | 9 | 9（0） | 0.284 | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Pearson r = 0.284）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | CER（%） | Pearson r | 9 | 9（0） | 0.302 | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Pearson r = 0.302）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | CER（%） | Pearson r | 9 | 9（0） | 0.299 | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，CER 傾向較高（錯得較多）（Pearson r = 0.299）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

### 4.3 X × Exact Match × Point-Biserial

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | Exact Match（0／1） | Point-Biserial r | 40 | 40（0） | 0.310 | 0.0514 | 0.0790 | 正 |  | 在這 40 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，較常完全正確（Point-Biserial r = 0.310）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | Exact Match（0／1） | Point-Biserial r | 38 | 38（0） | 0.317 | 0.0526 | 0.0790 | 正 |  | 在這 38 張圖中，ROI Local Contrast Mean較高的圖片，較常完全正確（Point-Biserial r = 0.317）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | Exact Match（0／1） | Point-Biserial r | 40 | 40（0） | 0.094 | 0.5626 | 0.5626 | 正 |  | 在這 40 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，較常完全正確（Point-Biserial r = 0.094）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | Exact Match（0／1） | Point-Biserial r | 9 | 9（0） | -0.194 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，較少完全正確（Point-Biserial r = -0.194）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | Exact Match（0／1） | Point-Biserial r | 9 | 9（0） | -0.244 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，較少完全正確（Point-Biserial r = -0.244）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | Exact Match（0／1） | Point-Biserial r | 9 | 9（0） | -0.240 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，較少完全正確（Point-Biserial r = -0.240）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

- 輔助家族的 BH 同樣只在 3 組 ROI 指標之間進行；字元尺寸只列係數。

## 5. 探索家族（SINGLE）：全圖指標 × CER × Spearman

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| Sharpness（全圖 Laplacian Variance） | CER（%） | Spearman ρ | 40 | 40（0） | -0.177 | 0.2736 | 0.4299 | 負 |  | 在這 40 張圖中，Sharpness（全圖 Laplacian Variance）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.177）。只描述相關，不代表因果。 |
| Tenengrad（全圖） | CER（%） | Spearman ρ | 40 | 40（0） | -0.234 | 0.1458 | 0.3543 | 負 |  | 在這 40 張圖中，Tenengrad（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.234）。只描述相關，不代表因果。 |
| Edge Density（全圖） | CER（%） | Spearman ρ | 40 | 40（0） | -0.226 | 0.1610 | 0.3543 | 負 |  | 在這 40 張圖中，Edge Density（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.226）。只描述相關，不代表因果。 |
| Local Contrast Mean（全圖） | CER（%） | Spearman ρ | 38 | 38（0） | -0.287 | 0.0803 | 0.3543 | 負 |  | 在這 38 張圖中，Local Contrast Mean（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.287）。只描述相關，不代表因果。 |
| Noise Estimate（全圖） | CER（%） | Spearman ρ | 40 | 40（0） | -0.091 | 0.5777 | 0.7727 | 負 |  | 在這 40 張圖中，Noise Estimate（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.091）。只描述相關，不代表因果。 |
| SNR（全圖，dB） | CER（%） | Spearman ρ | 40 | 40（0） | 0.078 | 0.6322 | 0.7727 | 正 |  | 在這 40 張圖中，SNR（全圖，dB）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.078）。只描述相關，不代表因果。 |
| FFT High Frequency Ratio（全圖） | CER（%） | Spearman ρ | 38 | 38（0） | -0.234 | 0.1567 | 0.3543 | 負 |  | 在這 38 張圖中，FFT High Frequency Ratio（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.234）。只描述相關，不代表因果。 |
| FFT Spectral Centroid（全圖） | CER（%） | Spearman ρ | 38 | 38（0） | -0.208 | 0.2103 | 0.3856 | 負 |  | 在這 38 張圖中，FFT Spectral Centroid（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.208）。只描述相關，不代表因果。 |
| Brightness（全圖） | CER（%） | Spearman ρ | 40 | 40（0） | -0.361 | 0.0223 | 0.2449 | 負 |  | 在這 40 張圖中，Brightness（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.361）。只描述相關，不代表因果。 |
| Resolution（Total Pixels） | CER（%） | Spearman ρ | 40 | 40（0） | 0.045 | 0.7813 | 0.8594 | 正 |  | 在這 40 張圖中，Resolution（Total Pixels）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.045）。只描述相關，不代表因果。 |
| Detection Region Short Side（偵測框短邊中位數，px，D17） | CER（%） | Spearman ρ | 37 | 37（0） | 0.020 | 0.9053 | 0.9053 | 正 |  | 在這 37 張圖中，Detection Region Short Side（偵測框短邊中位數，px，D17）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.020）。只描述相關，不代表因果。 |

- Resolution = Total Pixels（D4）；Detection Region Short Side 取代 Detection Region Height（D17）。Detection Region Short Side 在 OCR 沒有偵測到文字區域的圖片是 NA（所以 N 較小）。
- Detection Region Short Side 是偵測框（含 unclip 擴張）的短邊，不是真實字高；橫書 ≈ 字高，直書 ≈ 字寬。

## 6. 比較：包含 COMPOSITE（SINGLE + COMPOSITE）

> COMPOSITE 的 CER 會因 Ground Truth 與程式的排序規則不同而偏高（D32）；這一節只用來和第 3～5 節比較。

### 6.1 COMPOSITE 圖片

| 圖片 | 文字方向 | CER | Character Hit Rate | Exact Match |
|---|---|---|---|---|
| sign_42.png | MIXED | 11.11% | 88.89% | 0 |
| sign_44.png | H | 53.57% | 64.29% | 0 |
| sign_46.png | H | 62.07% | 68.97% | 0 |
| sign_52.png | H | 22.86% | 88.57% | 0 |
| sign_63.png | V | 56.52% | 56.52% | 0 |

| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SINGLE | 40 | 40（0） | 20.71 | 5.00 | 50.00 | 0.00 | 100.00 | 30.44 | 31.44 | 404 |  |
| COMPOSITE | 5 | 5（0） | 53.57 | 22.86 | 56.52 | 11.11 | 62.07 | 41.23 | 40.78 | 179 | Ground Truth 是一塊路牌讀完再讀下一塊，和程式的整張圖排序不同，CER 會偏高（D32） |

- Hit Rate 不受「多出來的字」影響，但仍受排序影響（Levenshtein 對齊依順序）；COMPOSITE 的偏差無法從 CER 中分離出來。

### 6.2 主要家族（包含 COMPOSITE）

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | Q（6 組保守上限） | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | CER（%） | Spearman ρ | 45 | 45（0） | -0.205 | 0.1759 | 0.2638 | 0.5277 | 負 |  | 在這 45 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.205）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | CER（%） | Spearman ρ | 43 | 43（0） | -0.293 | 0.0566 | 0.1698 | 0.3396 | 負 |  | 在這 43 張圖中，ROI Local Contrast Mean較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.293）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | CER（%） | Spearman ρ | 45 | 45（0） | -0.148 | 0.3326 | 0.3326 | 0.6652 | 負 |  | 在這 45 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.148）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | CER（%） | Spearman ρ | 9 | 9（0） | 0.366 | NA | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.366）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | CER（%） | Spearman ρ | 9 | 9（0） | 0.298 | NA | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.298）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | CER（%） | Spearman ρ | 9 | 9（0） | 0.366 | NA | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.366）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

### 6.3 輔助家族（包含 COMPOSITE）

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | Character Hit Rate（%） | Spearman ρ | 45 | 45（0） | 0.205 | 0.1759 | 0.2639 | 正 |  | 在這 45 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，Hit Rate 傾向較高（Spearman ρ = 0.205）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | Character Hit Rate（%） | Spearman ρ | 43 | 43（0） | 0.344 | 0.0239 | 0.0717 | 正 |  | 在這 43 張圖中，ROI Local Contrast Mean較高的圖片，Hit Rate 傾向較高（Spearman ρ = 0.344）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | Character Hit Rate（%） | Spearman ρ | 45 | 45（0） | 0.118 | 0.4413 | 0.4413 | 正 |  | 在這 45 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，Hit Rate 傾向較高（Spearman ρ = 0.118）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | Character Hit Rate（%） | Spearman ρ | 9 | 9（0） | -0.281 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，Hit Rate 傾向較低（Spearman ρ = -0.281）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | Character Hit Rate（%） | Spearman ρ | 9 | 9（0） | -0.247 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，Hit Rate 傾向較低（Spearman ρ = -0.247）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | Character Hit Rate（%） | Spearman ρ | 9 | 9（0） | -0.281 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，Hit Rate 傾向較低（Spearman ρ = -0.281）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | CER（%） | Pearson r | 45 | 45（0） | -0.197 | 0.1952 | 0.2928 | 負 |  | 在這 45 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，CER 傾向較低（錯得較少）（Pearson r = -0.197）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | CER（%） | Pearson r | 43 | 43（0） | -0.208 | 0.1803 | 0.2928 | 負 |  | 在這 43 張圖中，ROI Local Contrast Mean較高的圖片，CER 傾向較低（錯得較少）（Pearson r = -0.208）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | CER（%） | Pearson r | 45 | 45（0） | -0.116 | 0.4480 | 0.4480 | 負 |  | 在這 45 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，CER 傾向較低（錯得較少）（Pearson r = -0.116）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | CER（%） | Pearson r | 9 | 9（0） | 0.284 | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Pearson r = 0.284）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | CER（%） | Pearson r | 9 | 9（0） | 0.302 | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，CER 傾向較高（錯得較多）（Pearson r = 0.302）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | CER（%） | Pearson r | 9 | 9（0） | 0.299 | NA | NA | 正 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，CER 傾向較高（錯得較多）（Pearson r = 0.299）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| ROI Sharpness（Laplacian Variance） | Exact Match（0／1） | Point-Biserial r | 45 | 45（0） | 0.309 | 0.0389 | 0.0583 | 正 |  | 在這 45 張圖中，ROI Sharpness（Laplacian Variance）較高的圖片，較常完全正確（Point-Biserial r = 0.309）。只描述相關，不代表因果。 |
| ROI Local Contrast Mean | Exact Match（0／1） | Point-Biserial r | 43 | 43（0） | 0.317 | 0.0381 | 0.0583 | 正 |  | 在這 43 張圖中，ROI Local Contrast Mean較高的圖片，較常完全正確（Point-Biserial r = 0.317）。只描述相關，不代表因果。 |
| ROI Noise Estimate（高頻雜訊代理值） | Exact Match（0／1） | Point-Biserial r | 45 | 45（0） | 0.137 | 0.3680 | 0.3680 | 正 |  | 在這 45 張圖中，ROI Noise Estimate（高頻雜訊代理值）較高的圖片，較常完全正確（Point-Biserial r = 0.137）。只描述相關，不代表因果。 |
| Median Character Height（chinese_only，px） | Exact Match（0／1） | Point-Biserial r | 9 | 9（0） | -0.194 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，較少完全正確（Point-Biserial r = -0.194）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Min Character Height（chinese_only，px） | Exact Match（0／1） | Point-Biserial r | 9 | 9（0） | -0.244 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Min Character Height（chinese_only，px）較高的圖片，較少完全正確（Point-Biserial r = -0.244）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| Median Character Area（chinese_only，px²） | Exact Match（0／1） | Point-Biserial r | 9 | 9（0） | -0.240 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Area（chinese_only，px²）較高的圖片，較少完全正確（Point-Biserial r = -0.240）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |

### 6.4 探索家族（包含 COMPOSITE）

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| Sharpness（全圖 Laplacian Variance） | CER（%） | Spearman ρ | 45 | 45（0） | -0.205 | 0.1759 | 0.2764 | 負 |  | 在這 45 張圖中，Sharpness（全圖 Laplacian Variance）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.205）。只描述相關，不代表因果。 |
| Tenengrad（全圖） | CER（%） | Spearman ρ | 45 | 45（0） | -0.247 | 0.1013 | 0.2229 | 負 |  | 在這 45 張圖中，Tenengrad（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.247）。只描述相關，不代表因果。 |
| Edge Density（全圖） | CER（%） | Spearman ρ | 45 | 45（0） | -0.258 | 0.0869 | 0.2229 | 負 |  | 在這 45 張圖中，Edge Density（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.258）。只描述相關，不代表因果。 |
| Local Contrast Mean（全圖） | CER（%） | Spearman ρ | 43 | 43（0） | -0.293 | 0.0566 | 0.2229 | 負 |  | 在這 43 張圖中，Local Contrast Mean（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.293）。只描述相關，不代表因果。 |
| Noise Estimate（全圖） | CER（%） | Spearman ρ | 45 | 45（0） | -0.148 | 0.3326 | 0.4573 | 負 |  | 在這 45 張圖中，Noise Estimate（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.148）。只描述相關，不代表因果。 |
| SNR（全圖，dB） | CER（%） | Spearman ρ | 45 | 45（0） | 0.128 | 0.4026 | 0.4921 | 正 |  | 在這 45 張圖中，SNR（全圖，dB）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.128）。只描述相關，不代表因果。 |
| FFT High Frequency Ratio（全圖） | CER（%） | Spearman ρ | 43 | 43（0） | -0.253 | 0.1010 | 0.2229 | 負 |  | 在這 43 張圖中，FFT High Frequency Ratio（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.253）。只描述相關，不代表因果。 |
| FFT Spectral Centroid（全圖） | CER（%） | Spearman ρ | 43 | 43（0） | -0.239 | 0.1230 | 0.2256 | 負 |  | 在這 43 張圖中，FFT Spectral Centroid（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.239）。只描述相關，不代表因果。 |
| Brightness（全圖） | CER（%） | Spearman ρ | 45 | 45（0） | -0.336 | 0.0238 | 0.2229 | 負 |  | 在這 45 張圖中，Brightness（全圖）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.336）。只描述相關，不代表因果。 |
| Resolution（Total Pixels） | CER（%） | Spearman ρ | 45 | 45（0） | 0.098 | 0.5235 | 0.5758 | 正 |  | 在這 45 張圖中，Resolution（Total Pixels）較高的圖片，CER 傾向較高（錯得較多）（Spearman ρ = 0.098）。只描述相關，不代表因果。 |
| Detection Region Short Side（偵測框短邊中位數，px，D17） | CER（%） | Spearman ρ | 42 | 42（0） | -0.047 | 0.7691 | 0.7691 | 負 |  | 在這 42 張圖中，Detection Region Short Side（偵測框短邊中位數，px，D17）較高的圖片，CER 傾向較低（錯得較少）（Spearman ρ = -0.047）。只描述相關，不代表因果。 |

## 7. Group 分析（每個 group 取中位數）

- SINGLE（主要分析：只用 roi_type = SINGLE）：分析樣本中每個 group 只有 1 張圖片：group 中位數和逐張數值完全相同，不另外計算。
- SINGLE+COMPOSITE（比較用：包含 COMPOSITE（COMPOSITE 的 CER 會因排序差異偏高，D32））：分析樣本中每個 group 只有 1 張圖片：group 中位數和逐張數值完全相同，不另外計算。

包含 2 張以上圖片的 group（資料集全部）：

- group `sign_08.png`：sign_08.png（PARTIAL）、sign_09.png（CLEAR，在主要樣本）
- group `sign_16.png`：sign_16.png（PARTIAL）、sign_17.png（PARTIAL）
- group `sign_19.png`：sign_19.png（UNREADABLE）、sign_20.png（PARTIAL）

## 8. 混淆說明：字元大小與清晰度指標可能互相影響

### SINGLE（主要分析：只用 roi_type = SINGLE）

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| Median Character Height（chinese_only，px） | ROI Sharpness（Laplacian Variance） | Spearman ρ | 9 | 9（0） | -0.533 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，ROI Sharpness（Laplacian Variance）傾向較低（Spearman ρ = -0.533）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| ROI Height（px；ROI = 整張圖，等於圖片高度） | ROI Sharpness（Laplacian Variance） | Spearman ρ | 40 | 40（0） | -0.444 | 0.0041 | NA | 負 | 混淆說明（不屬於 BH 家族，P 值只供參考） | 在這 40 張圖中，ROI Height（px；ROI = 整張圖，等於圖片高度）較高的圖片，ROI Sharpness（Laplacian Variance）傾向較低（Spearman ρ = -0.444）。只描述相關，不代表因果。 |

### SINGLE+COMPOSITE（比較用：包含 COMPOSITE（COMPOSITE 的 CER 會因排序差異偏高，D32））

| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q | 方向 | 標示 | 說明 |
|---|---|---|---|---|---|---|---|---|---|---|
| Median Character Height（chinese_only，px） | ROI Sharpness（Laplacian Variance） | Spearman ρ | 9 | 9（0） | -0.533 | NA | NA | 負 | 描述性結果，不可推論（Pilot，D15、D29） | 在這 9 張圖中，Median Character Height（chinese_only，px）較高的圖片，ROI Sharpness（Laplacian Variance）傾向較低（Spearman ρ = -0.533）。只描述相關，不代表因果。Pilot 不是隨機樣本，只能描述，不可推論。（Pilot 字元尺寸只描述，不計算 P 值與 Q 值（D15、D29）） |
| ROI Height（px；ROI = 整張圖，等於圖片高度） | ROI Sharpness（Laplacian Variance） | Spearman ρ | 45 | 45（0） | -0.508 | 0.0004 | NA | 負 | 混淆說明（不屬於 BH 家族，P 值只供參考） | 在這 45 張圖中，ROI Height（px；ROI = 整張圖，等於圖片高度）較高的圖片，ROI Sharpness（Laplacian Variance）傾向較低（Spearman ρ = -0.508）。只描述相關，不代表因果。 |

- 這兩組不屬於任何 BH 家族；ROI Height vs ROI Sharpness 的 P 值只供參考。
- Laplacian Variance 會受圖片大小影響：同樣的路牌，影像越小、每個像素涵蓋的筆畫邊緣越多，數值越高（PROGRESS.md 第 4 節：短邊 < 64 px 的 19 張全部在 Sharpness 的中、高三分位）。所以 Sharpness 與 CER 的關係可能混入「圖片大小／文字大小」的影響；第一版不做多變量模型（規格 10.2）。
- ROI Height = 圖片高度，也和文字方向有關（直書路牌通常較高）。

![char_height_median vs roi_sharpness](../charts/confounding_char_height_median_vs_roi_sharpness.png)

![roi_height vs roi_sharpness](../charts/confounding_roi_height_vs_roi_sharpness.png)

## 9. CER 依文字方向（D20，只描述）

### SINGLE（主要分析：只用 roi_type = SINGLE）

| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H | 11 | 11（0） | 11.11 | 0.00 | 42.86 | 0.00 | 100.00 | 26.70 | 32.34 | 167 |  |
| V | 27 | 27（0） | 25.00 | 8.89 | 52.27 | 0.00 | 100.00 | 32.27 | 31.05 | 219 |  |
| MIXED | 2 | 2（0） | 26.25 | 19.38 | 33.12 | 12.50 | 40.00 | 26.25 | 27.78 | 18 | 圖片：sign_47（CER 12.5%）、sign_49（CER 40.0%） |

### SINGLE+COMPOSITE（比較用：包含 COMPOSITE（COMPOSITE 的 CER 會因排序差異偏高，D32））

| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H | 14 | 14（0） | 16.98 | 1.67 | 52.68 | 0.00 | 100.00 | 30.87 | 38.33 | 287 |  |
| V | 28 | 28（0） | 25.00 | 10.00 | 55.04 | 0.00 | 100.00 | 33.14 | 33.47 | 242 |  |
| MIXED | 3 | 3（0） | 12.50 | 11.81 | 26.25 | 11.11 | 40.00 | 21.20 | 16.67 | 54 | 圖片：sign_42（CER 11.1%）、sign_47（CER 12.5%）、sign_49（CER 40.0%） |

- **文字方向可能干擾影像品質指標與 OCR 正確率之間的相關性**：直書的偵測框形狀不同（Height 是整欄長度）、辨識前會被旋轉 90 度（D18），版面與圖片長寬比也不同。上面各相關性沒有依方向分開計算（分開後 N 太小）。
- Macro CER = 每張圖 CER 的平均；Micro CER = Σ(S + D + I) / ΣN。字多的圖對 Micro 影響較大。

![CER 依文字方向](../charts/cer_by_text_direction.png)

## 10. CER 依辨識前是否有旋轉區域（D23，只描述）

沒有逐區域的 Ground Truth，所以用**圖片層級**比較：`rec_rotated_region_count` ≥ 1 vs = 0。OCR 沒有偵測到任何區域的圖片另外一組（它們沒有區域可以旋轉，CER = 100%）。

### SINGLE（主要分析：只用 roi_type = SINGLE）

| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 有旋轉區域（rec_rotated_region_count ≥ 1） | 27 | 27（0） | 21.43 | 8.89 | 38.75 | 0.00 | 79.07 | 26.78 | 33.20 | 256 |  |
| 沒有旋轉區域（有偵測區域，0 個被旋轉） | 10 | 10（0） | 8.89 | 0.00 | 29.56 | 0.00 | 80.00 | 19.46 | 15.20 | 125 |  |
| 沒有偵測到文字區域（無法旋轉） | 3 | 3（0） | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 23 | OCR 沒有偵測到任何區域，CER = 100%（全部是漏字），和旋轉無關；圖片：sign_28（CER 100.0%）、sign_57（CER 100.0%）、sign_58（CER 100.0%） |

### SINGLE+COMPOSITE（比較用：包含 COMPOSITE（COMPOSITE 的 CER 會因排序差異偏高，D32））

| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 有旋轉區域（rec_rotated_region_count ≥ 1） | 29 | 29（0） | 21.43 | 11.11 | 40.00 | 0.00 | 79.07 | 27.26 | 32.38 | 315 |  |
| 沒有旋轉區域（有偵測區域，0 個被旋轉） | 13 | 13（0） | 11.11 | 0.00 | 50.00 | 0.00 | 80.00 | 25.62 | 30.61 | 245 |  |
| 沒有偵測到文字區域（無法旋轉） | 3 | 3（0） | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 23 | OCR 沒有偵測到任何區域，CER = 100%（全部是漏字），和旋轉無關；圖片：sign_28（CER 100.0%）、sign_57（CER 100.0%）、sign_58（CER 100.0%） |

### 文字方向 × 旋轉（SINGLE）

| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H／有旋轉區域（rec_rotated_region_count ≥ 1） | 1 | 1（0） | 79.07 | 79.07 | 79.07 | 79.07 | 79.07 | 79.07 | 79.07 | 43 | 圖片：sign_59（CER 79.1%） |
| H／沒有旋轉區域（有偵測區域，0 個被旋轉） | 9 | 9（0） | 6.67 | 0.00 | 11.11 | 0.00 | 50.00 | 12.73 | 9.57 | 115 |  |
| H／沒有偵測到文字區域（無法旋轉） | 1 | 1（0） | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 9 | 圖片：sign_28（CER 100.0%） |
| V／有旋轉區域（rec_rotated_region_count ≥ 1） | 24 | 24（0） | 20.71 | 5.00 | 34.38 | 0.00 | 75.00 | 24.64 | 23.59 | 195 |  |
| V／沒有旋轉區域（有偵測區域，0 個被旋轉） | 1 | 1（0） | 80.00 | 80.00 | 80.00 | 80.00 | 80.00 | 80.00 | 80.00 | 10 | 圖片：sign_35（CER 80.0%） |
| V／沒有偵測到文字區域（無法旋轉） | 2 | 2（0） | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 14 | 圖片：sign_57（CER 100.0%）、sign_58（CER 100.0%） |
| MIXED／有旋轉區域（rec_rotated_region_count ≥ 1） | 2 | 2（0） | 26.25 | 19.38 | 33.12 | 12.50 | 40.00 | 26.25 | 27.78 | 18 | 圖片：sign_47（CER 12.5%）、sign_49（CER 40.0%） |
| MIXED／沒有旋轉區域（有偵測區域，0 個被旋轉） | 0 | 0（0） | NA | NA | NA | NA | NA | NA | NA | 0 | 沒有圖片，統計值為 NA |
| MIXED／沒有偵測到文字區域（無法旋轉） | 0 | 0（0） | NA | NA | NA | NA | NA | NA | NA | 0 | 沒有圖片，統計值為 NA |

- **只是描述；旋轉與直書高度重疊，不可推論旋轉本身造成錯誤。**（SINGLE）「有旋轉區域」27 張：H 1、V 24、MIXED 2；「沒有旋轉區域」10 張：H 9、V 1、MIXED 0。兩組的差異同時包含文字方向、版面、字數等差異。

![CER 依辨識前旋轉](../charts/cer_by_rotation.png)

### 10.1 直書圖片中 1～2 字、辨識前沒有旋轉的偵測區域（候選清單）

PaddleX 只在裁切圖「高 / 寬 ≥ 1.5」時旋轉（OCR_GUIDE.md 第 6 節）；1～2 字的直書片段可能低於門檻，被當成橫書辨識（例：sign_62）。這裡依**整張圖**的 `text_direction = V` 判斷，不是逐區域確認方向；MIXED 圖片無法知道哪個區域是直書，不列入。字數是 OCR 辨識出的字數（例如 sign_62 的「馬史」其實是「駛」一個字）。

| 圖片 | 可讀性 | roi_type | 在分析 B 主要樣本 | 圖片 CER | 區域文字 | 寬 × 高（px） | 高／寬 |
|---|---|---|---|---|---|---|---|
| sign_10.png | PARTIAL | SINGLE | 否 | NA | 中 | 14.0 × 18.0 | 1.29 |
| sign_35.png | CLEAR | SINGLE | 是 | 80.00 | 型慢 | 99.3 × 62.7 | 0.63 |
| sign_35.png | CLEAR | SINGLE | 是 | 80.00 | 車 | 45.0 × 45.0 | 1.00 |
| sign_35.png | CLEAR | SINGLE | 是 | 80.00 | 車 | 39.0 × 46.0 | 1.18 |
| sign_35.png | CLEAR | SINGLE | 是 | 80.00 | 併 | 43.0 × 47.0 | 1.09 |
| sign_35.png | CLEAR | SINGLE | 是 | 80.00 | 勿 | 33.0 × 41.0 | 1.24 |
| sign_40.png | CLEAR | SINGLE | 是 | 70.00 | 福 | 12.0 × 13.0 | 1.08 |
| sign_51.png | CLEAR | SINGLE | 是 | 0.00 | 輛 | 26.0 × 22.0 | 0.85 |
| sign_54.png | CLEAR | SINGLE | 是 | 11.11 | 輛 | 29.0 × 29.0 | 1.00 |
| sign_62.png | CLEAR | SINGLE | 是 | 54.55 | 請 | 32.0 × 28.0 | 0.88 |
| sign_62.png | CLEAR | SINGLE | 是 | 54.55 | 馬史 | 28.0 × 24.0 | 0.86 |
| sign_62.png | CLEAR | SINGLE | 是 | 54.55 | 减 | 30.4 × 23.4 | 0.77 |
| sign_63.png | CLEAR | COMPOSITE | 否 | 56.52 | 色 | 15.0 × 15.0 | 1.00 |
| sign_63.png | CLEAR | COMPOSITE | 否 | 56.52 | 金 | 18.4 × 18.4 | 1.00 |
| sign_63.png | CLEAR | COMPOSITE | 否 | 56.52 | 行 | 18.0 × 13.0 | 0.72 |
| sign_63.png | CLEAR | COMPOSITE | 否 | 56.52 | 出 | 17.0 × 17.0 | 1.00 |

- 共 16 個區域。寬、高依規格 6.5 的公式（含 unclip 擴張）；PaddleX 實際判斷用的是透視裁切後的尺寸，比例只供參考。圖片 CER 是整張圖的 CER，不是這個區域的錯誤率。

## 11. 偵測失敗：CLEAR 圖片的錯誤分類與圖片大小（只描述）

- **偵測失敗** = OCR 執行成功，但沒有偵測到任何文字區域（`detected_region_count = 0`）；CER 一定是 100%（全部是漏字）。
- **其他** = 有偵測到文字區域的圖片；錯誤來自辨識錯字、部分文字沒被偵測、多出來的字、排序差異（COMPOSITE）等。沒有逐區域的 Ground Truth，所以無法再細分。
- 「錯誤字元」= Σ(S + D + I)。排除偵測失敗後的 CER 只是描述「偵測到文字之後」的錯誤，不是另一個正式指標。
- 短邊界線 64 px 等於偵測模型的 `text_det_limit_side_len`：短邊小於它的圖片在偵測前會被放大（D14）。

### SINGLE（主要分析：只用 roi_type = SINGLE）

| 分組 | n | group 數（NA） | 偵測失敗 | 偵測失敗率 | 其他 | 錯誤字元：偵測失敗／其他（偵測失敗佔比） | Micro CER：全部 → 排除偵測失敗 | Macro CER：全部 → 排除偵測失敗 | 偵測失敗的圖片 |
|---|---|---|---|---|---|---|---|---|---|
| 整個樣本 | 40 | 40（0） | 3 | 7.5% | 37 | 23／104（18.1%） | 31.4% → 27.3% | 30.4% → 24.8% | sign_28.png、sign_57.png、sign_58.png |
| 短邊 < 64 px | 9 | 9（0） | 1 | 11.1% | 8 | 4／17（19.0%） | 32.8% → 28.3% | 38.1% → 30.4% | sign_57.png |
| 短邊 ≥ 64 px | 31 | 31（0） | 2 | 6.5% | 29 | 19／87（17.9%） | 31.2% → 27.1% | 28.2% → 23.3% | sign_28.png、sign_58.png |

### SINGLE+COMPOSITE（比較用：包含 COMPOSITE（COMPOSITE 的 CER 會因排序差異偏高，D32））

| 分組 | n | group 數（NA） | 偵測失敗 | 偵測失敗率 | 其他 | 錯誤字元：偵測失敗／其他（偵測失敗佔比） | Micro CER：全部 → 排除偵測失敗 | Macro CER：全部 → 排除偵測失敗 | 偵測失敗的圖片 |
|---|---|---|---|---|---|---|---|---|---|
| 整個樣本 | 45 | 45（0） | 3 | 6.7% | 42 | 23／177（11.5%） | 34.3% → 31.6% | 31.6% → 26.8% | sign_28.png、sign_57.png、sign_58.png |
| 短邊 < 64 px | 9 | 9（0） | 1 | 11.1% | 8 | 4／17（19.0%） | 32.8% → 28.3% | 38.1% → 30.4% | sign_57.png |
| 短邊 ≥ 64 px | 36 | 36（0） | 2 | 5.6% | 34 | 19／160（10.6%） | 34.5% → 32.0% | 30.0% → 25.9% | sign_28.png、sign_58.png |

- 參考（不限可讀性，全部 67 張）：短邊 < 64 px 的 19 張中 5 張沒有偵測到文字區域；≥ 64 px 的 48 張中 5 張。CLEAR 以外的圖（PARTIAL、UNREADABLE）本來就比較難讀，所以這個比例和上表不能直接比較。
- 每組偵測失敗只有 0～3 張，比例的差異可能只是偶然；只描述，不做檢定。

## 12. Pilot 字元尺寸（D15、D22、D27、D29：描述性結果，不可推論）

- Pilot 不是隨機樣本：選樣時**參考了 OCR 結果**（刻意涵蓋 OCR 正確、有錯字、沒有輸出的圖），也**排除了字糊掉的圖**（sign_04、sign_19、sign_22）（PROGRESS.md D15）。
- Ground Truth 含 `*`（字數不明的段落）的 5 張（sign_03、sign_10、sign_14、sign_16、sign_32）已移出 Pilot；剩下的 PARTIAL（sign_29、sign_15、sign_05）都是字數已知、只有個別字無法確定的圖（PROGRESS.md D29）。
- 所以 Pilot 的字元尺寸與 CER／Hit Rate 的結果**只能描述，不可推論**：不寫顯著性，不寫成因果或一般趨勢。
- 主要字元尺寸指標是 **chinese_only**（只有中文字）；數字另外列出；`?` 框只在 all_boxes（D22）。
- Coverage = verified 的中文字 + 數字 + `?` 框數 / verified Ground Truth 的中文字 + 數字 + `?` × 100%（D27）。假設：Coverage 的分母包含 Ground Truth 中的 ?，假設這些 ? 都代表中文字或數字（目前 Pilot 符合；非 Pilot 的 sign_17 中 ? 代表英文 g，不符合這個假設）。
- 面積是框的面積（寬 × 高），不是筆畫實際佔用的像素數。

| 圖片 | 可讀性 | 方向 | 中文字框數 | 中文字高 中位數／最小（px） | 中文字面積中位數（px²） | 數字框數 | 數字高中位數（px） | `?` 框數 | all_boxes 高中位數（px） | Coverage | CER | 在分析 B 主要樣本 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sign_01.png | CLEAR | V | 2 | 18.5／18 | 324.0 | 0 | NA | 0 | 18.5 | 100.0% | 0.00 | 是 |
| sign_56.png | CLEAR | H | 6 | 13.0／13 | 148.5 | 0 | NA | 0 | 13.0 | 100.0% | 50.00 | 是 |
| sign_29.png | PARTIAL | H | 8 | 15.0／14 | 188.5 | 2 | 16.5 | 2 | 15.0 | 100.0% | NA（PARTIAL，不計算） | 否 |
| sign_64.png | CLEAR | V | 4 | 9.0／9 | 99.0 | 0 | NA | 0 | 9.0 | 100.0% | 25.00 | 是 |
| sign_15.png | PARTIAL | H | 10 | 12.5／12 | 150.0 | 0 | NA | 1 | 13 | 100.0% | NA（PARTIAL，不計算） | 否 |
| sign_38.png | CLEAR | V | 2 | 59.5／58 | 3780.5 | 0 | NA | 0 | 59.5 | 100.0% | 50.00 | 是 |
| sign_40.png | CLEAR | V | 8 | 20.5／19 | 440.5 | 2 | 19.5 | 0 | 20.0 | 100.0% | 70.00 | 是 |
| sign_30.png | CLEAR | H | 3 | 21／21 | 441 | 0 | NA | 0 | 21 | 100.0% | 11.11 | 是 |
| sign_05.png | PARTIAL | H | 1 | 17／17 | 306 | 0 | NA | 1 | 19.0 | 100.0% | NA（PARTIAL，不計算） | 否 |
| sign_62.png | CLEAR | V | 11 | 22／20 | 580 | 0 | NA | 0 | 22 | 100.0% | 54.55 | 是 |
| sign_60.png | CLEAR | V | 4 | 17.0／16 | 348.0 | 0 | NA | 0 | 17.0 | 100.0% | 0.00 | 是 |
| sign_55.png | CLEAR | H | 6 | 20.0／15 | 410.0 | 0 | NA | 0 | 20.0 | 100.0% | 0.00 | 是 |

- 沒有 Coverage > 100% 的圖片（D24 不需要警告）。
- 有數字框的圖片：sign_29.png（2 個）、sign_40.png（2 個）；其他圖片的 digits 組是 NA（沒有數字框）。

## 13. 自動字元框的準確度：人工修正量（D30、D33）

**自動框的準確度以使用者檢查完成後的修正量為準（D30）**。修正量 = 最終 verified 座標 − 自動產生時的原始座標（`auto_x_min` 等，使用者修改時不覆蓋）。

### 13.1 verified 框的來源

| 來源 | 框數 | 比例 |
|---|---|---|
| `auto_draft`（自動產生，使用者檢查後沒有修改） | 21 | 28.8% |
| `auto_edited`（自動產生，使用者調整過） | 48 | 65.8% |
| `manual`（手動框選） | 4 | 5.5% |
| 合計 | 73 | 100% |

- 停止點 E 自動產生 71 個框（PROGRESS.md 停止點 E）；目前有自動座標的 verified 框 69 個，差 2 個：使用者**刪除後改成手動重框**的自動框（依 PROGRESS.md「Phase 3 前的資料檢查」，是 sign_05 的 2 個）。**被刪掉的框不在下面的修正量統計中，所以修正量統計偏樂觀**（最差的自動框沒有算進去）。
- `manual` 框：sign_01.png 2 個、sign_05.png 2 個（sign_01 是自動草稿功能之前就手動框好的，C23）。
- 「auto_edited」包含拖曳後又拖回原位的框（C24），所以座標沒變的框數（IoU = 1）可能比 auto_draft 多。

### 13.2 修正量（最終 − 自動；px）

| 統計 | 全部自動框 | normal | low_confidence |
|---|---|---|---|
| 框數 | 69 | 46 | 23 |
| 座標完全沒改（IoU = 1） | 23 | 18 | 5 |
| 高度差 平均 | -1.45 | -0.83 | -2.70 |
| 高度差 中位數 | 0 | 0.00 | -3 |
| 高度差 最小 | -14 | -6 | -14 |
| 高度差 最大 | 2 | 1 | 2 |
| 高度差絕對值 平均 | 1.71 | 1.09 | 2.96 |
| 寬度差 平均 | -1.36 | -0.39 | -3.30 |
| 寬度差 中位數 | 0 | 0.00 | 0 |
| 寬度差 最小 | -19 | -8 | -19 |
| 寬度差 最大 | 8 | 1 | 8 |
| 寬度差絕對值 平均 | 1.97 | 0.70 | 4.52 |
| IoU 平均 | 0.842 | 0.900 | 0.726 |
| IoU 中位數 | 0.909 | 0.947 | 0.702 |
| IoU 最小 | 0.318 | 0.438 | 0.318 |
| IoU 最大 | 1.000 | 1.000 | 1.000 |

- 高度差、寬度差 < 0 代表使用者把框改小（自動框偏大）；四條邊的位移見 `auto_box_review_summary.csv`。
- low_confidence 是程式自己標記「切分不確定」的框。IoU 中位數：normal 0.947、low_confidence 0.702（只是描述，框數少）。
- **校準不是獨立驗證**：邊緣門檻 0.5（`AUTO_BOX_EDGE_FRACTION`）是用 sign_01 的 2 個手動框校準的（C30）。sign_01 的框是 manual，本來就不在修正量統計中（D30）。
- 字元尺寸統計只用使用者確認為 verified 的框；自動框只是草稿（D25）。修正量也反映「使用者是否接受草稿」，使用者可能接受了 1 px 左右的差異，所以修正量 0 不等於自動框完全貼齊筆畫。
- 使用者估計：檢查自動框平均約 1 分鐘／張（**估計值**，未逐張計時；這是檢查與修正自動草稿的時間，**不是**從頭手動框選的時間）。`pilot_images.csv` 的 `annotation_minutes` 維持空白（PROGRESS.md D33）。

## 14. 限制與注意事項

- **樣本小**：主要樣本 40 張。主要樣本各家族 BH Q 值的最小值是 0.0790。「沒有看到明顯相關」不代表沒有關係，也可能是樣本太少。
- **不是隨機樣本**：67 張是從影片截出的路牌裁切圖，不代表所有道路路牌。
- **ROI = 整張裁切圖**，含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。
- **偵測模型會放大小圖**（短邊 < 64 px 放大到 64 px，D14）；放大倍率和圖片大小、文字大小高度相關，不是獨立因素。
- **多重比較**：BH 只在各家族內校正；不同家族、不同樣本範圍之間沒有再校正，跨表比較時要更保守。
- **group**：同一塊路牌的多張圖片不是獨立樣本；分組由使用者手動填寫（D13），程式不會合併。文字相同的 sign_24 與 sign_29，以及 sign_35、sign_58、sign_65，使用者已確認為**不同實體路牌**（`image_manifest.csv` 的 notes），所以 group_id 各自獨立。
- **Confidence 不等於 Accuracy**；**Noise Estimate 是高頻雜訊代理值**（含文字邊緣）；**FFT 統計不是 MTF**。

## 15. 圖表（results/charts/）

每張散佈圖標示 X、Y、N、group 數、Spearman ρ、Q 值（Pilot 不計算）、資料來源（Verified）；虛線是最小平方直線，**只供視覺參考**。盒鬚圖的點是每張圖片的值。

- [analysis_a_char_all_boxes_height_median.png](../charts/analysis_a_char_all_boxes_height_median.png)
- [analysis_a_roi_height.png](../charts/analysis_a_roi_height.png)
- [analysis_a_roi_local_contrast_mean.png](../charts/analysis_a_roi_local_contrast_mean.png)
- [analysis_a_roi_noise_estimate.png](../charts/analysis_a_roi_noise_estimate.png)
- [analysis_a_roi_sharpness.png](../charts/analysis_a_roi_sharpness.png)
- [analysis_a_roi_snr_db.png](../charts/analysis_a_roi_snr_db.png)
- [analysis_b_char_area_median_vs_cer.png](../charts/analysis_b_char_area_median_vs_cer.png)
- [analysis_b_char_height_median_vs_cer.png](../charts/analysis_b_char_height_median_vs_cer.png)
- [analysis_b_char_height_min_vs_cer.png](../charts/analysis_b_char_height_min_vs_cer.png)
- [analysis_b_roi_local_contrast_mean_vs_cer.png](../charts/analysis_b_roi_local_contrast_mean_vs_cer.png)
- [analysis_b_roi_noise_estimate_vs_cer.png](../charts/analysis_b_roi_noise_estimate_vs_cer.png)
- [analysis_b_roi_sharpness_vs_cer.png](../charts/analysis_b_roi_sharpness_vs_cer.png)
- [cer_by_rotation.png](../charts/cer_by_rotation.png)
- [cer_by_text_direction.png](../charts/cer_by_text_direction.png)
- [confounding_char_height_median_vs_roi_sharpness.png](../charts/confounding_char_height_median_vs_roi_sharpness.png)
- [confounding_roi_height_vs_roi_sharpness.png](../charts/confounding_roi_height_vs_roi_sharpness.png)
