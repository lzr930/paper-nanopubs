#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3 — validate the model's assertions and put them on the vocabulary.

The model proposes; this step decides. A row survives only if it names a real
paragraph, a subject and object that actually occur in that paragraph, one
relation from the controlled vocabulary, and one predicate in the statement.

Rejections are kept with their reasons: a silent drop looks like success and
hides the failure mode a reviewer wants to see.

Writes work/claims.json.
"""

import argparse
import os
import re
import sys

import npx

POLARITY = ("positive", "negative")
HEDGES = ("none", "may", "suggests", "uncertain")
BASES = ("direct_measurement", "reported_statistic", "inference", "not_reported")
QUAL_TYPES = ("condition", "population", "method", "timepoint", "dose", "location",
              "comparator", "statistic")

CLAUSE_SPLIT = re.compile(r";|\s+and\s+|\s+whereas\s+|\s+while\s+", re.IGNORECASE)


def normalise_rows(answer):
    """Accept a list of claims, a paragraph→claims map, or {"claims": [...]}."""
    if isinstance(answer, dict):
        for key in ("claims", "assertions", "rows", "items"):
            if isinstance(answer.get(key), list):
                return answer[key]
        rows = []
        for para_id, items in answer.items():
            if isinstance(items, list):
                for item in items:
                    item = dict(item)
                    item.setdefault("paragraph", para_id)
                    rows.append(item)
        return rows
    if isinstance(answer, list):
        return answer
    return []


def sentence_around(paragraph_text, needle):
    """The sentence containing ``needle`` (first hit), or the whole paragraph."""
    idx = paragraph_text.lower().find(needle.lower())
    if idx < 0:
        return None
    left = max(paragraph_text.rfind(". ", 0, idx), paragraph_text.rfind("\n", 0, idx))
    rights = [k for k in (paragraph_text.find(". ", idx), paragraph_text.find("\n", idx)) if k >= 0]
    right = min(rights) + 1 if rights else len(paragraph_text)
    return paragraph_text[(0 if left < 0 else left + 2):right].strip()


def term_in_text(term, text):
    norm = npx.norm_label(term)
    if not norm:
        return False
    hay = npx.norm_label(text)
    if norm in hay:
        return True
    head = [w for w in norm.split(" ") if w][:1]
    return bool(head) and len(head[0]) >= 5 and head[0][:6] in hay


def count_predicates(statement, vocab):
    low = statement.lower()
    hits = set()
    for rel in vocab["relations"]:
        for cue in rel["cues"]["support"]:
            if cue in low:
                hits.add((rel["direction"], cue))
    return hits


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 3: apply claims")
    ap.add_argument("--source", required=True)
    ap.add_argument("--answer", required=True, help="model output: JSON array of assertions")
    ap.add_argument("--relations", default="assets/relations.json")
    ap.add_argument("--rules", default="assets/rules.json")
    ap.add_argument("--out", required=True, help="work/claims.json")
    args = ap.parse_args()

    source = npx.read_json(args.source)
    vocab = npx.load_relations(args.relations)
    rules = npx.read_json(args.rules)
    paras = npx.index_paragraphs(source)
    rows = normalise_rows(npx.read_rows(args.answer)) if not args.answer.endswith(".json") else normalise_rows(npx.read_json(args.answer))

    accepted, rejected, seen = [], [], {}
    limits = rules["claims"]

    for n, row in enumerate(rows, 1):
        reasons = []
        if not isinstance(row, dict):
            rejected.append({"row": n, "reasons": ["NOT_AN_OBJECT"]})
            continue
        para_id = str(row.get("paragraph") or "").strip()
        subject = str(row.get("subject") or "").strip()
        obj = str(row.get("object") or "").strip()
        relation_text = str(row.get("relation") or "").strip()
        statement = str(row.get("statement") or "").strip()

        if para_id not in paras:
            reasons.append("PARAGRAPH_UNKNOWN:%s" % (para_id or "empty"))
        if len(subject) < 2:
            reasons.append("SUBJECT_EMPTY")
        if len(obj) < 2:
            reasons.append("OBJECT_EMPTY")
        rel, how = npx.resolve_relation(relation_text, vocab)
        if rel is None:
            reasons.append("RELATION_UNMAPPED:%s" % (relation_text or "empty"))

        para = paras.get(para_id)
        if para and subject and not term_in_text(subject, para["text"]):
            reasons.append("SUBJECT_NOT_IN_PARAGRAPH")
        if para and obj and not term_in_text(obj, para["text"]):
            reasons.append("OBJECT_NOT_IN_PARAGRAPH")

        if not statement:
            if rel and subject and obj:
                statement = "%s %s %s" % (subject, rel["label"], obj)
        min_statement = limits["min_statement_chars"]
        if source.get("language") == "zh":
            min_statement = limits.get("min_statement_chars_zh", min_statement)
        if statement and len(statement) < min_statement:
            reasons.append("STATEMENT_TOO_SHORT:%d" % len(statement))
        if len(statement) > limits["max_statement_chars"]:
            reasons.append("STATEMENT_TOO_LONG:%d" % len(statement))
        if statement and CLAUSE_SPLIT.search(statement):
            pieces = [p for p in CLAUSE_SPLIT.split(statement) if len(p.strip()) > 12]
            if len(pieces) > 1 and len(count_predicates(statement, vocab)) >= 2:
                reasons.append("NOT_ATOMIC:%d clauses" % len(pieces))

        qualifiers = []
        for q in row.get("qualifiers") or []:
            if not isinstance(q, dict):
                reasons.append("QUALIFIER_NOT_AN_OBJECT")
                continue
            qtype = str(q.get("type") or "").strip().lower()
            qtext = str(q.get("text") or "").strip()
            if qtype not in QUAL_TYPES:
                reasons.append("QUALIFIER_TYPE_UNKNOWN:%s" % (qtype or "empty"))
                continue
            if not qtext:
                reasons.append("QUALIFIER_TEXT_EMPTY")
                continue
            if para and not term_in_text(qtext, para["text"]):
                reasons.append("QUALIFIER_NOT_IN_PARAGRAPH:%s" % qtext[:40])
                continue
            qualifiers.append({"type": qtype, "text": qtext})

        polarity = str(row.get("polarity") or "positive").lower()
        if polarity not in POLARITY:
            reasons.append("POLARITY_UNKNOWN:%s" % polarity)
            polarity = "positive"
        hedge = str(row.get("hedge") or "none").lower()
        if hedge not in HEDGES:
            reasons.append("HEDGE_UNKNOWN:%s" % hedge)
            hedge = "none"
        basis = str(row.get("confidence_basis") or "").lower()
        if basis not in BASES:
            reasons.append("CONFIDENCE_BASIS_UNKNOWN:%s" % (basis or "empty"))
            basis = "not_reported"

        if rel and rel["causal"] and basis == "inference" and hedge == "none":
            reasons.append("CAUSAL_FROM_INFERENCE")

        if reasons:
            rejected.append({"row": n, "paragraph": para_id, "subject": subject,
                             "object": obj, "relation": relation_text, "reasons": reasons})
            continue

        subj_ref, obj_ref = npx.entity_ref(subject), npx.entity_ref(obj)
        key = (subj_ref["normalized"], rel["id"], obj_ref["normalized"])
        if key in seen:
            kept = seen[key]
            kept["duplicates"] += 1
            kept["paragraphs"] = sorted(set(kept["paragraphs"]) | {para_id})
            for q in qualifiers:
                if q not in kept["qualifiers"]:
                    kept["qualifiers"].append(q)
            continue

        claim = {
            "id": "A%03d" % (len(accepted) + 1),
            "paragraph": para_id,
            "section": para["section_id"] if para else None,
            "subject": subj_ref,
            "relation": {"id": rel["id"], "label": rel["label"],
                         "direction": rel["direction"], "causal": rel["causal"],
                         "resolved_by": how, "input": relation_text},
            "object": obj_ref,
            "statement": statement,
            "qualifiers": qualifiers,
            "polarity": polarity,
            "hedge": hedge,
            "confidence_basis": basis,
            "source_sentence": sentence_around(para["text"], subject) if para else None,
            "duplicates": 1,
            "paragraphs": [para_id],
            "issues": [],
        }
        seen[key] = claim
        accepted.append(claim)

    per_para = {}
    for claim in accepted:
        per_para[claim["paragraph"]] = per_para.get(claim["paragraph"], 0) + 1
    over = {pid: c for pid, c in per_para.items() if c > limits["max_claims_per_paragraph"]}

    payload = {
        "case_id": source["case_id"],
        "counts": {"input": len(rows), "accepted": len(accepted), "rejected": len(rejected),
                   "merged": sum(c["duplicates"] - 1 for c in accepted),
                   "paragraphs_over_limit": over},
        "claims": accepted,
        "rejected": rejected,
    }
    npx.write_json(args.out, payload)
    print("CLAIMS: %d accepted, %d rejected, %d merged duplicates"
          % (len(accepted), len(rejected), payload["counts"]["merged"]))
    for r in rejected[:6]:
        print("  rejected row %s: %s" % (r["row"], ", ".join(r["reasons"])))
    return 0 if accepted else 3


if __name__ == "__main__":
    sys.exit(main())
