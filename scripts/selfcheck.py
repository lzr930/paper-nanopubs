#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression suite for the paper-nanopubs skill.

Three shipped papers run end to end, then the verifiers are fed deliberately
broken input to prove the checks fire. Everything runs in a throw-away directory;
shipped fixtures are never modified.

Exit 0 only when every check passes.
"""

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

import npx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures")
PY = sys.executable
TMP = tempfile.mkdtemp(prefix="nanopub-selfcheck-")
CHECKS = []
CASES = {}


def check(name, ok, detail=""):
    CHECKS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:160]})
    print("  %-52s %s" % (name, "ok" if ok else "FAIL" + (" — " + str(detail)[:80] if detail else "")))
    return ok


def run(script, *args):
    proc = subprocess.run([PY, os.path.join(ROOT, "scripts", script)] + [str(a) for a in args],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout + proc.stderr


def read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def pipeline(case, work, claims_fixture=None, created="2026-12-03T18:00:00Z"):
    """intake → apply → link → build → audit → assemble. Returns (codes, paths)."""
    src = os.path.join(work, "source.json")
    codes = {}
    codes["intake"], _ = run("intake.py", "--input", os.path.join(FIX, case + ".md"),
                             "--out", work, "--case-id", case)
    answer = claims_fixture or os.path.join(FIX, case + ".claims.json")
    codes["apply"], _ = run("apply_claims.py", "--source", src, "--answer", answer,
                            "--out", os.path.join(work, "claims.json"))
    codes["link"], _ = run("link_evidence.py", "--source", src,
                           "--claims", os.path.join(work, "claims.json"),
                           "--out", os.path.join(work, "linked.json"))
    codes["build"], _ = run("build_nanopub.py", "--source", src,
                            "--linked", os.path.join(work, "linked.json"),
                            "--out", work, "--created-at", created)
    codes["audit"], _ = run("audit.py", "--source", src,
                            "--linked", os.path.join(work, "linked.json"),
                            "--nanopubs", os.path.join(work, "nanopubs.json"),
                            "--out", os.path.join(work, "qa-report.json"))
    codes["assemble"], _ = run("assemble.py", "--source", src,
                               "--linked", os.path.join(work, "linked.json"),
                               "--nanopubs", os.path.join(work, "nanopubs.json"),
                               "--qa", os.path.join(work, "qa-report.json"),
                               "--out", os.path.join(work, "output"))
    return codes


def failed_checks(qa):
    return [c["id"] for c in qa["checks"] if c["status"] == "fail"]


def audits(work, mutate, label):
    """Mutate linked.json, rebuild + audit, return the failing check ids."""
    base = read(os.path.join(work, "linked.json"))
    payload = copy.deepcopy(base)
    mutate(payload)
    path = os.path.join(work, "linked-%s.json" % label)
    write(path, payload)
    np_path = os.path.join(work, "np-%s" % label)
    os.makedirs(np_path, exist_ok=True)
    run("build_nanopub.py", "--source", os.path.join(work, "source.json"), "--linked", path,
        "--out", np_path, "--created-at", "2026-12-03T18:00:00Z")
    qa_path = os.path.join(work, "qa-%s.json" % label)
    run("audit.py", "--source", os.path.join(work, "source.json"), "--linked", path,
        "--nanopubs", os.path.join(np_path, "nanopubs.json"), "--out", qa_path)
    return failed_checks(read(qa_path))


def claim_by(payload, cid):
    return next(c for c in payload["claims"] if c["id"] == cid)


def main():
    print("[1] three papers end to end")
    expected = {"case-a": (15, 15), "case-b": (8, 8), "case-c": (7, 7)}
    for case in ("case-a", "case-b", "case-c"):
        work = case_dir(case)
        codes = pipeline(case, work)
        CASES[case] = work
        claims = read(os.path.join(work, "claims.json"))
        linked = read(os.path.join(work, "linked.json"))
        qa = read(os.path.join(work, "qa-report.json"))
        result = read(os.path.join(work, "output", "result.json"))
        want_claims, want_np = expected[case]
        check("%s: all six steps exit 0" % case, all(v == 0 for v in codes.values()), codes)
        check("%s: %d assertions accepted" % (case, want_claims), len(claims["claims"]) == want_claims,
              len(claims["claims"]))
        check("%s: %d nanopublications" % (case, want_np), len(linked["claims"]) == want_np)
        check("%s: audit passes with no error" % case, qa["passed"] and qa["counts"]["errors"] == 0,
              qa["counts"])
        check("%s: every quote is direct and minimal" % case,
              all(c["evidence"]["role"] == "direct" and c["evidence"]["minimality"] == "pass"
                  for c in linked["claims"]))
        check("%s: status is success" % case, result["status"] == "success", result["status"])
        check("%s: result carries case_id and counts" % case,
              result["case_id"] == case and result["counts"]["assertions"] == want_np)

    work_a = CASES["case-a"]
    linked_a = read(os.path.join(work_a, "linked.json"))
    qa_a = read(os.path.join(work_a, "qa-report.json"))
    result_a = read(os.path.join(work_a, "output", "result.json"))

    print("\n[2] evidence binding")
    check("quote is the source slice", all(
        c["evidence"]["quote"] == npx.index_paragraphs(read(os.path.join(work_a, "source.json")))[c["evidence"]["paragraph"]]["text"][c["evidence"]["start"]:c["evidence"]["end"]]
        for c in linked_a["claims"]))
    check("locator uses document offsets", all(
        c["evidence"]["locator"].split("@")[1] == "%d-%d" % (c["evidence"]["abs_start"], c["evidence"]["abs_end"])
        for c in linked_a["claims"]))
    check("longest quote stays within one table block", max(
        c["evidence"]["quote_chars"] for c in linked_a["claims"]) <= 420)
    src = read(os.path.join(work_a, "source.json"))
    paras = npx.index_paragraphs(src)
    table_claims = [c for c in linked_a["claims"] if paras[c["evidence"]["paragraph"]]["is_table"]]
    check("table claim quotes a table row", table_claims and "|" in table_claims[0]["evidence"]["quote"],
          len(table_claims))

    print("\n[3] widening when the cited paragraph is not enough")
    fake_source = {"case_id": "x", "paragraphs": [
        {"id": "P001", "section_id": "S01", "text": "Cadmium rose in the treated plots by 12% over the season.",
         "start": 0, "end": 58, "is_table": False},
        {"id": "P002", "section_id": "S01", "text": "The rise was attributed to irrigation water, not to the biochar.",
         "start": 59, "end": 130, "is_table": False}]}
    span = npx.find_evidence_span(fake_source["paragraphs"][0]["text"], ["Cadmium", "biochar"])
    check("a term absent from the paragraph is reported missing", span["missing"], span["missing"])
    span2 = npx.find_evidence_span(fake_source["paragraphs"][1]["text"], ["rise", "irrigation water", "biochar"])
    check("all terms in one sentence stays one sentence", span2["sentences"] == 1, span2)

    print("\n[4] rejection paths in apply_claims")
    bad_rows = [
        {"paragraph": "P004", "subject": "CEC", "relation": "increases", "object": "16.8 cmol kg-1",
         "statement": "CEC increased and available Cd fell.", "hedge": "none",
         "confidence_basis": "reported_statistic"},
        {"paragraph": "P004", "subject": "CEC", "relation": "boosts_magic", "object": "16.8 cmol kg-1",
         "statement": "CEC increased to 16.8 cmol kg-1.", "hedge": "none",
         "confidence_basis": "reported_statistic"},
        {"paragraph": "P004", "subject": "zinc uptake", "relation": "increases", "object": "16.8 cmol kg-1",
         "statement": "Zinc uptake increased with biochar rate.", "hedge": "none",
         "confidence_basis": "reported_statistic"},
        {"paragraph": "P999", "subject": "CEC", "relation": "increases", "object": "16.8 cmol kg-1",
         "statement": "CEC increased to 16.8 cmol kg-1.", "hedge": "none",
         "confidence_basis": "reported_statistic"},
        {"paragraph": "P012", "subject": "cation exchange on the biochar surface", "relation": "causes",
         "object": "available Cd", "statement": "Cation exchange governs available Cd.",
         "hedge": "none", "confidence_basis": "inference"},
    ]
    bad_path = os.path.join(work_a, "bad-rows.json")
    write(bad_path, bad_rows)
    code, _ = run("apply_claims.py", "--source", os.path.join(work_a, "source.json"),
                  "--answer", bad_path, "--out", os.path.join(work_a, "bad-claims.json"))
    report = read(os.path.join(work_a, "bad-claims.json"))
    reasons = {}
    for row in report["rejected"]:
        reasons[row["row"]] = row["reasons"]
    check("compound statement rejected as not atomic", "NOT_ATOMIC:2 clauses" in reasons.get(1, []), reasons.get(1))
    check("invented relation rejected", any(r.startswith("RELATION_UNMAPPED") for r in reasons.get(2, [])), reasons.get(2))
    check("subject absent from paragraph rejected", "SUBJECT_NOT_IN_PARAGRAPH" in reasons.get(3, []), reasons.get(3))
    check("unknown paragraph rejected", any(r.startswith("PARAGRAPH_UNKNOWN") for r in reasons.get(4, [])), reasons.get(4))
    check("causal claim without a hedge rejected", "CAUSAL_FROM_INFERENCE" in reasons.get(5, []), reasons.get(5))
    check("no row is silently dropped", report["counts"]["input"] == 5
          and report["counts"]["accepted"] + len(report["rejected"]) == 5, report["counts"])

    dup_rows = read(os.path.join(FIX, "case-a.claims.json"))
    dup_rows.append(dict(dup_rows[0], statement="CEC rose again at the highest rate."))
    dup_path = os.path.join(work_a, "dup-rows.json")
    write(dup_path, dup_rows)
    run("apply_claims.py", "--source", os.path.join(work_a, "source.json"),
        "--answer", dup_path, "--out", os.path.join(work_a, "dup-claims.json"))
    dup = read(os.path.join(work_a, "dup-claims.json"))
    check("same subject/relation/object merges", dup["counts"]["merged"] == 1, dup["counts"]["merged"])
    check("merged claim records the duplicate", dup["claims"][0]["duplicates"] == 2,
          dup["claims"][0]["duplicates"])

    print("\n[5] audit fires on tampered assertions")
    def tamper_quote(p):
        claim_by(p, "A001")["evidence"]["quote"] = "a sentence that is not in the paper"
    check("edited quote fires EVIDENCE_VERBATIM", "EVIDENCE_VERBATIM" in audits(work_a, tamper_quote, "quote"))

    def shift_offsets(p):
        claim_by(p, "A001")["evidence"]["start"] += 5
    check("shifted offsets fire EVIDENCE_VERBATIM", "EVIDENCE_VERBATIM" in audits(work_a, shift_offsets, "offset"))

    def flip_relation(p):
        claim_by(p, "A001")["relation"].update({"id": "decreases", "label": "decreases", "direction": "decrease"})
    check("flipped direction fires DIRECTION_MATCH", "DIRECTION_MATCH" in audits(work_a, flip_relation, "dir"))

    def drop_hedge(p):
        claim_by(p, "A013")["hedge"] = "none"
    check("dropped hedge fires HEDGE_DROPPED", "HEDGE_DROPPED" in audits(work_a, drop_hedge, "hedge"))

    def overreach(p):
        claim_by(p, "A012")["relation"].update({"id": "causes", "label": "causes", "causal": True,
                                                "direction": "neutral"})
    check("correlation read as causation fires CAUSAL_OVERREACH",
          "CAUSAL_OVERREACH" in audits(work_a, overreach, "causal"))

    def null_claim(p):
        claim_by(p, "A001")["relation"].update({"id": "no_effect_on", "label": "has no effect on",
                                                "direction": "neutral", "causal": False})
    check("bare null result fires NO_EFFECT_SUPPORTED",
          "NO_EFFECT_SUPPORTED" in audits(work_a, null_claim, "null"))

    def add_qualifier(p):
        claim_by(p, "A002")["qualifiers"].append({"type": "condition", "text": "at 900 °C"})
    check("qualifier outside the quote fires QUALIFIER_IN_EVIDENCE",
          "QUALIFIER_IN_EVIDENCE" in audits(work_a, add_qualifier, "qual"))

    def compound(p):
        claim_by(p, "A010")["statement"] = "CEC rose with application rate and exchange sites were lost."
    check("compound statement fires ATOMICITY", "ATOMICITY" in audits(work_a, compound, "atomic"))

    def duplicate(p):
        p["claims"].append(copy.deepcopy(claim_by(p, "A001")))
    check("duplicate assertion fires DUPLICATE_ASSERTION",
          "DUPLICATE_ASSERTION" in audits(work_a, duplicate, "dup"))

    def break_source(p):
        pass
    bad_source = read(os.path.join(work_a, "source.json"))
    bad_source["source"]["version"] = "v1"
    write(os.path.join(work_a, "source-bad.json"), bad_source)
    run("audit.py", "--source", os.path.join(work_a, "source-bad.json"),
        "--linked", os.path.join(work_a, "linked.json"),
        "--nanopubs", os.path.join(work_a, "nanopubs.json"),
        "--out", os.path.join(work_a, "qa-badsrc.json"))
    check("non content-addressed source fires SOURCE_IDENTITY",
          "SOURCE_IDENTITY" in failed_checks(read(os.path.join(work_a, "qa-badsrc.json"))))

    print("\n[6] identifiers and serialisation")
    records = read(os.path.join(work_a, "nanopubs.json"))["nanopubs"]
    check("identifier is content-derived", all(npx.compute_id(r) == r["nanopub_id"] for r in records))
    rebuilt = case_dir("id-rebuild")
    run("build_nanopub.py", "--source", os.path.join(work_a, "source.json"),
        "--linked", os.path.join(work_a, "linked.json"), "--out", rebuilt,
        "--created-at", "2026-12-03T18:00:00Z")
    check("identifier is stable across an independent build",
          read(os.path.join(rebuilt, "nanopubs.json"))["nanopubs"][0]["nanopub_id"] == records[0]["nanopub_id"])
    trig = open(os.path.join(work_a, "nanopubs.trig"), encoding="utf-8").read()
    check("trig holds one block per nanopublication", trig.count("np:Nanopublication ;") == len(records),
          trig.count("np:Nanopublication ;"))
    check("trig carries the three graphs", all(k in trig for k in ("#assertion>", "#provenance>", "#pubinfo>")))
    changed = copy.deepcopy(records[0])
    changed["assertion"]["statement"] = "A materially different sentence."
    check("changing the statement changes the identifier", npx.compute_id(changed) != records[0]["nanopub_id"])
    check("recomputation is byte-stable", npx.np_trig(records[0]) == npx.np_trig(copy.deepcopy(records[0])))

    print("\n[7] edge cases and honest failure")
    empty = os.path.join(TMP, "empty.md")
    write_text(empty, "\n\n   \n")
    code, out = run("intake.py", "--input", empty, "--out", case_dir("empty"), "--case-id", "empty")
    check("empty file fails with exit 3", code == 3, code)

    thin = os.path.join(TMP, "thin.md")
    write_text(thin, "# Short\n\nToo little text to be a paper.\n")
    code, _ = run("intake.py", "--input", thin, "--out", case_dir("thin"), "--case-id", "thin")
    check("too little text fails with exit 3", code == 3, code)

    pdf = os.path.join(TMP, "scanned.pdf")
    write_text(pdf, "%PDF-1.4\n% no text layer\n")
    code, _ = run("intake.py", "--input", pdf, "--out", case_dir("pdf"), "--case-id", "pdf")
    report = read(os.path.join(case_dir("pdf"), "intake-report.json"))
    check("pdf without text layer fails honestly", code == 3 and report["ok"] is False, report.get("reasons"))

    case_json = os.path.join(TMP, "case.json")
    write(case_json, {"case_id": "inline-1", "material": os.path.join(FIX, "case-b.md")})
    code, out = run("intake.py", "--input", case_json, "--out", case_dir("inline"), "--case-id", "inline-1")
    src = read(os.path.join(case_dir("inline"), "source.json"))
    check("case.json resolves a relative material", code == 0 and src["case_id"] == "inline-1", src["case_id"])
    check("source path stays relative in source.json",
          not os.path.isabs(src["source"]["path"]), src["source"]["path"])

    zh = read(os.path.join(CASES["case-c"], "source.json"))
    check("chinese material is detected", zh["language"] == "zh", zh["language"])
    check("chinese section titles are classified",
          any(s["kind"] == "method" for s in zh["sections"]) and any(s["kind"] == "result" for s in zh["sections"]))
    check("missing doi is reported, not invented", zh["doi"] is None and zh["doi_status"] == "not_reported")

    print("\n[8] determinism")
    second = case_dir("case-a-again")
    pipeline("case-a", second)
    first_result = read(os.path.join(work_a, "output", "result.json"))
    second_result = read(os.path.join(second, "output", "result.json"))
    check("result.json is reproducible", first_result == second_result)
    first_trig = open(os.path.join(work_a, "nanopubs.trig"), encoding="utf-8").read()
    second_trig = open(os.path.join(second, "nanopubs.trig"), encoding="utf-8").read()
    check("trig is byte-identical on a rerun", first_trig == second_trig)
    check("assembled files are listed with digests",
          set(first_result["outputs_sha256"]) >= {"nanopubs.trig", "claims.csv", "nanopubs.json"},
          sorted(first_result["outputs_sha256"]))
    # result.json cannot hash itself, so SHA256SUMS must cover all six outputs and
    # every recorded digest must recompute — otherwise the map is decoration.
    sums_path = os.path.join(second, "output", "SHA256SUMS")
    sums = {}
    if os.path.exists(sums_path):
        for line in open(sums_path, encoding="utf-8").read().splitlines():
            if line.strip():
                value, name = line.split("  ", 1)
                sums[name] = value
    recomputed = {}
    for name in sums:
        path = os.path.join(second, "output", name)
        if os.path.exists(path):
            recomputed[name] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    check("SHA256SUMS covers every output and recomputes",
          set(sums) == {"result.json", "nanopubs.json", "nanopubs.trig", "claims.csv",
                        "evidence.md", "qa-report.json"} and sums == recomputed,
          sorted(set(sums) ^ set(recomputed)) or "digest mismatch")

    failed = [c for c in CHECKS if not c["ok"]]
    print("\nSELFCHECK: %d checks, %d failed" % (len(CHECKS), len(failed)))
    shutil.rmtree(TMP, ignore_errors=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
