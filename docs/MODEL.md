# Model notes

Everything here was measured from the shipped files or read from `notebooks/`.

## Data

92,299 rows from eight public sources: CEAS (39,154), zefang (18,650), cybersectony (12,930),
Enron (8,000), SpamAssassin (5,809), Nigerian Fraud (3,332), Ling (2,859), Nazario (1,565).
Labels: 49,791 legitimate, 42,508 phishing.

**Known defect.** All 8,000 Enron bodies contain one character or nothing: the collection step
saved a single letter instead of the text. Another 1,411 rows have fewer than five words. That
leaves 82,888 usable emails. Fixing the Enron import and retraining is the most valuable next step.
The code that assembled the first 60,719 rows is not in the repository.

## Features and model

401 inputs: 17 handcrafted values and a 384-value embedding from `all-MiniLM-L6-v2`.
XGBoost: 300 trees, depth 6, learning rate 0.1, subsample 0.8, column sample 0.8, early stopping 20,
seed 42. Decision threshold: 0.75, chosen to keep false alarms low.

`replyto_mismatch` was always 0 in training, so the model ignores it. The app shows it as a separate check.
`ai_likeness_score` is the similarity to the average of all emails. It does not detect AI-written text.

## Results

Stratified random split: 64,332 training, 14,122 validation, 13,845 test.

| Test subset | Emails | Accuracy | False positives | Missed phishing |
|---|---|---|---|---|
| All | 13,845 | 98.4% | 0.4% | 3.0% |
| At least 15 words | 12,091 | 98.7% | 0.5% | 2.2% |
| At least 15 words, body not in training or validation | 7,930 | 98.4% | 0.5% | 2.5% |

The website quotes the last row. About 40% of test rows have a body that also appears in the training or
validation data, because the split did not remove duplicates.

These are public and mostly old emails. Real inboxes will give more errors, especially on newsletters
and receipts. No test on recent mail has been done.

## Scores shown to users

- `risk_score` is the raw probability times 100, rounded down and capped at 97.
- PHISH or LEGIT depends only on `probability >= 0.75`. Sender, plan or promotion flags never change it.
- `combined_score` is 70% risk and 30% deviation from the sender's profile. Without a profile it equals the risk.
