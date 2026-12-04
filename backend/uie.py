import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

CONFIDENCE_SCORES: dict[str, float] = {
    "low": 0.25,
    "medium": 0.60,
    "high": 0.95,
}

QUALITY_SCORES: dict[str, float] = {
    "missing": 0.0,
    "incorrect": 0.1,
    "weak": 0.3,
    "partial": 0.6,
    "strong": 0.92,
}

UNDERSTANDING_LABELS: dict[int | None, str] = {
    None: "Not yet assessed",
    0: "Level 0 – Not demonstrated",
    1: "Level 1 – Possible guessing or uncertain understanding",
    2: "Level 2 – Partial understanding",
    3: "Level 3 – Understanding demonstrated",
    4: "Level 4 – Strong and retained understanding",
}

NEXT_ACTION_DESCRIPTIONS: dict[str, str] = {
    "gather_baseline": "Complete an initial practice question with a short explanation to establish baseline evidence.",
    "gather_more_evidence": "One answer is not enough to judge understanding; complete the follow-up check to gather clearer evidence.",
    "explain_and_retest": "Explain the reasoning in your own words and answer a fresh question to verify this was not a guess.",
    "address_misconception": "Review why the current mental model breaks down, compare it with the accurate model, and try a diagnostic retest.",
    "target_missing_part": "Review the missing connection with a worked example and complete a targeted or application question.",
    "refresh_and_retest": "Earlier understanding weakened over time; review a brief refresher and complete a retrieval question.",
    "advance_and_schedule_retention": "Understanding is demonstrated in this session; try advanced transfer practice, explore a new topic, and revisit later for retention.",
    "advance_or_transfer": "Understanding is strong and retained; advance to a new topic or deeper transfer challenges.",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


def clamp_score(value: Any, fallback: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    return max(0.0, min(1.0, float(value)))


def normalize_quality(label: Any, numeric: Any = None, default: str = "weak") -> tuple[str, float]:
    text = str(label or "").strip().lower()
    if text in QUALITY_SCORES:
        score = clamp_score(numeric, QUALITY_SCORES[text])
        return text, round(score, 3)
    if text == "not_applicable":
        return "not_applicable", 0.0
    if isinstance(numeric, (int, float)) and not isinstance(numeric, bool):
        score = clamp_score(numeric)
        if score >= 0.8:
            return "strong", round(score, 3)
        if score >= 0.5:
            return "partial", round(score, 3)
        if score >= 0.2:
            return "weak", round(score, 3)
        return "incorrect", round(score, 3)
    return default, QUALITY_SCORES.get(default, 0.3)


def normalize_misconceptions(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    items: list[dict[str, str]] = []
    for entry in raw[:10]:
        if isinstance(entry, str):
            text = entry.strip()[:1000]
            if text:
                items.append({"description": text, "evidence_basis": "", "better_model": ""})
        elif isinstance(entry, dict):
            description = str(entry.get("description", "")).strip()[:1000]
            if not description:
                continue
            items.append(
                {
                    "description": description,
                    "evidence_basis": str(entry.get("evidence_basis", "")).strip()[:1000],
                    "better_model": str(entry.get("better_model", "")).strip()[:1500],
                }
            )
    return items


def classify_confidence_calibration(
    confidence_level: str,
    is_correct: bool,
    reasoning_quality: str,
) -> str:
    if is_correct and confidence_level == "low":
        return "underconfident" if reasoning_quality in {"strong", "partial"} else "uncertain"
    if not is_correct and confidence_level == "high":
        return "overconfident"
    if is_correct and confidence_level in {"medium", "high"}:
        return "calibrated" if reasoning_quality in {"strong", "partial"} else "overconfident"
    if not is_correct and confidence_level == "low":
        return "calibrated"
    return "mixed"


def record_evidence(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    topic_id: str,
    dimension: str,
    value_numeric: float | None,
    value_label: str,
    evidence_kind: str,
    source: str,
    question_format: str = "",
    rationale: str = "",
    session_id: str | None = None,
    assessment_id: str | None = None,
    attempt_id: str | None = None,
    diagnostic_step_id: str | None = None,
    is_delayed_recall: bool = False,
    created_at: str | None = None,
) -> None:
    connection.execute(
        """
        INSERT INTO evidence_records(
            id, user_id, topic_id, session_id, assessment_id, attempt_id,
            diagnostic_step_id, dimension, value_numeric, value_label,
            evidence_kind, source, question_format, rationale,
            is_delayed_recall, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            user_id,
            topic_id,
            session_id,
            assessment_id,
            attempt_id,
            diagnostic_step_id,
            dimension,
            value_numeric,
            value_label[:80],
            evidence_kind,
            source[:80],
            question_format[:40],
            rationale[:1500],
            int(is_delayed_recall),
            created_at or iso_now(),
        ),
    )


def record_confidence(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    topic_id: str,
    confidence_level: str | None,
    is_correct: bool,
    reasoning_quality: str,
    attempt_id: str | None = None,
    diagnostic_step_id: str | None = None,
    created_at: str | None = None,
) -> str | None:
    if confidence_level not in CONFIDENCE_SCORES:
        return None
    calibration_label = classify_confidence_calibration(
        confidence_level, is_correct, reasoning_quality
    )
    now = created_at or iso_now()
    numeric = CONFIDENCE_SCORES[confidence_level]
    connection.execute(
        """
        INSERT INTO confidence_responses(
            id, user_id, topic_id, attempt_id, diagnostic_step_id,
            confidence_level, confidence_numeric, is_correct,
            calibration_label, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            user_id,
            topic_id,
            attempt_id,
            diagnostic_step_id,
            confidence_level,
            numeric,
            int(is_correct),
            calibration_label,
            now,
        ),
    )
    record_evidence(
        connection,
        user_id=user_id,
        topic_id=topic_id,
        dimension="confidence",
        value_numeric=numeric,
        value_label=confidence_level,
        evidence_kind="self_reported",
        source="student_confidence",
        rationale=f"Self-reported {confidence_level} confidence ({calibration_label}).",
        attempt_id=attempt_id,
        diagnostic_step_id=diagnostic_step_id,
        created_at=now,
    )
    return calibration_label


def upsert_misconceptions(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    topic_id: str,
    misconceptions: list[dict[str, str]],
    assessment_id: str | None = None,
    diagnostic_step_id: str | None = None,
    confirm_existing: bool = False,
    created_at: str | None = None,
) -> None:
    now = created_at or iso_now()
    for item in misconceptions:
        description = item["description"]
        existing = connection.execute(
            """
            SELECT id, status FROM misconception_records
            WHERE user_id = ? AND topic_id = ? AND lower(description) = lower(?)
            LIMIT 1
            """,
            (user_id, topic_id, description),
        ).fetchone()
        if existing:
            new_status = "confirmed" if confirm_existing else existing["status"]
            if existing["status"] == "resolved":
                new_status = "suspected"
            connection.execute(
                """
                UPDATE misconception_records
                SET status = ?,
                    evidence_basis = COALESCE(NULLIF(?, ''), evidence_basis),
                    better_model = COALESCE(NULLIF(?, ''), better_model),
                    updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    new_status,
                    item.get("evidence_basis", ""),
                    item.get("better_model", ""),
                    now,
                    existing["id"],
                    user_id,
                ),
            )
        else:
            connection.execute(
                """
                INSERT INTO misconception_records(
                    id, user_id, topic_id, assessment_id, diagnostic_step_id,
                    description, evidence_basis, better_model, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    user_id,
                    topic_id,
                    assessment_id,
                    diagnostic_step_id,
                    description,
                    item.get("evidence_basis", ""),
                    item.get("better_model", ""),
                    "confirmed" if confirm_existing else "suspected",
                    now,
                    now,
                ),
            )


def resolve_topic_misconceptions(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    topic_id: str,
    updated_at: str | None = None,
) -> None:
    connection.execute(
        """
        UPDATE misconception_records
        SET status = 'resolved', updated_at = ?
        WHERE user_id = ? AND topic_id = ? AND status IN ('suspected', 'confirmed')
        """,
        (updated_at or iso_now(), user_id, topic_id),
    )


def ensure_delayed_recall_schedule(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    topic_id: str,
    level: int,
    interval_days: int = 3,
) -> None:
    existing = connection.execute(
        """
        SELECT id FROM delayed_recall_schedules
        WHERE user_id = ? AND topic_id = ? AND status IN ('scheduled', 'due')
        LIMIT 1
        """,
        (user_id, topic_id),
    ).fetchone()
    if existing:
        return
    now = utc_now()
    connection.execute(
        """
        INSERT INTO delayed_recall_schedules(
            id, user_id, topic_id, scheduled_for, interval_days,
            status, triggered_by_level, created_at
        ) VALUES (?, ?, ?, ?, ?, 'scheduled', ?, ?)
        """,
        (
            str(uuid.uuid4()),
            user_id,
            topic_id,
            (now + timedelta(days=interval_days)).isoformat(),
            interval_days,
            level,
            now.isoformat(),
        ),
    )


def complete_due_delayed_recall(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    topic_id: str,
    recall_score: float,
    retained: bool,
) -> None:
    now = iso_now()
    schedule = connection.execute(
        """
        SELECT id FROM delayed_recall_schedules
        WHERE user_id = ? AND topic_id = ? AND status IN ('scheduled', 'due')
        ORDER BY created_at DESC LIMIT 1
        """,
        (user_id, topic_id),
    ).fetchone()
    new_status = "completed" if retained else "weakened"
    if schedule:
        connection.execute(
            """
            UPDATE delayed_recall_schedules
            SET status = ?, completed_at = ?, recall_score = ?
            WHERE id = ? AND user_id = ?
            """,
            (new_status, now, recall_score, schedule["id"], user_id),
        )
    else:
        connection.execute(
            """
            INSERT INTO delayed_recall_schedules(
                id, user_id, topic_id, scheduled_for, interval_days,
                status, triggered_by_level, completed_at, recall_score, created_at
            ) VALUES (?, ?, ?, ?, 0, ?, 3, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                user_id,
                topic_id,
                now,
                new_status,
                now,
                recall_score,
                now,
            ),
        )


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 3)


def _summarize_calibration(
    confidence_rows: list[sqlite3.Row],
) -> tuple[str, float | None, float | None]:
    if not confidence_rows:
        return "insufficient_data", None, None
    conf_avg = _mean([float(row["confidence_numeric"]) for row in confidence_rows])
    paired = [row for row in confidence_rows if row["is_correct"] is not None]
    if len(paired) < 2:
        # Preserve single observation label without pretending statistical calibration
        single_label = paired[0]["calibration_label"] if paired else "insufficient_data"
        return (
            "insufficient_data" if not paired else f"single_{single_label}",
            conf_avg,
            None,
        )
    avg_conf = sum(float(row["confidence_numeric"]) for row in paired) / len(paired)
    avg_acc = sum(int(row["is_correct"]) for row in paired) / len(paired)
    gap = round(avg_conf - avg_acc, 3)
    labels = [row["calibration_label"] for row in paired]
    if labels.count("underconfident") >= max(2, len(paired) // 2 + 1) or gap <= -0.25:
        return "underconfident", conf_avg, gap
    if labels.count("overconfident") >= max(2, len(paired) // 2 + 1) or gap >= 0.25:
        return "overconfident", conf_avg, gap
    if abs(gap) < 0.25 and labels.count("calibrated") >= len(paired) / 2:
        return "well_calibrated", conf_avg, gap
    return "mixed", conf_avg, gap


def _compute_consistency(
    observation_rows: list[dict[str, Any]],
) -> tuple[float | None, list[str]]:
    if not observation_rows:
        return None, []
    formats = sorted({row["question_format"] for row in observation_rows if row["question_format"]})
    if len(observation_rows) < 2:
        return None, formats
    scores = [float(row["score"]) for row in observation_rows]
    mean_score = sum(scores) / len(scores)
    spread = max(scores) - min(scores)
    format_bonus = 0.1 if len(formats) >= 2 else 0.0
    consistency = max(0.0, min(1.0, mean_score * (1.0 - 0.35 * spread) + format_bonus))
    if len(formats) < 2 and len(observation_rows) < 3:
        consistency = min(consistency, 0.72)
    return round(consistency, 3), formats


def _retention_summary(
    connection: sqlite3.Connection,
    user_id: str,
    topic_id: str,
    delayed_evidence: list[sqlite3.Row],
) -> tuple[str, float | None]:
    now_iso = iso_now()
    connection.execute(
        """
        UPDATE delayed_recall_schedules
        SET status = 'due'
        WHERE user_id = ? AND topic_id = ? AND status = 'scheduled' AND scheduled_for <= ?
        """,
        (user_id, topic_id, now_iso),
    )
    schedules = connection.execute(
        """
        SELECT status, recall_score, scheduled_for
        FROM delayed_recall_schedules
        WHERE user_id = ? AND topic_id = ?
        ORDER BY created_at DESC
        """,
        (user_id, topic_id),
    ).fetchall()
    if delayed_evidence:
        latest = delayed_evidence[-1]
        score = float(latest["value_numeric"]) if latest["value_numeric"] is not None else 0.0
        if latest["value_label"] == "retained" or score >= 0.75:
            return "retained", round(score, 3)
        return "weakened", round(score, 3)
    if schedules:
        latest_schedule = schedules[0]
        if latest_schedule["status"] == "due":
            return "due", None
        if latest_schedule["status"] == "scheduled":
            return "scheduled", None
        if latest_schedule["status"] == "weakened":
            return "weakened", latest_schedule["recall_score"]
        if latest_schedule["status"] == "completed":
            return "retained", latest_schedule["recall_score"]
    return "not_tested", None


def recompute_topic_profile(
    connection: sqlite3.Connection,
    user_id: str,
    topic_id: str,
    trigger_event: str = "recompute",
    record_history: bool = True,
) -> dict[str, Any]:
    attempts = connection.execute(
        """
        SELECT a.id, a.score, a.is_correct, a.reasoning_text, a.confidence_level,
               a.is_delayed_recall, a.created_at, q.question_type
        FROM attempts a
        JOIN assessments q ON q.id = a.assessment_id
        WHERE a.user_id = ? AND q.topic_id = ? AND q.user_id = ?
        ORDER BY a.created_at ASC
        """,
        (user_id, topic_id, user_id),
    ).fetchall()
    diagnostic_steps = connection.execute(
        """
        SELECT id, step_purpose, question_type, score, is_correct,
               reasoning_quality, explanation_quality, transfer_quality,
               confidence_level, evaluated_at, created_at
        FROM diagnostic_steps
        WHERE user_id = ? AND topic_id = ? AND evaluation_status = 'evaluated'
        ORDER BY COALESCE(evaluated_at, created_at) ASC
        """,
        (user_id, topic_id),
    ).fetchall()
    evidence_rows = connection.execute(
        """
        SELECT dimension, value_numeric, value_label, evidence_kind, source,
               question_format, rationale, is_delayed_recall, created_at
        FROM evidence_records
        WHERE user_id = ? AND topic_id = ?
        ORDER BY created_at ASC
        """,
        (user_id, topic_id),
    ).fetchall()
    confidence_rows = connection.execute(
        """
        SELECT confidence_level, confidence_numeric, is_correct, calibration_label, created_at
        FROM confidence_responses
        WHERE user_id = ? AND topic_id = ?
        ORDER BY created_at ASC
        """,
        (user_id, topic_id),
    ).fetchall()
    misconception_rows = connection.execute(
        """
        SELECT id, description, evidence_basis, better_model, status, updated_at
        FROM misconception_records
        WHERE user_id = ? AND topic_id = ?
        ORDER BY updated_at DESC
        """,
        (user_id, topic_id),
    ).fetchall()

    observation_rows: list[dict[str, Any]] = []
    for row in attempts:
        observation_rows.append(
            {
                "kind": "attempt",
                "score": float(row["score"]),
                "is_correct": bool(row["is_correct"]),
                "question_format": row["question_type"],
                "confidence_level": row["confidence_level"],
                "timestamp": row["created_at"],
            }
        )
    for row in diagnostic_steps:
        observation_rows.append(
            {
                "kind": "diagnostic_step",
                "step_purpose": row["step_purpose"],
                "score": float(row["score"] or 0.0),
                "is_correct": bool(row["is_correct"]),
                "question_format": row["question_type"],
                "reasoning_quality": row["reasoning_quality"],
                "confidence_level": row["confidence_level"],
                "timestamp": row["evaluated_at"] or row["created_at"],
            }
        )
    observation_rows.sort(key=lambda item: item["timestamp"])

    by_dimension: dict[str, list[sqlite3.Row]] = {}
    for row in evidence_rows:
        by_dimension.setdefault(row["dimension"], []).append(row)

    reasoning_rows = by_dimension.get("reasoning", [])
    explanation_rows = by_dimension.get("conceptual_explanation", [])
    transfer_rows = by_dimension.get("transfer_application", [])
    delayed_rows = by_dimension.get("delayed_recall", [])

    reasoning_vals = [float(r["value_numeric"]) for r in reasoning_rows if r["value_numeric"] is not None]
    explanation_vals = [float(r["value_numeric"]) for r in explanation_rows if r["value_numeric"] is not None]
    transfer_vals = [float(r["value_numeric"]) for r in transfer_rows if r["value_numeric"] is not None]

    reasoning_score = _mean(reasoning_vals)
    explanation_score = _mean(explanation_vals)
    transfer_score = _mean(transfer_vals)
    latest_reasoning_label = reasoning_rows[-1]["value_label"] if reasoning_rows else None

    total_obs = len(observation_rows)
    correct_count = sum(1 for item in observation_rows if item["is_correct"])
    correctness_rate = round(correct_count / total_obs, 3) if total_obs else None
    calibration_status, confidence_avg, calibration_gap = _summarize_calibration(confidence_rows)
    consistency_score, formats_observed = _compute_consistency(observation_rows)
    retention_status, retention_score = _retention_summary(
        connection, user_id, topic_id, delayed_rows
    )

    active_misconceptions = [
        dict(row) for row in misconception_rows if row["status"] in {"suspected", "confirmed"}
    ]
    confirmed_misconceptions = [
        item for item in active_misconceptions if item["status"] == "confirmed"
    ]

    latest_obs = observation_rows[-1] if observation_rows else None
    latest_is_correct = latest_obs["is_correct"] if latest_obs else False
    latest_confidence = latest_obs.get("confidence_level") if latest_obs else None
    recent_two_obs = observation_rows[-2:]
    recent_two_correct = len(recent_two_obs) == 2 and all(item["is_correct"] for item in recent_two_obs)
    recent_two_reasoning = [
        float(r["value_numeric"])
        for r in reasoning_rows[-2:]
        if r["value_numeric"] is not None
    ]
    recent_reasoning_strong = len(recent_two_reasoning) == 2 and min(recent_two_reasoning) >= 0.8

    # Deterministic evidence-based understanding level rules (0-4 or None)
    level: int | None
    uncertainty_status: str
    next_action: str
    next_action_reason: str

    if total_obs == 0:
        level = None
        uncertainty_status = "insufficient_evidence"
        next_action = "gather_baseline"
        next_action_reason = "No evaluated attempts or diagnostic responses have been recorded yet."
    elif retention_status == "weakened":
        level = 2
        uncertainty_status = "provisional"
        next_action = "refresh_and_retest"
        next_action_reason = (
            "Earlier understanding was not retained during the delayed recall check; "
            "review a short refresher and try a new retrieval question."
        )
    elif (
        total_obs >= 2
        and ((correctness_rate or 0.0) >= 0.75 or recent_two_correct)
        and ((reasoning_score is not None and reasoning_score >= 0.75) or recent_reasoning_strong)
        and (explanation_score is not None and explanation_score >= 0.7)
        and (transfer_score is not None and transfer_score >= 0.7)
        and (consistency_score is not None and consistency_score >= 0.75)
        and not active_misconceptions
        and retention_status == "retained"
    ):
        level = 4
        uncertainty_status = "established"
        next_action = "advance_or_transfer"
        next_action_reason = (
            "Consistent correctness, sound reasoning, transfer/application, and delayed recall "
            "are all demonstrated across multiple question formats."
        )
    elif (
        total_obs >= 2
        and ((correctness_rate or 0.0) >= 0.75 or recent_two_correct)
        and ((reasoning_score is not None and reasoning_score >= 0.75) or recent_reasoning_strong)
        and ((explanation_score or 0.0) >= 0.65 or (transfer_score or 0.0) >= 0.65)
        and latest_reasoning_label not in {"missing", "incorrect"}
        and not active_misconceptions
    ):
        level = 3
        uncertainty_status = (
            "established" if total_obs >= 3 and (transfer_score or 0.0) >= 0.65 else "provisional"
        )
        next_action = "advance_and_schedule_retention"
        next_action_reason = (
            "Multiple independent observations show correctness and sound reasoning; "
            "try advanced application or a new topic, and revisit later for delayed recall."
        )
        ensure_delayed_recall_schedule(connection, user_id=user_id, topic_id=topic_id, level=3)
        if retention_status == "not_tested":
            retention_status = "scheduled"
    elif (
        total_obs == 1
        and correct_count == 0
        and float(latest_obs["score"]) < 0.45
        and (reasoning_score is None or reasoning_score < 0.5)
        and (explanation_score is None or explanation_score < 0.5)
    ):
        # Guardrail: Never classify a learner as lacking understanding from a single incorrect answer
        level = None
        uncertainty_status = "insufficient_evidence"
        next_action = "address_misconception" if active_misconceptions else "gather_more_evidence"
        next_action_reason = (
            "One incorrect answer is not enough evidence to classify understanding. "
            "Complete a diagnostic follow-up to separate a slip from a conceptual gap."
        )
    elif (
        correct_count >= 1
        and (
            (
                latest_is_correct
                and latest_reasoning_label in {"missing", "incorrect"}
                and not (latest_confidence == "low" and latest_reasoning_label == "strong")
            )
            or (
                latest_is_correct
                and latest_reasoning_label == "weak"
                and (reasoning_score is None or reasoning_score < 0.45)
            )
            or (
                total_obs >= 2
                and correct_count < total_obs
                and (reasoning_score is None or reasoning_score < 0.45)
            )
        )
    ):
        level = 1
        uncertainty_status = "uncertain"
        if latest_reasoning_label == "incorrect" or active_misconceptions:
            next_action = "address_misconception"
            next_action_reason = (
                "The answer was marked correct, but the reasoning revealed a potential misconception "
                "or flawed step. Contrast the model and verify with a diagnostic question."
            )
        else:
            next_action = "explain_and_retest"
            next_action_reason = (
                "Correctness was observed without sufficient reasoning evidence (or alongside low "
                "certainty without rationale). Ask the student to explain and verify with another question."
            )
    elif (
        total_obs >= 2
        and correct_count == 0
        and (reasoning_score is None or reasoning_score < 0.5)
        and (explanation_score is None or explanation_score < 0.5)
    ):
        level = 0
        uncertainty_status = "provisional" if total_obs == 2 else "established"
        next_action = "address_misconception" if confirmed_misconceptions or active_misconceptions else "explain_and_retest"
        next_action_reason = (
            "Multiple observations have not yet demonstrated the target concept or valid reasoning. "
            "Focus on foundational examples and targeted explanation."
        )
    else:
        level = 2
        uncertainty_status = "provisional"
        if active_misconceptions:
            next_action = "address_misconception"
            next_action_reason = (
                "Some understanding is present alongside a suspected misconception. "
                "Clarify the flawed model and test with a discriminating question."
            )
        elif total_obs == 1 and correct_count == 1 and (reasoning_score or 0.0) >= 0.7:
            next_action = "target_missing_part"
            if latest_confidence == "low":
                next_action_reason = (
                    "Your reasoning was strong even though you felt low confidence. "
                    "One question never establishes full understanding — confirm with a transfer or format check."
                )
            else:
                next_action_reason = (
                    "Strong reasoning was shown on one question, but a single correct answer never "
                    "establishes mastery. Verify consistency or transfer across another check."
                )
        elif correct_count == 0 and (reasoning_score or 0.0) >= 0.7:
            next_action = "target_missing_part"
            next_action_reason = (
                "Although the final answer was incorrect, the underlying reasoning was sound. "
                "Clarify the specific slip and confirm with a targeted follow-up."
            )
        else:
            next_action = "target_missing_part"
            next_action_reason = (
                "Partial understanding is observed, with missing explanation, application, or consistency. "
                "Explore examples and complete a targeted exercise."
            )

    understanding_label = UNDERSTANDING_LABELS[level]
    observed_notes = [
        f"{correct_count}/{total_obs} evaluated responses correct across formats: {', '.join(formats_observed) or 'none'}",
        f"Reasoning observations: {len(reasoning_rows)}"
        + (f" (latest: {latest_reasoning_label})" if latest_reasoning_label else ""),
        f"Confidence entries: {len(confidence_rows)} (calibration: {calibration_status})",
        f"Transfer/application checks: {len(transfer_rows)}",
        f"Delayed recall status: {retention_status}",
    ]
    inferred_notes = [
        f"Derived state: {understanding_label} ({uncertainty_status})",
        f"Active misconceptions: {len(active_misconceptions)}; resolved: {sum(1 for r in misconception_rows if r['status'] == 'resolved')}",
    ]
    evidence_summary = {
        "observed": observed_notes,
        "inferred": inferred_notes,
        "observation_count": total_obs,
        "attempt_count": len(attempts),
        "diagnostic_step_count": len(diagnostic_steps),
        "formats_observed": formats_observed,
    }
    now = iso_now()

    connection.execute(
        """
        INSERT INTO understanding_profiles(
            user_id, topic_id, understanding_level, understanding_label,
            uncertainty_status, correctness_rate, correct_count, attempt_count,
            confidence_avg, calibration_status, calibration_gap,
            reasoning_score, conceptual_explanation_score,
            transfer_application_score, consistency_score,
            formats_observed_json, retention_status, retention_score,
            next_action, next_action_reason, evidence_summary_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, topic_id) DO UPDATE SET
            understanding_level = excluded.understanding_level,
            understanding_label = excluded.understanding_label,
            uncertainty_status = excluded.uncertainty_status,
            correctness_rate = excluded.correctness_rate,
            correct_count = excluded.correct_count,
            attempt_count = excluded.attempt_count,
            confidence_avg = excluded.confidence_avg,
            calibration_status = excluded.calibration_status,
            calibration_gap = excluded.calibration_gap,
            reasoning_score = excluded.reasoning_score,
            conceptual_explanation_score = excluded.conceptual_explanation_score,
            transfer_application_score = excluded.transfer_application_score,
            consistency_score = excluded.consistency_score,
            formats_observed_json = excluded.formats_observed_json,
            retention_status = excluded.retention_status,
            retention_score = excluded.retention_score,
            next_action = excluded.next_action,
            next_action_reason = excluded.next_action_reason,
            evidence_summary_json = excluded.evidence_summary_json,
            updated_at = excluded.updated_at
        """,
        (
            user_id,
            topic_id,
            level,
            understanding_label,
            uncertainty_status,
            correctness_rate,
            correct_count,
            len(attempts),
            confidence_avg,
            calibration_status,
            calibration_gap,
            reasoning_score,
            explanation_score,
            transfer_score,
            consistency_score,
            json.dumps(formats_observed),
            retention_status,
            retention_score,
            next_action,
            next_action_reason,
            json.dumps(evidence_summary, ensure_ascii=False),
            now,
        ),
    )

    if record_history and total_obs > 0:
        connection.execute(
            """
            INSERT INTO understanding_history(
                id, user_id, topic_id, understanding_level, understanding_label,
                uncertainty_status, trigger_event, evidence_snapshot_json,
                next_action, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                user_id,
                topic_id,
                level,
                understanding_label,
                uncertainty_status,
                trigger_event[:60],
                json.dumps(evidence_summary, ensure_ascii=False),
                next_action,
                now,
            ),
        )

    return format_profile_response(
        topic_id=topic_id,
        level=level,
        understanding_label=understanding_label,
        uncertainty_status=uncertainty_status,
        correctness_rate=correctness_rate,
        correct_count=correct_count,
        total_obs=total_obs,
        attempt_count=len(attempts),
        diagnostic_step_count=len(diagnostic_steps),
        confidence_avg=confidence_avg,
        calibration_status=calibration_status,
        calibration_gap=calibration_gap,
        reasoning_score=reasoning_score,
        latest_reasoning_quality=latest_reasoning_label,
        explanation_score=explanation_score,
        transfer_score=transfer_score,
        consistency_score=consistency_score,
        formats_observed=formats_observed,
        retention_status=retention_status,
        retention_score=retention_score,
        next_action=next_action,
        next_action_reason=next_action_reason,
        evidence_summary=evidence_summary,
        misconceptions=[dict(r) for r in misconception_rows],
        updated_at=now,
    )


def format_profile_response(
    *,
    topic_id: str,
    level: int | None,
    understanding_label: str,
    uncertainty_status: str,
    correctness_rate: float | None,
    correct_count: int,
    total_obs: int,
    attempt_count: int,
    diagnostic_step_count: int,
    confidence_avg: float | None,
    calibration_status: str,
    calibration_gap: float | None,
    reasoning_score: float | None,
    latest_reasoning_quality: str | None,
    explanation_score: float | None,
    transfer_score: float | None,
    consistency_score: float | None,
    formats_observed: list[str],
    retention_status: str,
    retention_score: float | None,
    next_action: str,
    next_action_reason: str,
    evidence_summary: dict[str, Any],
    misconceptions: list[dict[str, Any]],
    updated_at: str | None = None,
) -> dict[str, Any]:
    return {
        "topic_id": topic_id,
        "understanding_level": level,
        "understanding_label": understanding_label,
        "uncertainty_status": uncertainty_status,
        "next_action": next_action,
        "next_action_label": NEXT_ACTION_DESCRIPTIONS.get(next_action, next_action_reason),
        "next_action_reason": next_action_reason,
        "evidence_dimensions": {
            "correctness": {
                "rate": correctness_rate,
                "correct_count": correct_count,
                "observation_count": total_obs,
                "attempt_count": attempt_count,
                "diagnostic_step_count": diagnostic_step_count,
            },
            "confidence": {
                "average": confidence_avg,
            },
            "confidence_calibration": {
                "status": calibration_status,
                "gap": calibration_gap,
            },
            "reasoning": {
                "score": reasoning_score,
                "latest_quality": latest_reasoning_quality,
            },
            "conceptual_explanation": {
                "score": explanation_score,
            },
            "transfer_application": {
                "score": transfer_score,
            },
            "consistency": {
                "score": consistency_score,
                "formats_observed": formats_observed,
            },
            "delayed_recall": {
                "status": retention_status,
                "score": retention_score,
            },
        },
        "evidence_summary": evidence_summary,
        "misconceptions": misconceptions,
        "updated_at": updated_at,
    }


def get_topic_profile(
    connection: sqlite3.Connection,
    user_id: str,
    topic_id: str,
) -> dict[str, Any]:
    return recompute_topic_profile(
        connection,
        user_id,
        topic_id,
        trigger_event="profile_read",
        record_history=False,
    )


def choose_followup_purpose(
    *,
    is_correct: bool,
    reasoning_quality: str,
    confidence_level: str | None,
    has_misconceptions: bool,
    profile: dict[str, Any],
    question_type: str,
) -> str | None:
    level = profile["understanding_level"]
    dims = profile["evidence_dimensions"]
    transfer_score = dims["transfer_application"]["score"]
    explanation_score = dims["conceptual_explanation"]["score"]

    if has_misconceptions or reasoning_quality == "incorrect":
        return "misconception_check"
    if reasoning_quality in {"missing", "weak"}:
        return "reasoning_probe"
    if is_correct and confidence_level == "low" and reasoning_quality != "strong":
        return "reasoning_probe"
    if not is_correct:
        return "conceptual_explanation" if explanation_score is None else "reasoning_probe"
    if level in {1, 2} and (transfer_score is None or question_type == "mcq"):
        return "transfer_application"
    if level == 2 and (explanation_score is None or explanation_score < 0.7):
        return "conceptual_explanation"
    return None
