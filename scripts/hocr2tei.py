#!/usr/bin/env python3
"""Assemble Tesseract hOCR page files into TEI P5 XML (one file per Mansi volume).

Reads hOCR files in page order, detects single/double column layout from line
bounding boxes, and emits a TEI document with one <pb/> per page and
<ab type="column"> per detected column, lines separated by <lb/>.
"""
import html
import os
import re
import sys

LINE_RE = re.compile(
    r"<span\s+class=['\"]ocr_line['\"][^>]*?title=['\"]bbox\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)[^'\"]*['\"]",
    re.I,
)
WORD_RE = re.compile(
    r"<span\s+class=['\"]ocrx_word['\"][^>]*?title=['\"][^'\"]*x_wconf\s+(\d+)[^'\"]*['\"][^>]*>(.*?)</span>",
    re.S | re.I,
)
PAGE_RE = re.compile(r"class=['\"]ocr_page['\"][^>]*?title=['\"]([^'\"]*)['\"]", re.I)
TAG_RE = re.compile(r"<[^>]+>")


def page_size(hocr):
    m = PAGE_RE.search(hocr)
    if not m:
        return 2592, 3508
    b = re.search(r"bbox (\d+) (\d+) (\d+) (\d+)", m.group(1))
    return (int(b.group(3)), int(b.group(4))) if b else (2592, 3508)


def parse_lines(hocr):
    """Split on ocr_line start tags; each segment runs to the next one, so
    nested ocrx_word spans are captured whole regardless of quoting style."""
    out = []
    starts = list(LINE_RE.finditer(hocr))
    for i, m in enumerate(starts):
        x0, y0, x1, y1 = (int(v) for v in m.groups()[:4])
        end = starts[i + 1].start() if i + 1 < len(starts) else len(hocr)
        inner = hocr[m.end():end]
        words = WORD_RE.findall(inner)
        if words:
            text = " ".join(html.unescape(TAG_RE.sub("", w[1])).strip() for w in words)
            conf = [int(w[0]) for w in words]
        else:
            text = html.unescape(TAG_RE.sub("", inner)).strip()
            conf = []
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            out.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "text": text, "conf": conf})
    return out


def split_columns(lines, width):
    """Group lines into reading order.

    Long lines (the body text) are clustered by x-start into one or two
    columns; each column is then read top to bottom. Short lines that fall
    outside the body columns (running heads, marginalia, line numbers,
    catchwords) are collected into their own groups so they no longer
    interleave with the body text.
    """
    if not lines:
        return []
    long_lines = [l for l in lines if (l["x1"] - l["x0"]) > 0.22 * width]
    if not long_lines:
        return [(1, sorted(lines, key=lambda l: l["y0"]))]

    # column split from the x-start of long lines
    xs = sorted(l["x0"] for l in long_lines)
    gap, cut = 0, None
    for a, b in zip(xs, xs[1:]):
        if b - a > gap:
            gap, cut = b - a, (a + b) / 2
    two_col = (
        cut is not None
        and len(long_lines) >= 8
        and gap > 0.12 * width
        and sum(1 for l in long_lines if l["x0"] < cut) >= 4
        and sum(1 for l in long_lines if l["x0"] >= cut) >= 4
    )

    groups = []  # (column_index, [lines])
    if two_col:
        left = [l for l in long_lines if l["x0"] < cut]
        right = [l for l in long_lines if l["x0"] >= cut]
        left_edge = min(l["x0"] for l in left)
        right_edge = max(l["x1"] for l in right)
        left_max = max(l["x1"] for l in left)
        right_min = min(l["x0"] for l in right)
        body = left + right
        cols = [
            (1, left, left_edge - 0.03 * width, left_max + 0.01 * width),
            (2, right, right_min - 0.01 * width, right_edge + 0.03 * width),
        ]
        # lines outside both body ranges are marginal
        rest = [l for l in lines if l not in body]
        margin_left = []
        for l in rest:
            cx = (l["x0"] + l["x1"]) / 2
            placed = False
            for cno, _, lo, hi in cols:
                if lo <= cx <= hi:
                    cols[cno - 1][1].append(l)
                    placed = True
                    break
            if not placed:
                margin_left.append(l)
        if margin_left:
            groups.append((None, sorted(margin_left, key=lambda l: l["y0"])))
        for cno, cl, _, _ in cols:
            groups.append((cno, sorted(cl, key=lambda l: l["y0"])))
    else:
        body = long_lines
        rest = [l for l in lines if l not in body]
        if rest:
            groups.append((None, sorted(rest, key=lambda l: l["y0"])))
        groups.append((1, sorted(body, key=lambda l: l["y0"])))
    return groups


def esc(text):
    return html.escape(text, quote=False)


def build(volume_id, pages, meta, out_path):
    stats = {"pages": 0, "lines": 0, "chars": 0, "conf": []}
    body = []
    for i, hocr in enumerate(pages, start=1):
        lines = parse_lines(hocr)
        width, _ = page_size(hocr)
        stats["pages"] += 1
        body.append('      <pb n="%d" facs="%s"/>' % (i, meta["facs_pattern"] % i))
        groups = []
        raw_groups = split_columns(lines, width)
        # inside a column, keep the continuous body text apart from short
        # marginal lines (running-head fragments, folio numbers, catchwords)
        refined = []
        for cno, clines in raw_groups:
            if cno is None or len(clines) < 6:
                refined.append((cno, clines))
                continue
            cw = max((l["x1"] for l in clines)) - min((l["x0"] for l in clines))
            blines = [l for l in clines if (l["x1"] - l["x0"]) > 0.45 * cw]
            marg = [l for l in clines if (l["x1"] - l["x0"]) <= 0.45 * cw]
            if len(blines) >= 4 and marg:
                refined.append((cno, blines))
                refined.append((None, sorted(marg, key=lambda l: l["y0"])))
            else:
                refined.append((cno, clines))
        for cno, clines in refined:
            # coalesce consecutive full-width lines (running heads, table rows)
            if cno is None and groups and groups[-1][0] is None:
                groups[-1] = (None, groups[-1][1] + clines)
            else:
                groups.append((cno, clines))
        for cno, clines in groups:
            attrs = ' type="column"' if cno is not None else ' type="block"'
            attrs += ' n="%d"' % cno if cno is not None else ' rend="full-width"'
            body.append("      <ab%s>" % attrs)
            for l in clines:
                body.append("        <lb/>%s" % esc(l["text"]))
                stats["lines"] += 1
                stats["chars"] += len(l["text"])
                stats["conf"].extend(l["conf"])
            body.append("      </ab>")
    mean_conf = (sum(stats["conf"]) / len(stats["conf"])) if stats["conf"] else 0.0
    stats["mean_conf"] = round(mean_conf, 1)

    header = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:id="%(xmlid)s" xml:lang="la">
  <teiHeader>
    <fileDesc>
      <titleStmt>
        <title>%(title)s</title>
        <author>%(author)s</author>
        <respStmt>
          <resp>OCR transcription and TEI encoding (automated, uncorrected)</resp>
          <resp>Johannes Dominicus Mansi, <hi rend="italic">Sacrorum Conciliorum Nova et Amplissima Collectio</hi> (reprint, 1692-1769)</resp>
          <name>Hermes Agent</name>
        </respStmt>
      </titleStmt>
      <publicationStmt>
        <p>Transcription generated from the page images of <ref target="%(pdf)s">%(pdffile)s</ref> as published on Documenta Catholica Omnia. Digital edition: not peer reviewed.</p>
      </publicationStmt>
      <sourceDesc>
        <bibl>
          <title>%(title)s</title>
          <author>%(author)s</author>
          <extent>%(pages)d page images, 400 dpi bitonal scan</extent>
          <idno type="volume">%(vol)s</idno>
          <ref target="%(pdf)s">%(pdffile)s</ref>
        </bibl>
      </sourceDesc>
    </fileDesc>
    <encodingDesc>
      <projectDesc><p>Automated OCR of the Mansi <hi rend="italic">Collectio</hi> into TEI P5.</p></projectDesc>
      <editorialDecl>
        <p>Text captured by Tesseract 5.3.4 (<code>lat</code> model, 300 dpi rendering of the 400 dpi bitonal images,
        page segmentation <code>psm 3</code>). Layout detected heuristically from line bounding boxes:
        one <code>&lt;pb/&gt;</code> per page, one <code>&lt;ab&gt;</code> per detected column or full-width block,
        one <code>&lt;lb/&gt;</code> per OCR line. Initials, ligatures, hyphenation and Greek passages are unreliable;
        the transcription is <hi rend="bold">uncorrected</hi> and must not be quoted as a critical text.</p>
      </editorialDecl>
      <tagsDecl>
        <rendition xml:id="fullwidth">Full-width block (running head, heading or note spanning the text block).</rendition>
      </tagsDecl>
    </encodingDesc>
    <profileDesc>
      <langUsage>
        <language ident="la">Latin</language>
        <language ident="grc">Ancient Greek</language>
      </langUsage>
      <textClass><keywords><term>councils</term><term>canon law</term><term>Mansi</term></keywords></textClass>
    </profileDesc>
  </teiHeader>
  <text>
    <body>
      <div type="volume" n="%(vol)s">
""" % meta

    footer = """      </div>
    </body>
  </text>
</TEI>
"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(header)
        fh.write("\n".join(body))
        fh.write("\n")
        fh.write(footer)
    return stats


if __name__ == "__main__":
    import json
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    pages = [open(p, encoding="utf-8", errors="replace").read() for p in cfg["hocr_files"]]
    st = build(cfg["volume_id"], pages, cfg["meta"], cfg["out_path"])
    st.pop("conf", None)
    print(json.dumps(st))