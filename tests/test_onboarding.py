import sqlite3

from fastapi.testclient import TestClient

from backend import database, main

app = main.app


def register_user(client: TestClient, email: str, role: str = "student", name: str = "Test User") -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "secure-learning-password",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_student_onboarding_saves_profile_and_communication_preferences(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        register_user(client, "student1@example.test", role="student", name="Asha")

        initial = client.get("/api/student/onboarding")
        assert initial.status_code == 200
        assert initial.json() == {"completed": False, "skipped": False, "profile": None}

        payload = {
            "education_level": "College",
            "subjects": ["Biology", "Computer Science"],
            "interests": "Genetics and interactive coding",
            "learning_goals": ["Understand cellular respiration", "Build strong reasoning"],
            "preferred_language": "Kannada",
            "learning_preferences": ["step_by_step", "interactive", "text", "captions"],
            "study_availability": "1.5 hours/day",
            "communication_preferences": {
                "communication_profile": "speak-read",
                "input_modes": ["voice", "text"],
                "output_modes": ["written", "captions"],
                "learning_styles": ["step_by_step", "interactive"],
                "input_language": "en-IN",
                "output_language": "kn-IN",
                "speech_rate": 1.0,
                "caption_size": "large",
                "simple_language": True,
                "high_contrast": True,
            },
        }
        saved = client.put("/api/student/onboarding", json=payload)
        assert saved.status_code == 200
        body = saved.json()
        assert body["completed"] is True
        assert body["skipped"] is False
        assert body["profile"]["interests"] == "Genetics and interactive coding"
        assert body["profile"]["learning_preferences"] == ["step_by_step", "interactive", "text", "captions"]
        assert body["communication_preferences"]["output_language"] == "kn-IN"
        assert body["communication_preferences"]["high_contrast"] is True

        # Verify persisted across onboarding + communication preference endpoints
        reloaded = client.get("/api/student/onboarding").json()
        assert reloaded["completed"] is True
        assert reloaded["profile"]["subjects"] == ["Biology", "Computer Science"]
        prefs = client.get("/api/preferences/communication").json()
        assert prefs["communication_profile"] == "speak-read"
        assert prefs["simple_language"] is True
        assert prefs["caption_size"] == "large"

        # Verify revisiting/updating onboarding preserves completed=True and updates interests
        payload["interests"] = "Neuroscience and Python"
        updated = client.put("/api/student/onboarding", json=payload)
        assert updated.status_code == 200
        assert updated.json()["profile"]["interests"] == "Neuroscience and Python"


def test_student_onboarding_skip_preserves_dashboard_and_personal_learning(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        register_user(client, "skipper@example.test", role="student", name="Skipper")

        skip_res = client.post("/api/student/onboarding/skip")
        assert skip_res.status_code == 200
        assert skip_res.json()["completed"] is False
        assert skip_res.json()["skipped"] is True

        status = client.get("/api/student/onboarding").json()
        assert status["skipped"] is True
        assert status["completed"] is False

        # Dashboard and personal learning remain fully accessible after skipping
        assert client.get("/api/learning/overview").status_code == 200
        subj = client.post("/api/subjects", json={"name": "Physics"})
        assert subj.status_code == 201
        convo = client.post("/api/ai/conversations", json={"topic_id": None})
        assert convo.status_code == 201

        # Revisit onboarding later and complete it -> clears skipped flag
        done = client.put(
            "/api/student/onboarding",
            json={
                "education_level": "Independent learner",
                "subjects": ["Physics"],
                "interests": "Optics",
                "learning_goals": ["Master fundamentals"],
                "preferred_language": "English",
                "learning_preferences": ["step_by_step"],
                "study_availability": "30 mins/day",
            },
        )
        assert done.status_code == 200
        assert done.json()["completed"] is True
        assert done.json()["skipped"] is False


def test_teacher_onboarding_skip_save_revisit_and_role_guards(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        register_user(client, "teacher1@example.test", role="teacher", name="Prof. Rao")

        # Role guards: teacher cannot use student onboarding routes
        assert client.get("/api/student/onboarding").status_code == 403
        assert client.post("/api/student/onboarding/skip").status_code == 403

        initial = client.get("/api/teacher/onboarding")
        assert initial.status_code == 200
        assert initial.json() == {"completed": False, "skipped": False, "profile": None}

        skipped = client.post("/api/teacher/onboarding/skip")
        assert skipped.status_code == 200
        assert skipped.json()["skipped"] is True
        assert skipped.json()["completed"] is False

        # Classroom endpoints remain intact after skipping
        classroom = client.post("/api/classrooms", json={"name": "CS 101", "subject": "CS"})
        assert classroom.status_code == 201

        saved = client.put(
            "/api/teacher/onboarding",
            json={
                "teaching_level": "College / University",
                "subjects": ["Algorithms", "Data Structures"],
                "institution_or_context": "Engineering College",
                "teaching_goals": ["Check conceptual reasoning"],
                "preferred_language": "English",
                "teaching_focus": "Misconception detection in recursion",
                "communication_preferences": {
                    "communication_profile": "text-first",
                    "input_modes": ["text"],
                    "output_modes": ["written", "captions"],
                    "learning_styles": ["step_by_step"],
                    "input_language": "en-IN",
                    "output_language": "en-IN",
                    "speech_rate": 1.0,
                    "caption_size": "medium",
                    "simple_language": False,
                    "high_contrast": False,
                },
            },
        )
        assert saved.status_code == 200
        data = saved.json()
        assert data["completed"] is True
        assert data["skipped"] is False
        assert data["profile"]["teaching_level"] == "College / University"
        assert data["profile"]["subjects"] == ["Algorithms", "Data Structures"]
        assert data["communication_preferences"]["communication_profile"] == "text-first"

    # Student cannot access teacher onboarding routes
    with TestClient(app) as student_client:
        register_user(student_client, "student2@example.test", role="student", name="Student Two")
        assert student_client.get("/api/teacher/onboarding").status_code == 403
        assert student_client.post("/api/teacher/onboarding/skip").status_code == 403


def test_student_profiles_migration_adds_onboarding_skipped(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy_onboarding.sqlite3"
    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                role TEXT NOT NULL CHECK (role IN ('student', 'teacher')),
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE communication_preferences (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                communication_profile TEXT NOT NULL DEFAULT 'custom',
                input_modes_json TEXT NOT NULL DEFAULT '["text"]',
                output_modes_json TEXT NOT NULL DEFAULT '["written","captions"]',
                learning_styles_json TEXT NOT NULL DEFAULT '["step_by_step"]',
                input_language TEXT NOT NULL DEFAULT 'en-IN',
                output_language TEXT NOT NULL DEFAULT 'en-IN',
                speech_rate REAL NOT NULL DEFAULT 1.0,
                caption_size TEXT NOT NULL DEFAULT 'medium',
                simple_language INTEGER NOT NULL DEFAULT 0,
                high_contrast INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE student_profiles (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                education_level TEXT NOT NULL DEFAULT '',
                subjects_json TEXT NOT NULL DEFAULT '[]',
                interests TEXT NOT NULL DEFAULT '',
                learning_goals_json TEXT NOT NULL DEFAULT '[]',
                preferred_language TEXT NOT NULL DEFAULT 'English',
                learning_preferences_json TEXT NOT NULL DEFAULT '[]',
                study_availability TEXT NOT NULL DEFAULT '',
                onboarding_completed INTEGER NOT NULL DEFAULT 0 CHECK (onboarding_completed IN (0, 1)),
                updated_at TEXT NOT NULL
            );
            INSERT INTO users VALUES ('u1', 'Legacy Student', 'legacy@example.test', 'student', 'hash', '2026-12-01T00:00:00Z');
            INSERT INTO student_profiles VALUES ('u1', 'College', '["Math"]', 'Calculus', '["Pass"]', 'English', '["step_by_step"]', '1h', 1, '2026-12-01T00:00:00Z');
            """
        )

    database.initialize_database()

    with database.connect() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(student_profiles)")}
        assert "onboarding_skipped" in cols
        row = conn.execute("SELECT * FROM student_profiles WHERE user_id = 'u1'").fetchone()
        assert row["onboarding_completed"] == 1
        assert row["onboarding_skipped"] == 0
        assert row["interests"] == "Calculus"


def test_session_restoration_preserves_role_and_onboarding_state(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    with TestClient(app) as client:
        student = register_user(client, "restore_s@example.test", role="student", name="Restore Student")
        session = client.get("/api/auth/session")
        assert session.status_code == 200
        assert session.json()["authenticated"] is True
        assert session.json()["user"]["id"] == student["id"]
        assert session.json()["user"]["role"] == "student"

        # Before onboarding: neither completed nor skipped
        assert client.get("/api/student/onboarding").json()["completed"] is False
        assert client.get("/api/student/onboarding").json()["skipped"] is False

        # After skip: session remains authenticated and onboarding reports skipped=True
        assert client.post("/api/student/onboarding/skip").json()["skipped"] is True
        session_after_skip = client.get("/api/auth/session").json()
        assert session_after_skip["authenticated"] is True
        assert client.get("/api/student/onboarding").json()["skipped"] is True

    with TestClient(app) as teacher_client:
        teacher = register_user(teacher_client, "restore_t@example.test", role="teacher", name="Restore Teacher")
        t_session = teacher_client.get("/api/auth/session").json()
        assert t_session["authenticated"] is True
        assert t_session["user"]["id"] == teacher["id"]
        assert t_session["user"]["role"] == "teacher"
        assert teacher_client.get("/api/teacher/onboarding").json() == {
            "completed": False,
            "skipped": False,
            "profile": None,
        }

