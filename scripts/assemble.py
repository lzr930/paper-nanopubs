#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 7 — assemble the case deliverable under output/.

Output contract, one directory per case:

  result.json      machine contract: case_id, status, source, assertions, qa,
                   uncertainty, outputs (with digests), skill version
  nanopubs.json    the same assertions as nanopublication records
  nanopubs.trig    TriG serialisation, one nanopublication per assertion
  claims.csv       flat table for spreadsheet review
  evidence.md      human-readable evidence sheet: quote + locator per assertion

Status is decided by the audit, not by optimism: ``failed`` when nothing could
be bound, ``partial`` when errors or indirect evidence remain, ``success`` only
when the audit is clean and every assertion has direct support.
"""

import argparse
import csv
import hashlib
import os
import sys

import npx


def digest(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 7: assemble")
    ap.add_argument("--source", required=True)
    ap.add_argument("--linked", required=True)
    ap.add_argument("--nanopubs", required=True)
    ap.add_argument("--qa", required=True)
    ap.add_argument("--out", required=True, help="output directory")
    args = ap.parse_args()

    source = npx.read_json(args.source)
    payload = npx.read_json(args.linked)
    npack = npx.read_json(args.nanopubs)
    qa = npx.read_json(args.qa)
    os.makedirs(args.out, exist_ok=True)

    claims = payload["claims"]
    by_id = {c["id"]: c for c in claims}
    records = npack["nanopubs"]
    not_found = [c["id"] for c in claims if c["evidence"]["role"] == "none"]
    expanded = [c["id"] for c in claims if c["evidence"]["role"] == "expanded"]

    if not claims:
        status = "failed"
    elif qa["counts"]["errors"] or not_found or expanded:
        status = "partial"
    else:
        status = "success"

    assertions = []
    for rec in records:
        claim = by_id.get(rec["assertion"]["id"].replace("assertion-", ""))
        assertions.append({
            "id": claim["id"] if claim else rec["assertion"]["id"],
            "paragraph": rec["assertion"]["paragraph"],
            "nanopub_id": rec["nanopub_id"],
            "nanopub_uri": rec["uri"],
            "statement": rec["assertion"]["statement"],
            "subject": rec["assertion"]["subject"],
            "relation": rec["assertion"]["relation"],
            "object": rec["assertion"]["object"],
            "qualifiers": rec["assertion"]["qualifiers"],
            "polarity": rec["assertion"]["polarity"],
            "evidence": {k: rec["evidence"][k] for k in
                         ("quote", "locator", "abs_start", "abs_end", "role",
                          "minimality", "coverage")},
            "confidence": rec["pubinfo"]["confidence"],
            "confidence_basis": rec["pubinfo"]["confidence_basis"],
            "hedge": rec["provenance"]["hedge"],
        })

    csv_path = os.path.join(args.out, "claims.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["id", "paragraph", "subject", "relation", "object", "statement",
                         "qualifier_type", "qualifier_text", "evidence_locator",
                         "evidence_role", "confidence", "confidence_basis", "nanopub_id"])
        for a in assertions:
            first = (a["qualifiers"] or [{}])[0]
            writer.writerow([a["id"], a["paragraph"], a["subject"]["label"], a["relation"]["id"],
                             a["object"]["label"], a["statement"], first.get("type", ""),
                             first.get("text", ""), a["evidence"]["locator"],
                             a["evidence"]["role"], a["confidence"], a["confidence_basis"],
                             a["nanopub_id"]])

    md_path = os.path.join(args.out, "evidence.md")
    lines = ["# Evidence sheet — %s" % source["case_id"], "",
             "Paper: %s (%s), %s" % (source.get("title") or "title not reported",
                                     source.get("doi") or "DOI not reported",
                                     source.get("year") or "year not reported"),
             "Source version: `%s`" % source["source"]["version"], "",
             "Each assertion quotes the smallest slice of text that supports it. The locator is",
             "`paragraph §section @absolute-offsets`, so the quote can be re-derived from the",
             "stored text without trusting this file.", ""]
    for a in assertions:
        lines.append("## %s — %s" % (a["id"], a["statement"]))
        lines.append("")
        lines.append("- subject / relation / object: `%s` — `%s` — `%s`"
                     % (a["subject"]["label"], a["relation"]["id"], a["object"]["label"]))
        if a["qualifiers"]:
            lines.append("- qualifiers: " + "; ".join("%s=%s" % (q["type"], q["text"]) for q in a["qualifiers"]))
        lines.append("- evidence: `%s` (%s, %s support)" % (a["evidence"]["locator"],
                                                            a["evidence"]["minimality"],
                                                            a["evidence"]["role"]))
        lines.append("- confidence: %s (%s), hedge: %s" % (a["confidence"], a["confidence_basis"], a["hedge"]))
        lines.append("")
        lines.append("> " + (a["evidence"]["quote"] or "").replace("\n", " "))
        lines.append("")
    for cid in not_found:
        lines.append("## %s — no evidence bound" % cid)
        lines.append("")
        lines.append("> The assertion is reported but not delivered as a nanopublication: no slice of")
        lines.append("> the cited paragraph contained both subject and object.")
        lines.append("")
    with open(md_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines).rstrip() + "\n")

    for name in ("nanopubs.json", "nanopubs.trig"):
        src = os.path.join(os.path.dirname(args.nanopubs), name)
        if os.path.exists(src) and os.path.abspath(src) != os.path.abspath(os.path.join(args.out, name)):
            with open(src, encoding="utf-8") as fh:
                body = fh.read()
            with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)

    change_log = [{
        "step": "extract",
        "what": "paragraph-scoped assertion extraction against a controlled relation vocabulary",
        "result": "%d assertions accepted, %d rejected" % (len(claims), payload["counts"]["rejected"]),
    }, {
        "step": "link",
        "what": "minimal contiguous quote covering subject, object and qualifiers",
        "result": "%d direct, %d expanded, %d unbound" % (
            len(claims) - len(expanded) - len(not_found), len(expanded), len(not_found)),
    }, {
        "step": "audit",
        "what": "%d checks over evidence, direction, hedging and identifiers" % qa["counts"]["checks"],
        "result": "%d errors, %d warnings" % (qa["counts"]["errors"], qa["counts"]["warnings"]),
    }]

    result = {
        "case_id": source["case_id"],
        "status": status,
        "task": "split the paper into atomic assertions, bind each to its smallest supporting quote, "
                "and export machine-readable nanopublications with provenance",
        "paper": {
            "title": source.get("title"), "title_status": source.get("title_status"),
            "authors": source.get("authors"), "authors_status": source.get("authors_status"),
            "year": source.get("year"), "year_status": source.get("year_status"),
            "doi": source.get("doi"), "doi_status": source.get("doi_status"),
        },
        "source": source["source"],
        "assertions": assertions,
        "counts": {
            "assertions": len(assertions),
            "nanopublications": len(records),
            "paragraphs": len(source["paragraphs"]),
            "sections": len(source["sections"]),
            "direct_evidence": len(claims) - len(expanded) - len(not_found),
            "expanded_evidence": len(expanded),
            "unbound": len(not_found),
            "rejected_rows": payload["counts"]["rejected"],
        },
        "qa": {"passed": qa["passed"], "checks": qa["counts"]["checks"],
               "errors": qa["counts"]["errors"], "warnings": qa["counts"]["warnings"],
               "report": "output/qa-report.json"},
        "uncertainty": qa["uncertainty"],
        "change_log": change_log,
        "outputs": {
            "result": "output/result.json",
            "nanopubs": "output/nanopubs.json",
            "trig": "output/nanopubs.trig",
            "claims_csv": "output/claims.csv",
            "evidence": "output/evidence.md",
            "checksums": "output/SHA256SUMS",
        },
        "skill": {"name": "paper-nanopubs", "version": npx.VERSION},
    }
    qa_path = os.path.join(args.out, "qa-report.json")
    npx.write_json(qa_path, qa)

    result_path = os.path.join(args.out, "result.json")
    payload_files = ("nanopubs.json", "nanopubs.trig", "claims.csv", "evidence.md", "qa-report.json")
    result["outputs_sha256"] = {}
    for name in payload_files:
        path = os.path.join(args.out, name)
        if os.path.exists(path):
            result["outputs_sha256"][name] = digest(path)
    npx.write_json(result_path, result)

    # result.json cannot contain its own digest: any value written into it changes
    # the file. So the five payload files are checksummed inside result.json, and all
    # six are checksummed once more into a sidecar that verifies as-is:
    #   cd output && sha256sum -c SHA256SUMS
    sums = []
    for name in ("result.json",) + payload_files:
        path = os.path.join(args.out, name)
        if os.path.exists(path):
            sums.append("%s  %s" % (digest(path), name))
    with open(os.path.join(args.out, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sums) + "\n")

    print("ASSEMBLE: %s — %d assertions, %d nanopublications, %d unbound → %s"
          % (status, len(assertions), len(records), len(not_found), args.out))
    return 0 if status != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())
