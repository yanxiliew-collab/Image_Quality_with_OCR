"""
pytest 共用設定：讓測試可以 import 專案根目錄的 config 與 src/ 底下的模組。
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))
