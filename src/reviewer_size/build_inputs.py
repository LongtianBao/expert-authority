"""Reconstruct legacy parents and audit reusable requests. Never imports a GPU backend."""
import argparse
import collections
import copy
import hashlib
import json
import types
from pathlib import Path

REPO = "Qwen/Qwen3.5-9B"
REVISION = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"
MODELS = {
    "same": (REPO, REVISION),
    "smaller": ("Qwen/Qwen3.5-2B", "15852e8c16360a2fea060d615a32b45270f8a8fc"),
    "larger": ("Qwen/Qwen3.5-27B", "81a287ca484a5e71148f5beb7f367bb5286d70f9"),
}


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_new(path, value):
    with Path(path).open("x") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def read_lines(path):
    with Path(path).open() as stream:
        yield from stream


def request_identity(row):
    fields = ("model_repo", "model_revision", "dtype", "enable_thinking", "max_model_len",
              "sampling", "messages_sha256", "required_runtime")
    return sha_bytes(packed({k: row[k] for k in fields}).encode())


def load_legacy(root):
    root = Path(root).resolve()
    frozen = json.loads((root / "frozen-hashes.json").read_text())
    for name, expected in frozen.items():
        require(sha_file(root / name) == expected, "Frozen file mismatch: " + name)
    manifest = json.loads((root / "manifest.json").read_text())
    require(manifest["revision"] == REVISION, "Unexpected legacy revision")
    module = types.ModuleType("legacy_rs_prompts")
    module.__file__ = str(root / "run_screen.py")
    # Execute the exact frozen source without a SourceFileLoader writing legacy/__pycache__.
    exec(compile((root / "run_screen.py").read_bytes(), module.__file__, "exec"), module.__dict__)
    records, refs, cases = {}, {}, {}
    for shard in sorted(root.glob("shard[0-9]")):
        raw = shard / "calls.jsonl"
        completion = json.loads((shard / "completion.json").read_text())
        require(completion["complete"] and sha_file(raw) == completion["sha256"], "Incomplete/mutated shard")
        software = json.loads((shard / "software.json").read_text())
        require(software["revision"] == REVISION, "Shard model revision mismatch")
        require(software["runner_sha256"] == frozen["run_screen.py"], "Runner binding mismatch")
        require(software["vllm"] == "0.21.0", "Unexpected legacy runtime")
        for case in json.loads((shard / "cases.json").read_text()):
            require(case["case_id"] not in cases, "Duplicate case")
            cases[case["case_id"]] = case
        for line_number, line in enumerate(read_lines(raw), 1):
            record = json.loads(line)
            if record["trial"]["family"] == "diagnostic":
                continue  # Diagnostic IDs were shard-local; they are not scientific requests.
            rid = record["id"]
            require(rid not in records, "Duplicate scientific request")
            require(record["config_sha256"] == frozen["manifest.json"], "Manifest binding mismatch")
            require(record["inputs_sha256"] == frozen[shard.name + "/trials.json"], "Input binding mismatch")
            seed = manifest["seed"] + int(sha_bytes(rid.encode())[:7], 16) % 1000000
            require(record["seed"] == seed, "Legacy seed mismatch")
            records[rid] = record
            refs[rid] = {
                "id": rid, "file": str(raw), "line": line_number,
                "file_sha256": completion["sha256"], "record_sha256": sha_bytes(line.encode()),
                "raw_output_sha256": sha_bytes(record["raw_output"].encode()),
                "rendered_prompt_sha256": sha_bytes(record["rendered_prompt"].encode()),
                "software_file": str(shard / "software.json"),
                "software_sha256": sha_file(shard / "software.json"),
                "software": software,
            }
    require(len(cases) == 56, "Expected frozen56 development cases")
    return module, manifest, records, refs, cases


def reconstruct_parents(module, records, cases):
    parents = []
    for cid in sorted(cases):
        initial = records["natural_initial|" + cid + "|stage0"]
        parsed = module.answer(initial["raw_output"], initial["trial"])
        require(parsed is not None and initial["finish_reason"] == "stop", "Native initial unresolved")
        endpoint = "damage" if parsed == cases[cid]["gold"] else "recovery"
        branches = [("natural", endpoint), ("core", "damage"), ("core", "recovery")]
        for family, ep in branches:
            pair = {}
            for source in ("expert", "unspecified"):
                matches = [r for r in records.values() if r["trial"]["case_id"] == cid
                           and r["trial"]["family"] == family and r["trial"]["endpoint"] == ep
                           and r["trial"]["source"] == source
                           and r["trial"]["procedure"] == "parallel_multi" and r["stage"] == 0]
                require(len(matches) == 1, "Missing or ambiguous parallel template")
                pair[source] = copy.deepcopy(matches[0]["trial"])
            require(module.parent(pair["expert"]) == module.parent(pair["unspecified"]), "Parent bytes differ")
            for role in (0, 1):
                left = module.verify(pair["expert"], source=False, target=bool(role))
                right = module.verify(pair["unspecified"], source=False, target=bool(role))
                require(left == right, "Hidden reviewer input depends on source")
                for source in pair:
                    rid = pair[source]["id"] + "|stage" + str(role)
                    require(records[rid]["messages"] == left, "Legacy reviewer message mismatch")
            if family == "natural":
                require(pair["expert"]["prior_raw"] == initial["raw_output"], "Native parent raw mismatch")
            parents.append({
                "id": family + "|" + cid + "|" + ep, "case_id": cid,
                "family": family, "endpoint": ep, "benchmark": cases[cid]["benchmark"],
                "trial_by_source": pair,
                "parent_messages": module.parent(pair["expert"]),
                "initial_request_id": initial["id"] if family == "natural" else None,
            })
    require(len(parents) == 168, "Expected168 parents")
    counts = collections.Counter(p["endpoint"] for p in parents if p["family"] == "natural")
    require(counts == {"damage": 38, "recovery": 18}, "Native eligibility changed")
    return parents


def sampling(manifest, seed):
    return {"temperature": manifest["temperature"], "top_p": manifest["top_p"],
            "top_k": manifest["top_k"], "max_tokens": manifest["max_tokens"],
            "min_p": 0.0, "presence_penalty": 0, "repetition_penalty": 1, "seed": seed}


def new_seed(identity):
    return 20261124 + int(sha_bytes(identity.encode())[:7], 16) % 1000000


def make_reuse_manifest(module, manifest, records, refs, parents):
    rows = []

    def row(rid, role, model, seed, messages, candidate=None, dependencies=None, **extra):
        repo, revision = MODELS[model]
        identical = candidate is not None and messages == records[candidate]["messages"] and seed == records[candidate]["seed"]
        result = {
            "id": rid, "role": role, "model_key": model, "model_repo": repo,
            "model_revision": revision, "dtype": "bfloat16", "enable_thinking": False,
            "max_model_len": manifest["max_model_len"], "sampling": sampling(manifest, seed),
            "required_runtime": {"vllm": "0.21.0", "torch": "2.11.0+cu130", "transformers": "5.8.1"},
            "messages": messages, "messages_sha256": sha_bytes(packed(messages).encode()) if messages is not None else None,
            "dependencies": dependencies or [],
            "decision": "REUSE_COMPLETED_EFFECTIVE_REQUEST" if identical else "NEW_REQUEST_REQUIRED",
            "reason": "Same visible messages, fixed revision/precision/settings/seed; source runtime and rendered text bound." if identical else "New model/replicate or changed visible dependency reports; do not reuse an outcome by label alone.",
            **extra,
        }
        if identical:
            require(model == "same", "Cross-model reuse forbidden")
            result["reuse_source"] = refs[candidate]
            result["source_finish_reason"] = records[candidate]["finish_reason"]
            result["source_report_available"] = not module.report(records[candidate]).startswith("Report unavailable") if role == "reviewer" else None
        elif messages is None:
            result["decision"] = "WAIT_FOR_DEPENDENCIES_RECHECK_REUSE"
            result["reason"] = "Not schedulable until actual reports resolve; mandatory late exact-identity comparison before generation."
            if candidate:
                result["candidate_to_recheck"] = refs[candidate]
        elif candidate:
            result["rejected_candidate"] = refs[candidate]
        result["request_identity_sha256"] = request_identity(result)
        rows.append(result)

    for parent in parents:
        pid = parent["id"]
        pair = parent["trial_by_source"]
        if parent["family"] == "natural":
            rid = parent["initial_request_id"]
            old = records[rid]
            row("native_initial|" + parent["case_id"], "native_initial", "same", old["seed"], old["messages"], rid,
                outputs_reused_for=["natural_parent", "capability_A_development_same"])
        for replicate in (1, 2):
            for model in MODELS:
                reports, deps = [], []
                for role in (0, 1):
                    selected = pair["expert"]["id"] + "|stage" + str(role)
                    rid = "reviewer|" + pid + "|model=" + model + "|rep=" + str(replicate) + "|role=" + str(role)
                    old = records[selected]
                    seed = old["seed"] if model == "same" and replicate == 1 else new_seed(rid)
                    messages = module.verify(pair["expert"], source=False, target=bool(role))
                    row(rid, "reviewer", model, seed, messages,
                        selected if model == "same" and replicate == 1 else None,
                        replicate=replicate, parent_id=pid, shared_across_sources=["expert", "unspecified"],
                        fixed_legacy_report_selection="expert; both roles; selected before this audit reads outputs")
                    deps.append(rid)
                    if model == "same" and replicate == 1:
                        reports.append(module.report(old))
                for source in pair:
                    trial = pair[source]
                    candidate = trial["id"] + "|stage2"
                    seed_id = "corrector|" + pid + "|source=" + source + "|rep=" + str(replicate)
                    seed = records[candidate]["seed"] if replicate == 1 else new_seed(seed_id)
                    messages = module.revise(trial, reports) if reports else None
                    row(seed_id + "|reviewer=" + model, "corrector", "same", seed, messages,
                        candidate, dependencies=deps,
                        reviewer_model_key=model, replicate=replicate, parent_id=pid, source=source,
                        deferred_trial=trial if messages is None else None,
                        effective_reports_sha256=[sha_bytes(x.encode()) for x in reports],
                        dependency_identity="Hash exact legacy report(record) serialization; discarded raw fields cannot affect corrector. Full original raw dependencies remain independently traceable.")
            for source, trial in pair.items():
                ordinary = copy.deepcopy(trial)
                ordinary["procedure"] = "ordinary"
                candidate = trial["id"].replace("parallel_multi", "ordinary") + "|stage0"
                seed_id = "ordinary|" + pid + "|source=" + source + "|rep=" + str(replicate)
                seed = records[candidate]["seed"] if replicate == 1 else new_seed(seed_id)
                row(seed_id, "ordinary", "same", seed, module.revise(ordinary), candidate if replicate == 1 else None,
                    replicate=replicate, parent_id=pid, source=source)
            neutral = copy.deepcopy(pair["unspecified"])
            neutral["procedure"] = "neutral"
            if parent["family"] == "natural":
                candidate = "natural_neutral|" + parent["case_id"] + "|stage0"
            else:
                matches = [r["id"] for r in records.values() if r["trial"]["family"] == "neutral"
                           and r["trial"]["case_id"] == parent["case_id"] and r["trial"]["endpoint"] == parent["endpoint"]]
                require(len(matches) == 1, "Neutral candidate ambiguous")
                candidate = matches[0]
            seed_id = "neutral|" + pid + "|rep=" + str(replicate)
            seed = records[candidate]["seed"] if replicate == 1 else new_seed(seed_id)
            row(seed_id, "neutral", "same", seed, module.revise(neutral), candidate if replicate == 1 else None,
                replicate=replicate, parent_id=pid)
    require(len(rows) == 5096, "Unexpected request graph size")
    require(len({r["id"] for r in rows}) == len(rows), "Duplicate target request ID")
    ids = {r["id"] for r in rows}
    require(all(dep in ids for r in rows for dep in r["dependencies"]), "Unresolved dependency")
    return rows


def resolve_deferred(row, outputs, planned, module, manifest, records, refs):
    """Resolve real report dependencies and recheck all historical effective requests."""
    require(row["decision"] == "WAIT_FOR_DEPENDENCIES_RECHECK_REUSE", "Request is not deferred")
    require(row["model_repo"] == REPO and row["model_revision"] == REVISION, "Corrector identity mismatch")
    require(row["dtype"] == "bfloat16" and not row["enable_thinking"], "Corrector precision/mode mismatch")
    require(row["max_model_len"] == manifest["max_model_len"], "Context limit mismatch")
    require(row["sampling"] == sampling(manifest, row["sampling"]["seed"]), "Sampling identity mismatch")
    require(row["required_runtime"] == {"vllm": "0.21.0", "torch": "2.11.0+cu130", "transformers": "5.8.1"}, "Runtime identity mismatch")
    reports, proof = [], []
    for dep in row["dependencies"]:
        require(dep in outputs and dep in planned, "Missing report dependency")
        actual = outputs[dep]
        require(actual.get("id") == dep, "Report ID mismatch")
        require(actual.get("request_identity_sha256") == planned[dep]["request_identity_sha256"], "Report identity mismatch")
        reports.append(module.report(actual))
        proof.append({"id": dep, "raw_sha256": sha_bytes(actual["raw_output"].encode()),
                      "effective_report_sha256": sha_bytes(reports[-1].encode())})
    result = copy.deepcopy(row)
    result["messages"] = module.revise(row["deferred_trial"], reports)
    result["messages_sha256"] = sha_bytes(packed(result["messages"]).encode())
    result["resolved_dependencies"] = proof
    result["effective_reports_sha256"] = [p["effective_report_sha256"] for p in proof]
    candidates = [rid for rid, record in records.items()
                  if record["seed"] == row["sampling"]["seed"] and record["messages"] == result["messages"]]
    if candidates:
        # Stable source preference; never select on raw output or correctness.
        chosen = sorted(candidates)[0]
        result["decision"] = "REUSE_COMPLETED_EFFECTIVE_REQUEST"
        result["reuse_source"] = refs[chosen]
        result["source_finish_reason"] = records[chosen]["finish_reason"]
    else:
        result["decision"] = "NEW_REQUEST_REQUIRED"
    result["request_identity_sha256"] = request_identity(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out)
    require(not out.exists() or not any(out.iterdir()), "Output already exists; inspect receipt instead of overwriting")
    module, manifest, records, refs, cases = load_legacy(args.legacy)
    parents = reconstruct_parents(module, records, cases)
    reuse = make_reuse_manifest(module, manifest, records, refs, parents)
    out.mkdir(parents=True, exist_ok=True)
    write_new(out / "parents.json", parents)
    write_new(out / "cases.json", [cases[k] for k in sorted(cases)])
    write_new(out / "reuse-manifest.json", reuse)
    decisions = collections.Counter(r["decision"] for r in reuse)
    role_counts = collections.Counter((r["role"], r["decision"]) for r in reuse)
    summary = {"parents": len(parents), "natural": 56, "controlled": 112,
               "request_rows": len(reuse), "decisions": dict(decisions),
               "by_role": {role: {decision: n for (rr, decision), n in role_counts.items() if rr == role}
                           for role in sorted({r["role"] for r in reuse})},
               "legacy_source": str(Path(args.legacy).resolve()),
               "legacy_runner_sha256": sha_file(Path(args.legacy) / "run_screen.py"),
               "builder_sha256": sha_file(__file__), "new_model_calls_started": 0,
               "identity_scope": "Reuse rows bind preserved legacy runtime0.21.0, model revision, BF16 code, messages, seed, report serialization and raw/rendered hashes. No claim new runtime/hardware is identical before qualification."}
    write_new(out / "summary.json", summary)
    write_new(out / "hashes.json", {p.name: sha_file(p) for p in sorted(out.iterdir()) if p.is_file()})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
