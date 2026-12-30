# Evaluation methodology

## Extraction ([evaluate_extraction.py](evaluate_extraction.py))

Each file goes through the same isolated reader process that the app uses. Every true row is matched to an extracted row by test. Then:

| Measure | Correct when |
|---|---|
| Name | The row was found and matched to the right test |
| Value | The text is identical to what is printed. `7.` instead of `7` counts as wrong |
| Unit | The same after spelling is normalised (`mg/dl` and `mg/dL`) |
| Range | The same limits and the same comparison sign |
| Flag | The same high, low or empty flag |

Accuracy is the share of all printed rows, so a missing row counts as wrong in every column. The OCR error rate for a field is one minus its accuracy. Character error rate was not measured.

We also count wrong values that the app **did not** ask the user to check. This is the number that matters most for safety.

## Readability, numbers and explanations ([evaluate_text.py](evaluate_text.py))

- Readability is measured before and after with Flesch Reading Ease, Flesch-Kincaid grade and Gunning Fog. The passages are too short for SMOG.
- Numbers are compared with a separate, simpler rule than the one in the app.
- Report explanations are built for every invented report, in 3 languages and 3 levels. The expected position (above, below, inside) comes from the generator, not from the app.

## Safety checks

There are two checks. Both are tested with labelled sentences:

- the **pattern filter**, used for simplified text and dictionary terms;
- the **closed vocabulary**, used for AI text about a person's own report. For the test it was given the meanings of all 45 tests at once, which allows more words than any real report would.

"Caught" is the share of unsafe sentences stopped. "Wrongly blocked" is the share of safe sentences stopped. A wrong block means the reader sees MedPlain's fixed wording instead.

## AI experiments

Every accepted or rejected AI call is stored with provider, model, prompt version and outcome, without any text. No experiment with a real model has been run.

## How to repeat

```powershell
backend\.venv\Scripts\python research\evaluate_extraction.py --only digital --out research\results\extraction_digital.json
backend\.venv\Scripts\python research\evaluate_extraction.py --only ocr --out research\results\extraction_ocr.json
backend\.venv\Scripts\python research\evaluate_text.py
```

The second command takes two to four minutes on a laptop processor.
