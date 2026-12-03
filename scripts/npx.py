#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Core helpers for the paper-nanopubs skill.

One module, standard library only: text intake, paragraph segmentation with
stable ids and character offsets, paper metadata, entity normalisation, the
controlled relation vocabulary, minimal-evidence search, and the TriG
serialiser that carries a content-derived identifier.

Design rules that the rest of the pipeline relies on:

* Every offset is a character offset into the *normalised* source text that is
  stored in work/source.json, so a reader can slice the text and get the quote
  back byte for byte.
* Nothing here invents content. Missing metadata becomes null and is reported,
  never guessed.
"""

import base64
import hashlib
import json
import os
import re
import unicodedata

VERSION = "1.0.0"
NP_NS = "https://w3id.org/paper-nanopubs/ns#"
REL_NS = "https://w3id.org/paper-nanopubs/relation/"
ENT_NS = "https://w3id.org/paper-nanopubs/entity/"
NP_BASE = "https://w3id.org/paper-nanopubs/np/"

# ---------------------------------------------------------------- text intake

def read_text(path):
    """Read a text-ish file, trying the encodings a real paper dump arrives in."""
    raw = open(path, "rb").read()
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def pdf_to_text(path):
    """Extract PDF text with whatever is installed; fail loudly when nothing is.

    A scanned PDF has no text layer. That is a real, reportable condition, not
    something to paper over with an empty string.
    """
    import shutil
    import subprocess

    if shutil.which("pdftotext"):
        proc = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                              capture_output=True, text=True)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout, "pdftotext"
    try:
        import pypdf
        reader = pypdf.PdfReader(path)
        chunks = [(page.extract_text() or "") for page in reader.pages]
        text = "\n\n".join(chunks)
        if text.strip():
            return text, "pypdf"
    except Exception:
        pass
    raise RuntimeError("no text layer extracted from PDF (scanned or encrypted?)")


def normalise(text):
    """Canonical text: NFC, tabs to spaces, no trailing spaces, single blank lines."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    text = re.sub(r"[ \u00a0]+", " ", text)
    lines = [ln.rstrip() for ln in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


# ---------------------------------------------------------------- metadata

DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def extract_metadata(text):
    """Title, authors, year, DOI — each either a value or an explicit null.

    ``status`` says where a value came from: ``reported`` (a labelled field),
    ``inferred`` (a positional guess) or ``not_reported``.
    """
    head = text[:1500]
    meta = {"title": None, "title_status": "not_reported", "authors": [],
            "authors_status": "not_reported", "year": None, "year_status": "not_reported",
            "doi": None, "doi_status": "not_reported"}

    doi = DOI_RE.search(text)
    if doi:
        meta["doi"] = doi.group(0).rstrip(".,;)")
        meta["doi_status"] = "reported"

    labelled = re.search(r"(?im)^\s*(?:published|accepted|received|year|date)\s*[:\-]?\s*.*?((?:19|20)\d{2})", head)
    year = labelled.group(1) if labelled else None
    if year:
        meta["year"] = int(year)
        meta["year_status"] = "reported"
    else:
        years = [int(m.group(0)) for m in YEAR_RE.finditer(head)]
        if years:
            meta["year"] = max(years)
            meta["year_status"] = "inferred"

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if lines:
        first = lines[0]
        if len(first) <= 200 and not first.endswith(".") and not first.lower().startswith(("abstract", "doi")):
            meta["title"] = first.lstrip("# ").strip()
            meta["title_status"] = "inferred"
        for cand in lines[1:6]:
            if re.search(r"(?i)\b(authors?|by)\b", cand) and ":" in cand:
                meta["authors"] = split_authors(cand.split(":", 1)[1])
                meta["authors_status"] = "reported"
                break
        if not meta["authors"]:
            for cand in lines[1:4]:
                if is_author_line(cand):
                    meta["authors"] = split_authors(cand)
                    meta["authors_status"] = "inferred"
                    break
    return meta


def is_author_line(line):
    if len(line) > 240 or line.endswith((".", "?", "!", "。")):
        return False
    if re.search(r"[\u4e00-\u9fff]", line):
        return bool(re.search(r"[、,，]", line)) and len(line) <= 80
    if not re.search(r"[A-Z][a-z]+", line):
        return False
    return len(split_authors(line)) >= 2 or bool(re.search(r"(?i)\band\b", line))


def split_authors(line):
    line = re.sub(r"(?i)^\s*(authors?|by)\s*[:\-]\s*", "", line)
    parts = re.split(r",\s*|\s+and\s+|;\s*|、|，", line)
    out = []
    for part in parts:
        part = re.sub(r"[\d\*†‡§¶]+", "", part).strip(" .")
        if 2 <= len(part) <= 60 and re.search(r"[A-Za-z\u4e00-\u9fff]", part):
            out.append(part)
    return out[:20]


# ---------------------------------------------------------------- segmentation

HEADING_NUM = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]?\s+(\S.{0,90})$")
HEADING_CN = re.compile(r"^\s*[（(]?([一二三四五六七八九十]+)[）)、.]\s*(.{1,40})$")

KIND_CUES = [
    ("abstract", ("abstract", "summary", "摘要")),
    ("introduction", ("introduction", "background", "引言", "前言")),
    ("method", ("method", "material", "experimental", "procedure", "methodology", "方法", "材料")),
    ("result", ("result", "finding", "结果")),
    ("discussion", ("discussion", "讨论")),
    ("conclusion", ("conclusion", "concluding", "结论")),
    ("limitation", ("limitation", "caveat", "局限", "不足")),
    ("reference", ("reference", "bibliography", "参考文献")),
    ("acknowledgement", ("acknowledg", "致谢")),
    ("appendix", ("appendix", "supplementary", "附录")),
]


def norm_title(title):
    return re.sub(r"[\s\W_]+", "", (title or "").lower())


BARE_HEADINGS = ("abstract", "summary", "references", "bibliography", "acknowledgements",
                 "acknowledgments", "摘要", "参考文献", "致谢")


def classify_title(title):
    low = title.lower()
    for kind, cues in KIND_CUES:
        if any(cue in low for cue in cues):
            return kind
    return "other"


def heading_of(line):
    """Return (level, title) when the line is a heading, else None."""
    stripped = line.strip()
    if not stripped or len(stripped) > 120:
        return None
    if stripped.startswith("#"):
        level = len(stripped) - len(stripped.lstrip("#"))
        return level, stripped.lstrip("# ").strip()
    m = HEADING_CN.match(stripped)
    if m:
        # "一、方法" is a top-level body section; "（一）地点" is one of its subsections.
        level = 3 if stripped[0] in "（(" else 2
        return level, m.group(2).strip()
    m = HEADING_NUM.match(stripped)
    if m and not stripped.endswith((".", ";", ",")):
        level = m.group(1).count(".") + 1
        return level, stripped
    if stripped.lower().strip(" :：") in BARE_HEADINGS and len(stripped) <= 30:
        return 2, stripped.strip(" :：")
    return None


def is_table_block(block):
    lines = [ln for ln in block.split("\n") if ln.strip()]
    if len(lines) < 2:
        return False
    piped = sum(1 for ln in lines if ln.count("|") >= 2)
    return piped >= max(2, len(lines) - 1)


def segment(text):
    """Split normalised text into sections and paragraphs with stable ids.

    Paragraph ids are positional (P001...) and section ids S01...; both are stable
    for a given normalised text, which is what makes a locator reproducible
    without storing the quote twice. Front matter before the first heading lands
    in a synthetic S00 so it cannot masquerade as part of the abstract.
    """
    paragraphs, sections = [], []
    block_lines, block_start = [], 0
    title_hint = None
    seen_heading = False

    def flush(end_pos):
        nonlocal block_lines
        if not block_lines:
            return
        chunk = "\n".join(block_lines).strip("\n")
        if chunk.strip():
            paragraphs.append({
                "id": "P%03d" % (len(paragraphs) + 1),
                "section_id": None,
                "text": chunk,
                "start": block_start,
                "end": end_pos,
                "is_table": is_table_block(chunk),
            })
        block_lines = []

    pos = 0
    for line in text.split("\n"):
        line_end = pos + len(line)
        head = heading_of(line)
        if head:
            flush(pos)
            level, title = head
            if not seen_heading and level == 1 and len(title) <= 220:
                # The first H1 is the document title, not a section of the body.
                title_hint = title
                seen_heading = True
                block_start = line_end + 1
                pos = line_end + 1
                continue
            seen_heading = True
            if (sections and not sections[-1]["has_content"]
                    and sections[-1]["level"] >= level
                    and norm_title(sections[-1]["title"]) == norm_title(title)):
                # Only a repeated heading of the same name is dropped. An empty
                # parent that is followed by its own subsections ("2 Methods" then
                # "2.1 Site") must stay: it is the structural parent.
                sections.pop()
            sections.append({"id": "S%02d" % (len(sections) + 1), "level": level,
                             "title": title, "kind": classify_title(title),
                             "parent": None, "heading_start": pos, "start": line_end + 1,
                             "paragraphs": [], "has_content": False})
            block_start = line_end + 1
        elif not line.strip():
            flush(pos)
            block_start = line_end + 1
        else:
            if not block_lines:
                block_start = pos
            block_lines.append(line)
            if sections:
                sections[-1]["has_content"] = True
        pos = line_end + 1
    flush(pos)

    if not sections:
        sections.append({"id": "S01", "level": 1, "title": "full text", "kind": "body",
                         "parent": None, "heading_start": 0, "start": 0,
                         "paragraphs": [], "has_content": True})

    # Front matter: paragraphs that start before the first heading.
    front = [p for p in paragraphs if p["start"] < sections[0]["start"]]
    if front:
        sections.insert(0, {"id": "S00", "level": 1, "title": "front matter", "kind": "front",
                            "parent": None, "heading_start": 0, "start": 0,
                            "paragraphs": [], "has_content": True})

    for para in paragraphs:
        owner = None
        for sec in sections:
            if sec["start"] <= para["start"]:
                owner = sec
        if owner is None:
            owner = sections[0]
        para["section_id"] = owner["id"]
        owner["paragraphs"].append(para["id"])
        if owner["kind"] == "front":
            para["front_matter"] = True

    # Parent is the nearest preceding section with a smaller level.
    for i, sec in enumerate(sections):
        for prev in reversed(sections[:i]):
            if prev["level"] < sec["level"]:
                sec["parent"] = prev["id"]
                break

    by_id = {sec["id"]: sec for sec in sections}
    for sec in sections:
        if sec["kind"] == "other" and sec["level"] > 1:
            parent = by_id.get(sec["parent"])
            if parent and parent["kind"] not in ("other", "front"):
                sec["kind"] = parent["kind"]
                sec["kind_inherited"] = True

    for i, sec in enumerate(sections):
        sec["end"] = sections[i + 1]["heading_start"] if i + 1 < len(sections) else len(text)
        sec["chars"] = max(0, sec["end"] - sec["start"])
        sec.pop("has_content", None)
    return sections, paragraphs, title_hint


# ---------------------------------------------------------------- entities

STOP = set("""a an the of in on at to for from by with without into over under between among
is are was were be been being this that these those it its their they we our as than then
and or but not no more most less least very can could may might should would has have had
""".split())


def norm_label(label):
    low = unicodedata.normalize("NFKC", label or "").lower()
    low = re.sub(r"[^\w\s°%\-]", " ", low)
    low = re.sub(r"\s+", " ", low).strip()
    words = low.split(" ")
    out = []
    for w in words:
        if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
            w = w[:-1]
        out.append(w)
    return " ".join(out)


def slug(label):
    s = norm_label(label)
    s = re.sub(r"[^\w\-]+", "-", s.replace(" ", "-"))
    return re.sub(r"-{2,}", "-", s).strip("-")[:48] or "entity"


def entity_ref(label):
    norm = norm_label(label)
    digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:8]
    return {"label": label.strip(), "normalized": norm,
            "uri": ENT_NS + slug(label) + "-" + digest}


# ---------------------------------------------------------------- vocabulary

def load_relations(path):
    return json.load(open(path, encoding="utf-8"))


def resolve_relation(free_text, vocab):
    """Map a model's free-text relation onto the controlled vocabulary.

    Exact id/alias first, then cue overlap. Returning None is a real outcome:
    an unmapped relation is reported, not silently coerced.
    """
    low = (free_text or "").strip().lower().replace("-", "_").replace(" ", "_")
    for rel in vocab["relations"]:
        if low == rel["id"] or low in [a.lower() for a in rel.get("aliases", [])]:
            return rel, "exact"
    # Inflection tolerance, not substring tolerance: "lowered" and "increases"
    # may map onto their lemmas, but "boosts_magic" must stay unmapped so an
    # invented relation is reported instead of quietly coerced.
    for rel in vocab["relations"]:
        for alias in rel.get("aliases", []):
            alias_low = alias.lower()
            if low == alias_low or low in _verb_forms(alias_low):
                return rel, "alias_form"
    return None, "unmapped"


def _verb_forms(word):
    forms = {word, word + "s", word + "es", word + "ed", word + "ing"}
    if word.endswith("e"):
        forms.add(word + "d")
        forms.add(word[:-1] + "ing")
    if word.endswith("s") and len(word) > 3:
        forms.add(word[:-1])
    if word.endswith("y"):
        forms.add(word[:-1] + "ies")
        forms.add(word[:-1] + "ied")
    return forms


def cue_hits(text, cues):
    low = text.lower()
    return [c for c in cues if c in low]


# ---------------------------------------------------------------- evidence

def key_terms(claim, relations):
    """Terms the evidence must contain for the quote to actually support the claim."""
    terms = [claim["subject"]["label"], claim["object"]["label"]]
    for q in claim.get("qualifiers") or []:
        if q.get("text"):
            terms.append(q["text"])
    out = []
    for term in terms:
        norm = norm_label(term)
        if not norm:
            continue
        if all(w in STOP for w in norm.split(" ")):
            continue
        out.append(term)
    return out


def _term_variants(term):
    """Surface forms of a term, for searching raw paragraph text.

    ``norm_label`` replaces punctuation with spaces, so "16.8" becomes "16 8" and
    would never match the text it came from. The raw lowercase form is therefore
    kept alongside the normalised one; numbers and units only match through it.
    """
    raw = re.sub(r"\s+", " ", (term or "").strip().lower()).strip(" .")
    norm = norm_label(term)
    words = [w for w in norm.split(" ") if w]
    variants = {raw, norm}
    if words:
        variants.add(words[0][:8] if len(words[0]) > 8 else words[0])
    return {v for v in variants if len(v) >= 2}


SENT_END = re.compile(r"[.!?](?=\s+[A-Z0-9\"(\[]|\s*$)|[。！？]")


def split_sentences(text):
    """Sentence spans, tolerant of decimals and units.

    "16.8 cmol" must not split at the decimal point, so a boundary needs a
    following capitalised or numeric word (or end of text).
    """
    spans, start = [], 0
    for m in SENT_END.finditer(text):
        spans.append((start, m.end()))
        start = m.end()
    if start < len(text) and text[start:].strip():
        spans.append((start, len(text)))
    return spans or [(0, len(text))]


def locate_terms(paragraph_text, terms):
    """First occurrence of each term, as (span or None)."""
    low = paragraph_text.lower()
    spans, missing = [], []
    for term in terms:
        hit = None
        for variant in sorted(_term_variants(term), key=len, reverse=True):
            i = low.find(variant)
            if i >= 0:
                hit = (i, i + len(variant), term)
                break
        if hit:
            spans.append(hit)
        else:
            missing.append(term)
    return spans, missing


def find_evidence_span(paragraph_text, terms, max_chars=420):
    """Smallest run of whole sentences that contains every term.

    Sentence granularity is deliberate. A clause cut can start mid-sentence and
    read as a cherry-pick; a sentence run is what a reviewer can check by eye and
    what the offsets in the locator point at.
    """
    spans, missing = locate_terms(paragraph_text, terms)
    if not spans:
        return {"start": None, "end": None, "missing": missing or terms,
                "sentences": 0, "coverage": 0.0}
    sentences = split_sentences(paragraph_text)
    need = len(spans)
    best = None
    for i in range(len(sentences)):
        for j in range(i, len(sentences)):
            lo, hi = sentences[i][0], sentences[j][1]
            if best is not None and (hi - lo) >= (best[1] - best[0]):
                continue
            piece = paragraph_text[lo:hi].lower()
            if all(any(v in piece for v in _term_variants(t)) for _, _, t in spans):
                best = (lo, hi, j - i + 1)
                break
    if best is None:
        lo = min(s[0] for s in spans)
        hi = max(s[1] for s in spans)
        best = (lo, hi, len(sentences))
    lo, hi, count = best
    while lo < hi and paragraph_text[lo] in " \n":
        lo += 1
    while hi > lo and paragraph_text[hi - 1] in " \n":
        hi -= 1
    covered = len([1 for _, _, t in spans])
    return {"start": lo, "end": hi, "missing": missing,
            "sentences": count,
            "coverage": round(covered / float(len(terms)), 3) if terms else 1.0}


CLAUSE_DELIM = re.compile(r"[;,]\s+|\s+(?:but|whereas|while)\s+")


def clause_around(text, idx):
    """The comma/semicolon-delimited clause that contains position ``idx``."""
    start = 0
    for m in CLAUSE_DELIM.finditer(text[:idx]):
        start = m.end()
    m = CLAUSE_DELIM.search(text, idx)
    end = m.start() if m else len(text)
    return text[start:end], start, end


def governing_cue(quote, obj_pos, support, contradict):
    """The nearest predicate cue before the object, falling back to just after it.

    In English the predicate precedes its object, so "raised CEC and lowered
    available Cd" governs ``CEC`` with "raise" and ``available Cd`` with "lower".
    Deciding direction on the whole quote instead would call both claims wrong.
    """
    low = quote.lower()
    best = None
    for kind, cues in (("support", support), ("contradict", contradict)):
        for cue in cues:
            start = 0
            while True:
                i = low.find(cue, start)
                if i < 0:
                    break
                start = i + 1
                if i <= obj_pos:
                    dist = obj_pos - i
                    if best is None or dist < best[0]:
                        best = (dist, kind, cue)
    if best:
        return best[1], best[2]
    for kind, cues in (("support", support), ("contradict", contradict)):
        for cue in cues:
            i = low.find(cue, obj_pos)
            if 0 <= i - obj_pos <= 60:
                return kind, cue
    return None, None


HEDGES = ("may", "might", "could", "suggest", "suggests", "suggesting", "appears", "可能", "提示", "推测", "说明", "提示性",
          "appear", "likely", "unlikely", "possible", "possibly", "potentially",
          "indicate", "indicates", "propose", "hypothes", "we speculate", "putative",
          "seems", "seem", "tend", "tends", "presumably")
CAUSAL_CUES = ("cause", "caused", "causes", "because", "due to", "led to", "leads to",
               "resulted in", "results in", "attributable", "driven by", "therefore",
               "as a result", "consequently", "so that", "upstream of", "downstream of",
               "depend", "mediat", "in turn", "导致", "引起", "使得", "由于", "因而", "因此", "说明")
CORRELATION_CUES = ("correlat", "associated", "association", "related to", "relationship",
                    "linked to", "co-occur")


def hedge_in(text):
    low = text.lower()
    return [h for h in HEDGES if h in low]


# ---------------------------------------------------------------- serialisation

PREFIXES = {
    "np": "http://www.nanopub.org/nschema#",
    "npx": NP_NS,
    "rel": REL_NS,
    "prov": "http://www.w3.org/ns/prov#",
    "dct": "http://purl.org/dc/terms/",
    "pav": "http://purl.org/pav/",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}


def esc(literal):
    return str(literal).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _triple_lines(pairs):
    return sorted("    %s %s %s ." % (s, p, o) for s, p, o in pairs)


def np_graphs(rec):
    """Build the three named graphs of one nanopublication as triple tuples."""
    a_id = rec["assertion"]["id"]
    assertion_uri = "<%s#assertion>" % rec["uri"]
    prov_uri = "<%s#provenance>" % rec["uri"]
    pub_uri = "<%s#pubinfo>" % rec["uri"]

    assertion = [
        ("npx:%s" % a_id, "a", "npx:Assertion"),
        ("npx:%s" % a_id, "npx:subject", "<%s>" % rec["assertion"]["subject"]["uri"]),
        ("npx:%s" % a_id, "npx:relation", "<%s%s>" % (REL_NS, rec["assertion"]["relation"]["id"])),
        ("npx:%s" % a_id, "npx:object", "<%s>" % rec["assertion"]["object"]["uri"]),
        ("npx:%s" % a_id, "npx:polarity", '"%s"' % rec["assertion"]["polarity"]),
        ("npx:%s" % a_id, "npx:statement", '"%s"' % esc(rec["assertion"]["statement"])),
        ("npx:%s" % a_id, "npx:statedIn", "npx:%s" % rec["assertion"]["paragraph"]),
        ("npx:%s" % rec["assertion"]["paragraph"], "a", "npx:Paragraph"),
        ("npx:%s" % rec["assertion"]["paragraph"], "npx:locator", '"%s"' % esc(rec["evidence"]["locator"] or "")),
        ("npx:%s" % rec["assertion"]["paragraph"], "npx:sourceDocument", "_:doc"),
        ("_:doc", "dct:identifier", '"%s"' % esc(rec["provenance"]["document"]["identifier"])),
        ("_:doc", "npx:sha256", '"%s"' % esc(rec["provenance"]["document"]["sha256"])),
    ]
    for i, q in enumerate(rec["assertion"].get("qualifiers") or [], 1):
        node = "_:q%d" % i
        assertion.append(("npx:%s" % a_id, "npx:qualifier", node))
        assertion.append((node, "npx:qualifierType", '"%s"' % q["type"]))
        assertion.append((node, "npx:qualifierText", '"%s"' % esc(q["text"])))

    ev = rec["evidence"]
    prov = [
        (prov_uri, "a", "npx:Provenance"),
        (prov_uri, "npx:assertion", assertion_uri),
        (prov_uri, "npx:evidenceNode", "_:e1"),
        ("_:e1", "npx:sourceParagraph", "npx:%s" % ev["paragraph"]),
        ("_:e1", "npx:quote", '"%s"' % esc(ev["quote"])),
        ("_:e1", "npx:paragraphOffsetStart", '"%d"^^xsd:integer' % ev["start"]),
        ("_:e1", "npx:paragraphOffsetEnd", '"%d"^^xsd:integer' % ev["end"]),
        ("_:e1", "npx:documentOffsetStart", '"%d"^^xsd:integer' % ev["abs_start"]),
        ("_:e1", "npx:documentOffsetEnd", '"%d"^^xsd:integer' % ev["abs_end"]),
        ("_:e1", "npx:locator", '"%s"' % esc(ev["locator"])),
        ("_:e1", "npx:evidenceRole", '"%s"' % ev["role"]),
        ("_:e1", "npx:minimality", '"%s"' % ev["minimality"]),
        (prov_uri, "npx:derivedBy", '<%sagent/%s>' % (NP_BASE, rec["provenance"]["agent"])),
        (prov_uri, "npx:method", '"%s"' % esc(rec["provenance"]["method"])),
        (prov_uri, "npx:skillVersion", '"%s"' % rec["provenance"]["skill_version"]),
        (prov_uri, "prov:wasGeneratedBy", "_:a1"),
        ("_:a1", "prov:startedAtTime", '"%s"^^xsd:dateTime' % rec["provenance"]["created_at"]),
    ]
    for i, src in enumerate(rec["provenance"].get("sources") or [], 1):
        node = "_:s%d" % i
        prov.append((prov_uri, "npx:source", node))
        prov.append((node, "dct:identifier", '"%s"' % esc(src["identifier"])))
        prov.append((node, "npx:version", '"%s"' % esc(src["version"])))
        prov.append((node, "npx:sha256", '"%s"' % esc(src["sha256"])))

    pub = [
        (pub_uri, "a", "npx:PublicationInfo"),
        (pub_uri, "npx:assertion", assertion_uri),
        (pub_uri, "prov:generatedAtTime", '"%s"^^xsd:dateTime' % rec["pubinfo"]["created_at"]),
        (pub_uri, "pav:createdBy", '<%sagent/%s>' % (NP_BASE, rec["pubinfo"]["creator"])),
        (pub_uri, "npx:caseId", '"%s"' % esc(rec["pubinfo"]["case_id"])),
        (pub_uri, "npx:statement", '"%s"' % esc(rec["pubinfo"]["statement"])),
        (pub_uri, "npx:confidence", '"%s"^^xsd:decimal' % rec["pubinfo"]["confidence"]),
        (pub_uri, "npx:confidenceBasis", '"%s"' % esc(rec["pubinfo"]["confidence_basis"])),
        (pub_uri, "npx:skillVersion", '"%s"' % rec["pubinfo"]["skill_version"]),
    ]
    if rec["pubinfo"].get("license"):
        pub.append((pub_uri, "dct:license", '"%s"' % rec["pubinfo"]["license"]))
    return [(assertion_uri, assertion), (prov_uri, prov), (pub_uri, pub)]


def np_trig(rec, with_uri=True):
    """Deterministic TriG for one nanopublication.

    With ``with_uri=False`` the nanopublication URI is blanked; that is the exact
    form the identifier is computed over, so the hash never depends on itself.
    """
    head_uri = "<%s>" % rec["uri"] if with_uri else "<>"
    lines = []
    for prefix, iri in sorted(PREFIXES.items()):
        lines.append("@prefix %s: <%s> ." % (prefix, iri))
    lines.append("")
    lines.append("%s {" % head_uri)
    lines.append("    %s a np:Nanopublication ;" % head_uri)
    lines.append("        np:hasAssertion <%s#assertion> ;" % rec["uri"])
    lines.append("        np:hasProvenance <%s#provenance> ;" % rec["uri"])
    lines.append("        np:hasPublicationInfo <%s#pubinfo> ." % rec["uri"])
    lines.append("}")
    for graph, triples in np_graphs(rec):
        lines.append("")
        lines.append("%s {" % graph)
        lines.extend(_triple_lines(triples))
        lines.append("}")
    return "\n".join(lines) + "\n"


def trusty_id(canonical):
    """Content identifier for a nanopublication.

    24 base64url characters of the SHA-256 digest (144 bits) behind the ``RA``
    prefix used by Trusty URIs. The normalisation here is ours (see
    references/serialisation.md); it is stable and collision-resistant, but we do
    not claim byte-compatibility with nanopub-java's artifact code.
    """
    digest = hashlib.sha256(canonical.encode("utf-8")).digest()
    body = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return "RA" + body[:24]


def stamp(rec, id_value):
    rec = dict(rec)
    rec["uri"] = NP_BASE + id_value
    return rec


def compute_id(rec):
    """Identifier over the record with the URI blanked, then re-stamped."""
    probe = dict(rec)
    probe["uri"] = ""
    return trusty_id(np_trig(probe, with_uri=False))


def index_paragraphs(source):
    return {p["id"]: p for p in source["paragraphs"]}


def index_sections(source):
    return {s["id"]: s for s in source["sections"]}


# ---------------------------------------------------------------- json io

def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, obj):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def read_rows(path):
    """Rows from a JSON array, a wrapper object, or a legacy JSONL file."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if not text.strip():
        return []
    if text.lstrip()[0] in "[{":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            for key in ("rows", "claims", "assertions", "items", "data"):
                if isinstance(obj.get(key), list):
                    return obj[key]
            return [obj]
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def write_rows(path, rows):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(list(rows), fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()
