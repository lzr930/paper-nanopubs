#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 4 — bind each assertion to the smallest quote that actually supports it.

The quote is not written by hand: it is the shortest contiguous slice of the
paragraph that contains the subject, the object and every qualifier, snapped to
word and sentence boundaries. Because it is a slice, ``quote ==
paragraph_text[start:end]`` holds by construction, and the locator can be
re-checked by anyone with the same text.

When the cited paragraph does not contain the object (a claim that leans on the
next sentence or on a neighbouring paragraph), the search widens and the evidence
role is downgraded to ``expanded`` — that is the difference between direct and
indirect support, recorded rather than smoothed over.

Writes work/linked.json.
"""

import argparse
import os
import sys

import npx


def neighbour_ids(source, para):
    """Paragraphs to widen the search to, nearest first."""
    order = [p["id"] for p in source["paragraphs"]]
    idx = order.index(para["id"])
    out = []
    for delta in (-1, 1, -2, 2):
        j = idx + delta
        if 0 <= j < len(order):
            out.append(order[j])
    return out


def link_claim(source, claim, rules, vocab):
    paras = npx.index_paragraphs(source)
    limits = rules["evidence"]
    terms = npx.key_terms(claim, {r["id"]: r for r in vocab["relations"]})
    para = paras[claim["paragraph"]]

    span = npx.find_evidence_span(para["text"], terms, limits["max_quote_chars"])
    method, found_in, role = "exact_sentence_run", claim["paragraph"], "direct"
    if span["missing"]:
        for cand in neighbour_ids(source, para):
            other = paras[cand]
            alt = npx.find_evidence_span(other["text"], terms, limits["max_quote_chars"])
            if alt["start"] is not None and not alt["missing"]:
                span, found_in, method, role = alt, cand, "expanded_search", "expanded"
                break

    start, end, missing = span["start"], span["end"], span["missing"]
    if start is None:
        return {**claim, "evidence": {
            "paragraph": claim["paragraph"], "quote": None, "start": None, "end": None,
            "abs_start": None, "abs_end": None, "locator": None, "role": "none",
            "method": "not_found", "minimality": "fail", "coverage": 0.0,
            "terms_required": terms, "terms_missing": missing or terms,
            "quote_chars": 0, "sentences": 0,
        }}

    para = paras[found_in]
    quote = para["text"][start:end]
    covered = [t for t in terms if t not in missing]
    coverage = (len(covered) / len(terms)) if terms else 1.0
    span_chars = max(0, end - start)
    minimality = "pass"
    if span_chars > limits["max_quote_chars"]:
        minimality = "too_long"
    elif span["sentences"] > limits["max_sentences"]:
        minimality = "slack"

    evidence = {
        "paragraph": found_in,
        "cite_paragraph": claim["paragraph"],
        "quote": quote,
        "start": start,
        "end": end,
        "abs_start": para["start"] + start,
        "abs_end": para["start"] + end,
        "locator": "%s §%s @%d-%d" % (found_in, para["section_id"], para["start"] + start, para["start"] + end),
        "role": role,
        "method": method,
        "minimality": minimality,
        "coverage": round(coverage, 3),
        "sentences": span["sentences"],
        "terms_required": terms,
        "terms_missing": missing,
        "quote_chars": span_chars,
    }
    return {**claim, "evidence": evidence}


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 4: link evidence")
    ap.add_argument("--source", required=True)
    ap.add_argument("--claims", required=True)
    ap.add_argument("--relations", default="assets/relations.json")
    ap.add_argument("--rules", default="assets/rules.json")
    ap.add_argument("--out", required=True, help="work/linked.json")
    args = ap.parse_args()

    source = npx.read_json(args.source)
    payload = npx.read_json(args.claims)
    vocab = npx.load_relations(args.relations)
    rules = npx.read_json(args.rules)

    linked = [link_claim(source, claim, rules, vocab) for claim in payload["claims"]]
    counts = {"claims": len(linked),
              "direct": sum(1 for c in linked if c["evidence"]["role"] == "direct"),
              "expanded": sum(1 for c in linked if c["evidence"]["role"] == "expanded"),
              "not_found": sum(1 for c in linked if c["evidence"]["role"] == "none"),
              "minimality_pass": sum(1 for c in linked if c["evidence"]["minimality"] == "pass")}
    npx.write_json(args.out, {**payload, "counts": {**payload["counts"], **counts}, "claims": linked})
    print("EVIDENCE: %d claims — %d direct, %d expanded, %d not found, %d minimal"
          % (counts["claims"], counts["direct"], counts["expanded"], counts["not_found"],
             counts["minimality_pass"]))
    for c in linked:
        if c["evidence"]["role"] != "direct":
            print("  %s %s: %s" % (c["id"], c["evidence"]["role"],
                                   (c["evidence"]["locator"] or "no quote")[:60]))
    return 0 if counts["claims"] else 3


if __name__ == "__main__":
    sys.exit(main())
