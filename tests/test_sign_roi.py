"""
測試 sign_roi.csv 的合併規則（PROGRESS.md D9、D19：ROI = 整張圖，只標 SINGLE／COMPOSITE 與文字方向）。
"""

from config import settings
import file_utils
import sign_roi


def test_new_rows_leave_human_columns_blank():
    rows, new_ids, warnings = sign_roi.merge_sign_roi_rows([], {"b.png": "sha_b", "a.png": "sha_a"})
    assert new_ids == ["a.png", "b.png"]
    assert rows[0] == {"image_id": "a.png", "sha256": "sha_a", "roi_type": "",
                       "text_direction": "", "notes": ""}
    assert warnings == []


def test_existing_rows_never_changed():
    existing = [{"image_id": "a.png", "sha256": "old", "roi_type": "SINGLE", "text_direction": "V", "notes": "人工"},
                {"image_id": "gone.png", "sha256": "x", "roi_type": "COMPOSITE", "text_direction": "", "notes": ""}]
    expected = [dict(row) for row in existing]
    rows, new_ids, warnings = sign_roi.merge_sign_roi_rows(existing, {"a.png": "new"})
    assert rows == expected                 # SHA256 改變、圖片消失都不修改
    assert new_ids == []
    assert len(warnings) == 2


def test_invalid_values_are_reported():
    rows = [{"image_id": "a.png", "roi_type": "SINGLE", "text_direction": "H"},
            {"image_id": "b.png", "roi_type": "", "text_direction": ""},
            {"image_id": "c.png", "roi_type": "single", "text_direction": "MIXED"},
            {"image_id": "d.png", "roi_type": "MULTI", "text_direction": "v"}]
    assert sign_roi.find_invalid_values(rows) == [("c.png", "roi_type", "single"),
                                                  ("d.png", "roi_type", "MULTI"),
                                                  ("d.png", "text_direction", "v")]


def test_old_file_gets_blank_text_direction_column(tmp_path, monkeypatch):
    """舊版檔案（沒有 text_direction）：補上空白欄位，其他值一個字都不改。"""
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    path = tmp_path / "sign_roi.csv"
    file_utils.write_csv_rows(path, ["image_id", "sha256", "roi_type", "notes"],
                              [{"image_id": "a.png", "sha256": "sha_a", "roi_type": "SINGLE", "notes": "人工"}])

    result = sign_roi.update_sign_roi({"a.png": "sha_a"}, csv_path=path)
    assert result["added_columns"] == ["text_direction"]
    fieldnames, rows = file_utils.read_csv_rows(path)
    assert fieldnames == ["image_id", "sha256", "roi_type", "text_direction", "notes"]
    assert rows[0] == {"image_id": "a.png", "sha256": "sha_a", "roi_type": "SINGLE",
                       "text_direction": "", "notes": "人工"}
    assert len(list((tmp_path / "backup").iterdir())) == 1

    # 再執行一次：沒有新圖片、沒有缺欄位 → 不寫入
    before = path.read_bytes()
    assert sign_roi.update_sign_roi({"a.png": "sha_a"}, csv_path=path)["added_columns"] == []
    assert path.read_bytes() == before


def test_update_keeps_user_columns_and_backs_up(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    path = tmp_path / "sign_roi.csv"

    # 第一次：建立檔案，空白欄位寫出時仍是空白（不是 NA）
    result = sign_roi.update_sign_roi({"a.png": "sha_a"}, csv_path=path)
    assert result["new_rows"] == 1
    _, rows = file_utils.read_csv_rows(path)
    assert rows[0]["roi_type"] == "" and rows[0]["text_direction"] == ""

    # 使用者填寫並新增自己的欄位
    file_utils.write_csv_rows(path, sign_roi.SIGN_ROI_COLUMNS + ["my_col"],
                              [{"image_id": "a.png", "sha256": "sha_a", "roi_type": "SINGLE",
                                "text_direction": "H", "notes": "", "my_col": "x"}])

    # 沒有新圖片 → 不寫入
    before = path.read_bytes()
    sign_roi.update_sign_roi({"a.png": "sha_a"}, csv_path=path)
    assert path.read_bytes() == before

    # 有新圖片 → 只新增一列，既有列與使用者欄位保留，並先備份
    sign_roi.update_sign_roi({"a.png": "sha_a", "b.png": "sha_b"}, csv_path=path)
    fieldnames, rows = file_utils.read_csv_rows(path)
    assert fieldnames[-1] == "my_col"
    assert rows[0]["roi_type"] == "SINGLE" and rows[0]["text_direction"] == "H"
    assert rows[0]["my_col"] == "x"
    assert rows[1]["image_id"] == "b.png"
    assert rows[1]["roi_type"] == "" and rows[1]["text_direction"] == ""
    assert len(list((tmp_path / "backup").iterdir())) == 1
