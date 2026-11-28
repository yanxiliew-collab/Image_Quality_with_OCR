"""
測試 sign_roi.csv 的合併規則（PROGRESS.md D9：ROI = 整張圖，只標 SINGLE／COMPOSITE）。
"""

from config import settings
import file_utils
import sign_roi


def test_new_rows_leave_roi_type_blank():
    rows, new_ids, warnings = sign_roi.merge_sign_roi_rows([], {"b.png": "sha_b", "a.png": "sha_a"})
    assert new_ids == ["a.png", "b.png"]
    assert rows[0] == {"image_id": "a.png", "sha256": "sha_a", "roi_type": "", "notes": ""}
    assert warnings == []


def test_existing_rows_never_changed():
    existing = [{"image_id": "a.png", "sha256": "old", "roi_type": "SINGLE", "notes": "人工"},
                {"image_id": "gone.png", "sha256": "x", "roi_type": "COMPOSITE", "notes": ""}]
    rows, new_ids, warnings = sign_roi.merge_sign_roi_rows(existing, {"a.png": "new"})
    assert rows[0] == existing[0]           # SHA256 改變也不修改
    assert rows[1] == existing[1]           # 圖片消失也不刪除
    assert new_ids == []
    assert len(warnings) == 2


def test_invalid_roi_types_are_reported():
    rows = [{"image_id": "a.png", "roi_type": "SINGLE"},
            {"image_id": "b.png", "roi_type": ""},
            {"image_id": "c.png", "roi_type": "single"},
            {"image_id": "d.png", "roi_type": "MULTI"}]
    assert sign_roi.find_invalid_roi_types(rows) == [("c.png", "single"), ("d.png", "MULTI")]


def test_update_keeps_user_columns_and_backs_up(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    path = tmp_path / "sign_roi.csv"

    # 第一次：建立檔案，空白欄位寫出時仍是空白（不是 NA）
    result = sign_roi.update_sign_roi({"a.png": "sha_a"}, csv_path=path)
    assert result["new_rows"] == 1
    _, rows = file_utils.read_csv_rows(path)
    assert rows[0]["roi_type"] == ""

    # 使用者填寫 roi_type 並新增自己的欄位
    file_utils.write_csv_rows(path, ["image_id", "sha256", "roi_type", "notes", "my_col"],
                              [{"image_id": "a.png", "sha256": "sha_a", "roi_type": "SINGLE",
                                "notes": "", "my_col": "x"}])

    # 沒有新圖片 → 不寫入
    before = path.read_bytes()
    sign_roi.update_sign_roi({"a.png": "sha_a"}, csv_path=path)
    assert path.read_bytes() == before

    # 有新圖片 → 只新增一列，既有列與使用者欄位保留，並先備份
    sign_roi.update_sign_roi({"a.png": "sha_a", "b.png": "sha_b"}, csv_path=path)
    fieldnames, rows = file_utils.read_csv_rows(path)
    assert fieldnames[-1] == "my_col"
    assert rows[0]["roi_type"] == "SINGLE"
    assert rows[0]["my_col"] == "x"
    assert rows[1]["image_id"] == "b.png"
    assert rows[1]["roi_type"] == ""
    assert len(list((tmp_path / "backup").iterdir())) == 1
