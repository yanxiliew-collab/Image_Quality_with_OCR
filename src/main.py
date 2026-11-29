"""
命令列入口（FINAL_DEV_PROMPT.md 第 13 節）。

用法（在專案根目錄執行）：
    python src/main.py --stage image_analysis
    python src/main.py --stage ocr
    python src/main.py --stage ground_truth
    python src/main.py --stage roi_analysis      （ROI 指標，ROI = 整張圖；讀 sign_roi.csv）
    python src/main.py --stage auto_boxes        （Pilot 圖片的字元框自動草稿 → character_boxes.csv，全部 draft）
    python src/main.py --stage character_tool    （Tkinter 逐字框選，只開 pilot_images.csv 的圖片）
    python src/main.py --stage evaluation        （OCR 評估 + 字元尺寸統計與 Coverage + 自動框修正量）
    python src/main.py --stage correlation       （Phase 3：分析 A、分析 B、BH 校正、圖表）
    python src/main.py --stage report
    python src/main.py --stage all

各階段可以獨立執行：
    修改 Ground Truth → 只需重跑 evaluation 之後的階段（evaluation、correlation、report）
    修改字元框 → 不需要重跑 OCR（重跑 evaluation、correlation、report）
    修改 sign_roi.csv → 重跑 roi_analysis、correlation、report
    修改統計設定 → 不需要重算影像指標
all 不包含 Tkinter 工具，也不包含 auto_boxes（auto_boxes 會寫入人工資料 character_boxes.csv，只在使用者要求時執行）。

auto_boxes 預設只處理「還沒有任何字元框」的 Pilot 圖片；加上 --regenerate-untouched-auto 時，
框全部是「自動產生、沒改過、仍是 draft」的圖片也會重新產生（使用者改過或 verified 的框永遠不覆蓋）。

註：依 PROGRESS.md 的決定，本專案不做 ROI 框選工具，所以沒有 roi_tool 階段。
"""

import argparse
import sys
from pathlib import Path

# 讓 Python 找得到專案根目錄底下的 config/settings.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Windows 的終端機或輸出被導向檔案時，預設編碼可能無法顯示中文，統一改成 UTF-8
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from config import settings  # noqa: E402
import file_utils  # noqa: E402
import manifest  # noqa: E402
import run_info  # noqa: E402
import sign_roi  # noqa: E402


STAGES_IN_ALL = ["image_analysis", "ocr", "ground_truth", "roi_analysis",
                 "evaluation", "correlation", "report"]
ALL_STAGE_CHOICES = ["image_analysis", "ocr", "ground_truth", "roi_analysis",
                     "auto_boxes", "character_tool", "evaluation", "correlation", "report", "all"]


def run_one_stage(stage, run_id, regenerate_untouched_auto=False):
    """
    執行一個階段，回傳該階段的結果摘要。

    各模組在這裡才 import：例如只跑 evaluation 時，不需要載入 PaddleOCR。

    輸入：
        stage：階段名稱
        run_id：Run ID
        regenerate_untouched_auto：auto_boxes 階段是否重新產生「沒改過的自動草稿」
    輸出：
        dict：該階段的結果摘要
    """
    if stage == "image_analysis":
        import image_metrics
        return image_metrics.run_image_analysis(run_id)
    if stage == "ocr":
        import ocr_engine
        return ocr_engine.run_ocr(run_id)
    if stage == "ground_truth":
        import ground_truth
        return ground_truth.run_ground_truth(run_id)
    if stage == "evaluation":
        # 字元尺寸統計與 Coverage 也在這個階段計算：
        # Coverage 需要 verified Ground Truth（和 OCR 評估相同的輸入），
        # 而且修改字元框或 Ground Truth 後只需重跑 evaluation，不需要重跑 OCR
        import ocr_evaluation
        import character_stats
        import auto_box_review
        evaluation_result = ocr_evaluation.run_evaluation(run_id)
        evaluation_result["character_stats"] = character_stats.run_character_stats(run_id)
        evaluation_result["auto_box_review"] = auto_box_review.run_auto_box_review(run_id)
        return evaluation_result
    if stage == "auto_boxes":
        import auto_character_boxes
        result = auto_character_boxes.run_auto_boxes(run_id, regenerate_untouched=regenerate_untouched_auto)
        # run_info 只需要摘要（每個框的細節已在終端機與 character_boxes.csv）
        summary = {"generated": result["generated"], "skipped": result["skipped"],
                   "backup_path": result["backup_path"]}
        for item in result["images"]:
            summary[item["image_id"]] = (f"{item['status']}：框 {item['box_count']}／N {item['expected_count']}／"
                                         f"low_confidence {item['low_confidence_count']}")
        return summary
    if stage == "report":
        import report
        return report.run_report(run_id)
    if stage == "roi_analysis":
        import roi_analysis
        return roi_analysis.run_roi_analysis(run_id)
    if stage == "character_tool":
        import character_annotation
        return character_annotation.run_character_tool(run_id)
    if stage == "correlation":
        import correlation
        return correlation.run_correlation(run_id)
    raise ValueError(f"未知的階段：{stage}")


def main():
    """
    解析命令列參數並依序執行階段。

    輸入：命令列參數 --stage
    輸出：結束代碼（0 = 成功；1 = 有階段發生無法繼續的錯誤）
    """
    parser = argparse.ArgumentParser(description="道路路牌圖片品質分析與 PP-OCRv5 Mobile 辨識評估")
    parser.add_argument("--stage", required=True, choices=ALL_STAGE_CHOICES, help="要執行的階段")
    parser.add_argument("--regenerate-untouched-auto", action="store_true",
                        help="auto_boxes：框全部是沒改過的自動草稿（draft）的圖片也重新產生")
    arguments = parser.parse_args()

    if arguments.stage == "all":
        stages = STAGES_IN_ALL
    else:
        stages = [arguments.stage]

    run_id = run_info.make_unique_run_id()
    print(f"Run ID：{run_id}")

    file_utils.ensure_error_log_exists()
    manifest.update_manifest()
    sign_roi.update_sign_roi()

    stage_results = {}
    exit_code = 0
    for stage in stages:
        try:
            stage_results[stage] = run_one_stage(stage, run_id, arguments.regenerate_untouched_auto)
        except SystemExit as error:
            # 例如 CSV 編碼錯誤、Excel 開著檔案：訊息已寫好，直接停止
            print(error)
            file_utils.log_error(run_id, None, stage, error)
            stage_results[stage] = {"status": "stopped", "message": str(error)}
            exit_code = 1
            break
        except Exception as error:
            print(f"[{stage}] 發生無法繼續的錯誤：{type(error).__name__}: {error}")
            file_utils.log_error(run_id, None, stage, f"{type(error).__name__}: {error}")
            stage_results[stage] = {"status": "stopped", "message": f"{type(error).__name__}: {error}"}
            exit_code = 1
            break

    run_info.append_run_info(run_id, stages, stage_results)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
