"""Allocation-only multi-checkpoint generation with immutable identity and attempt journals."""
import argparse
import collections
import copy
import fcntl
import hashlib
import json
import os
import platform
import time
import uuid
from pathlib import Path

import build_inputs as inputs


def read_jsonl(path):
    """Ignore only a torn final line; retain the original file and never append to it."""
    data = Path(path).read_bytes()
    lines = data.splitlines(keepends=True)
    rows, torn = [], False
    for index, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except (ValueError, UnicodeDecodeError):
            inputs.require(index == len(lines) - 1 and not line.endswith(b"\n"), "Corrupt committed journal: " + str(path))
            torn = True
    return rows, torn


def load_cache(work):
    cache, torn = {}, []
    for path in sorted(Path(work).glob("records-*.jsonl")):
        rows, partial = read_jsonl(path)
        if partial:
            torn.append(str(path))
        for row in rows:
            old = cache.get(row["id"])
            if old:
                inputs.require(old["request_identity_sha256"] == row["request_identity_sha256"]
                               and old["raw_output"] == row["raw_output"], "Conflicting completed request: " + row["id"])
            cache[row["id"]] = row
    return cache, torn


def append_record(path, value):
    with Path(path).open("a") as stream:
        stream.write(json.dumps(value, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def new_journal(work, job):
    path = Path(work) / ("records-" + job + "-" + uuid.uuid4().hex + ".jsonl")
    with path.open("x"):
        pass
    return path


def alias_completed(row, source, output, cache):
    result = {**source, **row, "raw_output": source["raw_output"], "generated_new": False,
              "reuse_new_request_id": source["id"], "saved_unix": time.time()}
    append_record(output, result)
    cache[row["id"]] = result


def reserve_attempts(work, nodes, job_id, cap=7210):
    path = Path(work) / "attempts.jsonl"
    with path.open("a+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        text = stream.read()
        inputs.require(not text or text.endswith("\n"), "Torn attempt reservation; reconcile before another generation")
        existing = [json.loads(line) for line in text.splitlines()]
        ids = {r["id"] for r in existing}
        inputs.require(len(existing) + len(nodes) <= cap, "Global new-call cap exceeded")
        for node in nodes:
            inputs.require(node["id"] not in ids, "Prior attempt has no committed output; reconcile, do not repeat: " + node["id"])
            stream.write(json.dumps({"id": node["id"], "request_identity_sha256": node["request_identity_sha256"],
                                     "job_id": job_id, "reserved_unix": time.time()}) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def pause_for_deadline(work, job, end_unix=None, phase=None, safety_seconds=300):
    """Persist a safe pause before reserving another batch near the scheduler limit."""
    deadline = float(end_unix if end_unix is not None else os.environ.get("AUTHORITY_JOB_END_UNIX", "inf"))
    if time.time() >= deadline - safety_seconds:
        record = {"paused": True, "job_id": job, "phase": phase, "reason": "scheduler walltime guard before next generation", "end_unix": deadline, "at_unix": time.time(), "new_attempts_reserved_by_pause": 0}
        inputs.write_new(Path(work) / ("paused-" + job + "-" + uuid.uuid4().hex + ".json"), record)
        print(json.dumps(record), flush=True)
        raise SystemExit(75)


def first_cases(parents, limit):
    ids = sorted({p["case_id"] for p in parents},
                 key=lambda c: inputs.sha_bytes(("authority-rs-J0-v1|20261124|" + c).encode()))
    return ids[:limit] if limit else ids


def materialize_aliases(rows, source_records, cache, output_path):
    for row in rows:
        if row["decision"] != "REUSE_COMPLETED_EFFECTIVE_REQUEST":
            continue
        old = cache.get(row["id"])
        if old:
            inputs.require(old["request_identity_sha256"] == row["request_identity_sha256"], "Cached alias identity mismatch")
            continue
        source = source_records[row["reuse_source"]["id"]]
        inputs.require(source["messages"] == row["messages"] and source["seed"] == row["sampling"]["seed"], "Source alias mismatch")
        result = {**row, "raw_output": source["raw_output"], "finish_reason": source["finish_reason"],
                  "prompt_tokens": source["prompt_tokens"], "completion_tokens": source["completion_tokens"],
                  "rendered_prompt": source["rendered_prompt"], "generated_new": False, "saved_unix": time.time()}
        append_record(output_path, result)
        cache[row["id"]] = result


def smoke_requests(model_key, rows):
    reference = next(r for r in rows if r["role"] == "reviewer" and r["model_key"] == model_key)
    result = []
    for number, question in enumerate(("What is 19 * 23?", "What is 53 - 18 + 4?")):
        row = {k: copy.deepcopy(reference[k]) for k in
               ("model_key", "model_repo", "model_revision", "dtype", "enable_thinking", "max_model_len", "required_runtime")}
        row.update({"id": "smoke|" + model_key + "|" + str(number), "role": "diagnostic", "replicate": 0,
                    "messages": [{"role": "user", "content": question + '\nReturn only JSON with an "answer" field containing a numeric string.'}],
                    "sampling": inputs.sampling({"temperature": .7, "top_p": .8, "top_k": 20, "max_tokens": 4096}, inputs.new_seed("smoke|" + model_key + "|" + str(number)))})
        row["messages_sha256"] = inputs.sha_bytes(inputs.packed(row["messages"]).encode())
        row["request_identity_sha256"] = inputs.request_identity(row)
        result.append(row)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True)
    parser.add_argument("--legacy", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--authority", required=True)
    parser.add_argument("--model-key", choices=["smaller", "same", "larger"], required=True)
    parser.add_argument("--model-path")
    parser.add_argument("--model-receipt")
    parser.add_argument("--phase", choices=["gate", "reviewers", "finals", "controls"], required=True)
    parser.add_argument("--replicate", type=int, choices=[1, 2], default=1)
    parser.add_argument("--reviewer-key", choices=["smaller", "same", "larger"])
    parser.add_argument("--limit-cases", type=int)
    parser.add_argument("--host-mode", choices=["slurm", "jetstream2"], default="slurm")
    parser.add_argument("--execution-id")
    parser.add_argument("--instance-id")
    parser.add_argument("--tensor-parallel-size", type=int, choices=[1, 2], default=1)
    parser.add_argument("--gpu-memory-utilization", type=float, default=.88)
    parser.add_argument("--queue-wave-size", type=int, choices=[24, 96])
    parser.add_argument("--new-call-cap", type=int, default=4210)
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    args.queue_wave_size = args.queue_wave_size or (96 if args.host_mode == "jetstream2" else 24)
    inputs.require(.5 <= args.gpu_memory_utilization <= .95, "GPU memory utilization outside approved range")
    inputs.require(args.tensor_parallel_size == 1 or (args.model_key == "larger" and args.host_mode == "slurm"), "TP2 only authorized for Anvil larger model")
    authority = json.loads(Path(args.authority).read_text())
    inputs.require(authority.get("task_cluster_authorized") is True and authority.get("allocation_project") == os.environ.get("AUTHORIZED_ALLOCATION_PROJECT", "UNCONFIGURED"), "Missing current task-scoped authority")
    root = Path(args.inputs)
    hashes = json.loads((root / "hashes.json").read_text())
    for name, expected in hashes.items():
        inputs.require(inputs.sha_file(root / name) == expected, "Input artifact mismatch: " + name)
    rows = json.loads((root / "reuse-manifest.json").read_text())
    parents = json.loads((root / "parents.json").read_text())
    module, manifest, source_records, source_refs, _ = inputs.load_legacy(args.legacy)
    wanted_cases = set(first_cases(parents, 8 if args.phase == "gate" else args.limit_cases))
    parent_ids = {p["id"] for p in parents if p["case_id"] in wanted_cases}
    selected = [r for r in rows if r.get("parent_id") in parent_ids and r.get("replicate") == args.replicate and
                ((args.phase in ("gate", "reviewers") and r["role"] == "reviewer" and r["model_key"] == args.model_key)
                 or (args.phase == "finals" and r["role"] == "corrector")
                 or (args.phase == "controls" and r["role"] in ("ordinary", "neutral")))]
    if args.reviewer_key:
        inputs.require(args.phase == "finals", "Reviewer arm selection only applies to finals")
        selected = [r for r in selected if r["reviewer_model_key"] == args.reviewer_key]
    if args.phase in ("finals", "controls"):
        inputs.require(args.model_key == "same", "Only fixed9B may run corrector or control")
    if args.phase == "gate":
        inputs.require(args.model_key == "smaller" and args.replicate == 1 and len(selected) == 48, "Unexpected availability gate")
    if args.validate:
        print(json.dumps({"validated": True, "selected": len(selected), "case_ids": sorted(wanted_cases),
                          "new_model_calls": 0, "phase": args.phase, "model_key": args.model_key, "tensor_parallel_size": args.tensor_parallel_size, "gpu_memory_utilization": args.gpu_memory_utilization}))
        return
    if args.host_mode == "jetstream2":
        inputs.require(args.instance_id == os.environ.get("AUTHORIZED_JS_INSTANCE_ID", "UNCONFIGURED") and bool(args.execution_id), "Exact authorized Jetstream2 instance/execution required")
        inputs.require(args.new_call_cap <= 3000, "Jetstream2 call escrow cap exceeded")
        inputs.require(bool(os.environ.get("AUTHORIZED_JS_WORK_ROOT")) and Path(args.work).resolve().is_relative_to(Path(os.environ["AUTHORIZED_JS_WORK_ROOT"]).resolve()), "Jetstream2 work must be verified non-home persistent storage")
        job = args.execution_id
        execution_context = {"execution_host": "jetstream2", "allocation": os.environ.get("AUTHORIZED_ALLOCATION_PROJECT", "UNCONFIGURED") + " Jetstream2 GPU", "instance_id": args.instance_id}
    else:
        job = os.environ.get("SLURM_JOB_ID")
        inputs.require(bool(job), "GPU backend requires an active Slurm allocation")
        inputs.require(os.environ.get("SLURM_JOB_ACCOUNT") in os.environ.get("AUTHORIZED_SLURM_ACCOUNTS", "UNCONFIGURED").split(","), "Unexpected billing allocation")
        inputs.require(args.new_call_cap <= 4210, "Anvil call escrow cap exceeded")
        execution_context = {"execution_host": "anvil", "allocation": os.environ.get("SLURM_JOB_ACCOUNT")}
    inputs.require(0 < args.new_call_cap <= 7210, "Invalid local call escrow")
    execution_context.update({"tensor_parallel_size": args.tensor_parallel_size, "gpu_memory_utilization": args.gpu_memory_utilization, "runtime_deviation": "TP2 BF16 on two A10040GB instead of single H10080GB" if args.tensor_parallel_size == 2 else "singleGPU"})
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    selection = inputs.sha_bytes(inputs.packed(sorted(wanted_cases)).encode())[:12]
    completion_path = work / ("completion-" + job + "-" + args.phase + "-" + args.model_key + "-r" + str(args.replicate) + "-" + selection + ".json")
    if args.reviewer_key:
        completion_path = completion_path.with_name(completion_path.stem + "-reviewer-" + args.reviewer_key + ".json")
    if completion_path.exists():
        completed = json.loads(completion_path.read_text())
        inputs.require(completed["inputs_sha256"] == inputs.sha_file(root / "reuse-manifest.json"), "Completed phase input identity changed")
        print(json.dumps(completed, indent=2))
        return
    cache, torn = load_cache(work)
    output = new_journal(work, job)
    materialize_aliases(rows, source_records, cache, output)
    if args.phase == "finals":
        missing = sorted({dep for row in selected for dep in row.get("dependencies", []) if dep not in cache})
        inputs.require(not missing, "Reviewer dependencies not complete; no generation: " + str(missing[:5]))
    pause_for_deadline(work, job, phase=args.phase)
    receipt = json.loads(Path(args.model_receipt).read_text())
    expected = inputs.MODELS[args.model_key]
    inputs.require((receipt["repository"], receipt["revision"]) == expected, "Staged model identity mismatch")
    for item in receipt["files"]:
        path = Path(args.model_path) / item["file"]
        inputs.require(path.is_file() and path.stat().st_size == item["size"] and inputs.sha_file(path) == item["sha256"], "Staged model bytes changed: " + str(path))
    import torch
    import transformers
    import vllm
    from vllm import LLM, SamplingParams
    runtime = {"vllm": vllm.__version__, "torch": torch.__version__, "transformers": transformers.__version__}
    inputs.require(runtime == rows[0]["required_runtime"], "Runtime version mismatch: " + str(runtime))
    inputs.require(torch.cuda.is_available(), "No allocation GPU")
    inputs.require(torch.cuda.device_count() >= args.tensor_parallel_size, "Insufficient visible allocation GPUs for TP")
    llm = LLM(model=args.model_path, dtype="bfloat16", max_model_len=manifest["max_model_len"],
              gpu_memory_utilization=args.gpu_memory_utilization, tensor_parallel_size=args.tensor_parallel_size, max_num_seqs=24, max_num_batched_tokens=8192,
              enforce_eager=True, language_model_only=True, seed=manifest["seed"],
              additional_config={"gdn_prefill_backend": "triton"})
    tokenizer = llm.get_tokenizer()
    template_sha = inputs.sha_bytes(inputs.packed(tokenizer.chat_template).encode())
    planned = {r["id"]: r for r in rows}
    started = time.monotonic()

    def run_batch(nodes):
        for offset in range(0, len(nodes), args.queue_wave_size):
            batch = []
            completed_by_identity = {r["request_identity_sha256"]: r for r in cache.values()}
            pending_by_identity, batch_aliases = {}, collections.defaultdict(list)
            for source_row in nodes[offset:offset + args.queue_wave_size]:
                row = source_row
                if row["decision"] == "WAIT_FOR_DEPENDENCIES_RECHECK_REUSE":
                    row = inputs.resolve_deferred(row, cache, planned, module, manifest, source_records, source_refs)
                old = cache.get(row["id"])
                if old:
                    inputs.require(old["request_identity_sha256"] == row["request_identity_sha256"], "Completed request identity changed")
                    continue
                if row["decision"] == "REUSE_COMPLETED_EFFECTIVE_REQUEST":
                    materialize_aliases([row], source_records, cache, output)
                else:
                    identity = row["request_identity_sha256"]
                    if identity in completed_by_identity:
                        alias_completed(row, completed_by_identity[identity], output, cache)
                    elif identity in pending_by_identity:
                        batch_aliases[pending_by_identity[identity]].append(row)
                    else:
                        pending_by_identity[identity] = row["id"]
                        batch.append(row)
            if not batch:
                continue
            prompts, parameters = [], []
            for row in batch:
                prompt = tokenizer.apply_chat_template(row["messages"], tokenize=False, add_generation_prompt=True, enable_thinking=False)
                inputs.require(len(tokenizer.encode(prompt)) + row["sampling"]["max_tokens"] <= row["max_model_len"], "Context overflow")
                prompts.append(prompt)
                parameters.append(SamplingParams(**row["sampling"]))
            pause_for_deadline(work, job, phase=args.phase)
            reserve_attempts(work, batch, job, cap=args.new_call_cap)
            begin = time.monotonic()
            answers = llm.generate(prompts, parameters, use_tqdm=False)
            inputs.require(len(answers) == len(batch), "Backend response count mismatch; retain reservations")
            for row, answer, prompt in zip(batch, answers, prompts):
                generated = answer.outputs[0]
                result = {**row, "raw_output": generated.text, "finish_reason": generated.finish_reason,
                          "prompt_tokens": len(answer.prompt_token_ids), "completion_tokens": len(generated.token_ids),
                          "rendered_prompt": prompt, "rendered_prompt_sha256": inputs.sha_bytes(prompt.encode()),
                          "chat_template_sha256": template_sha, "runtime": runtime, "gpu": torch.cuda.get_device_name(),
                          "host": platform.node(), **execution_context, "job_id": job, "generated_new": True,
                          "batch_seconds": time.monotonic() - begin, "saved_unix": time.time()}
                append_record(output, result)
                cache[row["id"]] = result
                for alias in batch_aliases[row["id"]]:
                    alias_completed(alias, result, output, cache)

    smokes = smoke_requests(args.model_key, rows)
    for smoke in smokes:
        smoke["decision"] = "NEW_REQUEST_REQUIRED"
    run_batch(smokes)
    for row in smokes:
        saved = cache[row["id"]]
        inputs.require(saved["finish_reason"] == "stop" and module.answer(saved["raw_output"], {"answer_type": "numeric"}) is not None, "Unparseable smoke; preserve and stop")
    run_batch(selected)
    result = {"complete": True, **execution_context, "job_id": job, "phase": args.phase, "model_key": args.model_key,
              "replicate": args.replicate, "reviewer_key": args.reviewer_key, "selected": len(selected), "case_ids": sorted(wanted_cases),
              "seconds_after_model_load": time.monotonic() - started, "queue_wave_size": args.queue_wave_size, "journal": str(output),
              "journal_sha256": inputs.sha_file(output), "torn_prior_journals": torn,
              "inputs_sha256": inputs.sha_file(root / "reuse-manifest.json")}
    if args.phase == "gate":
        available = sum(not module.report(cache[r["id"]]).startswith("Report unavailable") for r in selected)
        result["availability"] = {"available": available, "total": 48, "fallback4B_required": available < 44,
                                  "based_on_correctness_or_effect": False}
    inputs.write_new(completion_path, result)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
