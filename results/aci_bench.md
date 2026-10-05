# Real-language check: ACI-Bench

**Data.** ACI-Bench (Yim et al., *Scientific Data* 2023, CC BY 4.0): 207 doctor–patient conversations, each with a clinician-written visit note. The conversation is the source; the clinician note is audited against it. Reproduce with `clinaudit aci --download --sample 40`.

**Protocol.** All tuning used the 67 `train` notes only. The 140 held-out notes (`valid` + the three test sets) were scored once with the frozen v2.1 rules. That run exposed one segmentation bug, fixed afterwards; both numbers are reported below.

**Two measurements.**
1. *Flag rate on clinician notes.* These notes are mostly faithful, so the flag rate is an upper bound on false alarms. Hand checks of random flags estimate the true share.
2. *Injected-error recall.* In every note, three errors are planted: a sentence copied from another patient's note (**foreign**), a number the transcript contains changed to a different value (**number**), and a denial of a symptom the transcript negates flipped to an affirmation (**negation**). Both versions are scored on the identical injected set.

## Results on the 140 held-out notes

| | v2.0.0 | v2.1 |
|---|---|---|
| clinician sentences flagged | 30.4% | **13.4%** |
| flagged as *contradicted* | 2.8% | **1.2%** |
| est. false alarms (flags × hand-checked false-alarm share) | ~23% | **~11%** |
| injected errors caught, overall | 79.8% | **85.9%** |
| · changed numbers | 79.1% | **94.2%** |
| · flipped negations | 58.8% | **100%** |
| · sentences from another patient | **90.7%** | 70.7% |

Train split (used for tuning): flag rate 29.6% → 12.6%, injected recall 70.5% → 88.6%.

The held-out flag rate as first scored with the frozen rules was 15.3%. That run showed bare list markers ("2.") being audited as sentences; skipping them gives the 13.4% above. Two caveats on the injected set: negation errors were planted only where v2.1's extractor sees a negated finding, and number errors only where its normalizer sees the number in the transcript, so both favour v2.1 somewhat. The v2.0.0 false-alarm share (75%) comes from a hand check on train; the v2.1 share (81%) from one on held-out.

## What changed in v2.1

| fix | why |
|---|---|
| spoken numbers → digits ("one sixty nine over seventy four" → 169/74, "seven. one" → 7.1, "twenty eighteen" → 2018, "milligrams" → mg, "1,000" → 1000) | numbers were the second-largest false-alarm cause |
| question-and-answer negation: a symptom named in the clinician's closing question takes its polarity from the patient's answer ("any redness?" / "no" → negated; unclear answer → "asked") | caused most false *contradictions* |
| long conversation turns split into 30-word windows for retrieval | the right passage was ranked below short turns |
| paraphrase synonyms (prn ↔ as needed, crackles ↔ rales, x-ray ↔ radiograph…); note-framing words ignored ("Medical Reasoning:", "We discussed…") | paraphrase was the largest false-alarm cause |
| numbers must appear in the passages that match the claim, not anywhere in the transcript | a long conversation contains most small numbers somewhere |
| lexical-support threshold 0.5 → 0.3, evidence passages 3 → 5 | chosen on train from the sweep below |

Train-split sweep (before the list-marker fix):

| threshold | numbers checked locally | passages | flag rate | injected recall |
|---|---|---|---|---|
| 0.5 | no | 3 | 18.6% | 84.3% |
| 0.4 | yes | 3 | 18.6% | 90.4% |
| 0.3 | no | 5 | 10.7% | 80.1% |
| **0.3** | **yes** | **5** | **13.9%** | **88.6%** |

The trade-off is explicit: the lower threshold is why fewer foreign sentences are caught. A paraphrase-aware backend (NLI or an LLM judge) is the way to get both back.

## What the remaining flags are

40 random held-out flags from the frozen run were checked by hand against the full transcripts (one reviewer, not a clinician; labels in `aci_bench_adjudication_heldout.jsonl`). 8 were bare list markers, since fixed. Of the other 32:

| verdict | count |
|---|---|
| false alarm | 26 (81%) |
| correct flag (date or exam detail not in the transcript) | 2 |
| exam template expansion ("lungs are clear" written as "No wheezes, rales, or rhonchi") | 3 |
| could not locate | 1 |

False-alarm causes: paraphrase or retrieval (12: "light headed" vs "lightheadedness", "hurt yourself or anyone else" vs "suicidal and homicidal ideation", "belly pain" vs "abdominal pain"), approximate or garbled numbers (8: "a couple of years" written as "2 years", "three to four hundreds", transcription errors like "150 over 7 over 90"), negation tokenized as "do n't" (2), loosely phrased vitals ("you're 97.8", "is fine at 118/77", 2), a misspelling ("asprin", 1), history vs current episode (1).

The same check on v2.0.0 (40 flags from train, `aci_bench_adjudication.jsonl`) found 30 false alarms: paraphrase (15), spoken numbers (12), question-and-answer negation (2), a spelled-out unit (1).

## What this means

- False alarms roughly halved, and false contradictions (the label a clinician would act on) fell from 2.8% to 1.2% of sentences, while catching more injected errors overall.
- ~11% of sentences falsely flagged is still 4–5 false flags on a 40-sentence note: better, not yet usable.
- What is left is mostly paraphrase and approximate language, which rules and synonym lists will not solve. Next: measure the NLI backend on this setup, fix "do n't" and loose vitals phrasing, then get a clinician to label a sample so these estimates stop resting on one reviewer.
