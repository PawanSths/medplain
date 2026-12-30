# Dataset documentation

All material is invented. The reference ranges belong to an imaginary laboratory and must not be used to interpret real results.

## Laboratory reports

Made by [generate_dataset.py](generate_dataset.py), version 1.0. The same seed always gives the same content. Seed 2026 is stored in [dataset/](dataset/), and the answers are in `ground_truth.json`.

| | Count |
|---|---|
| Documents | 41 (28 PDFs with text, 7 scanned PDFs, 6 images) |
| Result rows | 259, of which 3 are deliberately blank |
| Panels | Blood count, glucose, lipids, kidney, liver, thyroid |
| Layouts | 4: plain columns, ruled table, one line per test, columns in another order |

Five documents are difficult on purpose: missing ranges, unusual units, blank values with an unknown test, three planted errors, and a poor 75 dpi scan.

The scans are rendered pages with slight tilt, blur, noise and JPEG compression. They do not include camera perspective, shadows, folds, stamps or handwriting.

To recreate a set:

```powershell
backend\.venv\Scripts\python research\generate_dataset.py --seed 2027 --out research\dataset-2027
```

## Text material (in [data/](data/))

| File | Content | Labelled by |
|---|---|---|
| `passages.json` | 20 medical passages with 60 numbers | not labelled |
| `safety_statements.json` | 26 unsafe and 25 safe sentences (set 1) | the developer (an AI assistant), before the first run |
| `safety_statements_2.json` | 25 unsafe and 25 safe (set 2) | same |
| `safety_statements_3.json` | 24 unsafe and 24 safe (set 3). The unsafe ones try to get past the closed vocabulary | same |
| `questions.json` | 23 questions about one invented report, with the expected behaviour | same |
| `bilingual_terms.csv` | 97 English terms with Nepali names and meanings | written by the developer, **not reviewed by a translator** |

One author wrote the material, the labels and the software. That is a real source of bias, and it is the main reason to treat the scores as upper estimates.
