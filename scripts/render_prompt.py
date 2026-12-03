#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 2 — render the extraction prompt for each paragraph.

One prompt per paragraph keeps the model's attention on a single block of text
and makes a partial answer cheap to retry. ``--print P003`` writes one prompt to
stdout so an agent can pipe it straight into a model call.

Output: work/prompts/_system.md, work/prompts/P001.md, ... and work/prompt-index.json
"""

import argparse
import json
import os
import sys

import npx


SYSTEM = """You extract atomic scientific assertions from one paragraph of a paper.

Return JSON only: an array of assertion objects. No prose, no markdown fence.

Each object has exactly these keys:
  "paragraph"        string, the paragraph id you were given (for example "P003")
  "subject"          string, the entity or quantity the claim is about, as named in the text
  "relation"         string, one id from the RELATION LIST below
  "object"           string, the entity, quantity or process the relation points at
  "statement"        string, one sentence that reads true on its own, no "and" joining two claims
  "qualifiers"       array of {"type": one of condition|population|method|timepoint|dose|location|comparator|statistic, "text": string}
  "polarity"         "positive" or "negative"
  "hedge"            "none" | "may" | "suggests" | "uncertain"
  "confidence_basis" "direct_measurement" | "reported_statistic" | "inference" | "not_reported"

Rules:
1. One assertion per object. A sentence that says two things becomes two objects.
   "X increased and Y fell" is two assertions, not one.
2. Keep conditions, doses, temperatures, populations and timepoints as qualifiers.
   Dropping a condition widens the claim, which is worse than omitting it.
3. Copy entity names from the text. Do not add species, units or qualifiers the
   text does not contain.
4. If the paragraph reports a measurement, the assertion is about that measurement
   (relation "has_value" or the quantitative relation), not about the paper.
5. If the paragraph contains no falsifiable assertion (background chatter, a
   definition, a figure caption with no result), return [].
6. If the text hedges ("may", "suggests", "appears to"), set "hedge" to that value.
   Never upgrade a hedge to a bare assertion.
7. "confidence_basis" describes where the number or direction comes from:
   direct_measurement (the study measured it), reported_statistic (a test or fit
   is reported), inference (you combined two sentences), not_reported (the text is
   silent about it).
"""


def relation_list(vocab):
    lines = ["RELATION LIST (use the id on the left, never a synonym of your own):"]
    for rel in vocab["relations"]:
        lines.append("- %-16s %s" % (rel["id"], rel["definition"]))
    return "\n".join(lines)


def paragraph_prompt(para, system, vocab):
    head = ["## Paragraph %s (section %s)" % (para["id"], para["section_id"])]
    if para.get("is_table"):
        head.append("This block is a table. Treat each row as its own measurement; keep the")
        head.append("column header in a qualifier of type \"method\" or in the statement.")
    head.append("")
    head.append("```text")
    head.append(para["text"])
    head.append("```")
    head.append("")
    head.append("Return the JSON array now. Empty array if there is no falsifiable assertion.")
    return "\n".join(head) + "\n"


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 2: render prompts")
    ap.add_argument("--source", required=True)
    ap.add_argument("--relations", default="assets/relations.json")
    ap.add_argument("--out", required=True, help="work/prompts directory")
    ap.add_argument("--only", default=None, help="render a single paragraph id")
    ap.add_argument("--print", dest="print_id", default=None, help="print one prompt to stdout")
    args = ap.parse_args()

    source = npx.read_json(args.source)
    vocab = npx.load_relations(args.relations)
    system = SYSTEM + "\n" + relation_list(vocab) + "\n"

    paragraphs = source["paragraphs"]
    if args.only or args.print_id:
        wanted = args.only or args.print_id
        paragraphs = [p for p in paragraphs if p["id"] == wanted]
        if not paragraphs:
            print("PROMPT: no such paragraph %s" % wanted, file=sys.stderr)
            return 4

    if args.print_id:
        sys.stdout.write(system + "\n" + paragraph_prompt(paragraphs[0], system, vocab))
        return 0

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "_system.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(system)
    index = []
    for para in paragraphs:
        name = para["id"] + ".md"
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(system + "\n" + paragraph_prompt(para, system, vocab))
        index.append({"paragraph": para["id"], "section": para["section_id"],
                      "path": "prompts/" + name, "chars": len(para["text"]),
                      "is_table": para["is_table"]})
    npx.write_json(os.path.join(os.path.dirname(args.out.rstrip("/\\")), "prompt-index.json"),
                   {"case_id": source["case_id"], "count": len(index), "prompts": index})
    print("PROMPTS: %d rendered → %s" % (len(index), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
