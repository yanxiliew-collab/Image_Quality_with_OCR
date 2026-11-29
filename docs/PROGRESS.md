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
| Phase 2 停止點 C（sign_roi.csv、逐字框選工具與座標測試、Pilot 候選名單） | 完成，使用者已確認 Pilot 名單（2026-11-29） | 見第 5 節停止點 C |
| 停止點 C 之後的確認事項（pilot_images.csv、text_direction、旋轉紀錄、偵測框短邊） | 完成（2026-11-29） | 見第 5 節停止點 C2 |
| Phase 2 停止點 D（ROI 指標、字元尺寸統計與 Coverage：程式與合成資料測試） | 完成；真實資料已於 Phase 3 前執行（`e31d80e`） | 見第 5 節停止點 D |
| Phase 2 停止點 E（字元框自動草稿、檢查介面、修正量統計；Pilot 已產生 draft） | 完成，使用者已確認並逐框檢查完成（2026-11-29） | 見第 5 節停止點 E |
| 停止點 E 之後的確認事項（D27 Coverage 分母、D28 標註者、D29 Pilot 改為 12 張、D30 校準說明） | 完成（2026-11-29） | 見第 5 節停止點 E2 |
| 使用者完成標註後的資料檢查（D31～D34） | 完成：發現 sign_64 的 Ground Truth 與字元框不一致 → 使用者授權修正（D34）；D31 防呆已補上（2026-11-29） | 人工資料 `8c2c5a9`、防呆 `73a2e4a`；見第 5 節「Phase 3 前的資料檢查」 |
| 正式結果（roi_analysis、evaluation、report） | 完成（2026-11-29） | `e31d80e`；見第 5 節「正式結果」 |
| Phase 3（統計分析） | 完成，使用者已確認（含 P1～P12，2026-11-29） | 程式 `3e79b9d`、結果 `02b814e`、`3fc9c6e`；見第 5 節 Phase 3 |
| Phase 3 補充（圖表檢查、偵測失敗描述、結論段落） | 完成，使用者已確認（含 P13～P16，2026-11-29） | 程式 `5b5a962`、結果 `6ce4018`、`ccb31f5`；見第 5 節「Phase 3 補充」 |
| Phase 3 收尾（sign_45 備註、結論補充小圖） | 完成（2026-11-29）；**Phase 3 結束，Phase 4 在新對話進行** | 人工資料 `4ecb781`、程式 `996e49f`、報告 `809f970`、本次 commit；見 D35 與第 5 節「Phase 3 收尾」 |
| Phase 4（文件與驗收） | 完成（2026-11-29），等待使用者確認；Push 由使用者執行 | 文件 `bde122c`、`ad53008`；補充 `a5d6db7`；補充 2：`3aa046d`（D36）、`1966433`、`344b9de`、本次 commit；見第 5 節「Phase 4」 |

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
- **已由 D17 取代**：探索家族改用 Detection Region Short Side（`detection_region_short_side`）。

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
  （D19 新增 `text_direction` 欄。）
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

### D15. Pilot 名單（2026-11-29 確認）
- 第 5 節停止點 C 的 17 張全部確認，已寫入 `data/annotations/pilot_images.csv`
  （欄位 `image_id, sha256, selection_reason, annotation_minutes, notes`；`annotation_minutes` 是框選時間，由使用者填寫）。
- **選樣偏誤必須註明**（PROGRESS.md 與所有用到 Pilot 的報告）：選樣時**參考了 OCR 結果**（刻意涵蓋 OCR 正確、有錯字、沒有輸出的圖），
  也**排除了字糊掉的圖**（sign_04、sign_19、sign_22）。Pilot 不是隨機樣本，不代表整個資料集。
- **Pilot 的字元尺寸 vs CER／Hit Rate：即使 N ≥ 5，也只能作描述，不可推論。**
  Phase 3 報告中，這些結果必須明確標示「描述性結果，不可推論」（不寫顯著性、不寫成因果或一般趨勢）。
- **D29 修改：Ground Truth 含 `*` 的 5 張已移出 Pilot，Pilot 現為 12 張**（`pilot_images.csv` 的 `in_pilot` 欄）。

### D16. 逐字框選範圍：只框中文字和數字（2026-11-29 確認；取代規格 9.3 對應部分）
- **英文字母不逐字框選**；只框中文字與數字（每個數字一個框，例如「15」是 2 個框）。看得出字形但無法確定的字仍填 `?`。
- **主要字元尺寸統計只用中文字**；數字另外列出（同樣的統計項目，分開一張表）。
- **Character Box Coverage** = verified 字元框數 / verified Ground Truth（正規化後）中「中文字 + 數字」的數量 × 100%；
  沒有 verified Ground Truth 時填 NA。Ground Truth 中的英文字母、標點、符號不計入分母。
- 規格文件 DEVELOPMENT_SPEC.md 依 D11 不修改，以本條為準；USER_GUIDE 6.4 已同步更新。

### D17. 偵測區域短邊（2026-11-29 確認）
- 新增每張圖的 `detection_region_short_side`：每個偵測框取 min(Width, Height)，再取中位數（Width、Height 的公式同規格 6.5）。
- 原本的 `detection_region_height_*` 欄位保留。
- **Phase 3 探索家族改用 short side**（取代 D4 的 Detection Region Height）。
- METRICS.md 第 10 節說明：橫書時短邊 ≈ 字高，直書時短邊 ≈ 字寬（都包含 unclip 擴張，不是真實字高）。

### D18. 辨識前的旋轉（2026-11-29 確認）
- 從已安裝版本（paddlex 3.7.2）原始碼確認：辨識前，裁切圖「高 / 寬 ≥ 1.5」時會逆時針旋轉 90 度；文字行方向分類（180 度）已關閉。說明寫在 OCR_GUIDE.md 第 6 節。
- `ocr_results.csv` 記錄每個區域是否被旋轉（`regions_json` 的 `rotated_before_rec`）與每張圖的旋轉區域數（`rec_rotated_region_count`），
  **從實際執行流程讀出**（PaddleX 真的呼叫了旋轉才記為 true），不是用門檻自行推算。

### D19. sign_roi.csv 新增 `text_direction`（2026-11-29 確認）
- 值：`H`（橫書）、`V`（直書）、`MIXED`（橫書直書都有）；留空由使用者填寫。
- 欄位順序：`image_id, sha256, roi_type, text_direction, notes`。既有列的值不變，只補上空白欄位。

### D20. Phase 3 依文字方向分開描述（2026-11-29 確認）
- Phase 3 要按 `text_direction`（H／V／MIXED）分開列出 CER 的描述統計。
- 報告須說明：文字方向可能干擾影像品質指標與 OCR 正確率之間的相關性（例如直書的偵測框形狀不同、辨識前會被旋轉）。

### D21. DPI 測試（2026-11-29 確認）
- 使用者平常只用 125%，125% 已由開發者實測（停止點 C）。
- 100%、150% 的測試改為**選用**（USER_GUIDE 6.5 已註明）。

### D22. 字元尺寸統計分組（2026-11-29 確認；修正 C11）
只用 verified 字元框。字元分類：**中文字** = Unicode 漢字（CJK 統一表意文字，含擴充區與相容表意文字）；**數字** = NFKC 後的 0～9；`?` 框；其他（例如英文字母，依 D16 不應出現）。
- **all_boxes**（中文字 + 數字 + `?` 框）：給分析 A（可讀性比較）使用。
- **chinese_only**（只有中文字）：給分析 B（CLEAR 的 CER 相關性）使用，是**主要字元尺寸指標**。
- **digits**（只有數字）：依 D16 另外列出。
- `?` 框數量另外列出。
- **Coverage**（照 C11）：分子 = verified 的中文字 + 數字 + `?` 框數；分母 = verified Ground Truth（正規化後）中的中文字 + 數字數量。
  **（分母已由 D27 取代：分母也算 `?`）**
- 「其他」類的框不放進任何一組，數量另外列出並提醒。

### D23. Phase 3：依辨識前旋轉分開描述（2026-11-29 確認）
- 沒有逐區域的 Ground Truth，所以改成**圖片層級**：比較「有旋轉區域」（`rec_rotated_region_count` ≥ 1）與「沒有旋轉區域」（= 0）圖片的 CER 描述統計。
- 報告須註明：**只是描述**；旋轉與直書高度重疊，**不可推論旋轉本身造成錯誤**。
- 另外列出「1～2 字直書片段未旋轉」的案例（OCR_GUIDE.md 第 6 節的例子，例如 sign_62）。

### D24. Coverage > 100% 的警告（2026-11-29 確認）
- Coverage > 100% 時（框比 verified Ground Truth 的中文字 + 數字還多），在**終端機**與**報告**（每張圖片報告、資料集摘要）輸出警告，
  列出圖片名稱與 Coverage，提示「可能有重複框或框錯字，請檢查標註」。剛好 100% 不警告。
- 數值照實保留（C18：不截斷），警告只是提醒檢查。

### D25. 字元框自動草稿（2026-11-29 確認；**取代規格第 1 節「不做自動中文字分割，字元尺寸只用人工框選」**）
- 逐字框選太耗時，改成「**程式全自動產生字元框草稿，使用者只檢查和修正**」。
- **字元尺寸仍然只採用使用者確認為 verified 的框**（第 12 節統計規則不變）。自動框一律 `box_status = draft`，程式**絕對不可**自動設成 verified。
- 輸入只能用：原始圖片（image_io）、`image_review.csv` 中 verified 的 `final_ground_truth_text`（取出中文字與數字 → 每張圖的框數 N 與每個框的字）、
  `sign_roi.csv` 的 `text_direction`。**不可使用任何 OCR 結果**（偵測框、辨識文字、旋轉紀錄）定位或切字。
- 演算法要求：傳統影像處理（不用深度學習或 Vision API）；自動判斷亮字暗底／暗字亮底；多筆畫合成一個字框；英文字母不框（無法確定時標 low_confidence，不猜）；
  框貼緊筆畫外緣；依閱讀順序指定字（橫書由上到下、由左到右；直書每欄由上到下、欄與欄由左到右）；字數和 N 不一致或切分不確定時仍輸出最佳結果，相關框標 low_confidence 並在報告列出原因。
- 跳過（列在報告）：Ground Truth 空白或含 `*`；已經有使用者手動 verified 框的圖片。PARTIAL 的 `?` 照樣產生框，字填 `?`。
- 實作：`src/auto_character_boxes.py`，`python src/main.py --stage auto_boxes`（不包含在 `all`）。方法見 METRICS.md 第 13 節。

### D26. character_boxes.csv 新欄位與檢查介面（2026-11-29 確認）
- 新欄位：`annotation_method`（`manual`／`auto_draft`（自動、未修改）／`auto_edited`（自動後經使用者調整））、`confidence_flag`（`normal`／`low_confidence`）、
  `auto_x_min`、`auto_y_min`、`auto_x_max`、`auto_y_max`（自動產生時的原始座標；使用者之後修改**不覆蓋**，用來計算人工修正量）。
- 使用者拖曳邊界或改字時，`annotation_method` 自動改成 `auto_edited`。
- 框選工具：開啟圖片直接顯示自動框；low_confidence 用明顯不同的顏色；「下一張未檢查的圖片」按鈕；
  狀態列顯示「自動框數／Ground Truth 字數／low_confidence 數」；保留手動框選（自動結果太差時可刪掉重框）。
- 新增統計（Phase 3 報告使用）：auto 座標與最終 verified 座標的差異（每個字的高度差、寬度差、IoU），以及 auto_draft／auto_edited／manual 各佔多少（METRICS.md 第 14 節）。
- 文件：USER_GUIDE 第 7 節（檢查流程，強調逐框檢查後才能 verified）、METRICS 第 13～14 節（產生方式、人工確認原則、自動輔助可能的系統誤差）。

### D27. Coverage 的分母也算 `?`（2026-11-29 確認；**取代 D22 的 Coverage 分母**）
- Coverage = (verified 的中文字 + 數字 + `?` 框數) / verified Ground Truth（正規化後）中「中文字 + 數字 + `?`」的數量 × 100%。分子不變。
- `character_stats.csv` 新增 `gt_question_count`；`coverage_denominator` = `gt_chinese_count` + `gt_digit_count` + `gt_question_count`。
- **報告必須註明假設**：Ground Truth 中的 `?` 都代表中文字或數字（目前 Pilot 符合；非 Pilot 的 sign_17 中 `?` 代表英文 g）。
  每張圖片報告的字元尺寸段落與資料集摘要第 5 節都會印出這個假設（`character_stats.COVERAGE_QUESTION_ASSUMPTION`）。
- 停止點 E 發現的問題（PARTIAL 圖片的 `?` 讓 Coverage 超過 100%）因此解決：sign_29、sign_15、sign_05 框齊時 Coverage = 100%。

### D28. 自動框的標註者（2026-11-29 確認；修改 C20）
- 自動框被使用者**調整**（拖曳邊界、改字）或**設為 verified** 時，`annotator` 自動改成使用者在工具中設定的代號
  （當時代號欄空白時，儲存時補上；儲存前也會檢查：`auto_edited` 或 verified 的自動框，標註者若還是 `auto`，改成使用者的代號）。
- 沒有動過、仍是 draft 的自動框維持 `annotator = auto`。
- 框的來源由 `annotation_method` 記錄；`auto_x_min` 等原始座標維持不變。

### D29. Pilot 改為 12 張（2026-11-29 確認）
- Ground Truth 含 `*` 的 5 張（sign_03、sign_10、sign_14、sign_16、sign_32）移出 Pilot：**不刪除列**，
  `pilot_images.csv` 新增欄位 `in_pilot`（yes／no），這 5 張填 `no`，`notes` 註明「GT 含 *，無法自動產生，已移出 Pilot」；其他 12 張填 `yes`。
- 程式（框選工具、`auto_boxes`、字元統計）只使用 `in_pilot` 不是 `no` 的列（欄位不存在或空白視為 yes）。
- 移出後的 Pilot：短邊 < 64 px 5 張、≥ 64 px 7 張；Sharpness 低 3、中 5、高 4；橫書 6、直書 6；12 個不同 group。
- **選樣偏誤多一項**（報告須註明）：Ground Truth 含 `*`（有字數不明段落）的 PARTIAL 圖片不在 Pilot；
  剩下的 PARTIAL 圖片（sign_29、sign_15、sign_05）都是字數已知、只有個別字無法確定的圖。

### D30. 邊緣門檻的校準與驗證（2026-11-29 確認）
- 報告必須註明：邊緣門檻 0.5（`AUTO_BOX_EDGE_FRACTION`）是用 sign_01 的 2 個手動框校準的（C30），
  所以 sign_01 自動框與手動框的比較**不能當成獨立驗證**。
- **自動框的準確度以使用者檢查完成後的修正量統計（`auto_box_review_*.csv`，METRICS.md 第 14 節）為準。**

### D31. image_review.csv 中 `?` 與 `*` 的意義（2026-11-29 確認）
- `?`：**一個**認不出的字（字數已知，算 1 個字）。
- `*`：**字數不明的段落**（可能是 0 個或多個字）。
- **程式不可把 `*` 當成一般字元納入任何統計**（字數 N、CER、Hit Rate、Coverage 分母、字元分類等都不可以）。
- 依可讀性定義（規格 7.3），CLEAR 的 Ground Truth 不應該有 `?` 或 `*`；目前 45 張 CLEAR 都沒有（2026-11-29 檢查）。含 `*` 的 9 張全部是 PARTIAL（sign_03、10、13、14、16、18、20、25、32）。
- 目前程式的情況（2026-11-29 檢查）：PARTIAL 不計算 N 與 CER（D5），所以 `*` 不會進入 CER 統計；`auto_boxes` 跳過含 `*` 的圖（D25）；含 `*` 的 5 張已移出 Pilot（D29）；
  Coverage 分母只算中文字、數字、`?`，`*` 不會被算成字。
- **防呆（使用者確認後、正式執行前已補上並測試）**：
  - `ocr_evaluation`：CLEAR 的 Ground Truth（NFKC 後，所以全形 `？`、`＊` 也算）含 `?` 或 `*` 時，`evaluation_status = na_invalid_ground_truth`，CER 等全部 NA，`na_reason` 說明原因；
    終端機警告，`dataset_summary.csv` 新增 `clear_invalid_ground_truth_count` 並列出檔名（不可默默刪除）。OCR 執行失敗的判斷在這之前（失敗數照常計入）。
  - `character_stats`：Ground Truth 含 `*` 時 Coverage 與分母填 NA（字數不明，分母無法確定），`na_reason` 說明；字元尺寸統計不受影響（只看 verified 框）。字元框的字填 `*` 時歸為「其他」，不納入任何一組。
  - 測試：新增 6 個（全形標記、CLEAR 含 `?`／`*` 不計算、OCR 失敗優先、PARTIAL 的 `*` 不計入 ΣN、摘要列出檔名、Coverage NA、`*` 框歸為其他）。

### D34. sign_64 的 Ground Truth 修正（2026-11-29，**經使用者授權的人工欄位修改**）
- 使用者授權開發者把 `image_review.csv` 中 sign_64 的 `final_ground_truth_text` 由「公區速限」改為「工區速限」。
- 依據：使用者框選時確認第 1 個字是「工」（`character_boxes.csv` 備註「經確認是工沒錯 可能之前打錯了」），**不是根據 OCR 結果**。
- `human_notes` 加註「GT 由使用者授權修正：公→工（框選時確認）」。
- 只改這兩格；寫入前備份 `data/annotations/backup/image_review_20261129_132734_804508.csv`（和修改前逐位元組相同）。
  `git diff` 確認：只有 sign_64 的 `final_ground_truth_text` 與 `human_notes` 改變；BOM、CRLF、其他 66 列與其他欄位不變。
- 依使用者在對話中的明確授權執行（之後的 D35 是第二次）。

### D35. sign_45 的 human_notes 刪除（2026-11-29，**經使用者授權的人工欄位修改**）
- Phase 3 發現 sign_45 的 `human_notes`「先左邊牌再右邊牌」和圖片不符；使用者看圖確認 sign_45 只有一塊路牌，這是 sign_44 的備註誤填，授權開發者刪除。
- 只把 sign_45 的 `human_notes` 改成空白；寫入前備份 `data/annotations/backup/image_review_20261129_141552_176850.csv`（和修改前逐位元組相同）。
  `git diff` 確認：只有 sign_45 的 `human_notes` 改變；`final_ground_truth_text`（高鐵站）、其他 66 列、其他欄位、BOM、CRLF 都不變。Commit `4ecb781`。
- 不影響任何數值；sign_45 的每張圖片報告不再顯示這段備註。

### D36. image_manifest.csv 行尾空欄位的清除（2026-11-29，**經使用者授權的格式修正**）
- Phase 4 補充時發現 sign_24、sign_29、sign_35、sign_58、sign_65 這 5 列在 `notes` 後面多一個沒有欄位名稱的空欄位（行尾多一個逗號）；使用者授權開發者清除，用獨立的 commit 處理。
- 只移除這 5 列行尾的逗號（共 5 個位元組）；寫入前用 `file_utils.backup_file()` 備份 `data/annotations/backup/image_manifest_20261129_180201_253273.csv`（和修改前的 `HEAD` 版本逐位元組相同）。
- 確認：修改後的檔案 =「修改前的檔案去掉這 5 列行尾逗號」（逐位元組比對）；BOM 保留；CRLF 68 個不變、沒有單獨的 LF；每一列的欄位數都等於欄位名稱數；
  `git diff` 只有這 5 列，差異只有行尾逗號；`group_id`、`notes` 等所有值不變。Commit `3aa046d`。
- 檔案 SHA256：`1e0fa253…` → `3b1d7479…`（之後的 `run_info.txt` 會記錄新值）。**不影響任何數值**：`group_id` 沒有改變，所以 correlation 不需要重跑。

### D32. COMPOSITE 圖片的 Ground Truth 順序與分析 B（2026-11-29 確認）
- COMPOSITE 圖片的 Ground Truth 是「**一塊路牌讀完再讀下一塊**」；程式串接 OCR 文字時是整張圖「由上到下、同一行由左到右」排序（規格 8.1）。兩者規則不同。
- 所以 COMPOSITE 的 CER 可能因為排序不同而偏高（不一定是辨識錯誤）。
- **分析 B（CER 相關性）的主要分析只用 `roi_type = SINGLE`**；包含 COMPOSITE 的結果另外列出作比較，報告須註明「排序差異會讓 COMPOSITE 的 CER 偏高」。
- 目前 COMPOSITE 10 張，其中 CLEAR 5 張（sign_42、44、46、52、63）。

### D33. 框選時間（2026-11-29 使用者說明）
- `pilot_images.csv` 的 `annotation_minutes` 沒有逐張記錄，**維持空白，不填估計值**。
- 使用者估計：**檢查自動框平均約 1 分鐘／張**（未逐張計時，屬於估計值）。這是**檢查與修正自動草稿**的時間，**不是從頭手動框選**的時間。
- 報告引用時必須註明是估計值。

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

### 開發者在停止點 C2 自行做的決定（2026-11-29；C12～C14 使用者已確認，C11 由 D22 修正）

| # | 決定 | 理由 |
|---|---|---|
| C11 | D16 的字元分類（實作字元尺寸統計時使用）：**中文字** = Unicode 的漢字（CJK 統一表意文字，含擴充區與相容表意文字）；**數字** = NFKC 正規化後的 0～9（全形數字會變成半形）；`?` 框計入 Coverage 的分子，但**不放進**中文字或數字的尺寸統計，另外列出數量 | `?` 代表無法確定是哪個字，也就無法確定是中文字還是數字；放進任何一類都會混入未知類別 |
| C12 | 框選工具在「字」填了英文字母時顯示提醒（不阻擋儲存） | D16：英文字母不框選；只提醒，由使用者決定是否刪除 |
| C13 | 旋轉紀錄的讀取方式：包住 PaddleX 的 `get_minarea_rect_crop`，並只在 `crop_image_regions` 模組中把 `np.rot90` 換成「先記錄、再呼叫原本的 `np.rot90`」；用多邊形座標完全相同對應到每個區域，對應不到時記為 NA（並寫入 error_log），不推算 | D18 要求從實際流程讀出；只有 PaddleX 真的呼叫 rot90 才會記為 true。判斷門檻的公式沒有在本專案重寫 |
| C14 | `rec_rotated_region_count`：任何一個區域是 NA 時整張填 NA；`detection_region_short_side` 和 `detection_region_height_*` 使用同一組區域（含空字串區域） | 部分未知時不能給出確定的數量；兩個尺寸欄位用同一組框才能互相比較 |

### 開發者在停止點 D 自行做的決定（2026-11-29，使用者已確認；C18 補充見 D24）

| # | 決定 | 理由 |
|---|---|---|
| C15 | 字元尺寸統計與 Coverage 在 **`evaluation` 階段**計算（輸出 `results/csv/character_stats.csv`），不新增命令列階段 | Coverage 需要 verified Ground Truth（和 OCR 評估同一個輸入）；修改字元框或 Ground Truth 後只需重跑 `evaluation`，不需要重跑 OCR（規格第 13 節） |
| C16 | `roi_metrics.csv` 的指標欄位名稱和 `image_metrics.csv` 相同；ROI 指標用同一個函式重新計算（不是複製全圖結果）；`roi_type`／`text_direction` 空白、值不正確、或 SHA256 和 `sign_roi.csv` 不同時輸出 NA，原因寫在 `label_na_reason`（決定 C1 留下的「SHA256 改變時 ROI 分析如何處理」） | 「依 sign_roi.csv 裁切再計算」的流程保持完整，未來如果改回真的框選 ROI 不必改架構；標記可能過期時不能當成有效分組 |
| C17 | 字元框排除規則：draft 只計數；verified 但 SHA256 不同（`stale_box_count`）或座標／狀態不合理（`invalid_box_count`）→ 不納入；「其他」類（例如英文字母）→ 不納入並提醒。統計範圍 = Pilot 圖片 + 任何有字元框的圖片（`in_pilot` 欄標示，非 Pilot 會提醒） | 不默默刪除或修正人工資料，只排除並計數；非 Pilot 的框不應該存在，但如果有，要讓使用者看得到 |
| C18 | Coverage 的分子、分母分開記錄（`coverage_numerator`、`coverage_denominator`、`gt_chinese_count`、`gt_digit_count`）；超過 100% 不截斷；分母為 0 填 NA | 讓使用者能檢查 Coverage 是怎麼算出來的；比照 CER「可以大於 100%，不可截斷」的規則 |

### 開發者在停止點 E 自行做的決定（2026-11-29；使用者已確認，C20 由 D28 修改，C30 的報告方式見 D30）

| # | 決定 | 理由 |
|---|---|---|
| C19 | 多一個程式欄位 `auto_reason`（low_confidence 的原因，以「；」分隔；normal 或手動框為 NA） | D25 要求列出原因；放在 CSV 裡，框選工具選取框時就能直接顯示，不必對照報告。它是程式欄位，不是 `notes`（`notes` 留給使用者） |
| C20 | 自動框的 `annotator = auto`；使用者修改或改狀態後變成使用者填的標註者（**由 D28 修改**） | 沿用 C5「annotator = 最後新增或修改該框的人」 |
| C21 | **只要圖片已經有任何字元框就跳過**（不只「手動 verified」）；另提供 `--regenerate-untouched-auto`：框全部是「沒改過的 auto_draft 且仍是 draft」的圖片才會重新產生 | 有框代表可能有使用者的工作（例如手動 draft、已改過的自動框），一律不覆蓋；之後改進演算法時，可以只重做完全沒動過的圖 |
| C22 | 另外跳過：Ground Truth 不是 verified、`image_review.csv` 或 `sign_roi.csv` 的 SHA256 和目前圖片不同、這張圖的框有無法讀取的列 | 輸入可能過期或不完整時不產生草稿 |
| C23 | 舊版檔案的列（自動草稿功能之前，例如 sign_01 的 2 個框）：`annotation_method` 補 `manual`，其他新欄位補 NA；原本的欄位一個字都不改 | 這些框都是手動畫的；程式欄位「不適用」寫 NA（B12） |
| C24 | 觸發 `auto_edited`：拖曳邊界（座標真的改變）或改「字」；只改備註、只改 draft／verified 狀態不算；改了又拖回原位置仍算 `auto_edited` | D26 的定義；實際修正量另由 auto_* 與最終座標計算 |
| C25 | 「未檢查」= 這張圖還有 draft 框，或完全沒有框（含跳過的圖）；從下一張開始找，最後一張之後繞回第一張 | 沒有框的圖也還需要使用者處理（手動框或確認不框） |
| C26 | 「本張全部 → verified」：還有 draft 的自動框時先跳出確認視窗（「已經逐框檢查完成了嗎？」），回答否就不改 | D26 要求強調不可未看就整張 verified；工具也提醒一次 |
| C27 | `text_direction` 是 MIXED 或空白時：橫書、直書都試，取罰分低的，**全部框標 low_confidence**（閱讀順序無法確定）。Pilot 沒有 MIXED | D25 只定義了 H、V 的閱讀順序 |
| C28 | 連續數字先當成一格再切開；直書中的連續數字假設「橫排在同一格」（例如 sign_40 的「20」） | 台灣直書路牌的數字通常橫排；切不開時標 low_confidence |
| C29 | 修正量統計在 `evaluation` 階段計算，輸出 `results/csv/auto_box_review_boxes.csv`、`auto_box_review_summary.csv`；另外多列四條邊的位移、normal 與 low_confidence 分開統計 | 和 C15 相同理由；邊的位移可以看出「自動框是否系統性偏小／偏大」（METRICS.md 第 13 節的系統誤差） |
| C30 | 框的邊緣 = 這個字筆畫強度（第 90 百分位數）的一半（半高寬）。只有 sign_01 的 2 個手動框可以對照：門檻比例 0.3～0.55 的誤差總和都是 4～6 px，選有物理意義的 0.5（**報告註明方式見 D30**） | 沒有足夠的人工資料可以調參；修正量統計（C29）之後可以檢查是否系統性偏小 |
| C31 | 一併提交使用者尚未提交的人工資料（`image_review.csv`、`sign_roi.csv`、`image_manifest.csv` 的 notes、`character_boxes.csv`）：提交前確認只有人工欄位改變、BOM 與 CRLF 不變 | 自動草稿的輸入就是這些檔案；先提交原始版本，自動草稿的 diff 才看得清楚 |

### 開發者在 Phase 3 自行做的決定（2026-11-29，使用者已確認 P1～P12）

| # | 決定 | 理由 |
|---|---|---|
| P1 | 主要家族與三個輔助家族的 BH 校正**只在 3 組 ROI 指標之間進行（m = 3）**；Pilot 字元尺寸 3 組只列係數，不計算 P、Q。另列 `bh_q_if_6_tests`：6 組都算進 BH、字元尺寸的 P 以最保守的 1 代入時，ROI 3 組 Q 值的上限 | D15「不寫顯著性」優先於規格「6 組 × CER 做 BH」；只用 m = 3 會讓 Q 偏小，所以附上保守上限（本次 ROI 3 組的上限 0.48～1.00） |
| P2 | `roi_type = SINGLE` 的主要樣本套用到分析 B 的**全部**家族（含探索家族、混淆說明、D20、D23）與分析 A；包含 COMPOSITE 的結果全部另外列出 | 規格只寫「ROI 指標」；D32 說分析 B 的主要分析只用 SINGLE。探索家族的 Y 也是 CER，同樣受排序影響 |
| P3 | 旋轉比較（D23）分 3 組：有旋轉區域、沒有旋轉區域（有偵測區域）、沒有偵測到文字區域 | 沒有偵測區域的圖不可能被旋轉，CER 一定是 100%；放進「沒有旋轉」會混入和旋轉無關的失敗 |
| P4 | 「1～2 字直書片段未旋轉」清單：整張圖 `text_direction = V`、OCR 辨識字數（NFKC、去空白後）1～2、`rotated_before_rec = false`；MIXED 不列入；報告標為候選清單 | 沒有逐區域的方向標記；字數是 OCR 的字數（例如 sign_62「馬史」其實是「駛」一個字） |
| P5 | group 分析的條件：分析樣本中有 group 包含 2 張以上圖片，且不同 group ≥ 5。本次沒有 → 不計算，報告說明原因並列出資料集中 3 個多張圖片的 group 各自的狀態 | 每組只有 1 張時，group 中位數和逐張數值完全相同 |
| P6 | 混淆說明在分析 B 的樣本上計算（不是全部 67 張）；ROI Height vs ROI Sharpness 列 Raw P（不屬於 BH 家族）；字元高度 vs Sharpness 是 Pilot，只列係數 | 和分析 B 同一批圖片，才能說明那些相關可能混入大小的影響 |
| P7 | 報告不以單一門檻宣告「顯著」；只附註「0.05 是常見參考值，不是本專案驗證過的門檻」 | 規格不可編造門檻；樣本小 |
| P8 | Q1／Q3 用 `numpy.percentile` 的線性內插（numpy 預設方法） | 固定一種方法；寫在 docstring 與報告 |
| P9 | Phase 3 報告寫在新模組 `src/analysis_report.py`，由 `report` 階段呼叫；`correlation` 另外輸出 `analysis_dataset.csv`（每張圖片一列的分析資料） | report.py 已經很長；分析資料表讓使用者能自己檢查每個數字的來源 |
| P10 | 圖表只畫主要樣本（SINGLE）；Pilot 散佈圖標出圖片名稱；盒鬚圖疊上每張圖片的點（固定亂數種子的水平微調）；趨勢線是最小平方直線，標「僅供視覺參考」；顏色用資料視覺化參考色盤（藍、橘＋中性灰），字型用系統的 Microsoft JhengHei | 樣本少，看得到每個點比只看盒子清楚；重跑時圖表逐位元組相同（已驗證） |
| P11 | 每張圖片報告：COMPOSITE 圖片在評估段落加註排序差異（D32；PARTIAL 的 COMPOSITE 也會顯示這段說明）；有 `human_notes` 時顯示 | 使用者要求報告註明 D32；備註是判讀 Ground Truth 的重要資訊（例如 sign_64 的授權修正） |
| P12 | correlation_analysis.md 引用「停止點 E 自動產生 71 個框」這個紀錄值（程式常數，註明來源），算出被刪除的自動框數（2 個） | 被刪除的框不在 `character_boxes.csv`，無法從 CSV 算出；修正量統計因此偏樂觀，必須說明 |

### 開發者在 Phase 3 補充時自行做的決定（2026-11-29，使用者已確認 P13～P16）

| # | 決定 | 理由 |
|---|---|---|
| P13 | 盒鬚圖中 n < 5 的組只畫點與中位數短線，不畫盒子；n = 0 的組寫「沒有資料（NA）」；圖下方加註圖例說明 | 2～4 個點內插出的 Q1／Q3 看起來像有分布，會誤導（和 N < 5 填 NA 的規則一致） |
| P14 | 只有一組點的散佈圖不放圖例，改在圖下方註明「每個點 = 一張圖片；灰色虛線 = 最小平方直線」；Pilot 圖中靠在一起、又在 Y 範圍下方 25% 的點，名稱往下錯開並畫細線連回自己的點（Y 軸不顯示負刻度） | 圖例的記號畫在資料區內，看起來像多一個資料點；原本往上疊的名稱會靠近別的點，看不出對應哪一個 |
| P15 | 偵測失敗 = OCR 成功但 `detected_region_count = 0`；「錯誤」同時用張數與錯誤字元數 Σ(S + D + I) 分成「偵測失敗」與「其他」；短邊 = min(寬, 高)（`image_metrics.csv`），界線 64 px；另附「不限可讀性」的張數作參考 | 使用者要求的兩類分法；錯誤字元數才能看出偵測失敗對 Micro CER 的影響；64 px 等於 `text_det_limit_side_len` |
| P16 | 檢定力用 Fisher z 近似（Spearman 標準誤 sqrt((1 + ρ²/2)/(n − 3))，Bonett & Wright 2000），雙尾 α = 0.05、未含 BH 校正，輸出 `power_reference.csv`（ρ = 0.2～0.5）；開發時用雙變量常態模擬 4000 次確認（ρ = 0.3、N = 40：近似 0.453、模擬 0.468） | 使用者要求寫明「N = 40 偵測 ρ = 0.3 檢定力不足」，需要具體數字；這是設計時的參考值，不是事後檢定力分析 |

---

## 4. 已知限制與待辦

- OpenCV `ksize=3` 的 Laplacian 核是 `[[2,0,2],[0,-8,0],[2,0,2]]`，對 1 px 交錯的棋盤格紋理反應為 0（測試發現，已寫進指標說明）。
- 本資料多數圖片很小（最小 37×17 px），PaddleOCR 偵測前會把短邊小於 64 px 的圖片放大到 64 px（再四捨五入到 32 的倍數）。這是模型內部縮放，屬於研究條件。
- ~~`image_review.csv` 目前全部是 `pending`~~ → 2026-11-29 使用者已把 67 張全部審核為 verified，正式評估已執行（第 5 節「正式結果」）。
- ~~README.md 在 Phase 4 撰寫（含規格 6.6 的模型選擇說明）~~ → Phase 4 已完成（`bde122c`）。
- ~~Phase 2：等使用者完成框選與 CSV 填寫後才用真實資料執行~~ → 已用真實資料執行（`e31d80e`）。
- **直書文字的偵測區域高度是「整欄長度」，不是字高**（停止點 C 發現）：規格 6.5 的 Height = (左邊長 + 右邊長) / 2，直書的一欄文字會得到很大的值
  （例：sign_38「檳榔」兩字直書，`detection_region_height_median` = 133.0 px；同一個框的短邊 = 88.0 px）。
  已依 D17 新增 `detection_region_short_side`（Phase 3 探索家族改用它），並依 D20 按文字方向分開描述。
- **短的直書片段不會被旋轉**（停止點 C2 發現）：PaddleX 只在裁切圖「高 / 寬 ≥ 1.5」時旋轉，
  直書但只有 1～2 個字的偵測框可能低於門檻，會被當成橫書辨識（例：sign_62 的「馬史」框 28×24 px、「减」框 30×23 px，都沒有旋轉）。
- **小圖的 Laplacian Variance 都偏高**：短邊 < 64 px 的 19 張全部落在 Sharpness 的中、高三分位（沒有任何一張在低三分位）。Sharpness 和圖片大小互相影響，Phase 3 解讀時要注意。
- ~~PARTIAL 圖片的 `?` 會讓 Coverage 超過 100%~~（停止點 E 發現）→ **已由 D27 解決**（分母也算 `?`）。
  仍有的限制：Ground Truth 的 `?` 若代表英文字母（例如非 Pilot 的 sign_17 的 g），分母會多算；目前 Pilot 沒有這種情況。
- 框選工具的「依閱讀順序重新排序」是橫書規則（C4），直書的圖按了會把 `char_index` 改成橫書順序（只影響順序，不影響統計）。USER_GUIDE 6.3 已提醒直書不要按。
- **可能是同一塊實體路牌、但 group_id 不同的圖片**（只是目視發現，程式不改分組，請使用者依 D13 判斷）：
  sign_24 與 sign_29（都是「禁止15噸以上 大貨車左轉」）；sign_35、sign_58、sign_65（都是「大型車併行 機車嚴禁」）。
  目前 group_id 仍各自獨立；Phase 3 報告的「限制」段落已註明。若要合併，改 `image_manifest.csv` 後重跑 `correlation`、`report`。

- **自動框的修正量統計偏樂觀**：使用者刪除後重框的自動框（sign_05 的 2 個）不在 `auto_box_review_*.csv` 中（correlation_analysis.md 第 13 節已說明）。
- ~~**sign_45 的 `human_notes` 可能填錯列**~~ → **已由 D35 處理**（使用者確認後授權刪除）。原紀錄：備註是「先左邊牌再右邊牌」，但圖片只有一塊「高鐵站」路牌，`roi_type = SINGLE`、Ground Truth「高鐵站」也和圖片一致；
  sign_44（COMPOSITE）有幾乎相同的備註。只影響備註文字，不影響任何數值。`human_notes` 是人工欄位，程式沒有修改，等使用者判斷。
- **Tk 視窗測試偶爾 skip**（Phase 3 發現）：`test_character_annotation.py` 的真實 Tk 視窗測試有時出現「Can't find a usable tk.tcl」（連跑 3 次有 1 次），測試設計是無法建立 Tk 視窗時 skip。和 Phase 3 的修改無關，原因未查明。
  Phase 4 再觀察：使用者的 `.venv` 跑 8 次有 7 次 skip，全新環境跑 4 次有 1 次 skip（錯誤訊息是讀取 Python 安裝資料夾的 `tcl8.6/init.tcl` 或 `tk.tcl` 失敗，
  例如「couldn't read file ... No error」）；兩個環境用的是同一個 Python 安裝資料夾的 Tcl／Tk。在使用者的 `.venv` 直接建立 `tkinter.Tk()` 可以成功（Tk 8.6.13）。
  所以不是某個環境壞掉，而是時好時壞，原因仍未查明。框選工具在 Phase 2、3 由使用者實際使用正常；這個 skip 只影響「自動測試能不能開真的視窗」。
- **OCR 時間差異比之前觀察到的大**（Phase 4 發現）：重現性檢查（同一台電腦、全新環境）的平均 OCR 時間 0.374 秒，已提交結果是 0.238 秒（約 +57%；
  Phase 1 三次執行最多相差約 38%）。OCR 文字、分數、多邊形完全相同，只有時間不同。OCR 時間只能當作同一次執行內的參考。
- **刪除 `results/` 後重跑，`results/charts/.gitkeep` 不會重新產生**（Phase 4 發現）：`git status` 會顯示它被刪除；不影響任何結果，若在正式資料夾重跑，用 `git checkout -- results/charts/.gitkeep` 還原即可。
- ~~**新增圖片時，`image_manifest.csv` 有 5 列的行尾空欄位會被移除**~~（Phase 4 補充時的子資料夾測試發現，只在暫存資料夾的 clone 中測試）→ **已由 D36 處理**（使用者授權清除，`3aa046d`）。
  原紀錄：sign_24、29、35、58、65 這 5 列比欄位名稱多一個空欄位（行尾多一個逗號，應是用 Excel 編輯 `notes` 時留下的）；新增圖片時程式重寫 manifest，這個沒有欄位名稱的空值會被丟掉。
  程式沒有修改：之後若再用 Excel 留下這種空欄位，新增圖片時仍會被移除（README 第 11.4 節已註明）。
- ~~可能是同一塊實體路牌、但 group_id 不同的圖片~~（第 4 節上方）→ `image_manifest.csv` 的 `notes` 顯示使用者已確認 sign_24／29 與 sign_35／58／65 是**不同實體路牌**（`b5b6338`）；
  README 第 13 節、Phase 3 報告（correlation_analysis.md 第 14 節、readability_analysis.md 第 6 節）都已依此更新（使用者確認，`1966433`、`344b9de`）。
- `e31d80e` 的 commit 訊息把 roi_analysis 的 Run ID 誤寫成 `RUN_20261129_132932`，正確是 `RUN_20261129_132942`（以 run_info.txt 與第 5 節為準；不改寫 Git 歷史）。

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
| DPI | 本機（125%）：`SetProcessDpiAwareness(2)` 成功，Tk 每英吋像素 120.1；已截圖確認畫面完整。使用者平常只用 125%；100%、150% 改為選用（D21） |

#### Pilot 名單（17 張，使用者已確認，見 D15；**停止點 E 之後依 D29 移出 5 張，現為 12 張**）

> **選樣偏誤**：選樣時參考了 OCR 結果，也排除了字糊掉的圖（sign_04、sign_19、sign_22），不是隨機樣本。
> Pilot 的字元尺寸 vs CER／Hit Rate 結果，**即使 N ≥ 5 也只能作描述，不可推論**；Phase 3 報告必須明確標示。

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
- 依 D16 英文字母不框選，所以工作量約 98 個框（中文字與數字）。

### 停止點 C2（2026-11-29，停止點 C 之後的確認事項）

**Commit**：`56c56f9`（pilot_images.csv）→ `81824d7`（sign_roi.csv `text_direction`）→ `486215c`（旋轉紀錄、偵測框短邊）→ `b346fa4`（重新產生結果）→ `abc8eac`（文件、框選工具的英文字母提醒）。
**Push**：由使用者執行。

| 項目 | 結果 |
|---|---|
| `pilot_images.csv` | 17 列；SHA256 與 manifest 17/17 一致；17 個不同 group |
| `sign_roi.csv` | 補上 `text_direction` 欄（67 列全部空白）；`roi_type`、`notes` 的值不變 |
| 旋轉規則（原始碼） | paddlex 3.7.2 `crop_image_regions.py` 的 `CropByPolys.get_rotate_crop_image`：透視裁切後 `if dst_img_height * 1.0 / dst_img_width >= 1.5: dst_img = np.rot90(dst_img)`（逆時針 90 度）；文字行方向分類關閉，所以沒有 180 度旋轉（OCR_GUIDE.md 第 6 節） |
| 旋轉紀錄驗證 | 5 張圖（sign_01、30、38、60、62）：記錄為旋轉的框，送進辨識模型的影像都變成寬大於高（例：sign_01 偵測框 26×65 → 辨識輸入 26 高 × 65 寬），沒有旋轉的維持原方向 |
| 正式執行 | `python src/main.py --stage all`，Run ID `RUN_20261129_001020`，程式 Commit `486215c`，執行時程式碼沒有未提交修改 |
| OCR | 67 / 67 成功，0 失敗，10 張沒有輸出文字；**67 張的文字、分數、多邊形與前一次完全相同**；`det_*`、`detection_region_height_*` 也完全相同 |
| 旋轉 | 176 個區域中 57 個在辨識前被旋轉 90 度；35 張圖至少有 1 個旋轉區域；0 個區域對應不到紀錄（error_log 沒有新紀錄） |
| 偵測框短邊 | 57 張有值：中位數 27.3 px（最小 10.0、最大 88.0）；同一批圖的 height 中位數是 43.2 px（最大 329.3）。height − short side 差最多的是 sign_36（276.3 px）、sign_39、sign_09、sign_45、sign_31（都是直書） |
| 測試 | 112 個單元測試全部通過（新增：sign_roi 舊檔補欄位 1 個、旋轉紀錄與短邊 3 個、英文字母提醒 1 個） |

### 停止點 D（2026-11-29，Phase 2 其餘：程式與合成資料測試）

**Commit**：`4caae90`（ROI 指標、字元尺寸統計、Coverage）→ 本次 commit（D24：Coverage > 100% 警告）。**Push**：由使用者執行。
**沒有用真實資料產生正式結果**（依使用者指示，等框選與 CSV 填寫完成後再執行；`results/` 沒有改變）。

| 項目 | 結果 |
|---|---|
| `src/roi_analysis.py` | `--stage roi_analysis` → `results/csv/roi_metrics.csv`（METRICS.md 第 11 節） |
| `src/character_stats.py` | 由 `--stage evaluation` 呼叫 → `results/csv/character_stats.csv`（METRICS.md 第 12 節；D22、C15～C18） |
| `src/report.py` | 每張圖片報告第 4 節加入 ROI 標記與字元尺寸（三組統計、Coverage、NA 原因、Pilot 只能描述的提醒）；資料集摘要新增第 5 節 |
| 測試 | 125 個單元測試全部通過（停止點 D 新增 11 個：ROI 3 個、字元統計與報告 8 個；D24 再新增 2 個：Coverage > 100% 的判斷、終端機與報告警告。全部用合成影像與暫存 CSV） |
| D24 警告 | `character_stats` 在終端機列出 Coverage > 100% 的圖片與數值；每張圖片報告與資料集摘要也顯示警告與圖片名稱；剛好 100% 不警告 |
| 真實檔案冒煙測試（輸出寫到暫存資料夾，不進 `results/`） | ROI：67 / 67 成功，roi_type、text_direction 全部 NA（尚未填寫）；67 / 67 張的 ROI 指標和 `image_metrics.csv` 完全相同。字元統計：17 張 Pilot，verified 框 0 個（`character_boxes.csv` 尚未建立） |

**等使用者完成標註後才能跑的命令**（在專案根目錄）：

| 使用者完成的事 | 命令 | 產生 |
|---|---|---|
| `sign_roi.csv` 填好 `roi_type`、`text_direction` | `.venv\Scripts\python.exe src\main.py --stage roi_analysis` | `results/csv/roi_metrics.csv` |
| `image_review.csv` 的 Ground Truth 審核為 verified，且 Pilot 字元框標為 verified | `.venv\Scripts\python.exe src\main.py --stage evaluation` | `ocr_evaluation_verified.csv`、`dataset_summary.csv`、`character_stats.csv`、`auto_box_review_boxes.csv`、`auto_box_review_summary.csv`（停止點 E） |
| 上面兩步之後 | `.venv\Scripts\python.exe src\main.py --stage report` | 每張圖片報告、`dataset_summary.md` |
| 全部完成後（替代上面三步） | `.venv\Scripts\python.exe src\main.py --stage all` | 全部（OCR 與影像指標使用快取，但仍會載入 PaddleOCR） |

### 停止點 E（2026-11-29，字元框自動草稿：D25、D26）

**Commit**：見下方「Commit 紀錄」。**Push**：由使用者執行。

| 項目 | 結果 |
|---|---|
| `src/auto_character_boxes.py` | 自動草稿演算法（METRICS.md 第 13 節）與 `--stage auto_boxes`（跳過規則、寫入前備份、只寫 draft） |
| `src/character_annotation.py` | 新欄位讀寫（舊列補 manual／NA）、low_confidence 洋紅色粗框、選取時顯示原因、狀態列「自動框數／Ground Truth 字數／low_confidence 數」、「下一張未檢查的圖片」、拖曳邊界或改字 → auto_edited、「本張全部 → verified」的確認視窗 |
| `src/auto_box_review.py` | 修正量統計（`--stage evaluation` 時計算；METRICS.md 第 14 節） |
| 測試 | 148 個單元測試（新增 23 個：自動草稿 15 個、框選工具 5 個（含真的 Tk 視窗）、修正量 3 個）。合成圖片：多筆畫方塊字在已知位置，涵蓋橫書、直書兩欄、亮字暗底、暗字亮底、中英混合、橫書與直書的數字、MIXED、字數不一致；清晰圖片四條邊誤差 0 px，模糊（σ = 0.7）加雜訊 ≤ 1 px；英文行沒有任何框 |
| 真實資料對照 | sign_01（使用者手動 verified 的 2 個框，自動草稿時跳過）另外試算：8 條邊中 4 條相同、4 條差 1 px（自動框略小），**沒有寫入 CSV**。**邊緣門檻 0.5 就是用這兩個框校準的，所以不是獨立驗證（D30）** |

**Commit 紀錄**：`b5b6338`（使用者的人工資料：image_review、sign_roi、manifest notes、sign_01 手動框；提交前確認只有人工欄位改變，C31）→
`813c637`（程式、測試、文件）→ 本次 commit（Pilot 自動草稿寫入 `character_boxes.csv`、`results/run_info.txt`、本節）。

**正式執行**：`python src/main.py --stage auto_boxes`，Run ID `RUN_20261129_032919`，程式 Commit `813c637`（執行時程式碼沒有未提交修改）。
寫入前備份：`data/annotations/backup/character_boxes_20261129_032921_314360.csv`（和 `b5b6338` 提交的版本逐位元組相同）。
終端機輸出另存 `logs/auto_boxes_pilot_run.txt`（不進 Git）。

| 圖片 | 方向 | 自動框 | N | low_confidence | 亮暗判斷 | 開發者目視（只供參考，以使用者檢查為準） |
|---|---|---|---|---|---|---|
| sign_01 | V | — | 2 | — | — | 跳過：已有手動 verified 框 2 個 |
| sign_10 | V | — | — | — | — | 跳過：Ground Truth 含 `*` |
| sign_56 | H | 6 | 6 | 0 | 暗字亮底 | 位置看起來正確；字很小，邊界可能差 1 px |
| sign_29 | H | 12 | 12 | 6 | 暗字亮底 | **可能需要大幅修正**：低對比；「15」切法、第二行的框偏大 |
| sign_64 | V | 4 | 4 | 1 | 暗字亮底 | 「工」的框偏大（low_confidence），其餘看起來正確 |
| sign_16 | H | — | — | — | — | 跳過：Ground Truth 含 `*` |
| sign_15 | H | 11 | 11 | 0 | 亮字暗底 | 位置看起來正確 |
| sign_14 | H | — | — | — | — | 跳過：Ground Truth 含 `*` |
| sign_38 | V | 2 | 2 | 2 | 亮字暗底 | 兩字上下相連、被切開；框可能偏大，需檢查四條邊 |
| sign_40 | V | 10 | 10 | 8 | 暗字亮底 | **可能需要大幅修正或重框**：模糊、傾斜、兩欄靠近邊框；多個框位置或大小不對 |
| sign_32 | H | — | — | — | — | 跳過：Ground Truth 含 `*` |
| sign_30 | H | 3 | 3 | 0 | 亮字暗底 | 位置看起來正確；英文行與 ◀ 沒有被框 |
| sign_05 | H | 2 | 2 | 2 | 暗字亮底（不確定） | **自動結果錯誤，建議刪掉重框**：「三」與「?」都沒有找到正確位置 |
| sign_03 | H | — | — | — | — | 跳過：Ground Truth 含 `*` |
| sign_62 | V | 11 | 11 | 5 | 暗字亮底 | 右欄 6 字看起來正確；**左欄 5 字（陰影、較淡）可能需要較多修正** |
| sign_60 | V | 4 | 4 | 0 | 暗字亮底 | 位置看起來正確 |
| sign_55 | H | 6 | 6 | 1 | 亮字暗底 | 位置看起來正確；英文行與兩個箭頭沒有被框（「華」旁邊略過了箭頭，所以標 low_confidence） |

- 合計：產生 11 張、71 個框（全部 draft、`auto_draft`），其中 low_confidence 27 個；跳過 6 張（含 `*` 5 張、已有手動 verified 框 1 張）。
- 11 張的自動框數都等於 N（沒有缺字）；**字數相同不代表每個框都對**（例如 sign_05、sign_40）。
- 跳過的 5 張含 `*` 的圖（sign_10、16、14、32、03）沒有任何框；**依 D29 已移出 Pilot**（停止點 E2），框選工具不再開啟這些圖。
- `character_boxes.csv`：sign_01 的 2 列原本的欄位一個字都不變，只補上新欄位（`manual`／NA，C23）；BOM 與 CRLF 不變。
- 修正量統計冒煙測試（輸出到暫存資料夾，不進 `results/`）：verified 框 2 個（都是 manual）、draft 自動框 71 個、有自動座標的 verified 框 0 個 → 差異統計全部 NA（預期結果，等使用者檢查）。
- `results/` 只有 `run_info.txt` 附加了這次執行的紀錄（D7：run_info 進 Git）；沒有重新產生其他結果。
- 上面的 commit「本次 commit」= `b370939`。

### 停止點 E2（2026-11-29，使用者確認停止點 E 後的修改：D27～D30）

**Commit**：本次 commit。**Push**：由使用者執行。

| 項目 | 結果 |
|---|---|
| D27 Coverage 分母 | `character_stats.py`：分母 = GT 中文字 + 數字 + `?`，新增 `gt_question_count`；每張圖片報告與資料集摘要印出 `?` 的假設 |
| D28 標註者 | `character_annotation.py`：儲存時 `auto_edited` 或 verified 的自動框，標註者若還是 `auto` 改成使用者代號（調整、設 verified 時本來就會改）；沒動過的 draft 自動框維持 `auto` |
| D29 Pilot 12 張 | `pilot_images.csv` 新增 `in_pilot`（5 張 no、12 張 yes），5 張的 `notes` 填「GT 含 *，無法自動產生，已移出 Pilot」；其他欄位一個字都不變，BOM 與 CRLF 不變；寫入前備份 `backup/pilot_images_20261129_125756_590452.csv`。`load_pilot_image_ids()` 跳過 `in_pilot = no` |
| D30 校準說明 | METRICS.md 第 13 節、本檔 C30 與停止點 E 表格已註明 |
| `character_boxes.csv` | 不變（5 張移出的圖本來就沒有框） |
| 測試 | 150 個單元測試全部通過（新增 2 個：標註者規則、`in_pilot = no` 不列入；既有測試加上：GT 的 `?` 計入分母、報告印出假設、Tk 視窗中的標註者檢查） |
| 真實檔案冒煙測試（輸出到暫存資料夾，不進 `results/`） | 字元統計：12 張 Pilot（全部 `in_pilot = yes`）；每張的 Coverage 分母都等於自動草稿的 N（例：sign_29 = 12、sign_15 = 11、sign_05 = 2） |

### Phase 3 前的資料檢查（2026-11-29，使用者完成人工標註與字元框檢查後）

第一次檢查時發現 1 個不一致，依使用者指示先回報、沒有 commit。使用者確認 D31～D33、授權修正 sign_64（D34）、關閉框選工具後，才繼續。

`git diff`（相對 `32399cc`）：只有 `data/annotations/character_boxes.csv` 與 `results/run_info.txt` 改變；`image_review.csv`、`sign_roi.csv`、`image_manifest.csv`、`pilot_images.csv` 沒有改變。

| 檢查 | 結果 |
|---|---|
| `character_boxes.csv` 欄位 | 欄位與順序不變；BOM、CRLF 不變；73 列（commit 時也是 73 列） |
| `auto_x_min`～`auto_y_max` | 69 個留下的自動框全部和 commit 時相同（用自動座標逐列對應）；`sha256`、`confidence_flag`、`auto_reason` 也沒有改變 |
| 改變的內容 | 只有框座標（與隨之改變的寬、高、面積）、`char_text`、`box_status`、`annotation_method`、`annotator`、`notes`；sign_05 的 2 個自動框刪除、重新手動框 2 個 |
| 框的來源 | 12 張 Pilot 共 73 框，全部 verified、`annotator = y`：`auto_draft`（自動、沒有修改）21、`auto_edited` 48、`manual` 4（sign_01 2、sign_05 2）。`auto_edited` 中有 2 個座標與字都沒變（sign_56「路」、sign_64「區」，C24：拖回原位也算 auto_edited） |
| Pilot 還有 draft 框 | 沒有 |
| verified 框的 annotator 是 auto | 沒有 |
| CLEAR 圖片有 `?` 框 | 沒有（`?` 框只在 PARTIAL：sign_29 2 個、sign_15 1 個、sign_05 1 個） |
| 非 Pilot 圖片有框 | 沒有 |
| SHA256 | 67 張的 `image_review`、`sign_roi`、`image_manifest`、字元框 SHA256 都和目前圖片相同 |
| 人工 CSV 填寫情況 | 67 張全部 verified：CLEAR 45、PARTIAL 19、UNREADABLE 3；`roi_type` SINGLE 57、COMPOSITE 10；`text_direction` H 29、V 31、MIXED 7；64 個 group |
| `pilot_images.csv` | 沒有改變；`annotation_minutes` 全部空白（D33：維持空白） |
| **不一致** | **sign_64（CLEAR）：字元框第 1 個字由「公」改為「工」，備註「經確認是工沒錯 可能之前打錯了」；但 `image_review.csv` 的 Ground Truth 仍是「公區速限」。** 放大圖片確認第 1 個字是「工」。這會影響 sign_64 的 CER（OCR 輸出「工速限」：GT「公區速限」→ 2/4 = 50%；GT「工區速限」→ 1/4 = 25%）。`final_ground_truth_text` 是人工欄位，等使用者決定 |
| 框選工具 | 第一次檢查時框選工具仍在執行（2026-11-29 13:03 開啟）。使用者關閉後：`results/run_info.txt` 附加了兩段 `character_tool` 紀錄（`RUN_20261129_022628`：舊版程式、17 張、儲存 3 次；`RUN_20261129_130323`：D29 之後的程式、12 張、儲存 20 次）；`character_boxes.csv` 和第一次檢查時逐位元組相同（SHA256 `dab46613…`） |
| 處理結果 | sign_64 的 Ground Truth 改為「工區速限」（D34）；重新檢查後 12 張 Pilot 的框字（中文字＋數字＋`?`）全部和 Ground Truth 一致 |

### 正式結果（2026-11-29，roi_analysis → evaluation → report）

**Commit**：`8c2c5a9`（人工資料：Pilot 字元框、sign_64 授權修正、兩段框選工具的 run_info 紀錄）→ `73a2e4a`（D31 防呆、測試、本檔 D31～D34）→ `e31d80e`（正式結果）。**Push**：由使用者執行。
**Run ID**：roi_analysis `RUN_20261129_132942`、evaluation `RUN_20261129_132944`、report `RUN_20261129_132945`；程式 Commit `73a2e4a`，執行時程式碼沒有未提交修改。終端機輸出另存 `logs/formal_*_run.txt`（不進 Git）。

| 項目 | 結果 |
|---|---|
| roi_analysis | 67 / 67 成功；roi_type SINGLE 57、COMPOSITE 10；text_direction H 29、V 31、MIXED 7；標記 NA 0 張。Local Contrast 4 欄與 FFT 2 欄在 5 張短邊 < 32 px 的圖（sign_16、19、22、56、64）是 NA（D3），其他沒有 NA |
| evaluation | 67 張 verified：CLEAR 45 張全部 evaluated；PARTIAL 19 張（na_partial）、UNREADABLE 3 張（na_unreadable）依規則 NA；CLEAR 含 `?`／`*` 0 張；OCR 失敗 0 張 |
| 正式評估 | ΣN 583、ΣS 62、ΣD 101、ΣI 37；Micro CER 34.31%、Macro CER 31.64%（含 COMPOSITE）；Micro Hit Rate 72.04%；Exact Match 10 / 45（22.2%）。sign_64 在 GT 修正後 CER 25%（修正前會是 50%） |
| character_stats | 12 張 Pilot、73 個 verified 框（中文字 65、數字 4、`?` 4、其他 0）；Coverage 12 張全部 100%（沒有 > 100% 警告，D24）；有數字框的只有 sign_29、sign_40 |
| auto_box_review | verified 73 個：auto_draft 21（28.8%）、auto_edited 48（65.8%）、manual 4（5.5%）。有自動座標的 69 個：IoU 中位數 0.909（normal 0.947、low_confidence 0.702）、最小 0.318；高度差平均 −1.45 px、寬度差平均 −1.36 px（自動框略大）；座標完全沒改 23 個 |
| report | 67 份每張圖片報告、dataset_summary.md |

### Phase 3（2026-11-29，統計分析）

**Commit**：`3e79b9d`（程式、測試、USER_GUIDE 第 8 節）→ `02b814e`（結果）→ 本次 commit（本檔）。**Push**：由使用者執行。
**正式執行**：correlation `RUN_20261129_134717`、report `RUN_20261129_134724`；程式 Commit `3e79b9d`，執行時程式碼沒有未提交修改。
**重現性**：用同一個 Run ID 重跑 correlation，5 個 CSV 與 16 張圖表逐位元組相同；用 pandas 獨立重算 5 組 Spearman，和 `correlation_results.csv` 相同。
**測試**：175 個（新增 19 個：BH（含和 scipy 比對）、N／變異 NA 規則、Pilot 只描述、樣本選擇、group 條件、旋轉分類、Micro／Macro、直書未旋轉清單、階段入口與報告）；Tk 視窗測試偶爾 skip（第 4 節）。

| 項目 | 結果（只描述；相關不代表因果） |
|---|---|
| 樣本 | 分析 A：SINGLE 57 張（CLEAR 40、PARTIAL 15、UNREADABLE 2；55 個 group）；含 COMPOSITE 67 張（64 個 group）。分析 B：SINGLE 40 張（40 個 group）；含 COMPOSITE 45 張 |
| 主要家族（SINGLE，Spearman vs CER） | ROI Sharpness ρ −0.177（P 0.274、Q 0.410）；ROI Local Contrast Mean ρ −0.287（N 38，P 0.080、Q 0.241）；ROI Noise Estimate ρ −0.091（Q 0.578）。Pilot 字元尺寸（N 9，描述性，不可推論）：Median Height ρ 0.366、Min Height 0.298、Median Area 0.366 |
| 輔助家族（SINGLE） | Q 最小 0.079（Exact Match vs ROI Sharpness r 0.310、vs Local Contrast r 0.317）；Hit Rate vs Local Contrast ρ 0.325（Q 0.140） |
| 探索家族（SINGLE） | 絕對值最大的是 Brightness ρ −0.361（P 0.022、Q 0.245）；Detection Region Short Side ρ 0.020（N 37） |
| 包含 COMPOSITE | 係數方向和 SINGLE 相同；COMPOSITE 5 張 CER 中位數 53.57%（SINGLE 20.71%），含排序差異造成的偏高（D32） |
| group 分析 | 不計算：分析樣本中每個 group 只有 1 張（資料集的 3 個多張 group 中，只有 sign_09 在主要樣本） |
| 混淆說明（SINGLE） | ROI Height vs ROI Sharpness ρ −0.444（N 40，P 0.004）；字元高度 vs ROI Sharpness ρ −0.533（N 9，描述性） |
| 文字方向（D20，SINGLE） | H 11 張 CER 中位數 11.11%、V 27 張 25.00%、MIXED 2 張 26.25%；Micro CER H 32.34%、V 31.05% |
| 旋轉（D23，SINGLE） | 有旋轉區域 27 張（V 24、H 1、MIXED 2）CER 中位數 21.43%；沒有旋轉區域 10 張（H 9、V 1）8.89%；沒有偵測區域 3 張 100%。橫書但有旋轉區域：sign_59（79.07%）；直書但沒有旋轉區域：sign_35（80.00%） |
| 直書 1～2 字未旋轉 | 16 個區域、7 張圖（sign_10、35、40、51、54、62、63） |
| NA | 74 列相關結果中係數 NA 0 列；P／Q 為 NA 的是 Pilot 字元尺寸（D15）與混淆說明的 BH Q（不屬於家族）；分析 A 中 UNREADABLE 的字元高度 n = 0（Pilot 沒有 UNREADABLE） |
| 圖表 | 16 張（分析 A 6、分析 B 主要家族 6、混淆說明 2、CER 依方向與旋轉 2） |
| 報告 | `readability_analysis.md`、`correlation_analysis.md`；`dataset_summary.md` 新增自動框修正量摘要、D31、D32、Phase 3 報告連結；COMPOSITE 的每張圖片報告加註 D32 |

### Phase 3 補充（2026-11-29，使用者確認 Phase 3 與 P1～P12 之後的要求）

**Commit**：`5b5a962`（程式、測試、USER_GUIDE）→ `6ce4018`（結果）→ 本次 commit（本檔）。**Push**：由使用者執行。
**正式執行**：correlation `RUN_20261129_140350`、report `RUN_20261129_140357`；程式 Commit `5b5a962`，執行時程式碼沒有未提交修改。
既有的 CSV 數值和 `02b814e` 完全相同（只有 run_id 不同；`analysis_dataset.csv` 多了 `image_width`、`image_height`、`image_short_side`、`detection_failure` 欄）；每張圖片報告沒有改變。
**測試**：177 個（新增 2 個：偵測失敗的分類與排除後 CER、檢定力數值）；端對端測試補上新輸出檔的暫存路徑（避免寫進 `results/`）。Tk 視窗測試仍偶爾 skip。

| 項目 | 結果 |
|---|---|
| sign_45 | `roi_type = SINGLE`、`text_direction = V`（已回報；`human_notes` 由使用者看圖確認） |
| 圖表檢查（16 張逐張） | 所有圖的 N、group 數、ρ、Q（或 Raw P）、各組 n 與中位數都和 CSV 一致；中文顯示正常；座標軸標籤正確。**有問題的圖**：(1) n < 5 也畫盒子：`analysis_a_roi_sharpness`、`_roi_noise_estimate`、`_roi_snr_db`、`_roi_height`（UNREADABLE n = 2）、`_char_all_boxes_height_median`（PARTIAL n = 3）、`cer_by_text_direction`（MIXED n = 2）、`cer_by_rotation`（沒有偵測區域 n = 3）；(2) n = 0 沒有說明：`analysis_a_char_all_boxes_height_median`（UNREADABLE）；(3) 圖例記號在資料區內像多一個點：8 張散佈圖；(4) 名稱對應不清：`analysis_b_char_height_median／_min／_area_median_vs_cer`、`confounding_char_height_median_vs_roi_sharpness`。全部已修正（P13、P14）並重新逐張檢查 |
| 偵測失敗（CLEAR，SINGLE） | 40 張中 3 張偵測失敗（7.5%：sign_28、sign_57、sign_58），37 張其他；錯誤字元 23／104（偵測失敗佔 18.1%）。排除偵測失敗：Micro CER 31.4% → 27.3%、Macro CER 30.4% → 24.8% |
| 偵測失敗（含 COMPOSITE） | 45 張中 3 張（6.7%）；錯誤字元 23／177（11.5%）；Micro 34.3% → 31.6%、Macro 31.6% → 26.8% |
| 偵測失敗率 vs 短邊 | SINGLE：短邊 < 64 px 1／9（11.1%，sign_57）、≥ 64 px 2／31（6.5%）；含 COMPOSITE：1／9、2／36（5.6%）。參考（不限可讀性 67 張）：< 64 px 19 張中 5 張、≥ 64 px 48 張中 5 張。張數太少，只描述 |
| 檢定力參考 | N = 40、雙尾 α = 0.05：ρ = 0.2 → 0.23、0.3 → 0.45、0.4 → 0.70、0.5 → 0.88；達到 0.8 需要 N ≈ 198、89、51、33 |
| 結論段落（correlation_analysis.md 第 1 節） | 寫明：未達顯著 = 本樣本未能偵測到，不代表沒有關係；N = 40 偵測 ρ = 0.3 檢定力約 0.45，不足；文字方向是目前最明顯的差異，但與旋轉高度重疊（有旋轉 27 張中 V 24；沒有旋轉 10 張中 H 9），無法分開。另外註明：方向差異只出現在中位數（H 11.1%、V 25.0%）與 Macro，Micro CER 幾乎相同（H 32.3%、V 31.1%），因為 H 組 54 個錯誤字元中 63% 來自 sign_59 一張圖 |
| 報告章節 | correlation_analysis.md 新增第 1 節（結論）與第 11 節（偵測失敗），其他章節順延（Pilot → 第 12 節、自動框修正量 → 第 13 節）；dataset_summary.md 的連結已同步 |

### Phase 3 收尾（2026-11-29）

**Commit**：`4ecb781`（sign_45 備註，D35）→ `996e49f`（結論補充小圖）→ `809f970`（重新產生報告）→ 本次 commit（本檔）。**Push**：由使用者執行。
**正式執行**：report `RUN_20261129_141703`；程式 Commit `996e49f`，執行時程式碼沒有未提交修改。統計值沒有改變（correlation 不需要重跑）。
**測試**：177 個全部通過（端對端測試新增小圖段落的檢查）。

| 項目 | 結果 |
|---|---|
| sign_45 | `human_notes` 刪除（D35）；每張圖片報告只少了這段備註 |
| 結論補充（correlation_analysis.md 第 1 節第 3 點的子項目） | Phase 1 觀察到「沒有輸出文字的 10 張中 5 張是短邊 < 64 px」（全部 67 張）；只看 CLEAR 時差異不明顯（11.1% vs 6.5%，各只有 1、2 張失敗）。短邊 < 64 px 的 5 張失敗中 4 張是 PARTIAL 或 UNREADABLE（≥ 64 px 的 5 張中 3 張），要和分析 A 一起解讀；**不可推論 OCR 特別不擅長小圖**。數字全部從 CSV 計算 |

**Phase 3 到此結束。** Phase 4（README、文件、重現性檢查、遠端確認）由使用者在新對話開始。

### Phase 4（2026-11-29，文件與驗收）

**Commit**：`bde122c`（README、docs、data/templates、main.py docstring）→ 本次 commit（本檔、INSTALLATION.md 第 8 節的實際結果）。**Push**：由使用者執行。
程式邏輯沒有修改（只改了 `main.py` 的 docstring），所以已提交的 `results/` 不需要重新產生。

| 項目 | 結果 |
|---|---|
| README.md | 新增：專案簡介、研究問題、主要結果摘要（用詞依 correlation_analysis.md 第 1 節）、規格 6.6 模型選擇說明（原文）、架構、安裝、執行方式、輸出檔、哪些檔案進 Git、Ground Truth 與框選流程、本檔中改變原規格的決定摘要（原第 11 節，Phase 4 補充後為第 12 節）、限制 |
| docs/ 四份文件 | 每份開頭新增「名詞解釋」表（英文專有名詞的中文解釋）；INSTALLATION.md 新增取得程式碼、第一次執行、重現性檢查、常見問題；USER_GUIDE.md 新增 Vision API 操作（第 9 節）、查數字來源（第 10 節）、`group_id` 的重跑規則；OCR_GUIDE.md 新增怎麼檢查 OCR 結果（第 8 節）；METRICS.md 新增怎麼查看與重算指標（第 15 節） |
| `data/templates/` | 5 個人工 CSV 的空白範例（只有欄位名稱列，從目前的檔案逐位元組複製第一列，含 BOM 與 CRLF） |
| 測試（使用者的 `.venv`，只執行、沒有安裝或修改任何套件） | 176 passed、1 skipped（Tk 視窗測試時好時壞，第 4 節）；沒有 failed |
| 測試（全新環境） | 177 passed，0 skipped（之後只跑框選工具測試 3 次：2 次全部通過、1 次 skip） |
| 使用者的 `.venv` | 檢查：本次工作期間（2026-11-29 13:20 之後）`.venv` 內沒有任何檔案被修改 |
| 遠端確認 | **未執行**（Push 由使用者執行）；最終回報列出使用者 Push 後要在 GitHub 確認的項目 |

#### 重現性檢查

**方式**（依 INSTALLATION.md，在 repo 外的暫存資料夾；**沒有使用或修改使用者的 `.venv`、`%USERPROFILE%\.paddlex`、pip 快取**）：

1. 資料夾：`C:\Users\User\AppData\Local\Temp\claude\6830538871f11d04\0a1b30d8-74cf-4b66-82d4-daf466cc8d0a\scratchpad\repro\`（Claude 工作階段的暫存資料夾，可以整個刪除）。
2. `git clone C:\roadocr\Image_Quality_with_OCR`（從本機 repo clone；遠端尚未 Push Phase 4，所以不從 GitHub clone），之後 `git pull` 到 `bde122c`。
3. 本機沒有 `py` 指令 → 用 INSTALLATION.md 第 3 節的完整路徑建立新的 venv（Python 3.12.4）；`pip install --upgrade pip`（→ pip 26.3）；`pip install -r requirements.txt`。
4. `PADDLE_PDX_CACHE_HOME`、`PIP_CACHE_DIR` 指到暫存資料夾：模型與套件都重新下載。
5. `paddle.utils.run_check()`、`pytest -q`；刪除 `results/`；`python src\main.py --stage all`（Run ID `RUN_20261129_143435`，程式 Commit `bde122c`，沒有未提交修改）。
6. 用暫存資料夾中的比對腳本（不在 repo 內）把重跑的 `results/` 和 Git 中已提交的版本逐檔比較：CSV 逐格比較（先比文字，不同時再比數值，容許相對誤差 1e-6；`regions_json` 解析後逐值比較），
   報告把 Run ID 與 OCR 時間遮蔽後逐行比較，圖表比位元組（不同時再比像素）。**只忽略** `run_id`、`computed_in_run_id`、`ocr_time_seconds`、`average_ocr_time_seconds`、`results/run_info.txt`。

**結果**：

| 項目 | 結果 |
|---|---|
| 安裝 | 成功；`pip freeze` 87 個套件和 `requirements-lock.txt` **完全相同**；只有 `opencv-contrib-python` 一個 OpenCV |
| `run_check` | `PaddlePaddle is installed successfully!` |
| 測試 | 177 passed |
| 模型 | 重新下載的 PP-OCRv5 mobile det／rec 模型檔（`inference.pdiparams`、`inference.json`、`inference.yml`、`config.json`）和使用者電腦上原本的檔案 SHA256 相同（只有 HuggingFace 下載紀錄的 metadata 不同）；run_info 確認實際載入 PP-OCRv5_mobile_det／rec |
| 執行 | 全部階段成功：影像指標 67／67、OCR 67／67（沒有輸出文字 10，失敗 0，使用快取 0）、roi_analysis 67／67、評估 45 張、字元框 73 個、相關結果 74 列、圖表 16 張、每張圖片報告 67 份 |
| CSV（18 個） | **19,625 個儲存格完全相同**（不需要用到浮點誤差容許；最大差異 0）；不同的只有被忽略的 1,062 格（Run ID 與 OCR 時間） |
| 報告（70 份） | 遮蔽 Run ID 與 OCR 時間後**完全相同** |
| 圖表（16 張） | **逐位元組相同** |
| `metrics_dictionary.csv`、`error_log.csv` | 逐位元組相同（`error_log.csv` 只有欄位名稱：沒有錯誤） |
| `run_info.txt` | 資料集雜湊與 5 個人工 CSV 的 SHA256 和已提交的最後一次紀錄相同 |
| 人工資料 | `data/` 沒有任何改變（`git status`）；`ground_truth` 階段顯示「image_review.csv 沒有變更，不寫入」 |
| OCR 時間 | 平均 0.374 秒（已提交結果 0.238 秒）；只有時間不同（第 4 節） |
| 其他 | `results/charts/.gitkeep` 被刪除後不會重新產生（第 4 節） |

**結論**：在全新的虛擬環境依 INSTALLATION.md 安裝、刪除 `results/` 後重跑，除了 Run ID 與 OCR 時間以外，所有結果和已提交的版本完全相同（OCR 結果沒有出現任何浮點差異）。
限制：只在同一台電腦（Windows 11、同一顆 CPU）上檢查；其他電腦或 CPU 的 OCR 結果是否也逐位元組相同，沒有驗證。

#### 開發者在 Phase 4 自行做的決定（等待使用者確認）

| # | 決定 | 理由 |
|---|---|---|
| F1 | 四份文件的英文專有名詞，用每份文件開頭的「名詞解釋」表處理（在本文第一次出現之前），本文中重要的地方另外加中文 | 逐句修改容易漏掉，也會改動已確認的內容；表格放在最前面，符合「第一次出現時加中文解釋」 |
| F2 | 新增 `data/templates/` 的 5 個空白範例 CSV（只有欄位名稱） | 規格第 3 節的結構有 `templates/`（各 CSV 的空白範例），之前一直是空的；不影響任何程式 |
| F3 | README 第 3.2 節第 3 點補上「沒有輸出文字的比例依可讀性分開：CLEAR 3／45、PARTIAL 4／19、UNREADABLE 3／3」 | 使用者要求 README 說明「OCR 沒有輸出主要和人類可讀性有關」；correlation_analysis.md 只寫了小圖的 4／5 與 3／5，這組數字是從 `ocr_results.csv` 與 `image_review.csv` 直接計算（7／10），用來支持這句話；仍標示「只描述」 |
| F4 | 重現性檢查從本機 repo clone，不從 GitHub clone | Phase 4 的文件還沒 Push；遠端內容由使用者 Push 後依最終回報的清單確認 |
| F5 | 重現性檢查用 `requirements.txt`（INSTALLATION.md 的主要方式）安裝，再用 `pip freeze` 和 `requirements-lock.txt` 比對 | 同時確認主要安裝方式可用、而且結果和鎖定的環境相同 |
| F6 | `main.py` 的 docstring：修改字元框、`sign_roi.csv` 後的重跑階段補上 `correlation` | 和 USER_GUIDE 第 1 節一致（Phase 3 新增 correlation 後沒有同步）；只改說明文字 |

#### Phase 4 補充（2026-11-29，使用者要求：README「新增資料的流程」、docs/CODE_TOUR.md）

**Commit**：本次 commit。**Push**：由使用者執行。程式沒有修改。

| 項目 | 內容 |
|---|---|
| README 第 11 節「新增資料的流程」（原第 11～13 節順延為 12～14） | 11.1 資料前提（已裁切的路牌、ROI = 整張圖）與不符合時的調整；11.2 放置方式（建議子資料夾區分批次、不可移動舊圖）；11.3 命令；11.4 人工欄位；11.5 不可任意升級套件與 OCR 參數；11.6 超過 LFS 門檻的處理（只追蹤新批次資料夾、先提交 `.gitattributes`、不可 `git lfs migrate`） |
| README 第 13 節（限制）的 group 說明 | 改成「使用者已在 manifest 的 notes 確認為不同實體路牌」（第 4 節） |
| `docs/CODE_TOUR.md`（新增） | 資料流程圖、`src/` 18 個檔案的行數／用途／必讀・選讀・可略過、10 步閱讀順序（每步 1～3 個函式與行號）、35 項核心計算的檔案與函式、防呆／紀錄／備份程式碼清單；所有函式名稱、模組、行號、設定常數都用程式自動對照過原始碼 |
| 子資料夾流程測試（暫存資料夾的 clone，**不是**使用者的 repo） | 把 sign_30.png 複製成 `data/raw_images/batch_test/new_sign_30.png` 後執行 `--stage all`（`RUN_20261129_175059`）：manifest、sign_roi、image_review 各新增 1 列（pending）；影像指標 68／68、OCR 68／68（舊 67 張用快取）；評估仍是 45 張（新圖片未 verified 不進入分析）；報告寫在 `per_image/batch_test/`。舊列的唯一變化是上面第 4 節的 manifest 行尾空欄位 |

| # | 決定 | 理由 |
|---|---|---|
| F7 | README 11.6 建議用 `git lfs track "data/raw_images/<批次>/**"`（只追蹤新批次資料夾），不用 `*.png` | `*.png` 也會讓之後提交的 `results/charts/*.png` 進 LFS；已提交的 67 張不可 migrate（規格 2.3） |
| F8 | README 11.1 對「不符合資料前提」只列出需要調整的地方與要先做的決定，不提出具體的評估規則 | 例如整張行車畫面時 OCR 會讀到非目標文字，怎麼評估是研究設計的決定，應由使用者確認後記錄在本檔 |

#### Phase 4 補充 2（2026-11-29，使用者確認：更新報告的 group 說明、授權清除 manifest 空欄位）

**Commit**：`3aa046d`（manifest 格式修正，D36，獨立 commit）→ `1966433`（`analysis_report.py`）→ `344b9de`（重新產生的報告）→ 本次 commit（本檔、README 第 11.4 節的注意事項）。**Push**：由使用者執行。

| 項目 | 結果 |
|---|---|
| `analysis_report.py` | 兩份報告「限制」段落的 group 說明改成共用常數 `GROUP_LIMITATION_TEXT`：「文字相同的 sign_24 與 sign_29，以及 sign_35、sign_58、sign_65，使用者已確認為不同實體路牌（`image_manifest.csv` 的 notes），所以 group_id 各自獨立」 |
| 測試 | 176 passed、1 skipped（Tk 視窗測試，第 4 節）；沒有測試檢查舊的文字 |
| 重新產生報告 | `python src/main.py --stage report`，Run ID `RUN_20261129_180257`，程式 Commit `1966433`，沒有未提交修改；終端機輸出另存 `logs/phase4_report_run.txt`（不進 Git） |
| 改變的檔案 | 只有 4 個：`correlation_analysis.md`（第 14 節 group 句子、報告 Run ID）、`readability_analysis.md`（第 6 節 group 句子、報告 Run ID）、`dataset_summary.md`（報告 Run ID）、`run_info.txt`（附加本次紀錄，含 manifest 的新 SHA256）。67 份每張圖片報告沒有改變；沒有重新計算任何統計值 |
| README 第 11.4 節 | 原本「目前有 5 列會被移除」的注意事項改成一般說明（Excel 留下行尾空欄位時，新增圖片會移除它），並註明已依 D36 清除 |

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
