# Archived test sets and their benchmarks

These five sets were used while the agent was built (Stages 8 to 22). They were retired in Stage 22 and
replaced by four sets written from scratch by writers who saw only the catalogue (see docs). They are kept
here only so the old numbers can be compared. Three of them (dev_blind, dev_brutal, dev_extra) were used
during development, so they are development sets, not blind sets.

Numbers: agent.py (hybrid) at commit 93eaf82 plus later cleanup, official `evaluate.py`, 0 wrong early
commits on every set.

| Set | Requests | Score | Accuracy | Searches/request | Earliness (best possible) |
|---|---|---|---|---|---|
| dev_extra | 87 | 40.1 | 0.989 | 1.08 | 1.2% (23.1%) |
| dev_blind | 200 | 45.7 | 0.975 | 1.16 | 11.8% (34.4%) |
| dev_brutal | 97 | 38.0 | 0.948 | 1.12 | 0.4% (5.7%) |
| dev_hn (Hinglish) | 120 | 40.4 | 0.950 | 1.06 | 4.1% (23.6%) |
| dev_hb (Hinglish brutal) | 80 | 36.9 | 0.863 | 1.07 | 4.3% (34.4%) |

Full evaluator output for each set follows.

## dev_extra

```
agent               agent.py
requests            87   (dev_extra.jsonl)
accuracy            0.989   (baseline 0.793)
wrong commits       0 in 0 requests
earliness           0.13 words before the end (1.2% of the request, best possible 23.1%)
searches/request    1.08   (wasted 0.08)
latency             0.10 ms/word, p95 0.18 ms
SCORE               40.1   (baseline 31.3)

by tag              n    accuracy  wrong  earliness  score
  code_mixed          10    1.000      0      7.6%    44.3
  correction          20    1.000      0      0.0%    39.6
  late_constraint      8    1.000      0      0.0%    39.8
  typo                 6    1.000      0      0.0%    40.0
  unseen_synonym       3    0.667      0      0.0%    26.7
  plain               42    1.000      0      0.6%    40.3

filters you reported at the last word, vs the gold ones (87 requests):
  category 0.97  colour 1.00  size 1.00  brand 1.00  max_price 0.99
```

## dev_blind

```
agent               agent.py
requests            200   (dev_blind.jsonl)
accuracy            0.975   (baseline 0.720)
wrong commits       0 in 0 requests
earliness           1.35 words before the end (11.8% of the request, best possible 34.4%)
searches/request    1.16   (wasted 0.15)
latency             0.13 ms/word, p95 0.41 ms
SCORE               45.7   (baseline 28.5)

by tag              n    accuracy  wrong  earliness  score
  code_mixed          30    0.867      0      3.8%    36.6
  correction          36    1.000      0     14.8%    48.7
  hard                15    0.933      0      0.6%    37.4
  late_constraint     31    1.000      0      1.8%    40.3
  synonym             11    1.000      0      0.0%    39.6
  plain               90    1.000      0     18.3%    50.8

filters you reported at the last word, vs the gold ones (200 requests):
  category 0.97  colour 0.97  size 0.99  brand 1.00  max_price 0.98
```

## dev_brutal

```
agent               agent.py
requests            97   (dev_brutal.jsonl)
accuracy            0.948   (baseline 0.619)
wrong commits       0 in 0 requests
earliness           0.10 words before the end (0.4% of the request, best possible 5.7%)
searches/request    1.12   (wasted 0.12)
latency             0.11 ms/word, p95 0.24 ms
SCORE               38.0   (baseline 24.3)

by tag              n    accuracy  wrong  earliness  score
  cancel               4    1.000      0      0.0%    40.0
  code_mixed          13    0.846      0      1.3%    34.3
  correction          14    1.000      0      1.8%    40.5
  distractor          13    1.000      0      0.0%    39.2
  glued                4    1.000      0      0.0%    40.0
  late_constraint      4    1.000      0      0.0%    39.5
  negation            11    1.000      0      0.0%    40.0
  price_form          12    0.917      0      0.0%    36.5
  ramble               1    1.000      0     25.8%    53.5
  revert               4    1.000      0      0.0%    38.5
  size_form            6    1.000      0      0.0%    40.0
  synonym             19    0.842      0      0.0%    33.7
  typo                 9    1.000      0      0.0%    40.0

filters you reported at the last word, vs the gold ones (97 requests):
  category 0.93  colour 0.93  size 0.99  brand 0.98  max_price 0.95
```

## dev_hn

```
agent               agent.py
requests            120   (dev_hn.jsonl)
accuracy            0.950   (baseline 0.700)
wrong commits       0 in 0 requests
earliness           0.43 words before the end (4.1% of the request, best possible 23.6%)
searches/request    1.06   (wasted 0.06)
latency             0.16 ms/word, p95 0.49 ms
SCORE               40.4   (baseline 27.8)

by tag              n    accuracy  wrong  earliness  score
  correction           8    1.000      0      6.6%    44.0
  late_constraint      9    0.889      0     13.2%    43.2
  plain              103    0.951      0      3.1%    39.8

filters you reported at the last word, vs the gold ones (120 requests):
  category 0.97  colour 0.93  size 1.00  brand 1.00  max_price 1.00
```

## dev_hb

```
agent               agent.py
requests            80   (dev_hb.jsonl)
accuracy            0.863   (baseline 0.425)
wrong commits       0 in 0 requests
earliness           0.54 words before the end (4.3% of the request, best possible 34.4%)
searches/request    1.07   (wasted 0.07)
latency             0.16 ms/word, p95 0.35 ms
SCORE               36.9   (baseline 16.8)

by tag              n    accuracy  wrong  earliness  score
  correction          13    0.769      0      4.8%    33.2
  hindi_numbers       45    0.867      0      2.9%    36.3
  late_constraint      6    0.833      0     10.1%    39.4
  slang               46    0.804      0      5.5%    35.2
  typo                20    0.850      0      0.0%    34.0
  plain                5    1.000      0      7.6%    44.6

filters you reported at the last word, vs the gold ones (80 requests):
  category 0.84  colour 0.82  size 0.97  brand 1.00  max_price 0.99
```
