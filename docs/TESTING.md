# Testing

Run the backend tests from the project root:

```powershell
python -m pytest
```

Tests use a temporary SQLite database and temporary upload directory. They cover account registration/login, session revocation, per-user ownership boundaries, material text extraction/storage and validation, persistent records, communication-preference validation/persistence/isolation, a persisted general tutor conversation created without a subject or upload, and application of saved step-by-step/interactive/simple-language preferences to tutor instructions. They also cover learning-session creation/finish/history, assessment-history empty states, adaptive calculations, and clear AI-not-configured errors. They do not call OpenAI.

Automated tests use temporary data and mocked AI responses; they do not call an external provider. Historical OpenAI checks returned HTTP 429, but the current local provider is Gemini and the successful live checks are recorded below. The Gemini key is never printed. The latest full backend suite passed 41 tests; the adapter's JSON-mode input requirement, provider errors, and Tutor resource extraction behavior are covered. Browser inspection confirmed the Tutor resource controls render in the live app, but no upload was submitted in an existing authenticated session. Microphone capture and TTS of a live AI-generated answer were not exercised in that earlier audit.

Browser voice verification must be done on the target device with explicit user permission. `SpeechRecognition` has limited browser availability and may use a server-based recognition provider; microphone denial should leave text input usable. Speech synthesis depends on installed browser/device voices and language coverage. No microphone or speaker data is stored by LearnMate.

## 2026-12-05 frontend and workflow verification

- Latest suite: `30 passed`.
- Added regressions for practice question creation when a topic has no readable material and for classroom resources, assignments, student submissions, and teacher feedback.
- JavaScript syntax: PASS for `frontend/app.js` and `frontend/landing.js`.
- Python compilation: PASS for backend modules.
- Backend health: PASS at `http://127.0.0.1:8000/api/health`.
- Gemini configuration status: PASS; configured provider/model returned without exposing a key.
- Real Gemini tutor smoke test in a temporary database: PASS at HTTP 201 with an assistant response.
- Real Gemini practice smoke test in temporary data: upload HTTP 201, question generation HTTP 201, answer evaluation HTTP 200, attempt saved confirmed.
- Browser verification: **NOT TESTED**. No browser automation tool is available. Manual browser checks remain required for landing, auth, onboarding, classroom, practice, tutor, logout, refresh, and responsive flows.

## 2026-12-05 AI Tutor two-mode verification

- Full suite: 33 passed.
- General tutor chat without uploaded or classroom material: PASS with mocked provider tests and real Gemini smoke verification.
- Personal-material tutor chat: PASS with owned-material context tests and real Gemini smoke verification.
- Classroom-resource tutor chat: PASS for authorized student membership; outsider resource conversation creation returned 404.
- Real Gemini general mode: HTTP 201, assistant response present.
- Real Gemini personal-material mode: HTTP 201, assistant response present.
- Browser verification: NOT TESTED.

## Tutor study-resource upload update

- Latest backend suite after the Tutor resource changes: 41 passed.
- Covered pasted-text-compatible `/api/materials` persistence, image and scanned-PDF extraction handoff, supported MIME types, Gemini request-part construction, and no-save behavior when extraction fails.
- Real Gemini smoke checks on synthetic content extracted the expected text from a PNG and an image-only PDF. A temporary authenticated `POST /api/materials` image upload returned HTTP 201 and the expected extracted text was confirmed in temporary SQLite data.
- Browser verification: Tutor resource controls and visual layout were inspected in the running app at desktop and 360px viewport widths. No horizontal overflow was present; the two desktop resource forms fit within the panel. No upload was submitted in the existing authenticated browser session, so the end-to-end UI submit flow remains unverified.
- JavaScript syntax, Python compilation, and API health (`/api/health` returned `{"status":"ok"}`) passed after the server restart.

## Text-to-Speech workflow

- Existing backend suite: 41 passed; JavaScript syntax check and Python compilation passed after the TTS changes.
- In the live browser, native `speechSynthesis` completed a short playback using the available English (India) voice. The browser reported playback completion; spoken quality was not independently assessed.
- Browser workflow checks verified tutor response text, practice question/options, classroom resources, student assignment/feedback text, and teacher submission text reach speech playback with the saved language and rate. Pause, resume, stop, and completion/error status controls were also checked. Classroom routes and playback were isolated in the browser; no persistent classroom records or preference settings were changed.
- No Gemini API call is required for TTS; the test used synthetic text. Microphone dictation and speech quality on other browsers/devices remain untested.

## Speech-to-Text workflow

- `node --check frontend\\app.js`: passed.
- `python -m pytest -q`: 41 passed. Python backend compilation passed and `/api/health` returned `{"status":"ok"}`.
- Browser automation used a mocked `SpeechRecognition` implementation (no audio capture): final transcripts appended to existing text, focused the visible Tutor input, and dispatched an input event; Tutor-to-resource field switching and stopping on screen change worked.
- Simulated microphone denial showed a clear permission recovery message. Removing both browser recognition constructors disabled Dictate while leaving text fields editable and showed the unsupported-browser fallback.
- Adding a new textarea at runtime added its Dictate control. Turning off Voice input stopped an active mocked session and restored the preference guidance.
- Browser tests did not submit tutor, practice, classroom, or resource forms and made no API/Gemini calls or persistent changes. Actual microphone permission, audio recognition, and recognition quality remain **NOT TESTED**; test manually in the target browser on HTTPS or localhost after enabling Voice input in Preferences.

## Landing page and authentication navigation — 2026-12-05

- Confirmed the backend/frontend app is served at `http://127.0.0.1:8000`. Port `4173` was initially not listening, so a Python static frontend server was started there; it returned HTTP 200 and same-origin-to-backend health/session requests passed.
- Reproduced the landing-to-registration issue from the bottom of the landing page: the registration screen was made visible while remaining above the retained scroll position. Added a scroll reset after route/screen transitions and cache-busted the frontend assets so the browser loads the current code.
- Browser verification: reloading a signed-out page from the bottom returned to the landing hero at scroll position 0; clicking **Get Started** from a bottom scroll placed the registration form at the viewport top, and it remained there after one second. Login/register mode switching also remained stable.
- On the previously failing `http://localhost:4173/` tab, the landing hero loaded, `/api/health` returned `{"status":"ok"}`, the session check completed as signed out, and Get Started/Login remained visible and stable.
- At the integrated browser's 648px CSS width, the robot is now fully visible in the first viewport; at 390px width the layout has no horizontal overflow and the robot appears before the headline.
- No login or registration form was submitted; no account or database data was changed.
