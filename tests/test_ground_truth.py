"""
測試 image_review.csv 合併規則與 Vision API 開關（不會呼叫真實 API）。
"""

import json

import cv2
import numpy as np
import pytest

from config import settings
import file_utils
import ground_truth as gt


def make_existing_row(image_id, sha256, review_status="verified", final_text="出口",
                      readability="CLEAR", notes="我的備註", file_status="present"):
    """建立一列「使用者已經填過」的 image_review.csv 資料。"""
    row = {name: "" for name in gt.REVIEW_COLUMNS}
    row.update({
        "image_id": image_id, "sha256": sha256, "previous_sha256": "NA",
        "file_status": file_status, "final_ground_truth_text": final_text,
        "readability_status": readability, "review_status": review_status,
        "human_notes": notes,
    })
    return row


def test_new_image_row():
    rows, summary = gt.merge_review_rows([], {"a.png": "sha_a"})
    assert summary["new"] == 1
    row = rows[0]
    assert row["review_status"] == "pending"
    assert row["file_status"] == "present"
    assert row["final_ground_truth_text"] == ""    # 不預先複製 AI 草稿
    assert row["previous_sha256"] is None           # 寫出時為 NA


def test_human_fields_not_overwritten_and_verified_stays():
    existing = [make_existing_row("a.png", "sha_a")]
    rows, summary = gt.merge_review_rows(existing, {"a.png": "sha_a", "b.png": "sha_b"})
    assert summary["unchanged"] == 1 and summary["new"] == 1
    row = rows[0]
    for name in gt.HUMAN_COLUMNS:
        assert row[name] == existing[0][name]
    assert row["review_status"] == "verified"       # 不可改回 pending
    # 呼叫者傳入的資料沒有被修改
    assert existing[0]["file_status"] == "present"


def test_ai_update_only_touches_ai_columns():
    existing = [make_existing_row("a.png", "sha_a")]
    rows, _ = gt.merge_review_rows(existing, {"a.png": "sha_a"})
    ai_results = {"a.png": {"ai_draft_text": "出囗", "ai_uncertain_parts": "[]",
                            "ai_readability_status": "CLEAR", "ai_model": "m",
                            "ai_prompt_version": "v1", "ai_generated_at": "2026-11-28 12:00:00"}}
    updated = gt.apply_ai_results(rows, ai_results)
    assert updated[0]["ai_draft_text"] == "出囗"
    for name in gt.HUMAN_COLUMNS:
        assert updated[0][name] == existing[0][name]


def test_sha256_change_marks_needs_recheck():
    existing = [make_existing_row("a.png", "old_sha")]
    rows, summary = gt.merge_review_rows(existing, {"a.png": "new_sha"})
    row = rows[0]
    assert summary["hash_changed"] == 1
    assert row["sha256"] == "new_sha"
    assert row["previous_sha256"] == "old_sha"
    assert row["review_status"] == "needs_recheck"
    assert row["file_status"] == "hash_changed"
    assert row["final_ground_truth_text"] == "出口"   # 舊答案保留
    assert row["human_notes"] == "我的備註"

    # 下一次執行（SHA256 已是新值）：使用者還沒重新確認 → 維持 hash_changed
    rows_again, _ = gt.merge_review_rows(rows, {"a.png": "new_sha"})
    assert rows_again[0]["file_status"] == "hash_changed"
    assert rows_again[0]["review_status"] == "needs_recheck"

    # 使用者重新確認為 verified 之後 → 變回 present，verified 不被改動
    rows_again[0]["review_status"] = "verified"
    rows_final, _ = gt.merge_review_rows(rows_again, {"a.png": "new_sha"})
    assert rows_final[0]["file_status"] == "present"
    assert rows_final[0]["review_status"] == "verified"
    assert rows_final[0]["previous_sha256"] == "old_sha"


def test_missing_image_keeps_row():
    existing = [make_existing_row("gone.png", "sha_x")]
    rows, summary = gt.merge_review_rows(existing, {})
    assert summary["missing"] == 1
    assert len(rows) == 1
    assert rows[0]["file_status"] == "missing"
    assert rows[0]["review_status"] == "verified"
    assert rows[0]["final_ground_truth_text"] == "出口"


def test_vision_off_never_calls_client():
    class ExplodingClient:
        """任何屬性存取都失敗：證明 off 模式完全沒有碰 client。"""

        def __getattr__(self, name):
            raise AssertionError("off 模式不可呼叫 Vision API")

    result = gt.run_vision_api([{"image_id": "a.png", "sha256": "x"}], "RUN_TEST", "off",
                               input_function=lambda prompt: "YES", client=ExplodingClient())
    assert result == {}


class FakeResponse:
    """模擬 Responses API 的回傳值。"""

    def __init__(self, payload):
        self.status = "completed"
        self.output = []
        self.output_text = json.dumps(payload, ensure_ascii=False)


class FakeResponses:
    """模擬 client.responses，記錄被呼叫幾次。"""

    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse({"image_id": "a.png", "transcription": "前方出口",
                             "uncertain_parts": ["口"], "readability_status": "PARTIAL",
                             "unreadable_reason": "最後一字模糊", "notes": ""})


class FakeClient:
    """模擬 OpenAI client。"""

    def __init__(self):
        self.responses = FakeResponses()


@pytest.fixture
def vision_sandbox(tmp_path, monkeypatch):
    """把 Vision 相關路徑都指到暫存資料夾，並準備一張測試圖片。"""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    image = np.zeros((20, 30, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", image)
    encoded.tofile(str(raw_dir / "a.png"))
    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "VISION_MASKED_IMAGES_DIR", tmp_path / "masked")
    monkeypatch.setattr(settings, "ERROR_LOG_CSV", tmp_path / "error_log.csv")
    monkeypatch.setattr(gt, "VISION_CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(gt, "VISION_LOG_CSV", tmp_path / "vision_api_log.csv")
    monkeypatch.setenv("OPENAI_VISION_MODEL", "fake-model")
    return tmp_path


def test_vision_sample_requires_confirmation(vision_sandbox):
    client = FakeClient()
    rows = [{"image_id": "a.png", "sha256": "sha_a", "ai_generated_at": "", "file_status": "present"}]
    result = gt.run_vision_api(rows, "RUN_TEST", "sample", input_function=lambda prompt: "no", client=client)
    assert result == {}
    assert client.responses.calls == []


def test_vision_sample_with_fake_client(vision_sandbox):
    client = FakeClient()
    rows = [{"image_id": "a.png", "sha256": "sha_a", "ai_generated_at": "", "file_status": "present"}]
    result = gt.run_vision_api(rows, "RUN_TEST", "sample", input_function=lambda prompt: "YES", client=client)
    assert len(client.responses.calls) == 1
    call = client.responses.calls[0]
    content = call["input"][0]["content"]
    assert content[0]["type"] == "input_text"
    assert "OCR" not in content[0]["text"]       # 不提供 OCR 結果
    assert content[1]["image_url"].startswith("data:image/png;base64,")
    assert call["text"]["format"]["strict"] is True

    assert result["a.png"]["ai_draft_text"] == "前方出口"
    assert result["a.png"]["ai_readability_status"] == "PARTIAL"
    assert json.loads(result["a.png"]["ai_uncertain_parts"]) == ["口"]

    # 隱私紀錄：記錄送出的版本與 SHA256
    _, log_rows = file_utils.read_csv_rows(vision_sandbox / "vision_api_log.csv")
    assert log_rows[0]["sent_version"] == "original"
    assert log_rows[0]["status"] == "success"

    # 第二次：使用快取，不再呼叫
    gt.run_vision_api(rows, "RUN_TEST", "sample", input_function=lambda prompt: "YES", client=client)
    assert len(client.responses.calls) == 1


def test_refusal_is_reported():
    class Part:
        type = "refusal"
        refusal = "不能協助"

    class Item:
        type = "message"
        content = [Part()]

    class Response:
        status = "completed"
        output = [Item()]
        output_text = ""

    with pytest.raises(ValueError):
        gt.parse_vision_response(Response())


def test_run_ground_truth_backs_up_and_preserves(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    image = np.full((20, 30, 3), 200, dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", image)
    encoded.tofile(str(raw_dir / "a.png"))
    encoded.tofile(str(raw_dir / "b.png"))
    import image_io
    sha_a = image_io.compute_image_sha256(raw_dir / "a.png")

    review_csv = tmp_path / "annotations" / "image_review.csv"
    existing = make_existing_row("a.png", sha_a)
    existing["my_extra_column"] = "使用者自己加的"
    file_utils.write_csv_rows(review_csv, gt.REVIEW_COLUMNS + ["my_extra_column"], [existing])

    monkeypatch.setattr(settings, "RAW_IMAGES_DIR", raw_dir)
    monkeypatch.setattr(settings, "IMAGE_REVIEW_CSV", review_csv)
    monkeypatch.setattr(settings, "ANNOTATIONS_BACKUP_DIR", tmp_path / "annotations" / "backup")
    monkeypatch.setattr(settings, "VISION_API_MODE", "off")

    summary = gt.run_ground_truth("RUN_TEST")
    assert summary["new"] == 1

    _, rows = file_utils.read_csv_rows(review_csv)
    by_id = {row["image_id"]: row for row in rows}
    assert by_id["a.png"]["review_status"] == "verified"
    assert by_id["a.png"]["human_notes"] == "我的備註"
    assert by_id["a.png"]["my_extra_column"] == "使用者自己加的"
    assert by_id["b.png"]["review_status"] == "pending"
    assert len(list((tmp_path / "annotations" / "backup").iterdir())) == 1

    # 沒有變更時不寫入、不再備份
    gt.run_ground_truth("RUN_TEST")
    assert len(list((tmp_path / "annotations" / "backup").iterdir())) == 1
