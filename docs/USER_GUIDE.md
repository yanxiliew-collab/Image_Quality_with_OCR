# 使用說明（USER_GUIDE.md）

Phase 1 初版；Phase 2 新增第 5 節（sign_roi.csv）、第 6 節（逐字框選工具、DPI 測試、框選時間）、
第 7 節（字元框自動草稿的檢查流程，PROGRESS.md D25、D26）；Phase 3 新增第 8 節；
Phase 4 新增第 0 節（名詞解釋）、第 9 節（Vision API）、第 10 節（怎麼查一個數字的來源）。

---

## 0. 名詞解釋

| 名詞 | 中文解釋 |
|---|---|
| OCR（Optical Character Recognition） | 光學文字辨識：讓程式從圖片中讀出文字。本專案使用 PP-OCRv5 Mobile 模型 |
| Ground Truth | 人工確認的正確答案（每張圖片上的實際文字） |
| CSV | 用逗號分隔欄位的純文字表格，可以用 Excel 開啟 |
| UTF-8、ANSI／Big5 | 文字編碼方式。本專案的 CSV 一律用 UTF-8；Excel 的一般「CSV」會存成 ANSI／Big5，中文會出問題 |
| SHA256 | 檔案內容的「指紋」：內容改 1 個位元組，SHA256 就完全不同。用來確認圖片沒有被改過 |
| EXIF | 相片附帶的拍攝資訊（包含拍攝方向）；程式讀圖時先依它把圖轉正 |
| Git、Commit | 版本管理工具、一次存檔紀錄（每個 Commit 有一個 ID） |
| Run ID | 每次執行程式的編號（例如 `RUN_20261128_221500`），所有結果都記錄是哪一次執行產生的 |
| ROI（Region of Interest） | 分析區域。本專案的 ROI 一律等於整張裁切圖（PROGRESS.md D9） |
| SINGLE、COMPOSITE | 圖中只有一個路牌／有多個分開的路牌（第 5 節） |
| Pilot | 試做樣本：只有這 12 張圖片做逐字框選（PROGRESS.md D15、D29） |
| draft、verified | 草稿（還沒確認）／已確認。正式統計只用 verified 的資料 |
| normal、low_confidence | 自動字元框的標記：程式沒發現問題／程式自己也不確定（第 7.5 節） |
| Coverage | 字元框涵蓋率 = 框數 ÷ 正確答案中應該框的字數 × 100%（第 6.4 節） |
| Unordered Hit Rate | 不考慮順序的字元命中率（只當輔助；100% 也不代表順序正確） |
| Median、Q1、Q3 | 中位數、第一四分位數（25%）、第三四分位數（75%） |
| prompt | 送給 AI 的指示文字 |
| API Key | 使用雲端服務的密碼，**不可放進 Git 或任何程式、文件** |
| NA（Not Available） | 無法計算或不適用。程式不會用 0 代替 |
| CER（Character Error Rate） | 字元錯誤率 = (替換 + 漏字 + 多字) / 正確答案字數 × 100%，可以超過 100% |
| Hit Rate、Exact Match | 字元命中率（正確答案中被正確讀出的字的比例）／整段文字完全正確（1 或 0） |
| Micro、Macro | 兩種彙整方式：Micro = 全部錯誤字數 ÷ 全部字數（字多的圖影響大）；Macro = 每張圖 CER 的平均（每張圖一樣重） |
| Spearman、Pearson、Point-Biserial | 三種相關係數：Spearman 看「排名」是否一起變化（主要方法）、Pearson 看直線關係、Point-Biserial 用在 0／1 的結果（Exact Match） |
| P 值（Raw P）、Q 值、BH 校正 | P 值：如果其實沒有關係，看到這麼強相關的機率（Raw P = 未校正的 P 值）；做很多組比較時用 BH（Benjamini–Hochberg）校正，校正後的值叫 Q 值 |
| IoU（Intersection over Union） | 兩個框的「交集面積 ÷ 聯集面積」，1 = 完全重疊 |
| DPI | 螢幕縮放比例相關設定（Windows 的 100%、125%、150%） |
| Tkinter（Tk） | Python 內建的視窗工具，框選工具用它製作 |
| Vision API | OpenAI 的影像辨識雲端服務（本專案預設關閉） |

---

## 1. 執行流程

在專案根目錄執行（請先依 `docs/INSTALLATION.md` 安裝）：

```powershell
.venv\Scripts\python.exe src\main.py --stage all
```

`all` 依序執行：`image_analysis` → `ocr` → `ground_truth` → `roi_analysis` → `evaluation` → `correlation`（Phase 3）→ `report`。
`evaluation` 同時計算 OCR 評估、字元尺寸統計、Coverage 與自動框的人工修正量（第 7.6 節）。
`all` **不包含** `character_tool`（框選工具）與 `auto_boxes`（字元框自動草稿，會寫入 `character_boxes.csv`，見第 7 節）。
每個階段也可以單獨執行，例如：

| 你改了什麼 | 需要重跑的階段 |
|---|---|
| `image_review.csv`（Ground Truth、可讀性、審核狀態） | `evaluation`、`correlation`、`report` |
| `sign_roi.csv`（roi_type、text_direction） | `roi_analysis`、`correlation`、`report` |
| `character_boxes.csv`（逐字框選） | `evaluation`、`correlation`、`report`（不需要重跑 OCR） |
| `image_manifest.csv` 的 `group_id` | `correlation`、`report` |
| `pilot_images.csv` 的 `annotation_minutes`、`notes` | 不需要重跑 |
| 新增或替換圖片 | `all` |
| 統計設定 | `correlation`、`report` |

每次執行都會產生一個 Run ID（例如 `RUN_20261128_221500`），並在 `results/run_info.txt` 附加一段紀錄。

---

## 2. 用 Excel 編輯 CSV 的注意事項

1. 編輯前**先關閉程式**；程式執行時**先關閉 Excel 中的檔案**（否則會出現「請先關閉 Excel 中的檔案」）。
2. 存檔時選「另存新檔」→ 檔案類型 **「CSV UTF-8（逗號分隔）(*.csv)」**。
   如果存成一般的「CSV（逗號分隔）」，中文會變成 ANSI／Big5 編碼，程式會停止並提示你重新儲存（程式不會猜編碼）。
3. 程式每次寫入人工資料 CSV 前，會先複製一份到 `data/annotations/backup/`（檔名加時間戳）。
4. `data/templates/` 有每個人工 CSV 的**空白範例**（只有第一列欄位名稱），用來對照欄位順序。
   正式的檔案已經在 `data/annotations/`：`image_manifest.csv`、`image_review.csv`、`sign_roi.csv` 由程式自動建立（第 3～5 節），
   `character_boxes.csv` 由框選工具或 `auto_boxes` 建立（第 6、7 節），`pilot_images.csv` 是依使用者確認的名單建立的（程式不會自動建立）。
   **不需要**把範例複製到 `data/annotations/`。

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
- `?`：**一個**認不出的字（字數已知）；`*`：**字數不明的段落**。程式不會把 `*` 當成一般字元納入任何統計（PROGRESS.md D31）。
  `CLEAR` 的 Ground Truth 不應該有 `?` 或 `*`；如果有，`evaluation` 會列為 `na_invalid_ground_truth`、不計算，並在終端機警告。
- `COMPOSITE`（多個路牌）的圖片：Ground Truth 依「**一塊路牌讀完再讀下一塊**」輸入。這和程式串接 OCR 文字的整張圖排序不同，
  所以 COMPOSITE 的 CER 可能偏高；分析 B 的主要分析只用 `SINGLE`（PROGRESS.md D32）。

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

**分組規則**（PROGRESS.md D13）：
- 只要兩張圖拍到**同一塊實體路牌**，就屬於同一組，即使其中一張還包含其他路牌。
- 分組可以**連鎖**：A、B 同組且 B、C 同組時，A、B、C 全部同一組（三張填同一個 group_id）。

---

## 5. sign_roi.csv（路牌類型與文字方向）

位置：`data/annotations/sign_roi.csv`。每次執行 `main.py`（任何階段）時，程式只會**新增**新圖片的列，既有的列一個字都不會改。

本專案**不框選路牌 ROI**：ROI 一律等於整張裁切圖（PROGRESS.md D9）。你需要填 `roi_type` 與 `text_direction`：

| 欄位 | 誰填 | 說明 |
|---|---|---|
| `image_id`、`sha256` | 程式 | 圖片 ID 與 SHA256 |
| `roi_type` | **你** | `SINGLE`：圖中只有一個路牌（可以有多行文字）<br>`COMPOSITE`：圖中有多個實際分開的路牌<br>空白：尚未填寫 |
| `text_direction` | **你** | `H`：文字全部是橫書<br>`V`：文字全部是直書<br>`MIXED`：橫書、直書都有<br>空白：尚未填寫（PROGRESS.md D19） |
| `notes` | **你** | 備註 |

- 請用**大寫** `SINGLE`、`COMPOSITE`、`H`、`V`、`MIXED`；填了其他值，程式執行時會提醒（不會自動修改）。
- `text_direction` 用於 Phase 3：CER 會依文字方向分開描述（PROGRESS.md D20）。
- 填好後執行 `--stage roi_analysis`，結果在 `results/csv/roi_metrics.csv`：空白、值不正確、或圖片 SHA256 和 sign_roi.csv 記錄不同時，
  該標記輸出為 NA，原因寫在 `label_na_reason`（程式不會修改 sign_roi.csv）。
- 可讀性為 `NOT_A_SIGN` 的圖片可以留空白（規格 9.2 的範圍是 CLEAR、PARTIAL、UNREADABLE、NO_TEXT）。
- ROI 指標的主要分析只用 `SINGLE`；`COMPOSITE` 另外列出數量並附上比較結果。
- 用 Excel 編輯後，請另存為「CSV UTF-8」（見第 2 節）。

---

## 6. 逐字框選工具（`character_annotation.py`）

### 6.1 開啟

```powershell
.venv\Scripts\python.exe src\main.py --stage character_tool
```

- 只會開啟 `data/annotations/pilot_images.csv` 中 `in_pilot` 不是 `no` 的圖片（12 張；原本 17 張，Ground Truth 含 `*` 的 5 張已移出 Pilot，PROGRESS.md D15、D29）。
- 框存到 `data/annotations/character_boxes.csv`。
- **測試模式**（例如做 6.5 的 DPI 測試，可以開任何圖片，結果寫到 `logs/character_boxes_test.csv`，不進 Git、不影響正式資料）：

```powershell
.venv\Scripts\python.exe src\character_annotation.py --test-images sign_22.png sign_30.png
```

### 6.2 畫面

| 位置 | 內容 |
|---|---|
| 上方 | 上一張／下一張／**下一張未檢查的圖片**、縮放（－、＋、適合視窗）、**標註者**（必填）、儲存、目前圖片資訊（第幾張、檔名、尺寸、縮放倍率、框數、是否尚未儲存） |
| 中間 | 圖片。放大時每個原始像素是一塊方格（最近鄰放大，不做任何平滑或增強）。可用捲軸移動，`Ctrl + 滑鼠滾輪`縮放 |
| 右側 | 框清單（順序 = `char_index`；每列最後是來源：手動／自動／自動改過，低信心的自動框加「！低信心」）、選取的框的座標（low_confidence 的框會顯示原因）、「字」與「備註」欄位、各種按鈕 |
| 下方 | 滑鼠所在的**原始像素座標**、本張已開啟多久、**這張圖的「自動框數／Ground Truth 字數／low_confidence 數」**（以及還有幾個 draft 框）、DPI 設定結果 |

框的顏色：橘色細線 = draft、**洋紅色粗線 = low_confidence 的自動框（draft）**、綠色 = verified、紅色 = 目前選取。框左上方的小數字是 `char_index`。

### 6.3 操作

| 想做什麼 | 怎麼做 |
|---|---|
| 新增框 | 在**框外面**按住左鍵拖曳。起點和終點所在的像素都會包含在框內。只點一下不會新增框 |
| 起點在別的框裡面時新增框 | 按住 `Shift` 再拖曳 |
| 輸入字 | 新增框後游標會自動跳到「字」欄位，輸入後按 `Enter`（游標回到圖片，可以接著畫下一個框） |
| 選取框 | 點框的內部，或點右側清單 |
| 調整框的大小 | 先選取框，再拖曳它的邊或角（邊線會對齊到最近的像素邊界） |
| 刪除框 | 選取後按 `Delete`，或按「刪除選取的框」 |
| 調整順序 | 按「依閱讀順序重新排序」：由上到下、同一行由左到右（和 OCR 文字排序、Ground Truth 輸入順序是同一個規則）。**直書的圖不要按**：自動草稿已經依直書順序排好，按了會變成橫書順序（只影響 `char_index`，不影響統計） |
| 標為 verified | 「選取的框 → verified」或「本張全部 → verified」。**沒填字的框不能標為 verified**；自動框請先看第 7 節 |
| 跳到還沒檢查完的圖 | 「下一張未檢查的圖片 ⏭」：跳到下一張還有 draft 框、或完全沒有框的圖（最後一張之後從第一張繞回來） |
| 儲存 | `Ctrl + S` 或「儲存」。切換圖片或關閉視窗時，有未儲存的修改會詢問 |

### 6.4 框選規則

- **只框中文字和數字；英文字母不框**（PROGRESS.md D16）。每個數字一個框，例如「15」是 2 個框。「字」填了英文字母時工具會提醒。
- 每個字一個軸對齊矩形，**緊貼該字筆畫的外緣**。建議放大到 8 倍以上再調整。
- 看得出字形、但無法確定是什麼字時，「字」填 `?`。
- 一個框只放一個字（填了多個字元時工具會提醒）。

**之後的統計怎麼用這些框**（PROGRESS.md D16、D22；執行 `--stage evaluation` 後在 `results/csv/character_stats.csv`）：
- 只用 **verified** 的框；draft 不算。框的 SHA256 和目前圖片不同、或座標不合理的框也不算（會計數並寫原因）。
- `chinese_only`（只有中文字）：**主要字元尺寸指標**（分析 B：CLEAR 圖片的 CER 相關性）。
- `all_boxes`（中文字 + 數字 + `?`）：分析 A（可讀性比較）使用。
- `digits`（只有數字）另外列出；`?` 框的數量另外列出。英文字母等其他框不納入，會提醒。
- 每組：框數、字高最小／中位數／平均／最大、字寬中位數／平均、面積中位數／平均。
- **Character Box Coverage** = (中文字 + 數字 + `?` 框數) / 你 verified 的 Ground Truth 中「中文字 + 數字 + `?`」的數量 × 100%（英文字母、標點不算；PROGRESS.md D27）。
  假設 Ground Truth 中的 `?` 都代表中文字或數字；`?` 代表英文字母時（例如非 Pilot 的 sign_17 的 g），Coverage 的分母會多算。
  沒有 verified Ground Truth 時為 NA；可以超過 100%（框比字多），不會截斷。
  **超過 100% 時**，執行 `--stage evaluation` 的終端機畫面與報告會出現警告並列出圖片名稱：「可能有重複框或框錯字，請檢查標註」。請回到框選工具檢查那幾張圖（PROGRESS.md D24）。
- Pilot 的字元尺寸與 CER／Hit Rate 的關係**只作描述，不推論**（Pilot 選樣參考了 OCR 結果，也排除了字糊掉的圖；PROGRESS.md D15）。
- `char_index` 從 1 開始，等於框清單的順序；儲存前建議按一次「依閱讀順序重新排序」。

**座標規則**（存進 CSV 的都是原始圖片的像素座標，整數）：
- `x_min`、`y_min`**含**；`x_max`、`y_max`**不含**。
  例：只框住第 3 欄、第 5 列這 1 個像素 → `x_min = 3, x_max = 4, y_min = 5, y_max = 6`。
- `width_px = x_max − x_min`、`height_px = y_max − y_min`、`area_px2 = width_px × height_px`。
  **Area 是框的面積，不是筆畫實際佔用的像素數。**
- 座標系統和 OCR、影像指標相同（`image_io.read_image()` 讀出、EXIF 校正後的影像）。

**寫入規則**：
- 儲存時只替換「這張圖」的列，其他圖片的資料與順序不變；你自己加的欄位會保留。
- 每次寫入前先備份到 `data/annotations/backup/`。
- 儲存時必須填「標註者」。每個框的 `annotator` = 最後新增或修改這個框的人。
- 圖片的 SHA256 和 CSV 記錄不同時（圖片內容改變過），開啟時會警告，儲存時這張圖的所有框會改回 `draft`，請重新確認。
- CSV 中這張圖有無法讀取的列（例如座標不是整數）時，這張圖改為唯讀，請先修正 CSV。

### 6.5 DPI 縮放測試（選用）

Windows 的「顯示器縮放」會影響滑鼠座標。工具在建立視窗前會設定 DPI 感知，讓畫面座標 = 實際螢幕像素；以下測試確認換算正確。

**你平常使用的 125% 已由開發者實測**（`SetProcessDpiAwareness(2)` 成功、Tk 每英吋像素 120.1）。100%、150% 的測試是**選用**（PROGRESS.md D21），只有改用其他縮放比例時才需要做。

1. Windows「設定 → 系統 → 顯示器 → 縮放」改成 100%（必要時登出再登入）。
2. 用測試模式開啟：`.venv\Scripts\python.exe src\character_annotation.py --test-images sign_22.png sign_30.png`
3. 看下方狀態列：記錄「DPI 設定」那段文字，以及「Tk 每英吋像素」（100% 約 96、125% 約 120、150% 約 144）。
4. 放大到 16 倍以上，滑鼠移到圖片**最左上角**的方格 → 狀態列應顯示 `x = 0, y = 0`；移到**最右下角**的方格 → 應顯示 `x = 寬 − 1, y = 高 − 1`（sign_22 是 36、16；sign_30 是 149、96）。
5. 找一個容易辨認的單一方格，先用滑鼠量出它的座標（同第 4 步），再在**這個方格內部**按住左鍵、稍微移動（不要移出這個方格）後放開 → 會建立只有這一格的框：右側應顯示「寬 1 px、高 1 px」，且 `x_min`、`y_min` 等於量到的座標。
6. 用「－」「＋」切換到 1、1.25、2.5、8 倍：框應該一直貼在同一個方格上。
7. 填標註者並儲存，用記事本打開 `logs/character_boxes_test.csv`，確認座標和畫面上顯示的相同。
8. 把結果記在下表，再換 125%、150% 重做：

| 顯示器縮放 | DPI 設定文字 | Tk 每英吋像素 | 第 4 步 | 第 5 步 | 第 6 步 | 第 7 步 |
|---|---|---|---|---|---|---|
| 100% | | | | | | |
| 125% | | | | | | |
| 150% | | | | | | |

開發者已用自動測試確認換算公式（多種倍率，包含非整數倍率與捲動畫面），也在 125% 的螢幕上開啟過工具；100% 與 150% 沒有實測（選用）。

### 6.6 記錄框選時間

請記錄**每張圖片**實際框選花了多久（供決定是否擴大到 Pilot 以外的圖片）。
下方狀態列的「本張已開啟 mm:ss」可以參考（切換圖片時重新計時；不會自動存檔）。
記錄位置：`data/annotations/pilot_images.csv` 的 `annotation_minutes` 欄（分鐘，由你填寫；用 Excel 編輯後另存為「CSV UTF-8」）。
有自動草稿的圖，請記錄「檢查 + 修正」實際花的時間，並在 `notes` 註明「自動草稿」，之後才能和手動框選的時間分開比較。

---

## 7. 字元框自動草稿的檢查流程（PROGRESS.md D25、D26）

逐字框選太耗時，所以改成：**程式先自動產生每個字的框（草稿），你逐框檢查、修正**。
**字元尺寸統計只使用你確認為 verified 的框**；自動框本身只是草稿，不會直接進入任何統計。

### 7.1 程式做了什麼

```powershell
.venv\Scripts\python.exe src\main.py --stage auto_boxes
```

- 開發者已經對 Pilot 執行過一次（結果見 PROGRESS.md 停止點 E）。這個階段**不包含在 `all`**。
- 只用三種輸入：原始圖片、你 verified 的 Ground Truth、`sign_roi.csv` 的 `text_direction`。**不使用任何 OCR 結果**（偵測框、辨識文字、旋轉紀錄都不用）。
- 每張圖要產生的框數 N = Ground Truth 中「中文字 + 數字 + `?`」的數量（英文字母、標點不框）；
  框的字依閱讀順序指定：橫書由上到下、每行由左到右；直書每欄由上到下，欄與欄由左到右。PARTIAL 圖片的 `?` 也會產生框，字填 `?`。
- 一串數字（例如「15」「20」）先當成一格，再切成每個數字一個框。
- **跳過**（不產生框，終端機會列出原因）：Ground Truth 空白或含 `*`、Ground Truth 不是 verified、圖片已經有任何字元框（例如你手動 verified 的 sign_01）。
  Ground Truth 含 `*` 的 5 張已移出 Pilot（`pilot_images.csv` 的 `in_pilot = no`，PROGRESS.md D29），框選工具不會開啟。
- 你調整（拖曳邊界、改字）或設為 verified 的自動框，`annotator` 會自動改成你在工具中設定的代號；沒動過的 draft 自動框維持 `auto`（PROGRESS.md D28）。
- 所有自動框都是 **draft**；程式**絕對不會**把框設成 verified。寫入前自動備份到 `data/annotations/backup/`。
- 再執行一次時，已經有框的圖片一律跳過（不會覆蓋你的修改）。只有加上 `--regenerate-untouched-auto` 時，
  「框全部是沒改過的自動草稿、而且都還是 draft」的圖片才會重新產生；你改過、手動畫的或 verified 的框永遠不會被覆蓋。

### 7.2 `character_boxes.csv` 的新欄位

| 欄位 | 誰填 | 內容 |
|---|---|---|
| `annotation_method` | 程式 | `manual`（你手動畫的框）、`auto_draft`（自動產生、你沒改過邊界或字）、`auto_edited`（自動產生、你拖曳過邊界或改過字）。舊的框（自動草稿功能之前畫的）一律是 `manual` |
| `confidence_flag` | 程式 | 自動框：`normal` 或 `low_confidence`；手動框：NA |
| `auto_x_min`、`auto_y_min`、`auto_x_max`、`auto_y_max` | 程式 | 自動產生時的原始座標。**之後你修改框也不會改這四欄**，用來計算人工修正量；手動框：NA |
| `auto_reason` | 程式 | low_confidence 的原因（工具中選取框時也會顯示）；沒有原因或手動框：NA |

自動框的 `annotator` 是 `auto`；你調整（拖曳邊界、改字）或設為 verified 後，會變成你在工具中設定的代號（PROGRESS.md D28）。

### 7.3 每張圖的檢查步驟

1. 開啟工具：`.venv\Scripts\python.exe src\main.py --stage character_tool`，填好「標註者」。按「下一張未檢查的圖片 ⏭」。
2. 先看下方狀態列：**自動框 a／Ground Truth 字數 N／low_confidence c**。
   a < N 表示有字沒找到，需要你手動補框；Ground Truth 字數顯示 NA 時（例如含 `*`），這張圖沒有自動框。
3. 放大到 8 倍以上，**逐一**選取每個框（點框或點右側清單的每一列），每個框都要看：
   - **字**：框住的就是「字」欄位的那個字嗎？順序錯開時（例如每個字都往後錯一格），請改字或刪掉重框。
   - **四條邊**：上、下、左、右都緊貼筆畫外緣嗎？不貼就拖曳邊線（規則同 6.4）。
   - **洋紅色粗框**（low_confidence）：程式自己也沒把握，請特別仔細看；右側會顯示原因。
   - 框到英文字母、箭頭、路牌邊框、雜點 → 刪除。漏掉的字 → 自己畫（會是 `manual`）。
   - 整張圖的自動結果太差時：全部刪掉，照第 6 節手動重框。
4. 一個框確認沒問題後，按「**選取的框 → verified**」。**建議看完一個、標一個。**
5. 「本張全部 → verified」**只能在你已經逐框檢查完這張圖的每一個框之後才按**。
   還有 draft 的自動框時，工具會再問一次「已經逐框檢查完成了嗎？」。

   > ⚠ **不可以沒看就整張 verified。** 沒檢查過的自動框一旦標成 verified，就會直接進入字元尺寸統計，
   > 程式的誤差會變成研究結果的一部分，而且之後無法分辨哪些框真的看過。寧可留在 draft，也不要未看先 verified。

6. 儲存（`Ctrl + S`），在 `pilot_images.csv` 記錄這張圖花的時間（6.6）。
7. 按「下一張未檢查的圖片 ⏭」，直到工具顯示「其他圖片都已經檢查完成」。

### 7.4 工具自動記錄的事

- 拖曳邊界、或改了「字」→ `annotation_method` 自動從 `auto_draft` 改成 `auto_edited`。
  只改「備註」、只改 draft／verified 狀態不算修改。改了又拖回原位置，仍然算 `auto_edited`（實際修正量看 7.6 的座標差）。
- `auto_x_min` 等四欄永遠保留自動產生時的座標。
- 刪除的自動框不會留下紀錄；刪掉後重畫的框是 `manual`。

### 7.5 程式什麼時候標 low_confidence

框選工具中選取框時會顯示原因，常見的有：

| 原因 | 意思 |
|---|---|
| 自動框數和 Ground Truth 字數不一致／相鄰的字找不到對應的筆畫 | 字可能錯開，**整張圖的每個框都要確認字對不對** |
| 筆畫和相鄰的字連在一起，在筆畫最細的地方切開 | 字和字之間的邊界是推估的 |
| 筆畫碰到修整範圍的邊界 | 可能連到隔壁的字或路牌邊框，框可能太大或被切掉一部分 |
| 框比這張圖其他字大（小）很多 | 可能框到邊框、雜訊，或只框到字的一部分 |
| 這一行的行高介於中文和英文之間 | 可能是英文行，或中文偵測得不好 |
| 旁邊有一段被略過的筆畫 | 程式判斷那段不是字（例如箭頭），但也可能漏了字 |
| 亮暗判斷不確定、文字方向不是 H／V、Ground Truth 有英文但沒找到英文行 | 整張圖都要仔細看 |

**normal 不代表正確**：normal 只是程式沒發現問題，仍然要逐框檢查。

### 7.6 檢查完成後：人工修正量

執行 `.venv\Scripts\python.exe src\main.py --stage evaluation` 後（METRICS.md 第 14 節）：
- `results/csv/auto_box_review_boxes.csv`：每個「自動產生、已 verified」的框，自動座標與最終座標的寬度差、高度差、四條邊的位移、IoU。
- `results/csv/auto_box_review_summary.csv`：verified 框中 `auto_draft`／`auto_edited`／`manual` 各幾個、各佔多少；
  修正量的平均、中位數（全部、normal、low_confidence 分開）。Phase 3 報告會使用。

---

## 8. Phase 3：統計分析與報告

```powershell
.venv\Scripts\python.exe src\main.py --stage correlation
.venv\Scripts\python.exe src\main.py --stage report
```

`correlation` 讀取 `evaluation`、`roi_analysis`、`image_analysis`、`ocr` 的結果（不重算影像指標，也不重跑 OCR），輸出：

| 檔案 | 內容 |
|---|---|
| `results/csv/analysis_dataset.csv` | 每張圖片一列：分析用到的全部 X、Y、分組（方便你自己檢查或用 Excel 畫圖） |
| `results/csv/analysis_a_readability.csv` | 分析 A：各可讀性分類的 n、Median、Q1、Q3（只描述） |
| `results/csv/correlation_results.csv` | 分析 B：各家族的係數、Raw P、BH Q、N、group 數、標示（探索性／描述性）、中文解釋 |
| `results/csv/cer_by_group.csv` | CER 依文字方向（D20）、辨識前旋轉（D23）、roi_type 分開的描述統計 |
| `results/csv/unrotated_short_vertical_regions.csv` | 直書圖片中 1～2 字、辨識前沒有旋轉的偵測區域（D23） |
| `results/csv/detection_failure.csv` | CLEAR 圖片的錯誤分成「偵測失敗（沒有任何文字區域）」與「其他」、排除偵測失敗後的 Micro／Macro CER、短邊 < 64 px 與 ≥ 64 px 的偵測失敗率（只描述） |
| `results/csv/power_reference.csv` | 檢定力參考值：主要樣本的 N 下偵測 ρ = 0.2～0.5 的近似檢定力，以及達到 0.8 需要的 N |
| `results/charts/*.png` | 分析 A 盒鬚圖、分析 B 散佈圖、混淆說明、CER 依方向與旋轉 |

`report` 會另外寫出 `results/reports/readability_analysis.md`（分析 A）與 `results/reports/correlation_analysis.md`
（分析 B、文字方向、旋轉、Pilot 字元尺寸、自動字元框的修正量）。

閱讀規則：
- **相關不代表因果**；N < 30 的結果標示「探索性結果」；N < 5 或沒有變異 → NA。
- **Pilot 的字元尺寸只能描述**（選樣有偏誤，PROGRESS.md D15、D29）：只列係數，不計算 P 值與 Q 值。
- 主要分析只用 `roi_type = SINGLE`；包含 COMPOSITE 的結果另外列出比較（D32）。

---

## 9. Vision API（選用；預設關閉）

Vision API 可以替每張圖產生 **AI 草稿答案**（`image_review.csv` 的 `ai_*` 欄位），只是給你審核時參考。
**AI 草稿只能稱為 AI Pseudo Ground Truth（AI 偽正確答案），不會進入正式結果**；正式結果只用你 verified 的 `final_ground_truth_text`。
目前 `VISION_API_MODE = "off"`，從來沒有呼叫過。

**開啟前請注意**：道路圖片可能含車牌或行人，送出就是把圖片傳給外部服務。

1. 把 `.env.example` 複製成 `.env`，填入 `OPENAI_API_KEY`（API Key）與 `OPENAI_VISION_MODEL`（模型名稱）。`.env` 不會進 Git，**不要把 Key 寫進任何程式或文件**。
2. 打開 `config/settings.py`，把 `VISION_API_MODE` 改成：
   - `"sample"`：只送 `VISION_SAMPLE_LIMIT` 張（預設 3 張），先試試看；
   - `"batch"`：送出所有還沒有 AI 草稿的圖片。
3. （選用）想送遮蔽車牌、行人後的版本：把遮蔽後的圖片放在 `data/masked_images/`，**檔名與子資料夾和 `data/raw_images/` 相同**；
   有遮蔽版本的圖會改送遮蔽版本。PP-OCR 一律使用原始圖片。
4. 執行：

```powershell
.venv\Scripts\python.exe src\main.py --stage ground_truth
```

5. 終端機會列出「即將送出幾張圖片、哪個模型」，**輸入 `YES`（大寫）才會送出**；輸入其他任何文字都會取消。
6. 結果：
   - `image_review.csv` 的 `ai_draft_text`、`ai_uncertain_parts`（看不清楚的部分）、`ai_readability_status` 等欄位；你的人工欄位一個字都不會改。
   - 每次送出都記錄在 `data/annotations/vision_api_log.csv`（時間、圖片 SHA256、送原圖還是遮蔽版本、模型、成功或失敗），這份紀錄進 Git。
   - 同一張圖、同一個模型、同一個 prompt 版本會使用快取，不會重複送出。
   - 重跑 `evaluation` 後，AI 草稿的評估寫在 `results/csv/ocr_evaluation_ai_pseudo.csv`（**不是正式結果**）。
7. 用完把 `VISION_API_MODE` 改回 `"off"`。

沒有 `.env`、沒有 Key 或 API 失敗時，程式會顯示訊息並略過 Vision API，其他分析照常執行。

---

## 10. 怎麼查一個數字的來源

1. 報告開頭都寫了「報告產生的 Run ID」，以及數值來自哪個 CSV。
2. 打開那個 CSV（例如 `results/csv/correlation_results.csv`），每列都有 `run_id`（產生這個 CSV 的執行）；
   影像指標與 OCR 另有 `computed_in_run_id`（使用快取時，數值實際是哪一次執行算出來的）。
3. 在 `results/run_info.txt` 搜尋這個 Run ID，可以看到當時的 Git Commit、程式碼是否有未提交修改、套件版本、實際載入的模型、OCR 參數、
   資料集雜湊與每個人工 CSV 的 SHA256。
4. 每張圖片的所有數值與 NA 原因，看 `results/reports/per_image/<圖片名稱>.md`；分析用的每張圖片資料，看 `results/csv/analysis_dataset.csv`。
