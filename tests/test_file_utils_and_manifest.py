"""
測試 CSV 規則（NA、utf-8-sig、備份、編碼錯誤）與 image_manifest.csv 合併規則。
"""

import pytest

from config import settings
import file_utils
import manifest
import run_info


def test_na_rules():
    assert file_utils.to_csv_value(None) == "NA"
    assert file_utils.to_csv_value(float("nan")) == "NA"
    assert file_utils.to_csv_value(float("inf")) == "NA"
    assert file_utils.to_csv_value(0) == "0"          # 0 是有效值，不可變成 NA
    assert file_utils.to_csv_value(True) == "yes"
    assert file_utils.to_csv_value("") == ""


def test_csv_roundtrip_utf8_sig(tmp_path):
    path = tmp_path / "test.csv"
    file_utils.write_csv_rows(path, ["image_id", "text"], [{"image_id": "a.png", "text": "前方,出口"}])
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")   # utf-8-sig 的 BOM
    fieldnames, rows = file_utils.read_csv_rows(path)
    assert fieldnames == ["image_id", "text"]
    assert rows[0]["text"] == "前方,出口"


def test_big5_csv_stops_with_message(tmp_path):
    path = tmp_path / "big5.csv"
    path.write_bytes("image_id,text\na.png,前方出口\n".encode("big5"))
    with pytest.raises(SystemExit) as error:
        file_utils.read_csv_rows(path)
    assert "CSV UTF-8" in str(error.value)


def test_write_human_csv_makes_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "backup")
    path = tmp_path / "human.csv"
    assert file_utils.write_human_csv(path, ["a"], [{"a": "1"}]) is None   # 第一次沒有舊檔
    backup_path = file_utils.write_human_csv(path, ["a"], [{"a": "2"}])
    assert backup_path.exists()
    _, backup_rows = file_utils.read_csv_rows(backup_path)
    assert backup_rows[0]["a"] == "1"


def test_manifest_new_rows_use_image_id_as_group():
    rows, new_ids, warnings = manifest.merge_manifest_rows([], {"b.png": "sha_b", "a.png": "sha_a"})
    assert new_ids == ["a.png", "b.png"]
    assert rows[0]["group_id"] == "a.png"
    assert rows[0]["source_video"] is None        # 寫出時為 NA
    assert rows[0]["capture_session"] is None
    assert warnings == []


def test_manifest_existing_rows_never_changed():
    existing = [{"image_id": "a.png", "sha256": "old", "group_id": "SIGN_001",
                 "source_video": "v1.mp4", "capture_session": "S1", "notes": "人工"},
                {"image_id": "gone.png", "sha256": "x", "group_id": "SIGN_001",
                 "source_video": "NA", "capture_session": "NA", "notes": ""}]
    rows, new_ids, warnings = manifest.merge_manifest_rows(existing, {"a.png": "new"})
    assert rows[0] == existing[0]           # SHA256 改變也不修改 manifest
    assert rows[1] == existing[1]           # 圖片消失也不刪除
    assert new_ids == []
    assert len(warnings) == 2


def test_run_id_is_unique_within_same_second(tmp_path):
    from datetime import datetime
    now = datetime(2026, 11, 28, 22, 15, 0)
    path = tmp_path / "run_info.txt"
    assert run_info.make_unique_run_id(path, now) == "RUN_20261128_221500"
    path.write_text("Run ID：RUN_20261128_221500\n", encoding="utf-8")
    assert run_info.make_unique_run_id(path, now) == "RUN_20261128_221500_2"
    path.write_text("Run ID：RUN_20261128_221500\nRun ID：RUN_20261128_221500_2\n", encoding="utf-8")
    assert run_info.make_unique_run_id(path, now) == "RUN_20261128_221500_3"


def test_run_id_format_and_dataset_hash():
    from datetime import datetime
    assert run_info.make_run_id(datetime(2026, 11, 28, 22, 15, 0)) == "RUN_20261128_221500"
    assert run_info.compute_dataset_hash(["b", "a"]) == run_info.compute_dataset_hash(["a", "b"])
    assert run_info.compute_dataset_hash(["a"]) != run_info.compute_dataset_hash(["a", "b"])
