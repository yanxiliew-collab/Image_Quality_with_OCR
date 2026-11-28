# 安裝說明（INSTALLATION.md，Phase 1 初版）

## 1. 需求

| 項目 | 版本 |
|---|---|
| 作業系統 | Windows 11 64-bit（本專案開發與量測環境） |
| Python | 3.12.4（64-bit）。PaddlePaddle 官方 Windows 文件支援 3.9～3.13 |
| Git | 2.x |
| 執行裝置 | **CPU**（Baseline 的 OCR 時間一律在 CPU 上量測） |

## 2. 建立虛擬環境（venv，Virtual Environment，獨立的 Python 套件環境）

在專案根目錄（`C:\roadocr\Image_Quality_with_OCR`）的 PowerShell 執行：

```powershell
py -3.12 -m venv .venv
```

如果沒有 `py` 指令，改用 Python 3.12 的完整路徑，例如：

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
```

`.venv/` 已經寫在 `.gitignore`，不會進 Git。

## 3. 安裝套件

```powershell
.venv\Scripts\python.exe -m pip install --upgrade pip
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

需要「完全相同」的環境（包含所有間接相依套件）時，改用：

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

### 為什麼 PaddlePaddle 用 3.2.0

`paddlepaddle==3.3.1`（CPU）在預設開啟 oneDNN（CPU 加速函式庫）時，PP-OCRv5 偵測模型會發生：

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

## 4. 確認安裝成功

```powershell
.venv\Scripts\python.exe -c "import paddle; paddle.utils.run_check()"
```

看到 `PaddlePaddle is installed successfully!` 即可。

```powershell
.venv\Scripts\python.exe -m pytest -q
```

全部測試應該通過。

## 5. 模型檔案

第一次執行 OCR 時，PaddleOCR 會自動下載 `PP-OCRv5_mobile_det` 與 `PP-OCRv5_mobile_rec` 到
`%USERPROFILE%\.paddlex\official_models\`。模型權重不進 Git。

## 6. GPU（選用，不是 Baseline）

本專案的 Baseline 一律使用 CPU。若想自行嘗試 GPU，需要另外安裝 `paddlepaddle-gpu`（依 PaddlePaddle 官方文件選擇 CUDA 版本），
並把 `config/settings.py` 的 `OCR_DEVICE` 改成 `"gpu:0"`。**GPU 量到的 OCR 時間不可和 Baseline 的 CPU 時間混用比較。**

## 7. Vision API（選用）

預設 `VISION_API_MODE = "off"`，完全不呼叫。若之後要使用，把 `.env.example` 複製成 `.env`，填入 `OPENAI_API_KEY` 與 `OPENAI_VISION_MODEL`。
`.env` 不會進 Git。
