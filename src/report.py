"""
報告（FINAL_DEV_PROMPT.md 第 11 節）。

輸出：
    results/reports/per_image/<image_id>.md：每張圖片的指標數值、人話解釋、OCR 與評估結果
    results/reports/dataset_summary.md：整體結果、NA 統計、限制與注意事項

readability_analysis.md、correlation_analysis.md（Phase 3）由 analysis_report.py 產生，
在 run_report() 最後一起寫出。
報告中所有 NA 都要說明原因。
"""

import statistics

from config import settings
import character_stats
import file_utils
import image_metrics
import ocr_engine
import ocr_evaluation
import roi_analysis


PER_IMAGE_SKIP_COLUMNS = ["run_id", "computed_in_run_id", "image_id", "sha256",
                          "status", "error_message", "na_reasons"]


def read_rows_by_image_id(csv_path):
    """
    讀取 CSV 並整理成 image_id → 列。

    輸入：
        csv_path：CSV 路徑
    輸出：
        dict
    """
    _, rows = file_utils.read_csv_rows(csv_path)
    result = {}
    for row in rows:
        result[row.get("image_id", "")] = row
    return result


def markdown_escape(text):
    """
    避免表格中的 | 和換行破壞 Markdown 表格。

    輸入：
        text：字串
    輸出：
        字串
    """
    if text is None:
        return ""
    return str(text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def display_value(value, digits=4):
    """
    顯示用的數值格式：整數維持整數，小數取固定位數，NA 維持 NA。

    輸入：
        value：CSV 讀到的文字
        digits：小數位數
    輸出：
        字串
    """
    if value is None or value == "":
        return settings.NA_VALUE
    text = str(value)
    if text in (settings.NA_VALUE, "yes", "no"):
        return text
    try:
        number = float(text)
    except ValueError:
        return text
    if number == int(number) and "." not in text:
        return text
    return file_utils.format_number(number, digits)


def build_metric_table(metric_names, metrics_row, definitions):
    """
    產生指標表格（指標、中文名稱、數值、單位、人話解釋）。

    輸入：
        metric_names：要列出的指標名稱
        metrics_row：image_metrics.csv 的一列
        definitions：指標說明 dict
    輸出：
        list of 字串（Markdown 行）
    """
    lines = ["| 指標 | 中文名稱 | 數值 | 單位 | 人話解釋 |", "|---|---|---|---|---|"]
    for name in metric_names:
        definition = definitions.get(name, {})
        lines.append(
            f"| `{name}` | {markdown_escape(definition.get('chinese_name', ''))} | "
            f"{display_value(metrics_row.get(name))} | {markdown_escape(definition.get('unit', ''))} | "
            f"{markdown_escape(definition.get('plain_explanation', ''))} |"
        )
    return lines


def build_per_image_report(image_id, metrics_row, ocr_row, review_row, evaluation_row, definitions,
                           roi_row=None, character_row=None):
    """
    產生一張圖片的報告內容。

    輸入：
        image_id：圖片 ID
        metrics_row、ocr_row、review_row、evaluation_row、roi_row、character_row：
            各 CSV 中這張圖片的列（沒有時為 None）
        definitions：指標說明 dict
    輸出：
        Markdown 文字
    """
    lines = [f"# {image_id}", ""]

    # ---------- 影像品質 ----------
    lines.append("## 1. 影像品質（全圖）")
    lines.append("")
    if metrics_row is None or metrics_row.get("status") != "success":
        reason = "沒有影像指標結果（請先執行 --stage image_analysis）"
        if metrics_row is not None:
            reason = f"影像分析失敗：{metrics_row.get('error_message', '')}"
        lines.append(f"全部指標為 NA。原因：{reason}")
    else:
        lines.append(f"- SHA256：`{metrics_row.get('sha256')}`")
        lines.append(f"- 產生於 Run ID：{metrics_row.get('computed_in_run_id')}")
        lines.append("")
        lines.append("### 基本資訊")
        lines.append("")
        lines.extend(build_metric_table(image_metrics.BASIC_INFO_COLUMNS, metrics_row, definitions))
        lines.append("")
        lines.append("### 品質指標")
        lines.append("")
        lines.append("本專案的 ROI 等於整張裁切圖，所以這裡的數值同時就是 ROI 指標（見 docs/PROGRESS.md）。"
                     "數值沒有「好／壞」門檻，只用來和其他圖片比較。")
        lines.append("")
        lines.extend(build_metric_table(image_metrics.QUALITY_METRIC_COLUMNS, metrics_row, definitions))
        lines.append("")
        na_reasons = metrics_row.get("na_reasons", "")
        if na_reasons:
            lines.append(f"**NA 原因**：{markdown_escape(na_reasons)}")
        else:
            lines.append("**NA 原因**：本圖片沒有 NA 的品質指標。")
    lines.append("")

    # ---------- OCR ----------
    lines.append("## 2. OCR 結果（PP-OCRv5 Mobile，CPU）")
    lines.append("")
    if ocr_row is None:
        lines.append("沒有 OCR 結果（請先執行 --stage ocr）。")
    elif ocr_row.get("ocr_status") != "success":
        lines.append(f"OCR 執行失敗（例外）：{markdown_escape(ocr_row.get('error_message', ''))}")
    else:
        regions = ocr_row.get("regions", [])
        sorted_text = ocr_evaluation.join_region_texts(regions)
        lines.append(f"- OCR 文字（由上到下、同一行由左到右串接）：{markdown_escape(sorted_text) or '（沒有輸出文字）'}")
        lines.append(f"- 文字區域數：{ocr_row.get('region_count')}（其中文字為空字串：{ocr_row.get('empty_text_region_count')}）")
        lines.append(f"- 平均 region confidence：{display_value(ocr_row.get('average_confidence'))}"
                     "（Confidence 不等於正確率，也不是每個字的信心分數）")
        lines.append(f"- OCR 時間：{display_value(ocr_row.get('ocr_time_seconds'))} 秒（只計 predict，不含模型載入與 warm-up）")
        padded_text = "沒有補邊"
        if ocr_row.get("det_padded") == "yes":
            padded_text = (f"縮放前先補黑邊到 {ocr_row.get('det_padded_width')}×"
                           f"{ocr_row.get('det_padded_height')} px（PaddleX：高 + 寬 < 64 px 時會補邊）")
        lines.append(f"- 偵測模型輸入（從 PaddleX 執行流程記錄）：原圖 {ocr_row.get('det_original_width')}×"
                     f"{ocr_row.get('det_original_height')} px → 實際輸入 {ocr_row.get('det_input_width')}×"
                     f"{ocr_row.get('det_input_height')} px；放大倍率（短邊方向）"
                     f"{display_value(ocr_row.get('det_scale_factor'))}（高 {display_value(ocr_row.get('det_scale_factor_h'))}、"
                     f"寬 {display_value(ocr_row.get('det_scale_factor_w'))}）；{padded_text}")
        lines.append(f"- Detection Region Height（偵測區域高度，估計值）中位數／最小／最大："
                     f"{display_value(ocr_row.get('detection_region_height_median'), 1)}／"
                     f"{display_value(ocr_row.get('detection_region_height_min'), 1)}／"
                     f"{display_value(ocr_row.get('detection_region_height_max'), 1)} px")
        lines.append(f"- Detection Region Short Side（每個偵測框的短邊，取中位數；橫書 ≈ 字高、直書 ≈ 字寬）："
                     f"{display_value(ocr_row.get('detection_region_short_side'), 1)} px")
        lines.append(f"- 辨識前被旋轉 90 度的區域數（從 PaddleX 執行流程記錄）："
                     f"{display_value(ocr_row.get('rec_rotated_region_count'), 0)}")
        lines.append(f"- Detection Region Area 中位數／最大："
                     f"{display_value(ocr_row.get('detection_region_area_median'), 1)}／"
                     f"{display_value(ocr_row.get('detection_region_area_max'), 1)} px²")
        if ocr_row.get("region_size_na_reason"):
            lines.append(f"- 尺寸 NA 原因：{ocr_row.get('region_size_na_reason')}")
        lines.append("- 注意：偵測框經過 unclip 擴張（unclip_ratio = 1.5），偵測區域高度不是字高。")
        if len(regions) > 0:
            lines.append("")
            lines.append("| 閱讀順序 | 文字 | Region Confidence | 偵測區域高度（px） |")
            lines.append("|---|---|---|---|")
            for order, region in enumerate(ocr_evaluation.sort_regions(regions), start=1):
                size = ocr_engine.compute_region_size(region["polygon"])
                region_text = markdown_escape(region["text"])
                if region["text"].strip() == "":
                    region_text = "（空字串：模型偵測到區域但沒有辨識出文字）"
                lines.append(f"| {order} | {region_text} | "
                             f"{file_utils.format_number(region['score'])} | "
                             f"{file_utils.format_number(size['height'], 1)} |")
    lines.append("")

    # ---------- Ground Truth 與評估 ----------
    lines.append("## 3. Ground Truth 與正式評估")
    lines.append("")
    if review_row is None:
        lines.append("image_review.csv 中沒有這張圖片（請先執行 --stage ground_truth）。")
    else:
        lines.append(f"- 審核狀態（review_status）：{review_row.get('review_status') or '（空白）'}")
        lines.append(f"- 可讀性分類（readability_status）：{review_row.get('readability_status') or '（尚未填寫）'}")
        lines.append(f"- 圖片檔案狀態（file_status）：{review_row.get('file_status')}")
        if review_row.get("review_status") != "verified":
            lines.append("- 尚未經人工確認（不是 verified），所以沒有正式評估；CER 等指標為 NA。")
        if evaluation_row is not None:
            lines.append(f"- Ground Truth：{markdown_escape(evaluation_row.get('ground_truth_raw')) or '（空白）'}")
            lines.append(f"- 評估狀態：{evaluation_row.get('evaluation_status')}")
            if evaluation_row.get("na_reason"):
                lines.append(f"- NA 原因：{markdown_escape(evaluation_row.get('na_reason'))}")
            lines.append(f"- N／S／D／I：{evaluation_row.get('n_chars')}／{evaluation_row.get('substitutions')}／"
                         f"{evaluation_row.get('deletions')}／{evaluation_row.get('insertions')}")
            lines.append(f"- CER：{display_value(evaluation_row.get('cer_percent'), 2)}%；"
                         f"Character Hit Rate：{display_value(evaluation_row.get('hit_rate_percent'), 2)}%；"
                         f"Exact Match：{evaluation_row.get('exact_match')}")
            if roi_row is not None and roi_row.get("roi_type") == "COMPOSITE":
                lines.append("- **COMPOSITE（多個路牌）**：Ground Truth 是「一塊路牌讀完再讀下一塊」，"
                             "OCR 文字是整張圖「由上到下、同一行由左到右」串接，排序規則不同，"
                             "CER 可能因此偏高（不一定是辨識錯誤）；分析 B 的主要分析不使用這張圖（PROGRESS.md D32）。")
        if review_row.get("human_notes"):
            lines.append(f"- 人工備註（human_notes）：{markdown_escape(review_row.get('human_notes'))}")
        if review_row.get("ai_generated_at"):
            lines.append(f"- AI Pseudo Ground Truth（未經人工確認）：{markdown_escape(review_row.get('ai_draft_text'))}")
        else:
            lines.append("- AI 草稿：沒有（VISION_API_MODE = off）")
    lines.append("")

    # ---------- ROI 與字元尺寸 ----------
    lines.append("## 4. ROI 與字元尺寸")
    lines.append("")
    lines.extend(build_roi_section(roi_row))
    lines.append("")
    lines.extend(build_character_section(character_row))
    lines.append("")
    return "\n".join(lines)


def build_roi_section(roi_row):
    """
    產生每張圖片報告中的 ROI 段落。

    輸入：
        roi_row：roi_metrics.csv 中這張圖片的列（沒有時為 None）
    輸出：
        list of 字串（Markdown 行）
    """
    lines = ["### ROI（sign_roi.csv）", ""]
    if roi_row is None:
        lines.append("沒有 ROI 結果（請先執行 --stage roi_analysis）。")
        return lines
    if roi_row.get("status") != "success":
        lines.append(f"ROI 分析失敗：{markdown_escape(roi_row.get('error_message', ''))}")
        return lines
    lines.append(f"- ROI 範圍：整張裁切圖（x {roi_row.get('roi_x_min')}～{roi_row.get('roi_x_max')}、"
                 f"y {roi_row.get('roi_y_min')}～{roi_row.get('roi_y_max')}，max 不含；"
                 f"{roi_row.get('roi_width')}×{roi_row.get('roi_height')} px）。ROI 指標 = 第 1 節的全圖品質指標。")
    lines.append(f"- 路牌類型（roi_type）：{display_value(roi_row.get('roi_type'))}")
    lines.append(f"- 文字方向（text_direction）：{display_value(roi_row.get('text_direction'))}")
    if roi_row.get("label_na_reason"):
        lines.append(f"- 標記 NA 原因：{markdown_escape(roi_row.get('label_na_reason'))}")
    return lines


def build_character_section(character_row):
    """
    產生每張圖片報告中的字元尺寸段落（人工字元框，只有 Pilot 圖片）。

    輸入：
        character_row：character_stats.csv 中這張圖片的列（沒有時為 None）
    輸出：
        list of 字串（Markdown 行）
    """
    lines = ["### 字元尺寸（人工字元框）", ""]
    if character_row is None:
        lines.append("這張圖片不在 Pilot 名單，也沒有字元框，所以沒有真實字高。")
        return lines

    lines.append("> Pilot 資料用於工具驗證與初步探索，**不代表整個資料集**；選樣時參考了 OCR 結果，也排除了字糊掉的圖。"
                 "字元尺寸與 CER／Hit Rate 的關係**只能描述，不可推論**（PROGRESS.md D15）。")
    lines.append("")
    lines.append(f"- verified 框 {character_row.get('verified_box_count')} 個（draft {character_row.get('draft_box_count')}、"
                 f"SHA256 不符 {character_row.get('stale_box_count')}、內容不合理 {character_row.get('invalid_box_count')}）；"
                 f"其中 `?` 框 {character_row.get('question_box_count')} 個、其他（未納入）{character_row.get('other_box_count')} 個")
    lines.append("")
    lines.append("| 組別 | 用途 | 框數 | 高 最小／中位數／平均／最大（px） | 寬 中位數／平均（px） | 面積 中位數／平均（px²） |")
    lines.append("|---|---|---|---|---|---|")
    purposes = {"chinese_only": "主要字元尺寸指標（分析 B）",
                "all_boxes": "中文字 + 數字 + ?（分析 A）",
                "digits": "數字（另外列出）"}
    for group in ["chinese_only", "all_boxes", "digits"]:
        lines.append(
            f"| `{group}` | {purposes[group]} | {character_row.get(f'{group}_count')} | "
            f"{display_value(character_row.get(f'{group}_height_min'), 2)}／"
            f"{display_value(character_row.get(f'{group}_height_median'), 2)}／"
            f"{display_value(character_row.get(f'{group}_height_mean'), 2)}／"
            f"{display_value(character_row.get(f'{group}_height_max'), 2)} | "
            f"{display_value(character_row.get(f'{group}_width_median'), 2)}／"
            f"{display_value(character_row.get(f'{group}_width_mean'), 2)} | "
            f"{display_value(character_row.get(f'{group}_area_median'), 2)}／"
            f"{display_value(character_row.get(f'{group}_area_mean'), 2)} |")
    lines.append("")
    lines.append("- 面積是框的面積（寬 × 高），不是筆畫實際佔用的像素數。")
    lines.append(f"- Character Box Coverage：{display_value(character_row.get('character_box_coverage_percent'), 2)}%"
                 f"（分子 {display_value(character_row.get('coverage_numerator'))} = 中文字 + 數字 + ? 框；"
                 f"分母 {display_value(character_row.get('coverage_denominator'))} = verified Ground Truth 中的中文字 "
                 f"{display_value(character_row.get('gt_chinese_count'))} + 數字 {display_value(character_row.get('gt_digit_count'))}"
                 f" + ? {display_value(character_row.get('gt_question_count'))}）")
    lines.append(f"- 假設：{character_stats.COVERAGE_QUESTION_ASSUMPTION}")
    if character_stats.is_coverage_over_100(character_row.get("character_box_coverage_percent")):
        lines.append(f"- **警告：Coverage > 100%，{character_stats.COVERAGE_OVER_100_MESSAGE}。**")
    if character_row.get("na_reason"):
        lines.append(f"- NA 原因：{markdown_escape(character_row.get('na_reason'))}")
    return lines


def summarize_metric_column(rows, column):
    """
    彙整一個指標在全部圖片的描述統計（只描述，不判斷好壞）。

    輸入：
        rows：image_metrics.csv 的列
        column：指標名稱
    輸出：
        dict：n、na、median、min、max
    """
    values = []
    na_count = 0
    for row in rows:
        if row.get("status") != "success":
            continue
        value = file_utils.parse_float(row.get(column))
        if value is None:
            na_count = na_count + 1
        else:
            values.append(value)
    if len(values) == 0:
        return {"n": 0, "na": na_count, "median": None, "min": None, "max": None}
    return {"n": len(values), "na": na_count, "median": statistics.median(values),
            "min": min(values), "max": max(values)}


def build_dataset_summary_report(run_id):
    """
    產生 results/reports/dataset_summary.md 的內容。

    輸入：
        run_id：Run ID
    輸出：
        Markdown 文字
    """
    definitions = image_metrics.get_metric_definition_map()
    _, metric_rows = file_utils.read_csv_rows(image_metrics.IMAGE_METRICS_CSV)
    _, summary_rows = file_utils.read_csv_rows(ocr_evaluation.DATASET_SUMMARY_CSV)
    _, ocr_rows = file_utils.read_csv_rows(ocr_engine.OCR_RESULTS_CSV)

    lines = ["# 資料集摘要", ""]
    lines.append(f"- 報告產生的 Run ID：{run_id}")
    lines.append("- 各數值來源的 Run ID 請看 results/csv/ 各檔案的 run_id、computed_in_run_id 欄位，"
                 "以及 results/run_info.txt。")
    lines.append("")

    # ---------- 正式評估摘要 ----------
    lines.append("## 1. OCR 與審核摘要（dataset_summary.csv）")
    lines.append("")
    if len(summary_rows) == 0:
        lines.append("尚未產生 dataset_summary.csv（請先執行 --stage evaluation）。")
    else:
        lines.append("| 項目 | 數值 | 說明 |")
        lines.append("|---|---|---|")
        for row in summary_rows:
            lines.append(f"| `{row['item']}` | {display_value(row['value'], 4)} | {markdown_escape(row['note'])} |")
    lines.append("")
    lines.append("NA 的原因：比例類項目在分母為 0 時（例如還沒有任何 verified 資料）填 NA，不填 0。")
    lines.append("")

    # ---------- OCR 失敗清單 ----------
    failed = []
    for row in ocr_rows:
        if row.get("ocr_status") != "success":
            failed.append(f"{row.get('image_id')}（{row.get('error_message')}）")
    lines.append("## 2. OCR 執行失敗的圖片")
    lines.append("")
    if len(failed) == 0:
        lines.append("沒有。")
    else:
        for item in failed:
            lines.append(f"- {markdown_escape(item)}")
    lines.append("")

    # ---------- 偵測模型輸入尺寸（研究條件） ----------
    lines.append("## 3. 偵測模型的輸入尺寸與放大倍率（研究條件）")
    lines.append("")
    scale_factors = []
    short_side_below_limit = 0
    padded_count = 0
    for row in ocr_rows:
        factor = file_utils.parse_float(row.get("det_scale_factor"))
        if factor is None:
            continue
        scale_factors.append(factor)
        original_height = file_utils.parse_float(row.get("det_original_height"))
        original_width = file_utils.parse_float(row.get("det_original_width"))
        if min(original_height, original_width) < settings.OCR_TEXT_DET_LIMIT_SIDE_LEN:
            short_side_below_limit = short_side_below_limit + 1
        if row.get("det_padded") == "yes":
            padded_count = padded_count + 1
    if len(scale_factors) == 0:
        lines.append("沒有偵測輸入尺寸紀錄（請先執行 --stage ocr）。")
    else:
        enlarged = len([f for f in scale_factors if f > 1])
        shrunk = len([f for f in scale_factors if f < 1])
        lines.append(f"- 有紀錄的圖片：{len(scale_factors)} 張")
        lines.append(f"- 原圖短邊 < {settings.OCR_TEXT_DET_LIMIT_SIDE_LEN} px：{short_side_below_limit} 張"
                     f"（limit_type = min，這些圖會被放大）")
        lines.append(f"- 縮放前先補黑邊：{padded_count} 張（PaddleX 在高 + 寬 < 64 px 時補邊）")
        lines.append(f"- det_scale_factor（短邊方向）> 1：{enlarged} 張；< 1：{shrunk} 張；"
                     f"= 1：{len(scale_factors) - enlarged - shrunk} 張")
        lines.append(f"- det_scale_factor 中位數 {file_utils.format_number(statistics.median(scale_factors))}，"
                     f"最小 {file_utils.format_number(min(scale_factors))}，最大 {file_utils.format_number(max(scale_factors))}")
        lines.append("- 短邊 ≥ 64 px 的圖也可能被縮小或放大，因為縮放後的寬、高會各自四捨五入到 32 的倍數。")
        lines.append("- 放大倍率是研究條件之一，可能和 OCR 表現有關（見 docs/METRICS.md）。")
    lines.append("")

    # ---------- 影像指標描述統計 ----------
    lines.append("## 4. 全圖影像指標的分布（描述統計，不代表好壞）")
    lines.append("")
    lines.append("| 指標 | 中文名稱 | 有效 N | NA 數 | 中位數 | 最小 | 最大 |")
    lines.append("|---|---|---|---|---|---|---|")
    for column in image_metrics.QUALITY_METRIC_COLUMNS:
        stats = summarize_metric_column(metric_rows, column)
        lines.append(f"| `{column}` | {definitions.get(column, {}).get('chinese_name', '')} | {stats['n']} | "
                     f"{stats['na']} | {file_utils.format_number(stats['median'])} | "
                     f"{file_utils.format_number(stats['min'])} | {file_utils.format_number(stats['max'])} |")
    lines.append("")

    # NA 原因彙整
    lines.append("### NA 原因彙整")
    lines.append("")
    na_count_by_reason = {}
    for row in metric_rows:
        text = row.get("na_reasons", "")
        if not text:
            continue
        for part in text.split(" | "):
            na_count_by_reason[part] = na_count_by_reason.get(part, 0) + 1
    if len(na_count_by_reason) == 0:
        lines.append("沒有 NA。")
    else:
        lines.append("| NA 的指標與原因 | 圖片數 |")
        lines.append("|---|---|")
        for reason in sorted(na_count_by_reason):
            lines.append(f"| {markdown_escape(reason)} | {na_count_by_reason[reason]} |")
    lines.append("")

    # ---------- ROI 標記與字元框 ----------
    lines.extend(build_roi_and_character_summary())

    # ---------- 限制 ----------
    lines.append("## 6. 限制與注意事項")
    lines.append("")
    lines.append("- **Pilot 字元框不代表整個資料集**：Pilot 選樣參考了 OCR 結果，也排除了字糊掉的圖；"
                 "字元尺寸與 CER／Hit Rate 的關係只能描述，不可推論（PROGRESS.md D15）。")
    lines.append("- **ROI 為整張裁切圖**：本資料是從影片截出的路牌裁切圖。ROI 一律等於整張圖，"
                 "含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。"
                 "部分圖片包含多個路牌（COMPOSITE），Phase 2 由使用者標記，主要分析只用 SINGLE。")
    lines.append("- **影像很小**：多張圖片短邊小於 32 px，這些圖片的 Local Contrast 與 FFT 指標填 NA。"
                 "PaddleOCR 偵測前會把短邊小於 64 px 的圖片放大到 64 px（text_det_limit_type = min），"
                 "這是模型內部的縮放，屬於研究條件的一部分，本專案沒有做任何額外的影像增強。")
    lines.append("- **Confidence 不等於 Accuracy**：平均 confidence 是各文字區域的平均，不是每個字的信心分數。")
    lines.append("- **偵測區域高度不是字高**：偵測框經過 unclip 擴張；真實字高只來自 Phase 2 的人工字元框。")
    lines.append("- **Noise Estimate 是高頻雜訊代理值**：文字邊緣也會進入高頻殘差，不是感測器雜訊。")
    lines.append("- **FFT 統計不是 MTF**：不同大小的影像頻率解析度不同，比較要謹慎。")
    lines.append("- **正式結果只使用 verified 的人工資料**；AI 草稿只能稱為 AI Pseudo Ground Truth，另外存檔。")
    lines.append("- **Hit Rate 不等於 1 − CER**：CER 還包含多出來的字，兩者高度相關，不能當成兩份獨立證據。")
    lines.append("- **Ground Truth 的 `?` 與 `*`**：`?` 是一個認不出的字，`*` 是字數不明的段落；`*` 不會被當成一般字元納入任何統計"
                 "（PROGRESS.md D31）。")
    lines.append("- **COMPOSITE 的 CER 會偏高**：COMPOSITE 的 Ground Truth 是一塊路牌讀完再讀下一塊，和程式的整張圖排序規則不同；"
                 "上面的 Micro／Macro CER 包含 COMPOSITE，分析 B 的主要分析只用 SINGLE（PROGRESS.md D32）。")
    lines.append("")
    lines.append("## 7. Phase 3 報告")
    lines.append("")
    lines.append("- [readability_analysis.md](readability_analysis.md)：分析 A（影像品質與人類可讀性，只描述）。")
    lines.append("- [correlation_analysis.md](correlation_analysis.md)：分析 B（影像品質、字元尺寸與 OCR 正確率）、"
                 "文字方向與旋轉的描述、Pilot 字元尺寸、自動字元框的修正量。")
    lines.append("")
    return "\n".join(lines)


def build_roi_and_character_summary():
    """
    產生資料集摘要中「ROI 標記與字元框」的段落。

    輸入：無（讀取 roi_metrics.csv 與 character_stats.csv）
    輸出：
        list of 字串（Markdown 行）
    """
    _, roi_rows = file_utils.read_csv_rows(roi_analysis.ROI_METRICS_CSV)
    _, character_rows = file_utils.read_csv_rows(character_stats.CHARACTER_STATS_CSV)

    lines = ["## 5. ROI 標記與字元框（Phase 2）", ""]
    if len(roi_rows) == 0:
        lines.append("- 沒有 roi_metrics.csv（請先執行 --stage roi_analysis）。")
    else:
        roi_type_counts = {}
        direction_counts = {}
        for row in roi_rows:
            roi_type = row.get("roi_type") or settings.NA_VALUE
            direction = row.get("text_direction") or settings.NA_VALUE
            roi_type_counts[roi_type] = roi_type_counts.get(roi_type, 0) + 1
            direction_counts[direction] = direction_counts.get(direction, 0) + 1
        lines.append(f"- roi_type：{roi_type_counts}（NA = 尚未填寫、值不正確或圖片改變過，原因見 roi_metrics.csv 的 label_na_reason）")
        lines.append(f"- text_direction：{direction_counts}")
        lines.append("- ROI = 整張裁切圖，所以 ROI 指標和全圖指標相同；ROI 指標的主要分析只用 SINGLE。")
    lines.append("")

    if len(character_rows) == 0:
        lines.append("- 沒有 character_stats.csv（請先執行 --stage evaluation）。")
    else:
        totals = {"verified_box_count": 0, "chinese_only_count": 0, "digits_count": 0,
                  "question_box_count": 0, "other_box_count": 0}
        images_with_boxes = 0
        images_with_coverage = 0
        over_100_images = []
        for row in character_rows:
            for name in totals:
                totals[name] = totals[name] + int(file_utils.parse_float(row.get(name)) or 0)
            if int(file_utils.parse_float(row.get("all_boxes_count")) or 0) > 0:
                images_with_boxes = images_with_boxes + 1
            if file_utils.parse_float(row.get("character_box_coverage_percent")) is not None:
                images_with_coverage = images_with_coverage + 1
            if character_stats.is_coverage_over_100(row.get("character_box_coverage_percent")):
                over_100_images.append(f"{row.get('image_id')}"
                                       f"（{display_value(row.get('character_box_coverage_percent'), 1)}%）")
        lines.append(f"- 字元框統計的圖片：{len(character_rows)} 張；有可用 verified 框的圖片 {images_with_boxes} 張；"
                     f"有 Coverage（有 verified Ground Truth）的圖片 {images_with_coverage} 張")
        lines.append(f"- verified 框 {totals['verified_box_count']} 個：中文字 {totals['chinese_only_count']}、"
                     f"數字 {totals['digits_count']}、? {totals['question_box_count']}、"
                     f"其他（未納入）{totals['other_box_count']}")
        lines.append("- 主要字元尺寸指標是 chinese_only（分析 B）；all_boxes（含 ?）給分析 A；數字另外列出（PROGRESS.md D22）。")
        lines.append(f"- Coverage 分母 = verified Ground Truth 的中文字 + 數字 + ?（PROGRESS.md D27）。假設：{character_stats.COVERAGE_QUESTION_ASSUMPTION}")
        if len(over_100_images) > 0:
            lines.append(f"- **警告：{len(over_100_images)} 張圖片的 Coverage > 100%，"
                         f"{character_stats.COVERAGE_OVER_100_MESSAGE}：**{'、'.join(over_100_images)}")
    lines.extend(build_auto_box_summary_lines())
    lines.append("")
    return lines


def build_auto_box_summary_lines():
    """
    資料集摘要中「自動字元框修正量」的簡短摘要（完整內容在 correlation_analysis.md 第 11 節）。

    輸入：無（讀取 auto_box_review_summary.csv）
    輸出：
        list of 字串（Markdown 行）
    """
    import auto_box_review
    _, summary_rows = file_utils.read_csv_rows(auto_box_review.AUTO_BOX_REVIEW_SUMMARY_CSV)
    if len(summary_rows) == 0:
        return ["- 沒有 auto_box_review_summary.csv（請先執行 --stage evaluation）。"]
    values = {}
    for row in summary_rows:
        values[(row["group"], row["item"])] = row["value"]
    return [
        f"- verified 框的來源：auto_draft {values.get(('verified_boxes', 'auto_draft_count'))} 個"
        f"（{display_value(values.get(('verified_boxes', 'auto_draft_percent')), 1)}%）、auto_edited "
        f"{values.get(('verified_boxes', 'auto_edited_count'))} 個（{display_value(values.get(('verified_boxes', 'auto_edited_percent')), 1)}%）、"
        f"manual {values.get(('verified_boxes', 'manual_count'))} 個（{display_value(values.get(('verified_boxes', 'manual_percent')), 1)}%）。",
        f"- 自動框的人工修正量（{values.get(('auto_all', 'box_count'))} 個有自動座標的 verified 框；最終 − 自動）："
        f"高度差平均 {display_value(values.get(('auto_all', 'height_diff_px_mean')), 2)} px、"
        f"寬度差平均 {display_value(values.get(('auto_all', 'width_diff_px_mean')), 2)} px、"
        f"IoU 中位數 {display_value(values.get(('auto_all', 'iou_median')), 3)}"
        f"（最小 {display_value(values.get(('auto_all', 'iou_min')), 3)}）。"
        "被使用者刪除的自動框不在統計中，詳見 correlation_analysis.md 第 11 節（D30）。",
        "- 檢查時間：使用者估計檢查自動框平均約 1 分鐘／張（**估計值**，未逐張計時；是檢查草稿的時間，"
        "不是從頭手動框選的時間，D33）。",
    ]


def run_report(run_id):
    """
    階段 report：產生每張圖片的報告與資料集摘要。

    輸入：
        run_id：Run ID
    輸出：
        dict：{"per_image_reports": 數量}
    """
    definitions = image_metrics.get_metric_definition_map()
    metrics_rows = read_rows_by_image_id(image_metrics.IMAGE_METRICS_CSV)
    ocr_rows = ocr_evaluation.load_ocr_results()   # 每列多一個 "regions"（已解析的文字區域）
    review_rows = read_rows_by_image_id(settings.IMAGE_REVIEW_CSV)
    evaluation_rows = read_rows_by_image_id(ocr_evaluation.OCR_EVALUATION_VERIFIED_CSV)
    roi_rows = read_rows_by_image_id(roi_analysis.ROI_METRICS_CSV)
    character_rows = read_rows_by_image_id(character_stats.CHARACTER_STATS_CSV)

    # 報告涵蓋：影像指標、OCR、審核資料中出現過的所有圖片
    image_ids = set(metrics_rows) | set(ocr_rows) | set(review_rows)
    image_ids.discard("")
    count = 0
    for image_id in sorted(image_ids):
        content = build_per_image_report(image_id, metrics_rows.get(image_id), ocr_rows.get(image_id),
                                         review_rows.get(image_id), evaluation_rows.get(image_id),
                                         definitions, roi_rows.get(image_id), character_rows.get(image_id))
        output_path = settings.PER_IMAGE_REPORTS_DIR / f"{image_id}.md"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as file:
            file.write(content)
        count = count + 1

    summary_path = settings.REPORTS_DIR / "dataset_summary.md"
    with open(summary_path, "w", encoding="utf-8") as file:
        file.write(build_dataset_summary_report(run_id))

    # Phase 3 的兩份整體報告（在這裡才 import，避免模組互相 import）
    import analysis_report
    analysis_paths = analysis_report.write_analysis_reports(run_id)

    print(f"[report] 每張圖片報告 {count} 份：{settings.PER_IMAGE_REPORTS_DIR}")
    print(f"[report] 資料集摘要：{summary_path}")
    for path in analysis_paths:
        print(f"[report] Phase 3 報告：{path}")
    return {"per_image_reports": count, "analysis_reports": len(analysis_paths)}
