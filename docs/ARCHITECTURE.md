# Architecture

MedPlain is one local web application: a Python server on `127.0.0.1` that serves a React interface and a JSON API, with a SQLite file and a folder of encrypted files beside it.

```
Browser ── same origin ──► FastAPI process
                            ├─ guard: host, origin and header checks, security headers, metadata-only log
                            ├─ /api/reports ──► document store ──► worker process (one per file)
                            │                                       PDF text, OCR, table reading
                            ├─ /api/topics, medicines, articles ──► allowlisted medical sources
                            ├─ /api/dictionary, text ──► packaged dictionary, readability, word tool
                            ├─ AI service (optional) ──► local model or online provider, after consent
                            └─ SQLite (encrypted columns) + data/files (encrypted files)
```

## Code map

| Path | Responsibility |
|---|---|
| `backend/app/main.py` | Application start, request guard, error shape, serving the built interface |
| `backend/app/api/` | `reports.py`, `info.py` (topics, dictionary, text, saved items), `system.py` (settings, status, keys, delete all) |
| `backend/app/core/` | Settings, tables, encryption, preferences, logging, redaction |
| `backend/app/services/documents/` | `store` (lifecycle), `runner` (starts the worker), `worker`, `ocr`, `parse`, `values`, `checks` |
| `backend/app/services/explain/` | Fixed-wording explanations (`report`, `qa`), checks on AI text (`numbers`, `grounding`, `safety`), basic word tool, export |
| `backend/app/services/medical/` | Dictionary, MedlinePlus, openFDA, article import, shared HTTP client |
| `backend/app/services/text/` | Sentence splitting, readability, medical-word detection |
| `backend/app/services/ai/` | Prompts, provider adapters, output shapes, consent and validation |
| `frontend/src/` | `pages/`, `components/`, `lib/` (API client with Zod schemas, wording, Nepali strings) |

## Life of a report

1. **Upload.** The body is read with a running size limit. The file type is taken from the content and must fit the extension. The original is encrypted and never changed.
2. **Reading.** A background thread starts a separate worker process, passes the file on standard input and gets JSON back. PDF pages with real text are read directly. Pictures and scanned pages go through OCR. At most two workers run at once, each with a time limit (180 seconds by default).
3. **Parsing.** Each line is read in two ways, by column position when a table header is found, and by word order. A disagreement marks the line for checking.
4. **Checks.** `checks.py` attaches reasons to a line, such as an unclear number, a possible missing decimal point, or a laboratory flag that contradicts the range. A scanned line that names a known test but has no readable value is kept as an empty line. Eight of the reasons (`MUST_CHECK`) need the user's attention before the report can be confirmed.
5. **Verification.** The user compares each line with the page image. Text as read (`raw_*` columns) is never updated. Edits change a working copy and are kept as corrections with old and new value.
6. **Confirmation.** Only then does `verified()` in `api/reports.py` release results. It is the only path from stored results to explanations, answers and AI requests. A later change to a result cancels the confirmation and deletes the explanation.
7. **Explanation.** Fixed sentences combine the confirmed value, the printed range and the dictionary meaning. AI text, if requested, is checked, added next to them and never replaces them. It is not offered in Nepali.

Status values: `processing`, `needs_review`, `confirmed`, `failed`. If MedPlain closes while reading, the report is marked failed at the next start.

## Data model

| Table | Holds |
|---|---|
| `documents`, `document_metadata`, `pages`, `sections` | The file record, laboratory and dates, page text, headings |
| `lab_results`, `reference_ranges`, `corrections` | Text as read, working copy, printed range, history of edits |
| `explanations`, `report_questions` | The current explanation of a report, questions with answers |
| `saved_items`, `topic_searches`, `medical_sources`, `api_cache` | Items the user kept, searches and opened sources (only if the user turned this on), cached answers |
| `ai_records` | Task, provider, model, prompt version and outcome of each AI call. No text |
| `app_settings` | Preferences |

Deleting a report removes all its rows through foreign-key cascades. Which columns are encrypted is listed in [SECURITY.md](SECURITY.md#encryption-at-rest). The schema is managed with Alembic, and migrations run at start.

The dictionary and the evaluation results are **files, not tables**.

## API conventions

- JSON under `/api`. Errors have the form `{"error": {"code", "message"}}`, with a message written for the user.
- Every request that changes something needs the header `x-medplain: 1`.
- Upload sends the raw file as the body, with the name URL-encoded in `x-file-name`. The answer is `202`, and the interface asks for the status until it changes.
- Content for an online AI model needs a `token` from a preview: `POST /api/reports/{id}/ai-preview` for a report or a question, `POST /api/text/preview` for a text. The server computes the token again before sending and answers `consent_needed` if it differs. See [DATA_PRIVACY.md](DATA_PRIVACY.md#ai).
- `/openapi.json` and the interactive API pages are switched off.
- Request bodies with unknown fields are refused. Validation errors name the fields and never repeat the values.

## Background work

At start and every hour, MedPlain deletes reports older than the chosen number of days (30 by default, 0 keeps them) and cached answers older than 14 days. At start it also removes leftover report folders that have no database record. How deletion handles locked files is in [SECURITY.md](SECURITY.md#deletion).
