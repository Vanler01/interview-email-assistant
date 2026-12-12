Machine: arm64 · Python 3.12.10

## Accuracy on samples (13 true rows, 9 emails)

| mode | precision | recall | LLM requests | groups |
|---|---|---|---|---|
| code only (--llm off) | 100% | 85% (11/13) | 0 | 3 |
| code + LLM fallback (mock) | 100% | 100% (13/13) | 1 | 3 |

## Fuzzy match ratio vs 'AI Engineer' (threshold 0.88)

| subject position | ratio | joins? |
|---|---|---|
| AI Enginer | 0.95 | yes |
| AI  Engineer | 1.00 | yes |
| A.I. Engineer | 0.96 | yes |
| AI Engineering | 0.88 | yes |
| Senior AI Engineer | 0.76 | no |
| AI Engineer Trainee | 0.73 | no |
| Data Engineer | 0.83 | no |
| Sales & Marketing Trainee | 0.42 | no |

## Speed (code path, no LLM)

1000 emails: median 84 ms (min 84, max 86, 5 runs) → 84 µs per email
