#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""多册合集 EPUB 导出器。

把两个（或多个）项目合并成一本电子书：封面 → 各册卷首 → 各章，
目录按「册 → 章」两级嵌套（EPUB3 nav + EPUB2 NCX 同步），并剥离 W/C 设定锚点。

用法：
    python pipeline/export_bundle.py --books 36_定盘星 37_提前量 \
        --out "projects/36_定盘星/dist/定盘星·提前量·双册合集.epub" \
        --title "定盘星 · 提前量" --subtitle "双册合集"
"""
from __future__ import annotations

import argparse
import html
import os
import re
import sys
import time
import zipfile
from typing import Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover
    pass

import export  # noqa: E402
from stages import Project  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSS = """
body {
    font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "Source Han Sans CN", serif;
    line-height: 1.9;
    margin: 5% 8%;
    color: #2c3e50;
}
h1, h2 {
    font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
    color: #1a252f;
    text-align: center;
    margin-top: 1.5em;
    margin-bottom: 1.2em;
    font-weight: 600;
}
.chapter-title { border-bottom: 1px solid #e2e8f0; padding-bottom: 0.6em; font-size: 1.6em; }
p { text-indent: 2em; margin: 0.8em 0; text-align: justify; }
.book-cover { text-align: center; margin-top: 25%; }
.book-title { font-size: 2.4em; margin-bottom: 0.2em; color: #0f172a; font-weight: bold; }
.book-subtitle { font-size: 1.15em; color: #475569; margin-bottom: 1.6em; }
.book-author { font-size: 1.1em; color: #64748b; margin-bottom: 2em; }
.book-intro {
    text-align: left; display: inline-block; max-width: 82%;
    background: #f8fafc; border-left: 4px solid #3b82f6;
    padding: 1.2em 1.5em; border-radius: 4px; font-size: 0.95em; color: #334155;
}
.book-meta { margin-top: 2em; font-size: 0.85em; color: #94a3b8; }
.part-title {
    text-align: center; margin-top: 35%; margin-bottom: 2em;
    font-size: 2em; color: #0f172a; font-weight: bold;
}
.part-line { width: 40%; margin: 0 auto 2em auto; border-top: 1px solid #cbd5e1; }
.part-desc { text-align: center; color: #64748b; font-size: 0.95em; }
"""


def _book_meta(proj: Project) -> Dict:
    cfg = proj.config()
    title = cfg.get("title", proj.name)
    author = cfg.get("author", "TxtPush AI Writer")
    concept_path = proj.f_concept()
    concept_raw = ""
    if os.path.exists(concept_path):
        with open(concept_path, encoding="utf-8") as f:
            concept_raw = f.read()
    m = re.search(r"## 故事前提展开[^\n]*\n([\s\S]*?)(?=\n##|$)", concept_raw)
    description = m.group(1).strip() if m else (cfg.get("premise") or title)
    valid_ids = export._defined_anchor_ids(proj)
    daily_titles = export._defined_daily_titles(proj)
    description = export.strip_anchors(description, valid_ids, daily_titles)
    return {"title": title, "author": author, "description": description,
            "premise": cfg.get("premise") or ""}


def _book_chapters(proj: Project) -> List[Tuple[str, str]]:
    cfg = proj.config()
    is_short = str(cfg.get("work_type", "novel")).lower() == "short"
    valid_ids = export._defined_anchor_ids(proj)
    daily_titles = export._defined_daily_titles(proj)
    out: List[Tuple[str, str]] = []
    for path in proj.list_chapters():
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if is_short:
            text = re.sub(r"^#\s*第\s*\d+\s*章[^\n]*\n+", "", text, count=1)
        no = re.search(r"chapter_(\d+)", os.path.basename(path))
        default = f"第 {int(no.group(1))} 章" if no else os.path.basename(path)
        ch_title = _chapter_title(text, default)
        text = export.strip_anchors(text, valid_ids, daily_titles)
        out.append((ch_title, text))
    return out


def _chapter_title(md_text: str, default: str) -> str:
    """取章内第一个二级标题（章名），避免取到书名一级标题。"""
    for line in md_text.splitlines():
        s = line.strip()
        if s.startswith("##"):
            return re.sub(r"^#+\s*", "", s).strip()
    return export._extract_title(md_text, default)


def _xhtml(title: str, body: str, lang: str = "zh") -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{lang}">
<head>
    <title>{html.escape(title)}</title>
    <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
{body}
</body>
</html>"""


def build_bundle(books: List[str], out_path: str, title: str, subtitle: str = "",
                 author: str = "", include_txt: bool = True) -> Dict:
    epub_id = f"txtpush-bundle-{int(time.time())}"
    date_str = time.strftime("%Y-%m-%d")

    metas, chapter_lists = [], []
    for name in books:
        proj = Project(ROOT, name)
        metas.append(_book_meta(proj))
        chapter_lists.append(_book_chapters(proj))
    if author:
        for m in metas:
            m["author"] = author

    total_chapters = sum(len(c) for c in chapter_lists)
    all_titles = " · ".join(m["title"] for m in metas)
    intro = "\n\n".join(
        f"《{m['title']}》\n{m['description']}" for m in metas)

    files: List[Tuple[str, str, str]] = []  # (filename, nav title, xhtml)

    # 封面
    cover_body = f"""    <div class="book-cover">
        <div class="book-title">{html.escape(title)}</div>
        {f'<div class="book-subtitle">{html.escape(subtitle)}</div>' if subtitle else ''}
        <div class="book-author">作者：{html.escape(metas[0]['author'])}</div>
        <div class="book-intro">
            <strong>内容提要</strong><br/>
            {html.escape(intro).replace(chr(10), '<br/>')}
        </div>
        <div class="book-meta">全 {len(books)} 册 · 共 {total_chapters} 章 | TxtPush 智能流水线导出 | {date_str}</div>
    </div>"""
    files.append(("cover.xhtml", "封面", _xhtml(title, cover_body)))

    # 各册卷首 + 章节
    structure: List[Tuple[str, List[Tuple[str, str]]]] = []  # (part title, [(file, title)])
    idx = 1
    for meta, chapters in zip(metas, chapter_lists):
        part_file = f"part_{idx:02d}.xhtml"
        part_body = f"""    <div class="part-title">{html.escape(meta['title'])}</div>
    <div class="part-line"></div>
    <div class="part-desc">本册共 {len(chapters)} 章</div>"""
        files.append((part_file, meta["title"], _xhtml(meta["title"], part_body)))
        idx += 1
        items: List[Tuple[str, str]] = []
        for ch_title, ch_text in chapters:
            fname = f"chapter_{idx:03d}.xhtml"
            paras = export._md_to_paragraphs(ch_text)
            paras_html = "\n".join(f"        <p>{html.escape(p)}</p>" for p in paras)
            body = f'    <h1 class="chapter-title">{html.escape(ch_title)}</h1>\n{paras_html}'
            files.append((fname, ch_title, _xhtml(ch_title, body)))
            items.append((fname, ch_title))
            idx += 1
        structure.append((meta["title"], items))

    # Nav（两级目录）
    nav_parts = []
    for part_title, items in structure:
        lis = "\n".join(
            f'                <li><a href="{f}">{html.escape(t)}</a></li>' for f, t in items)
        nav_parts.append(
            f"""            <li>
                <span>{html.escape(part_title)}</span>
                <ol>
{lis}
                </ol>
            </li>""")
    nav_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh">
<head>
    <title>目录</title>
    <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
    <nav epub:type="toc" id="toc">
        <h1>目录</h1>
        <ol>
            <li><a href="cover.xhtml">封面</a></li>
{chr(10).join(nav_parts)}
        </ol>
    </nav>
</body>
</html>"""

    # NCX（EPUB2 兼容，两级）
    ncx_points = ["""    <navPoint id="navpoint-1" playOrder="1">
        <navLabel><text>封面</text></navLabel>
        <content src="cover.xhtml"/>
    </navPoint>"""]
    order = 2
    for part_title, items in structure:
        kids = []
        for f, t in items:
            kids.append(f"""        <navPoint id="navpoint-{order}" playOrder="{order}">
            <navLabel><text>{html.escape(t)}</text></navLabel>
            <content src="{f}"/>
        </navPoint>""")
            order += 1
        ncx_points.append(f"""    <navPoint id="navpoint-{order}" playOrder="{order}">
        <navLabel><text>{html.escape(part_title)}</text></navLabel>
        <content src="cover.xhtml"/>
        {chr(10).join(kids)}
    </navPoint>""")
        order += 1
    ncx = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
    <head>
        <meta name="dtb:uid" content="{epub_id}"/>
        <meta name="dtb:depth" content="2"/>
        <meta name="dtb:totalPageCount" content="0"/>
        <meta name="dtb:maxPageNumber" content="0"/>
    </head>
    <docTitle><text>{html.escape(title)}</text></docTitle>
    <navMap>
{chr(10).join(ncx_points)}
    </navMap>
</ncx>"""

    manifest = [
        '<item id="style" href="style.css" media-type="text/css"/>',
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
    ]
    spine = []
    for i, (fname, _, _) in enumerate(files, 1):
        manifest.append(f'<item id="doc_{i:03d}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="doc_{i:03d}"/>')

    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookID">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:identifier id="BookID">{epub_id}</dc:identifier>
        <dc:title>{html.escape(title)}</dc:title>
        <dc:creator>{html.escape(metas[0]['author'])}</dc:creator>
        <dc:language>zh</dc:language>
        <dc:description>{html.escape(intro)}</dc:description>
        <dc:date>{date_str}</dc:date>
        <meta property="dcterms:modified">{time.strftime('%Y-%m-%dT%H:%M:%SZ')}</meta>
    </metadata>
    <manifest>
        {chr(10).join('        ' + x for x in manifest)}
    </manifest>
    <spine toc="ncx">
        {chr(10).join('        ' + x for x in spine)}
    </spine>
</package>"""

    container = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>"""

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with zipfile.ZipFile(out_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", ncx, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", CSS, compress_type=zipfile.ZIP_DEFLATED)
        for fname, _, content in files:
            zf.writestr(f"OEBPS/{fname}", content, compress_type=zipfile.ZIP_DEFLATED)

    result = {"epub": out_path, "books": [m["title"] for m in metas],
              "chapters": total_chapters}

    if include_txt:
        txt_path = os.path.splitext(out_path)[0] + ".txt"
        parts = [title + (f"（{subtitle}）" if subtitle else ""), ""]
        for meta, chapters in zip(metas, chapter_lists):
            parts.append(f"\n\n{'=' * 30}\n{meta['title']}\n{'=' * 30}\n")
            for ch_title, ch_text in chapters:
                paras = export._md_to_paragraphs(ch_text)
                parts.append(f"\n{ch_title}\n")
                parts.append("\n".join(paras))
                parts.append("\n")
        with open(txt_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(parts))
        result["txt"] = txt_path

    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="多册合集 EPUB 导出")
    ap.add_argument("--books", nargs="+", required=True, help="项目名（按顺序）")
    ap.add_argument("--out", required=True, help="输出 EPUB 路径")
    ap.add_argument("--title", default=None, help="合集书名（默认取各册名用 · 连接）")
    ap.add_argument("--subtitle", default="", help="副标题")
    ap.add_argument("--author", default="", help="覆盖作者名")
    ap.add_argument("--no-txt", action="store_true", help="不生成 TXT")
    args = ap.parse_args(argv)

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    title = args.title or " · ".join(
        (Project(ROOT, b).config().get("title", b) for b in args.books))
    res = build_bundle(args.books, out, title, args.subtitle, args.author,
                       include_txt=not args.no_txt)
    print(f"✔ 合集导出完成：{os.path.relpath(res['epub'], ROOT)}")
    print(f"  册：{'、'.join(res['books'])}；共 {res['chapters']} 章")
    if res.get("txt"):
        print(f"  TXT：{os.path.relpath(res['txt'], ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
