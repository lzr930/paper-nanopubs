#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 6 — audit the assertions, the evidence and the serialisation.

Fifteen checks, each one reproducible from work/ alone. Errors block delivery;
warnings are printed for the reviewer and carried into result.json under
``uncertainty``. Every failure names the assertion and the exact reason, because
"assertion quality" is not a thing a reviewer can check by hand at scale.

Writes work/qa-report.json. Exit 0 when there are no errors, 1 otherwise.
"""

import argparse
import os
import re
import sys

import npx

STRONG_HEDGES = ("may", "might", "could", "appears", "appear to", "likely",
                 "possibly", "potentially", "seems", "seem to", "tends", "suggest",
                 "suggests", "suggesting", "presumably", "putative")
CLAUSE_SPLIT = re.compile(r";|\s+and\s+|\s+whereas\s+|\s+while\s+", re.IGNORECASE)
LOCATOR_RE = re.compile(r"^(P\d{3}) §(S\d{2}) @(\d+)-(\d+)$")


class Report:
    def __init__(self):
        self.checks = []

    def add(self, cid, severity, total, failures, note=""):
        self.checks.append({"id": cid, "severity": severity,
                            "status": "fail" if (failures and severity == "error") else
                                      ("warn" if failures else "pass"),
                            "checked": total, "failures": failures, "note": note})

    def errors(self):
        return [c for c in self.checks if c["status"] == "fail"]

    def warnings(self):
        return [c for c in self.checks if c["status"] == "warn"]


def atomicity_problem(statement, vocab):
    if not CLAUSE_SPLIT.search(statement):
        return None
    low = statement.lower()
    cues = set()
    for rel in vocab["relations"]:
        for cue in rel["cues"]["support"]:
            if cue in low:
                cues.add((rel["direction"], cue))
    if len(cues) >= 2:
        return "statement carries %d predicate cues across coordinated clauses" % len(cues)
    return None


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 6: audit")
    ap.add_argument("--source", required=True)
    ap.add_argument("--linked", required=True)
    ap.add_argument("--nanopubs", required=True)
    ap.add_argument("--relations", default="assets/relations.json")
    ap.add_argument("--rules", default="assets/rules.json")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    source = npx.read_json(args.source)
    payload = npx.read_json(args.linked)
    npack = npx.read_json(args.nanopubs)
    vocab = npx.load_relations(args.relations)
    rules = npx.read_json(args.rules)
    rel_by_id = {r["id"]: r for r in vocab["relations"]}
    paras = npx.index_paragraphs(source)
    claims = payload["claims"]
    report = Report()
    total = len(claims)

    # --- evidence checks
    verbatim, offsets, present = [], [], []
    for c in claims:
        ev = c["evidence"]
        if not ev.get("quote"):
            present.append({"claim": c["id"], "detail": "no quote could be bound"})
            continue
        para = paras.get(ev["paragraph"])
        if not para:
            verbatim.append({"claim": c["id"], "detail": "paragraph %s missing from source" % ev["paragraph"]})
            continue
        sliced = para["text"][ev["start"]:ev["end"]]
        if sliced != ev["quote"]:
            verbatim.append({"claim": c["id"], "detail": "quote is not the text slice at %d-%d" % (ev["start"], ev["end"])})
        m = LOCATOR_RE.match(ev.get("locator") or "")
        if not m:
            offsets.append({"claim": c["id"], "detail": "locator not in 'Pnnn §Snn @start-end' form"})
        else:
            ok = (m.group(1) == ev["paragraph"] and m.group(2) == para["section_id"]
                  and int(m.group(3)) == para["start"] + ev["start"]
                  and int(m.group(4)) == para["start"] + ev["end"])
            if not ok:
                offsets.append({"claim": c["id"], "detail": "locator disagrees with paragraph offsets"})
    report.add("EVIDENCE_PRESENT", "error", total, present, "every assertion has a quote")
    report.add("EVIDENCE_VERBATIM", "error", total, verbatim, "quote == source text slice")
    report.add("EVIDENCE_LOCATOR", "error", total, offsets, "locator opens the same span")

    # --- support checks
    subj_bad, obj_bad, qual_bad, direction_bad, direction_absent = [], [], [], [], []
    hedge_dropped, hedge_absent, causal_bad = [], [], []
    minimality_bad, role_bad, table_bad, condition_bad = [], [], [], []
    for c in claims:
        ev = c["evidence"]
        quote = ev.get("quote") or ""
        low = quote.lower()
        if ev.get("quote") and c["subject"]["normalized"] not in npx.norm_label(quote):
            if not any(w in npx.norm_label(quote) for w in c["subject"]["normalized"].split(" ")[:1]):
                subj_bad.append({"claim": c["id"], "detail": "subject '%s' absent from quote" % c["subject"]["label"][:40]})
        if ev.get("quote") and c["object"]["normalized"] not in npx.norm_label(quote):
            if not any(w in npx.norm_label(quote) for w in c["object"]["normalized"].split(" ")[:1]):
                obj_bad.append({"claim": c["id"], "detail": "object '%s' absent from quote" % c["object"]["label"][:40]})
        for q in c["qualifiers"]:
            if npx.norm_label(q["text"]) not in npx.norm_label(quote):
                qual_bad.append({"claim": c["id"], "detail": "qualifier '%s' not in quote" % q["text"][:40]})

        rel = rel_by_id.get(c["relation"]["id"])
        if rel:
            # Direction is judged in the clause that governs the object, not over the
            # whole quote: "raised CEC and lowered available Cd" supports a decrease
            # claim about Cd and contradicts an increase claim about the same quote.
            pos = -1
            for variant in sorted(npx._term_variants(c["object"]["label"]), key=len, reverse=True):
                pos = low.find(variant)
                if pos >= 0:
                    break
            kind, cue = npx.governing_cue(quote, max(pos, 0), rel["cues"]["support"], rel["cues"]["contradict"])
            if rel["direction"] in ("increase", "decrease"):
                if kind == "contradict":
                    direction_bad.append({"claim": c["id"],
                                          "detail": "relation %s contradicted by '%s' governing the object"
                                                    % (rel["id"], cue)})
                elif kind is None:
                    direction_absent.append({"claim": c["id"],
                                             "detail": "no directional cue for %s" % rel["id"]})
            if rel["causal"]:
                causal = npx.cue_hits(quote, npx.CAUSAL_CUES)
                corr = npx.cue_hits(quote, npx.CORRELATION_CUES)
                if not causal and corr:
                    causal_bad.append({"claim": c["id"],
                                       "detail": "causal relation asserted over correlational wording ('%s')" % corr[0]})

        strong = [h for h in STRONG_HEDGES if h in low]
        if strong and c["hedge"] == "none":
            hedge_dropped.append({"claim": c["id"], "detail": "quote hedges ('%s') but assertion does not" % strong[0]})
        if c["hedge"] != "none" and not npx.hedge_in(quote):
            hedge_absent.append({"claim": c["id"], "detail": "assertion hedged but quote is not"})

        if ev.get("minimality") != "pass":
            minimality_bad.append({"claim": c["id"], "detail": "quote minimality: %s (%d chars)" % (ev["minimality"], ev.get("quote_chars") or 0)})
        if ev.get("role") == "expanded":
            role_bad.append({"claim": c["id"], "detail": "support comes from %s, not the cited %s" % (ev["paragraph"], ev.get("cite_paragraph"))})
        if ev.get("paragraph") in paras and paras[ev["paragraph"]]["is_table"] and "|" not in quote:
            table_bad.append({"claim": c["id"], "detail": "claim from a table block without a row in the quote"})
        sentence = c.get("source_sentence") or ""
        if re.search(r"\d", sentence) and not c["qualifiers"]:
            condition_bad.append({"claim": c["id"], "detail": "sentence carries a number but no qualifier records the condition"})

    report.add("SUBJECT_IN_EVIDENCE", "error", total, subj_bad)
    report.add("OBJECT_IN_EVIDENCE", "error", total, obj_bad)
    report.add("QUALIFIER_IN_EVIDENCE", "error", total, qual_bad)
    report.add("DIRECTION_MATCH", "error", total, direction_bad, "relation direction agrees with the quote")
    report.add("DIRECTION_CUE", "warning", total, direction_absent, "no explicit directional cue in the quote")
    report.add("CAUSAL_OVERREACH", "error", total, causal_bad)
    report.add("HEDGE_DROPPED", "error", total, hedge_dropped)
    report.add("HEDGE_UNSUPPORTED", "warning", total, hedge_absent)
    report.add("EVIDENCE_MINIMAL", "warning", total, minimality_bad)
    report.add("EVIDENCE_DIRECT", "warning", total, role_bad, "expanded support is labelled, not hidden")
    report.add("TABLE_EVIDENCE", "warning", total, table_bad)

    null_bad = []
    for c in claims:
        if c["relation"]["id"] == "no_effect_on":
            rel = rel_by_id.get("no_effect_on")
            if rel and not npx.cue_hits(c["evidence"].get("quote") or "", rel["cues"]["support"]):
                null_bad.append({"claim": c["id"],
                                 "detail": "null result asserted without a null-result phrase in the quote"})
    report.add("NO_EFFECT_SUPPORTED", "error", total, null_bad)
    report.add("CONDITION_RECORDED", "warning", total, condition_bad)

    # --- structure checks
    atomic = [{"claim": c["id"], "detail": d} for c in claims
              for d in [atomicity_problem(c["statement"], vocab)] if d]
    report.add("ATOMICITY", "error", total, atomic, "one predicate per assertion")

    vocab_bad = [{"claim": c["id"], "detail": "relation %s not in vocabulary" % c["relation"]["id"]}
                 for c in claims if c["relation"]["id"] not in rel_by_id]
    report.add("RELATION_VOCAB", "error", total, vocab_bad)

    keys, dup = set(), []
    for c in claims:
        key = (c["subject"]["normalized"], c["relation"]["id"], c["object"]["normalized"])
        if key in keys:
            dup.append({"claim": c["id"], "detail": "same subject/relation/object as an earlier assertion"})
        keys.add(key)
    report.add("DUPLICATE_ASSERTION", "error", total, dup)

    # --- identity and serialisation
    src = source["source"]
    identity = []
    if len(src.get("sha256") or "") != 64:
        identity.append({"claim": "-", "detail": "source sha256 missing or malformed"})
    if not (src.get("version") or "").startswith("sha256:"):
        identity.append({"claim": "-", "detail": "source version is not content-addressed"})
    if not src.get("path"):
        identity.append({"claim": "-", "detail": "source path missing"})
    report.add("SOURCE_IDENTITY", "error", 1, identity)

    records = npack["nanopubs"]
    id_bad = []
    for rec in records:
        if npx.compute_id(rec) != rec["nanopub_id"]:
            id_bad.append({"claim": rec["uri"], "detail": "identifier does not match the record content"})
        elif rec["uri"] != npx.NP_BASE + rec["nanopub_id"]:
            id_bad.append({"claim": rec["uri"], "detail": "uri is not base + identifier"})
    report.add("IDENTIFIER_STABLE", "error", len(records), id_bad)

    trig_path = os.path.join(os.path.dirname(args.nanopubs), "nanopubs.trig")
    round_bad = []
    if not os.path.exists(trig_path):
        round_bad.append({"claim": "-", "detail": "nanopubs.trig missing"})
    else:
        on_disk = open(trig_path, encoding="utf-8").read()
        rebuilt = "\n".join(npx.np_trig(rec) for rec in records)
        if on_disk != rebuilt:
            round_bad.append({"claim": "-", "detail": "nanopubs.trig is not the serialisation of nanopubs.json"})
    report.add("TRIG_ROUNDTRIP", "error", len(records), round_bad)

    meta_bad = []
    for field, status_key in (("title", "title_status"), ("doi", "doi_status"),
                              ("authors", "authors_status"), ("year", "year_status")):
        value = source.get(field)
        if not value:
            meta_bad.append({"claim": "-", "detail": "%s not reported in the material" % field})
    report.add("SOURCE_METADATA", "warning", 4, meta_bad)

    # --- uncertainty, carried into result.json
    uncertainty = []
    for c in claims:
        reasons = []
        if c["hedge"] != "none":
            reasons.append("text hedges (%s)" % c["hedge"])
        if c["evidence"]["role"] == "expanded":
            reasons.append("support from %s" % c["evidence"]["paragraph"])
        if c["confidence_basis"] in ("inference", "not_reported"):
            reasons.append("basis: %s" % c["confidence_basis"])
        if c["evidence"]["minimality"] != "pass":
            reasons.append("quote minimality: %s" % c["evidence"]["minimality"])
        if reasons:
            uncertainty.append({"claim": c["id"], "reasons": reasons})

    errors = report.errors()
    payload_out = {
        "case_id": source["case_id"],
        "passed": not errors,
        "counts": {
            "claims": total,
            "errors": sum(len(c["failures"]) for c in errors),
            "warnings": sum(len(c["failures"]) for c in report.warnings()),
            "checks": len(report.checks),
            "nanopublications": len(records),
        },
        "checks": report.checks,
        "uncertainty": uncertainty,
    }
    npx.write_json(args.out, payload_out)
    print("AUDIT: %s — %d errors, %d warnings across %d claims / %d nanopublications"
          % ("PASS" if not errors else "FAIL", payload_out["counts"]["errors"],
             payload_out["counts"]["warnings"], total, len(records)))
    for check in errors + report.warnings():
        for f in check["failures"][:3]:
            print("  [%s] %s %s" % (check["status"], check["id"], f["detail"]))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
