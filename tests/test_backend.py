import sqlite3
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend import adaptive, ai, database, main, materials

app = main.app


def register(client: TestClient, email: str = "student@example.test") -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Student One",
            "email": email,
            "password": "secure-learning-password",
            "role": "student",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_registration_login_and_session_cookie(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        user = register(client)
        assert user["email"] == "student@example.test"
        assert "learnmate_session" in client.cookies
        assert client.get("/api/auth/me").json()["id"] == user["id"]
        assert client.get("/api/auth/session").json()["authenticated"] is True
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/auth/session").json()["authenticated"] is False
        login = client.post(
            "/api/auth/login",
            json={"email": "STUDENT@example.test", "password": "secure-learning-password"},
        )
        assert login.status_code == 200
        assert login.json()["id"] == user["id"]


def test_role_registration_and_invalid_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        teacher = client.post(
            "/api/auth/register",
            json={
                "name": "Teacher Two",
                "email": "teacher-stage-one@example.test",
                "password": "secure-learning-password",
                "role": "teacher",
            },
        )
        assert teacher.status_code == 201
        assert teacher.json()["role"] == "teacher"

        wrong_password = client.post(
            "/api/auth/login",
            json={
                "email": "teacher-stage-one@example.test",
                "password": "wrong-password",
            },
        )
        assert wrong_password.status_code == 401
        assert "Email or password is incorrect" in wrong_password.json()["detail"]

        invalid_role = client.post(
            "/api/auth/register",
            json={
                "name": "Invalid Role",
                "email": "invalid-role@example.test",
                "password": "secure-learning-password",
                "role": "administrator",
            },
        )
        assert invalid_role.status_code == 422


def test_subject_and_uploaded_material_are_persistent_and_private(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        register(client)
        subject = client.post("/api/subjects", json={"name": "Biology"}).json()
        topic = client.post(
            f"/api/subjects/{subject['id']}/topics",
            json={"name": "Cell structure"},
        ).json()
        upload = client.post(
            "/api/materials",
            data={"subject_id": subject["id"]},
            files={"file": ("cells.txt", b"Cells are the basic unit of life.", "text/plain")},
        )
        assert upload.status_code == 201
        material_id = upload.json()["id"]
        assert (tmp_path / "uploads").exists()
        assert client.get("/api/materials").json()[0]["id"] == material_id
        with database.connect() as connection:
            extracted = connection.execute(
                "SELECT extracted_text FROM materials WHERE id = ?", (material_id,)
            ).fetchone()["extracted_text"]
        assert extracted == "Cells are the basic unit of life."
        session = client.post(
            "/api/learning/sessions", json={"topic_id": topic["id"]}
        ).json()
        finished = client.post(
            f"/api/learning/sessions/{session['id']}/finish"
        )
        assert finished.status_code == 200
        assert client.get("/api/learning/sessions").json()[0]["id"] == session["id"]
        assert client.get("/api/learning/attempts").json() == []
        assert client.get("/api/learning/overview").json() == {
            "subjects": 1,
            "materials": 1,
            "topics": 1,
            "learning_sessions": 1,
            "answer_attempts": 0,
            "state": "ready",
        }

    with TestClient(app) as other_client:
        register(other_client, "another@example.test")
        assert other_client.get("/api/subjects").json() == []
        assert other_client.get("/api/materials").json() == []

    with TestClient(app) as returning_client:
        login = returning_client.post(
            "/api/auth/login",
            json={"email": "student@example.test", "password": "secure-learning-password"},
        )
        assert login.status_code == 200
        assert returning_client.get("/api/materials").json()[0]["id"] == material_id


def test_upload_rejects_unsupported_and_empty_text_files(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        register(client)
        unsupported = client.post(
            "/api/materials",
            files={"file": ("program.exe", b"not a study file", "application/octet-stream")},
        )
        assert unsupported.status_code == 415
        empty_text = client.post(
            "/api/materials",
            files={"file": ("empty.txt", b"   ", "text/plain")},
        )
        assert empty_text.status_code == 422


def test_image_and_scanned_pdf_upload_use_gemini_extracted_text(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    extracted_resources = []

    def extract(content, media_type):
        extracted_resources.append((content, media_type))
        return "Text extracted from the uploaded study resource."

    monkeypatch.setattr(main, "extract_material_text", extract)
    pdf_buffer = BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=100, height=100)
    pdf.write(pdf_buffer)
    image_bytes = b"\x89PNG\r\n\x1a\nvalid-signature-for-this-test"

    with TestClient(app) as client:
        register(client)
        image = client.post(
            "/api/materials",
            data={"ai_processing_consent": "true"},
            files={"file": ("diagram.png", image_bytes, "image/png")},
        )
        scanned_pdf = client.post(
            "/api/materials",
            data={"ai_processing_consent": "true"},
            files={"file": ("worksheet.pdf", pdf_buffer.getvalue(), "application/pdf")},
        )
        saved = client.get("/api/materials").json()

    assert image.status_code == 201
    assert scanned_pdf.status_code == 201
    assert len(saved) == 2
    assert extracted_resources == [
        (image_bytes, "image/png"),
        (pdf_buffer.getvalue(), "application/pdf"),
    ]
    with database.connect() as connection:
        texts = {
            row["original_name"]: row["extracted_text"]
            for row in connection.execute(
                "SELECT original_name, extracted_text FROM materials"
            ).fetchall()
        }
    assert texts == {
        "diagram.png": "Text extracted from the uploaded study resource.",
        "worksheet.pdf": "Text extracted from the uploaded study resource.",
    }


def test_image_upload_is_not_saved_when_gemini_extraction_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")

    def fail_extraction(_content, _media_type):
        raise ai.AIUnavailableError("Gemini is temporarily unavailable.")

    monkeypatch.setattr(main, "extract_material_text", fail_extraction)
    with TestClient(app) as client:
        register(client)
        response = client.post(
            "/api/materials",
            data={"ai_processing_consent": "true"},
            files={
                "file": (
                    "diagram.png",
                    b"\x89PNG\r\n\x1a\nvalid-signature-for-this-test",
                    "image/png",
                )
            },
        )

    assert response.status_code == 503
    assert "Gemini is temporarily unavailable" in response.json()["detail"]
    assert not (tmp_path / "uploads").exists()
    with database.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM materials").fetchone()[0] == 0


def test_image_upload_requires_consent_before_gemini_processing(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(
        main,
        "extract_material_text",
        lambda *_args: pytest.fail("Gemini must not receive the file without consent"),
    )
    with TestClient(app) as client:
        register(client)
        response = client.post(
            "/api/materials",
            files={
                "file": (
                    "diagram.png",
                    b"\x89PNG\r\n\x1a\nvalid-signature-for-this-test",
                    "image/png",
                )
            },
        )

    assert response.status_code == 422
    assert "Confirm" in response.json()["detail"]
    assert not (tmp_path / "uploads").exists()


def test_gemini_material_extraction_sends_file_part_and_uses_returned_text(monkeypatch):
    monkeypatch.setattr(ai, "AI_PROVIDER", "gemini")
    captured = {}

    def generate_response(contents, response_mime_type):
        captured["contents"] = contents
        captured["response_mime_type"] = response_mime_type
        return SimpleNamespace(text='{"extracted_text":"  A lesson about cells.  "}')

    monkeypatch.setattr(ai, "_generate_gemini_response", generate_response)

    extracted = ai.extract_material_text(b"\x89PNG\r\n\x1a\nimage-data", "image/png")

    assert extracted == "A lesson about cells."
    assert captured["response_mime_type"] == "application/json"
    assert "Extract the readable educational text" in captured["contents"][0]
    part = captured["contents"][1]
    assert part.inline_data.mime_type == "image/png"
    assert part.inline_data.data == b"\x89PNG\r\n\x1a\nimage-data"


def test_unconfigured_ai_status_does_not_expose_secret(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(main, "AI_PROVIDER", "openai")
    monkeypatch.setattr(main, "OPENAI_API_KEY", "")
    monkeypatch.setattr(ai, "AI_PROVIDER", "openai")
    monkeypatch.setattr(ai, "OPENAI_API_KEY", "")
    with TestClient(app) as client:
        response = client.get("/api/ai/status")
        register(client)
        subject = client.post("/api/subjects", json={"name": "Chemistry"}).json()
        material = client.post(
            "/api/materials",
            data={"subject_id": subject["id"]},
            files={"file": ("notes.txt", b"Atoms contain protons and neutrons.", "text/plain")},
        ).json()
        analysis = client.post(f"/api/materials/{material['id']}/analyze", json={})
    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert response.json()["availability"] == "not_configured"
    assert "OPENAI_API_KEY" in response.json()["message"]
    assert "key" not in response.json()
    assert analysis.status_code == 503
    assert "OPENAI_API_KEY" in analysis.json()["detail"]


def test_configured_ai_status_is_lightweight_and_does_not_probe_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(main, "AI_PROVIDER", "openai")
    monkeypatch.setattr(main, "OPENAI_API_KEY", "configured-test-key")
    monkeypatch.setattr(ai, "AI_PROVIDER", "openai")

    def provider_probe_must_not_run(*_args, **_kwargs):
        raise AssertionError("The AI status endpoint must not call the provider.")

    monkeypatch.setattr(main, "generate_json", provider_probe_must_not_run)
    with TestClient(app) as client:
        response = client.get("/api/ai/status")

    assert response.status_code == 200
    assert response.json() == {
        "provider": "openai",
        "model": main.OPENAI_MODEL,
        "configured": True,
        "availability": "unverified",
        "message": "AI is configured, but live provider availability is not checked by this status endpoint.",
    }


def test_ai_json_request_marks_json_in_user_input(monkeypatch):
    captured = {}

    class FakeResponses:
        def create(self, **kwargs):
            captured.update(kwargs)
            return type("Response", (), {"output_text": '{"ok": true}'})()

    class FakeClient:
        responses = FakeResponses()

    monkeypatch.setattr(ai, "AI_PROVIDER", "openai")
    monkeypatch.setattr(ai, "OPENAI_API_KEY", "test-key-not-used-for-network")
    monkeypatch.setattr(ai, "OpenAI", lambda **kwargs: FakeClient())

    result = ai.generate_json("Return an object.", {"source_text": "lesson content"})

    assert result == {"ok": True}
    assert "json" in captured["input"].casefold()
    assert captured["store"] is False


def test_gemini_temporary_503_retries_once_and_returns_success(monkeypatch):
    class TemporaryUnavailable(Exception):
        code = 503
        status = "UNAVAILABLE"

    class FakeModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **_kwargs):
            self.calls += 1
            if self.calls == 1:
                raise TemporaryUnavailable("model overloaded")
            return {"text": "recovered"}

    class FakeClient:
        def __init__(self):
            self.models = FakeModels()

    client = FakeClient()
    monkeypatch.setattr(ai.time, "sleep", lambda _seconds: None)

    response = ai._generate_gemini_content_with_retry(
        client,
        model="test-model",
        contents="test",
        config=None,
    )

    assert response == {"text": "recovered"}
    assert client.models.calls == 2


def test_gemini_persistent_503_returns_recovery_message(monkeypatch):
    class TemporaryUnavailable(Exception):
        code = 503
        status = "UNAVAILABLE"

    class FakeModels:
        calls = 0

        def generate_content(self, **_kwargs):
            self.calls += 1
            raise TemporaryUnavailable("model overloaded")

    class FakeClient:
        def __init__(self):
            self.models = FakeModels()

    monkeypatch.setattr(ai.time, "sleep", lambda _seconds: None)
    client = FakeClient()

    with pytest.raises(ai.AIUnavailableError, match="retried once"):
        ai._generate_gemini_content_with_retry(
            client,
            model="test-model",
            contents="test",
            config=None,
        )

    assert client.models.calls == ai.GEMINI_UNAVAILABLE_RETRIES + 1


def test_gemini_quota_error_is_not_retried(monkeypatch):
    class QuotaLimited(Exception):
        code = 429
        status = "RESOURCE_EXHAUSTED"

    class FakeModels:
        calls = 0

        def generate_content(self, **_kwargs):
            self.calls += 1
            raise QuotaLimited("quota exceeded")

    class FakeClient:
        def __init__(self):
            self.models = FakeModels()

    monkeypatch.setattr(ai.time, "sleep", lambda _seconds: None)
    client = FakeClient()

    with pytest.raises(QuotaLimited):
        ai._generate_gemini_content_with_retry(
            client,
            model="test-model",
            contents="test",
            config=None,
        )

    assert client.models.calls == 1


def test_mutating_requests_reject_unapproved_browser_origins(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        register(client)
        response = client.put(
            "/api/preferences/communication",
            json={"input_modes": ["text"], "output_modes": ["written"]},
            headers={"Origin": "https://untrusted.example"},
        )
    assert response.status_code == 403
    assert response.json()["detail"] == "Request origin is not allowed."


def test_communication_preferences_persist_and_are_private(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as first_client:
        first_user = register(first_client)
        defaults = first_client.get("/api/preferences/communication")
        assert defaults.status_code == 200
        assert defaults.json()["input_modes"] == ["text"]
        assert defaults.json()["output_modes"] == ["written", "captions"]
        saved = first_client.put(
            "/api/preferences/communication",
            json={
                "communication_profile": "speak-read",
                "input_modes": ["voice"],
                "output_modes": ["written", "captions"],
                "learning_styles": ["interactive"],
                "input_language": "kn-IN",
                "output_language": "kn-IN",
                "speech_rate": 1.25,
                "caption_size": "large",
                "simple_language": True,
                "high_contrast": True,
            },
        )
        assert saved.status_code == 200
        assert saved.json()["output_language"] == "kn-IN"
        assert saved.json()["learning_styles"] == ["interactive"]

    with TestClient(app) as second_client:
        second_user = register(second_client, "another@example.test")
        assert second_user["id"] != first_user["id"]
        assert second_client.get("/api/preferences/communication").json() == defaults.json()
        invalid = second_client.put(
            "/api/preferences/communication",
            json={
                "input_modes": ["text", "voice"],
                "output_modes": ["speech", "written", "captions"],
                "speech_rate": 2.1,
            },
        )
        assert invalid.status_code == 422

    with TestClient(app) as returning_client:
        login = returning_client.post(
            "/api/auth/login",
            json={"email": "student@example.test", "password": "secure-learning-password"},
        )
        assert login.status_code == 200
        assert returning_client.get("/api/preferences/communication").json() == saved.json()


def test_communication_preferences_schema_migration_preserves_existing_data(tmp_path, monkeypatch):
    database_path = tmp_path / "learnmate.sqlite3"
    monkeypatch.setattr(database, "DATABASE_PATH", database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
        connection.execute("INSERT INTO users(id) VALUES ('existing-user')")
        connection.execute(
            """
            CREATE TABLE communication_preferences (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                communication_profile TEXT NOT NULL,
                input_modes_json TEXT NOT NULL,
                output_modes_json TEXT NOT NULL,
                input_language TEXT NOT NULL,
                output_language TEXT NOT NULL,
                speech_rate REAL NOT NULL,
                caption_size TEXT NOT NULL,
                simple_language INTEGER NOT NULL,
                high_contrast INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO communication_preferences VALUES (
                'existing-user', 'custom', '["text"]', '["written"]',
                'en-IN', 'kn-IN', 1.0, 'large', 1, 0, '2026-12-04'
            )
            """
        )

    database.initialize_database()
    with database.connect() as connection:
        row = connection.execute(
            "SELECT output_language, caption_size, learning_styles_json "
            "FROM communication_preferences WHERE user_id = 'existing-user'"
        ).fetchone()
    assert row["output_language"] == "kn-IN"
    assert row["caption_size"] == "large"
    assert row["learning_styles_json"] == '["step_by_step"]'


def test_tutor_can_answer_without_uploaded_notes_and_labels_general_knowledge(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    captured = {}

    def generate_json(instructions, payload):
        captured["instructions"] = instructions
        captured["payload"] = payload
        return {"answer": "A general explanation.", "follow_up_question": ""}

    monkeypatch.setattr(main, "generate_json", generate_json)
    with TestClient(app) as client:
        register(client)
        conversation = client.post("/api/ai/conversations", json={}).json()
        assert conversation["id"].startswith("general:")
        response = client.post(
            f"/api/ai/conversations/{conversation['id']}/messages",
            json={
                "message": "What is gravity?",
                "language": "English",
                "simple_language": True,
                "learning_styles": ["step_by_step", "interactive"],
            },
        )
        history = client.get(
            f"/api/ai/conversations/{conversation['id']}/messages"
        ).json()
        listed = client.get("/api/ai/conversations").json()

    assert response.status_code == 201
    assert captured["payload"]["study_notes"] == []
    assert captured["payload"]["subject"] == "General learning"
    assert "general educational knowledge" in captured["instructions"]
    assert "short sentences" in captured["instructions"]
    assert "ordered steps" in captured["instructions"]
    assert "check-for-understanding" in captured["instructions"]
    assert [message["role"] for message in history] == ["student", "assistant"]
    assert listed[0]["id"] == conversation["id"]
    with TestClient(app) as other_client:
        register(other_client, "another@example.test")
        messages = other_client.get(
            f"/api/ai/conversations/{conversation['id']}/messages"
        )
        assert messages.status_code == 404


def test_topic_tutor_works_without_uploaded_material(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    captured = {}

    def generate_json(instructions, payload):
        captured["payload"] = payload
        return {"answer": "A general explanation of momentum.", "follow_up_question": ""}

    monkeypatch.setattr(main, "generate_json", generate_json)
    with TestClient(app) as client:
        register(client)
        subject = client.post("/api/subjects", json={"name": "Physics"}).json()
        topic = client.post(
            f"/api/subjects/{subject['id']}/topics",
            json={"name": "Momentum"},
        ).json()
        conversation = client.post(
            "/api/ai/conversations",
            json={"topic_id": topic["id"]},
        )
        assert conversation.status_code == 201
        response = client.post(
            f"/api/ai/conversations/{conversation.json()['id']}/messages",
            json={"message": "Teach me momentum.", "language": "English"},
        )

    assert response.status_code == 201
    assert captured["payload"]["learning_mode"] == "general_ai_learning"
    assert captured["payload"]["study_notes"] == []


def test_personal_material_tutor_uses_only_selected_owned_material(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    captured = {}

    def generate_json(instructions, payload):
        captured["payload"] = payload
        return {"answer": "Explanation grounded in the selected source.", "follow_up_question": "What follows?"}

    monkeypatch.setattr(main, "generate_json", generate_json)
    with TestClient(app) as client:
        register(client)
        subject = client.post("/api/subjects", json={"name": "Physics"}).json()
        upload = client.post(
            "/api/materials",
            data={"subject_id": subject["id"], "title": "Momentum notes"},
            files={"file": ("momentum.txt", b"Momentum equals mass times velocity.", "text/plain")},
        ).json()
        conversation = client.post(
            "/api/ai/conversations",
            json={"material_id": upload["id"]},
        )
        assert conversation.status_code == 201
        response = client.post(
            f"/api/ai/conversations/{conversation.json()['id']}/messages",
            json={"message": "Explain momentum.", "language": "English"},
        )
    assert response.status_code == 201
    assert captured["payload"]["learning_mode"] == "study_material"
    assert captured["payload"]["study_notes"] == [
        {"title": "Momentum notes", "text": "Momentum equals mass times velocity."}
    ]


def test_classroom_resource_tutor_requires_membership(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    captured = {}

    def generate_json(instructions, payload):
        captured["payload"] = payload
        return {"answer": "Explanation from the classroom resource.", "follow_up_question": ""}

    monkeypatch.setattr(main, "generate_json", generate_json)
    with TestClient(app) as teacher, TestClient(app) as student, TestClient(app) as outsider:
        teacher.post(
            "/api/auth/register",
            json={"name": "Teacher", "email": "tutor-teacher@example.test", "password": "secure-learning-password", "role": "teacher"},
        )
        classroom = teacher.post(
            "/api/classrooms",
            json={"name": "Science", "subject": "Physics"},
        ).json()
        resource = teacher.post(
            f"/api/classrooms/{classroom['id']}/resources",
            json={"title": "Force guide", "content": "Force is mass times acceleration."},
        ).json()
        invitation = teacher.post(
            f"/api/classrooms/{classroom['id']}/invitations"
        ).json()

        student.post(
            "/api/auth/register",
            json={"name": "Student", "email": "tutor-student@example.test", "password": "secure-learning-password", "role": "student"},
        )
        outsider.post(
            "/api/auth/register",
            json={"name": "Outsider", "email": "tutor-outsider@example.test", "password": "secure-learning-password", "role": "student"},
        )
        joined = student.post("/api/classrooms/join", json={"code": invitation["code"]})
        assert joined.status_code == 200
        conversation = student.post(
            "/api/ai/conversations",
            json={"classroom_resource_id": resource["id"]},
        )
        assert conversation.status_code == 201
        response = student.post(
            f"/api/ai/conversations/{conversation.json()['id']}/messages",
            json={"message": "Explain force.", "language": "English"},
        )
        denied = outsider.post(
            "/api/ai/conversations",
            json={"classroom_resource_id": resource["id"]},
        )

    assert response.status_code == 201
    assert captured["payload"]["learning_mode"] == "study_material"
    assert captured["payload"]["study_notes"] == [
        {"title": "Force guide", "text": "Force is mass times acceleration."}
    ]
    assert denied.status_code == 404


def test_topic_tutor_includes_owned_uploaded_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    captured = {}

    def generate_json(instructions, payload):
        captured["payload"] = payload
        return {"answer": "A notes-based explanation.", "follow_up_question": ""}

    monkeypatch.setattr(main, "generate_json", generate_json)
    with TestClient(app) as client:
        register(client)
        subject = client.post("/api/subjects", json={"name": "Biology"}).json()
        topic = client.post(
            f"/api/subjects/{subject['id']}/topics",
            json={"name": "Cell structure"},
        ).json()
        upload = client.post(
            "/api/materials",
            data={"subject_id": subject["id"]},
            files={"file": ("cells.txt", b"Cells are the basic unit of life.", "text/plain")},
        )
        assert upload.status_code == 201
        conversation = client.post(
            "/api/ai/conversations", json={"topic_id": topic["id"]}
        ).json()
        response = client.post(
            f"/api/ai/conversations/{conversation['id']}/messages",
            json={"message": "What is a cell?", "language": "English"},
        )

    assert response.status_code == 201
    assert captured["payload"]["study_notes"] == [
        {"title": "cells", "text": "Cells are the basic unit of life."}
    ]


def test_difficulty_and_recommendations_use_recorded_attempts(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    database.initialize_database()
    with database.connect() as connection:
        connection.execute(
            """
            INSERT INTO users(id, name, email, role, password_hash, created_at)
            VALUES ('u1', 'Learner', 'learner@example.test', 'student', 'test-hash', '2026-12-04')
            """
        )
        connection.execute(
            """
            INSERT INTO subjects(id, user_id, name, created_at)
            VALUES ('s1', 'u1', 'Science', '2026-12-04')
            """
        )
        for topic_id, name in (("t1", "Mastered concept"), ("t2", "Difficult concept")):
            connection.execute(
                """
                INSERT INTO topics(id, user_id, subject_id, name, created_at)
                VALUES (?, 'u1', 's1', ?, '2026-12-04')
                """,
                (topic_id, name),
            )
        for topic_id, count, score, correct, difficulty in (
            ("t1", 3, 0.9, 1, 2),
            ("t2", 2, 0.2, 0, 4),
        ):
            session_id = f"session-{topic_id}"
            connection.execute(
                """
                INSERT INTO learning_sessions(id, user_id, subject_id, topic_id, started_at)
                VALUES (?, 'u1', 's1', ?, '2026-12-04')
                """,
                (session_id, topic_id),
            )
            for index in range(count):
                assessment_id = f"assessment-{topic_id}-{index}"
                connection.execute(
                    """
                    INSERT INTO assessments(
                        id, user_id, session_id, topic_id, question, question_type,
                        difficulty, expected_answer, fingerprint, created_at
                    ) VALUES (?, 'u1', ?, ?, ?, 'short_answer', ?, 'expected', ?, ?)
                    """,
                    (
                        assessment_id,
                        session_id,
                        topic_id,
                        f"Question {index}",
                        difficulty,
                        f"fingerprint-{topic_id}-{index}",
                        f"2026-12-04T00:00:0{index}+00:00",
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO attempts(
                        id, user_id, session_id, assessment_id, answer, is_correct,
                        score, feedback, response_ms, created_at
                    ) VALUES (?, 'u1', ?, ?, 'answer', ?, ?, 'feedback', 5000, ?)
                    """,
                    (
                        f"attempt-{topic_id}-{index}",
                        session_id,
                        assessment_id,
                        correct,
                        score,
                        f"2026-12-04T00:00:0{index}+00:00",
                    ),
                )

        mastered = adaptive.topic_performance(connection, "u1", "t1")
        struggling = adaptive.topic_performance(connection, "u1", "t2")
        next_topics = adaptive.recommendations(connection, "u1")

    assert mastered["attempts"] == 3
    assert mastered["mastery"] == 0.9
    assert mastered["response_time_ms"] == 15_000
    assert mastered["next_difficulty"] == 3
    assert struggling["mastery"] == 0.2
    assert struggling["next_difficulty"] == 3
    assert next_topics[0]["topic_id"] == "t2"


def test_question_creation_requires_readable_material_instead_of_silent_fallback(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        register(client)
        subject = client.post("/api/subjects", json={"name": "Physics"}).json()
        topic = client.post(
            f"/api/subjects/{subject['id']}/topics",
            json={"name": "Momentum"},
        ).json()
        session = client.post(
            "/api/learning/sessions", json={"topic_id": topic["id"]}
        )
        assert session.status_code == 201
        response = client.post(
            f"/api/topics/{topic['id']}/questions",
            json={
                "session_id": session.json()["id"],
                "question_type": "mcq",
                "language": "English",
                "count": 1,
            },
        )
    assert response.status_code == 422
    assert "Upload study material" in response.json()["detail"]


def test_classroom_resources_assignments_submissions_and_feedback(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as teacher_client, TestClient(app) as student_client:
        teacher_client.post(
            "/api/auth/register",
            json={
                "name": "Teacher One",
                "email": "teacher@example.test",
                "password": "secure-learning-password",
                "role": "teacher",
            },
        )
        classroom = teacher_client.post(
            "/api/classrooms",
            json={"name": "Physics 101", "subject": "Physics", "description": "Introductory class"},
        )
        assert classroom.status_code == 201
        classroom_id = classroom.json()["id"]

        resource = teacher_client.post(
            f"/api/classrooms/{classroom_id}/resources",
            json={"title": "Momentum guide", "content": "Momentum is mass times velocity."},
        )
        assert resource.status_code == 201
        assignment = teacher_client.post(
            f"/api/classrooms/{classroom_id}/assignments",
            json={"title": "Explain momentum", "description": "Use an example.", "due_at": None},
        )
        assert assignment.status_code == 201
        assignment_id = assignment.json()["id"]

        student_client.post(
            "/api/auth/register",
            json={
                "name": "Student One",
                "email": "student@example.test",
                "password": "secure-learning-password",
                "role": "student",
            },
        )
        assert student_client.post(
            f"/api/classrooms/{classroom_id}/resources",
            json={"title": "Forbidden", "content": "Should fail"},
        ).status_code == 403
        invitation = teacher_client.post(
            f"/api/classrooms/{classroom_id}/invitations"
        )
        assert invitation.status_code == 201
        joined = student_client.post(
            "/api/classrooms/join",
            json={"code": invitation.json()["code"]},
        )
        assert joined.status_code == 200

        assert student_client.get(
            f"/api/classrooms/{classroom_id}/resources"
        ).json()[0]["title"] == "Momentum guide"
        submitted = student_client.post(
            f"/api/assignments/{assignment_id}/submissions",
            json={"content": "Momentum depends on mass and velocity."},
        )
        assert submitted.status_code == 201

        submissions = teacher_client.get(
            f"/api/assignments/{assignment_id}/submissions"
        )
        assert submissions.status_code == 200
        assert submissions.json()[0]["content"] == "Momentum depends on mass and velocity."
        submission_id = submissions.json()[0]["id"]
        feedback = teacher_client.put(
            f"/api/assignment-submissions/{submission_id}/feedback",
            json={"feedback": "Clear explanation. Add one worked example."},
        )
        assert feedback.status_code == 200
        assert feedback.json()["status"] == "reviewed"

        student_submissions = student_client.get(
            f"/api/assignments/{assignment_id}/submissions"
        )
        assert student_submissions.status_code == 200
        assert "worked example" in student_submissions.json()[0]["feedback"]
