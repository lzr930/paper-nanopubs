#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Format gate for the paper-nanopubs bundle.

Fourteen checks over the package as it will be installed: serialisation validity
(JSON, TriG), the resource types the platform precheck accepts, the vocabulary's
internal consistency, the demo case's contract, links, size limits and text
hygiene. Stdlib only. Exit 0 only when every check passes; writes
results/format-check.json and is wired into src/reproduce.py.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "results", "format-check.json")
SKILL_NAME = "paper-nanopubs"
SKIP_DIRS = {"results", "trace", "dist", ".git", ".scratch", "__pycache__"}
TEXT_EXT = (".md", ".py", ".json", ".yaml", ".yml", ".txt", ".csv")
BANNED_IN_COPY = (".jsonl", ".tsv")


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def walk(*dirs):
    for rel_dir in dirs:
        base = os.path.join(ROOT, rel_dir)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                yield os.path.join(dirpath, name)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def check_json(checks):
    bad, count = [], 0
    for path in list(walk(".")):
        if "__pycache__" in path or not path.endswith(".json"):
            continue
        count += 1
        try:
            json.loads(read(path))
        except Exception as exc:
            bad.append("%s: %s" % (rel(path), exc))
    checks.append({"check": "json-parse", "files": count, "ok": not bad, "problems": bad})


def check_yaml_shape(checks):
    problems = []
    path = os.path.join(ROOT, "environment", "resources.yaml")
    if not os.path.exists(path):
        problems.append("environment/resources.yaml missing")
    else:
        text = read(path)
        if "resources:" not in text:
            problems.append("no top-level resources list")
        if not re.search(r"(?m)^\s*-\s+name:", text):
            problems.append("no resource entries")
        if "\t" in text:
            problems.append("tab character in YAML")
    checks.append({"check": "yaml-shape", "ok": not problems, "problems": problems})


def check_frontmatter(checks):
    problems = []
    text = read(os.path.join(ROOT, "SKILL.md"))
    if not text.startswith("---"):
        problems.append("SKILL.md does not start with frontmatter")
    else:
        fm = text.split("---", 2)[1]
        if ("name: " + SKILL_NAME) not in fm:
            problems.append("frontmatter name is not " + SKILL_NAME)
        if "description: " not in fm:
            problems.append("frontmatter has no description")
        desc = fm.split("description: ", 1)[1].split("\n")[0].strip()
        if len(desc) < 40:
            problems.append("description too short to trigger reliably")
    checks.append({"check": "skill-frontmatter", "ok": not problems, "problems": problems})


def check_readme_shape(checks):
    problems = []
    text = read(os.path.join(ROOT, "README.md"))
    sections = re.findall(r"(?m)^##\s+(\d+)\.", text)
    if len(sections) < 6:
        problems.append("README has %d numbered sections, expected at least 6" % len(sections))
    for marker in ("## 1.", "## 2.", "## 3."):
        if marker not in text:
            problems.append("README missing " + marker)
    if "GITHUB_URL" not in text and "github.com" not in text:
        problems.append("README does not link the repository")
    checks.append({"check": "readme-shape", "sections": len(sections),
                   "ok": not problems, "problems": problems})


def check_links(checks):
    problems, scanned = [], 0
    for path in walk("."):
        if not path.endswith(".md"):
            continue
        scanned += 1
        base = os.path.dirname(path)
        for target in re.findall(r"\[[^\]]+\]\(([^)#]+)\)", read(path)):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            target = target.strip("<>").split("#")[0]
            if not target:
                continue
            if not os.path.exists(os.path.normpath(os.path.join(base, target))):
                problems.append("%s → %s" % (rel(path), target))
    checks.append({"check": "markdown-links", "files": scanned, "ok": not problems,
                   "problems": problems})


def check_install_size(checks):
    install = os.path.join(ROOT, "skills")
    problems, files, total = [], 0, 0
    if not os.path.isdir(install):
        problems.append("skills/ missing; run src/build_install.py")
    else:
        for path in walk("skills"):
            size = os.path.getsize(path)
            files += 1
            total += size
            if size > 500 * 1024:
                problems.append("%s is %d bytes > 500KB" % (rel(path), size))
            if not path.lower().endswith(TEXT_EXT):
                problems.append("%s is not a text resource" % rel(path))
            if os.path.islink(path):
                problems.append("%s is a symlink" % rel(path))
        if files > 50:
            problems.append("%d files > 50" % files)
        if total > 2 * 1024 * 1024:
            problems.append("%d bytes > 2MB" % total)
    checks.append({"check": "install-package-size", "files": files, "bytes": total,
                   "ok": not problems, "problems": problems})


def check_resource_types(checks):
    problems = []
    root = os.path.join(ROOT, "skills")
    for path in walk("skills") if os.path.isdir(root) else []:
        if path.lower().endswith(BANNED_IN_COPY):
            problems.append(rel(path))
    checks.append({"check": "resource-types", "ok": not problems,
                   "problems": ["unsupported resource type: " + p for p in problems]})


def check_relation_vocab(checks):
    problems = []
    vocab = json.loads(read(os.path.join(ROOT, "assets", "relations.json")))
    ids = set()
    for relation in vocab["relations"]:
        rid = relation.get("id")
        if not rid:
            problems.append("a relation has no id")
            continue
        if rid in ids:
            problems.append("duplicate relation id " + rid)
        ids.add(rid)
        for key in ("label", "definition", "direction", "cues", "aliases"):
            if key not in relation:
                problems.append("%s has no %s" % (rid, key))
        if relation.get("direction") not in ("increase", "decrease", "neutral"):
            problems.append("%s has direction %s" % (rid, relation.get("direction")))
        if not relation.get("cues", {}).get("support"):
            problems.append("%s has no support cues" % rid)
        inv = relation.get("inverse")
        if inv and inv not in ids and inv not in {r.get("id") for r in vocab["relations"]}:
            problems.append("%s points at unknown inverse %s" % (rid, inv))
    rules = json.loads(read(os.path.join(ROOT, "assets", "rules.json")))
    for key in ("claims", "evidence", "confidence"):
        if key not in rules:
            problems.append("rules.json has no %s block" % key)
    checks.append({"check": "relation-vocabulary", "relations": len(ids),
                   "ok": not problems, "problems": problems})


def check_manifest_paths(checks):
    problems = []
    manifest = json.loads(read(os.path.join(ROOT, "arm_manifest.json")))
    for artifact in manifest.get("execution", {}).get("artifacts", []):
        if not os.path.exists(os.path.join(ROOT, artifact["path"])):
            problems.append("artifact missing: " + artifact["path"])
    log_path = manifest.get("execution", {}).get("log_path")
    if log_path and not os.path.exists(os.path.join(ROOT, log_path)):
        problems.append("log missing: " + log_path)
    # `characterization` is a pointer object ({path}); `trace` is either a pointer
    # or the v1.1 object ({files, step_count}), so both shapes must resolve.
    pointers = []
    char_target = manifest.get("characterization")
    if isinstance(char_target, dict) and char_target.get("path"):
        pointers.append(("characterization", char_target["path"]))
    trace_target = manifest.get("trace")
    if isinstance(trace_target, str):
        pointers.append(("trace", trace_target))
    elif isinstance(trace_target, dict):
        for path in trace_target.get("files") or []:
            pointers.append(("trace", path))
    for key, path in pointers:
        if not os.path.exists(os.path.join(ROOT, path)):
            problems.append("%s missing: %s" % (key, path))
    checks.append({"check": "arm-manifest-paths", "ok": not problems, "problems": problems})


def check_trace(checks):
    problems, rows = [], 0
    path = os.path.join(ROOT, "trace", "trace.jsonl")
    if not os.path.exists(path):
        problems.append("trace/trace.jsonl missing")
    else:
        orders, last_ts = [], None
        for i, line in enumerate(read(path).splitlines(), 1):
            if not line.strip():
                continue
            rows += 1
            try:
                step = json.loads(line)
            except Exception as exc:
                problems.append("line %d: %s" % (i, exc))
                continue
            if "step_order" not in step or "timestamp" not in step:
                problems.append("line %d lacks step_order/timestamp" % i)
            orders.append(step.get("step_order"))
            if last_ts and step.get("timestamp", "") < last_ts:
                problems.append("line %d goes back in time" % i)
            last_ts = step.get("timestamp", last_ts)
        if orders != sorted(orders) or len(set(orders)) != len(orders):
            problems.append("step_order is not strictly increasing")
    checks.append({"check": "trace-format", "rows": rows, "ok": not problems, "problems": problems})


def check_text_hygiene(checks):
    problems = []
    for path in walk("."):
        if not path.lower().endswith(TEXT_EXT) or "__pycache__" in path:
            continue
        raw = open(path, "rb").read()
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append(rel(path) + " has a BOM")
        if b"\r\n" in raw:
            problems.append(rel(path) + " has CRLF line endings")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(rel(path) + " is not UTF-8")
        if re.search(rb"[A-Za-z]:\\\\", raw) and not path.endswith(("selfcheck.py", "format_check.py")):
            problems.append(rel(path) + " contains a Windows absolute path")
    checks.append({"check": "text-hygiene", "ok": not problems, "problems": problems})


def check_demo_case(checks):
    problems = []
    base = os.path.join(ROOT, "examples", "demo-case")
    result_path = os.path.join(base, "output", "result.json")
    if not os.path.exists(result_path):
        problems.append("examples/demo-case/output/result.json missing")
        checks.append({"check": "demo-case", "ok": False, "problems": problems})
        return
    result = json.loads(read(result_path))
    for key in ("case_id", "status", "task", "paper", "source", "assertions", "counts",
                "qa", "uncertainty", "change_log", "outputs", "skill"):
        if key not in result:
            problems.append("result.json missing " + key)
    if result.get("status") not in ("success", "partial", "failed"):
        problems.append("status is not one of success/partial/failed")
    assertions = result.get("assertions") or []
    if len(assertions) < 20:
        problems.append("demo carries %d assertions, the sample set should be at least 20" % len(assertions))
    for assertion in assertions:
        for key in ("id", "paragraph", "nanopub_id", "statement", "subject", "relation",
                    "object", "evidence", "confidence", "confidence_basis"):
            if key not in assertion:
                problems.append("%s missing %s" % (assertion.get("id", "?"), key))
        ev = assertion.get("evidence") or {}
        if not ev.get("quote"):
            problems.append("%s has no quote" % assertion.get("id"))
        elif not re.match(r"^P\d{3} §S\d{2} @\d+-\d+$", ev.get("locator") or ""):
            problems.append("%s locator is malformed" % assertion.get("id"))
        if not re.match(r"^RA[A-Za-z0-9_\-]{20,}$", assertion.get("nanopub_id") or ""):
            problems.append("%s identifier is not RA-prefixed" % assertion.get("id"))
    for name in ("note", "nanopubs.json", "nanopubs.trig", "claims.csv", "evidence.md"):
        if name == "note":
            continue
        if not os.path.exists(os.path.join(base, "output", name)):
            problems.append("demo output missing " + name)
    checks.append({"check": "demo-case", "assertions": len(assertions),
                   "ok": not problems, "problems": problems})


def check_trig(checks):
    problems = []
    path = os.path.join(ROOT, "examples", "demo-case", "output", "nanopubs.trig")
    if not os.path.exists(path):
        problems.append("demo nanopubs.trig missing")
        checks.append({"check": "trig-shape", "ok": False, "problems": problems})
        return
    text = read(path)
    opens, closes = text.count("{"), text.count("}")
    if opens != closes:
        problems.append("unbalanced braces: %d { vs %d }" % (opens, closes))
    blocks = text.count("np:Nanopublication ;")
    for suffix in ("#assertion>", "#provenance>", "#pubinfo>"):
        if text.count(suffix) < blocks:
            problems.append("fewer than one %s graph per nanopublication" % suffix)
    for prefix in ("@prefix np:", "@prefix npx:", "@prefix rel:", "@prefix prov:"):
        if prefix not in text:
            problems.append("missing " + prefix)
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("npx:", "_:")) and not stripped.endswith((".", ";")) and "{" not in stripped:
            problems.append("statement does not end with a dot: " + stripped[:60])
            break
    # Each identifier appears once as a graph label and once per head-graph triple
    # that points at it, so occurrences are not the count — distinct ids are.
    ids = re.findall(r"nanopubs?/np/(RA[A-Za-z0-9_\-]+)#assertion>", text)
    distinct = sorted(set(ids))
    if len(distinct) != blocks:
        problems.append("%d distinct identifiers for %d nanopublications" % (len(distinct), blocks))
    heads = re.findall(r"(?m)^<[^>]*/np/(RA[A-Za-z0-9_\-]+)> \{", text)
    if len(set(heads)) != len(heads):
        problems.append("two nanopublications share an identifier")
    checks.append({"check": "trig-shape", "nanopublications": blocks,
                   "ok": not problems, "problems": problems})


def main():
    checks = []
    check_json(checks)
    check_yaml_shape(checks)
    check_frontmatter(checks)
    check_readme_shape(checks)
    check_links(checks)
    check_install_size(checks)
    check_resource_types(checks)
    check_relation_vocab(checks)
    check_manifest_paths(checks)
    check_trace(checks)
    check_text_hygiene(checks)
    check_demo_case(checks)
    check_trig(checks)

    failed = [c for c in checks if not c["ok"]]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"passed": not failed, "checks": checks}, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    for check in checks:
        print("  %-24s %s" % (check["check"], "ok" if check["ok"] else "FAIL"))
        for problem in check["problems"][:5]:
            print("      " + str(problem))
    print("FORMAT RESULT: %s" % ("PASS" if not failed else "FAIL"))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
