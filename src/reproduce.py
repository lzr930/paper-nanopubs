#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bundle validator / entrypoint for the 阅读14 Nanopublication submission.

Runs, in order: required files and frontmatter, the regression suite, the install
copy builder, the format gate, and the ARM schema validation. Exit 0 only when
every stage passes; results/run.log and results/skill_manifest.json are refreshed
either way, so a failed run still leaves evidence of what failed.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "results", "run.log")
MANIFEST = os.path.join(ROOT, "results", "skill_manifest.json")
VERSION = "1.0.0"
CHALLENGE = "product-arena-09-0e8befd4"
SKILL_NAME = "paper-nanopubs"
SKIP_DIRS = {"results", "trace", "dist", ".git", ".scratch", "__pycache__", "skills"}

REQUIRED = [
    "SKILL.md",
    "README.md",
    "CHANGELOG.md",
    "TRACE.md",
    "Dockerfile",
    "GITHUB_URL.txt",
    "requirements.txt",
    "arm_manifest.json",
    "characterization.json",
    "environment/resources.yaml",
    "references/workflow.md",
    "references/assertion-model.md",
    "references/relation-vocabulary.md",
    "references/evidence-binding.md",
    "references/serialisation.md",
    "references/qa-checks.md",
    "references/output-contract.md",
    "references/failure-handling.md",
    "scripts/npx.py",
    "scripts/intake.py",
    "scripts/render_prompt.py",
    "scripts/apply_claims.py",
    "scripts/link_evidence.py",
    "scripts/build_nanopub.py",
    "scripts/audit.py",
    "scripts/assemble.py",
    "scripts/selfcheck.py",
    "assets/relations.json",
    "assets/rules.json",
    "examples/demo-case/input/case.md",
    "examples/demo-case/output/result.json",
    "examples/demo-case/output/nanopubs.trig",
    "tests/fixtures/case-a.md",
    "tests/fixtures/case-b.md",
    "tests/fixtures/case-c.md",
    "tests/fixtures/case-a.claims.json",
    "tests/fixtures/case-b.claims.json",
    "tests/fixtures/case-c.claims.json",
    "src/build_install.py",
    "src/format_check.py",
    "src/arm_validate.py",
    "schemas/arm-manifest-v1.json",
    "schemas/characterization-v1.json",
    "schemas/trace-step-v1.json",
]


def write_manifest(passed):
    """Machine-readable inventory of the shipped package (paths + sizes)."""
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith((".pyc", ".zip")):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            files.append({"path": rel, "bytes": os.path.getsize(full)})
    install_dir = os.path.join(ROOT, "skills")
    install = []
    for dirpath, dirnames, filenames in os.walk(install_dir):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            install.append({"path": os.path.relpath(full, install_dir).replace(os.sep, "/"),
                            "bytes": os.path.getsize(full)})
    payload = {
        "skill": SKILL_NAME,
        "version": VERSION,
        "challenge": CHALLENGE,
        "passed": passed,
        "counts": {"files": len(files), "bytes": sum(f["bytes"] for f in files),
                   "install_files": len(install), "install_bytes": sum(f["bytes"] for f in install)},
        "files": files,
    }
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return payload["counts"]


def stage(name, script, lines, problems, timeout=900):
    lines.append("running %s ..." % name)
    proc = subprocess.run([sys.executable, os.path.join(ROOT, script)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    tail = [ln for ln in (proc.stdout + proc.stderr).strip().splitlines() if ln.strip()]
    for ln in tail[-4:]:
        lines.append("  " + ln.strip())
    lines.append("%s exit code: %d" % (name, proc.returncode))
    if proc.returncode != 0:
        problems.append(name)
        return False
    return True


def main():
    lines = ["paper-nanopubs bundle validation", "root=%s" % ROOT, "version=%s" % VERSION]
    problems = []

    for rel in REQUIRED:
        ok = os.path.exists(os.path.join(ROOT, rel))
        lines.append("%-48s %s" % (rel, "ok" if ok else "MISSING"))
        if not ok:
            problems.append(rel)

    skill_md = os.path.join(ROOT, "SKILL.md")
    if os.path.exists(skill_md):
        with open(skill_md, encoding="utf-8") as fh:
            text = fh.read()
        if not text.startswith("---"):
            problems.append("SKILL.md frontmatter")
            lines.append("SKILL.md frontmatter: missing")
        else:
            fm = text.split("---", 2)[1]
            for key in ("name:", "description:"):
                if key not in fm:
                    problems.append("SKILL.md " + key)
            lines.append("SKILL.md frontmatter: checked")

    if problems:
        lines.append("skipped the remaining gates because the package is incomplete")
    else:
        stage("regression suite", os.path.join("scripts", "selfcheck.py"), lines, problems)
        # Rebuild the install copy before measuring it, so the gate always measures
        # the current tree rather than a stale copy.
        if stage("install build", os.path.join("src", "build_install.py"), lines, problems, 300):
            stage("format gate", os.path.join("src", "format_check.py"), lines, problems, 300)
        stage("arm schema", os.path.join("src", "arm_validate.py"), lines, problems, 300)

    lines.append("RESULT: %s" % ("PASS" if not problems else "FAIL: " + ", ".join(problems)))
    counts = write_manifest(not problems)
    lines.append("manifest: results/skill_manifest.json (%d files, %d bytes; install %d files, %d bytes)"
                 % (counts["files"], counts["bytes"], counts["install_files"], counts["install_bytes"]))

    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines[-6:]))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
