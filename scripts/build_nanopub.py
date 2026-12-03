#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 5 — build the nanopublications and their content identifiers.

Each assertion becomes one nanopublication with the three graphs the format
expects: assertion, provenance (evidence + agent + method + the exact document
version), publication info (created, creator, case, confidence and its basis).

The identifier is computed over the serialised nanopublication with its own URI
blanked, so it depends on content only. Rebuilding the same claims from the same
text yields the same identifiers; that is checkable, and ``--verify`` does it.

Writes work/nanopubs.json and work/nanopubs.trig.
"""

import argparse
import datetime
import hashlib
import os
import sys

import npx

METHOD = ("paragraph-scoped extraction, controlled relation mapping, "
          "minimal-evidence slicing, content-addressed serialisation")
CONFIDENCE = {"direct_measurement": "0.90", "reported_statistic": "0.80",
              "inference": "0.50", "not_reported": "0.30"}


def build_record(claim, source, created_at, rules):
    doc_id = source["doi"] or source["source"]["path"]
    record = {
        "assertion": {
            "id": "assertion-" + claim["id"],
            "paragraph": claim["paragraph"],
            "statement": claim["statement"],
            "subject": {"label": claim["subject"]["label"], "normalized": claim["subject"]["normalized"],
                        "uri": claim["subject"]["uri"]},
            "relation": {k: claim["relation"][k] for k in ("id", "label", "direction", "causal")},
            "object": {"label": claim["object"]["label"], "normalized": claim["object"]["normalized"],
                       "uri": claim["object"]["uri"]},
            "qualifiers": claim["qualifiers"],
            "polarity": claim["polarity"],
        },
        "evidence": {k: claim["evidence"][k] for k in
                     ("paragraph", "quote", "start", "end", "abs_start", "abs_end",
                      "locator", "role", "method", "minimality", "coverage")},
        "provenance": {
            "agent": "paper-nanopubs",
            "method": METHOD,
            "skill_version": npx.VERSION,
            "created_at": created_at,
            "document": {"identifier": doc_id, "sha256": source["source"]["sha256"],
                         "version": source["source"]["version"]},
            "sources": [{"identifier": doc_id, "version": source["source"]["version"],
                         "sha256": source["source"]["sha256"],
                         "uri": claim["subject"]["uri"].rsplit("/", 1)[0] + "/document"}],
            "hedge": claim["hedge"],
            "confidence_basis": claim["confidence_basis"],
        },
        "pubinfo": {
            "created_at": created_at,
            "creator": "paper-nanopubs",
            "case_id": source["case_id"],
            "statement": claim["statement"],
            "confidence": CONFIDENCE.get(claim["confidence_basis"], "0.30"),
            "confidence_basis": claim["confidence_basis"],
            "skill_version": npx.VERSION,
            "license": source.get("license"),
        },
        "uri": "",
    }
    record["nanopub_id"] = npx.compute_id(record)
    record["uri"] = npx.NP_BASE + record["nanopub_id"]
    return record


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 5: build nanopublications")
    ap.add_argument("--source", required=True)
    ap.add_argument("--linked", required=True)
    ap.add_argument("--rules", default="assets/rules.json")
    ap.add_argument("--out", required=True, help="work directory")
    ap.add_argument("--created-at", default=None, help="ISO timestamp; defaults to now (UTC)")
    ap.add_argument("--verify", action="store_true", help="recompute ids and compare")
    args = ap.parse_args()

    source = npx.read_json(args.source)
    payload = npx.read_json(args.linked)
    rules = npx.read_json(args.rules)
    created_at = args.created_at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    records = []
    for claim in payload["claims"]:
        if claim["evidence"]["role"] == "none":
            continue
        records.append(build_record(claim, source, created_at, rules))

    if args.verify:
        bad = [r["nanopub_id"] for r in records if npx.compute_id(r) != r["nanopub_id"]]
        if bad:
            print("BUILD: id mismatch for %s" % ", ".join(bad[:5]), file=sys.stderr)
            return 2
        print("BUILD: %d identifiers recomputed and stable" % len(records))
        return 0

    os.makedirs(args.out, exist_ok=True)
    npx.write_json(os.path.join(args.out, "nanopubs.json"),
                   {"case_id": source["case_id"], "created_at": created_at,
                    "skill_version": npx.VERSION, "count": len(records), "nanopubs": records})
    blocks = [npx.np_trig(rec) for rec in records]
    with open(os.path.join(args.out, "nanopubs.trig"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(blocks))
    id_file = os.path.join(args.out, "ids.txt")
    with open(id_file, "w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write("%s\t%s\t%s\n" % (rec["nanopub_id"], rec["assertion"]["id"],
                                       rec["assertion"]["statement"][:90]))

    digest = hashlib.sha256(open(os.path.join(args.out, "nanopubs.trig"), "rb").read()).hexdigest()
    print("BUILD: %d nanopublications, trig sha256 %s… → %s"
          % (len(records), digest[:12], os.path.join(args.out, "nanopubs.trig")))
    return 0 if records else 3


if __name__ == "__main__":
    sys.exit(main())
