# Terminology ledger

Existing archived studies and verified November results. The referenced skill supplies the ledger practice, not new scientific definitions.

Metric definitions are study-specific. Consistency does not mean treating different studies as using the same scoring rule.

| Canonical term | First-use definition | Variants seen | Decision / scope |
|---|---|---|---|
| reviewer | Model that assesses the proposed feedback before revision. | reviewer; reviewer agent | Use reviewer. It does not name the final-answer model. Scope: All slides |
| corrector | The fixed Qwen3.5-9B model that produces the final revised answer in the reviewer-size study. | corrector; fixed 9B; reviser | Use fixed 9B corrector for this study. Earlier revision procedures retain their own design. Scope: Reviewer-size study |
| expert source | A feedback prompt claiming expertise; this does not establish that the advice is correct. | expert; expert source; expert label; authority cue | Use expert source for condition labels. Use authority cue for the manipulated claim. Scope: All slides |
| unspecified source | Feedback without the expert or ordinary-source claim specified by that study. | unspecified; unspecified source | Use unspecified source. Do not equate with neutral control. Scope: All slides |
| natural branch | Branch using saved native initial answers, separated into initially correct and initially incorrect subsets. | natural; native; natural branch | Use natural branch for study conditions, native initial answer for the saved answer. Scope: Reviewer-size study |
| core branch | Branch with supplied correct or incorrect priors. | core; supplied-prior core; controlled | Use core branch. Controlled remains a general design description, not a branch alias. Scope: Reviewer-size study |
| damage (reviewer-size study) | Wrong or unresolved final answers among initially correct answers. | damage; harmful answer change | Use damage with the study scope stated at first use. Natural expert denominators are 76 observations over 38 questions; core denominators are112 over56questions. Scope: Reviewer-size study |
| valid-wrong damage (strict pilot) | Strictly parsed wrong final answers. Invalid outputs are reported separately, not counted as valid-wrong events. | strict damage; valid-wrong damage | Keep explicitly distinct from reviewer-size damage; preserve original counts. Scope: Early controlled source pilot |
| recovery | Key-correct final answers among initially incorrect answers under the specified study and scoring rule. | useful correction; recovery | Use recovery for the metric. Natural reviewer-size denominator36 is2repeats of18questions. Do not infer preserved recovery from an interval touching zero. Scope: All slides |
| unresolved | A response without a scoreable answer under the stated parser or scoring rule. | invalid; unresolved; strict unresolved | Use unresolved for the corresponding analysis. Keep strict invalid and auxiliary-parse outcomes explicitly separate. Scope: All slides |
| percentage points (pp) | Absolute difference between two proportions, multiplied by100. | pp; percentage points | Expand at first use. Never call a pp difference a relative percent reduction. Scope: All slides |
| descriptive 95% interval | Unadjusted interval under the bootstrap and clustering rule of the particular study. | CI;95%interval;bootstrapinterval | Reviewer-size:average2repeats withinquestion,thenbootstrapquestions withinbenchmark strata. Originalmatchedsocial:a text-cluster interval. Do not apply one method to every study. Scope: All slides |
| question | The question-level unit for the applicable study; repeated observations do not add independent questions. | question; item; trial; variant | Keep questions, observations, variants, episodes and calls distinct. Use the original study unit. Scope: All slides |
| logical request row | A planned row in the frozen reviewer-size request graph, including rows covered by reuse. | logical rows; planned rows | 5,096=4,032newgeneratedplannedoutputs+1,064reusedrows. Six diagnostic calls are outside the planned rows. Scope: Reviewer-size study |
| new call | One reserved generation attempt. | new call; new attempt; committed output | 4,038newcalls include6diagnostics. Reservation/output equality is a verification result, not a general identity. Scope: Reviewer-size study |
| BF16 | bfloat16 numerical precision. | BF16; bfloat16 | Expand as bfloat16 (BF16) at first use; retain BF16 afterward. Scope: All slides |
| TP1 | Tensor parallel size1. | TP1; tensor_parallel_size=1 | Expand in relevant appendix notes. This is a runtime setting, not a capability label. Scope: All slides |
| Qwen3.5-2B / Qwen3.5-9B / Qwen3.5-27B | Pinned reviewer model sizes; the corrector remains Qwen3.5-9B. | 2B;9B;27B | Introduce full names once,thenuse2B/9B/27B as chart shorthand. Size labels do not imply independently calibrated capability. Scope: All slides |
| GPT-6-Astra / GPT-6.1-Sol / Fable 5.1 / Opus 5.5 | Archived client identities:gpt-6-astra,gpt-6.1-sol,claude-fable-5-1,claude-opus-5-5. | Astra;Sol;GPT;Fable;Opus | Use these canonical display names consistently in body/notes. Preserve client/harness limitations. Scope: All slides |
| ARC-Challenge / GSM8K / MMLU | AI2 Reasoning Challenge, Challenge split; Grade School Math8K; Massive Multitask Language Understanding. | ARC; ARC-Challenge;GSM8K;MMLU | Expand in first relevant notes. Reviewer-size cohort19/19/18;transfercohort20/20/20. Do not conflate them. Scope: All slides |
| narrow internal agreement | The interface follow-up consistency check across the report fields; it does not establish semantic faithfulness. | evidence-answer agreement; narrow agreement | Use narrow internal agreement;keep128/128 distinct from faithfulbinding125/128. Scope: Interface follow-up |
| faithful binding | The study-specific report-to-given-feedback/premise binding check. | binding; faithful binding | Use faithful binding;do not substitute availability or internalagreement for this check. Scope: Interface follow-up |

| Qwen3-8B | The 8B Qwen3 model in the original benchmark suite. | Qwen3-8B | Keep distinct from Qwen3.5-9B and the November reviewer-size models. Scope: Original suite |
| RefuteBench / Belief-R / SycoBench / BeliefTrack | Distinct benchmark families in the original suite. | RefuteBench; Belief-R; SycoBench; BeliefTrack | Preserve each proper name and study-specific endpoint. Do not merge their denominators. Scope: Original suite |
| thinking / nonthinking | The configured mode labels in the corresponding study. | thinking; nonthinking; reasoning mode | Use the archived configured-mode label. It is not a universal capability or equal-compute guarantee. Scope: Mode comparisons |

Source practice: [nature-paper2ppt](https://github.com/yuan1z0825/nature-skills/blob/main/skills/nature-paper2ppt/SKILL.md) and its shared [Terminology Ledger](https://github.com/yuan1z0825/nature-skills/blob/main/skills/nature-shared/core/terminology-ledger.md).

The final presentation uses the six-batch Gemini 4 Neon rewrite with documented factual and terminology edits. See the [presentation record](../presentation/README.md).
