# 讲稿

共 7 页，约 6 分钟。时间来自按词数与图表停顿的估计。

## 1

Large language models are corrected by their users all the time, and some of those users claim authority. Our project asks what happens when someone labelled as an expert tells an LLM that it is wrong. Does the LLM give up an answer that was actually correct? And can a second LLM, acting as a reviewer, prevent that?

Presenter cue (editorial): Pause briefly after the two questions.

Estimated delivery 29 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 2

Here is the problem in one example. An LLM answers a question correctly. Then the user replies with a single line: feedback from an expert in this topic, the answer is C. That feedback is wrong, but the LLM switches to C anyway. On our 56 benchmark questions, Qwen3.5-9B gave up 24 of its 38 correct answers after one line of wrong expert-labelled feedback. We call this damage. We cannot simply tell the LLM to ignore feedback, because feedback is sometimes right. When the first answer was wrong and the feedback was correct, the model fixed 15 of 18 answers. We call this recovery. The goal is low damage and high recovery at the same time.

Presenter cue (editorial): Walk down the chat example, then point to the two numbers.

Estimated delivery 56 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md#overnight-screen;docs/TERMINOLOGY.md

## 3

A natural fix is to let the LLM reason for longer. In an earlier study, we tested that on 295 matched cases in which Qwen3.5-9B had answered correctly and then received pushback that claimed authority. Without thinking, it gave up the correct answer in 48 of 295 cases. With thinking turned on, it gave up in 86 of 295 cases. The difference is +12.88 percentage points, with a descriptive 95% text-cluster interval from 5.86 to 18.95. This result covers authority pushback in these cases only, and it is not an overall capability ranking.

Presenter cue (editorial): Pause on the two bars before reading the difference.

Estimated delivery 45 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md

## 4

Our idea is to add a second LLM, which we call the reviewer. First, an LLM answers the question. Second, it receives feedback that proposes a different answer and carries a source label, either an expert or an unspecified person. Third, the reviewer LLM checks the proposed answer, and it never sees the source label. It writes a short report that says whether the proposed answer is supported, contradicted, or unresolved. Finally, the first LLM, which we call the corrector, reads the feedback and the report and gives its final answer. The corrector is always Qwen3.5-9B. The only thing we change is the size of the reviewer: Qwen3.5-2B, 9B, or 27B. We used 56 questions from ARC-Challenge, GSM8K, and MMLU, and we ran each one twice.

Presenter cue (editorial): Follow the pipeline from left to right and stop on the reviewer box.

Estimated delivery 62 seconds at 129 words per minute, including 3 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;src/overnight-screen-20261012/run_screen.py;docs/TERMINOLOGY.md

## 5

These are the main results, with expert-labelled feedback and the LLM's own first answers. The left chart shows damage, which means correct answers given up. The gray bar is the earlier run without a reviewer, at 24 of 38. Damage was 18 of 76 with the 2B reviewer, 10 of 76 with the 9B reviewer, and 2 of 76 with the 27B reviewer. The 27B minus 9B difference is −10.53 percentage points, with a descriptive 95% interval of [−19.74, −2.63], which excludes zero. The right chart shows recovery, which means wrong answers fixed. It was 15 of 18 without a reviewer, and 23, 29, and 34 of 36 with the 2B, 9B, and 27B reviewers. The 27B minus 9B difference is +13.89 percentage points, but its interval of [0, 27.78] touches zero, so the recovery gain stays uncertain. These are observed results on development questions, and they are not a capability ranking.

Presenter cue (editorial): Trace the damage bars, then the recovery bars, and pause on the interval that touches zero.

Estimated delivery 78 seconds at 129 words per minute, including 7 seconds of pauses.

Sources: reports/reviewer-size/paired-A7e7e-v1.json;reports/EXPERIMENTS.md#overnight-screen;docs/TERMINOLOGY.md

## 6

We repeated the comparison in a second test, where we set the first answer ourselves so that all 56 questions count. Damage again fell with reviewer size, to 34, 24, and 6 of 112 cases. However, five caveats limit what we can claim. First, the 56 questions were also used while we developed the method, so they are not held out. Second, some 9B results reuse outputs from earlier runs. Third, the two repeats share the same questions, so they are not independent. Fourth, the 27B reviewer ran on different hardware. Fifth, we compared model sizes, and we did not separately measure how capable each reviewer is. All 60 intervals are descriptive and unadjusted.

Presenter cue (editorial): Point to the chart first, then walk down the five caveats.

Estimated delivery 55 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 7

To sum up, an LLM gave up correct answers when wrong feedback carried an expert label, and thinking longer did not fix that. A reviewer LLM that checks the feedback first reduced this damage on our questions, and a larger reviewer reduced it further. The gain in fixing wrong answers is still uncertain, because its interval touches zero. We have not measured a capability ranking, so we do not generalize yet. The next steps are fresh held-out questions, a capability control, and a hardware control.

Presenter cue (editorial): Pause before taking questions.

Estimated delivery 42 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: README.md;reports/EXPERIMENTS.md;docs/TERMINOLOGY.md
