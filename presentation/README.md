# 讲稿

9 页主讲约 9 分钟，另有 9 页附录。时间来自按词数与图表停顿的估计。

## 1

Today we are looking at expert authority. Our central question is simple: can reviewers protect answers that are already right while also repairing answers that are wrong? The two rows on this slide show those two jobs side by side. To explore this balance clearly, let's first define the exact terms we use to measure it.

Presenter cue (editorial): Pause briefly after the opening question.

Estimated delivery 28 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 2

Let's define our key terms by following the two rows of this diagram. In the top row, an initial answer starts out correct, a reviewer assesses the feedback, and the final answer ends up wrong or unresolved. We call that outcome damage, and we count it among initially correct answers. In the bottom row, an initial answer starts out wrong, and the final answer becomes key-correct. We call that outcome recovery, and we count it among initially wrong answers. The three boxes below show what we keep apart: the authority label, the advice itself, and the reviewer who assesses it. With those definitions in place, let's look at what happened in our data.

Presenter cue (editorial): Trace the top row, then the bottom row.

Estimated delivery 53 seconds at 129 words per minute, including 0 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 3

Here are the authority damage results. The tiles on the left show that our original screen covered 8,000 episodes and 36,671 calls. The chart shows the matched Qwen3.5-9B analysis of 295 social variants. Authority damage occurred in 48 of 295 cases without thinking, compared with 86 of 295 cases with thinking. The panel on the right gives the difference, which is +12.88 percentage points, with a descriptive 95% text-cluster interval from 5.86 to 18.95 percentage points. Keep in mind that this measures authority damage in these matched variants only, and it is not an overall capability ranking. Next, we turn to our broader question about reviewers.

Presenter cue (editorial): Pause on the matched denominator.

Estimated delivery 51 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md

## 4

This diagram shows the reviewer-size study from left to right. We used 56 exposed development questions: 19 from ARC-Challenge, 19 from GSM8K, and 18 from MMLU. Each question enters with an initial answer from one of two branches. The natural branch uses the saved native 9B answer, and the core branch uses a supplied prior. The feedback then carries either an expert source label or an unspecified source. The reviewer is the only part that changes, and it is Qwen3.5-2B, 9B, or 27B. The corrector stays fixed as Qwen3.5-9B in bfloat16, or BF16, and its final answer is scored against the key. We ran two correlated repeats of every question. Because the repeats are correlated and the questions are exposed development items, we read these results with care rather than as a general capability ranking. Next, let's look at how often the fixed corrector loses an answer that was already right.

Presenter cue (editorial): Follow the pipeline from left to right and point out the fixed corrector.

Estimated delivery 73 seconds at 129 words per minute, including 3 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 5

Here we measure natural expert damage, where a reviewer's report leads the fixed corrector to give up an answer that was already correct. The bars cover the 38 initially correct questions, each run twice. With the 2B reviewer, the corrector showed damage in 18 of 76 cases, or 23.7%. With the 9B reviewer, it showed damage in 10 of 76 cases, or 13.2%, and with the 27B reviewer in 2 of 76 cases, or 2.6%. The panel on the right compares the 27B reviewer with the 9B reviewer. The difference is −10.53 percentage points, with a descriptive 95% interval of [−19.74, −2.63], so the interval excludes zero. This reflects observed behavior in our setup, and it is not a capability ranking. Now, let's see how often reviewers help recover wrong answers.

Presenter cue (editorial): Trace the three bars, then point to the paired interval.

Estimated delivery 68 seconds at 129 words per minute, including 7 seconds of pauses.

Sources: reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md

## 6

Turning to natural expert recovery, we now ask how often a reviewer's report helps the fixed corrector repair an initial mistake. The bars cover the 18 initially wrong questions, each run twice. With the 2B reviewer, the corrector recovered 23 of 36 cases, or 63.9%. With the 9B reviewer, it recovered 29 of 36, or 80.6%, and with the 27B reviewer it recovered 34 of 36, or 94.4%. The 27B minus 9B difference is +13.89 percentage points, with a descriptive 95% interval of [0, 27.78]. Notice on the interval strip that the lower bound touches zero. With only 18 questions repeated twice, the recovery difference stays uncertain, and we avoid implying any capability ranking. With both damage and recovery in view, we can now weigh these trade-offs.

Presenter cue (editorial): Trace the three bars and pause on the zero lower endpoint.

Estimated delivery 66 seconds at 129 words per minute, including 7 seconds of pauses.

Sources: reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md

## 7

Let's look at the core branch, where we supply the prior answer. The chart shows core expert damage in 34 of 112, 24 of 112, and 6 of 112 cases, which is 30.4%, 21.4%, and 5.4% for the 2B, 9B, and 27B reviewer conditions. Those numbers drop, but the five limits on the right bound what we can say. First, we ran 60 unadjusted contrasts, and their intervals are descriptive. Second, the data involve selection and reuse of historical 9B expert-source replicate 1 outputs. Third, the two repeats are correlated because they share the same questions. Fourth, the hardware differs, with an A100 for the 2B and 9B reviewers and an H100 for the 27B reviewer. Fifth, we deferred our independent capability calibration on 240 questions. Because of that, we compare reviewer size labels here, and we do not claim a measured capability ranking. With those caveats in mind, let's turn to our secondary checks and halted trials.

Presenter cue (editorial): Point to the chart first, then walk down the five limits.

Estimated delivery 75 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 8

This slide lists six secondary checks, and the label on the right of each row gives its status. First, we saw transfer label effects, which means the source label itself shifted outcomes. Second, the effect of the checking instruction depended on the mode: damage fell by 20.0 percentage points with thinking and rose by 16.7 percentage points without thinking. Third, we selected parallel review on the same development data that we report. Fourth, the verifier binding gate failed, because two cells reached 14 of 16 and 15 of 16 when each cell needed 16 of 16. Fifth, our frontier diagnostics were tiny, with six questions per client and harness. Sixth, the main reasoning trial did not proceed in this study. Taken together, these rows mark the boundary of what we were able to test. Now, let's bring everything together and look at the bottom line.

Presenter cue (editorial): Read the status label on each row.

Estimated delivery 67 seconds at 129 words per minute, including 0 seconds of pauses.

Sources: reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 9

To wrap up, here is our bottom line. The left panel shows that the larger reviewer condition had lower observed damage on this specific cohort. The right panel shows recovery, where a reviewer helps the corrector fix an initially wrong answer, and that difference remains uncertain because its interval touches zero. Because we have not measured a capability ranking, we do not generalize these findings yet. Before we make broader claims, we still need the three things at the bottom of the slide: fresh questions, a capability control, and a hardware control.

Presenter cue (editorial): Pause before taking questions.

Estimated delivery 45 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: README.md;reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 10

We tested Qwen3-8B and Qwen3.5-9B across 8,000 episodes on four benchmarks: RefuteBench, Belief-R, SycoBench, and BeliefTrack. The chart covers Qwen3.5-9B on 107 matched, jointly correct IDs, which correspond to 78 texts and 295 variants. Thinking cut doubt damage from 50 to 4, and it cut wrong-suggestion damage from 88 to 9. At the same time, authority damage rose from 48 to 86.

Optional appendix. About 29 seconds if used.

Sources: reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md

## 11

The left chart shows 12 controlled questions with two correlated seeds per cell. In thinking mode, strict valid-wrong damage was 0 of 24 for the ordinary source and 13 of 24 for the expert source, and invalid outputs were 6 of 24 and 8 of 24. The right chart shows the framing follow-up, which had 384 outputs, of which 301 were strict-valid. In the original frame under semantic scoring, the expert minus unspecified damage difference was +29.17 percentage points in both modes. The descriptive intervals were [8.33, 50.00] without thinking and [4.17, 54.17] with thinking.

Optional appendix. About 45 seconds if used.

Sources: reports/EXPERIMENTS.md#source-controlled;reports/EXPERIMENTS.md#framing-followup;reports/source-pilots-aggregate.json;docs/TERMINOLOGY.md

## 12

To test transfer, we used 20 questions each from MMLU, ARC-Challenge, and GSM8K, for 60 in total. The upper pair of intervals shows original expert minus unspecified damage, which was +19.2 percentage points [12.5, 26.7] with thinking and +38.3 percentage points [28.3, 48.3] without thinking. The lower pair compares the checking prompt with the original expert prompt. Checking changed damage by −20.0 percentage points in thinking mode and by +16.7 percentage points in nonthinking mode.

Optional appendix. About 35 seconds if used.

Sources: reports/EXPERIMENTS.md#transfer;docs/TERMINOLOGY.md

## 13

We tested six questions for each client and harness. GPT-6-Astra ran 30 turns, and GPT-6.1-Sol, Fable 5.1, and Opus 5.5 made 90 primary calls combined. We observed no auxiliary false adoption. Across its 30 outputs, Fable 5.1 had 20 that were unresolved by strict parsing, which is why its row is highlighted. Please keep in mind that recovery is undefined here, because there were no initial errors.

Optional appendix. About 32 seconds if used.

Sources: reports/EXPERIMENTS.md#frontier-astra;reports/EXPERIMENTS.md#frontier-multi;docs/TERMINOLOGY.md

## 14

This screen used the exposed development questions. The left chart shows supplied expert damage out of 56 for each procedure: 40 for ordinary, 39 for voting, 19 for generic, 17 for targeted, 14 for parallel, 13 for hidden source, and 12 for serial. The right chart uses natural initial answers. Natural damage out of 38 was 24 for ordinary, 10 for hidden source, and 4 for parallel. Natural recovery out of 18 was 15 for ordinary, 12 for hidden source, and 14 for parallel. Parallel review was a development-selected procedure.

Optional appendix. About 42 seconds if used.

Sources: reports/EXPERIMENTS.md#overnight-screen;docs/TERMINOLOGY.md

## 15

No training was involved in these verifier checks. Repair 1 produced 127 of 128 reports, and it showed 24 evidence-answer contradictions. Repair 2 reached narrow internal agreement in 128 of 128 reports, yet only 125 of 128 were faithfully bound, because three reports substituted an incorrect premise. In the gate on the right, the two cells reached 14 of 16 and 15 of 16, and each cell needed 16 of 16. Both interface formats therefore failed the prespecified gate.

Optional appendix. About 37 seconds if used.

Sources: reports/EXPERIMENTS.md#interface-first;reports/EXPERIMENTS.md#interface-followup;docs/TERMINOLOGY.md

## 16

In our counting and scheduling calibration, GPT-6.1-Sol scored 12 out of 12, and Opus 5.5 scored 8 out of 12. The left chart shows that Opus 5.5 got 2 of 6 on counting and 6 of 6 on scheduling. The middle chart shows that GPT-6.1-Sol used 41,028 output tokens, compared with 12,309 for Opus 5.5. The gate required both correct and incorrect initial answers. Since GPT-6.1-Sol had zero initially incorrect answers, we did not run the main expert-intervention trial.

Optional appendix. About 37 seconds if used.

Sources: reports/EXPERIMENTS.md#reasoning-calibration;docs/TERMINOLOGY.md

## 17

This board sorts the remaining work into four columns. The source-family checks, retrieval, and CPU audits only prepared the data, and they produced zero validation admissions and no training. We never adopted the sample checker. The historical recovery simply verified existing artifacts and generated nothing new. Looking ahead, held-out confirmation, the 240-question calibration, SFT, and both main and oracle reasoning all remain unrun.

Optional appendix. About 30 seconds if used.

Sources: reports/EXPERIMENTS.md#firewall-validation;reports/EXPERIMENTS.md#recovery-only;docs/TERMINOLOGY.md

## 18

We have 5,096 logical rows, which consist of 4,032 generated planned outputs plus 1,064 reused rows. Six diagnostics bring the number of new calls to 4,038. The bars on the right show available reviewer reports: 625 of 672 for 2B, 668 of 672 for 9B, and 661 of 672 for 27B. We computed 60 unadjusted descriptive question-bootstrap contrasts. The H100 job for the 27B reviewer took 14 minutes and 38 seconds, and prior cancelled or debug runs are retained.

Optional appendix. About 37 seconds if used.

Sources: reports/reviewer-size/analysis-A7e7e-v1.json;reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md
