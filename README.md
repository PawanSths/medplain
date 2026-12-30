# MedPlain

Lab reports are hard to read. MedPlain turns them into plain language you can actually follow, in English or Nepali.

You upload a report (PDF or photo), check that the values were read correctly, and get a simple explanation of each result. Everything about your report stays on your own computer unless you choose to use an online AI model.

## What it does

- Reads lab reports from PDFs, scans and photos
- Explains each result using the range printed on your report
- Answers simple questions about your report
- Rewrites difficult medical text in easier words
- Looks up health topics, medicines and medical terms, with sources
- Works without AI. If you want, you can connect Gemini, Claude, OpenAI or a local model

## Please note

MedPlain is a learning tool, not a doctor. It doesn't diagnose or suggest treatment, and it can misread a report, so always compare with the original. The medical wording hasn't been checked by a clinician, and the Nepali hasn't been checked by a translator. If something worries you, talk to a health professional.

## Getting started (Windows)

You need [Python 3.12](https://www.python.org/downloads/) (newer versions won't work yet) and [Node.js](https://nodejs.org/) 22.12 or newer.

```powershell
git clone https://github.com/PawanSths/medplain.git
cd medplain
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Then open http://127.0.0.1:8000. You only run the setup once.

No report at hand? Try one from `research/dataset`. They're all made up.

## Using an AI model (optional)

Go to **Settings, AI model**, pick a provider and paste your API key. You can also copy `.env.example` to `.env` and put the key there. Then turn off **Local-only mode** in the privacy settings.

For reports and text, MedPlain shows you exactly what will be sent and asks first.

## Privacy

Reports are encrypted and stored on your computer. There is no login, so don't put MedPlain on a public server. Read more in [Data privacy](docs/DATA_PRIVACY.md) and [Security](docs/SECURITY.md).

## Built with

Python, FastAPI and SQLite on the backend. React, TypeScript and Tailwind on the frontend. PyMuPDF and RapidOCR read the reports.

To run the tests:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Dev
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

## More

- [Installation help](docs/INSTALLATION.md) and [troubleshooting](docs/TROUBLESHOOTING.md)
- [How it's built](docs/ARCHITECTURE.md)
- [Medical safety](docs/MEDICAL_SAFETY.md)
- [How accurate it is](research/EXPERIMENT_RESULTS.md) and [its limits](research/LIMITATIONS.md)
- [Running it with Docker](docs/DEPLOYMENT.md)
