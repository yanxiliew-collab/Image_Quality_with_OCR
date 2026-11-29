"""
用合成資料測試字元尺寸統計與 Coverage（FINAL_DEV_PROMPT.md 第 9.3 節 + PROGRESS.md D16、D22）。
"""

import cv2
import numpy as np

from config import settings
import character_annotation
import character_stats as cs
import file_utils
import image_io


def write_png(folder, name, height, width):
    """存一張合成 PNG 到暫存 raw_images，回傳 SHA256。"""
    image = np.full((height, width, 3), 200, dtype=np.uint8)
    path = folder / name
    success, encoded = cv2.imencode(".png", image)
    assert success
    encoded.tofile(str(path))
    return image_io.compute_image_sha256(path)


def box_row(image_id, sha256, index, text, box, status="verified"):
    """建立一列 character_boxes.csv。"""
    row = character_annotation.box_to_row(
        image_id, sha256, index,
        {"char_text": text, "x_min": box[0], "y_min": box[1], "x_max": box[2], "y_max": box[3],
         "box_status": status, "annotator": "T", "notes": "", "extra": {}})
    # 模擬從 CSV 讀回來：全部是文字
    return {name: str(value) for name, value in row.items()}


# ---------- 1. 字元分類 ----------

def test_classify_box_text():
    assert cs.classify_box_text("路") == "chinese"
    assert cs.classify_box_text("豈") == "chinese"      # 相容表意文字（NFKC 後是 U+8C48）
    assert cs.classify_box_text("𠀀") == "chinese"           # 擴充區 B
    assert cs.classify_box_text("5") == "digit"
    assert cs.classify_box_text("５") == "digit"             # 全形數字，NFKC 後是 5
    assert cs.classify_box_text("?") == "question"
    assert cs.classify_box_text("？") == "question"          # 全形問號
    assert cs.classify_box_text(" 路 ") == "chinese"
    for text in ["A", "", "路口", "，", "-"]:
        assert cs.classify_box_text(text) == "other", text


def test_count_target_characters_ignores_letters_and_punctuation():
    assert cs.count_target_characters("前方 500 公尺 EXIT 出口！") == (6, 3, 0)
    assert cs.count_target_characters("Dade Rd.") == (0, 0, 0)
    assert cs.count_target_characters("") == (0, 0, 0)
    # PROGRESS.md D27：GT 中的 ?（含全形 ？，NFKC 後是 ?）也計入分母
    assert cs.count_target_characters("大??左轉 Rd") == (3, 0, 2)
    assert cs.count_target_characters("依？號") == (2, 0, 1)


def test_summarize_boxes():
    boxes = [{"x_min": 0, "y_min": 0, "x_max": 8, "y_max": 10},     # 8 × 10
             {"x_min": 0, "y_min": 0, "x_max": 10, "y_max": 12},    # 10 × 12
             {"x_min": 0, "y_min": 0, "x_max": 12, "y_max": 17}]    # 12 × 17
    summary = cs.summarize_boxes(boxes, "chinese_only")
    assert summary["chinese_only_count"] == 3
    assert (summary["chinese_only_height_min"], summary["chinese_only_height_median"],
            summary["chinese_only_height_max"]) == (10, 12, 17)
    assert summary["chinese_only_height_mean"] == 13
    assert (summary["chinese_only_width_median"], summary["chinese_only_width_mean"]) == (10, 10)
    assert (summary["chinese_only_area_median"], summary["chinese_only_area_mean"]) == (120, (80 + 120 + 204) / 3)
    empty = cs.summarize_boxes([], "digits")
    assert empty["digits_count"] == 0 and empty["digits_height_median"] is None


# ---------- 2. 一張圖片的統計 ----------

def make_rows(sha):
    """一張 60 × 40 的圖片：各種框各一些。"""
    return [
        box_row("a.png", sha, 1, "大", (0, 0, 10, 10)),
        box_row("a.png", sha, 2, "德", (10, 0, 20, 12)),
        box_row("a.png", sha, 3, "路", (20, 0, 30, 14)),
        box_row("a.png", sha, 4, "1", (0, 20, 4, 28)),
        box_row("a.png", sha, 5, "2", (4, 20, 8, 28)),
        box_row("a.png", sha, 6, "?", (30, 0, 40, 16)),
        box_row("a.png", sha, 7, "R", (40, 20, 45, 28)),                 # 英文字母 → 其他
        box_row("a.png", sha, 8, "號", (0, 30, 9, 39), status="draft"),   # draft 不納入
        box_row("a.png", "old_sha", 9, "號", (0, 30, 9, 39)),             # SHA256 不同 → 不納入
        box_row("a.png", sha, 10, "號", (55, 30, 70, 39)),                # 超出圖片 → 不合理
        box_row("other.png", "s", 1, "前", (0, 0, 5, 5)),                 # 其他圖片
    ]


def test_groups_and_coverage():
    sha = "sha_a"
    review = {"review_status": "verified", "final_ground_truth_text": "大德路 12 號 Rd"}
    row = cs.build_character_stats_row("a.png", sha, (60, 40), make_rows(sha), review, True)

    assert row["box_rows_in_csv"] == 10
    assert row["verified_box_count"] == 9          # 10 列 − 1 個 draft
    assert row["draft_box_count"] == 1
    assert row["stale_box_count"] == 1
    assert row["invalid_box_count"] == 1
    assert row["question_box_count"] == 1
    assert row["other_box_count"] == 1
    assert row["chinese_only_count"] == 3
    assert row["digits_count"] == 2
    assert row["all_boxes_count"] == 6              # 中文字 3 + 數字 2 + ? 1
    assert (row["chinese_only_height_min"], row["chinese_only_height_median"],
            row["chinese_only_height_max"]) == (10, 12, 14)
    assert row["all_boxes_height_max"] == 16        # ? 框只在 all_boxes
    assert row["digits_height_median"] == 8

    # Coverage：分子 6（中文字 + 數字 + ?）；分母 = GT 中文字 4（大德路號）+ 數字 2 + ? 0 = 6
    assert (row["gt_chinese_count"], row["gt_digit_count"], row["gt_question_count"]) == (4, 2, 0)
    assert (row["coverage_numerator"], row["coverage_denominator"]) == (6, 6)
    assert row["character_box_coverage_percent"] == 100.0

    # PROGRESS.md D27：GT 的 ? 也算進分母 → PARTIAL 圖片框齊時剛好 100%
    with_question = cs.build_character_stats_row("a.png", sha, (60, 40), make_rows(sha),
                                                 {"review_status": "verified",
                                                  "final_ground_truth_text": "大德路 1? 號"}, True)
    assert (with_question["gt_question_count"], with_question["coverage_denominator"]) == (1, 6)
    assert with_question["character_box_coverage_percent"] == 100.0
    assert "未納入" in row["na_reason"]


def test_coverage_na_cases_and_over_100():
    sha = "sha_a"
    rows = make_rows(sha)
    no_gt = cs.build_character_stats_row("a.png", sha, (60, 40), rows, {"review_status": "pending"}, True)
    assert no_gt["character_box_coverage_percent"] is None
    assert "沒有 verified Ground Truth" in no_gt["na_reason"]

    letters_only = cs.build_character_stats_row("a.png", sha, (60, 40), rows,
                                                {"review_status": "verified", "final_ground_truth_text": "EXIT"}, True)
    assert letters_only["coverage_denominator"] == 0
    assert letters_only["character_box_coverage_percent"] is None

    # 框比 GT 的字多 → 超過 100%，不截斷
    short_gt = cs.build_character_stats_row("a.png", sha, (60, 40), rows,
                                            {"review_status": "verified", "final_ground_truth_text": "大德路"}, True)
    assert short_gt["character_box_coverage_percent"] == 200.0


def test_no_boxes_and_missing_image():
    row = cs.build_character_stats_row("b.png", "sha_b", (10, 10), [], None, True)
    assert row["all_boxes_count"] == 0 and row["chinese_only_height_median"] is None
    assert "沒有可用的 verified 字元框" in row["na_reason"]

    sha = "sha_a"
    missing = cs.build_character_stats_row("a.png", None, None, make_rows(sha), None, True)
    assert missing["stale_box_count"] == 9          # 圖片不存在 → 9 個 verified 框全部視為不對應
    assert missing["all_boxes_count"] == 0
    assert "找不到這張圖片" in missing["na_reason"]


# ---------- 3. 階段入口（暫存檔案） ----------

def test_run_character_stats_end_to_end(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw_images"
    raw_dir.mkdir()
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "ERROR_LOG_CSV", tmp_path / "error_log.csv")
    sha_a = write_png(raw_dir, "a.png", 40, 60)
    sha_b = write_png(raw_dir, "b.png", 30, 30)
    sha_c = write_png(raw_dir, "c.png", 30, 30)

    pilot_csv = tmp_path / "pilot_images.csv"
    file_utils.write_csv_rows(pilot_csv, ["image_id", "sha256", "selection_reason", "annotation_minutes", "notes"],
                              [{"image_id": "a.png", "sha256": sha_a}, {"image_id": "b.png", "sha256": sha_b}])
    boxes_csv = tmp_path / "character_boxes.csv"
    rows = [row for row in make_rows(sha_a) if row["image_id"] == "a.png"]
    rows.append(box_row("c.png", sha_c, 1, "前", (0, 0, 5, 5)))          # 不在 Pilot
    file_utils.write_csv_rows(boxes_csv, character_annotation.CHARACTER_BOX_COLUMNS, rows)
    review_csv = tmp_path / "image_review.csv"
    file_utils.write_csv_rows(review_csv, ["image_id", "final_ground_truth_text", "review_status"],
                              [{"image_id": "a.png", "final_ground_truth_text": "大德路12號Rd",
                                "review_status": "verified"},
                               {"image_id": "b.png", "final_ground_truth_text": "", "review_status": "pending"}])
    output_csv = tmp_path / "character_stats.csv"

    result = cs.run_character_stats("RUN_TEST", boxes_csv, pilot_csv, review_csv, output_csv)
    assert result == {"images": 3, "pilot_images": 2, "verified_boxes": 10, "images_with_coverage": 1,
                      "coverage_over_100": []}

    fieldnames, output = file_utils.read_csv_rows(output_csv)
    assert fieldnames == cs.CHARACTER_STATS_COLUMNS
    by_id = {row["image_id"]: row for row in output}
    assert by_id["a.png"]["in_pilot"] == "yes" and by_id["a.png"]["character_box_coverage_percent"] == "100.0"
    assert by_id["a.png"]["stale_box_count"] == "1"
    assert by_id["b.png"]["all_boxes_count"] == "0"                  # 0 是有效值，不是 NA
    assert by_id["b.png"]["chinese_only_height_median"] == "NA"
    assert by_id["b.png"]["character_box_coverage_percent"] == "NA"
    assert by_id["c.png"]["in_pilot"] == "no" and by_id["c.png"]["chinese_only_count"] == "1"


# ---------- 4. 報告段落 ----------

def test_report_sections_show_groups_and_na_reasons():
    import report
    character_row = {"verified_box_count": "6", "draft_box_count": "1", "stale_box_count": "0",
                     "invalid_box_count": "0", "question_box_count": "1", "other_box_count": "0",
                     "chinese_only_count": "3", "chinese_only_height_median": "12",
                     "all_boxes_count": "6", "digits_count": "2",
                     "character_box_coverage_percent": "NA", "coverage_numerator": "6",
                     "coverage_denominator": "NA", "gt_chinese_count": "NA", "gt_digit_count": "NA",
                     "gt_question_count": "NA",
                     "na_reason": "沒有 verified Ground Truth，Coverage 為 NA"}
    text = "\n".join(report.build_character_section(character_row))
    assert "`chinese_only` | 主要字元尺寸指標" in text
    assert "不可推論" in text
    assert "Coverage：NA%" in text and "沒有 verified Ground Truth" in text
    assert "假設" in text and "sign_17" in text            # PROGRESS.md D27：? 計入分母的假設
    assert "不在 Pilot" in "\n".join(report.build_character_section(None))

    roi_row = {"status": "success", "roi_x_min": "0", "roi_x_max": "50", "roi_y_min": "0", "roi_y_max": "40",
               "roi_width": "50", "roi_height": "40", "roi_type": "NA", "text_direction": "V",
               "label_na_reason": "roi_type 尚未填寫"}
    roi_text = "\n".join(report.build_roi_section(roi_row))
    assert "roi_type）：NA" in roi_text and "roi_type 尚未填寫" in roi_text and "text_direction）：V" in roi_text
    assert "--stage roi_analysis" in "\n".join(report.build_roi_section(None))


# ---------- 5. Coverage > 100% 警告（PROGRESS.md D24） ----------

def test_coverage_over_100_check():
    assert cs.is_coverage_over_100(200.0)
    assert cs.is_coverage_over_100("100.5")
    assert not cs.is_coverage_over_100("100.0")      # 剛好 100% 不警告
    assert not cs.is_coverage_over_100("NA")
    assert not cs.is_coverage_over_100(None)


def test_coverage_over_100_warns_in_terminal_and_reports(tmp_path, monkeypatch, capsys):
    import report
    import roi_analysis
    raw_dir = tmp_path / "raw_images"
    raw_dir.mkdir()
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "ERROR_LOG_CSV", tmp_path / "error_log.csv")
    sha_a = write_png(raw_dir, "a.png", 40, 60)

    pilot_csv = tmp_path / "pilot_images.csv"
    file_utils.write_csv_rows(pilot_csv, ["image_id", "sha256"], [{"image_id": "a.png", "sha256": sha_a}])
    boxes_csv = tmp_path / "character_boxes.csv"
    file_utils.write_csv_rows(boxes_csv, character_annotation.CHARACTER_BOX_COLUMNS,
                              [row for row in make_rows(sha_a) if row["image_id"] == "a.png"])
    review_csv = tmp_path / "image_review.csv"
    # GT 只有 3 個中文字，但有 6 個可用的框 → Coverage 200%
    file_utils.write_csv_rows(review_csv, ["image_id", "final_ground_truth_text", "review_status"],
                              [{"image_id": "a.png", "final_ground_truth_text": "大德路", "review_status": "verified"}])
    output_csv = tmp_path / "character_stats.csv"

    result = cs.run_character_stats("RUN_TEST", boxes_csv, pilot_csv, review_csv, output_csv)
    assert result["coverage_over_100"] == ["a.png（200.0%）"]
    printed = capsys.readouterr().out
    assert "警告" in printed and "a.png（200.0%）" in printed and cs.COVERAGE_OVER_100_MESSAGE in printed

    # 每張圖片報告
    _, rows = file_utils.read_csv_rows(output_csv)
    section = "\n".join(report.build_character_section(rows[0]))
    assert "Coverage > 100%" in section and cs.COVERAGE_OVER_100_MESSAGE in section

    # 資料集摘要列出圖片名稱
    monkeypatch.setattr(cs, "CHARACTER_STATS_CSV", output_csv)
    monkeypatch.setattr(roi_analysis, "ROI_METRICS_CSV", tmp_path / "missing_roi.csv")
    summary = "\n".join(report.build_roi_and_character_summary())
    assert "1 張圖片的 Coverage > 100%" in summary and "a.png（200.0%）" in summary

    # 剛好 100% → 不警告
    file_utils.write_csv_rows(review_csv, ["image_id", "final_ground_truth_text", "review_status"],
                              [{"image_id": "a.png", "final_ground_truth_text": "大德路12號",
                                "review_status": "verified"}])
    result = cs.run_character_stats("RUN_TEST", boxes_csv, pilot_csv, review_csv, output_csv)
    assert result["coverage_over_100"] == []
    assert "警告" not in capsys.readouterr().out
    assert "Coverage > 100%" not in "\n".join(report.build_roi_and_character_summary())


def test_coverage_is_na_when_ground_truth_has_star():
    """PROGRESS.md D31：* 是字數不明的段落 → 分母無法確定，Coverage 填 NA。"""
    sha = "sha_a"
    for ground_truth in ["大德路*", "大德路 12 號＊"]:
        row = cs.build_character_stats_row("a.png", sha, (60, 40), make_rows(sha),
                                           {"review_status": "verified",
                                            "final_ground_truth_text": ground_truth}, True)
        assert row["coverage_denominator"] is None
        assert row["character_box_coverage_percent"] is None
        assert "D31" in row["na_reason"]
        # 字元尺寸統計不受影響（只看 verified 框）
        assert row["chinese_only_count"] == 3


def test_star_box_text_is_other_not_a_character():
    assert cs.classify_box_text("*") == "other"
    assert cs.classify_box_text("＊") == "other"
