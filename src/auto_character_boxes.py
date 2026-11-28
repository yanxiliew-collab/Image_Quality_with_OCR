"""
字元框自動草稿（PROGRESS.md D25；取代規格第 1 節「不做自動中文字分割」）。

用途：
    對 Pilot 圖片自動產生「每個中文字（與數字）一個框」的草稿，
    使用者只需要在逐字框選工具中檢查、修正，再自己標成 verified。
    自動框一律存成 draft，程式絕對不會把框設成 verified。

只使用三種輸入（不使用任何 OCR 結果）：
    1. 原始圖片（image_io.read_image() 讀出的同一份陣列）
    2. image_review.csv 中 verified 的 final_ground_truth_text：
       取出中文字、數字與 ?（英文字母、標點不框），這就是要產生的框數 N 與每個框的字
    3. sign_roi.csv 的 text_direction（H 橫書／V 直書／MIXED）

方法（全部是傳統影像處理，不使用深度學習模型或 Vision API）：
    1. 文字強度：灰階圖減去「把字抹掉的背景」（形態學 closing／opening），
       暗字亮底與亮字暗底各算一次（亮暗判斷見第 5 步）。
    2. 二值化：在幾個門檻中選「不碰到圖片邊緣的連通元件面積最大」的門檻
       （太低時字會和路牌邊框連在一起，太高時字會斷掉）；
       和邊框連在一起的元件，再逐步提高門檻把字分離出來（只採用落在文字行內的部分）。
    3. 分行（直書是分欄）：依連通元件在跨行方向的位置分組；
       行高明顯比最大行小的行視為英文（或其他小字），整行不框。
    4. 切字與配字：同一行內，沿閱讀方向重疊的筆畫合成一段，並在投影的山谷先切開（過切分）；
       用動態規劃把「段」依閱讀順序配給 Ground Truth 的字：
       一個字可以由幾段合成（例如左右分開的部件），雜點、箭頭可以略過，
       配對罰分看合成後的長度是否接近一個字的大小（依這張圖的字形比例校正；數字另有比例）。
    5. 亮暗與尺度：暗字／亮字 × 幾種背景核大小全部試一次，選總罰分最低的組合。
    6. 貼緊筆畫：每個字在自己的小範圍內，以「這個字筆畫強度的一半」為邊緣（半高寬），
       取筆畫像素的外接矩形。
    7. 數字：一串連續數字先當成一格，再依左右的空隙切成每個數字一個框。

不確定時一律標記 low_confidence（並記錄原因），不猜：
    字數和 N 不一致、和相鄰的字黏在一起而切開、形狀和預期差很多、框比同一張圖其他字大（小）很多、
    框碰到修整範圍的邊界（可能和鄰字或邊框相連）、可能是英文的行、亮暗判斷不確定、文字方向不是 H／V。

座標規則和 character_boxes.csv 相同：原圖像素座標，x_min、y_min 含，x_max、y_max 不含。
"""

import cv2
import numpy as np

from config import settings
import character_annotation
import character_stats
import file_utils
import image_io
import ocr_evaluation


POLARITIES = ["dark_text", "light_text"]
POLARITY_NAMES = {"dark_text": "暗字亮底", "light_text": "亮字暗底"}

SLOT_CHINESE = "chinese"
SLOT_QUESTION = "question"
SLOT_DIGITS = "digits"


# ============================================================
# 1. Ground Truth → 要框的字
# ============================================================

def build_slots(ground_truth_text):
    """
    從 Ground Truth 取出要框的字，依閱讀順序分成「格」：
        中文字一格；? 一格；連續的數字合成一格（之後再切成每個數字一個框）。
    英文字母、標點、符號不框（PROGRESS.md D16）。

    輸入：
        ground_truth_text：final_ground_truth_text（會先做和 OCR 評估相同的正規化：NFKC、去空白）
    輸出：
        list，每個元素是 dict：{"kind": "chinese"／"question"／"digits", "chars": [字, ...]}
    """
    normalized = ocr_evaluation.normalize_text(ground_truth_text)
    slots = []
    previous_was_digit = False
    for character in normalized:
        if character_stats.is_digit_character(character):
            if previous_was_digit:
                slots[-1]["chars"].append(character)
            else:
                slots.append({"kind": SLOT_DIGITS, "chars": [character]})
            previous_was_digit = True
            continue

        previous_was_digit = False
        if character_stats.is_chinese_character(character):
            slots.append({"kind": SLOT_CHINESE, "chars": [character]})
        elif character == "?":
            slots.append({"kind": SLOT_QUESTION, "chars": ["?"]})
        # 其他字元（英文字母、標點等）不框
    return slots


def count_slot_characters(slots):
    """
    計算要產生的框數 N（中文字 + 數字 + ?）。

    輸入：
        slots：build_slots() 的結果
    輸出：
        整數
    """
    total = 0
    for slot in slots:
        total = total + len(slot["chars"])
    return total


def count_target_characters(ground_truth_text):
    """
    Ground Truth 中要框的字數 N（中文字 + 數字 + ?）。框選工具的狀態列也用這個函式。

    輸入：
        ground_truth_text：final_ground_truth_text
    輸出：
        整數
    """
    return count_slot_characters(build_slots(ground_truth_text))


# ============================================================
# 2. 文字強度與二值化
# ============================================================

def to_gray(image_bgr):
    """
    把 image_io 讀出的 BGR 影像轉成灰階（float32）。

    輸入：
        image_bgr：8-bit BGR 陣列
    輸出：
        float32 灰階陣列（0～255）
    """
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    return gray.astype(np.float32)


def compute_text_strength(gray, polarity, kernel_size):
    """
    計算每個像素「像不像文字」的強度 = 和附近背景的亮度差。

    做法（形態學）：
        暗字亮底：closing（先取附近最亮、再取最暗）會把比核小的暗筆畫抹掉，得到背景；
                  強度 = 背景 − 灰階（暗筆畫為正值）。
        亮字暗底：opening（先取最暗、再取最亮）會把比核小的亮筆畫抹掉；
                  強度 = 灰階 − 背景。
        比核大的東西（例如大片底板、陰影）會留在背景裡，所以強度接近 0。

    輸入：
        gray：float32 灰階
        polarity："dark_text" 或 "light_text"
        kernel_size：方形核的邊長（px，奇數）
    輸出：
        float32 陣列，≥ 0
    """
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_size, kernel_size))
    if polarity == "dark_text":
        background = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)
        strength = background - gray
    else:
        background = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel)
        strength = gray - background
    return np.maximum(strength, 0.0)


def label_components(mask):
    """
    找出二值圖中的連通元件（8 連通），並記錄每個元件的外接矩形與面積。

    輸入：
        mask：bool 或 0/1 陣列
    輸出：
        (labels, components)
        labels：和 mask 同大小的整數陣列（0 = 背景，1、2、... = 元件編號）
        components：list of dict：label、x_min、y_min、x_max、y_max（max 不含）、area、
                    touches_border（碰到圖片邊緣）、huge（寬或高接近整張圖）
    """
    height, width = mask.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    components = []
    for label in range(1, count):
        x_min = int(stats[label, cv2.CC_STAT_LEFT])
        y_min = int(stats[label, cv2.CC_STAT_TOP])
        box_width = int(stats[label, cv2.CC_STAT_WIDTH])
        box_height = int(stats[label, cv2.CC_STAT_HEIGHT])
        x_max = x_min + box_width
        y_max = y_min + box_height
        touches_border = x_min == 0 or y_min == 0 or x_max == width or y_max == height
        huge = (box_width >= width * settings.AUTO_BOX_HUGE_COMPONENT_RATIO
                or box_height >= height * settings.AUTO_BOX_HUGE_COMPONENT_RATIO)
        components.append({"label": label, "x_min": x_min, "y_min": y_min, "x_max": x_max, "y_max": y_max,
                           "area": int(stats[label, cv2.CC_STAT_AREA]),
                           "touches_border": touches_border, "huge": huge})
    return labels, components


def is_interior_component(component):
    """
    判斷連通元件可不可能是字的一部分：不碰圖片邊緣、不是接近整張圖的大東西、不是雜點。
    （碰到邊緣的通常是路牌外的背景或路牌邊框。）

    輸入：
        component：label_components() 的元素
    輸出：
        True／False
    """
    if component["touches_border"] or component["huge"]:
        return False
    return component["area"] >= settings.AUTO_BOX_MIN_COMPONENT_AREA


def choose_detection_threshold(strength):
    """
    在幾個候選門檻中，選出「可能是字的連通元件（is_interior_component）總面積最大」的門檻。

    理由：門檻太低時，模糊的字會透過邊緣和路牌邊框連在一起（碰到圖片邊緣而被排除）；
          門檻太高時，筆畫會斷掉、變細。總面積最大的門檻在兩者之間。

    選好門檻後，再從「碰到邊緣或太大」的元件中分離出可能是字的部分（recover_attached_characters()），
    另外回傳；這些部分之後只有落在已經找到的文字行（欄）內才會使用。

    輸入：
        strength：compute_text_strength() 的結果
    輸出：
        (門檻, labels, 可能是字的元件清單, 從邊框分離出來的元件清單)；
        整張圖沒有任何強度時回傳 (None, None, [], [])
    """
    candidates = []
    for value in np.percentile(strength, settings.AUTO_BOX_THRESHOLD_PERCENTILES):
        value = float(value)
        if value > 0 and value not in candidates:
            candidates.append(value)

    best = (None, None, [])
    best_area = -1
    best_all_components = []
    for threshold in candidates:
        labels, components = label_components(strength >= threshold)
        interior = []
        total_area = 0
        for component in components:
            if is_interior_component(component):
                interior.append(component)
                total_area = total_area + component["area"]
        if total_area > best_area:
            best_area = total_area
            best = (threshold, labels, interior)
            best_all_components = components

    threshold, labels, interior = best
    if threshold is None:
        return None, None, [], []
    recovered = recover_attached_characters(strength, labels, best_all_components, threshold)
    return threshold, labels, interior, recovered


def is_thin_line(component):
    """
    判斷元件是不是細長的線（例如路牌邊框的一段）：長邊 ≥ 短邊 × 4，而且短邊 ≤ max(3 px, 長邊 × 0.2)。
    只用在「從邊框分離出來的元件」：單獨分離出來的細長線，通常是邊框，不是字。

    輸入：
        component：label_components() 的元素
    輸出：
        True／False
    """
    width = component["x_max"] - component["x_min"]
    height = component["y_max"] - component["y_min"]
    short_side = min(width, height)
    long_side = max(width, height)
    return long_side >= short_side * 4 and short_side <= max(3, long_side * 0.2)


def recover_attached_characters(strength, labels, components, threshold):
    """
    模糊的字常常透過邊緣和路牌邊框連在一起，整塊碰到圖片邊緣而被排除。
    這裡在這些「碰到邊緣或太大」的元件內部逐步提高門檻（8 個等級，直到元件強度的第 99 百分位數），
    把分離出來、不碰邊緣、不是細長線的部分，當成新的元件（字的一部分）。

    注意：分離出來的像素是在較高的門檻下得到的，比較細；之後 refine_cell() 會在小範圍內用半高寬重新找邊緣。

    輸入：
        strength：文字強度
        labels：連通元件編號圖（會直接修改：分離出來的像素改成新的編號）
        components：這個門檻下的全部元件
        threshold：目前的偵測門檻
    輸出：
        新元件的清單
    """
    next_label = int(labels.max()) + 1
    recovered = []
    for component in components:
        if not (component["touches_border"] or component["huge"]):
            continue
        remaining = labels == component["label"]
        top_value = float(np.percentile(strength[remaining], 99))
        if top_value <= threshold:
            continue
        for level in np.linspace(threshold, top_value, 9)[1:]:
            sub_labels, sub_components = label_components(remaining & (strength >= level))
            for sub_component in sub_components:
                if not is_interior_component(sub_component) or is_thin_line(sub_component):
                    continue
                pixels = sub_labels == sub_component["label"]
                labels[pixels] = next_label
                remaining = remaining & ~pixels
                sub_component["label"] = next_label
                recovered.append(sub_component)
                next_label = next_label + 1
    return recovered


# ============================================================
# 3. 方向：把「閱讀方向」與「跨行方向」統一處理
#    橫書（H）：閱讀方向 = x（由左到右），跨行方向 = y（行由上到下）
#    直書（V）：閱讀方向 = y（由上到下），跨行方向 = x（欄由左到右）
# ============================================================

def add_axis_ranges(item, direction):
    """
    在 dict 中加入閱讀方向與跨行方向的範圍（read_min、read_max、cross_min、cross_max）。

    輸入：
        item：含 x_min、y_min、x_max、y_max 的 dict（會直接修改）
        direction："H" 或 "V"
    輸出：
        同一個 dict
    """
    if direction == "H":
        item["read_min"], item["read_max"] = item["x_min"], item["x_max"]
        item["cross_min"], item["cross_max"] = item["y_min"], item["y_max"]
    else:
        item["read_min"], item["read_max"] = item["y_min"], item["y_max"]
        item["cross_min"], item["cross_max"] = item["x_min"], item["x_max"]
    return item


def axis_box(read_min, read_max, cross_min, cross_max, direction):
    """
    把閱讀方向／跨行方向的範圍換回 (x_min, y_min, x_max, y_max)。

    輸入：
        read_min、read_max、cross_min、cross_max：範圍（max 不含）
        direction："H" 或 "V"
    輸出：
        (x_min, y_min, x_max, y_max)
    """
    if direction == "H":
        return (read_min, cross_min, read_max, cross_max)
    return (cross_min, read_min, cross_max, read_max)


# ============================================================
# 4. 分行（直書是分欄）
# ============================================================

def group_into_lines(components, direction):
    """
    依跨行方向的位置，把連通元件分成行（直書是欄），並依閱讀順序排列
    （橫書：行由上到下；直書：欄由左到右）。

    步驟：
        1. 跨行方向特別長的元件（> 一般元件的 AUTO_BOX_OVERSIZE_CROSS_RATIO 倍，例如跨兩行的箭頭）
           先放一邊，不參與分行，最後也不配字。
        2. 其餘元件依跨行方向的起點排序；和目前這一行在跨行方向重疊夠多就併入，否則開新的一行。
        3. 行高（直書是欄寬）之後由 estimate_line_size() 另外估計。

    輸入：
        components：可能是字的連通元件（已有 read_*／cross_* 範圍）
        direction："H" 或 "V"
    輸出：
        (lines, oversize)
        lines：list of dict：cross_min、cross_max、size、components
        oversize：被放一邊的元件
    """
    if len(components) == 0:
        return [], []

    cross_sizes = [component["cross_max"] - component["cross_min"] for component in components]
    reference_size = float(np.percentile(cross_sizes, 75))

    normal = []
    oversize = []
    for component in components:
        cross_size = component["cross_max"] - component["cross_min"]
        if cross_size > reference_size * settings.AUTO_BOX_OVERSIZE_CROSS_RATIO:
            oversize.append(component)
        else:
            normal.append(component)

    normal.sort(key=lambda component: (component["cross_min"], component["read_min"]))
    lines = []
    for component in normal:
        if len(lines) > 0:
            line = lines[-1]
            # 重疊長度 = 兩者結束位置的較小值 − 兩者開始位置的較大值
            overlap = min(line["cross_max"], component["cross_max"]) - max(line["cross_min"], component["cross_min"])
            shorter = min(line["cross_max"] - line["cross_min"], component["cross_max"] - component["cross_min"])
            # 另外要求「元件的中心在這一行的範圍內」或「這一行的中心在元件的範圍內」：
            # 避免一個跨在兩行之間的符號（例如箭頭）把兩行串成一行
            center = (component["cross_min"] + component["cross_max"]) / 2.0
            line_center = (line["cross_min"] + line["cross_max"]) / 2.0
            center_inside = (line["cross_min"] <= center < line["cross_max"]
                             or component["cross_min"] <= line_center < component["cross_max"])
            if overlap > 0 and overlap >= shorter * settings.AUTO_BOX_SAME_LINE_OVERLAP and center_inside:
                line["components"].append(component)
                line["cross_max"] = max(line["cross_max"], component["cross_max"])
                continue
        lines.append({"cross_min": component["cross_min"], "cross_max": component["cross_max"],
                      "components": [component]})

    lines.sort(key=lambda line: line["cross_min"])
    return lines, oversize


def attach_recovered_components(lines, recovered):
    """
    從路牌邊框分離出來的元件（recover_attached_characters()），只有落在已經找到的某一行（欄）內，
    才加入那一行：跨行方向至少一半在那一行的範圍內。其他的不使用
    （避免把底板、背景裡分離出來的雜訊當成字）。

    輸入：
        lines：group_into_lines() 的結果（會直接修改）
        recovered：分離出來的元件（已有 read_*／cross_* 範圍）
    輸出：
        無
    """
    for component in recovered:
        extent = component["cross_max"] - component["cross_min"]
        for line in lines:
            overlap = min(line["cross_max"], component["cross_max"]) - max(line["cross_min"], component["cross_min"])
            if extent > 0 and overlap >= extent * 0.5:
                line["components"].append(component)
                break


def estimate_line_size(segments, labels, direction):
    """
    估計一行的行高（直書是欄寬），也就是這一行中文字的大小 S。

    不直接用整行的範圍（一個偏離的筆畫就會讓範圍變大），
    而是取各段在跨行方向長度的第 75 百分位數：每一段通常是一個字或字的左右（上下）部件，
    跨行方向的長度接近字的大小；小雜點的長度很短，取第 75 百分位數可以避開它們。

    輸入：
        segments：這一行的段（尚未強制切開）
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        行高（px，float）；沒有段時為 0
    """
    sizes = []
    for segment in segments:
        box = mask_bounding_box(segment_pixel_mask(segment, labels, direction))
        if box is None:
            continue
        item = add_axis_ranges({"x_min": box[0], "y_min": box[1], "x_max": box[2], "y_max": box[3]}, direction)
        sizes.append(item["cross_max"] - item["cross_min"])
    if len(sizes) == 0:
        return 0.0
    return float(np.percentile(sizes, 75))


def classify_lines(lines):
    """
    判斷每一行是中文行，還是英文（或其他小字）行。
    台灣路牌上的英文字比中文字小很多，所以「行高 < 最大行高 × AUTO_BOX_SMALL_LINE_RATIO」的行整行不框；
    介於 SMALL_LINE_RATIO 與 UNCERTAIN_LINE_RATIO 之間的行仍然框，但標記 low_confidence。

    輸入：
        lines：group_into_lines() 的結果（會直接加上 status）
    輸出：
        無（每行加上 "status"："text"、"uncertain"、"excluded"）
    """
    if len(lines) == 0:
        return
    largest = max(line["size"] for line in lines)
    for line in lines:
        ratio = line["size"] / largest
        if ratio < settings.AUTO_BOX_SMALL_LINE_RATIO:
            line["status"] = "excluded"
        elif ratio < settings.AUTO_BOX_UNCERTAIN_LINE_RATIO:
            line["status"] = "uncertain"
        else:
            line["status"] = "text"


# ============================================================
# 5. 同一行內切成「段」
# ============================================================

def build_segments(line, line_index):
    """
    把一行內的元件，依閱讀方向的位置合成「段」：閱讀方向的範圍有重疊的元件屬於同一段
    （例如上下疊在一起的筆畫）。一個字可能有好幾段（例如左右分開的部件），之後由動態規劃合併。

    輸入：
        line：一行（group_into_lines() 的元素）
        line_index：這一行的編號
    輸出：
        list of 段（dict）：line、read_min、read_max、labels（元件編號清單）、forced_split
    """
    components = sorted(line["components"], key=lambda component: component["read_min"])
    segments = []
    for component in components:
        if len(segments) > 0 and component["read_min"] < segments[-1]["read_max"]:
            segment = segments[-1]
            segment["read_max"] = max(segment["read_max"], component["read_max"])
            segment["labels"].append(component["label"])
        else:
            segments.append({"line": line_index, "read_min": component["read_min"],
                             "read_max": component["read_max"], "labels": [component["label"]],
                             "forced_split": False})
    return segments


def projection_along_reading(segment, labels, direction):
    """
    計算一段在閱讀方向每個位置的筆畫像素數（投影），用來找字和字之間最細的地方。

    輸入：
        segment：段
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        numpy 陣列，長度 = read_max − read_min
    """
    member = np.isin(labels, segment["labels"])
    if direction == "H":
        profile = member.sum(axis=0)
    else:
        profile = member.sum(axis=1)
    return profile[segment["read_min"]:segment["read_max"]]


def cut_segment_at_valleys(segment, line_size, labels, direction):
    """
    過切分：在一段的投影「山谷」（筆畫很少的位置）先切開，之後由動態規劃決定要不要合併回來。
    這樣兩個字的筆畫稍微黏在一起時，也有機會在中間分開。

    山谷的條件：
        1. 投影值是局部最小（不大於左右兩邊），而且 ≤ 左右兩側最高投影中「較低的那一個」× AUTO_BOX_VALLEY_RATIO
           （兩邊都要有明顯比較高的筆畫；一條細橫線的平坦部分不算山谷）；
        2. 切開後兩邊都至少 行高 × AUTO_BOX_MIN_PIECE_RATIO 長；
        3. 投影越小的山谷越先採用；和已採用的切點距離太近（< 行高 × AUTO_BOX_MIN_PIECE_RATIO）的不採用。
    只處理長度 > 行高 × AUTO_BOX_VALLEY_MIN_LENGTH_RATIO 的段（短的段不可能包含兩個字）。
    切點的投影值 > 0（切在筆畫上）時，記錄在切開後兩段的 ink_cut_before／ink_cut_after。

    輸入：
        segment：段
        line_size：行高
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        list of 段
    """
    length = segment["read_max"] - segment["read_min"]
    if line_size <= 0 or length <= line_size * settings.AUTO_BOX_VALLEY_MIN_LENGTH_RATIO:
        return [segment]

    profile = projection_along_reading(segment, labels, direction)
    min_piece = max(1, int(round(line_size * settings.AUTO_BOX_MIN_PIECE_RATIO)))

    candidates = []
    for position in range(min_piece, length - min_piece + 1):
        value = float(profile[position])
        left_value = float(profile[position - 1])
        right_value = float(profile[position + 1]) if position + 1 < length else value
        is_local_minimum = value <= left_value and value <= right_value
        # 左右兩側最高的投影（切點本身不算）
        left_peak = float(profile[:position].max())
        right_peak = float(profile[position + 1:].max()) if position + 1 < length else 0.0
        deep_enough = value <= min(left_peak, right_peak) * settings.AUTO_BOX_VALLEY_RATIO
        if is_local_minimum and deep_enough:
            candidates.append((value, position))
    candidates.sort()

    cuts = []
    for value, position in candidates:
        too_close = False
        for cut in cuts:
            if abs(cut - position) < min_piece:
                too_close = True
        if not too_close:
            cuts.append(position)
    cuts.sort()
    if len(cuts) == 0:
        return [segment]

    pieces = []
    boundaries = [0] + cuts + [length]
    for index in range(len(boundaries) - 1):
        start = boundaries[index]
        end = boundaries[index + 1]
        piece = {"line": segment["line"], "read_min": segment["read_min"] + start,
                 "read_max": segment["read_min"] + end, "labels": list(segment["labels"]),
                 "forced_split": segment["forced_split"],
                 "ink_cut_before": segment.get("ink_cut_before", False),
                 "ink_cut_after": segment.get("ink_cut_after", False)}
        if index > 0:
            piece["ink_cut_before"] = profile[start] > 0
        if index < len(boundaries) - 2:
            piece["ink_cut_after"] = profile[end] > 0
        pieces.append(piece)
    return pieces


def split_long_segment(segment, line_size, labels, direction):
    """
    段的長度 > 行高 × AUTO_BOX_FORCED_SPLIT_RATIO 時，推定是 p 個字黏在一起（p = 長度 / 行高 四捨五入），
    在每個預期切點附近（± 行高 / 4）投影最低的位置切開。切出來的段標記 forced_split（之後的框是 low_confidence）。

    輸入：
        segment：段
        line_size：行高（直書是欄寬）
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        list of 段（不需要切時就是 [segment]）
    """
    length = segment["read_max"] - segment["read_min"]
    if line_size <= 0 or length <= line_size * settings.AUTO_BOX_FORCED_SPLIT_RATIO:
        return [segment]

    piece_count = int(round(length / line_size))
    if piece_count < 2:
        piece_count = 2
    profile = projection_along_reading(segment, labels, direction)
    search = max(1, int(round(line_size / 4)))

    cuts = [0]
    for index in range(1, piece_count):
        expected = int(round(length * index / piece_count))
        start = max(cuts[-1] + 1, expected - search)
        end = min(length - 1, expected + search)
        if start > end:
            continue
        # 在搜尋範圍內找投影最小的位置（一樣小時取最接近預期切點的）
        best = start
        for position in range(start, end + 1):
            better = profile[position] < profile[best]
            same_but_closer = (profile[position] == profile[best]
                               and abs(position - expected) < abs(best - expected))
            if better or same_but_closer:
                best = position
        cuts.append(best)
    cuts.append(length)

    pieces = []
    for index in range(len(cuts) - 1):
        piece = {"line": segment["line"],
                 "read_min": segment["read_min"] + cuts[index],
                 "read_max": segment["read_min"] + cuts[index + 1],
                 "labels": list(segment["labels"]), "forced_split": True,
                 "ink_cut_before": segment.get("ink_cut_before", False),
                 "ink_cut_after": segment.get("ink_cut_after", False)}
        if index > 0:
            piece["ink_cut_before"] = profile[cuts[index]] > 0
        if index < len(cuts) - 2:
            piece["ink_cut_after"] = profile[cuts[index + 1]] > 0
        pieces.append(piece)
    return pieces


def segment_pixel_mask(segment, labels, direction):
    """
    取出一段（或合併後的一格）的筆畫像素：元件編號屬於這段、而且在這段的閱讀方向範圍內。

    輸入：
        segment：含 labels、read_min、read_max 的 dict
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        bool 陣列（和圖片同大小）
    """
    member = np.isin(labels, segment["labels"])
    limited = np.zeros_like(member)
    if direction == "H":
        limited[:, segment["read_min"]:segment["read_max"]] = True
    else:
        limited[segment["read_min"]:segment["read_max"], :] = True
    return member & limited


def mask_bounding_box(mask):
    """
    取 bool 陣列中 True 像素的外接矩形。

    輸入：
        mask：bool 陣列
    輸出：
        (x_min, y_min, x_max, y_max)（max 不含）；沒有 True 像素時回傳 None
    """
    rows = np.flatnonzero(mask.any(axis=1))
    columns = np.flatnonzero(mask.any(axis=0))
    if len(rows) == 0:
        return None
    return (int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1)


# ============================================================
# 6. 動態規劃：把段依閱讀順序配給 Ground Truth 的字
# ============================================================

def expected_reading_ratio(slot, direction, aspect_scale):
    """
    一格沿閱讀方向的預期長度（相對於行高）。

    輸入：
        slot：build_slots() 的元素
        direction："H" 或 "V"
        aspect_scale：這張圖的字形比例校正（1 = 方形字；見 calibrate_aspect_scale()）
    輸出：
        (預期比例, 容許誤差)
    """
    if slot["kind"] == SLOT_DIGITS:
        if direction == "H":
            # 橫書：數字並排，每個數字約半個字寬
            expected = settings.AUTO_BOX_DIGIT_WIDTH_RATIO_H * len(slot["chars"])
        else:
            # 直書：一串數字通常橫排在同一格裡（例如「20」）
            expected = settings.AUTO_BOX_DIGIT_ROW_RATIO_V
        return expected * aspect_scale, settings.AUTO_BOX_DIGIT_TOLERANCE
    return settings.AUTO_BOX_CHINESE_EXPECTED_RATIO * aspect_scale, settings.AUTO_BOX_CHINESE_TOLERANCE


def match_cost(slot, segments, line_size, direction, aspect_scale):
    """
    把連續幾段合成一格、配給某個字時的罰分（越小越好）。

    罰分 = ((實際長度 / 行高 − 預期比例) / 容許誤差)²
         + 內部最大空隙太大時的罰分（同一個字內部的空隙通常不大）
    罰分最多 AUTO_BOX_MAX_MATCH_COST：一個字偵測得不好時，不應該讓整串字的配對往前或往後錯開。

    輸入：
        slot：要配的字
        segments：連續的幾段（必須在同一行）
        line_size：行高（直書是欄寬）
        direction："H" 或 "V"
        aspect_scale：字形比例校正
    輸出：
        罰分（float）
    """
    read_min = min(segment["read_min"] for segment in segments)
    read_max = max(segment["read_max"] for segment in segments)
    ratio = (read_max - read_min) / line_size
    expected, tolerance = expected_reading_ratio(slot, direction, aspect_scale)
    cost = ((ratio - expected) / tolerance) ** 2

    largest_gap = 0
    for index in range(1, len(segments)):
        gap = segments[index]["read_min"] - segments[index - 1]["read_max"]
        largest_gap = max(largest_gap, gap)
    gap_ratio = largest_gap / line_size
    if gap_ratio > settings.AUTO_BOX_MAX_INNER_GAP_RATIO:
        cost = cost + ((gap_ratio - settings.AUTO_BOX_MAX_INNER_GAP_RATIO) / 0.15) ** 2
    return min(cost, settings.AUTO_BOX_MAX_MATCH_COST)


def is_small_segment(segment, line_size, labels, direction):
    """
    判斷一段是不是小雜點（長、寬都 < 行高 × AUTO_BOX_SMALL_SEGMENT_RATIO）。

    輸入：
        segment：段
        line_size：行高
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        True／False
    """
    box = mask_bounding_box(segment_pixel_mask(segment, labels, direction))
    if box is None:
        return True
    width = box[2] - box[0]
    height = box[3] - box[1]
    limit = line_size * settings.AUTO_BOX_SMALL_SEGMENT_RATIO
    return width < limit and height < limit


def skip_run_cost(small_flags, is_interior):
    """
    略過連續幾段（同一行）的罰分：
        全部是小雜點 → 每段 AUTO_BOX_SKIP_SMALL_COST；
        有字大小的段 → AUTO_BOX_SKIP_LARGE_COST 只算一次，其餘每段加 AUTO_BOX_SKIP_SMALL_COST
        （一個箭頭常被切成好幾段，不應該因此變得很難略過）；
        而且略過的位置在一行的中間（前後都還有段）時，再加 AUTO_BOX_SKIP_INTERIOR_EXTRA_COST
        （箭頭、符號通常在一行的頭尾，字和字中間很少有不是字的東西）。

    輸入：
        small_flags：這幾段是不是小雜點（list of True／False）
        is_interior：這幾段的前、後在同一行都還有其他段
    輸出：
        罰分
    """
    if all(small_flags):
        return settings.AUTO_BOX_SKIP_SMALL_COST * len(small_flags)
    cost = settings.AUTO_BOX_SKIP_LARGE_COST + settings.AUTO_BOX_SKIP_SMALL_COST * (len(small_flags) - 1)
    if is_interior:
        cost = cost + settings.AUTO_BOX_SKIP_INTERIOR_EXTRA_COST
    return cost


def align_segments_to_slots(segments, slots, line_sizes, labels, direction, aspect_scale=1.0):
    """
    動態規劃：把所有段（依閱讀順序）配給 Ground Truth 的字（依閱讀順序）。

    三種動作：
        1. 連續 1～AUTO_BOX_MAX_SEGMENTS_PER_CHARACTER 段（同一行）合成一格，配給下一個字：罰分 = match_cost()
        2. 略過連續幾段（同一行；雜點、箭頭、符號）：skip_run_cost()
           （一個箭頭可能被切成好幾段，連續略過只算一次大罰分）
        3. 某個字找不到對應的段：AUTO_BOX_MISSING_CHARACTER_COST
    同分時固定保留先算到的動作（配對 → 略過段 → 缺字），結果每次相同。

    輸入：
        segments：所有段（依閱讀順序）
        slots：build_slots() 的結果
        line_sizes：每一行的行高（list，用 segment["line"] 查）
        labels：連通元件編號圖
        direction："H" 或 "V"
        aspect_scale：字形比例校正（1 = 方形字）
    輸出：
        dict：
            total_cost：總罰分
            matches：list of (slot 編號, [段...], 配對罰分)
            skipped：被略過的段（list of (段, 是否是小雜點)）
            missing：找不到對應的字的 slot 編號清單
    """
    segment_count = len(segments)
    slot_count = len(slots)
    infinity = float("inf")

    small_flags = []
    for segment in segments:
        small_flags.append(is_small_segment(segment, line_sizes[segment["line"]], labels, direction))

    # cost[i][j] = 用掉前 i 段、配完前 j 個字的最小罰分
    cost = [[infinity] * (slot_count + 1) for _ in range(segment_count + 1)]
    choice = [[None] * (slot_count + 1) for _ in range(segment_count + 1)]
    cost[0][0] = 0.0

    for i in range(segment_count + 1):
        for j in range(slot_count + 1):
            current = cost[i][j]
            if current == infinity:
                continue
            # 動作 1：段 i..i+m−1 合成一格，配給字 j
            if j < slot_count:
                for merge_count in range(1, settings.AUTO_BOX_MAX_SEGMENTS_PER_CHARACTER + 1):
                    end = i + merge_count
                    if end > segment_count:
                        break
                    group = segments[i:end]
                    if group[-1]["line"] != group[0]["line"]:
                        break
                    value = current + match_cost(slots[j], group, line_sizes[group[0]["line"]], direction,
                                                 aspect_scale)
                    if value < cost[end][j + 1] - 1e-12:
                        cost[end][j + 1] = value
                        choice[end][j + 1] = ("match", merge_count)
            # 動作 2：略過段 i..i+m−1（同一行）
            for skip_count in range(1, settings.AUTO_BOX_MAX_SEGMENTS_PER_CHARACTER + 1):
                end = i + skip_count
                if end > segment_count or segments[end - 1]["line"] != segments[i]["line"]:
                    break
                line_index = segments[i]["line"]
                has_before = i > 0 and segments[i - 1]["line"] == line_index
                has_after = end < segment_count and segments[end]["line"] == line_index
                value = current + skip_run_cost(small_flags[i:end], has_before and has_after)
                if value < cost[end][j] - 1e-12:
                    cost[end][j] = value
                    choice[end][j] = ("skip", skip_count)
            # 動作 3：字 j 找不到對應
            if j < slot_count:
                value = current + settings.AUTO_BOX_MISSING_CHARACTER_COST
                if value < cost[i][j + 1] - 1e-12:
                    cost[i][j + 1] = value
                    choice[i][j + 1] = ("miss", 1)

    # 回溯
    matches = []
    skipped = []
    missing = []
    i = segment_count
    j = slot_count
    while i > 0 or j > 0:
        action, amount = choice[i][j]
        if action == "match":
            group = segments[i - amount:i]
            group_cost = match_cost(slots[j - 1], group, line_sizes[group[0]["line"]], direction, aspect_scale)
            matches.append((j - 1, group, group_cost))
            i = i - amount
            j = j - 1
        elif action == "skip":
            for index in range(i - 1, i - amount - 1, -1):
                skipped.append((segments[index], small_flags[index]))
            i = i - amount
        else:
            missing.append(j - 1)
            j = j - 1
    matches.reverse()
    skipped.reverse()
    missing.reverse()
    return {"total_cost": cost[segment_count][slot_count], "matches": matches,
            "skipped": skipped, "missing": missing}


# ============================================================
# 7. 貼緊筆畫：在每個字自己的小範圍內修整框
# ============================================================

def refine_cell(cell, previous_cell, next_cell, line, strength, labels, direction):
    """
    把一格（一個字或一串數字）的初步範圍修整成貼緊筆畫外緣的像素集合。

    做法：
        1. 這個字的筆畫強度 = 初步筆畫像素的強度第 90 百分位數；
           邊緣門檻 = 筆畫強度 × AUTO_BOX_EDGE_FRACTION（0.5 = 半高寬：對比降到一半的位置）。
        2. 只在小範圍內找：
           a. 離初步筆畫不超過 halo 像素（行高 × AUTO_BOX_REFINE_HALO_RATIO，至少 MIN_PX）：
              邊緣可以往外或往內調整，但不會沿著模糊的邊緣一路長進路牌邊框或隔壁的字；
           b. 閱讀方向不超過前、後一個字的初步範圍；跨行方向不超過這一行的範圍 ± margin。
        3. 範圍內強度 ≥ 門檻的像素，就是這個字的筆畫。
        4. 筆畫碰到 2b 的界線（可能和鄰字、邊框相連，被硬切）→ touches_limit = True。

    輸入：
        cell：一格（含 line、read_min、read_max、labels）
        previous_cell、next_cell：同一行的前、後一格（沒有時為 None）
        line：這一行（含 cross_min、cross_max、size）
        strength：文字強度
        labels：連通元件編號圖
        direction："H" 或 "V"
    輸出：
        (pixel_mask, touches_limit)；初步筆畫是空的時回傳 (None, True)
    """
    coarse = segment_pixel_mask(cell, labels, direction)
    if not coarse.any():
        return None, True

    image_height, image_width = strength.shape
    if direction == "H":
        read_size, cross_size = image_width, image_height
    else:
        read_size, cross_size = image_height, image_width

    peak = float(np.percentile(strength[coarse], 90))
    threshold = peak * settings.AUTO_BOX_EDGE_FRACTION

    # 閱讀方向的硬性界線：不可以超過前、後一個字的初步範圍
    read_lower_limit = 0
    read_upper_limit = read_size
    if previous_cell is not None:
        read_lower_limit = previous_cell["read_max"]
    if next_cell is not None:
        read_upper_limit = next_cell["read_min"]

    margin = max(settings.AUTO_BOX_REFINE_MARGIN_MIN_PX,
                 int(round(line["size"] * settings.AUTO_BOX_REFINE_MARGIN_RATIO)))
    halo = max(settings.AUTO_BOX_REFINE_HALO_MIN_PX,
               int(round(line["size"] * settings.AUTO_BOX_REFINE_HALO_RATIO)))
    coarse_box = mask_bounding_box(coarse)
    coarse_item = add_axis_ranges({"x_min": coarse_box[0], "y_min": coarse_box[1],
                                   "x_max": coarse_box[2], "y_max": coarse_box[3]}, direction)

    # 2b：閱讀方向、跨行方向的界線
    read_min = max(read_lower_limit, coarse_item["read_min"] - margin)
    read_max = min(read_upper_limit, coarse_item["read_max"] + margin)
    cross_min = max(0, min(coarse_item["cross_min"], line["cross_min"]) - margin)
    cross_max = min(cross_size, max(coarse_item["cross_max"], line["cross_max"]) + margin)
    window = np.zeros(strength.shape, dtype=bool)
    x_min, y_min, x_max, y_max = axis_box(read_min, read_max, cross_min, cross_max, direction)
    window[y_min:y_max, x_min:x_max] = True

    # 2a：離初步筆畫不超過 halo 像素（方形膨脹）
    kernel = np.ones((2 * halo + 1, 2 * halo + 1), dtype=np.uint8)
    near_coarse = cv2.dilate(coarse.astype(np.uint8), kernel) > 0

    pixel_mask = (strength >= threshold) & window & near_coarse
    if not pixel_mask.any():
        # 修整後沒有像素（理論上不會發生）：退回初步筆畫
        return coarse, True

    # 4：是否碰到 2b 的界線
    box = mask_bounding_box(pixel_mask)
    item = add_axis_ranges({"x_min": box[0], "y_min": box[1], "x_max": box[2], "y_max": box[3]}, direction)
    touches_limit = (item["read_min"] <= read_min or item["read_max"] >= read_max
                     or item["cross_min"] <= cross_min or item["cross_max"] >= cross_max)
    # 碰到的是圖片邊緣本身時也算（字可能被裁掉）
    return pixel_mask, touches_limit


def split_digits(pixel_mask, digit_count):
    """
    把一串數字的筆畫像素，依左右的空隙切成 digit_count 個數字（數字不論橫書、直書都是左右並排）。

    做法：
        1. 每一欄（x）有沒有筆畫 → 連續有筆畫的欄是一塊。
        2. 塊太多：把空隙最小的兩塊合併，直到剛好 digit_count 塊。
        3. 塊太少：把最寬的一塊在中間一半範圍內筆畫最少的欄切開（標記為強制切開）。

    輸入：
        pixel_mask：這串數字的筆畫像素（bool 陣列）
        digit_count：數字個數
    輸出：
        (list of 每個數字的 bool 陣列, 是否強制切開)
    """
    column_counts = pixel_mask.sum(axis=0)
    pieces = []
    start = None
    for x in range(len(column_counts)):
        if column_counts[x] > 0 and start is None:
            start = x
        if column_counts[x] == 0 and start is not None:
            pieces.append([start, x])
            start = None
    if start is not None:
        pieces.append([start, len(column_counts)])

    forced = False
    while len(pieces) > digit_count:
        # 合併空隙最小的相鄰兩塊
        smallest = 0
        for index in range(1, len(pieces) - 1):
            gap = pieces[index + 1][0] - pieces[index][1]
            if gap < pieces[smallest + 1][0] - pieces[smallest][1]:
                smallest = index
        pieces[smallest] = [pieces[smallest][0], pieces[smallest + 1][1]]
        del pieces[smallest + 1]

    while 0 < len(pieces) < digit_count:
        widest = 0
        for index in range(len(pieces)):
            if pieces[index][1] - pieces[index][0] > pieces[widest][1] - pieces[widest][0]:
                widest = index
        left, right = pieces[widest]
        if right - left < 2:
            break
        forced = True
        # 在中間一半的範圍內找筆畫最少的欄切開
        search_start = left + max(1, (right - left) // 4)
        search_end = max(search_start + 1, right - max(1, (right - left) // 4))
        cut = search_start
        for x in range(search_start, search_end):
            if column_counts[x] < column_counts[cut]:
                cut = x
        pieces[widest] = [left, cut]
        pieces.insert(widest + 1, [cut, right])

    masks = []
    for left, right in pieces:
        piece_mask = np.zeros_like(pixel_mask)
        piece_mask[:, left:right] = pixel_mask[:, left:right]
        masks.append(piece_mask)
    return masks, forced


# ============================================================
# 8. 一種設定（亮暗 × 核大小）的完整流程
# ============================================================

def run_configuration(gray, polarity, kernel_size, direction, slots):
    """
    用一種亮暗與背景核大小，完成「強度 → 二值化 → 分行 → 切段 → 配字」。

    輸入：
        gray：灰階
        polarity："dark_text" 或 "light_text"
        kernel_size：背景核大小
        direction："H" 或 "V"
        slots：build_slots() 的結果
    輸出：
        dict：polarity、kernel_size、threshold、strength、labels、lines、segments、alignment、score
              score = 動態規劃總罰分 / 格數（越小越好；沒有任何元件時為無限大）
    """
    strength = compute_text_strength(gray, polarity, kernel_size)
    threshold, labels, components, recovered = choose_detection_threshold(strength)
    result = {"polarity": polarity, "kernel_size": kernel_size, "threshold": threshold,
              "gray": gray, "strength": strength, "labels": labels, "lines": [], "segments": [],
              "alignment": None, "score": float("inf"), "oversize_count": 0}
    if threshold is None or len(components) == 0:
        return result

    for component in components + recovered:
        add_axis_ranges(component, direction)
    lines, oversize = group_into_lines(components, direction)
    attach_recovered_components(lines, recovered)

    line_segments = []
    for line_index, line in enumerate(lines):
        segments_in_line = build_segments(line, line_index)
        line["size"] = estimate_line_size(segments_in_line, labels, direction)
        line_segments.append(segments_in_line)
    classify_lines(lines)

    segments = []
    line_sizes = []
    for line_index, line in enumerate(lines):
        line_sizes.append(line["size"])
        if line["status"] == "excluded":
            continue
        for segment in line_segments[line_index]:
            for piece in cut_segment_at_valleys(segment, line["size"], labels, direction):
                segments.extend(split_long_segment(piece, line["size"], labels, direction))

    # 第一次配字假設方形字；再用配到的中文字實際比例校正一次（例如影片畫面被左右拉寬時，字不是方的）
    alignment = align_segments_to_slots(segments, slots, line_sizes, labels, direction, 1.0)
    aspect_scale = calibrate_aspect_scale(alignment, slots, line_sizes)
    if aspect_scale != 1.0:
        alignment = align_segments_to_slots(segments, slots, line_sizes, labels, direction, aspect_scale)
    result["lines"] = lines
    result["segments"] = segments
    result["alignment"] = alignment
    result["aspect_scale"] = aspect_scale
    result["oversize_count"] = len(oversize)
    result["score"] = alignment["total_cost"] / max(1, len(slots))
    return result


def calibrate_aspect_scale(alignment, slots, line_sizes):
    """
    字形比例校正：第一次配字後，取配到的中文字（含 ?）「閱讀方向長度 / 行高」的中位數，
    除以預設比例（AUTO_BOX_CHINESE_EXPECTED_RATIO），限制在 AUTO_BOX_ASPECT_SCALE_MIN～MAX。
    配到的中文字少於 2 個，或校正量很小（< 5%）時不校正（回傳 1.0）。

    輸入：
        alignment：align_segments_to_slots() 的結果
        slots：build_slots() 的結果
        line_sizes：每一行的行高
    輸出：
        校正倍數（float）
    """
    ratios = []
    for slot_index, group, _ in alignment["matches"]:
        if slots[slot_index]["kind"] == SLOT_DIGITS:
            continue
        read_min = min(segment["read_min"] for segment in group)
        read_max = max(segment["read_max"] for segment in group)
        line_size = line_sizes[group[0]["line"]]
        if line_size > 0:
            ratios.append((read_max - read_min) / line_size)
    if len(ratios) < 2:
        return 1.0
    scale = float(np.median(ratios)) / settings.AUTO_BOX_CHINESE_EXPECTED_RATIO
    scale = min(max(scale, settings.AUTO_BOX_ASPECT_SCALE_MIN), settings.AUTO_BOX_ASPECT_SCALE_MAX)
    if abs(scale - 1.0) < 0.05:
        return 1.0
    return scale


def candidate_kernel_sizes(width, height):
    """
    這張圖可以試的背景核大小：AUTO_BOX_KERNEL_SIZES 中不超過圖片短邊的值（至少保留一個）。

    輸入：
        width、height：圖片寬、高
    輸出：
        list of 奇數
    """
    short_side = min(width, height)
    sizes = [size for size in settings.AUTO_BOX_KERNEL_SIZES if size <= short_side]
    if len(sizes) == 0:
        smallest = short_side if short_side % 2 == 1 else short_side - 1
        sizes = [max(3, smallest)]
    return sizes


# ============================================================
# 9. 把配字結果變成框（含數字切分與 low_confidence 判斷）
# ============================================================

def refinement_strength(configuration):
    """
    修整框（找筆畫邊緣）用的文字強度。

    偵測時選出的背景核可能比字小（例如字很密、互相黏在一起時，小核的配字分數比較好）；
    核比字小時，字中間的強度會被低估，邊緣位置不準。所以修整框時另外用
    「核 = 文字行高（直書是欄寬）最大值 × AUTO_BOX_REFINE_KERNEL_RATIO」重新計算強度
    （至少和偵測用的核一樣大，最大不超過圖片長邊）。

    輸入：
        configuration：run_configuration() 的結果
    輸出：
        float32 文字強度陣列
    """
    gray = configuration["gray"]
    line_sizes = [line["size"] for line in configuration["lines"] if line.get("status") != "excluded"]
    kernel_size = configuration["kernel_size"]
    if len(line_sizes) > 0:
        kernel_size = max(kernel_size, int(round(max(line_sizes) * settings.AUTO_BOX_REFINE_KERNEL_RATIO)))
    kernel_size = min(kernel_size, max(gray.shape))
    if kernel_size % 2 == 0:
        kernel_size = kernel_size + 1
    return compute_text_strength(gray, configuration["polarity"], kernel_size)


def build_boxes_from_configuration(configuration, slots, direction):
    """
    把最佳設定的配字結果，變成依閱讀順序排列的框清單，並判斷每個框是否 low_confidence。

    輸入：
        configuration：run_configuration() 的結果
        slots：build_slots() 的結果
        direction："H" 或 "V"
    輸出：
        (boxes, image_reasons)
        boxes：list of dict：char_text、x_min、y_min、x_max、y_max、confidence_flag、reasons（list）
        image_reasons：整張圖層級的說明（例如略過了什麼、哪些字找不到）
    """
    alignment = configuration["alignment"]
    lines = configuration["lines"]
    labels = configuration["labels"]
    strength = refinement_strength(configuration)
    image_reasons = []

    # 每一格（依閱讀順序）
    cells = []
    for slot_index, group, group_cost in alignment["matches"]:
        cell_labels = []
        for segment in group:
            for label in segment["labels"]:
                if label not in cell_labels:
                    cell_labels.append(label)
        # 這一格的頭或尾是「切在筆畫上」→ 和相鄰的字連在一起
        ink_cut = group[0].get("ink_cut_before", False) or group[-1].get("ink_cut_after", False)
        cells.append({"slot_index": slot_index, "line": group[0]["line"],
                      "read_min": min(segment["read_min"] for segment in group),
                      "read_max": max(segment["read_max"] for segment in group),
                      "labels": cell_labels, "ink_cut": ink_cut,
                      "match_cost": group_cost, "reasons": []})

    # 和「字找不到」「略過字大小的東西」相鄰的格 → low_confidence
    for slot_index in alignment["missing"]:
        text = "".join(slots[slot_index]["chars"])
        image_reasons.append(f"第 {slot_index + 1} 格「{text}」找不到對應的筆畫，沒有產生框")
        for cell in cells:
            if abs(cell["slot_index"] - slot_index) == 1:
                cell["reasons"].append(f"相鄰的「{text}」找不到對應的筆畫，切分可能有誤")
    for segment, small in alignment["skipped"]:
        if small:
            continue
        box = mask_bounding_box(segment_pixel_mask(segment, labels, direction))
        image_reasons.append(f"略過一段字大小的筆畫（x {box[0]}～{box[2]}、y {box[1]}～{box[3]}），"
                             "判斷不是 Ground Truth 中的字（可能是箭頭或符號）")
        neighbors = [cell for cell in cells if cell["line"] == segment["line"]]
        before = [cell for cell in neighbors if cell["read_max"] <= segment["read_min"]]
        after = [cell for cell in neighbors if cell["read_min"] >= segment["read_max"]]
        if len(before) > 0:
            before[-1]["reasons"].append("旁邊有一段被略過的筆畫（可能是符號，也可能是漏掉的字）")
        if len(after) > 0:
            after[0]["reasons"].append("旁邊有一段被略過的筆畫（可能是符號，也可能是漏掉的字）")

    boxes = []
    for position, cell in enumerate(cells):
        line = lines[cell["line"]]
        previous_cell = None
        next_cell = None
        if position > 0 and cells[position - 1]["line"] == cell["line"]:
            previous_cell = cells[position - 1]
        if position + 1 < len(cells) and cells[position + 1]["line"] == cell["line"]:
            next_cell = cells[position + 1]

        reasons = list(cell["reasons"])
        if cell["ink_cut"]:
            reasons.append("筆畫和相鄰的字連在一起，在筆畫最細的地方切開")
        if cell["match_cost"] > settings.AUTO_BOX_LOW_CONFIDENCE_MATCH_COST:
            reasons.append("框的長度和預期的字大小差很多（可能多框或少框了部件）")
        if line.get("status") == "uncertain":
            reasons.append("這一行的行高介於中文和英文之間，可能是英文")

        pixel_mask, touches_limit = refine_cell(cell, previous_cell, next_cell, line, strength, labels, direction)
        if pixel_mask is None:
            image_reasons.append(f"第 {cell['slot_index'] + 1} 格沒有筆畫像素，沒有產生框")
            continue
        if touches_limit:
            reasons.append("筆畫碰到修整範圍的邊界（可能和相鄰的字或路牌邊框相連）")

        slot = slots[cell["slot_index"]]
        if slot["kind"] == SLOT_DIGITS and len(slot["chars"]) > 1:
            digit_masks, forced = split_digits(pixel_mask, len(slot["chars"]))
            if forced or len(digit_masks) != len(slot["chars"]):
                reasons.append("數字之間沒有空隙，依寬度強制切開")
            for digit_index, digit_mask in enumerate(digit_masks):
                box = mask_bounding_box(digit_mask)
                if box is None or digit_index >= len(slot["chars"]):
                    continue
                boxes.append(make_box_record(slot["chars"][digit_index], box, reasons))
            if len(digit_masks) < len(slot["chars"]):
                image_reasons.append(f"數字「{''.join(slot['chars'])}」只切出 {len(digit_masks)} 個框")
        else:
            boxes.append(make_box_record(slot["chars"][0], mask_bounding_box(pixel_mask), reasons))
    return boxes, image_reasons


def make_box_record(char_text, box, reasons):
    """
    建立一個框的紀錄。

    輸入：
        char_text：字
        box：(x_min, y_min, x_max, y_max)
        reasons：low_confidence 的原因（空清單 = normal）
    輸出：
        dict：char_text、x_min、y_min、x_max、y_max、confidence_flag、reasons
    """
    unique_reasons = []
    for reason in reasons:
        if reason not in unique_reasons:
            unique_reasons.append(reason)
    flag = "low_confidence" if len(unique_reasons) > 0 else "normal"
    return {"char_text": char_text, "x_min": int(box[0]), "y_min": int(box[1]),
            "x_max": int(box[2]), "y_max": int(box[3]),
            "confidence_flag": flag, "reasons": unique_reasons}


# ============================================================
# 10. 一張圖片：試所有設定，選最佳結果
# ============================================================

def flag_size_outliers(boxes):
    """
    同一張圖的中文字大小通常差不多。中文字（含 ?）框的寬或高 > 中位數 × AUTO_BOX_OUTLIER_LARGE_RATIO
    （可能多框到邊框或雜訊），或 < 中位數 × AUTO_BOX_OUTLIER_SMALL_RATIO（可能只框到一部分）時，
    加上 low_confidence 原因。中文字框少於 3 個時不判斷。數字不判斷（數字本來就比較窄）。

    輸入：
        boxes：框的清單（會直接修改 reasons）
    輸出：
        無
    """
    chinese_boxes = [box for box in boxes if not character_stats.is_digit_character(box["char_text"])]
    if len(chinese_boxes) < 3:
        return
    median_width = float(np.median([box["x_max"] - box["x_min"] for box in chinese_boxes]))
    median_height = float(np.median([box["y_max"] - box["y_min"] for box in chinese_boxes]))
    for box in chinese_boxes:
        width = box["x_max"] - box["x_min"]
        height = box["y_max"] - box["y_min"]
        too_large = (width > median_width * settings.AUTO_BOX_OUTLIER_LARGE_RATIO
                     or height > median_height * settings.AUTO_BOX_OUTLIER_LARGE_RATIO)
        too_small = (width < median_width * settings.AUTO_BOX_OUTLIER_SMALL_RATIO
                     or height < median_height * settings.AUTO_BOX_OUTLIER_SMALL_RATIO)
        if too_large:
            box["reasons"].append("框比這張圖其他字大很多（可能框到邊框或雜訊）")
        if too_small:
            box["reasons"].append("框比這張圖其他字小很多（可能只框到字的一部分）")
        if too_large or too_small:
            box["confidence_flag"] = "low_confidence"


def character_has_latin(text):
    """
    判斷文字（正規化後）有沒有英文字母。

    輸入：
        text：字串
    輸出：
        True／False
    """
    normalized = ocr_evaluation.normalize_text(text)
    for character in normalized:
        if ("A" <= character <= "Z") or ("a" <= character <= "z"):
            return True
    return False


def generate_boxes(image_bgr, direction, ground_truth_text):
    """
    對一張圖片自動產生字元框草稿。

    輸入：
        image_bgr：image_io.read_image() 讀出的 8-bit BGR 陣列
        direction：sign_roi.csv 的 text_direction（"H"、"V"、"MIXED"）
        ground_truth_text：verified 的 final_ground_truth_text（不可含 *，呼叫前先檢查）
    輸出：
        dict：
            boxes：框（依閱讀順序，char_text 已依 Ground Truth 指定）
            expected_count：N（中文字 + 數字 + ?）
            polarity、kernel_size、threshold、score、layout_direction（實際使用的方向）
            excluded_line_count：整行不框的行數（英文或其他小字）
            image_reasons：整張圖層級的說明
    """
    slots = build_slots(ground_truth_text)
    expected_count = count_slot_characters(slots)
    result = {"boxes": [], "expected_count": expected_count, "polarity": None, "kernel_size": None,
              "threshold": None, "score": None, "layout_direction": None,
              "excluded_line_count": 0, "image_reasons": []}
    if expected_count == 0:
        result["image_reasons"].append("Ground Truth 沒有中文字、數字或 ?")
        return result

    gray = to_gray(image_bgr)
    height, width = gray.shape
    direction = str(direction).strip().upper()
    if direction in ("H", "V"):
        layout_directions = [direction]
    else:
        # MIXED（或未填）：橫書、直書都試，取罰分低的；閱讀順序無法確定，全部標記 low_confidence
        layout_directions = ["H", "V"]

    best = None
    best_by_polarity = {}
    for layout_direction in layout_directions:
        for polarity in POLARITIES:
            for kernel_size in candidate_kernel_sizes(width, height):
                configuration = run_configuration(gray, polarity, kernel_size, layout_direction, slots)
                configuration["layout_direction"] = layout_direction
                if best is None or configuration["score"] < best["score"]:
                    best = configuration
                previous = best_by_polarity.get(polarity)
                if previous is None or configuration["score"] < previous["score"]:
                    best_by_polarity[polarity] = configuration

    result["polarity"] = best["polarity"]
    result["kernel_size"] = best["kernel_size"]
    result["threshold"] = best["threshold"]
    result["score"] = best["score"]
    result["layout_direction"] = best["layout_direction"]
    if best["alignment"] is None:
        result["image_reasons"].append("找不到任何可能是字的筆畫")
        return result

    boxes, image_reasons = build_boxes_from_configuration(best, slots, best["layout_direction"])

    # 整張圖層級的不確定：所有框都標記 low_confidence
    global_reasons = []
    other_polarity = "light_text" if best["polarity"] == "dark_text" else "dark_text"
    other_score = best_by_polarity[other_polarity]["score"]
    if other_score - best["score"] < settings.AUTO_BOX_POLARITY_MARGIN * max(other_score, 1e-9):
        global_reasons.append("亮暗判斷不確定（暗字亮底與亮字暗底的分數接近）")
    if direction not in ("H", "V"):
        layout_name = "橫書" if best["layout_direction"] == "H" else "直書"
        global_reasons.append(f"文字方向是 {direction or '空白'}，閱讀順序無法確定（自動選用{layout_name}的順序）")
    excluded_lines = [line for line in best["lines"] if line["status"] == "excluded"]
    result["excluded_line_count"] = len(excluded_lines)
    if character_has_latin(ground_truth_text) and len(excluded_lines) == 0:
        global_reasons.append("Ground Truth 有英文，但沒有找到可以排除的英文行（英文可能被當成中文框選）")
    if len(boxes) != expected_count:
        global_reasons.append(f"自動框數 {len(boxes)} 和 Ground Truth 字數 {expected_count} 不一致")

    flag_size_outliers(boxes)
    for box in boxes:
        for reason in global_reasons:
            if reason not in box["reasons"]:
                box["reasons"].append(reason)
        if len(box["reasons"]) > 0:
            box["confidence_flag"] = "low_confidence"

    result["boxes"] = boxes
    result["image_reasons"] = global_reasons + image_reasons
    return result


# ============================================================
# 11. 階段入口：對 Pilot 圖片產生草稿，寫入 character_boxes.csv
# ============================================================

def decide_skip_reason(review_row, roi_row, current_sha256, existing_boxes, problems, regenerate_untouched):
    """
    判斷一張 Pilot 圖片要不要跳過（不產生自動框）。

    跳過的情況（PROGRESS.md D25）：
        - Ground Truth 不是 verified、是空的、或含 *（字數不明）
        - image_review.csv／sign_roi.csv 記錄的 SHA256 和目前圖片不同（Ground Truth 或文字方向可能過期）
        - 已經有使用者手動 verified 的框
        - 已經有任何其他字元框（不覆蓋人工資料）；
          例外：regenerate_untouched = True，而且這張圖的框全部是「自動產生、沒改過、仍是 draft」時，重新產生
        - character_boxes.csv 中這張圖有無法讀取的列

    輸入：
        review_row：image_review.csv 中這張圖的列（沒有時為 None）
        roi_row：sign_roi.csv 中這張圖的列（沒有時為 None）
        current_sha256：目前圖片的 SHA256
        existing_boxes：character_boxes.csv 中這張圖既有的框
        problems：這張圖無法讀取的列
        regenerate_untouched：是否重新產生「全部沒改過的自動草稿」
    輸出：
        跳過原因（字串）；不跳過時回傳 None
    """
    if review_row is None:
        return "image_review.csv 沒有這張圖"
    if review_row.get("review_status") != "verified":
        return "Ground Truth 尚未 verified"
    if review_row.get("sha256") != current_sha256:
        return "image_review.csv 的 SHA256 和目前圖片不同（Ground Truth 可能過期）"
    ground_truth = review_row.get("final_ground_truth_text", "")
    if ocr_evaluation.normalize_text(ground_truth) == "":
        return "Ground Truth 是空的"
    if "*" in ground_truth:
        return "Ground Truth 含 *（字數不明的段落）"
    if roi_row is not None and roi_row.get("sha256") != current_sha256:
        return "sign_roi.csv 的 SHA256 和目前圖片不同（text_direction 可能過期）"
    if len(problems) > 0:
        return "character_boxes.csv 中這張圖有無法讀取的列"

    manual_verified = 0
    untouched_auto = 0
    for box in existing_boxes:
        if box["annotation_method"] == character_annotation.METHOD_MANUAL and box["box_status"] == "verified":
            manual_verified = manual_verified + 1
        if box["annotation_method"] == character_annotation.METHOD_AUTO_DRAFT and box["box_status"] == "draft":
            untouched_auto = untouched_auto + 1
    if manual_verified > 0:
        return f"已有手動 verified 的框（{manual_verified} 個）"
    if len(existing_boxes) > 0:
        if regenerate_untouched and untouched_auto == len(existing_boxes):
            return None
        return f"已有字元框（{len(existing_boxes)} 個），不覆蓋人工資料"
    if count_target_characters(ground_truth) == 0:
        return "Ground Truth 沒有中文字、數字或 ?"
    return None


def boxes_to_csv_boxes(boxes):
    """
    把 generate_boxes() 的框轉成 character_annotation 使用的框格式（存檔用）。
    一律 box_status = draft、annotation_method = auto_draft；auto_* = 產生時的座標。
    **程式絕對不會把自動框設成 verified。**

    輸入：
        boxes：generate_boxes() 的 boxes
    輸出：
        list of 框（dict）
    """
    csv_boxes = []
    for box in boxes:
        csv_box = {"char_text": box["char_text"],
                   "x_min": box["x_min"], "y_min": box["y_min"], "x_max": box["x_max"], "y_max": box["y_max"],
                   "box_status": "draft",
                   "annotator": character_annotation.AUTO_ANNOTATOR,
                   "notes": "",
                   "annotation_method": character_annotation.METHOD_AUTO_DRAFT,
                   "confidence_flag": box["confidence_flag"],
                   "auto_x_min": box["x_min"], "auto_y_min": box["y_min"],
                   "auto_x_max": box["x_max"], "auto_y_max": box["y_max"],
                   "auto_reason": "；".join(box["reasons"]) if len(box["reasons"]) > 0 else settings.NA_VALUE,
                   "extra": {}}
        csv_boxes.append(csv_box)
    return csv_boxes


def run_auto_boxes(run_id, regenerate_untouched=False, boxes_csv=None, pilot_csv=None,
                   review_csv=None, roi_csv=None):
    """
    對 pilot_images.csv 的圖片自動產生字元框草稿，寫入 character_boxes.csv（寫入前自動備份）。
    只新增（或依 regenerate_untouched 重新產生）符合條件的圖片，其他圖片的列一個字都不改
    （舊版的列只補上新欄位：annotation_method = manual，其餘新欄位 NA）。

    輸入：
        run_id：Run ID
        regenerate_untouched：True 時，框全部是「沒改過的 auto_draft」的圖片會重新產生
        boxes_csv、pilot_csv、review_csv、roi_csv：路徑；None 時使用 settings 的正式路徑（測試時可指定）
    輸出：
        dict：images（每張圖的結果清單）、generated、skipped、backup_path
    """
    if boxes_csv is None:
        boxes_csv = settings.CHARACTER_BOXES_CSV
    if pilot_csv is None:
        pilot_csv = settings.PILOT_IMAGES_CSV
    if review_csv is None:
        review_csv = settings.IMAGE_REVIEW_CSV
    if roi_csv is None:
        roi_csv = settings.SIGN_ROI_CSV

    pilot_ids = character_annotation.load_pilot_image_ids(pilot_csv)
    if len(pilot_ids) == 0:
        print(f"[auto_boxes] {pilot_csv} 不存在或沒有圖片，不產生任何框。")
        return {"images": [], "generated": 0, "skipped": 0, "backup_path": None}

    review_by_id = {}
    for row in file_utils.read_csv_rows(review_csv)[1]:
        review_by_id[row.get("image_id", "")] = row
    roi_by_id = {}
    for row in file_utils.read_csv_rows(roi_csv)[1]:
        roi_by_id[row.get("image_id", "")] = row
    fieldnames, all_rows = file_utils.read_csv_rows(boxes_csv)

    results = []
    new_rows_by_image = {}
    for position, image_id in enumerate(pilot_ids):
        prefix = f"[auto_boxes] ({position + 1}/{len(pilot_ids)}) {image_id}"
        item = {"image_id": image_id, "status": "skipped", "expected_count": None, "box_count": 0,
                "low_confidence_count": 0, "reasons": [], "polarity": None, "kernel_size": None}
        try:
            read_result = image_io.read_image(image_io.image_id_to_path(image_id))
        except image_io.ImageReadError as error:
            item["reasons"].append(f"無法讀取圖片：{error}")
            file_utils.log_error(run_id, image_id, "auto_boxes", error)
            print(f"{prefix}：跳過（無法讀取圖片）")
            results.append(item)
            continue

        review_row = review_by_id.get(image_id)
        roi_row = roi_by_id.get(image_id)
        existing_boxes, problems = character_annotation.rows_to_boxes(all_rows, image_id)
        skip_reason = decide_skip_reason(review_row, roi_row, read_result["sha256"], existing_boxes,
                                         problems, regenerate_untouched)
        if review_row is not None and "*" not in review_row.get("final_ground_truth_text", ""):
            item["expected_count"] = count_target_characters(review_row.get("final_ground_truth_text", ""))
        if skip_reason is not None:
            item["reasons"].append(skip_reason)
            print(f"{prefix}：跳過（{skip_reason}）")
            results.append(item)
            continue

        direction = ""
        if roi_row is not None:
            direction = roi_row.get("text_direction", "")
        generated = generate_boxes(read_result["image"], direction, review_row.get("final_ground_truth_text", ""))
        csv_boxes = boxes_to_csv_boxes(generated["boxes"])
        rows = []
        for index, box in enumerate(csv_boxes):
            rows.append(character_annotation.box_to_row(image_id, read_result["sha256"], index + 1, box))
        new_rows_by_image[image_id] = rows

        low_count = 0
        for box in generated["boxes"]:
            if box["confidence_flag"] == "low_confidence":
                low_count = low_count + 1
        item.update({"status": "generated", "expected_count": generated["expected_count"],
                     "box_count": len(generated["boxes"]), "low_confidence_count": low_count,
                     "reasons": generated["image_reasons"], "polarity": generated["polarity"],
                     "kernel_size": generated["kernel_size"], "boxes": generated["boxes"],
                     "direction": direction})
        print(f"{prefix}：自動框 {len(generated['boxes'])}／N = {generated['expected_count']}／"
              f"low_confidence {low_count}（{POLARITY_NAMES.get(generated['polarity'], 'NA')}，"
              f"背景核 {generated['kernel_size']} px）")
        for reason in generated["image_reasons"]:
            print(f"{prefix}：  - {reason}")
        results.append(item)

    backup_path = None
    if len(new_rows_by_image) > 0:
        for row in all_rows:
            character_annotation.fill_missing_new_columns(row)
        merged_rows = all_rows
        for image_id, rows in new_rows_by_image.items():
            merged_rows = character_annotation.replace_image_rows(merged_rows, image_id, rows)
        output_columns = list(character_annotation.CHARACTER_BOX_COLUMNS)
        for name in fieldnames:
            if name not in output_columns:
                output_columns.append(name)
        backup_path = file_utils.write_human_csv(boxes_csv, output_columns, merged_rows)
        print(f"[auto_boxes] 已寫入 {boxes_csv}（全部是 draft）；寫入前的備份：{backup_path}")
    else:
        print("[auto_boxes] 沒有任何圖片需要產生框，character_boxes.csv 沒有改變。")

    generated_count = len(new_rows_by_image)
    print(f"[auto_boxes] 產生 {generated_count} 張、跳過 {len(results) - generated_count} 張。"
          "自動框一律是 draft：請在框選工具中逐框檢查後，自己標成 verified。")
    return {"images": results, "generated": generated_count, "skipped": len(results) - generated_count,
            "backup_path": str(backup_path) if backup_path is not None else None}
