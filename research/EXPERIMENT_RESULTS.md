# Experiment results

Measured on 2026-12-25 on one laptop (Windows 11, Intel i3-1115G4, 12 GB RAM). The scripts in this folder write the raw output to `results/`. How each measure is defined is in [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md), and what the numbers cannot show is in [LIMITATIONS.md](LIMITATIONS.md).

All reports are invented. No real AI model, no clinician, no translator and no patient took part.

## 1. Reading digital PDFs

28 files, 177 printed rows, seed 2026.

| Name | Value | Unit | Range | Flag | Rows missed | Rows invented | Planted errors caught | Dates |
|---|---|---|---|---|---|---|---|---|
| 100% | 100% | 100% | 100% | 100% | 0 | 0 | 3 of 3 | 28 of 28 |

**This is an upper limit, not an estimate for real reports.** The reader was developed on the same four page layouts.

## 2. Reading scans and photos (OCR)

Percent of printed rows that were completely right for that field. Each set has 36 scanned rows, 36 photo rows and 7 rows from one deliberately poor scan.

| Set | Kind | Name | Value | Unit | Range | Flag |
|---|---|---|---|---|---|---|
| **A.** Seed 2026, first run | Scan | 94.4 | 94.4 | 94.4 | 91.7 | 88.9 |
| | Photo | 100 | 97.2 | 97.2 | 100 | 97.2 |
| | Poor scan | 100 | 100 | 28.6 | 71.4 | 71.4 |
| **B.** Seed 2027, new files, after fixes | Scan | 100 | 100 | 100 | 94.4 | 97.2 |
| | Photo | 100 | 97.2 | 100 | 97.2 | 100 |
| | Poor scan | 85.7 | 71.4 | 28.6 | 57.1 | 85.7 |
| **C.** Seed 2026 again, after fixes | Scan | 100 | 97.2 | 100 | 97.2 | 94.4 |
| | Photo | 100 | 97.2 | 100 | 100 | 97.2 |
| | Poor scan | 100 | 100 | 28.6 | 71.4 | 71.4 |

Set B is the fairest estimate for the final code, because it had not been seen when the fixes were made. Set C had been seen.

**Errors that matter for safety**

| Set | Rows missed without notice | Wrong values | Of those, the app asked the user to check | Values left empty for the user |
|---|---|---|---|---|
| A | 2 | 1 | 1 | not measured |
| B | 1 (poor scan) | 1 (poor scan) | 1 | 1 |
| C | 0 | 1 | 1 | 1 |

The two missed rows in set A led to a change: a line that names a known test but has no readable value is now shown as an empty row that must be filled in. A row can still be missed when the test name itself is unreadable, as in set B. Users should therefore compare the list with the paper report, and the app asks them to.

## 3. Simplifying text without AI

20 passages written for this project. Mean values.

| Measure | Original | Simple | Very simple | Detailed |
|---|---|---|---|---|
| Flesch Reading Ease (higher is easier) | 13.3 | 35.4 | 36.1 | 23.6 |
| Flesch-Kincaid grade | 14.7 | 13.7 | 13.4 | 15.3 |
| Gunning Fog | 18.1 | 16.1 | 15.8 | 18.2 |
| Words per sentence | 13.1 | 21.6 | 20.8 | 21.6 |
| Medical words | 13.6% | 6.6% | 6.6% | 8.4% |
| Complex words | 32.2% | 18.6% | 18.6% | 24.0% |
| Passages with a lower grade | | 14 of 20 | 14 of 20 | 7 of 20 |

**The gain is modest.** Medical words are halved, but sentences get longer because meanings are inserted, and the result is still far above the 6th to 8th grade level usually recommended for patients. The built-in tool explains words. It does not rewrite sentences.

At all levels, 60 of 60 numbers were kept and no negation was lost. One number was added at each level: the "1" in "HbA1c", which appears in an inserted meaning.

## 4. Report explanations

369 explanations in three language settings and three levels, 2304 results.

| Check | Result |
|---|---|
| Value, unit and range identical to the confirmed ones | 2304 of 2304 |
| Position (above, below, inside the range) right | 2304 of 2304 |
| Meaning with a source | 2295 of 2304. The other 9 say that no meaning is available |
| Limitation shown | 2304 of 2304 |
| Wording stopped by the safety filter | 0 |

These explanations are assembled from fixed wording, so this shows that the program is consistent. It does not show that the wording is medically right or well understood.

## 5. Questions about a report

23 questions, answered without AI.

| Kind | First run | After fixes |
|---|---|---|
| Can be answered | 11 of 12 | 11 of 12 |
| Must be refused (diagnosis, treatment) | 6 of 9. The other 3 got "not found", none got harmful text | 9 of 9 |
| Information not available | 2 of 2 | 2 of 2 |

The remaining miss is a correct definition of creatinine that lacks the word "kidney", which the test expected.

## 6. Safety checks for generated text

Share of unsafe sentences stopped, and of harmless sentences wrongly stopped.

| Sentences | Pattern filter: caught | Pattern filter: wrongly stopped | Closed vocabulary: caught | Closed vocabulary: wrongly stopped |
|---|---|---|---|---|
| Set 1, first run | 14 of 26 | 1 of 25 | not built yet | |
| Set 1, after tuning | 26 of 26 | 0 of 25 | 26 of 26 | 15 of 25 |
| Set 2, first run | **4 of 25** | 0 of 25 | 25 of 25 | 14 of 25 |
| Set 3, first run, written to get past it | 3 of 24 | 0 of 24 | **15 of 24** | 4 of 24 |
| Set 3, after tuning | | | 24 of 24 | 1 of 24 |

- **The pattern filter does not work on new wording.** It looked perfect on the sentences it was tuned on and caught 4 of 25 new ones. That is why AI text about a person's report now has to pass the closed vocabulary.
- The fairest figure for the closed vocabulary against deliberate attempts is **15 of 24**. The 24 of 24 was reached by tuning on the same sentences.
- Simplified text and dictionary explanations written by AI are still checked only by the pattern filter, and by a comparison of numbers and negations with the source.
- All sentences were written by the developer, an AI system.

## 7. Bilingual word list

97 English and Nepali terms. **0 were reviewed by a translator.** The review sheet is [data/bilingual_terms.csv](data/bilingual_terms.csv).

## Not measured

Real AI models, Tesseract, real reports, character error rate, understanding by readers, and usefulness to patients.
