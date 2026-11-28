# 使用說明（USER_GUIDE.md，Phase 1 初版）

Phase 2 會補上字元框選工具、DPI 測試與框選時間紀錄。

---

## 1. 執行流程

在專案根目錄執行（請先依 `docs/INSTALLATION.md` 安裝）：

```powershell
.venv\Scripts\python.exe src\main.py --stage all
```

`all` 依序執行：`image_analysis` → `ocr` → `ground_truth` → `roi_analysis`（Phase 2）→ `evaluation` → `correlation`（Phase 3）→ `report`。
每個階段也可以單獨執行，例如：

| 你改了什麼 | 需要重跑的階段 |
|---|---|
| `image_review.csv`（Ground Truth、可讀性、審核狀態） | `evaluation`、`report`（Phase 3 之後加 `correlation`） |
| 新增或替換圖片 | `all` |
| 統計設定 | `correlation`、`report` |

每次執行都會產生一個 Run ID（例如 `RUN_20261128_221500`），並在 `results/run_info.txt` 附加一段紀錄。

---

## 2. 用 Excel 編輯 CSV 的注意事項

1. 編輯前**先關閉程式**；程式執行時**先關閉 Excel 中的檔案**（否則會出現「請先關閉 Excel 中的檔案」）。
2. 存檔時選「另存新檔」→ 檔案類型 **「CSV UTF-8（逗號分隔）(*.csv)」**。
   如果存成一般的「CSV（逗號分隔）」，中文會變成 ANSI／Big5 編碼，程式會停止並提示你重新儲存（程式不會猜編碼）。
3. 程式每次寫入人工資料 CSV 前，會先複製一份到 `data/annotations/backup/`（檔名加時間戳）。

---

## 3. image_review.csv（Ground Truth 審核）

位置：`data/annotations/image_review.csv`。執行 `--stage ground_truth`（或 `all`）時自動建立／更新。

### 欄位分工

| 欄位 | 誰可以改 | 說明 |
|---|---|---|
| `image_id`、`sha256` | 程式 | 圖片路徑（相對於 `data/raw_images/`，用 `/` 分隔）與 SHA256 |
| `previous_sha256` | 程式 | 圖片內容改變時，記錄舊的 SHA256；沒有改變過時為 NA |
| `file_status` | 程式 | `present`、`missing`、`hash_changed`（見下方） |
| `ai_*` | 程式 | Vision AI 草稿（目前 Vision API 為 off，所以是空白） |
| `final_ground_truth_text` | **只有你** | 正確答案 |
| `readability_status` | **只有你** | `CLEAR`、`PARTIAL`、`UNREADABLE`、`NO_TEXT`、`NOT_A_SIGN` |
| `review_status` | **只有你**（一個例外） | `pending`（初始）、`verified`、`needs_recheck` |
| `human_notes` | **只有你** | 備註；程式不會寫入任何東西 |

**程式唯一會修改 `review_status` 的情況**：圖片的 SHA256 改變時，程式會把 `sha256` 更新為新值、舊值存到 `previous_sha256`、
`review_status` 改為 `needs_recheck`、`file_status` 改為 `hash_changed`，你原本的答案全部保留。
你重新確認後把 `review_status` 改回 `verified`，下一次執行時 `file_status` 會變回 `present`。

其他規則：
- 新圖片：新增一列，`review_status = pending`，`final_ground_truth_text` 留空（不會預先複製 AI 草稿）。
- 圖片從資料夾消失：保留該列，`file_status = missing`，不會刪除。
- `verified` 永遠不會被程式改回 `pending`。
- 你自己新增的欄位會被保留。

### 可讀性分類

| 分類 | 定義 |
|---|---|
| `CLEAR` | 目標路牌上的所有目標文字都能確定辨識 |
| `PARTIAL` | 至少一個字能確定，但有字無法確定 |
| `UNREADABLE` | 有目標路牌，但沒有任何字能可靠辨識 |
| `NO_TEXT` | 有路牌，但上面沒有文字（例如純圖形標誌） |
| `NOT_A_SIGN` | 畫面中沒有目標路牌 |

### Ground Truth 輸入規則
- 依 **「由上到下；同一行由左到右」** 的順序輸入，和 OCR 文字的排序方式一致。
- 保留繁體中文、英文、數字、標點；不需要輸入空格或換行（評估時會全部移除）。
- 正式評估**只使用 `review_status = verified`** 的資料。
- `PARTIAL`：CER、Hit Rate、Exact Match、Unordered Hit Rate 全部為 NA，只統計數量。

---

## 4. image_manifest.csv（圖片分組）

位置：`data/annotations/image_manifest.csv`。程式只會**新增**新圖片的列，既有的列一個字都不會改。

| 欄位 | 預設值 | 說明 |
|---|---|---|
| `group_id` | 等於 `image_id`（每張自成一組） | **同一個路牌的不同影格，請手動改成相同的 group_id**（例如都改成 `SIGN_012`） |
| `source_video` | NA | 來源影片（知道的話可以填） |
| `capture_session` | NA | 拍攝批次（知道的話可以填） |
| `notes` | 空白 | 備註 |

group_id 用於 Phase 3 統計：同一組的多張圖片不是獨立樣本，報告會列出樣本涵蓋多少個不同的 group。
