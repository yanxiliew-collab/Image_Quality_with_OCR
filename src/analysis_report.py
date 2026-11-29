"""
Phase 3 報告（FINAL_DEV_PROMPT.md 第 11 節；由 report 階段呼叫）。

輸出：
    results/reports/readability_analysis.md   分析 A：影像品質與人類可讀性（只描述）
    results/reports/correlation_analysis.md   分析 B：影像品質、字元尺寸與 OCR 正確率，
                                               加上文字方向（D20）、辨識前旋轉（D23）、Pilot 字元尺寸（D15、D22、D27、D29）、
                                               自動字元框的修正量（D30、D33）

報告只讀 correlation、evaluation 階段輸出的 CSV，不重新計算統計值。
報告中所有 NA 都要說明原因；相關不寫成因果。
"""

from config import settings
import auto_box_review
import character_stats
import correlation
import file_utils
import report


# 停止點 E 自動草稿產生的框數（來源：PROGRESS.md 停止點 E「合計：產生 11 張、71 個框」）。
# 被使用者刪除的自動框不在 character_boxes.csv 裡，程式無法從 CSV 算出來，所以引用紀錄。
AUTO_DRAFT_BOXES_GENERATED_AT_STOP_E = 71

# 使用者估計的檢查時間（PROGRESS.md D33；未逐張計時，是估計值）
REVIEW_TIME_ESTIMATE_TEXT = ("使用者估計：檢查自動框平均約 1 分鐘／張（**估計值**，未逐張計時；"
                             "這是檢查與修正自動草稿的時間，**不是**從頭手動框選的時間）。"
                             "`pilot_images.csv` 的 `annotation_minutes` 維持空白（PROGRESS.md D33）。")

# 兩份報告「限制」段落共用的 group 說明。
# 文字相同的 5 張圖：使用者已在 image_manifest.csv 的 notes 註明「已確認為不同實體路牌」（commit b5b6338），
# 所以 group_id 各自獨立；分組一律由使用者手動填寫（D13），程式不合併。
GROUP_LIMITATION_TEXT = ("- **group**：同一塊路牌的多張圖片不是獨立樣本；分組由使用者手動填寫（D13），程式不會合併。"
                         "文字相同的 sign_24 與 sign_29，以及 sign_35、sign_58、sign_65，"
                         "使用者已確認為**不同實體路牌**（`image_manifest.csv` 的 notes），所以 group_id 各自獨立。")

PILOT_SELECTION_BIAS_LINES = [
    "- Pilot 不是隨機樣本：選樣時**參考了 OCR 結果**（刻意涵蓋 OCR 正確、有錯字、沒有輸出的圖），"
    "也**排除了字糊掉的圖**（sign_04、sign_19、sign_22）（PROGRESS.md D15）。",
    "- Ground Truth 含 `*`（字數不明的段落）的 5 張（sign_03、sign_10、sign_14、sign_16、sign_32）已移出 Pilot；"
    "剩下的 PARTIAL（sign_29、sign_15、sign_05）都是字數已知、只有個別字無法確定的圖（PROGRESS.md D29）。",
    "- 所以 Pilot 的字元尺寸與 CER／Hit Rate 的結果**只能描述，不可推論**：不寫顯著性，不寫成因果或一般趨勢。",
]


def read_rows(csv_path):
    """
    讀取 CSV 的列；檔案不存在時回傳空清單。

    輸入：
        csv_path：路徑
    輸出：
        list of dict
    """
    _, rows = file_utils.read_csv_rows(csv_path)
    return rows


def value(text, digits=4):
    """
    報告用的數值格式（沿用 report.display_value：NA 維持 NA）。

    輸入：
        text：CSV 讀到的文字
        digits：小數位數
    輸出：
        字串
    """
    return report.display_value(text, digits)


def scope_title(scope):
    """
    樣本範圍的標題文字。

    輸入：
        scope：SCOPE_SINGLE 或 SCOPE_ALL
    輸出：
        字串
    """
    return f"{scope}（{correlation.SCOPE_DESCRIPTIONS[scope]}）"


def chart_link(file_name, caption):
    """
    Markdown 圖片連結（報告在 results/reports/，圖表在 results/charts/）。

    輸入：
        file_name：圖表檔名
        caption：說明文字
    輸出：
        字串
    """
    return f"![{caption}](../charts/{file_name})"


# ============================================================
# 1. readability_analysis.md（分析 A）
# ============================================================

def build_sample_count_table(dataset_rows):
    """
    分析 A 的樣本數表（兩種樣本範圍 × 三個可讀性分類）。

    輸入：
        dataset_rows：analysis_dataset.csv 的列
    輸出：
        list of 字串
    """
    lines = ["| 樣本範圍 | CLEAR | PARTIAL | UNREADABLE | 合計 | 不同 group 數 | group_id 為 NA |",
             "|---|---|---|---|---|---|---|"]
    for scope in correlation.SAMPLE_SCOPES:
        counts = {}
        groups = set()
        group_na = 0
        total = 0
        for row in dataset_rows:
            if row["review_status"] != "verified":
                continue
            if row["readability_status"] not in correlation.READABILITY_FOR_ANALYSIS_A:
                continue
            if scope == correlation.SCOPE_SINGLE and row["roi_type"] != "SINGLE":
                continue
            if scope == correlation.SCOPE_ALL and row["roi_type"] not in ("SINGLE", "COMPOSITE"):
                continue
            counts[row["readability_status"]] = counts.get(row["readability_status"], 0) + 1
            total = total + 1
            if row["group_id"] in ("", settings.NA_VALUE):
                group_na = group_na + 1
            else:
                groups.add(row["group_id"])
        lines.append(f"| {scope} | {counts.get('CLEAR', 0)} | {counts.get('PARTIAL', 0)} | "
                     f"{counts.get('UNREADABLE', 0)} | {total} | {len(groups)} | {group_na} |")
    return lines


def build_analysis_a_metric_table(analysis_a_rows, scope, metric):
    """
    一個指標在三個可讀性分類的描述統計表。

    輸入：
        analysis_a_rows：analysis_a_readability.csv 的列
        scope：樣本範圍
        metric：指標
    輸出：
        list of 字串
    """
    lines = ["| 可讀性 | n | NA | group 數（NA） | Median | Q1 | Q3 | 最小 | 最大 | 備註 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for row in analysis_a_rows:
        if row["sample_scope"] != scope or row["metric"] != metric:
            continue
        lines.append(f"| {row['readability_status']} | {row['n']} | {row['na_count']} | "
                     f"{row['group_count']}（{row['group_na_count']}） | {value(row['median'], 2)} | "
                     f"{value(row['q1'], 2)} | {value(row['q3'], 2)} | {value(row['min'], 2)} | "
                     f"{value(row['max'], 2)} | {report.markdown_escape(row['note'])} |")
    return lines


def build_readability_report(run_id):
    """
    產生 readability_analysis.md 的內容（分析 A，規格 10.1）。

    輸入：
        run_id：Run ID
    輸出：
        Markdown 文字
    """
    dataset_rows = read_rows(correlation.ANALYSIS_DATASET_CSV)
    analysis_a_rows = read_rows(correlation.ANALYSIS_A_CSV)
    lines = ["# 分析 A：影像品質與人類可讀性", ""]
    lines.append(f"- 報告產生的 Run ID：{run_id}；統計值來自 `results/csv/analysis_a_readability.csv`"
                 f"（run_id 欄位是產生該 CSV 的 correlation 階段）。")
    lines.append("- **只做描述統計，不做顯著性檢定**（規格 10.1）。數值沒有「好／壞」門檻。")
    lines.append("- 分析單位是圖片；字元高度先彙整成每張圖片的中位數（character_stats.csv）。")
    lines.append("")
    if len(analysis_a_rows) == 0 or len(dataset_rows) == 0:
        lines.append("尚未產生分析 A 的結果（請先執行 `--stage correlation`）。")
        return "\n".join(lines)

    other_counts = {}
    for row in dataset_rows:
        if row["review_status"] == "verified" and row["readability_status"] in ("NO_TEXT", "NOT_A_SIGN"):
            other_counts[row["readability_status"]] = other_counts.get(row["readability_status"], 0) + 1
    lines.append("## 1. 樣本")
    lines.append("")
    lines.append("樣本：`review_status = verified`，且可讀性是 CLEAR、PARTIAL、UNREADABLE"
                 f"（不納入：NO_TEXT {other_counts.get('NO_TEXT', 0)} 張、NOT_A_SIGN {other_counts.get('NOT_A_SIGN', 0)} 張）。"
                 "ROI 指標的主要分析只用 `roi_type = SINGLE`；包含 COMPOSITE 的結果放在第 3 節作比較（規格第 10 節）。")
    lines.append("")
    lines.extend(build_sample_count_table(dataset_rows))
    lines.append("")
    composite_ids = [row["image_id"] for row in dataset_rows if row["roi_type"] == "COMPOSITE"]
    lines.append(f"- COMPOSITE {len(composite_ids)} 張：{'、'.join(composite_ids) if composite_ids else '沒有'}。"
                 "COMPOSITE 的 ROI（= 整張圖）包含路牌之間的背景，品質數值會受污染。")
    lines.append("- 「不同 group 數」小於圖片數，代表有同一塊路牌的多張圖片在同一分類（D13）。")
    lines.append("")

    lines.append("## 2. 主要結果（roi_type = SINGLE）")
    lines.append("")
    for metric in correlation.ANALYSIS_A_METRICS:
        lines.append(f"### {correlation.VARIABLE_LABELS[metric]}")
        lines.append("")
        if metric in correlation.PILOT_ONLY_VARIABLES:
            lines.append("> **只有 Pilot 圖片，描述性結果，不可推論。** 使用 all_boxes 組（中文字 + 數字 + `?` 框，D22）。"
                         "UNREADABLE 沒有 Pilot 圖片，所以 n = 0（NA）。")
            lines.append("")
        lines.extend(build_analysis_a_metric_table(analysis_a_rows, correlation.SCOPE_SINGLE, metric))
        lines.append("")
        lines.append(chart_link(f"analysis_a_{metric}.png", f"{metric} 盒鬚圖"))
        lines.append("")

    lines.append("## 3. 比較：包含 COMPOSITE")
    lines.append("")
    lines.append("| 指標 | 可讀性 | n | Median | Q1 | Q3 | 備註 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in analysis_a_rows:
        if row["sample_scope"] != correlation.SCOPE_ALL:
            continue
        lines.append(f"| `{row['metric']}` | {row['readability_status']} | {row['n']} | {value(row['median'], 2)} | "
                     f"{value(row['q1'], 2)} | {value(row['q3'], 2)} | {report.markdown_escape(row['note'])} |")
    lines.append("")

    lines.append("## 4. Pilot（字元高度）的選樣偏誤")
    lines.append("")
    lines.extend(PILOT_SELECTION_BIAS_LINES)
    lines.append("")

    lines.append("## 5. AI 分類的版本")
    lines.append("")
    lines.append("沒有。VISION_API_MODE = off，沒有 AI 可讀性分類（AI Pseudo Ground Truth）可以比較。")
    lines.append("")

    lines.append("## 6. 解讀時要注意")
    lines.append("")
    small_categories = []
    for row in analysis_a_rows:
        if row["metric"] == "roi_sharpness" and int(row["n"]) < correlation.MIN_SAMPLE_SIZE:
            small_categories.append(f"{row['sample_scope']} 的 {row['readability_status']}（n = {row['n']}）")
    small_text = ""
    if len(small_categories) > 0:
        small_text = "樣本極少的分類：" + "、".join(small_categories) + "，分布幾乎無法描述。"
    lines.append("- **只描述**：不同分類的中位數差異，不代表可讀性是由這個指標造成的。" + small_text)
    lines.append("- **ROI = 整張裁切圖**（含約 0～25% 背景，使用者目視估計；未使用多邊形遮罩）。ROI Height 就是圖片高度："
                 "直書路牌的圖通常比較高，所以 ROI Height 也反映版面方向（D20），不只是解析度。")
    lines.append("- **Sharpness 和圖片大小互相影響**：短邊 < 64 px 的小圖 Laplacian Variance 都偏高（PROGRESS.md 第 4 節），"
                 "看不清楚的小圖也可能有很高的 Sharpness。")
    lines.append("- **Noise Estimate 是高頻雜訊代理值**：文字邊緣也會進入高頻殘差，不是感測器雜訊。")
    lines.append("- **Local Contrast**：短邊 < 32 px 的圖片是 NA（D3），表中的 NA 欄位列出數量。")
    lines.append(GROUP_LIMITATION_TEXT)
    lines.append("")
    return "\n".join(lines)


# ============================================================
# 2. correlation_analysis.md（分析 B 與其他描述）
# ============================================================

def build_correlation_table(rows, include_conservative_q=False):
    """
    相關結果表。

    輸入：
        rows：correlation_results.csv 的列（同一個家族）
        include_conservative_q：是否加上「6 組保守上限」欄（主要家族）
    輸出：
        list of 字串
    """
    header = "| X | Y | 方法 | N | group 數（NA） | 係數 | Raw P | BH Q |"
    divider = "|---|---|---|---|---|---|---|---|"
    if include_conservative_q:
        header = header + " Q（6 組保守上限） |"
        divider = divider + "---|"
    header = header + " 方向 | 標示 | 說明 |"
    divider = divider + "---|---|---|"
    lines = [header, divider]
    for row in rows:
        explanation = row["interpretation"] if row["interpretation"] else row["na_reason"]
        if row["interpretation"] and row["na_reason"]:
            explanation = f"{row['interpretation']}（{row['na_reason']}）"
        line = (f"| {report.markdown_escape(row['x_label'])} | {report.markdown_escape(row['y_label'])} | "
                f"{correlation.METHOD_LABELS.get(row['method'], row['method'])} | {row['n']} | "
                f"{row['group_count']}（{row['group_na_count']}） | {value(row['coefficient'], 3)} | "
                f"{value(row['raw_p'], 4)} | {value(row['bh_q'], 4)} |")
        if include_conservative_q:
            line = line + f" {value(row['bh_q_if_6_tests'], 4)} |"
        line = line + (f" {value(row['direction'])} | {report.markdown_escape(row['result_label'])} | "
                       f"{report.markdown_escape(explanation)} |")
        lines.append(line)
    return lines


def select_rows(correlation_rows, scope, family, level="image"):
    """
    取出某範圍、某家族的相關結果列。

    輸入：
        correlation_rows：correlation_results.csv 的列
        scope、family、level：條件
    輸出：
        list of dict
    """
    selected = []
    for row in correlation_rows:
        if row["sample_scope"] == scope and row["family"] == family and row["analysis_level"] == level:
            selected.append(row)
    return selected


def build_cer_group_table(cer_rows, scope, grouping, dataset_rows=None, list_images_up_to=0):
    """
    CER 分組描述表（D20、D23、D32）。

    輸入：
        cer_rows：cer_by_group.csv 的列
        scope、grouping：條件
        dataset_rows：analysis_dataset.csv 的列（需要列出圖片名稱時使用）
        list_images_up_to：n ≤ 這個數字時列出圖片名稱（0 = 不列）
    輸出：
        list of 字串
    """
    header = "| 分組 | n | group 數（NA） | CER Median | Q1 | Q3 | 最小 | 最大 | Macro CER | Micro CER | ΣN | 備註 |"
    lines = [header, "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in cer_rows:
        if row["sample_scope"] != scope or row["grouping"] != grouping:
            continue
        note = row["note"]
        n = int(row["n"])
        if dataset_rows is not None and 0 < n <= list_images_up_to:
            names = list_images_in_group(dataset_rows, scope, grouping, row["group_value"])
            note = (note + "；" if note else "") + "圖片：" + "、".join(names)
        if n == 0:
            note = (note + "；" if note else "") + "沒有圖片，統計值為 NA"
        lines.append(f"| {report.markdown_escape(row['group_label'])} | {row['n']} | "
                     f"{row['group_count']}（{row['group_na_count']}） | {value(row['cer_median'], 2)} | "
                     f"{value(row['cer_q1'], 2)} | {value(row['cer_q3'], 2)} | {value(row['cer_min'], 2)} | "
                     f"{value(row['cer_max'], 2)} | {value(row['macro_cer'], 2)} | {value(row['micro_cer'], 2)} | "
                     f"{row['sum_n']} | {report.markdown_escape(note)} |")
    return lines


def is_in_analysis_b_sample(row, scope):
    """
    analysis_dataset.csv 的一列是否在分析 B 的樣本中（和 correlation.select_analysis_b_sample 相同條件）。

    輸入：
        row：analysis_dataset.csv 的一列（文字）
        scope：樣本範圍
    輸出：
        True／False
    """
    if row["review_status"] != "verified" or row["readability_status"] != "CLEAR":
        return False
    if row["evaluation_status"] != "evaluated":
        return False
    if scope == correlation.SCOPE_SINGLE:
        return row["roi_type"] == "SINGLE"
    return row["roi_type"] in ("SINGLE", "COMPOSITE")


def list_images_in_group(dataset_rows, scope, grouping, group_value):
    """
    列出某個 CER 分組中的圖片名稱（樣本很小時放進備註）。

    輸入：
        dataset_rows：analysis_dataset.csv 的列
        scope、grouping、group_value：條件
    輸出：
        list of 字串（含 CER）
    """
    names = []
    for row in dataset_rows:
        if not is_in_analysis_b_sample(row, scope):
            continue
        if grouping == "text_direction":
            matched = row["text_direction"] == group_value
        elif grouping == "rotation":
            matched = row["rotation_category"] == group_value
        elif grouping == "direction_rotation":
            matched = f"{row['text_direction']}／{row['rotation_category']}" == group_value
        elif grouping == "roi_type":
            matched = row["roi_type"] == group_value
        else:
            matched = True
        if matched:
            names.append(f"{row['image_id'].replace('.png', '')}（CER {value(row['cer_percent'], 1)}%）")
    return names


def describe_multi_image_groups(dataset_rows):
    """
    說明「包含 2 張以上圖片的 group」各有幾張在分析 B 的主要樣本中。

    輸入：
        dataset_rows：analysis_dataset.csv 的列
    輸出：
        list of 字串
    """
    members = {}
    for row in dataset_rows:
        if row["group_id"] in ("", settings.NA_VALUE):
            continue
        members.setdefault(row["group_id"], []).append(row)
    lines = []
    for group_id in sorted(members):
        rows = members[group_id]
        if len(rows) < 2:
            continue
        details = "、".join(f"{row['image_id']}（{row['readability_status']}"
                           f"{'，在主要樣本' if is_in_analysis_b_sample(row, correlation.SCOPE_SINGLE) else ''}）"
                           for row in rows)
        lines.append(f"- group `{group_id}`：{details}")
    if len(lines) == 0:
        return ["- 資料集中每個 group 都只有 1 張圖片。"]
    return ["", "包含 2 張以上圖片的 group（資料集全部）：", ""] + lines


def describe_rotation_direction_overlap(cer_rows):
    """
    用 cer_by_group.csv 的「文字方向 × 旋轉」列，說明兩者重疊多少（SINGLE）。

    輸入：
        cer_rows：cer_by_group.csv 的列
    輸出：
        字串
    """
    counts = {}
    for row in cer_rows:
        if row["sample_scope"] == correlation.SCOPE_SINGLE and row["grouping"] == "direction_rotation":
            counts[row["group_value"]] = int(row["n"])
    parts = []
    for category, label in [("rotated", "有旋轉區域"), ("not_rotated", "沒有旋轉區域")]:
        total = sum(counts.get(f"{direction}／{category}", 0) for direction in correlation.DIRECTION_ORDER)
        detail = "、".join(f"{direction} {counts.get(f'{direction}／{category}', 0)}"
                           for direction in correlation.DIRECTION_ORDER)
        parts.append(f"「{label}」{total} 張：{detail}")
    return "（SINGLE）" + "；".join(parts) + "。"


def build_pilot_table(dataset_rows, character_rows):
    """
    Pilot 每張圖片的字元尺寸與 OCR 結果（描述性）。

    輸入：
        dataset_rows：analysis_dataset.csv 的列
        character_rows：character_stats.csv 的列
    輸出：
        list of 字串
    """
    dataset_by_id = correlation.rows_by_image_id(dataset_rows)
    lines = ["| 圖片 | 可讀性 | 方向 | 中文字框數 | 中文字高 中位數／最小（px） | 中文字面積中位數（px²） | "
             "數字框數 | 數字高中位數（px） | `?` 框數 | all_boxes 高中位數（px） | Coverage | CER | 在分析 B 主要樣本 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in character_rows:
        if row.get("in_pilot") != "yes":
            continue
        data = dataset_by_id.get(row["image_id"], {})
        in_sample = "是" if data and is_in_analysis_b_sample(data, correlation.SCOPE_SINGLE) else "否"
        cer_text = value(data.get("cer_percent"), 2) if data else settings.NA_VALUE
        if data and data.get("readability_status") != "CLEAR":
            cer_text = f"NA（{data.get('readability_status')}，不計算）"
        lines.append(f"| {row['image_id']} | {data.get('readability_status', '')} | {data.get('text_direction', '')} | "
                     f"{row.get('chinese_only_count')} | {value(row.get('chinese_only_height_median'), 1)}／"
                     f"{value(row.get('chinese_only_height_min'), 1)} | {value(row.get('chinese_only_area_median'), 1)} | "
                     f"{row.get('digits_count')} | {value(row.get('digits_height_median'), 1)} | {row.get('question_box_count')} | "
                     f"{value(row.get('all_boxes_height_median'), 1)} | {value(row.get('character_box_coverage_percent'), 1)}% | "
                     f"{cer_text} | {in_sample} |")
    return lines


def build_auto_box_section(summary_rows):
    """
    自動字元框的人工修正量（D26、D30；METRICS.md 第 14 節）。

    輸入：
        summary_rows：auto_box_review_summary.csv 的列
    輸出：
        list of 字串
    """
    lines = ["## 13. 自動字元框的準確度：人工修正量（D30、D33）", ""]
    if len(summary_rows) == 0:
        lines.append("沒有 auto_box_review_summary.csv（請先執行 `--stage evaluation`）。")
        return lines
    values = {}
    for row in summary_rows:
        values[(row["group"], row["item"])] = row["value"]

    lines.append("**自動框的準確度以使用者檢查完成後的修正量為準（D30）**。修正量 = 最終 verified 座標 − 自動產生時的原始座標"
                 "（`auto_x_min` 等，使用者修改時不覆蓋）。")
    lines.append("")
    lines.append("### 13.1 verified 框的來源")
    lines.append("")
    lines.append("| 來源 | 框數 | 比例 |")
    lines.append("|---|---|---|")
    lines.append(f"| `auto_draft`（自動產生，使用者檢查後沒有修改） | {values.get(('verified_boxes', 'auto_draft_count'))} | "
                 f"{value(values.get(('verified_boxes', 'auto_draft_percent')), 1)}% |")
    lines.append(f"| `auto_edited`（自動產生，使用者調整過） | {values.get(('verified_boxes', 'auto_edited_count'))} | "
                 f"{value(values.get(('verified_boxes', 'auto_edited_percent')), 1)}% |")
    lines.append(f"| `manual`（手動框選） | {values.get(('verified_boxes', 'manual_count'))} | "
                 f"{value(values.get(('verified_boxes', 'manual_percent')), 1)}% |")
    lines.append(f"| 合計 | {values.get(('verified_boxes', 'total'))} | 100% |")
    lines.append("")
    auto_kept = int(file_utils.parse_float(values.get(("auto_all", "box_count"))) or 0)
    deleted_count = AUTO_DRAFT_BOXES_GENERATED_AT_STOP_E - auto_kept
    lines.append(f"- 停止點 E 自動產生 {AUTO_DRAFT_BOXES_GENERATED_AT_STOP_E} 個框（PROGRESS.md 停止點 E）；"
                 f"目前有自動座標的 verified 框 {auto_kept} 個，差 {deleted_count} 個：使用者**刪除後改成手動重框**的自動框"
                 "（依 PROGRESS.md「Phase 3 前的資料檢查」，是 sign_05 的 2 個）。**被刪掉的框不在下面的修正量統計中，"
                 "所以修正量統計偏樂觀**（最差的自動框沒有算進去）。")
    manual_counts = {}
    for row in read_rows(settings.CHARACTER_BOXES_CSV):
        if row.get("box_status") == "verified" and row.get("annotation_method") == "manual":
            manual_counts[row["image_id"]] = manual_counts.get(row["image_id"], 0) + 1
    manual_text = "、".join(f"{image_id} {count} 個" for image_id, count in manual_counts.items())
    lines.append(f"- `manual` 框：{manual_text or '沒有'}（sign_01 是自動草稿功能之前就手動框好的，C23）。")
    lines.append("- 「auto_edited」包含拖曳後又拖回原位的框（C24），所以座標沒變的框數（IoU = 1）可能比 auto_draft 多。")
    lines.append("")
    lines.append("### 13.2 修正量（最終 − 自動；px）")
    lines.append("")
    lines.append("| 統計 | 全部自動框 | normal | low_confidence |")
    lines.append("|---|---|---|---|")
    items = [("box_count", "框數", 0), ("unchanged_coordinate_count", "座標完全沒改（IoU = 1）", 0),
             ("height_diff_px_mean", "高度差 平均", 2), ("height_diff_px_median", "高度差 中位數", 2),
             ("height_diff_px_min", "高度差 最小", 0), ("height_diff_px_max", "高度差 最大", 0),
             ("abs_height_diff_px_mean", "高度差絕對值 平均", 2),
             ("width_diff_px_mean", "寬度差 平均", 2), ("width_diff_px_median", "寬度差 中位數", 2),
             ("width_diff_px_min", "寬度差 最小", 0), ("width_diff_px_max", "寬度差 最大", 0),
             ("abs_width_diff_px_mean", "寬度差絕對值 平均", 2),
             ("iou_mean", "IoU 平均", 3), ("iou_median", "IoU 中位數", 3), ("iou_min", "IoU 最小", 3),
             ("iou_max", "IoU 最大", 3)]
    for item, label, digits in items:
        lines.append(f"| {label} | {value(values.get(('auto_all', item)), digits)} | "
                     f"{value(values.get(('auto_normal', item)), digits)} | "
                     f"{value(values.get(('auto_low_confidence', item)), digits)} |")
    lines.append("")
    lines.append("- 高度差、寬度差 < 0 代表使用者把框改小（自動框偏大）；四條邊的位移見 `auto_box_review_summary.csv`。")
    lines.append(f"- low_confidence 是程式自己標記「切分不確定」的框。IoU 中位數：normal "
                 f"{value(values.get(('auto_normal', 'iou_median')), 3)}、low_confidence "
                 f"{value(values.get(('auto_low_confidence', 'iou_median')), 3)}（只是描述，框數少）。")
    lines.append("- **校準不是獨立驗證**：邊緣門檻 0.5（`AUTO_BOX_EDGE_FRACTION`）是用 sign_01 的 2 個手動框校準的（C30）。"
                 "sign_01 的框是 manual，本來就不在修正量統計中（D30）。")
    lines.append("- 字元尺寸統計只用使用者確認為 verified 的框；自動框只是草稿（D25）。修正量也反映「使用者是否接受草稿」，"
                 "使用者可能接受了 1 px 左右的差異，所以修正量 0 不等於自動框完全貼齊筆畫。")
    lines.append(f"- {REVIEW_TIME_ESTIMATE_TEXT}")
    lines.append("")
    return lines


def find_first(rows, **conditions):
    """
    找出第一個符合全部條件的列。

    輸入：
        rows：list of dict
        conditions：欄位名稱 = 值
    輸出：
        dict 或 None
    """
    for row in rows:
        matched = True
        for name, expected in conditions.items():
            if row.get(name) != expected:
                matched = False
        if matched:
            return row
    return None


def percent_text(text, digits=1):
    """
    百分比文字（NA 維持 NA）。

    輸入：
        text：CSV 讀到的數值文字
        digits：小數位數
    輸出：
        字串（有數值時加 %）
    """
    shown = value(text, digits)
    if shown == settings.NA_VALUE:
        return shown
    return shown + "%"


def build_conclusion_lines(dataset_rows, correlation_rows, cer_rows, detection_rows, power_rows):
    """
    correlation_analysis.md 的結論段落（只描述；數字全部從 CSV 讀出）。

    輸入：
        dataset_rows、correlation_rows、cer_rows、detection_rows、power_rows：各 CSV 的列
    輸出：
        list of 字串
    """
    single = correlation.SCOPE_SINGLE
    lines = ["## 1. 結論（只描述，不是因果）", ""]

    # ---------- 影像品質指標與 CER ----------
    main_rows = [row for row in select_rows(correlation_rows, single, "main")
                 if row["x"] not in correlation.PILOT_ONLY_VARIABLES and row["coefficient"] != settings.NA_VALUE]
    inferential_rows = [row for row in correlation_rows
                        if row["sample_scope"] == single and row["analysis_level"] == "image"
                        and row["family"] in ("main", "aux_hit_rate", "aux_pearson", "aux_point_biserial",
                                              "exploratory")
                        and row["raw_p"] != settings.NA_VALUE]
    power_row = find_first(power_rows, rho="0.3")
    if len(main_rows) > 0 and len(inferential_rows) > 0:
        coefficients = [float(row["coefficient"]) for row in main_rows]
        q_values = [float(row["bh_q"]) for row in main_rows if row["bh_q"] != settings.NA_VALUE]
        all_q = [float(row["bh_q"]) for row in inferential_rows if row["bh_q"] != settings.NA_VALUE]
        strongest = inferential_rows[0]
        for row in inferential_rows:
            if abs(float(row["coefficient"])) > abs(float(strongest["coefficient"])):
                strongest = row
        lines.append(f"1. **影像品質指標與 CER 的相關都很弱**：主要家族 3 組 ROI 指標的 Spearman ρ 介於 "
                     f"{min(coefficients):.3f}～{max(coefficients):.3f}，BH Q 介於 {min(q_values):.3f}～{max(q_values):.3f}；"
                     f"主要樣本所有家族（{len(inferential_rows)} 組）的 Q 最小 {min(all_q):.3f}，係數絕對值最大的是 "
                     f"{strongest['x_label']} × {strongest['y_label']}（{float(strongest['coefficient']):.3f}）。"
                     "都沒有達到常見參考值 0.05。")
        lines.append("   - **未達顯著代表「本樣本未能偵測到」關係，不代表沒有關係。**")
        if power_row is not None:
            lines.append(f"   - **檢定力不足**：N = {power_row['n']} 時，如果母體 Spearman ρ = 0.3，雙尾 α = 0.05 的近似檢定力只有 "
                         f"{float(power_row['approximate_power']):.2f}（還沒算 BH 校正，校正後更低）；要達到 0.8 約需 "
                         f"N ≈ {power_row['n_for_target_power']}。也就是說，即使真的有 ρ ≈ 0.3 的關係，"
                         "本樣本有一半以上的機會看不出來（`power_reference.csv`；Fisher z 近似，開發時用模擬確認過）。")
    lines.append("")

    # ---------- 文字方向 ----------
    h_row = find_first(cer_rows, sample_scope=single, grouping="text_direction", group_value="H")
    v_row = find_first(cer_rows, sample_scope=single, grouping="text_direction", group_value="V")
    h_plain = find_first(cer_rows, sample_scope=single, grouping="direction_rotation", group_value="H／not_rotated")
    v_rotated = find_first(cer_rows, sample_scope=single, grouping="direction_rotation", group_value="V／rotated")
    if h_row is not None and v_row is not None:
        lines.append(f"2. **文字方向是目前最明顯的差異，但與旋轉高度重疊，無法分開**：SINGLE 中 CER 中位數 H "
                     f"{percent_text(h_row['cer_median'])}（n = {h_row['n']}）、V {percent_text(v_row['cer_median'])}"
                     f"（n = {v_row['n']}）；Macro CER H {percent_text(h_row['macro_cer'])}、"
                     f"V {percent_text(v_row['macro_cer'])}。")
        overlap_text = "   - 方向與辨識前旋轉高度重疊：" + describe_rotation_direction_overlap(cer_rows)
        if h_plain is not None and v_rotated is not None:
            overlap_text = (overlap_text + f"「橫書、沒有旋轉」{h_plain['n']} 張 CER 中位數 "
                            f"{percent_text(h_plain['cer_median'])}，「直書、有旋轉」{v_rotated['n']} 張 "
                            f"{percent_text(v_rotated['cer_median'])}。")
        lines.append(overlap_text + "無法判斷差異來自文字方向、旋轉，還是兩者一起（以及版面、字數等）。")
        lines.append(describe_micro_by_direction(dataset_rows, h_row, v_row))
    lines.append("")

    # ---------- 偵測失敗 ----------
    split = correlation.SHORT_SIDE_SPLIT_PX
    all_row = find_first(detection_rows, sample_scope=single, grouping="all")
    small_row = find_first(detection_rows, sample_scope=single, grouping="short_side", group_value=f"<{split}")
    large_row = find_first(detection_rows, sample_scope=single, grouping="short_side", group_value=f">={split}")
    if all_row is not None:
        text = (f"3. **偵測失敗**：SINGLE 的 {all_row['n']} 張 CLEAR 中有 {all_row['detection_failure_count']} 張"
                f"（{percent_text(all_row['detection_failure_percent'])}）完全沒有偵測到文字區域"
                f"（{all_row['failure_images'] or '沒有'}），佔全部錯誤字元的 "
                f"{percent_text(all_row['failure_error_share_percent'])}；排除後 Micro CER "
                f"{percent_text(all_row['micro_cer_all'])} → {percent_text(all_row['micro_cer_excluding_failure'])}、"
                f"Macro CER {percent_text(all_row['macro_cer_all'])} → "
                f"{percent_text(all_row['macro_cer_excluding_failure'])}。")
        if small_row is not None and large_row is not None:
            text = (text + f"偵測失敗率：短邊 < {split} px {small_row['detection_failure_count']}／{small_row['n']}"
                    f"（{percent_text(small_row['detection_failure_percent'])}）、≥ {split} px "
                    f"{large_row['detection_failure_count']}／{large_row['n']}"
                    f"（{percent_text(large_row['detection_failure_percent'])}），張數太少，只描述（第 11 節）。")
        lines.append(text)
        if small_row is not None and large_row is not None:
            lines.append(describe_small_image_failures(dataset_rows, small_row, large_row))
        lines.append("")

    # ---------- 混淆與其他 ----------
    confounding = find_first(correlation_rows, sample_scope=single, family="confounding", analysis_level="image",
                             x="roi_height", y="roi_sharpness")
    if confounding is not None and confounding["coefficient"] != settings.NA_VALUE:
        lines.append(f"4. **清晰度指標和圖片大小互相影響**：ROI Height 與 ROI Sharpness 的 Spearman ρ = "
                     f"{float(confounding['coefficient']):.3f}（N = {confounding['n']}），"
                     "所以 Sharpness 與 CER 的關係可能混入大小的影響（第 8 節）。")
    lines.append("5. **Pilot 字元尺寸**只能描述，不可推論（D15、D29）；**COMPOSITE** 的 CER 含排序差異造成的偏高（D32），"
                 "不放進主要分析（第 6 節）。")
    lines.append("")
    return lines


def describe_small_image_failures(dataset_rows, small_row, large_row):
    """
    結論中「小圖與偵測失敗」的說明（使用者在 Phase 3 補充後要求）：
    Phase 1 看全部圖片時，沒有偵測到文字區域的圖有一半是小圖；只看 CLEAR 時差異不明顯，
    因為小圖的失敗大多是連人都無法完整辨識的圖（PARTIAL、UNREADABLE），要和分析 A 一起解讀。

    輸入：
        dataset_rows：analysis_dataset.csv 的列（全部圖片，不限可讀性）
        small_row、large_row：detection_failure.csv 中 SINGLE 的短邊兩組
    輸出：
        字串（一行 Markdown 子項目）
    """
    split = correlation.SHORT_SIDE_SPLIT_PX
    total_failures = 0
    small_failures = 0
    small_not_clear = 0
    large_failures = 0
    large_not_clear = 0
    for row in dataset_rows:
        if row.get("detection_failure") != "yes":
            continue
        short_side = file_utils.parse_float(row.get("image_short_side"))
        if short_side is None:
            continue
        total_failures = total_failures + 1
        not_clear = row.get("readability_status") != "CLEAR"
        if short_side < split:
            small_failures = small_failures + 1
            small_not_clear = small_not_clear + (1 if not_clear else 0)
        else:
            large_failures = large_failures + 1
            large_not_clear = large_not_clear + (1 if not_clear else 0)
    return (f"   - **小圖**：Phase 1 觀察到「沒有輸出文字（沒有偵測到文字區域）的 {total_failures} 張中 {small_failures} 張是短邊 "
            f"< {split} px」（全部 67 張，不限可讀性）；但只看 CLEAR 圖片時，這個差異不明顯"
            f"（{percent_text(small_row['detection_failure_percent'])} vs {percent_text(large_row['detection_failure_percent'])}，"
            f"各只有 {small_row['detection_failure_count']}、{large_row['detection_failure_count']} 張失敗）。"
            f"短邊 < {split} px 的 {small_failures} 張失敗中有 {small_not_clear} 張是 PARTIAL 或 UNREADABLE"
            f"（≥ {split} px 的 {large_failures} 張中是 {large_not_clear} 張），表示那些小圖大多連人都無法完整辨識，"
            "應該參照分析 A（readability_analysis.md）一起解讀；**不可推論 OCR 特別不擅長小圖**。")


def describe_micro_by_direction(dataset_rows, h_row, v_row):
    """
    結論中「依 Micro CER 看方向差異」的說明：找出 H 組錯誤字元最多的一張圖，算它佔 H 組錯誤字元的比例。

    輸入：
        dataset_rows：analysis_dataset.csv 的列
        h_row、v_row：cer_by_group.csv 中 SINGLE 的 H、V 列
    輸出：
        字串（一行 Markdown）
    """
    h_micro = file_utils.parse_float(h_row["micro_cer"])
    v_micro = file_utils.parse_float(v_row["micro_cer"])
    if h_micro is None or v_micro is None:
        return "   - Micro CER 有 NA，無法比較。"
    gap = abs(h_micro - v_micro)
    if gap < 5:
        text = (f"   - 這個差異只出現在中位數與 Macro；**Micro CER 兩個方向幾乎相同**（H {h_micro:.1f}%、V {v_micro:.1f}%，"
                f"差 {gap:.1f} 個百分點）")
    else:
        text = f"   - 依 Micro CER：H {h_micro:.1f}%、V {v_micro:.1f}%（差 {gap:.1f} 個百分點）"

    # H 組（SINGLE 主要樣本）中錯誤字元最多的圖
    worst_id = None
    worst_errors = 0.0
    worst_chars = 0.0
    total_errors = 0.0
    for row in dataset_rows:
        if not is_in_analysis_b_sample(row, correlation.SCOPE_SINGLE) or row["text_direction"] != "H":
            continue
        errors = 0.0
        for column in ["substitutions", "deletions", "insertions"]:
            errors = errors + (file_utils.parse_float(row[column]) or 0.0)
        total_errors = total_errors + errors
        if errors > worst_errors:
            worst_errors = errors
            worst_id = row["image_id"]
            worst_chars = file_utils.parse_float(row["n_chars"]) or 0.0
    if worst_id is not None and total_errors > 0:
        text = (text + f"；H 組 {total_errors:.0f} 個錯誤字元中有 {worst_errors / total_errors * 100:.0f}% 來自 {worst_id}"
                f"（{worst_chars:.0f} 字，{worst_errors:.0f} 個錯誤），一張字數多、錯很多的圖就能左右 Micro。")
    else:
        text = text + "。"
    return text + "所以「方向差異」的大小取決於用哪一種彙整方式。"


def build_detection_failure_section(detection_rows, dataset_rows):
    """
    第 11 節：CLEAR 圖片的錯誤分成「偵測失敗」與「其他」，以及依短邊分組的偵測失敗率（只描述）。

    輸入：
        detection_rows：detection_failure.csv 的列
        dataset_rows：analysis_dataset.csv 的列（不限可讀性的參考數字）
    輸出：
        list of 字串
    """
    split = correlation.SHORT_SIDE_SPLIT_PX
    lines = ["## 11. 偵測失敗：CLEAR 圖片的錯誤分類與圖片大小（只描述）", ""]
    if len(detection_rows) == 0:
        lines.append("沒有 detection_failure.csv（請先執行 `--stage correlation`）。")
        lines.append("")
        return lines
    lines.append("- **偵測失敗** = OCR 執行成功，但沒有偵測到任何文字區域（`detected_region_count = 0`）；"
                 "CER 一定是 100%（全部是漏字）。")
    lines.append("- **其他** = 有偵測到文字區域的圖片；錯誤來自辨識錯字、部分文字沒被偵測、多出來的字、排序差異（COMPOSITE）等。"
                 "沒有逐區域的 Ground Truth，所以無法再細分。")
    lines.append("- 「錯誤字元」= Σ(S + D + I)。排除偵測失敗後的 CER 只是描述「偵測到文字之後」的錯誤，不是另一個正式指標。")
    lines.append(f"- 短邊界線 {split} px 等於偵測模型的 `text_det_limit_side_len`：短邊小於它的圖片在偵測前會被放大（D14）。")
    lines.append("")
    header = ("| 分組 | n | group 數（NA） | 偵測失敗 | 偵測失敗率 | 其他 | 錯誤字元：偵測失敗／其他（偵測失敗佔比） | "
              "Micro CER：全部 → 排除偵測失敗 | Macro CER：全部 → 排除偵測失敗 | 偵測失敗的圖片 |")
    for scope in correlation.SAMPLE_SCOPES:
        lines.append(f"### {scope_title(scope)}")
        lines.append("")
        lines.append(header)
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for row in detection_rows:
            if row["sample_scope"] != scope:
                continue
            lines.append(f"| {row['group_label']} | {row['n']} | {row['group_count']}（{row['group_na_count']}） | "
                         f"{row['detection_failure_count']} | {percent_text(row['detection_failure_percent'])} | "
                         f"{row['other_count']} | {row['failure_error_count']}／{row['other_error_count']}"
                         f"（{percent_text(row['failure_error_share_percent'])}） | "
                         f"{percent_text(row['micro_cer_all'])} → {percent_text(row['micro_cer_excluding_failure'])} | "
                         f"{percent_text(row['macro_cer_all'])} → {percent_text(row['macro_cer_excluding_failure'])} | "
                         f"{report.markdown_escape(row['failure_images']) or '（沒有）'} |")
        lines.append("")

    # 參考：不限可讀性（PARTIAL、UNREADABLE 也算），只數張數
    small_total = 0
    small_failures = 0
    large_total = 0
    large_failures = 0
    for row in dataset_rows:
        short_side = file_utils.parse_float(row.get("image_short_side"))
        if short_side is None or row.get("detection_failure") not in ("yes", "no"):
            continue
        is_failure = row["detection_failure"] == "yes"
        if short_side < split:
            small_total = small_total + 1
            small_failures = small_failures + (1 if is_failure else 0)
        else:
            large_total = large_total + 1
            large_failures = large_failures + (1 if is_failure else 0)
    if small_total + large_total > 0:
        lines.append(f"- 參考（不限可讀性，全部 {small_total + large_total} 張）：短邊 < {split} px 的 {small_total} 張中 "
                     f"{small_failures} 張沒有偵測到文字區域；≥ {split} px 的 {large_total} 張中 {large_failures} 張。"
                     "CLEAR 以外的圖（PARTIAL、UNREADABLE）本來就比較難讀，所以這個比例和上表不能直接比較。")
    lines.append("- 每組偵測失敗只有 0～3 張，比例的差異可能只是偶然；只描述，不做檢定。")
    lines.append("")
    return lines


def build_correlation_report(run_id):
    """
    產生 correlation_analysis.md 的內容（分析 B，規格 10.2；加上 D20、D23、D15／D22／D27／D29、D30、D33）。

    輸入：
        run_id：Run ID
    輸出：
        Markdown 文字
    """
    dataset_rows = read_rows(correlation.ANALYSIS_DATASET_CSV)
    correlation_rows = read_rows(correlation.CORRELATION_RESULTS_CSV)
    cer_rows = read_rows(correlation.CER_BY_GROUP_CSV)
    unrotated_rows = read_rows(correlation.UNROTATED_SHORT_VERTICAL_CSV)
    character_rows = read_rows(character_stats.CHARACTER_STATS_CSV)
    auto_summary_rows = read_rows(auto_box_review.AUTO_BOX_REVIEW_SUMMARY_CSV)
    detection_rows = read_rows(correlation.DETECTION_FAILURE_CSV)
    power_rows = read_rows(correlation.POWER_REFERENCE_CSV)

    lines = ["# 分析 B：影像品質、字元尺寸與 OCR 正確率", ""]
    lines.append(f"- 報告產生的 Run ID：{run_id}；統計值來自 `results/csv/correlation_results.csv`、`cer_by_group.csv`、"
                 "`analysis_dataset.csv`、`unrotated_short_vertical_regions.csv`、`detection_failure.csv`、`power_reference.csv`"
                 "（run_id 欄位是產生該 CSV 的 correlation 階段）。")
    lines.append("")
    lines.append("> **閱讀前請先看：**")
    lines.append("> - **相關不代表因果**。本報告只描述「X 較高的圖片，CER 傾向較高或較低」。")
    lines.append("> - **N < 30 的結果標示為探索性結果**；N ≥ 30 也只是小樣本，所有結果都應視為初步描述。")
    lines.append("> - **Pilot 的字元尺寸只能描述，不可推論**（選樣有偏誤，D15、D29）：只列係數，不計算 P 值與 Q 值。")
    lines.append("> - **主要分析只用 roi_type = SINGLE**；包含 COMPOSITE 的結果另外列出比較（D32）。")
    lines.append("")
    if len(correlation_rows) == 0 or len(dataset_rows) == 0:
        lines.append("尚未產生分析 B 的結果（請先執行 `--stage correlation`）。")
        return "\n".join(lines)

    # ---------- 1. 結論 ----------
    lines.extend(build_conclusion_lines(dataset_rows, correlation_rows, cer_rows, detection_rows, power_rows))

    # ---------- 2. 樣本與方法 ----------
    single_sample = [row for row in dataset_rows if is_in_analysis_b_sample(row, correlation.SCOPE_SINGLE)]
    all_sample = [row for row in dataset_rows if is_in_analysis_b_sample(row, correlation.SCOPE_ALL)]
    composite_rows = [row for row in all_sample if row["roi_type"] == "COMPOSITE"]
    status_counts = {}
    for row in dataset_rows:
        if row["review_status"] == "verified":
            key = f"{row['readability_status']}／{row['evaluation_status']}"
            status_counts[key] = status_counts.get(key, 0) + 1
    lines.append("## 2. 樣本與方法")
    lines.append("")
    lines.append("**樣本**：`readability_status = CLEAR`、`review_status = verified`、OCR 執行成功且 N > 0"
                 "（`ocr_evaluation_verified.csv` 的 `evaluation_status = evaluated`），且 X 不是 NA。")
    lines.append("")
    lines.append(f"- 主要樣本（SINGLE）：{len(single_sample)} 張；包含 COMPOSITE：{len(all_sample)} 張"
                 f"（COMPOSITE {len(composite_rows)} 張）。每組相關的 N 與 group 數見各表（X 是 NA 的圖片不計入）。")
    lines.append("- verified 圖片的分類與評估狀態：" + "；".join(f"{key} {count} 張" for key, count in sorted(status_counts.items()))
                 + "。PARTIAL、UNREADABLE 的 CER 依規則是 NA（不是 0% 或 100%），不進入分析 B。")
    lines.append("- **Ground Truth 的 `?` 與 `*`（D31）**：`?` 是一個認不出的字，`*` 是字數不明的段落；`*` 不會被當成一般字元統計。"
                 "CLEAR 的 Ground Truth 若含 `?` 或 `*` 會被列為 `na_invalid_ground_truth`、不計算（目前 0 張）。")
    lines.append("- **COMPOSITE 的排序差異（D32）**：COMPOSITE 圖片的 Ground Truth 是「一塊路牌讀完再讀下一塊」，"
                 "但程式把整張圖的 OCR 文字「由上到下、同一行由左到右」串接，兩者規則不同，**排序差異會讓 COMPOSITE 的 CER 偏高**"
                 "（不一定是辨識錯誤）。所以主要分析只用 SINGLE。")
    lines.append("- **方法**：Spearman 為主（等級相關，不受極端值與非線性單調關係影響）；Pearson 為輔；Exact Match 用 Point-Biserial。"
                 "係數與 P 值由 scipy 計算（`spearmanr`、`pearsonr`、`pointbiserialr`；Spearman 的 P 值用 t 分布近似）。")
    lines.append("- **Benjamini–Hochberg 校正**分家族進行：主要家族（X × CER × Spearman）、三個輔助家族（Hit Rate、Pearson、"
                 "Point-Biserial）、探索家族（全圖指標 × CER）。每個家族的 m = 該家族中有 P 值的組數。")
    lines.append(f"- **NA 規則**：N < 5 或 X、Y 沒有變異 → NA（原因寫在「說明」欄）。本次 {len(correlation_rows)} 列中係數為 NA 的列數："
                 f"{len([row for row in correlation_rows if row['coefficient'] == settings.NA_VALUE])}。")
    lines.append("- 本報告**不以單一門檻宣告「顯著」**；Q 值是控制偽發現率後的參考值（0.05 是常見的參考值，不是本專案驗證過的門檻）。")
    lines.append("- Hit Rate 不等於 1 − CER（CER 還包含多出來的字），兩者高度相關，**不能當成兩份獨立證據**。")
    lines.append("")

    # ---------- 3. 主要家族 ----------
    lines.append("## 3. 主要家族（SINGLE）：X × CER × Spearman")
    lines.append("")
    lines.extend(build_correlation_table(select_rows(correlation_rows, correlation.SCOPE_SINGLE, "main"),
                                         include_conservative_q=True))
    lines.append("")
    lines.append("- **BH 校正只在 3 組 ROI 指標之間進行（m = 3）**：規格的主要家族是 6 組，但字元尺寸 3 組依 D15 只描述、"
                 "不計算 P 值。為了透明，另列「Q（6 組保守上限）」：把 6 組都算進 BH、字元尺寸 3 組的 P 值以最保守的 1 代入時，"
                 "ROI 3 組 Q 值的上限（真正的 6 組 Q 值不會比它大）。")
    pilot_n = [row["n"] for row in select_rows(correlation_rows, correlation.SCOPE_SINGLE, "main")
               if row["x"] in correlation.PILOT_ONLY_VARIABLES]
    lines.append(f"- 字元尺寸 3 組（N = {'／'.join(sorted(set(pilot_n)))}，Pilot 中在主要樣本的圖片）："
                 "**描述性結果，不可推論**；見第 12 節。")
    lines.append("- 本專案的 ROI = 整張裁切圖，所以 ROI Sharpness 等指標和全圖指標數值相同（也出現在第 5 節探索家族）。")
    lines.append("")
    for x_key in correlation.MAIN_FAMILY_X:
        lines.append(chart_link(f"analysis_b_{x_key}_vs_cer.png", f"{x_key} vs CER"))
        lines.append("")

    # ---------- 4. 輔助家族 ----------
    lines.append("## 4. 輔助家族（SINGLE）")
    lines.append("")
    for family, title in [("aux_hit_rate", "4.1 X × Character Hit Rate × Spearman"),
                          ("aux_pearson", "4.2 X × CER × Pearson"),
                          ("aux_point_biserial", "4.3 X × Exact Match × Point-Biserial")]:
        lines.append(f"### {title}")
        lines.append("")
        lines.extend(build_correlation_table(select_rows(correlation_rows, correlation.SCOPE_SINGLE, family)))
        lines.append("")
    lines.append("- 輔助家族的 BH 同樣只在 3 組 ROI 指標之間進行；字元尺寸只列係數。")
    lines.append("")

    # ---------- 5. 探索家族 ----------
    lines.append("## 5. 探索家族（SINGLE）：全圖指標 × CER × Spearman")
    lines.append("")
    lines.extend(build_correlation_table(select_rows(correlation_rows, correlation.SCOPE_SINGLE, "exploratory")))
    lines.append("")
    lines.append("- Resolution = Total Pixels（D4）；Detection Region Short Side 取代 Detection Region Height（D17）。"
                 "Detection Region Short Side 在 OCR 沒有偵測到文字區域的圖片是 NA（所以 N 較小）。")
    lines.append("- Detection Region Short Side 是偵測框（含 unclip 擴張）的短邊，不是真實字高；橫書 ≈ 字高，直書 ≈ 字寬。")
    lines.append("")

    # ---------- 6. 包含 COMPOSITE 的比較 ----------
    lines.append("## 6. 比較：包含 COMPOSITE（SINGLE + COMPOSITE）")
    lines.append("")
    lines.append("> COMPOSITE 的 CER 會因 Ground Truth 與程式的排序規則不同而偏高（D32）；這一節只用來和第 3～5 節比較。")
    lines.append("")
    lines.append("### 6.1 COMPOSITE 圖片")
    lines.append("")
    lines.append("| 圖片 | 文字方向 | CER | Character Hit Rate | Exact Match |")
    lines.append("|---|---|---|---|---|")
    for row in composite_rows:
        lines.append(f"| {row['image_id']} | {row['text_direction']} | {value(row['cer_percent'], 2)}% | "
                     f"{value(row['hit_rate_percent'], 2)}% | {value(row['exact_match'], 0)} |")
    lines.append("")
    lines.extend(build_cer_group_table(cer_rows, correlation.SCOPE_ALL, "roi_type"))
    lines.append("")
    lines.append("- Hit Rate 不受「多出來的字」影響，但仍受排序影響（Levenshtein 對齊依順序）；COMPOSITE 的偏差無法從 CER 中分離出來。")
    lines.append("")
    lines.append("### 6.2 主要家族（包含 COMPOSITE）")
    lines.append("")
    lines.extend(build_correlation_table(select_rows(correlation_rows, correlation.SCOPE_ALL, "main"),
                                         include_conservative_q=True))
    lines.append("")
    lines.append("### 6.3 輔助家族（包含 COMPOSITE）")
    lines.append("")
    for family in ["aux_hit_rate", "aux_pearson", "aux_point_biserial"]:
        lines.extend(build_correlation_table(select_rows(correlation_rows, correlation.SCOPE_ALL, family)))
        lines.append("")
    lines.append("### 6.4 探索家族（包含 COMPOSITE）")
    lines.append("")
    lines.extend(build_correlation_table(select_rows(correlation_rows, correlation.SCOPE_ALL, "exploratory")))
    lines.append("")

    # ---------- 7. group 分析 ----------
    lines.append("## 7. Group 分析（每個 group 取中位數）")
    lines.append("")
    group_rows = [row for row in correlation_rows if row["analysis_level"] == "group_median"]
    for scope in correlation.SAMPLE_SCOPES:
        scope_records = [row for row in dataset_rows if is_in_analysis_b_sample(row, scope)]
        records = [{"group_id": row["group_id"] if row["group_id"] not in ("", settings.NA_VALUE) else None}
                   for row in scope_records]
        _, note, _ = correlation.group_analysis_status(records)
        lines.append(f"- {scope_title(scope)}：{note}。")
    if len(group_rows) > 0:
        lines.append("")
        for scope in correlation.SAMPLE_SCOPES:
            rows = select_rows(correlation_rows, scope, "main_group_median", "group_median")
            if len(rows) > 0:
                lines.append(f"### {scope_title(scope)}")
                lines.append("")
                lines.extend(build_correlation_table(rows))
                lines.append("")
    lines.extend(describe_multi_image_groups(dataset_rows))
    lines.append("")

    # ---------- 8. 混淆說明 ----------
    lines.append("## 8. 混淆說明：字元大小與清晰度指標可能互相影響")
    lines.append("")
    for scope in correlation.SAMPLE_SCOPES:
        lines.append(f"### {scope_title(scope)}")
        lines.append("")
        lines.extend(build_correlation_table(select_rows(correlation_rows, scope, "confounding")))
        lines.append("")
    lines.append("- 這兩組不屬於任何 BH 家族；ROI Height vs ROI Sharpness 的 P 值只供參考。")
    lines.append("- Laplacian Variance 會受圖片大小影響：同樣的路牌，影像越小、每個像素涵蓋的筆畫邊緣越多，數值越高"
                 "（PROGRESS.md 第 4 節：短邊 < 64 px 的 19 張全部在 Sharpness 的中、高三分位）。"
                 "所以 Sharpness 與 CER 的關係可能混入「圖片大小／文字大小」的影響；第一版不做多變量模型（規格 10.2）。")
    lines.append("- ROI Height = 圖片高度，也和文字方向有關（直書路牌通常較高）。")
    lines.append("")
    for x_key, y_key in correlation.CONFOUNDING_PAIRS:
        lines.append(chart_link(f"confounding_{x_key}_vs_{y_key}.png", f"{x_key} vs {y_key}"))
        lines.append("")

    # ---------- 9. 文字方向 ----------
    lines.append("## 9. CER 依文字方向（D20，只描述）")
    lines.append("")
    for scope in correlation.SAMPLE_SCOPES:
        lines.append(f"### {scope_title(scope)}")
        lines.append("")
        lines.extend(build_cer_group_table(cer_rows, scope, "text_direction", dataset_rows, list_images_up_to=3))
        lines.append("")
    lines.append("- **文字方向可能干擾影像品質指標與 OCR 正確率之間的相關性**：直書的偵測框形狀不同（Height 是整欄長度）、"
                 "辨識前會被旋轉 90 度（D18），版面與圖片長寬比也不同。上面各相關性沒有依方向分開計算（分開後 N 太小）。")
    lines.append("- Macro CER = 每張圖 CER 的平均；Micro CER = Σ(S + D + I) / ΣN。字多的圖對 Micro 影響較大。")
    lines.append("")
    lines.append(chart_link("cer_by_text_direction.png", "CER 依文字方向"))
    lines.append("")

    # ---------- 10. 旋轉 ----------
    lines.append("## 10. CER 依辨識前是否有旋轉區域（D23，只描述）")
    lines.append("")
    lines.append("沒有逐區域的 Ground Truth，所以用**圖片層級**比較：`rec_rotated_region_count` ≥ 1 vs = 0。"
                 "OCR 沒有偵測到任何區域的圖片另外一組（它們沒有區域可以旋轉，CER = 100%）。")
    lines.append("")
    for scope in correlation.SAMPLE_SCOPES:
        lines.append(f"### {scope_title(scope)}")
        lines.append("")
        lines.extend(build_cer_group_table(cer_rows, scope, "rotation", dataset_rows, list_images_up_to=3))
        lines.append("")
    lines.append("### 文字方向 × 旋轉（SINGLE）")
    lines.append("")
    lines.extend(build_cer_group_table(cer_rows, correlation.SCOPE_SINGLE, "direction_rotation", dataset_rows,
                                       list_images_up_to=3))
    lines.append("")
    lines.append("- **只是描述；旋轉與直書高度重疊，不可推論旋轉本身造成錯誤。**"
                 + describe_rotation_direction_overlap(cer_rows)
                 + "兩組的差異同時包含文字方向、版面、字數等差異。")
    lines.append("")
    lines.append(chart_link("cer_by_rotation.png", "CER 依辨識前旋轉"))
    lines.append("")
    lines.append("### 10.1 直書圖片中 1～2 字、辨識前沒有旋轉的偵測區域（候選清單）")
    lines.append("")
    lines.append("PaddleX 只在裁切圖「高 / 寬 ≥ 1.5」時旋轉（OCR_GUIDE.md 第 6 節）；1～2 字的直書片段可能低於門檻，"
                 "被當成橫書辨識（例：sign_62）。這裡依**整張圖**的 `text_direction = V` 判斷，不是逐區域確認方向；"
                 "MIXED 圖片無法知道哪個區域是直書，不列入。字數是 OCR 辨識出的字數（例如 sign_62 的「馬史」其實是「駛」一個字）。")
    lines.append("")
    lines.append("| 圖片 | 可讀性 | roi_type | 在分析 B 主要樣本 | 圖片 CER | 區域文字 | 寬 × 高（px） | 高／寬 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in unrotated_rows:
        lines.append(f"| {row['image_id']} | {row['readability_status']} | {row['roi_type']} | "
                     f"{'是' if row['in_analysis_b_single'] == 'yes' else '否'} | {value(row['image_cer_percent'], 2)} | "
                     f"{report.markdown_escape(row['region_text'])} | {value(row['region_width_px'], 1)} × "
                     f"{value(row['region_height_px'], 1)} | {value(row['height_to_width_ratio'], 2)} |")
    if len(unrotated_rows) == 0:
        lines.append("| （沒有） | | | | | | | |")
    lines.append("")
    lines.append(f"- 共 {len(unrotated_rows)} 個區域。寬、高依規格 6.5 的公式（含 unclip 擴張）；"
                 "PaddleX 實際判斷用的是透視裁切後的尺寸，比例只供參考。圖片 CER 是整張圖的 CER，不是這個區域的錯誤率。")
    lines.append("")

    # ---------- 11. 偵測失敗 ----------
    lines.extend(build_detection_failure_section(detection_rows, dataset_rows))

    # ---------- 12. Pilot 字元尺寸 ----------
    lines.append("## 12. Pilot 字元尺寸（D15、D22、D27、D29：描述性結果，不可推論）")
    lines.append("")
    lines.extend(PILOT_SELECTION_BIAS_LINES)
    lines.append("- 主要字元尺寸指標是 **chinese_only**（只有中文字）；數字另外列出；`?` 框只在 all_boxes（D22）。")
    lines.append(f"- Coverage = verified 的中文字 + 數字 + `?` 框數 / verified Ground Truth 的中文字 + 數字 + `?` × 100%（D27）。"
                 f"假設：{character_stats.COVERAGE_QUESTION_ASSUMPTION}")
    lines.append("- 面積是框的面積（寬 × 高），不是筆畫實際佔用的像素數。")
    lines.append("")
    lines.extend(build_pilot_table(dataset_rows, character_rows))
    lines.append("")
    over_100 = [row["image_id"] for row in character_rows
                if character_stats.is_coverage_over_100(row.get("character_box_coverage_percent"))]
    if len(over_100) > 0:
        lines.append(f"- **警告：Coverage > 100%：{'、'.join(over_100)}，{character_stats.COVERAGE_OVER_100_MESSAGE}。**")
    else:
        lines.append("- 沒有 Coverage > 100% 的圖片（D24 不需要警告）。")
    digit_images = [f"{row['image_id']}（{row.get('digits_count')} 個）" for row in character_rows
                    if row.get("in_pilot") == "yes" and int(file_utils.parse_float(row.get("digits_count")) or 0) > 0]
    lines.append(f"- 有數字框的圖片：{'、'.join(digit_images) if digit_images else '沒有'}；"
                 "其他圖片的 digits 組是 NA（沒有數字框）。")
    lines.append("")

    # ---------- 13. 自動框修正量 ----------
    lines.extend(build_auto_box_section(auto_summary_rows))

    # ---------- 14. 限制 ----------
    lines.append("## 14. 限制與注意事項")
    lines.append("")
    q_values = [file_utils.parse_float(row["bh_q"]) for row in correlation_rows
                if row["sample_scope"] == correlation.SCOPE_SINGLE and row["analysis_level"] == "image"]
    q_values = [q for q in q_values if q is not None]
    min_q_text = f"主要樣本各家族 BH Q 值的最小值是 {min(q_values):.4f}。" if q_values else ""
    lines.append(f"- **樣本小**：主要樣本 {len(single_sample)} 張。{min_q_text}"
                 "「沒有看到明顯相關」不代表沒有關係，也可能是樣本太少。")
    lines.append("- **不是隨機樣本**：67 張是從影片截出的路牌裁切圖，不代表所有道路路牌。")
    lines.append("- **ROI = 整張裁切圖**，含約 0～25% 背景（使用者目視估計），主要來自路牌歪斜；未使用多邊形遮罩。")
    lines.append("- **偵測模型會放大小圖**（短邊 < 64 px 放大到 64 px，D14）；放大倍率和圖片大小、文字大小高度相關，不是獨立因素。")
    lines.append("- **多重比較**：BH 只在各家族內校正；不同家族、不同樣本範圍之間沒有再校正，跨表比較時要更保守。")
    lines.append(GROUP_LIMITATION_TEXT)
    lines.append("- **Confidence 不等於 Accuracy**；**Noise Estimate 是高頻雜訊代理值**（含文字邊緣）；**FFT 統計不是 MTF**。")
    lines.append("")

    # ---------- 15. 圖表 ----------
    lines.append("## 15. 圖表（results/charts/）")
    lines.append("")
    lines.append("每張散佈圖標示 X、Y、N、group 數、Spearman ρ、Q 值（Pilot 不計算）、資料來源（Verified）；"
                 "虛線是最小平方直線，**只供視覺參考**。盒鬚圖的點是每張圖片的值。")
    lines.append("")
    chart_names = sorted(path.name for path in settings.CHARTS_DIR.glob("*.png")) if settings.CHARTS_DIR.exists() else []
    for name in chart_names:
        lines.append(f"- [{name}](../charts/{name})")
    lines.append("")
    return "\n".join(lines)


# ============================================================
# 3. 寫出
# ============================================================

def write_analysis_reports(run_id):
    """
    寫出 readability_analysis.md 與 correlation_analysis.md。

    輸入：
        run_id：Run ID
    輸出：
        list：寫出的路徑
    """
    settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for file_name, builder in [("readability_analysis.md", build_readability_report),
                               ("correlation_analysis.md", build_correlation_report)]:
        path = settings.REPORTS_DIR / file_name
        with open(path, "w", encoding="utf-8") as file:
            file.write(builder(run_id))
        paths.append(path)
    return paths
