import sqlite3
from typing import Any

from backend import uie


def topic_performance(
    connection: sqlite3.Connection, user_id: str, topic_id: str
) -> dict[str, Any]:
    rows = connection.execute(
        """
        SELECT a.score, a.is_correct, a.response_ms, a.created_at, q.difficulty
        FROM attempts a
        JOIN assessments q ON q.id = a.assessment_id
        WHERE a.user_id = ? AND q.topic_id = ?
        ORDER BY a.created_at DESC
        """,
        (user_id, topic_id),
    ).fetchall()
    attempts = [dict(row) for row in rows]
    recent_questions = [
        row["question"]
        for row in connection.execute(
            """
            SELECT question FROM assessments
            WHERE user_id = ? AND topic_id = ?
            ORDER BY created_at DESC LIMIT 20
            """,
            (user_id, topic_id),
        ).fetchall()
    ]
    existing_fingerprints = {
        row["fingerprint"]
        for row in connection.execute(
            "SELECT fingerprint FROM assessments WHERE user_id = ? AND topic_id = ?",
            (user_id, topic_id),
        ).fetchall()
    }
    if not attempts:
        return {
            "attempts": 0,
            "mastery": None,
            "accuracy": None,
            "response_time_ms": 0,
            "next_difficulty": 2,
            "recent_questions": recent_questions,
            "existing_fingerprints": existing_fingerprints,
        }

    recent = attempts[:5]
    weights = [1.0 / (index + 1) for index in range(len(recent))]
    mastery = sum(row["score"] * weight for row, weight in zip(recent, weights)) / sum(weights)
    accuracy = sum(row["is_correct"] for row in attempts) / len(attempts)
    last_three_correct = len(attempts) >= 3 and all(row["is_correct"] for row in attempts[:3])
    last_two_struggles = len(attempts) >= 2 and all(
        row["score"] < 0.5 for row in attempts[:2]
    )
    latest_difficulty = attempts[0]["difficulty"]
    if last_three_correct and mastery >= 0.75:
        next_difficulty = min(5, latest_difficulty + 1)
    elif last_two_struggles:
        next_difficulty = max(1, latest_difficulty - 1)
    else:
        next_difficulty = latest_difficulty

    return {
        "attempts": len(attempts),
        "mastery": round(mastery, 3),
        "accuracy": round(accuracy, 3),
        "response_time_ms": sum(row["response_ms"] for row in attempts),
        "next_difficulty": next_difficulty,
        "recent_questions": recent_questions,
        "existing_fingerprints": existing_fingerprints,
    }


def recommendations(connection: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    topics = connection.execute(
        """
        SELECT t.id, t.name, t.description, s.name AS subject_name
        FROM topics t JOIN subjects s ON s.id = t.subject_id
        WHERE t.user_id = ? AND s.user_id = ?
        ORDER BY t.created_at
        """,
        (user_id, user_id),
    ).fetchall()
    result = []
    for topic in topics:
        performance = topic_performance(connection, user_id, topic["id"])
        profile = uie.get_topic_profile(connection, user_id, topic["id"])
        level = profile["understanding_level"]
        retention = profile["evidence_dimensions"]["delayed_recall"]["status"]
        if performance["mastery"] is None and level is None:
            reason = "Not yet assessed; start with a baseline question and explain your reasoning."
            priority = 0.1
        elif retention == "due":
            reason = "Delayed recall check is due to verify whether earlier understanding is retained."
            priority = 0.92
        elif retention == "weakened":
            reason = profile["next_action_reason"]
            priority = 0.95
        elif level == 0:
            reason = profile["next_action_reason"]
            priority = 1.0 - (performance["mastery"] or 0.0) * 0.2
        elif level == 1:
            reason = profile["next_action_reason"]
            priority = 0.88 - (performance["mastery"] or 0.0) * 0.1
        elif level == 2 or (performance["mastery"] is not None and performance["mastery"] < 0.65):
            reason = profile["next_action_reason"] or "Partial understanding observed; explore a targeted example or application check."
            priority = 0.78 - (performance["mastery"] or 0.0) * 0.2
        elif level == 3:
            reason = profile["next_action_reason"]
            priority = 0.35 - (performance["mastery"] or 0.0) / 10
        else:
            reason = profile["next_action_reason"]
            priority = 0.20 - (performance["mastery"] or 0.0) / 10
        result.append(
            {
                "topic_id": topic["id"],
                "topic": topic["name"],
                "subject": topic["subject_name"],
                "description": topic["description"],
                "mastery": performance["mastery"],
                "accuracy": performance["accuracy"],
                "attempts": performance["attempts"],
                "response_time_ms": performance["response_time_ms"],
                "next_difficulty": performance["next_difficulty"],
                "reason": reason,
                "understanding_level": level,
                "understanding_label": profile["understanding_label"],
                "uncertainty_status": profile["uncertainty_status"],
                "next_action": profile["next_action"],
                "next_action_label": profile["next_action_label"],
                "next_action_reason": profile["next_action_reason"],
                "evidence_dimensions": profile["evidence_dimensions"],
                "evidence_summary": profile["evidence_summary"],
                "misconceptions": profile["misconceptions"],
                "_priority": priority,
            }
        )
    result.sort(key=lambda item: item["_priority"], reverse=True)
    for item in result:
        del item["_priority"]
    return result
