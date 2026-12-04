# LearnMate — Complete Product Specification, Architecture, and Gap Analysis

**Document status:** Product clarification, architecture specification, and feature comparison only  
**Date:** 4 December 2026  
**Scope guardrail:** This document defines the complete intended LearnMate product and compares it against the current workspace implementation. It preserves all existing documentation (including [LEARNMATE_PRODUCT_STORY_AND_USER_WORKFLOW.md](./LEARNMATE_PRODUCT_STORY_AND_USER_WORKFLOW.md)) and authorizes **no** code or schema changes without explicit approval.

---

## 1. Product Vision & Core Purpose

LearnMate is an AI-powered adaptive learning platform built around one defining capability: **investigating whether students genuinely understand what they learn**, rather than equating marks or a correct multiple-choice selection with mastery.

It serves two complementary purposes under one student account:

1. **Institutional / College Learning (Workspace A — Classroom Learning):** Help students understand what their teachers cover in college or school using teacher-curated resources, classroom AI tutoring, optional daily/chapter quizzes, and assignments.
2. **Independent Skill & Subject Learning (Workspace B — Personal Learning):** Help students independently learn any subject, technology, or skill beyond their academic syllabus—from zero to mastery—using a personal AI tutor, personalized roadmaps, private study materials, and adaptive practice.

### Non-Negotiable Product Principles

- **Independence from teacher participation:** A student must never need a teacher, classroom, or institutional material to register, learn, practise, or track understanding.
- **Strict workspace separation:** Classroom Learning and Personal Learning must remain logically, visually, and permission-separated across resources, conversations, assessments, and analytics. Teachers must never access a student's private personal conversations, uploads, or personal progress.
- **Understanding over marks:** A correct answer (especially MCQ) and genuine conceptual understanding are distinct. Missing evidence must remain explicitly `"Not yet assessed"` rather than fabricated scores or premature mastery claims.
- **Inclusive, non-diagnostic accessibility:** Communication and accessibility preferences must work seamlessly across both workspaces without ever forcing voice/video or treating accessibility choices as medical diagnoses.

---

## 2. Complete End-to-End User Journeys

### 2.1 First-Time User Experience & Onboarding

1. **Landing page:** Visitor discovers LearnMate's dual value (college subjects + independent personal learning), the Understanding Intelligence Engine, optional teacher tools, and honest AI/capability disclosures.
2. **Register or Login:** User creates an account or signs in.
3. **Role selection:** User chooses **Student** (default, independent) or **Teacher** (optional classroom facilitator).
4. **Guided, friendly onboarding (skippable):**
   - Preferred language(s) for input and explanations (independent per user).
   - Communication & accessibility preferences (Standard, Hearing support, Speech support, Hearing & Speech support, or custom combination—never compulsory, never assuming disability).
   - Optional learning goals / interests (for students) or teaching context (for teachers), with a clear **"Skip for now"** option and ability to update anytime in Settings.
5. **Workspace entry:**
   - **Student** enters a clear dual-workspace home showing **Workspace A: Classroom Learning** (empty/join-via-link prompt if not enrolled) and **Workspace B: Personal Learning** (immediately ready).
   - **Teacher** enters a dedicated **Teacher Dashboard** for classroom creation, materials, quizzes, and authorized classroom analytics.

---

### 2.2 Workspace A: Student Classroom Workflow

1. **Receive joining link or code:** Teacher shares a Google Classroom-style joining link/code.
2. **Voluntary review & join:** Student opens the link while signed in, sees the classroom name, subject, teacher, and exact data-sharing scope (what classroom submissions the teacher will see vs. what stays private in Personal Learning), and confirms joining.
3. **Classroom space navigation:** Inside the joined classroom, the student sees:
   - Classroom subjects, units, and topics
   - Teacher-uploaded notes and learning resources (PDF, PPT, notes, text documents)
   - **Classroom AI Tutor** (grounded primarily in teacher materials, supplemented by clearly labeled general educational knowledge, adapted to the *student's* chosen language and learning style)
   - Optional **Daily Quizzes**, weekly/chapter-wise/custom assessments, and assignments
   - Assessment results, diagnostic follow-up feedback, and classroom understanding progress
4. **Personal continuity:** Joining or leaving a classroom never alters or exposes the student's **Personal Learning Workspace**.

---

### 2.3 Workspace B: Student Personal Learning Workflow

Designed to feel like a personal ChatGPT-style tutor enhanced with educational intelligence:

1. **Learn from zero (no notes required):**
   - Example: Student opens Personal Learning and asks *"I want to learn JavaScript from zero."*
   - The AI:
     1. Probes/assesses the student's current level.
     2. Generates a structured, personalized learning roadmap.
     3. Explains fundamentals in the student's preferred language and style (simple, step-by-step, examples, visual diagrams).
     4. Generates practice exercises (conceptual, coding, problem-solving).
     5. Evaluates answers and runs interactive diagnostic follow-ups.
     6. Identifies weak areas and misconceptions.
     7. Recommends the next roadmap topic and tracks long-term retention.
2. **Personal resource learning:**
   - Student uploads private PDFs, PPTs, notes, books, or text documents.
   - Materials are extracted, chunked, and indexed privately for that student.
   - Student can ask questions grounded in those materials, combine them with general AI knowledge (with clear source distinction), and generate adaptive practice.

---

### 2.4 Teacher Workspace & Classroom Workflow

1. **Independent registration & Teacher Dashboard:** Separate workspace tailored to teaching rather than reusing student screens.
2. **Create classroom:** Enter classroom name, subject, course, and description.
3. **Joining link & code lifecycle:** Generate unique joining link and code; support expiry, rotation, revocation, and server-side membership validation.
4. **Upload & organize resources:** Upload PDFs, notes, PPTs, and text documents; organize by **Subject → Unit → Topic**.
5. **AI-generated quizzes & assignments:**
   - Select classroom, subject, topic, difficulty, number of questions, and question types (`mcq`, `short_answer`, `long_answer`, `descriptive`, `coding`, `problem_solving`).
   - Support **daily quizzes** (optional, encouraged after a class), **weekly**, **chapter-wise**, and **custom** assessments.
   - Teacher can **preview, edit, approve, and publish** generated activities before students see them.
6. **Monitor submissions & authorized analytics:**
   - View enrolled students, quiz participation, non-submitters, marks, topic accuracy, common mistakes, common misconceptions, long-answer/coding evaluations, understanding evidence vs. marks (e.g., distinguishing two students who both scored 9/10—one with strong conceptual evidence vs. one with insufficient reasoning evidence), students needing extra support, and topics needing classroom re-explanation.
   - Strictly restricted to authorized classroom records; zero access to students' personal spaces.

---

## 3. Target Product Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                           LEARNMATE WEB FRONTEND                             │
│  Public Landing │ Guided Onboarding │ Accessibility Bar (Global, Optional)   │
├─────────────────────────────────┬────────────────────────────────────────────┤
│   Student Dual-Workspace UI     │         Teacher Workspace UI               │
│  • Workspace A: Classroom       │  • Classrooms & Joining Links/Codes        │
│  • Workspace B: Personal        │  • Subject/Unit/Topic Resource Organizer   │
│  • UIE Interactive Practice     │  • Quiz Generator (Preview/Edit/Publish)   │
│  • Understanding Insights       │  • Classroom Understanding Analytics       │
└────────────────┬────────────────┴──────────────────────┬─────────────────────┘
                 │ Same-origin Session Cookie + RBAC API │
┌────────────────▼───────────────────────────────────────▼─────────────────────┐
│                        FASTAPI APPLICATION LAYER                             │
│  Auth & RBAC │ Workspace Isolation │ Classroom Service │ Personal Service    │
│  Document Ingestion (PDF/DOCX/PPT/TXT/OCR) → Chunking → Semantic Retrieval   │
│  Understanding Intelligence Engine (UIE) → Adaptive Decision & Retention     │
│  AI Orchestrator (Structured JSON, Grounding, Source Attribution, Retry)     │
└────────────────┬───────────────────────────────────────┬─────────────────────┘
                 │                                       │
┌────────────────▼────────────────┐     ┌────────────────▼─────────────────────┐
│   PERSISTENT DATA & STORAGE     │     │       EXTERNAL AI & OPTIONAL APIs    │
│  • Personal tables (user-owned) │     │  • OpenAI Responses API (server-side)│
│  • Classroom tables (class-     │     │  • Embeddings / Vector retrieval     │
│    membership scoped)           │     │  • Optional OCR / Code sandbox       │
│  • UIE evidence & recall tables │     │  • Browser Web Speech (optional)     │
│  • Private durable file storage │     │  • Email service (verification/reset)│
└─────────────────────────────────┘     └──────────────────────────────────────┘
```

### Key Architectural Pillars

1. **AI Knowledge & Retrieval Pipeline (Classroom & Personal Isolation):**
   - Extract text from PDF (including OCR for scanned PDFs), PPT/PPTX, DOCX, TXT, and Markdown.
   - Chunk documents with metadata (`workspace_type`, `classroom_id`, `user_id`, `subject`, `unit`, `topic`, `page/slide`).
   - Run semantic retrieval scoped strictly to the authorized workspace (`classroom_id` for Classroom Tutor; `user_id` for Personal Tutor).
   - Provide **source citations** (document title + section/slide/page) when grounded in uploaded notes, and explicitly disclose when an answer uses general educational knowledge. Never invent citations.

2. **Understanding Intelligence Engine (UIE):**
   - **8 Independent Evidence Dimensions:** Answer correctness, self-reported confidence, confidence calibration, reasoning quality, conceptual explanation, transfer & application, consistency across formats, and delayed recall / retention.
   - **5 Evidence-Based Levels + Explicit Unassessed State:**
     - `Not yet assessed` (no evidence, or single incorrect attempt without sufficient diagnostic data)
     - `Level 0 – Not demonstrated`
     - `Level 1 – Possible guessing or uncertain understanding`
     - `Level 2 – Partial understanding`
     - `Level 3 – Understanding demonstrated`
     - `Level 4 – Strong and retained understanding`
   - **Interactive Diagnostic Loop:**
     - Initial answer (MCQ, short/long/descriptive, coding, problem-solving) + confidence + reasoning -> AI evaluates correctness & evidence -> if evidence is insufficient, AI generates an answerable diagnostic follow-up ("Why did you choose this answer?") -> student submits -> AI evaluates reasoning -> if needed, generates a transfer/application or coding check -> updates topic understanding profile and schedules delayed recall.
   - **Specialized Evaluators:**
     - *Long-answer / Descriptive:* Evaluates conceptual correctness, key concepts covered, logical reasoning, explanation quality, application, and missing/incorrect ideas (never length or keyword count).
     - *Programming / Coding:* Evaluates code correctness, logical approach, problem-solving method, implementation understanding, ability to explain the code, and ability to modify/apply it.

3. **Adaptive Improvement Engine:**
   - *Understands:* Advanced practice, application/transfer problems, next roadmap topic, delayed recall scheduling.
   - *Possible guessing:* Prompt explanation, generate a different question, re-verify concept.
   - *Partial understanding:* Identify missing link, explain differently, give worked examples & targeted practice.
   - *Misconception:* Pinpoint flawed reasoning, contrast with an accurate conceptual model (and visual explanation where supported), and retest.
   - *Insufficient evidence:* State `"Not yet assessed"` honestly and gather additional evidence.

4. **Accessibility & Multilingual Engine:**
   - Supports **Standard**, **Hearing support**, **Speech support**, and **Hearing & Speech support** presets plus independent controls (language, speech rate, caption size, high contrast, simpler language, step-by-step teaching, visual learning).
   - Multilingual adaptation applies per student even inside shared classrooms (e.g., English teacher notes explained in Kannada for Student A and English for Student B).
   - Honest capability boundaries: never claim generic animations provide sign-language interpretation.

---

## 4. Detailed Feature Comparison Matrix (Intended Spec vs. Current Workspace)

> **Verification rule:** In accordance with project standards, code present on disk is never marked verified unless exercised against the real target service/device. Local unit/API tests cover deterministic logic and mocked AI responses; **live OpenAI provider calls remain unverified** because prior live requests returned `HTTP 429` (quota/rate limit).

### Status Legend

- **Already implemented:** Implemented in code and verified locally (DB/API/unit tests).
- **Implemented but unverified:** Implemented in code, but depends on live external AI or real browser hardware/voices that have not passed live verification.
- **Partially implemented:** Foundational slice exists, but missing required capabilities from this specification.
- **Missing:** No implementation exists in the current codebase.
- **Requires external API:** Needs an external provider/service (OpenAI, embeddings, OCR, email, browser speech vendor).
- **Requires architectural changes:** Needs new data models, workspace/RBAC separation, retrieval pipeline, sandboxed code execution, or production infrastructure.

| Capability Area | Current Workspace Observation (Inspected Files) | Status | External API / Architectural Notes | Missing for Complete Product |
|---|---|---|---|---|
| **1. Landing Page & Discovery** | Public landing page (`frontend/index.html`, `styles.css`, `app.js`) with AI configuration status banner (`/api/ai/status`) and honest teacher-tool notes. | **Partially implemented** | None for static landing; OpenAI status is informational. | Explain dual workspaces (Classroom vs Personal), UIE levels, and AI/privacy data-processing disclosures clearly upfront. |
| **2. Authentication & Session Security** | Registration/login for `student` and `teacher`, PBKDF2-HMAC-SHA256 hashes (`backend/security.py`), SHA-256 hashed opaque `HttpOnly` cookie, logout, origin check (`backend/main.py`). | **Already implemented** (local core) / **Partially implemented** (lifecycle) | **Requires external API** (email provider) for verification/reset. | Email verification, password reset/recovery, rate limiting, account export/deletion. |
| **3. First-Time Guided Onboarding** | Registration form exists; Accessibility & Communication Settings page exists (`#accessibility`). | **Partially implemented** | None. | Friendly post-signup onboarding flow (language, communication preset, optional goals/level, skip button) before entering dashboard. |
| **4. Dual Student Workspaces (A: Classroom vs B: Personal)** | Only a single account-owned personal workspace exists (`subjects`, `topics`, `materials`, `assessments`, `tutor_conversations`, `general_tutor_conversations`). | **Missing** (Classroom A) / **Partially implemented** (Personal B) | **Requires architectural changes** (separate classroom tables, membership RBAC, dual-workspace UI navigation). | Workspace A (Classroom Learning) completely separated from Workspace B (Personal Learning) in navigation, data model, permissions, and analytics. |
| **5. Teacher Registration & Separate Teacher Dashboard** | `teacher` role can register and sign in; `#teacher-notice` explicitly warns that class rosters/sharing are not connected and screens reuse personal views. | **Partially implemented** | **Requires architectural changes** (dedicated teacher UI & classroom APIs). | Dedicated Teacher Dashboard, classroom management, quiz builder, submission review, and teacher-only RBAC guards. |
| **6. Classroom Creation & Google Classroom-Style Joining Links** | No `classrooms`, `classroom_memberships`, or `joining_codes` tables or endpoints exist. | **Missing** | **Requires architectural changes** (classroom entities, cryptographic invite codes, expiry/revocation, consent screen). | Create classroom (name, subject, course, description), generate/rotate/expire/revoke links & codes, voluntary student review & join flow. |
| **7. Classroom Resource Upload & Hierarchy (Subject → Unit → Topic)** | Personal `subjects` and `topics` CRUD + private `materials` upload exist; no `unit` level or classroom-scoped materials. | **Missing** (Classroom) / **Already implemented** (Personal subjects/topics) | **Requires architectural changes** (classroom-scoped storage & unit hierarchy). | Teacher resource uploads scoped to classroom + Subject/Unit/Topic hierarchy; strict classroom isolation. |
| **8. File Ingestion (PDF, PPT, Notes, OCR) & RAG Retrieval** | `backend/materials.py` extracts selectable text from `.pdf` (`pypdf`), `.docx`, `.txt`, and `.md`; image and scanned-PDF text extraction uses Gemini after explicit consent. | **Partially implemented** | **Requires external API** (Gemini for multimodal extraction; embeddings if added) & **Requires architectural changes** (chunking, vector index, citations). | **PPT/PPTX** support, document chunking, semantic retrieval, relevant context selection, page-level source provenance, and inline **source citations**. |
| **9. AI Classroom Tutor** | `POST /api/ai/conversations/{id}/messages` supports topic-grounded notes and general educational knowledge (`backend/main.py`). | **Missing** (Classroom-scoped) / **Implemented but unverified** (Personal) | **Requires external API** (OpenAI) & **Requires architectural changes** (classroom RAG isolation). | Classroom AI Tutor grounded in teacher materials + general knowledge fallback, per-student language/style adaptation, diagram requests, and coding help. |
| **10. Personal AI Tutor & Learning Roadmaps ("Learn from Zero")** | Independent `general_tutor_conversations` persist without topic/notes; respects language, `simple_language`, and `step_by_step`/`interactive` styles (`backend/main.py`). | **Partially implemented** & **Implemented but unverified** (live AI) | **Requires external API** (OpenAI). | Interactive level probing, structured **personalized learning roadmaps** (e.g. "Learn JavaScript from zero"), roadmap progress tracking, and visual/diagram explanations. |
| **11. AI-Generated Daily / Weekly / Chapter / Custom Quizzes** | Personal AI question generation supports 5 types (`mcq`, `short_answer`, `long_answer`, `descriptive`, `problem_solving`) for a topic (`backend/main.py`). | **Missing** (Teacher/Classroom quizzes) / **Implemented but unverified** (Personal generation) | **Requires external API** (OpenAI) & **Requires architectural changes** (quiz publishing lifecycle). | Teacher quiz generation (daily/weekly/chapter/custom), **coding** question type, **preview/edit/approve/publish** workflow, assignments & deadlines. |
| **12. Understanding Intelligence Engine (UIE) — Core Engine & Levels 0–4** | `backend/uie.py`, `backend/database.py`, `backend/main.py`, `frontend/app.js` implement 8 evidence dimensions, Levels `0–4` + `Not yet assessed`, confidence capture & calibration, diagnostic follow-up sequences (`awaiting_followup` → `awaiting_application`), misconception tracking, delayed recall schedules, and AI failure preservation/retry. Verified with 22 mocked/unit tests (`tests/test_backend.py`, `tests/test_uie.py`). | **Already implemented** (local deterministic engine & UI) / **Implemented but unverified** (live OpenAI evaluation) | **Requires external API** (OpenAI) for live semantic evaluation & follow-up generation. | Live OpenAI verification of all UIE prompts/responses; visual/conceptual model illustrations on misconceptions; deeper multi-concept prerequisite graph. |
| **13. Long-Answer & Programming / Coding Evaluation** | Long-answer & descriptive questions are evaluated via structured AI JSON (`reasoning_quality`, `conceptual_explanation_quality`, `observed_evidence`, `inferred_conclusions`). No `coding` question type or code execution/rubric evaluator exists. | **Partially implemented** (Long-answer) / **Missing** (Programming/Coding) | **Requires external API** (OpenAI) & **Requires architectural changes** (code editor UI, coding rubric, optional sandboxed test runner). | Dedicated `coding` question type & evaluator (code correctness, logic, implementation understanding, explain/modify code challenges). |
| **14. Adaptive Student Improvement & Delayed Recall** | Deterministic adaptive actions (`backend/uie.py`, `backend/adaptive.py`), difficulty `1–5`, fingerprint deduplication, and `delayed_recall_schedules` with retention check endpoint exist locally. | **Already implemented** (local logic) / **Implemented but unverified** (live AI) | **Requires external API** (OpenAI). | Visual explanations for misconceptions, automatic spaced-repetition reminders/notifications, and roadmap-level topic progression. |
| **15. Teacher Analytics (Authorized Classroom Insights)** | No classroom enrollment, submission aggregation, or teacher analytics exist. | **Missing** | **Requires architectural changes** (classroom aggregation queries, privacy boundary enforcement, access audit). | Enrolled roster, participation/non-submitters, marks vs. understanding evidence comparison, common mistakes/misconceptions, students needing support, topics needing re-teaching. |
| **16. Accessibility, Multilingual & Voice Modes** | Saved per-user preferences (`communication_preferences`), 4 presets, independent input/output modes, 21 languages, speech rate, caption size, high contrast, simple wording, Web Speech dictation & playback (`frontend/app.js`). | **Partially implemented** & **Implemented but unverified** (real device voice/multilingual AI) | **Requires external API** (OpenAI for multilingual AI; browser vendor for `SpeechRecognition`). | Map presets cleanly to Standard / Hearing / Speech / Hearing & Speech support labels; **visual learning / diagram generation**; genuine sign-language support only if/when a verified solution exists; real-device audio/screen-reader QA. |
| **17. Privacy, Data Lifecycle & Production Readiness** | Account-scoped SQLite (`learnmate.sqlite3`), private local uploads (`backend/data/uploads/<user-id>/`), `store=false` on OpenAI calls, strict per-user SQL scoping. | **Partially implemented** | **Requires architectural changes** (PostgreSQL, private object storage, HTTPS, secrets manager, backups, monitoring). | Production DB & object storage, data export & self-service account deletion, retention policies, audit logging, and staging/production deployment. |

---

## 5. Missing Features Summary

Grouped by functional area, the following capabilities are **missing** or **not yet production-ready**:

1. **Dual-Workspace & Classroom Foundation**
   - Student Workspace A (Classroom Learning) vs. Workspace B (Personal Learning) separation in DB, API, and UI navigation
   - Teacher Dashboard & classroom creation (subject, course, description)
   - Google Classroom-style joining links & codes (generation, expiry, rotation, revocation, voluntary consent preview)
   - Classroom subjects, units, topics, and classroom-isolated teacher materials
2. **Teacher Quiz, Assignment & Analytics Suite**
   - AI quiz generator (daily, weekly, chapter-wise, custom) with preview/edit/approve/publish workflow
   - Classroom assignments, due dates, submissions, and grading/evidence review
   - Teacher analytics: participation, non-submitters, marks vs. UIE understanding evidence, common misconceptions, at-risk learners, topics needing re-explanation
3. **AI Knowledge Pipeline (RAG) & Multi-Format Ingestion**
   - PPT/PPTX text/slide extraction and OCR for scanned PDFs
   - Document chunking, semantic/vector retrieval, and grounded inline source citations
4. **Coding Assessment & Personal Learning Roadmaps**
   - `coding` question type, code editor input, and programming understanding evaluation (correctness, logic, explanation, modification)
   - Personal Learning "learn from zero" roadmap generator and skill-progression tracker
   - Visual/diagram explanations for concepts and misconceptions
5. **Onboarding, Live AI Verification & Production Readiness**
   - Friendly, skippable first-time onboarding flow
   - Live OpenAI API verification (currently blocked on `HTTP 429` quota/rate limits) + real-device voice/accessibility QA
   - Email verification/password recovery, user data export/deletion, PostgreSQL, durable private object storage, HTTPS, rate limiting, and deployment

---

## 6. Recommended Development Phases

> **Next-step rule:** Implementation of any phase below requires explicit user approval before code changes begin.

### Phase 1B — Live AI Verification & Prompt Calibration (Immediate Baseline)
- Resolve OpenAI project quota/rate limits (`HTTP 429`) and run end-to-end live tests for note analysis, question generation, UIE answer evaluation, interactive diagnostic follow-ups, delayed recall, and multilingual tutoring.
- Audit live AI JSON outputs for grounding, source distinction, and absence of fabricated evidence.

### Phase 2 — Guided Onboarding & Personal Learning Roadmaps (Workspace B Completion)
- Add a skippable first-time onboarding flow (language, communication/accessibility choices, optional learning goal).
- Add Personal Learning **"Learn from zero"** roadmap generation, skill-level probing, and milestone tracking in Workspace B.
- Add **coding** question type and programming-understanding evaluator + optional visual/diagram rendering (e.g., structured Mermaid/SVG diagrams).

### Phase 3 — Document Ingestion & Semantic Retrieval (RAG)
- Add PPT/PPTX parsing and improve page-level provenance for text and Gemini-extracted scanned documents.
- Implement document chunking, semantic retrieval, and explicit source citations (`document + page/slide`) with strict workspace isolation (`personal` vs `classroom_id`).

### Phase 4 — Teacher Workspace, Classrooms & Daily Quizzes (Workspace A)
- Build teacher-only classroom creation, subject/unit/topic organization, and revocable joining links/codes.
- Build voluntary student classroom joining with clear data-sharing consent and Workspace A / Workspace B navigation split.
- Add teacher AI quiz generation (daily/weekly/chapter/custom) with preview, edit, approve, and publish controls, plus classroom AI tutor.

### Phase 5 — Teacher Analytics, Accessibility QA & Production Deployment
- Implement authorized teacher classroom analytics (participation, non-submitters, marks vs. UIE evidence, common misconceptions, topics to revisit) with strict server-side enforcement blocking access to students' personal spaces.
- Complete real-device Web Speech, keyboard, and screen-reader accessibility testing.
- Migrate to PostgreSQL, private durable object storage, HTTPS, email verification/recovery, data export/deletion, backups, and hosted ASGI deployment.
