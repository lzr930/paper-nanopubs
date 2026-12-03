#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 1 — turn the case input into work/source.json.

Accepts what the platform actually hands over: ``/input/case.json`` (which may
name a material, or inline the text), a PDF, a Markdown/TXT paper, or a
directory containing exactly one of those.

Writes:
  work/source.json         paragraphs with stable ids and character offsets
  work/intake-report.json  how the input was resolved, and what was missing

Exit codes: 0 ok, 3 unusable input (no text layer, unknown format), 4 bad args.
"""

import argparse
import json
import os
import sys

import npx


MATERIAL_KEYS = ("material", "paper", "source", "input", "file", "path", "pdf",
                 "materials", "files", "documents", "document")
TEXT_KEYS = ("text", "content", "markdown", "body")
ID_KEYS = ("case_id", "caseId", "id", "case")


def resolve_material(raw, base_dir, report):
    """Return (kind, payload) where kind is 'text' or 'path'."""
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None, None
        candidate = text if os.path.isabs(text) else os.path.join(base_dir, text)
        if os.path.exists(candidate):
            return "path", candidate
        if len(text) > 400 or "\n" in text:
            report.append("material treated as inline text (%d chars)" % len(text))
            return "text", text
        return None, None
    if isinstance(raw, dict):
        for key in TEXT_KEYS:
            if isinstance(raw.get(key), str) and raw[key].strip():
                return "text", raw[key]
        for key in MATERIAL_KEYS:
            if key in raw:
                kind, payload = resolve_material(raw[key], base_dir, report)
                if payload:
                    return kind, payload
        if raw.get("url"):
            report.append("material is a URL only; remote fetch is not attempted: %s" % raw["url"])
        return None, None
    if isinstance(raw, list):
        for item in raw:
            kind, payload = resolve_material(item, base_dir, report)
            if payload:
                return kind, payload
    return None, None


def pick_from_dir(path, report):
    prefer = (".pdf", ".md", ".txt", ".markdown")
    files = sorted(os.path.join(path, n) for n in os.listdir(path)
                   if os.path.isfile(os.path.join(path, n)))
    for ext in prefer:
        for f in files:
            if f.lower().endswith(ext):
                report.append("directory input: picked %s" % os.path.basename(f))
                return f
    return None


def load_case(path, report):
    """Return (case_id, material_kind, payload, extra_task)."""
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        base = os.path.dirname(os.path.abspath(path))
        case_id = None
        for key in ID_KEYS:
            if isinstance(data.get(key), (str, int)):
                case_id = str(data[key])
                break
        task = None
        for key in ("task", "task_md", "instruction", "question", "prompt"):
            if isinstance(data.get(key), str):
                task = data[key]
                break
        for key in MATERIAL_KEYS:
            if key in data:
                kind, payload = resolve_material(data[key], base, report)
                if payload:
                    return case_id, kind, payload, task
        # Some handovers nest everything under a wrapper object.
        for value in data.values():
            if isinstance(value, dict):
                kind, payload = resolve_material(value, base, report)
                if payload:
                    return case_id, kind, payload, task
        report.append("case.json names no material")
        return case_id, None, None, task
    if os.path.isdir(path):
        picked = pick_from_dir(path, report)
        return os.path.basename(os.path.abspath(path)), ("path" if picked else None), picked, None
    return os.path.splitext(os.path.basename(path))[0], "path", path, None


def main():
    ap = argparse.ArgumentParser(description="paper-nanopubs step 1: intake")
    ap.add_argument("--input", required=True, help="/input/case.json, a paper, or a directory")
    ap.add_argument("--out", required=True, help="work directory")
    ap.add_argument("--case-id", default=None)
    ap.add_argument("--task", default=None, help="optional task.md, stored verbatim")
    args = ap.parse_args()

    report = []
    case_id, kind, payload, task = load_case(args.input, report)
    case_id = args.case_id or case_id or "case"

    if not payload:
        npx.write_json(os.path.join(args.out, "intake-report.json"),
                       {"case_id": case_id, "ok": False, "reasons": report or ["no material found"]})
        print("INTAKE: failed — no readable material in %s" % args.input, file=sys.stderr)
        return 3

    fmt, extractor = "txt", "none"
    if kind == "text":
        text, fmt, extractor = payload, "inline", "case.json"
        source_path = "<inline:%s>" % case_id
        digest = npx.hashlib.sha256(text.encode("utf-8")).hexdigest()
    else:
        source_path = payload
        ext = os.path.splitext(payload)[1].lower()
        digest = npx.sha256_file(payload)
        if ext == ".pdf":
            try:
                text, extractor = npx.pdf_to_text(payload)
                fmt = "pdf"
            except RuntimeError as exc:
                npx.write_json(os.path.join(args.out, "intake-report.json"),
                               {"case_id": case_id, "ok": False, "reasons": report + [str(exc)]})
                print("INTAKE: failed — %s" % exc, file=sys.stderr)
                return 3
        else:
            text, fmt, extractor = npx.read_text(payload), ("md" if ext in (".md", ".markdown") else "txt"), "read_text"

    text = npx.normalise(text)
    if len(text.strip()) < 200:
        npx.write_json(os.path.join(args.out, "intake-report.json"),
                       {"case_id": case_id, "ok": False,
                        "reasons": report + ["text too short: %d chars" % len(text.strip())]})
        print("INTAKE: failed — only %d chars of text" % len(text.strip()), file=sys.stderr)
        return 3

    sections, paragraphs, title_hint = npx.segment(text)
    meta = npx.extract_metadata(text)
    if title_hint and not meta["title"]:
        meta["title"] = title_hint
        meta["title_status"] = "inferred"

    warnings = []
    if not any(sec["kind"] != "other" for sec in sections):
        warnings.append("no section titles recognised; paragraph order used as skeleton")
    if not any(p["is_table"] for p in paragraphs):
        warnings.append("no table block detected; table cells are treated as prose")
    if meta["doi_status"] == "not_reported":
        warnings.append("DOI not reported in the material")
    if meta["authors_status"] == "not_reported":
        warnings.append("author list not reported in the material")

    source = {
        "case_id": case_id,
        "title": meta["title"],
        "title_status": meta["title_status"],
        "authors": meta["authors"],
        "authors_status": meta["authors_status"],
        "year": meta["year"],
        "year_status": meta["year_status"],
        "doi": meta["doi"],
        "doi_status": meta["doi_status"],
        "language": npx_guess_language(text),
        "source": {
            "path": os.path.relpath(source_path, os.getcwd()).replace(os.sep, "/") if kind == "path" else source_path,
            "format": fmt,
            "extractor": extractor,
            "chars": len(text),
            "sha256": digest,
            "version": "sha256:" + digest[:16],
        },
        "sections": sections,
        "paragraphs": paragraphs,
        "warnings": warnings,
    }
    npx.write_json(os.path.join(args.out, "source.json"), source)
    npx.write_json(os.path.join(args.out, "intake-report.json"), {
        "case_id": case_id, "ok": True, "format": fmt, "extractor": extractor,
        "chars": len(text), "sections": len(sections), "paragraphs": len(paragraphs),
        "warnings": warnings, "notes": report,
    })
    if args.task and os.path.exists(args.task):
        npx.write_json(os.path.join(args.out, "task.json"),
                       {"path": args.task, "text": npx.read_text(args.task)[:20000]})
    elif task:
        npx.write_json(os.path.join(args.out, "task.json"), {"path": "<inline>", "text": task[:20000]})

    print("INTAKE: ok — %d paragraphs, %d sections, %d chars, %s"
          % (len(paragraphs), len(sections), len(text), meta["title_status"]))
    for w in warnings:
        print("  warning: " + w)
    return 0


def npx_guess_language(text):
    zh = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if zh == 0 and latin == 0:
        return "unknown"
    if zh > latin * 0.3:
        return "zh" if zh > latin else "mixed"
    return "en"


if __name__ == "__main__":
    sys.exit(main())
