# API reference

The backend serves an interactive OpenAPI specification at `http://localhost:8000/docs` while running.

All paths below start with `/api`. Authenticated requests use the HttpOnly `learnmate_session` cookie created by registration or login.

| Method | Path | Purpose | Authentication |
|---|---|---|---|
| GET | `/health` | Process health check | No |
| GET | `/ai/status` | Report provider/model configuration without revealing credentials | No |
| POST | `/auth/register` | Create a student or teacher account | No |
| POST | `/auth/login` | Verify credentials and create a session | No |
| GET | `/auth/me` | Return the signed-in user's profile | Yes |
| GET | `/auth/session` | Check whether a session cookie is valid without treating signed-out visitors as an error | No |
| POST | `/auth/logout` | Revoke the current session | No; idempotent |
| GET / PUT | `/preferences/communication` | Read or update the signed-in user's communication/accessibility preferences | Yes |
| GET / POST | `/subjects` | List or create the current user's subjects | Yes |
| DELETE | `/subjects/{subject_id}` | Delete an owned subject and its associated data | Yes |
| GET / POST | `/subjects/{subject_id}/topics` | List or add topics within an owned subject | Yes |
| GET / POST | `/materials` | List owned uploads or add an extracted study document | Yes |
| DELETE | `/materials/{material_id}` | Delete an owned upload and extracted content | Yes |
| GET | `/learning/overview` | Return persisted counts, including a true empty state | Yes |
| POST | `/learning/sessions` | Start a topic-specific learning session | Yes |
| POST | `/learning/sessions/{session_id}/finish` | Finish and persist a learning session duration | Yes |
| GET | `/learning/sessions` | List the current user's saved sessions and recorded time | Yes |
| GET | `/learning/attempts` | Read saved assessment history and evaluation details (`limit` 1–100) | Yes |
| GET | `/learning/recommendations` | Rank topics from measured answer history; unassessed topics remain unscored | Yes |
| POST | `/materials/{material_id}/analyze` | Extract concepts from an owned material and persist AI-generated topics | Yes; requires configured OpenAI API |
| POST | `/topics/{topic_id}/questions` | Generate non-repeated questions from owned subject materials and recent performance | Yes; requires configured OpenAI API |
| POST | `/assessments/{assessment_id}/answer` | Evaluate an answer, record correctness/reasoning/misconceptions and response time | Yes; requires configured OpenAI API |
| POST / GET | `/ai/conversations` | Create/list persisted tutor conversations; supports general chat, `material_id`, or authorized `classroom_resource_id` source selection | Yes |
| GET / POST | `/ai/conversations/{conversation_id}/messages` | Read history or send a multilingual tutor message; uses an authorized selected source when present and general educational knowledge otherwise | Yes; sending requires the configured AI provider |
| GET / POST | `/classrooms/{classroom_id}/resources` | Read or create classroom resources | Yes; POST is teacher-only |
| GET / POST | `/classrooms/{classroom_id}/assignments` | Read or create classroom assignments | Yes; POST is teacher-only |
| GET / POST | `/assignments/{assignment_id}/submissions` | Read submissions or submit student work | Yes; role-specific |
| PUT | `/assignment-submissions/{submission_id}/feedback` | Save teacher feedback and mark a submission reviewed | Yes; teacher-only |

Supported personal uploads: PDF, DOCX, TXT, Markdown, JPEG, PNG, and WEBP, up to the configured upload-size limit. Text files and text-selectable PDFs are extracted locally. Images and scanned PDFs require the `ai_processing_consent=true` multipart field before they can be sent to Gemini for text extraction; an extraction/provider failure prevents the file from being saved. Pasted notes in the Tutor page are saved as private text materials. Uploaded files and extracted text are private to the account that uploaded them.

The communication-preferences endpoints require a signed-in user and only access that user's row. `PUT` validates modality lists, supported language choices, speech rate, and caption size. The frontend uses browser speech APIs only after explicit user action; the backend does not receive raw audio.

Tutor conversations without a `topic_id` are stored in separate account-scoped general-learning tables and do not require a subject, classroom, or upload. Topic conversations continue to use that topic's uploaded notes when available.

AI routes use the server-selected Gemini or OpenAI provider. They return a configuration error when the selected provider key or SDK is unavailable. Gemini live tutor/practice smoke tests were verified in temporary data on 2026-12-05; browser verification remains separate and manual.
