# Data privacy

MedPlain works on this computer. It has no account, no analytics and no crash reporting. Storage protection is described in [SECURITY.md](SECURITY.md#encryption-at-rest).

## What leaves the computer

| When | To | What | How to stop it |
|---|---|---|---|
| You search a health topic or open one | MedlinePlus (US National Library of Medicine) | Search words or topic title | Privacy settings, "Online medical sources" |
| You choose "Find more at MedlinePlus" | MedlinePlus Connect | Standard code of the test, not your result | same |
| You search a medicine | openFDA | Medicine name, and your openFDA key if you set one | same |
| You open an article by address | The website, one of five allowed | The address | same |
| You agree to use an online AI model | The provider you set up | The content shown to you first | Local-only mode, on by default |

Uploading, reading, checking, explaining, exporting and the basic question tool send nothing. The receiving services see your IP address, and their own privacy rules apply.

**Local-only mode concerns AI.** It does not block MedlinePlus and openFDA, which have their own switch. Both are on at first.

## AI

A request to an online model is sent only if all of these are true:

1. A provider, and a key where needed, is set up.
2. Local-only mode is off.
3. The user asks for AI text.
4. The user has seen the content and agreed.

For reports, questions and simplified text, agreement is a fingerprint of the provider, model, server address and exact content (`consent_token` in `backend/app/services/ai/service.py`). The server compares it before sending. If a result, the model or the address changes, MedPlain asks again.

| Use | What is sent | Consent |
|---|---|---|
| Explain a report | For each confirmed result: test name, value, unit, printed range, flag, comparison, dictionary meaning. **Not** the file, page text, patient name, dates or laboratory | Once per report, until a result, the provider, the model or the address changes |
| Ask about a report | The same, plus the question and dictionary texts | **Each question**, after a preview of that question |
| Simplify text | The text after removal of recognised personal details, plus dictionary meanings | Each text, after its preview |
| Explain a word | The word and its dictionary meaning | Tick box on the page, contains nothing personal |
| Test the connection | One fixed sample sentence | None needed, contains nothing personal |

A model on this computer (`localhost` or a loopback address) needs no consent, because nothing leaves.

The dialog lists the results in short form, and "Show the exact data" opens everything that is sent. For simplified text it shows the cleaned text. The dictionary meanings and MedPlain's fixed instructions to the model go with it.

One agreement can lead to more than one request. If an answer fails the checks, MedPlain asks the model once more with the same content. If a simplified text is still hard to read, the text and the model's version are sent again to shorten it.

AI text about reports is not offered in Nepali, see [MEDICAL_SAFETY.md](MEDICAL_SAFETY.md#closed-vocabulary). If the language is Nepali and the online model is chosen for a question, nothing is sent and MedPlain answers itself.

**Removal of personal details is not complete.** It finds labelled fields in English and Nepali (such as "Name:" or "नाम:"), record numbers and birth dates after common abbreviations, phone numbers, long numbers, emails and names with a title. A name in running text can be missed. Read the preview. A test name or question that you type yourself goes through the same filter.

### At the provider

The provider decides how long it keeps data. The default Anthropic model, Claude Opus 5.6, requires **30-day retention** at the provider. If it declines a request, Anthropic may answer with another of its models. For **Google Gemini**, the [terms](https://ai.google.dev/gemini-api/terms) (read on 2026-12-25) say that without active billing Google may use what you send to improve its products and human reviewers may read it. They ask you not to submit personal information that way, and do not allow using Gemini to provide medical advice. MedPlain cannot delete data at a provider. Check the terms of the provider you use.

## What is stored

| Data | Kept until |
|---|---|
| Reports with results, corrections, explanations and questions | 30 days by default. Choose 1 to 3,650 days, or 0 to keep them until you delete them |
| Saved items | You delete them. **Automatic deletion does not apply** |
| Cached answers from sources | 14 days |
| Topic searches, and the list of topics, labels and articles opened | Not recorded by default. With "Remember what I look up" on, until you clear them. Turning it off keeps what is already listed |
| Log of AI calls: task, provider, model, outcome, time | You use "Delete all my data" |
| Preferences, encryption key, provider keys | Not removed by "Delete all my data". Remove provider keys in AI settings |

Reports are checked for deletion at start and every hour, so they are deleted only while MedPlain runs. A report counts from the day it was added.

Patient name and other identity details are not extracted into fields. They remain in the original file, the page image and the page text, and may be in the file name, which appears on exports.

## Your controls

- Delete one report, one saved item, the lookup history, or everything
- Download a simplified report as PDF or web page, and the original file
- Turn off online sources, turn on local-only mode, choose the retention time

What deletion does and does not cover is in [SECURITY.md](SECURITY.md#deletion).

## If you host it for others

The present design is for one person. Several users, or use by a clinic, would need accounts, access records and a legal review of the health data rules that apply. None of this is included.
