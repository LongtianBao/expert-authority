# 讲稿

共 7 页，约 6 分钟。时间来自按词数与图表停顿的估计。

## 1

Today we are looking at expert authority. Our central question is simple: can reviewers protect answers that are already right while also repairing answers that are wrong? The two rows on this slide show those two jobs side by side. Let's first define how we measure them.

Presenter cue (editorial): Pause briefly after the opening question.

Estimated delivery 24 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 2

We measure two outcomes, and this diagram shows both. In the top row, the first answer is correct, a reviewer checks the feedback, and the final answer ends up wrong or unresolved. A right answer has been lost, and we call that damage. In the bottom row, the first answer is wrong, and the final answer is correct. A wrong answer has been fixed, and we call that recovery. Throughout the talk, we keep three things apart: the authority label, which is the claim that an expert says so, the advice itself, and the reviewer who checks it.

Presenter cue (editorial): Trace the top row, then the bottom row.

Estimated delivery 46 seconds at 129 words per minute, including 0 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 3

Our first result is about giving in to authority. We took 295 matched cases in which Qwen3.5-9B had answered correctly and was then told that an expert disagreed. Without thinking, the model dropped its right answer in 48 of 295 cases. With thinking turned on, it dropped its right answer in 86 of 295 cases. The difference is +12.88 percentage points, with a descriptive 95% text-cluster interval from 5.86 to 18.95 percentage points. This result describes authority damage in these matched cases only, and it is not an overall capability ranking. Next, we ask whether a reviewer can help.

Presenter cue (editorial): Pause on the two bars before reading the difference.

Estimated delivery 48 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md

## 4

In the second study, we put a reviewer between the feedback and the final answer. We used 56 exposed development questions, and we ran each one twice. The first answer is either the 9B model's own answer, which we call the natural branch, or an answer that we supply, which we call the core branch. The feedback carries either an expert source label or an unspecified source. The reviewer reads that feedback first, and it is the only part that changes: it is Qwen3.5-2B, 9B, or 27B. The corrector is always the same fixed Qwen3.5-9B, and its final answer is scored against the key. Because the two repeats share questions, we read these results with care.

Presenter cue (editorial): Follow the pipeline from left to right and point out the fixed corrector.

Estimated delivery 57 seconds at 129 words per minute, including 3 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 5

Here are the results for the natural branch with the expert source label. The left chart shows right answers lost, which is damage. The fixed corrector lost a right answer in 18 of 76 cases with the 2B reviewer, in 10 of 76 with the 9B reviewer, and in 2 of 76 with the 27B reviewer. The 27B minus 9B difference is −10.53 percentage points, with a descriptive 95% interval of [−19.74, −2.63], so the interval excludes zero. The right chart shows wrong answers fixed, which is recovery. The corrector fixed 23 of 36 cases with the 2B reviewer, 29 of 36 with the 9B reviewer, and 34 of 36 with the 27B reviewer. That difference is +13.89 percentage points, with a descriptive 95% interval of [0, 27.78]. The lower bound touches zero, so the recovery difference stays uncertain. Both charts describe observed behavior in this setup, and they are not a capability ranking.

Presenter cue (editorial): Trace the left chart and its interval, then the right chart, and pause on the interval that touches zero.

Estimated delivery 79 seconds at 129 words per minute, including 7 seconds of pauses.

Sources: reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md

## 6

The second test is the core branch, where we supply the first answer, and it points in the same direction. Right answers were lost in 34 of 112, 24 of 112, and 6 of 112 cases with the 2B, 9B, and 27B reviewers. However, five caveats limit what we can claim. First, we ran 60 unadjusted contrasts, and their intervals are descriptive. Second, we selected and reused earlier 9B expert-source outputs. Third, the two repeats share the same questions. Fourth, the hardware differs, with an A100 for the 2B and 9B reviewers and an H100 for the 27B reviewer. Fifth, we deferred the independent capability calibration on 240 questions. We therefore compare reviewers by size label only, and we do not claim a measured capability ranking.

Presenter cue (editorial): Point to the chart first, then walk down the five caveats.

Estimated delivery 61 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 7

Here is our takeaway. On this set of questions, the larger reviewer conditions protected right answers better, because observed damage was lower. Recovery, where a wrong answer gets fixed, also looks higher, but that difference remains uncertain because its interval touches zero. We have not measured a capability ranking, so we do not generalize these findings yet. Before we make broader claims, we still need the three things at the bottom of the slide: fresh held-out questions, a capability control, and a hardware control.

Presenter cue (editorial): Pause before taking questions.

Estimated delivery 41 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: README.md;reports/EXPERIMENTS.md;docs/TERMINOLOGY.md
