"""
correlation.py 的測試（Phase 3）：BH 校正、相關係數規則、樣本選擇、分組描述、圖表與階段入口。
全部使用合成資料，不讀 results/。
"""

import json

import numpy as np
import pytest
from scipy import stats

from config import settings
import correlation as co
import file_utils


def make_record(image_id, **values):
    """建立一列分析資料（沒指定的欄位用預設值）。"""
    record = {
        "image_id": image_id, "group_id": image_id, "readability_status": "CLEAR", "review_status": "verified",
        "roi_type": "SINGLE", "text_direction": "H", "roi_label_na_reason": "", "in_pilot": "no",
        "evaluation_status": "evaluated", "ocr_status": "success", "detected_region_count": 1.0,
        "rec_rotated_region_count": 0.0, "rotation_category": "not_rotated",
        "n_chars": 4.0, "substitutions": 0.0, "deletions": 0.0, "insertions": 0.0,
        "cer_percent": 0.0, "hit_rate_percent": 100.0, "exact_match": 1.0,
    }
    for key in list(co.ROI_COLUMNS) + list(co.IMAGE_COLUMNS) + ["detection_region_short_side"] + list(co.CHARACTER_COLUMNS):
        record[key] = None
    record.update(values)
    return record


# ============================================================
# BH 校正
# ============================================================

def test_benjamini_hochberg_known_values():
    # 排序後：0.005×4/1 = 0.02、0.01×4/2 = 0.02、0.03×4/3 = 0.04、0.04×4/4 = 0.04
    assert co.benjamini_hochberg([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.02, 0.04, 0.04, 0.02])
    # NA 不計入 m
    assert co.benjamini_hochberg([None, 0.5]) == [None, 0.5]
    # 累積最小值：0.9×2/1 = 1.8 → 取後面的 0.95；Q 不超過 1
    assert co.benjamini_hochberg([0.9, 0.95]) == pytest.approx([0.95, 0.95])
    assert co.benjamini_hochberg([]) == []


def test_benjamini_hochberg_matches_scipy():
    random_generator = np.random.default_rng(1)
    p_values = list(random_generator.uniform(0, 1, 11))
    expected = stats.false_discovery_control(p_values, method="bh")
    assert co.benjamini_hochberg(p_values) == pytest.approx(list(expected))


# ============================================================
# 相關係數規則
# ============================================================

def test_spearman_matches_scipy_and_is_exploratory_below_30():
    x_values = [3, 1, 4, 1.5, 5, 9, 2, 6, 5.5, 3.5]
    y_values = [10, 20, 5, 25, 30, 0, 22, 8, 12, 15]
    records = [make_record(f"s{i}.png", roi_sharpness=x, cer_percent=y)
               for i, (x, y) in enumerate(zip(x_values, y_values))]
    result = co.compute_correlation(records, "roi_sharpness", "cer_percent", "spearman")
    expected = stats.spearmanr(x_values, y_values)
    assert result["coefficient"] == pytest.approx(expected.statistic)
    assert result["raw_p"] == pytest.approx(expected.pvalue)
    assert result["n"] == 10 and result["group_count"] == 10
    assert result["result_label"] == co.LABEL_EXPLORATORY


def test_na_rules_small_n_and_no_variance():
    records = [make_record(f"s{i}.png", roi_sharpness=float(i), cer_percent=float(i)) for i in range(4)]
    result = co.compute_correlation(records, "roi_sharpness", "cer_percent", "spearman")
    assert result["coefficient"] is None and "N = 4 < 5" in result["na_reason"]

    records = [make_record(f"s{i}.png", roi_sharpness=1.0, cer_percent=float(i)) for i in range(6)]
    assert "X 沒有變異" in co.compute_correlation(records, "roi_sharpness", "cer_percent", "spearman")["na_reason"]

    records = [make_record(f"s{i}.png", roi_sharpness=float(i), cer_percent=0.0) for i in range(6)]
    assert "Y 沒有變異" in co.compute_correlation(records, "roi_sharpness", "cer_percent", "spearman")["na_reason"]

    # NA 的 X 不計入 N
    records = [make_record(f"s{i}.png", roi_sharpness=float(i) if i < 4 else None, cer_percent=float(i))
               for i in range(8)]
    assert co.compute_correlation(records, "roi_sharpness", "cer_percent", "spearman")["n"] == 4


def test_pilot_variables_are_descriptive_only():
    records = [make_record(f"s{i}.png", char_height_median=float(10 + i), cer_percent=float((i * 7) % 5))
               for i in range(9)]
    result = co.compute_correlation(records, "char_height_median", "cer_percent", "spearman", descriptive_only=True)
    assert result["coefficient"] is not None
    assert result["raw_p"] is None
    assert result["result_label"] == co.LABEL_DESCRIPTIVE_PILOT


def test_point_biserial_uses_exact_match():
    x_values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    exact = [0.0, 0.0, 1.0, 0.0, 1.0, 1.0]
    records = [make_record(f"s{i}.png", roi_sharpness=x, exact_match=y) for i, (x, y) in enumerate(zip(x_values, exact))]
    result = co.compute_correlation(records, "roi_sharpness", "exact_match", "point_biserial")
    assert result["coefficient"] == pytest.approx(stats.pointbiserialr(exact, x_values).statistic)


def test_main_family_bh_excludes_pilot_and_reports_conservative_bound():
    rows = []
    for x_key, p_value in zip(co.MAIN_FAMILY_X, [0.01, 0.02, 0.03, None, None, None]):
        coefficient = 0.5
        rows.append({"x": x_key, "raw_p": p_value, "coefficient": coefficient})
    co.apply_bh_to_family(rows, "main")
    assert [row["bh_family_size"] for row in rows[:3]] == [3, 3, 3]
    assert rows[0]["bh_q"] == pytest.approx(0.03)          # 0.01 × 3 / 1
    assert rows[3]["bh_q"] is None                         # Pilot：沒有 Q
    # 6 組、Pilot 的 P 以 1 代入：0.01 × 6 / 1 = 0.06（只會比 3 組時大）
    assert rows[0]["bh_q_if_6_tests"] == pytest.approx(0.06)
    assert all(row["bh_q_if_6_tests"] >= row["bh_q"] for row in rows[:3])


def test_interpretation_is_not_causal():
    text = co.build_interpretation("roi_sharpness", "cer_percent", "spearman", -0.3, 40, False)
    assert "CER 傾向較低" in text and "不代表因果" in text
    pilot_text = co.build_interpretation("char_height_median", "cer_percent", "spearman", 0.3, 9, True)
    assert "不可推論" in pilot_text


# ============================================================
# 樣本選擇與分組
# ============================================================

def sample_records():
    """各種情況各一張。"""
    return [
        make_record("clear_single.png"),
        make_record("clear_composite.png", roi_type="COMPOSITE"),
        make_record("partial_single.png", readability_status="PARTIAL", evaluation_status="na_partial"),
        make_record("clear_invalid_gt.png", evaluation_status="na_invalid_ground_truth"),
        make_record("clear_no_label.png", roi_type=None),
        make_record("pending.png", review_status="pending"),
        make_record("unreadable.png", readability_status="UNREADABLE", evaluation_status="na_unreadable"),
    ]


def test_analysis_b_sample_uses_single_for_main_and_composite_for_comparison():
    records = sample_records()
    single = [record["image_id"] for record in co.select_analysis_b_sample(records, co.SCOPE_SINGLE)]
    both = [record["image_id"] for record in co.select_analysis_b_sample(records, co.SCOPE_ALL)]
    assert single == ["clear_single.png"]
    assert both == ["clear_single.png", "clear_composite.png"]


def test_analysis_a_sample_includes_partial_and_unreadable():
    records = sample_records()
    ids = [record["image_id"] for record in co.select_analysis_a_sample(records, co.SCOPE_SINGLE)]
    assert ids == ["clear_single.png", "partial_single.png", "clear_invalid_gt.png", "unreadable.png"]


def test_count_groups_counts_na_separately():
    records = [make_record("a.png", group_id="g1"), make_record("b.png", group_id="g1"),
               make_record("c.png", group_id=None)]
    assert co.count_groups(records) == (1, 1)


def test_group_analysis_only_when_a_group_has_several_images():
    singletons = [make_record(f"s{i}.png") for i in range(6)]
    should_run, note, _ = co.group_analysis_status(singletons)
    assert not should_run and "每個 group 只有 1 張" in note

    grouped = singletons + [make_record("extra.png", group_id="s0.png")]
    should_run, _, multi = co.group_analysis_status(grouped)
    assert should_run and multi == ["s0.png"]

    medians = co.build_group_median_records(
        [make_record("a.png", group_id="g", cer_percent=10.0), make_record("b.png", group_id="g", cer_percent=30.0)],
        ["cer_percent"])
    assert medians == [{"group_id": "g", "image_id": "g", "cer_percent": 20.0}]


def test_classify_rotation():
    assert co.classify_rotation(None) is None
    assert co.classify_rotation({"ocr_status": "failed"}) is None
    assert co.classify_rotation({"ocr_status": "success", "detected_region_count": "0",
                                 "rec_rotated_region_count": "0"}) == "no_regions"
    assert co.classify_rotation({"ocr_status": "success", "detected_region_count": "3",
                                 "rec_rotated_region_count": "1"}) == "rotated"
    assert co.classify_rotation({"ocr_status": "success", "detected_region_count": "3",
                                 "rec_rotated_region_count": "0"}) == "not_rotated"
    assert co.classify_rotation({"ocr_status": "success", "detected_region_count": "3",
                                 "rec_rotated_region_count": "NA"}) is None


def test_describe_cer_micro_and_macro():
    records = [make_record("a.png", n_chars=1.0, substitutions=1.0, cer_percent=100.0),
               make_record("b.png", n_chars=9.0, cer_percent=0.0)]
    described = co.describe_cer(records)
    assert described["macro_cer"] == pytest.approx(50.0)
    assert described["micro_cer"] == pytest.approx(10.0)    # 1 / 10
    assert described["sum_n"] == 10
    assert described["q1"] == pytest.approx(25.0) and described["q3"] == pytest.approx(75.0)


def test_cer_by_group_has_direction_rotation_and_composite_rows():
    records = [make_record("h.png", text_direction="H", cer_percent=10.0, substitutions=1.0, n_chars=10.0),
               make_record("v.png", text_direction="V", rotation_category="rotated", cer_percent=20.0,
                           substitutions=2.0, n_chars=10.0),
               make_record("c.png", roi_type="COMPOSITE", cer_percent=50.0, substitutions=5.0, n_chars=10.0)]
    rows = co.run_cer_by_group(records, "RUN_TEST")
    by_key = {(row["sample_scope"], row["grouping"], row["group_value"]): row for row in rows}
    assert by_key[(co.SCOPE_SINGLE, "all", "all")]["n"] == 2
    assert by_key[(co.SCOPE_SINGLE, "text_direction", "V")]["cer_median"] == 20.0
    assert by_key[(co.SCOPE_SINGLE, "rotation", "rotated")]["n"] == 1
    assert by_key[(co.SCOPE_SINGLE, "direction_rotation", "V／rotated")]["n"] == 1
    assert by_key[(co.SCOPE_ALL, "roi_type", "COMPOSITE")]["n"] == 1
    assert "D32" in by_key[(co.SCOPE_ALL, "roi_type", "COMPOSITE")]["note"]
    assert (co.SCOPE_SINGLE, "roi_type", "COMPOSITE") not in by_key


def test_unrotated_short_vertical_regions():
    records = [make_record("v.png", text_direction="V", cer_percent=50.0),
               make_record("h.png", text_direction="H")]
    square = [[0, 0], [20, 0], [20, 20], [0, 20]]
    tall = [[0, 0], [20, 0], [20, 60], [0, 60]]
    ocr_by_id = {
        "v.png": {"ocr_status": "success", "regions": [
            {"text": "減", "polygon": square, "rotated_before_rec": False},       # 列出
            {"text": "前方道路", "polygon": tall, "rotated_before_rec": True},    # 字數多、有旋轉
            {"text": "小心", "polygon": tall, "rotated_before_rec": True},        # 有旋轉
            {"text": " ", "polygon": square, "rotated_before_rec": False},        # 空字串
        ]},
        "h.png": {"ocr_status": "success", "regions": [
            {"text": "路", "polygon": square, "rotated_before_rec": False}]},     # 橫書，不列
    }
    rows = co.find_unrotated_short_vertical_regions(records, ocr_by_id, "RUN_TEST")
    assert len(rows) == 1
    assert rows[0]["region_text"] == "減" and rows[0]["height_to_width_ratio"] == pytest.approx(1.0)
    assert rows[0]["in_analysis_b_single"] == "yes"


def test_analysis_a_marks_pilot_and_small_samples():
    records = [make_record(f"c{i}.png", roi_sharpness=float(i), in_pilot="yes" if i < 2 else "no",
                           char_all_boxes_height_median=float(10 + i) if i < 2 else None) for i in range(6)]
    records.append(make_record("u.png", readability_status="UNREADABLE", evaluation_status="na_unreadable",
                               roi_sharpness=3.0))
    rows = co.run_analysis_a(records, "RUN_TEST")
    by_key = {(row["sample_scope"], row["metric"], row["readability_status"]): row for row in rows}
    clear_sharpness = by_key[(co.SCOPE_SINGLE, "roi_sharpness", "CLEAR")]
    assert clear_sharpness["n"] == 6 and clear_sharpness["median"] == pytest.approx(2.5)
    pilot_row = by_key[(co.SCOPE_SINGLE, "char_all_boxes_height_median", "CLEAR")]
    assert pilot_row["n"] == 2 and pilot_row["na_count"] == 0 and "Pilot" in pilot_row["note"]
    assert "樣本極少" in by_key[(co.SCOPE_SINGLE, "roi_sharpness", "UNREADABLE")]["note"]


# ============================================================
# 階段入口（暫存檔案）
# ============================================================

def test_run_correlation_end_to_end(tmp_path, monkeypatch):
    import character_stats
    import image_metrics
    import ocr_engine
    import ocr_evaluation
    import roi_analysis

    paths = {name: tmp_path / f"{name}.csv" for name in
             ["review", "evaluation", "roi", "metrics", "manifest", "character", "ocr"]}
    monkeypatch.setattr(settings, "IMAGE_REVIEW_CSV", paths["review"])
    monkeypatch.setattr(settings, "IMAGE_MANIFEST_CSV", paths["manifest"])
    monkeypatch.setattr(settings, "CHARTS_DIR", tmp_path / "charts")
    monkeypatch.setattr(ocr_evaluation, "OCR_EVALUATION_VERIFIED_CSV", paths["evaluation"])
    monkeypatch.setattr(roi_analysis, "ROI_METRICS_CSV", paths["roi"])
    monkeypatch.setattr(image_metrics, "IMAGE_METRICS_CSV", paths["metrics"])
    monkeypatch.setattr(character_stats, "CHARACTER_STATS_CSV", paths["character"])
    monkeypatch.setattr(ocr_engine, "OCR_RESULTS_CSV", paths["ocr"])
    for name in ["ANALYSIS_DATASET_CSV", "ANALYSIS_A_CSV", "CORRELATION_RESULTS_CSV", "CER_BY_GROUP_CSV",
                 "UNROTATED_SHORT_VERTICAL_CSV", "DETECTION_FAILURE_CSV", "POWER_REFERENCE_CSV"]:
        monkeypatch.setattr(co, name, tmp_path / f"{name}.csv")

    image_ids = [f"sign_{i}.png" for i in range(1, 9)]
    review, evaluation, roi, metrics, manifest, character, ocr = [], [], [], [], [], [], []
    for index, image_id in enumerate(image_ids):
        readability = "PARTIAL" if index == 7 else "CLEAR"
        review.append({"image_id": image_id, "review_status": "verified", "readability_status": readability})
        evaluation.append({"image_id": image_id, "evaluation_status": "evaluated" if readability == "CLEAR" else "na_partial",
                           "n_chars": 4, "substitutions": index % 3, "deletions": 0, "insertions": 0,
                           "cer_percent": (index % 3) * 25.0, "hit_rate_percent": 100 - (index % 3) * 25.0,
                           "exact_match": 1 if index % 3 == 0 else 0})
        if index == 2:
            # sign_3：偵測失敗（沒有任何文字區域）→ 4 個字全部漏掉
            evaluation[-1].update({"substitutions": 0, "deletions": 4, "cer_percent": 100.0,
                                   "hit_rate_percent": 0.0, "exact_match": 0})
        roi.append({"image_id": image_id, "status": "success", "roi_type": "COMPOSITE" if index == 6 else "SINGLE",
                    "text_direction": "V" if index % 2 else "H", "label_na_reason": "",
                    "sharpness_laplacian_var": 100.0 * (index + 1), "local_contrast_mean": 10.0 + index,
                    "noise_estimate": 1.0 + (index * 3) % 5, "snr_db": 20.0 + index, "roi_height": 50 + 10 * index})
        metrics.append({"image_id": image_id, "status": "success", "sharpness_laplacian_var": 100.0 * (index + 1),
                        "tenengrad": 5.0 * index, "edge_density": 0.1 * index, "local_contrast_mean": 10.0 + index,
                        "noise_estimate": 1.0 + (index * 3) % 5, "snr_db": 20.0 + index,
                        "fft_high_frequency_ratio": 0.01 * index, "fft_spectral_centroid": 0.02 * index,
                        "brightness": 80.0 + (index * 7) % 11, "total_pixels": 1000 * (index + 1),
                        "width": 50 + 10 * index, "height": 40 + 5 * index})      # 短邊 40～75 px
        manifest.append({"image_id": image_id, "group_id": image_id})
        if index < 5:
            character.append({"image_id": image_id, "in_pilot": "yes", "chinese_only_height_median": 10 + index,
                              "chinese_only_height_min": 8 + index, "chinese_only_area_median": 100 + 10 * index,
                              "all_boxes_height_median": 10 + index})
        regions = [{"text": "減", "score": 0.9, "polygon": [[0, 0], [20, 0], [20, 20], [0, 20]],
                    "rotated_before_rec": False}]
        detected = 0 if index == 2 else 1
        ocr.append({"image_id": image_id, "ocr_status": "success", "detected_region_count": detected,
                    "rec_rotated_region_count": 0, "detection_region_short_side": 20 + index if detected else "NA",
                    "regions_json": json.dumps(regions if detected else [])})

    def write(path, rows):
        file_utils.write_csv_rows(path, list(rows[0].keys()), rows)

    for name, rows in [("review", review), ("evaluation", evaluation), ("roi", roi), ("metrics", metrics),
                       ("manifest", manifest), ("character", character), ("ocr", ocr)]:
        write(paths[name], rows)

    result = co.run_correlation("RUN_TEST")
    assert result["sample_sizes"]["analysis_b_SINGLE"] == 6        # 7 張 CLEAR − 1 張 COMPOSITE
    assert result["sample_sizes"]["analysis_b_SINGLE+COMPOSITE"] == 7
    assert result["group_analysis"][co.SCOPE_SINGLE].startswith("分析樣本中每個 group 只有 1 張")
    assert result["charts"] == len(co.ANALYSIS_A_METRICS) + len(co.MAIN_FAMILY_X) + len(co.CONFOUNDING_PAIRS) + 2
    assert result["unrotated_short_vertical_regions"] == 4         # 直書（index 1、3、5、7）各 1 個

    fieldnames, rows = file_utils.read_csv_rows(co.CORRELATION_RESULTS_CSV)
    assert fieldnames == co.CORRELATION_COLUMNS
    main_single = [row for row in rows if row["sample_scope"] == co.SCOPE_SINGLE and row["family"] == "main"]
    assert len(main_single) == 6
    pilot_rows = [row for row in main_single if row["x"] in co.PILOT_ONLY_VARIABLES]
    assert all(row["raw_p"] == "NA" and row["bh_q"] == "NA" for row in pilot_rows)
    assert all(row["result_label"] == co.LABEL_EXPLORATORY for row in main_single
               if row["x"] not in co.PILOT_ONLY_VARIABLES and row["coefficient"] != "NA")
    assert (tmp_path / "charts" / "analysis_b_roi_sharpness_vs_cer.png").exists()

    # 偵測失敗（SINGLE：index 0～5；sign_3 偵測失敗；短邊 < 64 是 index 0～4）
    _, detection = file_utils.read_csv_rows(co.DETECTION_FAILURE_CSV)
    by_key = {(row["sample_scope"], row["group_value"]): row for row in detection}
    whole = by_key[(co.SCOPE_SINGLE, "all")]
    assert (whole["n"], whole["detection_failure_count"], whole["failure_images"]) == ("6", "1", "sign_3.png")
    assert whole["failure_error_count"] == "4"
    assert by_key[(co.SCOPE_SINGLE, "<64")]["n"] == "5" and by_key[(co.SCOPE_SINGLE, "<64")]["detection_failure_count"] == "1"
    assert by_key[(co.SCOPE_SINGLE, ">=64")]["n"] == "1" and by_key[(co.SCOPE_SINGLE, ">=64")]["detection_failure_count"] == "0"
    _, power = file_utils.read_csv_rows(co.POWER_REFERENCE_CSV)
    assert [row["rho"] for row in power] == ["0.2", "0.3", "0.4", "0.5"] and power[0]["n"] == "6"

    # ---------- Phase 3 報告（讀上面產生的 CSV；自動框修正量檔不存在時照實說明） ----------
    import analysis_report
    import auto_box_review
    monkeypatch.setattr(auto_box_review, "AUTO_BOX_REVIEW_SUMMARY_CSV", tmp_path / "missing_summary.csv")
    readability_text = analysis_report.build_readability_report("RUN_TEST")
    assert "只做描述統計" in readability_text
    assert "| SINGLE | 6 | 1 | 0 | 7 |" in readability_text           # CLEAR 6、PARTIAL 1（COMPOSITE 不在 SINGLE）
    correlation_text = analysis_report.build_correlation_report("RUN_TEST")
    assert "描述性結果，不可推論" in correlation_text
    assert "排序差異會讓 COMPOSITE 的 CER 偏高" in correlation_text
    assert "沒有 auto_box_review_summary.csv" in correlation_text
    assert "未達顯著代表「本樣本未能偵測到」關係，不代表沒有關係" in correlation_text
    assert "檢定力不足" in correlation_text
    assert "與旋轉高度重疊，無法分開" in correlation_text
    assert "## 11. 偵測失敗" in correlation_text and "sign_3.png" in correlation_text
    assert "不可推論 OCR 特別不擅長小圖" in correlation_text
    assert "沒有偵測到文字區域）的 1 張中 1 張是短邊 < 64 px" in correlation_text   # 全部圖片：只有 sign_3 失敗，短邊 50


def test_detection_failure_row_splits_errors_and_excludes_failures():
    records = [make_record("fail.png", detection_failure="yes", n_chars=4.0, deletions=4.0, cer_percent=100.0),
               make_record("ok.png", detection_failure="no", n_chars=6.0, substitutions=3.0, cer_percent=50.0),
               make_record("good.png", detection_failure="no", n_chars=10.0, cer_percent=0.0)]
    row = co.build_detection_failure_row("RUN_TEST", co.SCOPE_SINGLE, "all", "all", "整個樣本", records)
    assert (row["detection_failure_count"], row["other_count"]) == (1, 2)
    assert row["detection_failure_percent"] == pytest.approx(100 / 3)
    assert (row["failure_error_count"], row["other_error_count"]) == (4, 3)
    assert row["failure_error_share_percent"] == pytest.approx(4 / 7 * 100)
    assert row["micro_cer_all"] == pytest.approx(7 / 20 * 100)
    assert row["micro_cer_excluding_failure"] == pytest.approx(3 / 16 * 100)
    assert row["macro_cer_excluding_failure"] == pytest.approx(25.0)


def test_power_reference_values():
    # ρ = 0.3、N = 40：近似 0.453（開發時雙變量常態模擬 4000 次約 0.468）
    assert co.approximate_spearman_power(0.3, 40) == pytest.approx(0.453, abs=0.005)
    assert co.approximate_spearman_power(0.3, 80) > co.approximate_spearman_power(0.3, 40)
    assert co.approximate_spearman_power(0.3, 3) is None
    assert co.required_sample_size(0.3) == 89
    assert co.approximate_spearman_power(0.3, co.required_sample_size(0.3)) >= 0.8


def test_analysis_reports_say_when_correlation_has_not_run(tmp_path, monkeypatch):
    import analysis_report
    for name in ["ANALYSIS_DATASET_CSV", "ANALYSIS_A_CSV", "CORRELATION_RESULTS_CSV"]:
        monkeypatch.setattr(co, name, tmp_path / f"{name}.csv")
    assert "請先執行 `--stage correlation`" in analysis_report.build_readability_report("RUN_TEST")
    assert "請先執行 `--stage correlation`" in analysis_report.build_correlation_report("RUN_TEST")
