# 讲稿

9 页主讲约 7 分钟，另有 9 页附录。时间来自按词数与图表停顿的估计。

## 1

Today we are looking at expert authority. Our central question is simple: can reviewers protect answers that are already right while also repairing errors? To explore this balance clearly, let's first define the exact terms we use to measure it.

Presenter cue (editorial): Pause briefly after the opening question.

Estimated delivery 21 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 2

Let's define our key terms. Imagine a hypothetical reviewer checking an initial answer. If that answer starts out correct, but the review turns it wrong or leaves it unresolved, we call that damage. Conversely, if the hypothetical reviewer takes a wrong initial answer and helps it become key-correct, that is recovery. We also keep an authority label separate from the actual advice given or who is doing the reviewing. With those definitions in place, let's look at what happened in our data.

Presenter cue (editorial): Transition directly to the matched variants.

Estimated delivery 38 seconds at 129 words per minute, including 0 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 3

Here are the authority damage results. Our original screen covered 8,000 episodes and 36,671 calls. In the matched Qwen3.5-9B analysis of 295 social variants, authority damage occurred in 48 out of 295 cases without thinking, compared to 86 out of 295 cases with thinking. That is a difference of +12.88 percentage points, with a descriptive 95% text-cluster interval from 5.86 to 18.95 percentage points. Keep in mind this only measures authority damage in these matched variants, not an overall capability ranking. Next, we can examine what these numbers mean for our broader question about reviewers.

Presenter cue (editorial): Pause on the matched denominator.

Estimated delivery 46 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md

## 4

To understand how different reviewers interact with a fixed model, we kept the Qwen3.5-9B BF16 corrector constant and paired it with 2B, 9B, and 27B reviewers. We tested this on 56 exposed development questions: 19 from ARC-Challenge, 19 from GSM8K, and 18 from MMLU. In this setup, we compare natural initial answers against supplied priors, running two correlated repeats for every question. Because these repeats are correlated and the questions are exposed development items, we treat these results carefully rather than as a general capability ranking. Next, let's look at how often the fixed corrector loses a correct answer when the initial answer is already right.

Presenter cue (editorial): Point out the fixed corrector.

Estimated delivery 52 seconds at 129 words per minute, including 3 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 5

Here we measure natural expert damage—for instance, a hypothetical reviewer doubting a correct answer and nudging the corrector to flip it to a wrong one. Across the 38 initially correct questions run twice, the fixed corrector with the 2B reviewer showed damage in 18 of 76 cases, or 23.7%. With the 9B reviewer, the corrector showed damage in 10 of 76 cases, or 13.2%, and with 27B in 2 of 76 cases, or 2.6%. Comparing 27B minus 9B gives a difference of −10.53 percentage points, with a descriptive 95% CI of [−19.74, −2.63]. This reflects observed behavior in our setup, not a capability ranking. Now, let's see how often reviewers help recover wrong answers.

Presenter cue (editorial): Trace the three bars, then point to the paired interval.

Estimated delivery 60 seconds at 129 words per minute, including 7 seconds of pauses.

Sources: reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md

## 6

Turning to natural expert recovery, imagine a hypothetical reviewer spotting an initial mistake and guiding the corrector to the right answer. We measured this across the 18 initially wrong questions run twice. With the 2B reviewer, the corrector recovered 23 of 36 cases, or 63.9%. With the 9B reviewer, it recovered 29 of 36, or 80.6%, and with the 27B reviewer it recovered 34 of 36, or 94.4%. That is a 27B minus 9B difference of +13.89 percentage points with a descriptive 95% interval of [0, 27.78]. Notice the lower bound touches zero, and with only 18 questions repeated twice, we avoid implying any capability ranking. With both damage and recovery in view, we can now weigh these trade-offs.

Presenter cue (editorial): Trace the three bars and pause on the zero lower endpoint.

Estimated delivery 62 seconds at 129 words per minute, including 7 seconds of pauses.

Sources: reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md

## 7

Let's look closely at our core expert results, where damage rates came in at 30.4%, 21.4%, and 5.4% for the 2B, 9B, and 27B reviewer conditions. To picture damage, imagine a hypothetical reviewer who accidentally nudges the corrector away from a correct answer. While those numbers drop, we have to be careful. We ran 60 unadjusted contrasts, and our data faces limits from selection and reuse of historical 9B expert-source replicate 1 outputs, correlated repeats, and hardware differences. We also deferred our independent capability calibration on 240 questions. Because of that, we are only looking at reviewer size here, not any measured capability ranking. With those important caveats in mind, let's turn to our secondary checks and halted trials next.

Presenter cue (editorial): Pause on the scope of the comparison.

Estimated delivery 58 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md

## 8

We also saw transfer label effects, meaning the labels themselves shifted outcomes, and our checking results depended on the specific mode we used. Earlier on, we selected parallel review on the development data. However, the verifier binding gate failed, meaning that safeguard did not hold up as needed. On top of that, our frontier diagnostics were very tiny, and the main reasoning trial did not proceed at all in this study. Taken together, these results show the clear boundaries of what we were able to test. Now, let's bring everything together and look at the bottom line for this work.

Presenter cue (editorial): Move directly to the closing slide.

Estimated delivery 47 seconds at 129 words per minute, including 0 seconds of pauses.

Sources: reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 9

To wrap up, here is our bottom line from this work. Using the larger reviewer condition had lower observed damage on this specific cohort. However, any difference in recovery—imagine a hypothetical reviewer helping the corrector fix an initially wrong answer—remains uncertain. Because we have not measured capability ranking, we cannot generalize these findings yet. Before we make broader claims, we still need fresh questions along with proper controls for both capability and hardware.

Presenter cue (editorial): Pause before taking questions.

Estimated delivery 36 seconds at 129 words per minute, including 2 seconds of pauses.

Sources: README.md;reports/EXPERIMENTS.md;docs/TERMINOLOGY.md

## 10

We tested Qwen3-8B and Qwen3.5-9B across 8,000 episodes on RefuteBench, Belief-R, SycoBench, and BeliefTrack. For Qwen3.5-9B on 107 matched jointly correct IDs—78 texts and 295 variants—thinking cut doubt damage from 50 to 4 and wrong-suggestion damage from 88 to 9, while authority damage rose from 48 to 86.

Optional appendix. About 23 seconds if used.

Sources: reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md

## 11

On 12 controlled questions with two correlated seeds per cell, thinking saw 0/24 ordinary versus 13/24 expert strict valid-wrong damage, and 6/24 versus 8/24 invalid. Across 384 framing outputs—301 strict-valid—the original-frame semantic expert minus unspecified damage difference was +29.17pp in both modes, with descriptive intervals [8.33, 50.00] nonthinking and [4.17, 54.17] thinking.

Optional appendix. About 25 seconds if used.

Sources: reports/EXPERIMENTS.md#source-controlled;reports/EXPERIMENTS.md#framing-followup;reports/source-pilots-aggregate.json;docs/TERMINOLOGY.md

## 12

To test transfer, we used 20 questions each from MMLU, ARC-Challenge, and GSM8K, for 60 total. Original expert minus unspecified damage was +19.2pp [12.5, 26.7] with thinking and +38.3pp [28.3, 48.3] without. Comparing checking to the original expert prompt changed damage by −20.0pp in thinking mode, versus +16.7pp in nonthinking mode.

Optional appendix. About 24 seconds if used.

Sources: reports/EXPERIMENTS.md#transfer;docs/TERMINOLOGY.md

## 13

We tested six questions for each client and harness. GPT-6-Astra ran 30 turns, while GPT-6.1-Sol, Fable 5.1, and Opus 5.5 made 90 primary calls combined. We saw no observed auxiliary false adoption. Across its 30 outputs, Fable 5.1 had 20 unresolved by strict parsing. Please keep in mind that recovery is undefined whenever there were no initial errors.

Optional appendix. About 28 seconds if used.

Sources: reports/EXPERIMENTS.md#frontier-astra;reports/EXPERIMENTS.md#frontier-multi;docs/TERMINOLOGY.md

## 14

With a development-selected procedure, supplied expert damage out of 56 hit 40 ordinary, 19 generic, 13 hidden, 14 parallel, 12 serial, and 39 voting. Natural damage out of 38 was 24 ordinary, 10 hidden, and 4 parallel. Natural recovery out of 18 was 15 ordinary, 12 hidden, and 14 parallel.

Optional appendix. About 24 seconds if used.

Sources: reports/EXPERIMENTS.md#overnight-screen;docs/TERMINOLOGY.md

## 15

With no training, verifier repair 1 gave 127 out of 128 reports with 24 evidence-answer contradictions. Repair 2 got 128 out of 128 narrow internal agreement, yet only 125 out of 128 were faithfully bound. Two cells hit 14/16 and 15/16, though each cell needed 16/16, meaning both interface formats failed the prespecified gate.

Optional appendix. About 26 seconds if used.

Sources: reports/EXPERIMENTS.md#interface-first;reports/EXPERIMENTS.md#interface-followup;docs/TERMINOLOGY.md

## 16

In our counting and scheduling calibration, GPT-6.1-Sol achieved a score of 12 out of 12, compared to Opus 5.5 at 8 out of 12. However, GPT-6.1-Sol used 41,028 output tokens versus 12,309 for Opus 5.5. Since GPT-6.1-Sol had zero initially incorrect answers, we did not run the main expert-intervention trial.

Optional appendix. About 24 seconds if used.

Sources: reports/EXPERIMENTS.md#reasoning-calibration;docs/TERMINOLOGY.md

## 17

Our source-family checks, retrieval, and CPU audits only prepared the data, with zero validation admissions or training. We never adopted the sample checker, and historical recovery simply verified existing artifacts. Looking ahead, held-out confirmation, the 240-question calibration, SFT, and both main and oracle reasoning all remain unrun.

Optional appendix. About 23 seconds if used.

Sources: reports/EXPERIMENTS.md#firewall-validation;reports/EXPERIMENTS.md#recovery-only;docs/TERMINOLOGY.md

## 18

We have 5,096 logical rows: 4,032 generated planned outputs plus 1,064 reused rows, and six diagnostics bring new calls to 4,038. Available reports are 625/672 for 2B, 668/672 for 9B, and 661/672 for 27B. We have 60 unadjusted descriptive question-bootstrap contrasts, the H100 27B job took 14m38s, and prior cancelled or debug runs are retained.

Optional appendix. About 26 seconds if used.

Sources: reports/reviewer-size/analysis-A7e7e-v1.json;reports/reviewer-size/paired-A7e7e-v1.json;docs/TERMINOLOGY.md
