# Security

What protects the data and where that protection ends. What leaves the computer is in [DATA_PRIVACY.md](DATA_PRIVACY.md).

> **MedPlain has no login.** It is made for one person on their own computer and listens on `127.0.0.1` by default. Do not make it reachable from a network without adding authentication and HTTPS in front of it.

## Encryption at rest

Text is encrypted with AES-256-GCM and a new random nonce each time, before it reaches SQLite. The original file and page images are encrypted the same way.

| Key source | Setting | Result |
|---|---|---|
| Operating system credential store (Windows Credential Manager) | default | Encryption on. The key is created on first use |
| Environment | `MEDPLAIN_ENCRYPTION_KEY` (32 bytes, url-safe base64) | Encryption on. You protect the key |
| No credential store, or `MEDPLAIN_KEY_SOURCE=off` | | **Encryption off.** The interface says so in the side panel, in a banner on small screens, on the upload page and in privacy settings |

| Encrypted | Not encrypted |
|---|---|
| Original file, page images, page text | File kind and size, page count and dimensions, times, processing status |
| File name, file fingerprint, laboratory, dates of the report | Report type, for example `thyroid` |
| Test names, values, units, ranges, flags, corrections | **Which known test each line is** (`test_id`, for example `hba1c`), its position on the page, reading confidence, review reasons, names of corrected fields |
| Explanations, questions, answers | Language, level and generator of an explanation, fingerprint of what the user agreed to send to an AI provider |
| Saved items with titles, search history, cached answers | Kind and time of saved items, **titles and addresses of topics, medicine labels and articles opened**, if "Remember what I look up" is on (off by default) |
| | Preferences, log of AI calls (no text) |

Someone who can read the database file without the key therefore cannot see values or names, but can see which tests a report contained and, if lookups are remembered, which health topics were opened.

### Limits

- **Same user, same key.** Any program running under the same operating system account can ask the credential store for the key. Encryption helps against a copied folder, not against malware.
- **No recovery.** If the credential store entry is lost, existing data cannot be read. The entry is found through the file `store-id` in the data folder. Moving the whole data folder on the same Windows account is fine, but without that file the key cannot be found.
- **Turning encryption on later does not convert old items.** They stay readable and are accepted as they are.
- **Changes are only partly detected.** A damaged encrypted item is refused, but someone with write access could replace an item with unencrypted text or swap two encrypted ones.
- Fingerprints are unsalted. A guessed search word could be confirmed from the cache, and a complete, correct guess of a report's results from the consent fingerprint.
- Downloads and exports are normal, unencrypted files. Data in memory is not protected.

## Deletion

Deleting a report removes its files first and then all its database rows. If another program has a file open, MedPlain tries four times within about a second. If that fails, it reports the failure and the report stays in the list, so nothing is left behind unseen.

"Delete all my data" also removes report folders that have no database record, and compacts the database. It stops at the first file it cannot delete and says so. Reports before that one are gone, the rest and the saved items are still there, and it can be started again.

SQLite runs with `secure_delete`, which overwrites deleted rows with zeros.

If a report that is due for automatic deletion has a locked file, MedPlain writes a warning to its log, keeps the report in the list and tries again within an hour.

Not covered: files are removed but not overwritten (they are encrypted if encryption is on), and copies in backups, file history, the page file, SSD spare blocks or your downloads folder stay where they are. The encryption key and preferences are kept.

## Requests

| Measure | Purpose |
|---|---|
| `Host` must be in `MEDPLAIN_ALLOWED_HOSTS` | Stops other websites reaching the server through a changed DNS entry |
| `Origin`, if sent, must be the server itself or a configured development address | Blocks other websites |
| API requests that the browser marks as coming from another site (`Sec-Fetch-Site`) are refused, also when they only read | Stops other websites starting lookups or filling the history |
| Changing requests need `x-medplain: 1`, and no cross-origin permission is ever granted | Blocks cross-site forms |
| Content Security Policy with scripts from the same origin only, no framing, `nosniff`, no referrer | Limits damage from injected content |
| Interface files are looked up in a list of the files that exist. The requested address is never turned into a path | A crafted address cannot open other files, or make Windows connect to another computer |
| `Cache-Control: no-store` on API answers | Keeps results out of the browser cache |

The policy allows inline styles, which the chart and position markers need. The interactive API pages and `/openapi.json` are disabled. The interface shows user, report and AI text as plain text, never as HTML, and exports escape it.

## Uploaded files

Size limit while reading (15 MB), type from content, page, pixel and page-size limits, no password-protected files. Large pages are drawn at a lower resolution, so a page cannot demand an enormous picture. Parsing happens in a separate low-priority process with a time limit and a memory limit (`MEDPLAIN_WORKER_MEMORY_MB`, 2048 by default). Environment variables that look like credentials are removed from its environment.

On Windows the memory limit is a job object. If Windows refuses it, the file is read without the limit and a warning is logged. On other systems the limit is on address space and twice the number.

**This is not a sandbox.** The process has the rights of the user and access to the network and disk.

## Outgoing requests

| Client | Rules |
|---|---|
| MedlinePlus, openFDA | Fixed addresses from the configuration, no redirects, size limit, shared limit of 60 requests per minute |
| Article import | HTTPS and five allowed hosts. Every resolved address must be public, and MedPlain connects to the address it checked, so DNS cannot change in between. Each redirect is checked again, at most 4 requests, 2 MB |
| AI | Only after the checks in [DATA_PRIVACY.md](DATA_PRIVACY.md#ai). No redirects. A model on this computer is reached without the system proxy, online providers use the proxy if one is set. Every AI server outside this computer must use HTTPS. The Anthropic address comes only from `MEDPLAIN_ANTHROPIC_URL` |
| ONNX Runtime (reads pictures) | Its usage reporting to Microsoft, which the library has on by default, is turned off with `ORT_DISABLE_TELEMETRY=1` before it is loaded (`backend/app/__init__.py`) |

XML from MedlinePlus is parsed with `defusedxml`.

## Provider keys

Keys are sent once to the local server and kept in the credential store, or read from `.env`. The API reports only whether a key is set and where it came from. `.env` is excluded from version control and is a plain text file.

## Logs

One line per request with a random id, method, route pattern, status and time. No ids of reports from addresses, no search words, bodies or prompts. For errors, only the type and code position are written, because messages can contain report text. Report ids appear in processing messages. Logs go to the console, not to a file.

## Checks

Automated tests cover these rules. No human and no outside firm has reviewed the security, and there has been no penetration test.

### Review of 2026-12-25

A separate AI agent that had not seen the code before reviewed it. This is not a substitute for a review by a person.

| Finding | Severity | Status |
|---|---|---|
| A crafted page address could make Windows open a network path, and so contact another computer | **High** | Fixed |
| Consent for online AI was not tied to the exact text shown in the preview | Medium | Fixed |
| Traffic to a local AI model could leave the computer through a redirect or the system proxy | Medium | Fixed |
| A question to an online model was sent without being shown first | Medium | Fixed |
| Wording in the source text could switch off the safety filter, and the model's notes about uncertain parts were not checked | Medium | Fixed |
| A very small PDF could demand about 2 GB of memory | Low to medium | Fixed with a resolution limit and a memory limit, see [Uploaded files](#uploaded-files) |
| A report could disappear from the list while a locked file remained | Low to medium | Fixed |
| Another website could start lookups with plain GET requests | Low | Fixed |
| Personal details with other labels, including Nepali ones, were not removed | Low | Improved. Pattern matching stays incomplete |
| A shared error object could keep earlier AI requests in memory | Low | Fixed |

Each finding has a regression test in `backend/tests/test_security.py`.

**Not checked by the review:**

- Real AI providers
- Whether Windows really sends sign-in data over the network path in the first finding
- Windows Credential Manager
- Docker

### Known vulnerabilities in dependencies, 2026-12-25

- **Python packages** (`pip-audit` on `backend/constraints.txt`): one finding, CVE-2026-137940 in Pillow 13.0.0, medium. A crafted TIFF can crash a program that uses Pillow's `ImageMath`. MedPlain accepts only JPEG and PNG pictures and does not use `ImageMath`, so it is not affected. The fix is announced for Pillow 13.1.0, which was not on PyPI on that day. Update the pinned version when it is.
- **Page packages** (`npm audit`): none.
