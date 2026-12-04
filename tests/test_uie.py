import sqlite3

from fastapi.testclient import TestClient

from backend import ai, database, main, materials

app = main.app


def register_and_setup_topic(client: TestClient, email: str = "learner@example.test"):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "UIE Learner",
            "email": email,
            "password": "secure-learning-password",
            "role": "student",
        },
    )
    assert reg.status_code == 201
    subject = client.post("/api/subjects", json={"name": "Physics"}).json()
    topic = client.post(
        f"/api/subjects/{subject['id']}/topics",
        json={"name": "Newton's Second Law", "description": "F = m * a"},
    ).json()
    upload = client.post(
        "/api/materials",
        data={"subject_id": subject["id"]},
        files={
            "file": (
                "laws.txt",
                b"Force equals mass times acceleration (F = ma). Increasing force increases acceleration for fixed mass.",
                "text/plain",
            )
        },
    )
    assert upload.status_code == 201
    session = client.post("/api/learning/sessions", json={"topic_id": topic["id"]}).json()
    return subject, topic, session


def make_question(client: TestClient, monkeypatch, topic_id: str, session_id: str, question_type: str = "mcq"):
    def fake_generate(instructions, payload):
        qtype = payload["question_type"]
        return {
            "questions": [
                {
                    "question": f"Sample {qtype} question for {payload['topic']['name']} ({len(payload['avoid_questions'])})",
                    "options": ["Doubles", "Halves", "Stays same", "Becomes zero"] if qtype == "mcq" else [],
                    "expected_answer": "Doubles" if qtype == "mcq" else "Acceleration doubles when force doubles at constant mass.",
                    "explanation": "From F = ma, a = F/m so doubling F doubles a.",
                }
            ]
        }

    monkeypatch.setattr(main, "generate_json", fake_generate)
    response = client.post(
        f"/api/topics/{topic_id}/questions",
        json={"session_id": session_id, "question_type": question_type, "language": "English", "count": 1},
    )
    assert response.status_code == 201
    return response.json()["questions"][0]


def test_correct_answer_with_strong_reasoning_does_not_claim_mastery_alone_and_advances_after_followup(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "mcq")

        def eval_strong_mcq(instructions, payload):
            if "student_answer" in payload and "step_purpose" not in payload:
                return {
                    "score": 1.0,
                    "reasoning_quality": "strong",
                    "reasoning_score": 0.92,
                    "conceptual_explanation_quality": "strong",
                    "conceptual_explanation_score": 0.9,
                    "transfer_quality": "not_applicable",
                    "transfer_score": None,
                    "observed_evidence": ["Selected 'Doubles' and cited a = F/m with constant mass."],
                    "inferred_conclusions": ["Demonstrated accurate proportional reasoning on one item."],
                    "uncertainty_status": "moderate",
                    "uncertainty_reason": "Single MCQ item; transfer not yet checked.",
                    "feedback": "Correct answer and clear causal explanation.",
                    "simple_explanation": "Since a = F/m, doubling force doubles acceleration.",
                    "misconceptions": [],
                    "needs_followup": True,
                    "followup_purpose": "transfer_application",
                    "followup_question_type": "problem_solving",
                    "followup_prompt": "A 4 kg cart experiences 12 N. What acceleration results, and what happens if mass becomes 8 kg?",
                    "followup_options": [],
                    "followup_expected_answer": "3 m/s^2, then 1.5 m/s^2.",
                    "recommended_next_action": "Complete the transfer check.",
                }
            return {
                "score": 0.95,
                "reasoning_quality": "strong",
                "reasoning_score": 0.95,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.9,
                "transfer_quality": "strong",
                "transfer_score": 0.95,
                "observed_evidence": ["Computed 3 m/s^2 and 1.5 m/s^2 accurately."],
                "inferred_conclusions": ["Can transfer F=ma to new numerical conditions."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Verified across MCQ reasoning and problem solving.",
                "feedback": "Great transfer to the new mass scenario.",
                "simple_explanation": "Doubling mass halves acceleration for the same force.",
                "misconceptions": [],
                "misconception_resolved": True,
                "needs_application_step": False,
                "recommended_next_action": "Advance to a new topic or schedule delayed recall.",
            }

        monkeypatch.setattr(main, "generate_json", eval_strong_mcq)
        res1 = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={
                "answer": "Doubles",
                "reasoning": "Because a = F/m; when mass is constant, doubling F doubles a.",
                "confidence": "high",
                "response_ms": 4200,
                "language": "English",
            },
        )
        assert res1.status_code == 200
        body1 = res1.json()
        # A single correct answer must never establish Level 3 or 4 mastery
        assert body1["understanding_profile"]["understanding_level"] == 2
        assert body1["diagnostic_sequence"] is not None
        step1 = body1["diagnostic_sequence"]["active_step"]
        assert step1["step_purpose"] == "transfer_application"

        res2 = client.post(
            f"/api/diagnostic/steps/{step1['id']}/answer",
            json={
                "answer": "12/4 = 3 m/s^2; if mass is 8 kg, 12/8 = 1.5 m/s^2.",
                "reasoning": "Acceleration is inversely proportional to mass.",
                "confidence": "high",
                "response_ms": 5000,
                "language": "English",
            },
        )
        assert res2.status_code == 200
        body2 = res2.json()
        assert body2["understanding_profile"]["understanding_level"] == 3
        assert body2["understanding_profile"]["next_action"] == "advance_and_schedule_retention"
        assert len(client.get("/api/learning/delayed-recall").json()) == 1


def test_correct_answer_with_no_reasoning_flags_possible_guess_and_triggers_probe(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "mcq")

        def eval_no_reasoning(instructions, payload):
            return {
                "score": 1.0,
                "reasoning_quality": "strong",  # backend guardrail must override for MCQ without reasoning
                "reasoning_score": 0.9,
                "conceptual_explanation_quality": "missing",
                "conceptual_explanation_score": 0.0,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["Selected 'Doubles' with no written reasoning."],
                "inferred_conclusions": ["Cannot confirm whether selection was guessed."],
                "uncertainty_status": "high",
                "uncertainty_reason": "No reasoning provided.",
                "feedback": "Your choice is right, but please explain why.",
                "simple_explanation": "Force and acceleration rise together when mass stays fixed.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "reasoning_probe",
                "followup_question_type": "short_answer",
                "followup_prompt": "In your own words, why does acceleration double when force doubles?",
                "followup_options": [],
                "followup_expected_answer": "Because a = F/m and mass is constant.",
                "recommended_next_action": "Explain reasoning.",
            }

        monkeypatch.setattr(main, "generate_json", eval_no_reasoning)
        res = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={"answer": "Doubles", "reasoning": "", "response_ms": 1500, "language": "English"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["reasoning_quality"] == "missing"
        assert data["understanding_profile"]["understanding_level"] == 1
        assert data["diagnostic_sequence"]["active_step"]["step_purpose"] == "reasoning_probe"


def test_correct_answer_with_incorrect_reasoning_records_misconception_and_check(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "mcq")

        def eval_wrong_reasoning(instructions, payload):
            return {
                "score": 1.0,
                "reasoning_quality": "incorrect",
                "reasoning_score": 0.1,
                "conceptual_explanation_quality": "weak",
                "conceptual_explanation_score": 0.2,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["Selected 'Doubles' but claimed mass increases acceleration."],
                "inferred_conclusions": ["Possible misconception about mass vs force."],
                "uncertainty_status": "high",
                "uncertainty_reason": "Correct option paired with flawed rationale.",
                "feedback": "Your option matches, but your explanation confuses mass and force.",
                "simple_explanation": "Greater mass actually reduces acceleration for a fixed force.",
                "misconceptions": [
                    {
                        "description": "Believes larger mass increases acceleration.",
                        "evidence_basis": "Stated mass pushes harder to double speed.",
                        "better_model": "a = F / m: force drives acceleration while mass resists it.",
                    }
                ],
                "needs_followup": True,
                "followup_purpose": "misconception_check",
                "followup_question_type": "short_answer",
                "followup_prompt": "If force stays constant and mass doubles, what happens to acceleration and why?",
                "followup_options": [],
                "followup_expected_answer": "It halves because a = F/m.",
                "recommended_next_action": "Clarify the role of mass.",
            }

        monkeypatch.setattr(main, "generate_json", eval_wrong_reasoning)
        res = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={
                "answer": "Doubles",
                "reasoning": "Because bigger mass makes things accelerate faster.",
                "confidence": "high",
                "response_ms": 3000,
                "language": "English",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["understanding_profile"]["understanding_level"] == 1
        assert data["understanding_profile"]["next_action"] == "address_misconception"
        assert data["diagnostic_sequence"]["active_step"]["step_purpose"] == "misconception_check"
        assert len(data["understanding_profile"]["misconceptions"]) == 1


def test_correct_answer_with_low_confidence_honors_guardrail(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q_strong = make_question(client, monkeypatch, topic["id"], session["id"], "short_answer")

        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.95,
                "reasoning_quality": "strong",
                "reasoning_score": 0.9,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.88,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["Correctly explained F = ma proportionality."],
                "inferred_conclusions": ["Underconfident despite accurate reasoning."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Need transfer check.",
                "feedback": "Your reasoning is completely solid.",
                "simple_explanation": "Trust your derivation from F = ma.",
                "misconceptions": [],
                "needs_followup": False,
                "followup_purpose": "none",
                "followup_prompt": "",
                "recommended_next_action": "Try an application check.",
            },
        )
        res_strong = client.post(
            f"/api/assessments/{q_strong['id']}/answer",
            json={
                "answer": "Acceleration doubles because F = ma.",
                "reasoning": "With mass fixed, a = F/m is linear in F.",
                "confidence": "low",
                "response_ms": 4000,
                "language": "English",
            },
        ).json()
        # Low confidence + strong reasoning must NOT be labeled Level 1 (guess)!
        assert res_strong["calibration_label"] == "underconfident"
        assert res_strong["understanding_profile"]["understanding_level"] == 2

        # Separate topic: low confidence + missing reasoning -> uncertain / Level 1
        subject2 = client.post("/api/subjects", json={"name": "Chemistry"}).json()
        topic2 = client.post(f"/api/subjects/{subject2['id']}/topics", json={"name": "Moles"}).json()
        client.post(
            "/api/materials",
            data={"subject_id": subject2["id"]},
            files={"file": ("chem.txt", b"One mole is 6.022e23 particles.", "text/plain")},
        )
        session2 = client.post("/api/learning/sessions", json={"topic_id": topic2["id"]}).json()
        q_weak = make_question(client, monkeypatch, topic2["id"], session2["id"], "mcq")
        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 1.0,
                "reasoning_quality": "missing",
                "reasoning_score": 0.0,
                "conceptual_explanation_quality": "missing",
                "conceptual_explanation_score": 0.0,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["Correct MCQ with low confidence and no reasoning."],
                "inferred_conclusions": ["Uncertain understanding."],
                "uncertainty_status": "high",
                "uncertainty_reason": "No rationale.",
                "feedback": "Explain why you picked this option.",
                "simple_explanation": "A mole counts particles.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "reasoning_probe",
                "followup_question_type": "short_answer",
                "followup_prompt": "Why did you choose that value?",
                "followup_options": [],
                "followup_expected_answer": "Avogadro's constant.",
                "recommended_next_action": "Explain reasoning.",
            },
        )
        res_weak = client.post(
            f"/api/assessments/{q_weak['id']}/answer",
            json={"answer": "Doubles", "reasoning": "", "confidence": "low", "response_ms": 2000, "language": "English"},
        ).json()
        assert res_weak["calibration_label"] == "uncertain"
        assert res_weak["understanding_profile"]["understanding_level"] == 1


def test_incorrect_answer_with_strong_reasoning_and_partial_explanation(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "problem_solving")

        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.3,
                "reasoning_quality": "strong",
                "reasoning_score": 0.85,
                "conceptual_explanation_quality": "partial",
                "conceptual_explanation_score": 0.6,
                "transfer_quality": "partial",
                "transfer_score": 0.55,
                "observed_evidence": ["Set up a = F/m correctly, made arithmetic division slip."],
                "inferred_conclusions": ["Understands causal law; execution error in final number."],
                "uncertainty_status": "moderate",
                "uncertainty_reason": "Reasoning strong despite incorrect numerical answer.",
                "feedback": "Your setup a = F/m is right; check the division.",
                "simple_explanation": "12 divided by 4 is 3, not 4.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "transfer_application",
                "followup_question_type": "descriptive",
                "followup_prompt": "Walk through how dividing force by mass gives acceleration.",
                "followup_options": [],
                "followup_expected_answer": "12 N / 4 kg = 3 m/s^2.",
                "recommended_next_action": "Verify the final step.",
            },
        )
        res = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={
                "answer": "4 m/s^2",
                "reasoning": "Divide net force 12 N by mass 4 kg using a = F/m.",
                "confidence": "medium",
                "response_ms": 4800,
                "language": "English",
            },
        ).json()
        # Guardrail: strong reasoning with incorrect answer is Level 2 Partial, NOT Level 0!
        assert res["understanding_profile"]["understanding_level"] == 2
        assert res["understanding_profile"]["evidence_dimensions"]["reasoning"]["score"] == 0.85


def test_followup_triggers_application_step_and_resolves_misconception(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "short_answer")

        def eval_chain(instructions, payload):
            if "step_purpose" not in payload:
                return {
                    "score": 0.6,
                    "reasoning_quality": "partial",
                    "reasoning_score": 0.55,
                    "conceptual_explanation_quality": "partial",
                    "conceptual_explanation_score": 0.6,
                    "transfer_quality": "not_applicable",
                    "observed_evidence": ["Mentioned force affects motion but omitted mass."],
                    "inferred_conclusions": ["Partial explanation missing inverse mass dependence."],
                    "uncertainty_status": "moderate",
                    "uncertainty_reason": "Incomplete explanation.",
                    "feedback": "You connected force and acceleration, now include mass.",
                    "simple_explanation": "a = F/m depends on both force and mass.",
                    "misconceptions": [
                        {
                            "description": "Omits mass when comparing accelerations.",
                            "evidence_basis": "Did not mention mass in explanation.",
                            "better_model": "Acceleration equals net force divided by mass.",
                        }
                    ],
                    "needs_followup": True,
                    "followup_purpose": "misconception_check",
                    "followup_question_type": "descriptive",
                    "followup_prompt": "Explain how mass changes the acceleration produced by the same push.",
                    "followup_options": [],
                    "followup_expected_answer": "Larger mass produces smaller acceleration.",
                    "recommended_next_action": "Clarify mass effect.",
                }
            if payload["step_purpose"] == "misconception_check":
                return {
                    "score": 0.9,
                    "reasoning_quality": "strong",
                    "reasoning_score": 0.9,
                    "conceptual_explanation_quality": "strong",
                    "conceptual_explanation_score": 0.9,
                    "transfer_quality": "not_applicable",
                    "observed_evidence": ["Explained larger mass resists acceleration."],
                    "inferred_conclusions": ["Misconception resolved; ready for application test."],
                    "uncertainty_status": "low",
                    "uncertainty_reason": "Need transfer check.",
                    "feedback": "Clear explanation of inertia/mass.",
                    "simple_explanation": "Greater mass means smaller acceleration for equal force.",
                    "misconceptions": [],
                    "misconception_resolved": True,
                    "needs_application_step": True,
                    "application_question_type": "problem_solving",
                    "application_prompt": "Two carts get a 10 N push: 2 kg and 5 kg. Compare their accelerations.",
                    "application_options": [],
                    "application_expected_answer": "5 m/s^2 vs 2 m/s^2.",
                    "recommended_next_action": "Complete the application task.",
                }
            return {
                "score": 1.0,
                "reasoning_quality": "strong",
                "reasoning_score": 0.95,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.92,
                "transfer_quality": "strong",
                "transfer_score": 0.96,
                "observed_evidence": ["Correctly computed 5 m/s^2 and 2 m/s^2."],
                "inferred_conclusions": ["Applied F = ma accurately to two objects."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Demonstrated across formats.",
                "feedback": "Excellent application.",
                "simple_explanation": "Both numbers follow a = F/m.",
                "misconceptions": [],
                "misconception_resolved": True,
                "needs_application_step": False,
                "recommended_next_action": "Advance or schedule delayed recall.",
            }

        monkeypatch.setattr(main, "generate_json", eval_chain)
        r1 = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={"answer": "More force means faster acceleration.", "response_ms": 3000, "language": "English"},
        ).json()
        assert r1["understanding_profile"]["understanding_level"] == 2
        step1 = r1["diagnostic_sequence"]["active_step"]

        r2 = client.post(
            f"/api/diagnostic/steps/{step1['id']}/answer",
            json={
                "answer": "Larger mass reduces acceleration for the same force.",
                "reasoning": "Because a = F/m.",
                "confidence": "medium",
                "response_ms": 4000,
                "language": "English",
            },
        ).json()
        assert r2["misconception_resolved"] is True
        assert r2["sequence_status"] == "awaiting_application"
        assert r2["next_step"]["step_purpose"] == "transfer_application"

        app_step = r2["next_step"]
        r3 = client.post(
            f"/api/diagnostic/steps/{app_step['id']}/answer",
            json={
                "answer": "2 kg cart: 5 m/s^2; 5 kg cart: 2 m/s^2.",
                "reasoning": "10/2 = 5 and 10/5 = 2.",
                "confidence": "high",
                "response_ms": 4500,
                "language": "English",
            },
        ).json()
        assert r3["sequence_status"] == "completed"
        assert r3["understanding_profile"]["understanding_level"] == 3
        assert all(m["status"] == "resolved" for m in r3["understanding_profile"]["misconceptions"])


def test_ai_api_failure_preserves_submissions_and_supports_retry_and_reload(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "short_answer")

        def fail_ai(instructions, payload):
            raise ai.AIRateLimitError("Simulated HTTP 429 quota error.")

        monkeypatch.setattr(main, "generate_json", fail_ai)
        failed = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={
                "answer": "Force equals mass times acceleration.",
                "reasoning": "Newton's second law connects net force to acceleration.",
                "confidence": "medium",
                "response_ms": 2500,
                "language": "English",
            },
        )
        assert failed.status_code == 429
        # No fake attempt or evaluation may be recorded
        assert client.get("/api/learning/attempts").json() == []
        pending = client.get("/api/learning/diagnostic/pending").json()
        assert len(pending["pending_submissions"]) == 1
        assert pending["pending_submissions"][0]["answer"] == "Force equals mass times acceleration."

    # Simulate page reload / new client session and AI recovery
    with TestClient(app) as reloaded_client:
        reloaded_client.post(
            "/api/auth/login",
            json={"email": "learner@example.test", "password": "secure-learning-password"},
        )
        pending_after_reload = reloaded_client.get("/api/learning/diagnostic/pending").json()
        assert len(pending_after_reload["pending_submissions"]) == 1

        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.9,
                "reasoning_quality": "strong",
                "reasoning_score": 0.9,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.9,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["Correctly stated F=ma."],
                "inferred_conclusions": ["Accurate explanation."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Single item; follow-up needed.",
                "feedback": "Good explanation.",
                "simple_explanation": "F = ma.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "transfer_application",
                "followup_question_type": "short_answer",
                "followup_prompt": "Give an everyday example of F = ma.",
                "followup_options": [],
                "followup_expected_answer": "Pushing an empty vs full shopping cart.",
                "recommended_next_action": "Answer follow-up.",
            },
        )
        retried = reloaded_client.post(f"/api/assessments/{q1['id']}/retry")
        assert retried.status_code == 200
        step_id = retried.json()["diagnostic_sequence"]["active_step"]["id"]
        assert reloaded_client.get("/api/learning/diagnostic/pending").json()["pending_submissions"] == []

        # Now fail AI on follow-up submission and verify preservation + retry
        monkeypatch.setattr(main, "generate_json", fail_ai)
        step_fail = reloaded_client.post(
            f"/api/diagnostic/steps/{step_id}/answer",
            json={"answer": "An empty cart accelerates faster than a full one.", "response_ms": 2000, "language": "English"},
        )
        assert step_fail.status_code == 429
        open_seqs = reloaded_client.get("/api/learning/diagnostic/pending").json()["diagnostic_sequences"]
        assert len(open_seqs) == 1
        assert open_seqs[0]["active_step"]["evaluation_status"] == "pending_ai_retry"

        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.95,
                "reasoning_quality": "strong",
                "reasoning_score": 0.95,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.9,
                "transfer_quality": "strong",
                "transfer_score": 0.95,
                "observed_evidence": ["Used shopping cart transfer example."],
                "inferred_conclusions": ["Transfer demonstrated."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Verified.",
                "feedback": "Great example.",
                "simple_explanation": "Less mass means more acceleration for the same push.",
                "misconceptions": [],
                "needs_application_step": False,
                "recommended_next_action": "Advance.",
            },
        )
        step_retry = reloaded_client.post(f"/api/diagnostic/steps/{step_id}/retry")
        assert step_retry.status_code == 200
        assert step_retry.json()["understanding_profile"]["understanding_level"] == 3


def test_student_data_isolation_for_uie_and_diagnostic_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client_a:
        _, topic_a, session_a = register_and_setup_topic(client_a, "alice@example.test")
        q_a = make_question(client_a, monkeypatch, topic_a["id"], session_a["id"], "mcq")
        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 1.0,
                "reasoning_quality": "missing",
                "reasoning_score": 0.0,
                "conceptual_explanation_quality": "missing",
                "conceptual_explanation_score": 0.0,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["MCQ without reasoning."],
                "inferred_conclusions": ["Needs probe."],
                "uncertainty_status": "high",
                "uncertainty_reason": "No reasoning.",
                "feedback": "Explain.",
                "simple_explanation": "F = ma.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "reasoning_probe",
                "followup_question_type": "short_answer",
                "followup_prompt": "Why?",
                "followup_options": [],
                "followup_expected_answer": "F = ma",
                "recommended_next_action": "Explain.",
            },
        )
        step_a = client_a.post(
            f"/api/assessments/{q_a['id']}/answer",
            json={"answer": "Doubles", "response_ms": 1000, "language": "English"},
        ).json()["diagnostic_sequence"]["active_step"]["id"]

    with TestClient(app) as client_b:
        client_b.post(
            "/api/auth/register",
            json={
                "name": "Bob",
                "email": "bob@example.test",
                "password": "secure-learning-password",
                "role": "student",
            },
        )
        assert client_b.get(f"/api/topics/{topic_a['id']}/understanding").status_code == 404
        assert client_b.post(f"/api/diagnostic/steps/{step_a}/answer", json={"answer": "hijack", "response_ms": 100, "language": "English"}).status_code == 404
        assert client_b.post(f"/api/diagnostic/steps/{step_a}/retry").status_code == 404
        assert client_b.post(f"/api/topics/{topic_a['id']}/delayed-recall/start").status_code == 404
        assert client_b.get("/api/learning/understanding").json()["profiles"] == []
        assert client_b.get("/api/learning/delayed-recall").json() == []


def test_delayed_recall_advances_to_level_4_or_steps_back_when_weakened(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "short_answer")

        # Reach Level 3 first
        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.95,
                "reasoning_quality": "strong",
                "reasoning_score": 0.95,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.9,
                "transfer_quality": "strong",
                "transfer_score": 0.9,
                "observed_evidence": ["Explained F=ma clearly."],
                "inferred_conclusions": ["Good."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Verify transfer.",
                "feedback": "Good.",
                "simple_explanation": "F=ma.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "transfer_application",
                "followup_question_type": "problem_solving",
                "followup_prompt": "Solve F=ma for m=3, a=4.",
                "followup_options": [],
                "followup_expected_answer": "12 N.",
                "recommended_next_action": "Transfer check.",
            },
        )
        step1 = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={"answer": "F = ma", "reasoning": "Force scales linearly with acceleration.", "confidence": "high", "response_ms": 3000, "language": "English"},
        ).json()["diagnostic_sequence"]["active_step"]
        res_lvl3 = client.post(
            f"/api/diagnostic/steps/{step1['id']}/answer",
            json={"answer": "12 N", "reasoning": "3 * 4 = 12", "confidence": "high", "response_ms": 2000, "language": "English"},
        ).json()
        assert res_lvl3["understanding_profile"]["understanding_level"] == 3

        # Trigger delayed recall and pass -> Level 4
        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "questions": [
                    {
                        "question": "Later recall: calculate net force for 6 kg accelerating at 2 m/s^2.",
                        "options": [],
                        "expected_answer": "12 N.",
                        "explanation": "F = 6 * 2 = 12 N.",
                    }
                ]
            },
        )
        recall_start = client.post(f"/api/topics/{topic['id']}/delayed-recall/start").json()
        assert recall_start["is_delayed_recall"] is True
        recall_q = recall_start["questions"][0]

        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.95,
                "reasoning_quality": "strong",
                "reasoning_score": 0.95,
                "conceptual_explanation_quality": "strong",
                "conceptual_explanation_score": 0.92,
                "transfer_quality": "strong",
                "transfer_score": 0.95,
                "observed_evidence": ["Recalled F=ma after interval and solved 6*2=12 N."],
                "inferred_conclusions": ["Retained understanding demonstrated."],
                "uncertainty_status": "low",
                "uncertainty_reason": "Retention confirmed.",
                "feedback": "Strong retention.",
                "simple_explanation": "F = 6 * 2 = 12 N.",
                "misconceptions": [],
                "needs_followup": False,
                "followup_purpose": "none",
                "followup_prompt": "",
                "recommended_next_action": "Advance.",
            },
        )
        recall_pass = client.post(
            f"/api/assessments/{recall_q['id']}/answer",
            json={"answer": "12 N", "reasoning": "F = ma = 6 * 2", "confidence": "high", "response_ms": 2500, "language": "English", "is_delayed_recall": True},
        ).json()
        assert recall_pass["understanding_profile"]["understanding_level"] == 4
        assert recall_pass["understanding_profile"]["evidence_dimensions"]["delayed_recall"]["status"] == "retained"

        # Now test weakened retention on a second delayed recall check -> steps back to Level 2 without erasing history
        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "questions": [
                    {
                        "question": "Second recall: what is acceleration if F=20 N and m=10 kg?",
                        "options": [],
                        "expected_answer": "2 m/s^2.",
                        "explanation": "a = F/m = 20/10 = 2.",
                    }
                ]
            },
        )
        recall_q2 = client.post(f"/api/topics/{topic['id']}/delayed-recall/start").json()["questions"][0]
        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.2,
                "reasoning_quality": "weak",
                "reasoning_score": 0.25,
                "conceptual_explanation_quality": "weak",
                "conceptual_explanation_score": 0.25,
                "transfer_quality": "weak",
                "transfer_score": 0.2,
                "observed_evidence": ["Forgot to divide by mass."],
                "inferred_conclusions": ["Retention weakened."],
                "uncertainty_status": "moderate",
                "uncertainty_reason": "Needs refresher.",
                "feedback": "Remember a = F/m.",
                "simple_explanation": "Divide force by mass: 20 / 10 = 2.",
                "misconceptions": [],
                "needs_followup": False,
                "followup_purpose": "none",
                "followup_prompt": "",
                "recommended_next_action": "Refresh and retest.",
            },
        )
        recall_fail = client.post(
            f"/api/assessments/{recall_q2['id']}/answer",
            json={"answer": "200 m/s^2", "reasoning": "I multiplied them.", "confidence": "low", "response_ms": 3000, "language": "English", "is_delayed_recall": True},
        ).json()
        assert recall_fail["understanding_profile"]["understanding_level"] == 2
        assert recall_fail["understanding_profile"]["evidence_dimensions"]["delayed_recall"]["status"] == "weakened"
        assert recall_fail["understanding_profile"]["next_action"] == "refresh_and_retest"
        history = client.get(f"/api/topics/{topic['id']}/understanding").json()["history"]
        assert len(history) >= 3


def test_single_incorrect_answer_and_repeated_incorrect_answers_level_0(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "learnmate.sqlite3")
    monkeypatch.setattr(materials, "UPLOAD_DIR", tmp_path / "uploads")
    with TestClient(app) as client:
        _, topic, session = register_and_setup_topic(client)
        q1 = make_question(client, monkeypatch, topic["id"], session["id"], "short_answer")

        monkeypatch.setattr(
            main,
            "generate_json",
            lambda instructions, payload: {
                "score": 0.1,
                "reasoning_quality": "weak",
                "reasoning_score": 0.2,
                "conceptual_explanation_quality": "missing",
                "conceptual_explanation_score": 0.0,
                "transfer_quality": "not_applicable",
                "observed_evidence": ["Incorrect response without clear steps."],
                "inferred_conclusions": ["Single wrong attempt; gather more evidence."],
                "uncertainty_status": "high",
                "uncertainty_reason": "Only one observation.",
                "feedback": "Let's look at F=ma together.",
                "simple_explanation": "Force equals mass times acceleration.",
                "misconceptions": [],
                "needs_followup": True,
                "followup_purpose": "conceptual_explanation",
                "followup_question_type": "short_answer",
                "followup_prompt": "What quantities does F = ma connect?",
                "followup_options": [],
                "followup_expected_answer": "Force, mass, and acceleration.",
                "recommended_next_action": "Gather more evidence.",
            },
        )
        first = client.post(
            f"/api/assessments/{q1['id']}/answer",
            json={"answer": "Not sure", "response_ms": 1200, "language": "English"},
        ).json()
        # Guardrail: one incorrect answer must NOT label Level 0 Not demonstrated
        assert first["understanding_profile"]["understanding_level"] is None
        assert first["understanding_profile"]["understanding_label"] == "Not yet assessed"

        # Second unsuccessful observation -> Level 0 Not demonstrated
        step1 = first["diagnostic_sequence"]["active_step"]
        second = client.post(
            f"/api/diagnostic/steps/{step1['id']}/answer",
            json={"answer": "Velocity and time", "response_ms": 1500, "language": "English"},
        ).json()
        assert second["understanding_profile"]["understanding_level"] == 0
        assert second["understanding_profile"]["understanding_label"] == "Level 0 – Not demonstrated"


def test_pre_uie_database_schema_migrates_safely(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy.sqlite3"
    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    with sqlite3.connect(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT, email TEXT, role TEXT, password_hash TEXT, created_at TEXT);
            CREATE TABLE subjects (id TEXT PRIMARY KEY, user_id TEXT, name TEXT, description TEXT, created_at TEXT);
            CREATE TABLE topics (id TEXT PRIMARY KEY, user_id TEXT, subject_id TEXT, name TEXT, description TEXT, created_at TEXT);
            CREATE TABLE learning_sessions (id TEXT PRIMARY KEY, user_id TEXT, subject_id TEXT, topic_id TEXT, started_at TEXT, ended_at TEXT);
            CREATE TABLE assessments (id TEXT PRIMARY KEY, user_id TEXT, session_id TEXT, topic_id TEXT, question TEXT, question_type TEXT, difficulty INTEGER, options_json TEXT, expected_answer TEXT, explanation TEXT, source_material_id TEXT, fingerprint TEXT, created_at TEXT);
            CREATE TABLE attempts (id TEXT PRIMARY KEY, user_id TEXT, session_id TEXT, assessment_id TEXT, answer TEXT, is_correct INTEGER, score REAL, feedback TEXT, misconceptions_json TEXT, response_ms INTEGER, created_at TEXT);
            INSERT INTO users VALUES ('u1', 'Ada', 'ada@example.test', 'student', 'h', '2026-12-01');
            INSERT INTO subjects VALUES ('s1', 'u1', 'Math', '', '2026-12-01');
            INSERT INTO topics VALUES ('t1', 'u1', 's1', 'Algebra', '', '2026-12-01');
            INSERT INTO learning_sessions VALUES ('ls1', 'u1', 's1', 't1', '2026-12-01', NULL);
            INSERT INTO assessments VALUES ('a1', 'u1', 'ls1', 't1', '2x=6', 'short_answer', 2, '[]', '3', 'Divide by 2', NULL, 'fp1', '2026-12-01');
            INSERT INTO attempts VALUES ('at1', 'u1', 'ls1', 'a1', '3', 1, 1.0, 'Good', '[]', 1000, '2026-12-01');
            """
        )
    database.initialize_database()
    with database.connect() as connection:
        cols = {r["name"] for r in connection.execute("PRAGMA table_info(attempts)")}
        assert {"reasoning_text", "confidence_level", "evaluation_json", "is_delayed_recall"}.issubset(cols)
        row = connection.execute("SELECT answer, reasoning_text FROM attempts WHERE id = 'at1'").fetchone()
        assert row["answer"] == "3"
        assert row["reasoning_text"] == ""
