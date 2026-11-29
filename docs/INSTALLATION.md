# 安裝說明（INSTALLATION.md）

Phase 1 初版；Phase 4 補上名詞解釋、取得程式碼、第一次執行、重現性檢查與常見問題。

---

## 0. 名詞解釋

| 名詞 | 中文解釋 |
|---|---|
| PowerShell | Windows 內建的命令列視窗（本文件的指令都在 PowerShell 執行） |
| Git、clone | Git 是版本管理工具；clone（複製）是把 GitHub 上的整個專案下載到自己的電腦 |
| Git Credential Manager | Git 內建的帳號密碼管理工具，第一次存取私人專案時會跳出 GitHub 登入視窗 |
| Token | GitHub 的存取權杖（等同密碼），**不可貼在對話、程式或設定檔中** |
| Git LFS（Large File Storage） | Git 的大檔案儲存擴充；本專案的圖片很小，**沒有使用** |
| CSV、UTF-8 | 用逗號分隔欄位的純文字表格、文字編碼方式（本專案 CSV 一律 UTF-8） |
| Run ID | 每次執行程式的編號，所有結果都記錄是哪一次執行產生的 |
| CER（Character Error Rate） | 字元錯誤率，OCR 正確率的主要指標 |
| Tk（Tkinter） | Python 內建的視窗工具，框選工具用它製作 |
| Python | 本專案使用的程式語言（3.12.4 版，64-bit） |
| venv（Virtual Environment） | 虛擬環境：專案專用、獨立的 Python 套件資料夾，不影響電腦上其他程式 |
| pip | Python 的套件安裝工具 |
| PaddlePaddle | 百度的深度學習框架（OCR 模型在它上面執行） |
| PaddleOCR、PaddleX | 建立在 PaddlePaddle 上的 OCR（光學文字辨識）工具組；PaddleOCR 呼叫 PaddleX 實際執行模型 |
| OpenCV | 影像處理函式庫（讀圖、計算影像指標） |
| oneDNN（舊名 MKL-DNN） | Intel 的 CPU 加速函式庫，PaddlePaddle 在 CPU 上預設使用 |
| CPU、GPU | 中央處理器、顯示卡。本專案的 Baseline（基準條件）一律使用 CPU |
| CUDA | NVIDIA 顯示卡的運算平台（只有選用 GPU 時需要） |
| pytest | Python 的自動測試工具 |
| API Key | 使用雲端服務（例如 OpenAI Vision API，影像辨識服務）的密碼，**不可放進 Git** |

---

## 1. 需求

| 項目 | 版本 |
|---|---|
| 作業系統 | Windows 11 64-bit（本專案開發與量測環境） |
| Python | 3.12.4（64-bit）。PaddlePaddle 官方 Windows 文件支援 3.9～3.13 |
| Git | 2.x |
| 執行裝置 | **CPU**（Baseline 的 OCR 時間一律在 CPU 上量測） |
| 網路 | 安裝套件與第一次下載 OCR 模型時需要 |

---

## 2. 取得程式碼

已經有專案資料夾（例如 `C:\roadocr\Image_Quality_with_OCR`）就跳過這一步。

```powershell
git clone https://github.com/yanxiliew-collab/Image_Quality_with_OCR.git
```

- 這是私人專案：第一次 clone 時，Git Credential Manager 會跳出 GitHub 登入視窗。**不要把 Token 貼在指令、程式或設定檔裡。**
- 原始圖片（`data/raw_images/`）用一般 Git 保存（沒有使用 Git LFS），clone 後就是實際的圖片檔。
- 之後的指令都在**專案根目錄**（有 `README.md` 的資料夾）執行：

```powershell
Set-Location Image_Quality_with_OCR
```

---

## 3. 建立虛擬環境（venv）

```powershell
py -3.12 -m venv .venv
```

如果出現「找不到 `py`」，改用 Python 3.12 的完整路徑，例如：

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
```

`.venv/` 已經寫在 `.gitignore`，不會進 Git。之後所有指令都直接用 `.venv\Scripts\python.exe`，不需要「啟用」虛擬環境。

---

## 4. 安裝套件

```powershell
.venv\Scripts\python.exe -m pip install --upgrade pip
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` 鎖定直接使用的套件版本。需要「完全相同」的環境（包含所有間接相依套件）時，改用：

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

### 為什麼 PaddlePaddle 用 3.2.0

`paddlepaddle==3.3.1`（CPU）在預設開啟 oneDNN 時，PP-OCRv5 偵測模型會發生：

```
NotImplementedError: (Unimplemented) ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]
```

3.2.0 是 PaddleOCR 官方安裝文件寫的 CPU 版本，實測可以正常執行。請不要自行升級 PaddlePaddle。

### OpenCV 只能有一個

PaddleX 使用 `opencv-contrib-python`。**不要另外安裝 `opencv-python`**，兩者同時存在會互相覆蓋。檢查方式：

```powershell
.venv\Scripts\python.exe -m pip list | Select-String opencv
```

只應該看到一行 `opencv-contrib-python`。

---

## 5. 確認安裝成功

```powershell
.venv\Scripts\python.exe -c "import paddle; paddle.utils.run_check()"
```

看到 `PaddlePaddle is installed successfully!` 即可（同時會出現一些 PaddlePaddle 的提示訊息，可以忽略）。

```powershell
.venv\Scripts\python.exe -m pytest -q
```

全部測試應該通過（Phase 4 時共 177 個）。框選工具有一個會開啟真的 Tk 視窗的測試，偶爾會顯示 `skipped`
（「Can't find a usable tk.tcl」，原因未查明）；測試設計是無法建立視窗時 skip，不算失敗。

---

## 6. 模型檔案

第一次執行 OCR 時，PaddleOCR 會自動下載 `PP-OCRv5_mobile_det` 與 `PP-OCRv5_mobile_rec` 到
`%USERPROFILE%\.paddlex\official_models\`（約 22 MB）。模型權重不進 Git。

- 程式每次執行都會確認實際載入的是 PP-OCRv5 mobile det／rec，不是就整批停止（OCR_GUIDE.md 第 1 節）。
- 想把模型放在別的資料夾（例如做重現性檢查時不想影響原本的模型資料夾），在同一個 PowerShell 視窗先設定環境變數 `PADDLE_PDX_CACHE_HOME`：

```powershell
$env:PADDLE_PDX_CACHE_HOME = "D:\temp\paddlex_cache"
```

  只對目前這個 PowerShell 視窗有效；模型會下載到 `D:\temp\paddlex_cache\official_models\`。

---

## 7. 第一次執行

```powershell
.venv\Scripts\python.exe src\main.py --stage all
```

- 會依序執行 `image_analysis` → `ocr` → `ground_truth` → `roi_analysis` → `evaluation` → `correlation` → `report`（USER_GUIDE.md 第 1 節）。
- 終端機最後會顯示每個階段的成功數與失敗數；結果在 `results/`，每次執行的環境紀錄附加在 `results/run_info.txt`。
- Vision API 預設關閉（`VISION_API_MODE = "off"`），**不會**把任何圖片送到外部服務。

---

## 8. 重現性檢查（確認別台電腦或新環境能產生相同結果）

規格 Phase 4：在新的虛擬環境依本文件安裝，刪除 `results/` 後重跑，確認結果一致（OCR 在浮點誤差範圍內）。
**不要在正在使用的專案資料夾做**（會刪掉 `results/`）；請 clone 到另一個資料夾：

1. 依第 2 節把專案 clone 到新資料夾（例如 `D:\temp\repro`），依第 3、4、5 節建立**新的** venv、安裝、跑測試。
   （可以依第 6 節設定 `PADDLE_PDX_CACHE_HOME`，讓模型也重新下載。）
2. 刪除 `results/`，重跑全部：

```powershell
Remove-Item -Recurse -Force results
```

```powershell
.venv\Scripts\python.exe src\main.py --stage all
```

3. 因為 `results/` 的 CSV、報告、圖表都在 Git 裡，用 Git 比較重跑結果和已提交的結果：

```powershell
git status --short
```

```powershell
git diff --stat
```

**預期會不同、不代表結果改變的部分**：

| 檔案或欄位 | 為什麼會不同 |
|---|---|
| 所有結果 CSV 的 `run_id`、`computed_in_run_id` | 每次執行的 Run ID 不同 |
| `ocr_results.csv` 等的 `ocr_time_seconds`、`dataset_summary.csv` 的 `average_ocr_time_seconds` | OCR 時間隨電腦當下負載變動 |
| 報告中的「Run ID」、平均 OCR 時間 | 同上 |
| `results/run_info.txt` | 每次執行附加新紀錄；刪除 `results/` 後只剩新的紀錄 |
| `results/charts/.gitkeep` 顯示被刪除 | 空的佔位檔，刪除 `results/` 時一起刪掉、不會重新產生；不影響結果 |

**應該完全相同的部分**：OCR 文字、區域數、信心分數、多邊形座標、全部影像指標、CER 等評估指標、全部統計係數與 P／Q 值、圖表。
`data/annotations/` 的人工 CSV **不應該有任何改變**（`git status` 不應出現 `data/`）。

`git diff` 會列出很多檔案（每個 CSV 都有 `run_id` 欄），要逐格看才知道是不是只有上表的欄位不同。
Phase 4 的實際檢查（2026-11-29，同一台電腦、全新的 venv、模型重新下載）：除了上表的項目，**18 個 CSV、70 份報告、16 張圖表全部和已提交的版本完全相同**，
OCR 結果沒有任何浮點差異；方式與細節記錄在 PROGRESS.md 第 5 節「Phase 4」。

---

## 9. GPU（選用，不是 Baseline）

本專案的 Baseline 一律使用 CPU。若想自行嘗試 GPU，需要另外安裝 `paddlepaddle-gpu`（依 PaddlePaddle 官方文件選擇 CUDA 版本），
並把 `config/settings.py` 的 `OCR_DEVICE` 改成 `"gpu:0"`。**GPU 量到的 OCR 時間不可和 Baseline 的 CPU 時間混用比較。**

---

## 10. Vision API（選用）

預設 `VISION_API_MODE = "off"`，完全不呼叫。若之後要使用，把 `.env.example` 複製成 `.env`，填入 `OPENAI_API_KEY` 與 `OPENAI_VISION_MODEL`。
`.env` 不會進 Git。操作方式見 USER_GUIDE.md 第 9 節。

---

## 11. 常見問題

| 狀況 | 處理方式 |
|---|---|
| 找不到 `py` 指令 | 用第 3 節的 Python 完整路徑建立 venv |
| `NotImplementedError: ... ConvertPirAttribute2RuntimeAttribute ...` | PaddlePaddle 版本不對，重新安裝 `requirements.txt`（3.2.0） |
| `pip list` 出現兩個 OpenCV | 移除 `opencv-python`，只留 `opencv-contrib-python` |
| 程式提示 CSV 編碼錯誤 | 用 Excel 編輯後要另存為「CSV UTF-8」（USER_GUIDE.md 第 2 節） |
| 程式提示「請先關閉 Excel 中的檔案」 | 關閉 Excel 中開著的 CSV 再執行 |
| 程式提示載入的模型不是 PP-OCRv5 mobile | 不要修改 `config/settings.py` 的模型名稱；確認 PaddleOCR 是 3.7.0 |
| 測試中有 1 個 `skipped` | 框選工具的 Tk 視窗測試無法建立視窗時會 skip（第 5 節），不算失敗 |
