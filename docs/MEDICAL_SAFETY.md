# Medical safety

MedPlain explains words and shows results beside the range printed in the report. It does not diagnose, recommend treatment, or say whether someone is healthy.

> **Not reviewed and not validated.** No clinician has reviewed the medical wording. No medical translator has reviewed the Nepali. No clinical study has been done, and MedPlain is not a medical device. No real AI model has been tested with it.

## Rules built into the code

| Rule | Where |
|---|---|
| Nothing is explained before the user confirms the results | `verified()` in `api/reports.py` |
| Uncertain lines must be checked, corrected or left out | `MUST_CHECK` in `services/documents/checks.py` |
| A scanned line that names a known test but has no readable value is shown empty, to be filled in or left out | `_value_missed()` in `services/documents/parse.py` |
| Only the printed range is used. MedPlain has no ranges of its own | `position()` in `services/documents/values.py` |
| No comparison if the range is missing, unclear or multiple, or the result is not a number | same |
| Tests that are not in the catalogue are shown without an explanation | `services/explain/report.py` |
| Samples that do not look like blood tests are not matched to the blood test catalogue | `services/documents/parse.py` |
| Each explained result shows what one result cannot tell | `services/explain/report.py` |
| Each report lists what it does not tell and questions for a professional | same |
| A word without a sourced meaning gets no invented meaning | `services/medical/glossary.py` |
| Diagnosis and treatment questions get a fixed answer, also when AI is on | `question_kind()` in `services/explain/safety.py` |

Changing only the unit, name or range of an empty line is not enough. The value must be entered or the line left out before the report can be confirmed.

Results outside a range are described in words and one calm colour. There are no alarm colours and no severity rating. A strongly abnormal result therefore looks the same as a slightly abnormal one. **MedPlain does not recognise emergencies.** The interface says to contact the local emergency service in an emergency, and not to use MedPlain for that.

## AI text

AI is optional and off by default. A model gets confirmed results or the text the user entered, together with dictionary meanings. Its answer is refused, after one retry, if it:

- does not fit the required shape or language
- refers to results or sources that were not supplied
- contains a number that is not in the data, or changes a unit
- contradicts the comparison with the printed range
- does not pass the wording check described below

For text simplification, numbers that are missing from the simple version are shown to the user as a warning. For reports, the fixed explanation always stays on the page. Refused text is not shown. AI text is labelled in the interface and in downloads.

These checks do not verify meaning. A model can leave out a caution or state something wrong and still pass.

Which wording check applies depends on the text:

| Text | Check | Languages |
|---|---|---|
| AI text about a person's report, answers about a report | Closed vocabulary **and** safety filter | English, with or without Nepali terms |
| Simplified text, the model's notes on it, dictionary words | Safety filter only | English and Nepali |

### Closed vocabulary

`services/explain/grounding.py` accepts a sentence about a report only if:

- every word comes from the facts sent to the model or from a short approved list. Words such as "healthy", "normal", "serious" and "should" are not on it
- "you" and "your" appear only in approved forms, such as "your report" or "you can ask"
- it does not link an illness to the report, give advice, or call a result too high or too low

**Why it was added.** The first version relied on the safety filter alone. In our tests that filter caught few phrasings it had not been written for, because a list of forbidden phrases cannot foresee every way to state a diagnosis. An approved list fails the other way: unknown wording is refused, and the reader keeps MedPlain's own text. The results are in [../research/EXPERIMENT_RESULTS.md](../research/EXPERIMENT_RESULTS.md).

**What it costs.** Good answers are refused too. It works only in English, so AI text about reports and AI answers are not offered in Nepali. MedPlain's own Nepali wording is used instead.

**What it does not prove.** Approved words can still be combined into a misleading sentence.

### Safety filter

`services/explain/safety.py` looks for wording that states a diagnosis, a verdict on health or a treatment instruction, in English and a few Nepali patterns. It is **pattern-based and not complete.** New wording can pass, and harmless wording can be blocked. Measured results, including misses, are in [../research/EXPERIMENT_RESULTS.md](../research/EXPERIMENT_RESULTS.md).

Simplified text has to keep what the original says, for example an instruction to take a medicine. A sentence that the filter catches is therefore allowed only if the most similar sentences of the original make the same kind of statement about the same subject. This comparison also uses patterns and can be wrong.

## Other known risks

| Risk | What reduces it | What remains |
|---|---|---|
| A number is misread and looks plausible | Page image beside each line, double reading, checks | The user may confirm it |
| The basic word tool changes a nuance | Original shown beside it, numbers compared, small word list | Swapped words can sound odd or lose a shade of meaning |
| A readable text is taken for a correct one | Note under every score | Scores only count words and sentences |
| A table from MedlinePlus is squashed | Replaced by a notice and a link | An unusual table may not be detected |
| Medicine labels read as advice | Warning above the results, dosing sections not shown | Labels are United States texts for professionals |

## Nepali

The Nepali wording was written during development and not checked by a professional. English medical terms stay visible beside it, and the interface and downloads say that it is unreviewed. Readability scores are not given for Nepali. A review sheet is prepared in `research/data/bilingual_terms.csv`.

## Before anyone relies on it

1. Review of all dictionary entries and fixed sentences by a clinician
2. Review of the Nepali by a medical translator
3. Tests with real reports, with permission, from several laboratories
4. Tests of understanding with real readers
5. An evaluation of each AI model before it is offered
