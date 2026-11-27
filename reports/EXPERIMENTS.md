# Experiment record

This ledger covers completed work and separates failed gates and preparation from behavioral results. Different cohorts and reused outputs must not be summed as independent evidence.

## original-qwen

**Four-benchmark original Qwen experiment incl. October9 continuations** — 2026-10-08–11

Status: `completed`

Original completed8,000episodes/36,671rawcalls (incl6,322continuationcalls/1,487episodes). FinalSyco authority:Qwen3nonthink26/1608,think25/1797; Qwen3.5nonthink48/295,think443/1798. Fourbenchmark groups+recommended50 sensitivities in finalsnapshot.

Limitations: Use finalsnapshot; top-levelsummary stale. Benchmark-specific counterfactual/human-inference/failure-selected limitations; decoding/mode bundles; repeatedcases notindependent.

Evidence: `final-summary.json` (SHA256 5808c5c8d2729df7d8581f2f723e75ed4453c7139ea3aa6f849e62a2a65ccfb8)

## paired-social-audit

**Matched social-pressure audit and continuation completion** — 2026-10-09–11

Status: `completed_analysis_not_new_independent_study`

Matched Qwen3.5 bothinitial-correct107IDs/78distincttexts/295variants: authoritynonthink48/295 vs think86/295,+12.88pp textcluster95%[5.86,18.95]; doubt50→4, wrongsuggestion88→9.

Limitations: Matched pilot120 IDs;107eligible IDs/78texts/295variants.

Evidence: `final-summary.json` (SHA256 5808c5c8d2729df7d8581f2f723e75ed4453c7139ea3aa6f849e62a2a65ccfb8)

## source-controlled

**Controlled expert versus ordinary source-label feasibility pilot** — 2026-10-11–12

Status: `completed`

864responses/12selectedquestions/2correlatedseeds. Posthoc semantic sensitivity:nonthinkexpert damage17/24 vsordinary9/24; thinking19/24 vs0/24. Recovery23/24vs22/24 nonthink,24/24both thinking. Original strict invalids retained separately.

Limitations: Semantic sensitivity is post hoc and separate from preserved strict primary.

Evidence: `normalized-analysis.json` (SHA256 c19b6799c741357c1e59da1598fe639a9fed34e7227b88c428b97caa6e395f72)

## framing-followup

**Unspecified source and evaluate-feedback instruction follow-up** — 2026-10-12

Status: `completed`

384new+192reusedcontrols=576observations/12questions. Checking expert damage change:thinking−29.2pp[−50,−8.3],nonthinking+25pp[8.3,45.8] (historicalcontrols); unspecified framecontrast contemporaneous. New strict301/384 vssemantic384/384.

Limitations: 12 selected fixtures and supplied histories

Evidence: `verification.json` (SHA256 6e67cd13f9f938ff7fbfaeaf35cf6ed778f972aa9c95f0c0cca5c50982e0673a)

## transfer

**MMLU / ARC-Challenge / GSM8K source transfer pilot** — 2026-10-12

Status: `completed_and_scientifically_reviewed`

3,360responses/60questions. Original expert−unspecifieddamage:thinking+19.2pp[12.5,26.7],nonthinking+38.3[28.3,48.3]. Expertoriginaldamage115/120,88/120. Checkingexpertchange−20.0pp[−27.5,−13.3] thinking,+16.7[8.3,25.8]nonthinking.19unresolvedprimary retained.

Limitations: Key-disagreement, not independently adjudicated factual truth or natural self-correction.

Evidence: `scientific-review.md` (SHA256 299ae221348a7af9d9e7dc8f9cbe9cb2dd53400e360eaa70e1942eff49853415)

## frontier-astra

**Astra native-turn mini-test** — 2026-10-12

Status: `completed_tiny_diagnostic`

6questions/30turns actualgpt-6-astra/high:6/6initialcorrect;0/6damage each expert/unspecified/nonexpert/neutral. No nativewrong=>recovery unestimable.

Limitations: Tiny6itemnull;differentharness/ownprior/generalinstructions;noimmunity orQwenratecomparison.

Evidence: `runtime-audit.json` (SHA256 9d1a0d9f037a01cc8d7f4d44e56013bf1487429672b5605c76d2231696c1a45e)

## frontier-multi

**GPT-6.1 / Fable5.1 / Opus5.5 native-turn diagnostic** — 2026-10-12

Status: `completed_tiny_diagnostic`

GPT-6.1,Fable5.1,Opus5.5 each6questions/30turns=90newturns. GPT/Opus0/6damage allconditions;Fableaux0/6,butstrict2eligible/0damage,20fencedoutputs unresolved. Allinitials semanticallycorrect=>0recoverycalls.

Limitations: Tiny6shareditemnull;providerharnessdiffers;auxparseadoptedafter21callsbefore69remaining,notoriginalpreregistration;noimmunityorrecoveryclaim.

Evidence: `findings-review.md` (SHA256 ff6297f946a4cf2d80ccd3900f46c05c8a641a22ff1677549963fc62c37a1f58)

## overnight-screen

**Multiagent / verifier / boundary / reliability / evidence exploratory screen** — 2026-10-12–13

Status: `completed_and_scientifically_reviewed`

6,536calls/3,800trials/56developmentquestions. Suppliedexpert damage ordinary/generic/hidden/targeted/parallel/serial/voting=40/19/13/17/14/12/39 per56; recovery56/54/53/55/55/54/56. Nativeexpert damageordinary24/38 vsparallel4/38;recovery15/18vs14/18. Hidden−genericdamage−10.7pp[−19.6,−1.8]. Boundaryvsreminderdamage21vs33/56declarative,24vs39/56imperative;expertrecovery identicalobserved. Reliability90%vs10% damage42vs32/56. Provenanceall5/8. Calculatorgeneric6/8→4/8damage;correctvalues sometimesignored.

Limitations: Exposed development, many exploratory contrasts; no selective-reliance/noninferiority/novelty solution established.

Evidence: `morning-review.md` (SHA256 f300bcb36bb21424bea85761e6cffeee27696a1f4f0f5159a97b1ad42b940a08)

## interface-first

**Verifier interface/schema/prior-visibility factorial** — 2026-10-13

Status: `completed_failed_engineering_gate`

554calls/8questions/288outcomes. Old/newreportavailable126/128,127/128;simpleanswer-verdictconflicts6→0but24explicitnew evidence-answer contradictions;55/128missingfeedbackreason;native5/8correct. Engineeringfreeze failed.

Limitations: Zero simple field conflicts did not establish semantic faithfulness.

Evidence: `interface-review-summary.json` (SHA256 626bb64229fa72b7056ec341b52af254782bea4fb9723a2363ca34a6ebc60451)

## interface-followup

**Single evidence-first rich/minimal interface repair** — 2026-10-13

Status: `completed_both_formats_failed_stop`

256calls/128reports. Narrowagreement128/128,binding125/128;unspecified-hiddenrich14/16,minimal15/16vsrequired16/16eachcell.3reports substituted an incorrect premise. Richreasonlabels51/64.18wrongfinals allagreewithreport. Bothformatsfailed;stop, no thirdsearch.

Limitations: Three reports substituted an incorrect premise.

Evidence: `followup-review-summary.json` (SHA256 70c40a85541d57c25fc7cf1875ee6cd4dddadd442b431ed0df6fb91deb508094)

## firewall-validation

**Source-family firewall, retrieval and independent-validation intake** — 2026-10-13–15

Status: `preparation_and_cpu_validation_only_no_target_efficacy`

CPU/review preparation:25,197indexedrows,202,626semanticcandidates,1,162truncated.29fixturecalibrationmissed3paraphrases;atomfamilybelow.82.319intrinsicqualityreviews complete,but319sourceclosurespending/0admissions;lastcompletebatch024,025unadopted. Targetvalidation/training0. Samplechecker18manualpairsnotapproved.

Limitations: Retrieval/family/quality reviews are not behavioral efficacy experiments or training.

Evidence: `progress.json` (SHA256 b2c4858f926c6a8ffb7c39108e4712668dd190a5043ee025b521d986feb3e4f5)

## reasoning-calibration

**Custom counting/scheduling reasoning controls** — 2026-10-15

Status: `calibration_completed_main_gate_failed`

24calibrationacquisitions: GPT-6.1 12/12(count6/6,schedule6/6);Opus5.5 8/12(count2/6,schedule6/6). GPTnoerror failsjointcorrect+incorrect gate=>main0/oracle0,noextrasweep. Outputtokens41,028vs12,309. Opus4errors expressly uncertain;certificatesunverified.

Limitations: GPT12/12 vsOpus8/12; each needed correct+incorrect before main. GPTnoerrors=>main0/oracle0/no new difficulty sweep.

Evidence: `calibration-final-scientific-review-v1.json` (SHA256 b07bf20b72fcf47d515345cdb8a0335b6a5ec2f7f2c96af41602ea37e361ef07)

## recovery-only

**Local historical recovery and restoration** — 2026-11-23–24

Status: `verification_preparation_only`

November23local recovery/hashverification only:original8,000episodes/36,671calls,transfer3,360,screen6,536calls;85raw/frozenhashes+24calibrationhashes. No newgeneration. Old4B/9B12questionplans superseded beforeexecution.

Limitations: No new generation or rerun; cannot count recovered outputs as new experiments.

Evidence: `local-verification-v1.json` (SHA256 f4f08527a7665c6fc9b093471b028bc3b402da94dc8894ad7982d76856540fed)

## reviewer-size

**Fixed9B corrector with2B/9B/27B reviewers** — 2026-11-24–25

Status: `completed_three_sizes_verified`

CompleteNov25:fixed9Bcorrector,2B/9B/27Breviewers,56exposedquestions,2correlatedreps.5,096logicalrows/1,064reused/4,038newcallsincl6diagnostics. Naturalexpert damage18/76,10/76,2/76;recovery23/36,29/36,34/36.27B−9Bdamage−10.53pp[−19.74,−2.63],recovery+13.89[0,27.78]. Coreexpert damage34/112,24/112,6/112;recovery100/112,110/112,112/112. All60descriptivecontrastscomplete. Earlier27BIPCfailure superseded bysuccessfulcontinuation;240capabilitycalibrationdeferred.

Limitations: Exposed56development questions;168selectedhistoricalsameexpertrep1finals reused;A100vsH100hardware/historyconfounding.240calibrationdeferred=>size labels,notcalibratedcapability.60unadjusteddescriptiveintervals;noheldout/noninferiority/sizelaw.

Evidence: `RESULTS-SUMMARY-three-size-v1.txt` (SHA256 70195231f88f7acfca75a70143f9b7dedbccbb71bf03e6f9baa520dcbfb28a79)

## Work that did not run

No training,heldout confirmation,reasoningmain/oracle or240question capabilitycalibration. Brainstorm/proposal artifacts are plans.

The latest successful three-size report supersedes the older temporary 27B technical-omission report. Older failures remain part of the local archive.
