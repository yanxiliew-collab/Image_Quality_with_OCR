"""
測試 ocr_evaluation：Levenshtein／S／D／I／CER／Hit、回溯優先順序、文字排序、NFKC、分類處理、Micro／Macro。
"""

import random

import pytest

import ocr_evaluation as ev


# ============================================================
# Levenshtein 與指標
# ============================================================

def test_identical_text():
    result = ev.compute_text_metrics("前方500公尺出口", "前方500公尺出口")
    assert result["substitutions"] == 0
    assert result["deletions"] == 0
    assert result["insertions"] == 0
    assert result["cer_percent"] == 0
    assert result["hit_count"] == 9
    assert result["hit_rate_percent"] == 100
    assert result["exact_match"] == 1


def test_all_wrong_same_length():
    result = ev.compute_text_metrics("ABC", "XYZ")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (3, 0, 0)
    assert result["cer_percent"] == 100
    assert result["hit_count"] == 0
    assert result["exact_match"] == 0


def test_insertion_only():
    result = ev.compute_text_metrics("AB", "AXB")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (0, 0, 1)
    assert result["cer_percent"] == 50
    # Hit Rate 不等於 1 − CER：多出來的字不影響命中
    assert result["hit_rate_percent"] == 100


def test_deletion_only():
    result = ev.compute_text_metrics("ABC", "AC")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (0, 1, 0)
    assert result["cer_percent"] == pytest.approx(100 / 3)
    assert result["hit_count"] == 2


def test_repeated_characters():
    result = ev.compute_text_metrics("出出口", "出口")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (0, 1, 0)
    assert result["hit_count"] == 2
    # Unordered：min(出:2,1) + min(口:1,1) = 2 → 2/3
    assert result["unordered_hit_rate_percent"] == pytest.approx(200 / 3)


def test_insertion_and_deletion_together():
    result = ev.compute_text_metrics("ABCD", "BCDE")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (0, 1, 1)
    assert result["edit_distance"] == 2
    assert result["cer_percent"] == 50
    assert result["hit_count"] == 3


def test_empty_ground_truth_gives_na():
    result = ev.compute_text_metrics("", "ABC")
    assert result["n_chars"] == 0
    for name in ["substitutions", "deletions", "insertions", "cer_percent",
                 "hit_count", "hit_rate_percent", "exact_match", "unordered_hit_rate_percent"]:
        assert result[name] is None


def test_empty_ocr_output_is_all_deletions():
    result = ev.compute_text_metrics("出口", "")
    assert (result["substitutions"], result["deletions"], result["insertions"]) == (0, 2, 0)
    assert result["cer_percent"] == 100
    assert result["hit_rate_percent"] == 0


def test_cer_can_exceed_100_percent():
    result = ev.compute_text_metrics("A", "XYZ")
    assert result["cer_percent"] == 300


def test_backtrack_priority_is_fixed():
    # "AB" vs "BA"：編輯距離 2，可以是 S=2，也可以是 D=1、I=1；
    # 優先順序 Match → Substitution → Deletion → Insertion 必須固定選 S=2
    alignment = ev.levenshtein_alignment("AB", "BA")
    assert (alignment["substitutions"], alignment["deletions"], alignment["insertions"]) == (2, 0, 0)
    assert alignment["operations"] == [("substitution", "A", "B"), ("substitution", "B", "A")]

    # 同一組輸入跑多次，結果完全相同
    for _ in range(5):
        assert ev.levenshtein_alignment("ABCD", "BCDE")["operations"] == [
            ("deletion", "A", ""), ("match", "B", "B"), ("match", "C", "C"),
            ("match", "D", "D"), ("insertion", "", "E")]


def test_sdi_always_equals_edit_distance():
    generator = random.Random(20261128)
    alphabet = "前方出口AB12"
    for _ in range(300):
        reference = "".join(generator.choice(alphabet) for _ in range(generator.randint(0, 8)))
        hypothesis = "".join(generator.choice(alphabet) for _ in range(generator.randint(0, 8)))
        alignment = ev.levenshtein_alignment(reference, hypothesis)
        total = alignment["substitutions"] + alignment["deletions"] + alignment["insertions"]
        assert total == alignment["edit_distance"]
        # 回溯的操作可以把 reference 轉成 hypothesis
        rebuilt_reference = "".join(op[1] for op in alignment["operations"])
        rebuilt_hypothesis = "".join(op[2] for op in alignment["operations"])
        assert rebuilt_reference == reference
        assert rebuilt_hypothesis == hypothesis


def test_unordered_hit_rate_ignores_order():
    result = ev.compute_text_metrics("AB", "BA")
    assert result["unordered_hit_rate_percent"] == 100
    assert result["exact_match"] == 0


# ============================================================
# 正規化
# ============================================================

def test_nfkc_normalization():
    assert ev.normalize_text("ＡＢＣ１２３") == "ABC123"          # 全形英數 → 半形
    assert ev.normalize_text("前方　500\n公尺 出口\t") == "前方500公尺出口"  # 移除所有空白
    assert ev.normalize_text("Exit") == "Exit"                    # 不改大小寫
    assert ev.normalize_text("臺灣") == "臺灣"                    # 不做簡繁轉換
    assert ev.normalize_text("A-B.") == "A-B."                    # 不移除標點
    assert ev.normalize_text(None) == ""


# ============================================================
# 文字排序
# ============================================================

def box(x_min, y_min, x_max, y_max, text):
    """建立測試用的文字區域（四點多邊形）。"""
    return {"text": text, "polygon": [[x_min, y_min], [x_max, y_min], [x_max, y_max], [x_min, y_max]]}


def test_sort_single_line():
    regions = [box(100, 10, 140, 30, "C"), box(0, 10, 40, 30, "A"), box(50, 12, 90, 32, "B")]
    assert ev.join_region_texts(regions) == "ABC"


def test_sort_multiple_lines():
    regions = [box(60, 50, 100, 70, "D"), box(0, 10, 40, 30, "A"),
               box(0, 50, 40, 70, "C"), box(60, 10, 100, 30, "B")]
    assert ev.join_region_texts(regions) == "ABCD"


def test_sort_boxes_with_different_heights():
    # 高框 0～60；矮框 20～40 完全在高框範圍內 → 重疊 20 ≥ 20 × 50% → 同一行
    tall = box(0, 0, 30, 60, "大")
    short_same_line = box(40, 20, 80, 40, "小")
    # 矮框 52～72：和高框重疊 8 < 20 × 50% → 不同行，而且在下面
    short_next_line = box(0, 52, 40, 72, "下")
    regions = [short_next_line, short_same_line, tall]
    assert ev.join_region_texts(regions) == "大小下"


def test_sort_does_not_modify_input():
    regions = [box(100, 10, 140, 30, "C"), box(0, 10, 40, 30, "A")]
    ev.sort_regions(regions)
    assert regions[0]["text"] == "C"


# ============================================================
# 分類處理與 Micro／Macro
# ============================================================

def ocr_row(regions, status="success", sha256="abc"):
    """建立測試用的 OCR 結果列。"""
    return {"regions": regions, "ocr_status": status, "sha256": sha256,
            "has_text": "yes" if regions else "no", "average_confidence": "0.9",
            "ocr_time_seconds": "0.05"}


def test_partial_is_all_na():
    row = ev.evaluate_one_image("a.png", "abc", "PARTIAL", "出口", ocr_row([box(0, 0, 10, 10, "出口")]))
    assert row["evaluation_status"] == "na_partial"
    for name in ["cer_percent", "hit_rate_percent", "exact_match", "unordered_hit_rate_percent"]:
        assert row.get(name) is None


def test_unreadable_is_na_not_zero_or_hundred():
    row = ev.evaluate_one_image("a.png", "abc", "UNREADABLE", "", ocr_row([]))
    assert row["evaluation_status"] == "na_unreadable"
    assert row.get("cer_percent") is None
    assert row.get("hit_rate_percent") is None


def test_clear_ocr_failed_is_counted_not_dropped():
    row = ev.evaluate_one_image("a.png", "abc", "CLEAR", "出口", ocr_row([], status="failed"))
    assert row["evaluation_status"] == "na_ocr_failed"
    assert row.get("cer_percent") is None


def test_clear_success_without_text_is_100_percent_cer():
    row = ev.evaluate_one_image("a.png", "abc", "CLEAR", "出口", ocr_row([]))
    assert row["evaluation_status"] == "evaluated"
    assert row["cer_percent"] == 100
    assert row["deletions"] == 2


def test_no_text_records_false_output():
    row = ev.evaluate_one_image("a.png", "abc", "NO_TEXT", "", ocr_row([box(0, 0, 10, 10, "X")]))
    assert row["evaluation_status"] == "no_text_checked"
    assert row["ocr_has_text"] == "yes"


def test_sha256_mismatch_is_na():
    row = ev.evaluate_one_image("a.png", "abc", "CLEAR", "出口", ocr_row([], sha256="different"))
    assert row["evaluation_status"] == "na_sha256_mismatch"


def test_micro_and_macro_are_different():
    review_rows = [
        {"image_id": "a.png", "sha256": "abc", "review_status": "verified",
         "readability_status": "CLEAR", "final_ground_truth_text": "出"},
        {"image_id": "b.png", "sha256": "abc", "review_status": "verified",
         "readability_status": "CLEAR", "final_ground_truth_text": "一二三四五六七八九"},
        {"image_id": "c.png", "sha256": "abc", "review_status": "pending",
         "readability_status": "CLEAR", "final_ground_truth_text": "不算"},
    ]
    ocr_results = {
        "a.png": ocr_row([box(0, 0, 10, 10, "入")]),                 # CER 100%
        "b.png": ocr_row([box(0, 0, 10, 10, "一二三四五六七八九")]),  # CER 0%
        "c.png": ocr_row([]),
    }
    rows = ev.evaluate_rows(review_rows, ocr_results, "verified", "RUN_TEST")
    assert len(rows) == 2   # pending 不進正式評估
    summary = ev.build_dataset_summary("RUN_TEST", 3, ocr_results, review_rows, rows)
    values = {item["item"]: item["value"] for item in summary}
    assert values["micro_cer_percent"] == pytest.approx(10.0)   # 1 / 10
    assert values["macro_cer_percent"] == pytest.approx(50.0)   # (100 + 0) / 2
    assert values["valid_evaluation_image_count"] == 2
    assert values["sum_N"] == 10


def test_summary_ratios_are_na_without_verified_data():
    summary = ev.build_dataset_summary("RUN_TEST", 5, {}, [], [])
    values = {item["item"]: item["value"] for item in summary}
    assert values["micro_cer_percent"] is None
    assert values["readability_CLEAR_ratio_percent"] is None
    assert values["reviewed_ratio_percent"] == 0


# ============================================================
# PROGRESS.md D31：? 與 * 的防呆
# ============================================================

def test_markers_are_detected_after_nfkc():
    assert ev.has_unknown_length_marker("中央路*")
    assert ev.has_unknown_length_marker("中央路＊")          # 全形經 NFKC 變成 *
    assert not ev.has_unknown_length_marker("禁止15噸以上大??左轉")
    assert ev.has_uncertain_marker("三? Sanyi")
    assert ev.has_uncertain_marker("三？")                    # 全形問號
    assert not ev.has_uncertain_marker("工區速限")
    assert not ev.has_uncertain_marker("")


def test_clear_with_star_or_question_is_not_evaluated():
    for ground_truth in ["中央路*", "三?路", "富國路F＊"]:
        row = ev.evaluate_one_image("a.png", "abc", "CLEAR", ground_truth,
                                    ocr_row([box(0, 0, 10, 10, "中央路")]))
        assert row["evaluation_status"] == "na_invalid_ground_truth"
        assert row.get("n_chars") is None            # * 沒有被當成字計入 N
        assert row.get("cer_percent") is None
        assert "D31" in row["na_reason"]


def test_ocr_failure_is_still_counted_before_marker_check():
    row = ev.evaluate_one_image("a.png", "abc", "CLEAR", "中央路*", ocr_row([], status="failed"))
    assert row["evaluation_status"] == "na_ocr_failed"


def test_partial_with_star_is_not_counted_and_summary_lists_invalid_clear():
    review_rows = [
        {"image_id": "a.png", "sha256": "abc", "review_status": "verified",
         "readability_status": "CLEAR", "final_ground_truth_text": "出口"},
        {"image_id": "b.png", "sha256": "abc", "review_status": "verified",
         "readability_status": "PARTIAL", "final_ground_truth_text": "中央路*"},
        {"image_id": "c.png", "sha256": "abc", "review_status": "verified",
         "readability_status": "CLEAR", "final_ground_truth_text": "新*"},
    ]
    ocr_results = {name: ocr_row([box(0, 0, 10, 10, "出口")]) for name in ["a.png", "b.png", "c.png"]}
    rows = ev.evaluate_rows(review_rows, ocr_results, "verified", "RUN_TEST")
    summary = ev.build_dataset_summary("RUN_TEST", 3, ocr_results, review_rows, rows)
    values = {item["item"]: item["value"] for item in summary}
    notes = {item["item"]: item["note"] for item in summary}
    assert values["valid_evaluation_image_count"] == 1
    assert values["sum_N"] == 2                      # 只有 a.png 的「出口」；* 不計入
    assert values["clear_invalid_ground_truth_count"] == 1
    assert "c.png" in notes["clear_invalid_ground_truth_count"]
