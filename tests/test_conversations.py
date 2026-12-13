import json

from s8_assistant.conversations import ConversationStore


def test_conversation_summaries_use_first_question_and_latest_first(tmp_path):
    store = ConversationStore(tmp_path)
    first_id = "20260101-120000-premiere"
    second_id = "20260102-120000-seconde"

    store.save(
        first_id,
        [
            {"role": "user", "content": "Quelle est la durée du S8 ?"},
            {"role": "assistant", "content": "Réponse fictive."},
        ],
    )
    store.save(
        second_id,
        [{"role": "user", "content": "Où puis-je aller ?"}],
    )

    first_path = tmp_path / f"{first_id}.json"
    second_path = tmp_path / f"{second_id}.json"
    first_payload = json.loads(first_path.read_text(encoding="utf-8"))
    second_payload = json.loads(second_path.read_text(encoding="utf-8"))
    first_payload["updated_at"] = "2026-01-01T12:00:00+00:00"
    second_payload["updated_at"] = "2026-01-02T12:00:00+00:00"
    first_path.write_text(json.dumps(first_payload), encoding="utf-8")
    second_path.write_text(json.dumps(second_payload), encoding="utf-8")

    summaries = store.summaries()

    assert [item["id"] for item in summaries] == [second_id, first_id]
    assert summaries[0]["title"] == "Où puis-je aller ?"
    assert summaries[1]["message_count"] == 2


def test_conversation_summaries_ignore_invalid_json(tmp_path):
    store = ConversationStore(tmp_path)
    (tmp_path / "invalide.json").write_text("{", encoding="utf-8")
    valid_id = store.create()

    summaries = store.summaries()

    assert [item["id"] for item in summaries] == [valid_id]
    assert summaries[0]["title"] == "Nouvelle conversation"


def test_load_sanitizes_conversation_id(tmp_path):
    store = ConversationStore(tmp_path)
    store.save("conversation", [{"role": "user", "content": "Question"}])

    assert store.load("../conversation") == [
        {"role": "user", "content": "Question"}
    ]
