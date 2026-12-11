#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把项目中的 article.md 合并为带目录的单个 HTML。只写入 html-articles 目录。"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
MATHJAX_SRC = ROOT / "引言" / "assets" / "MathJax-3.2.2" / "es5"
VIDEO_URL = "https://www.bilibili.com/video/BV1in1CzmEW2/"

POLLUTED_MARKERS = (
    "线性代数科普文章写作指导",
    "## 写作原则",
    "**输入材料：**",
    "请根据提供的**阅读材料、写作主题和课程目录**",
)
BROKEN_MARKERS = ("couldn't load", "could not load", "无法加载", "加载失败")

SECTION_RE = re.compile(r"^(\d+)\.(\d+)_(.+)$")
CHAPTER_RE = re.compile(r"^(\d+)_(.+)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
INLINE_RE = re.compile(
    r"(`[^`]+`)|"
    r"(!\[[^\]]*\]\([^)]+\))|"
    r"(\[[^\]]+\]\([^)]+\))|"
    r"(\\\([^\n]*?\\\)|\\\[[^\n]*?\\\]|\$[^$\n]+\$)|"
    r"(\*\*[^*\n]+\*\*|__[^_\n]+__|\*[^*\n]+\*|_[^_\n]+_)"
)


def escape_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def escape_attr(s: str) -> str:
    return html.escape(s, quote=True)


def repair_broken_math(text: str, stats: dict) -> str:
    rules = [
        (r"(?m)^\[\\$", "\\["),
        (r"(?m)^\]\\$", "\\]"),
        (r"(?m)^\\$", "$$"),
        (r"(?m)(?<!\\)\\$", ""),
    ]
    for pattern, replacement in rules:
        text, n = re.subn(pattern, lambda m, r=replacement: r, text)
        stats["broken_math_delimiters_fixed"] += n
    return text


def normalize_math(text: str, stats: dict) -> str:
    text = repair_broken_math(text, stats)
    overlong = re.compile(r"\\{4,}")
    punct = re.compile(r"\\{2,}([()\[\]{};|,:!#%&_])")

    def fix_punct(match: re.Match) -> str:
        stats["double_backslash_math_fixed"] += 1
        return "\\" + match.group(1)

    def fix_overlong(match: re.Match) -> str:
        stats["overlong_newline_fixed"] += 1
        return "\\\\"

    return punct.sub(fix_punct, overlong.sub(fix_overlong, text))


def unwrap_svg_fences(text: str, stats: dict) -> str:
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip().lower()
        if stripped in ("```svg", "``` svg", "```svg+xml"):
            j = i + 1
            buf: list[str] = []
            while j < len(lines) and not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            content = "\n".join(buf).strip()
            if IMG_RE.search(content):
                stats["svg_fences_unwrapped"] += 1
                out.extend(content.split("\n"))
            elif "<svg" in content.lower():
                stats["svg_fences_unwrapped"] += 1
                out.append("<!--RAW_SVG_BEGIN-->")
                out.extend(buf)
                out.append("<!--RAW_SVG_END-->")
            else:
                out.append("```svg")
                out.extend(buf)
                out.append("```")
            i = j + 1 if j < len(lines) else j
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def repair_svg_xml(raw: str) -> str:
    raw = re.sub(r"<(?![/!a-zA-Z])", "&lt;", raw)
    raw = re.sub(r"&(?!(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);)", "&amp;", raw)
    opens = len(re.findall(r"<\s*svg\b", raw))
    closes = len(re.findall(r"<\s*/\s*svg\s*>", raw))
    if opens > closes:
        raw = raw.rstrip() + "\n" + "</svg>\n" * (opens - closes)
    return raw


def sanitize_svg(raw: str) -> str:
    raw = re.sub(r"<\s*script\b[^>]*>[\s\S]*?<\s*/\s*script\s*>", "", raw, flags=re.I)
    raw = re.sub(r"<\s*foreignObject\b[^>]*>[\s\S]*?<\s*/\s*foreignObject\s*>", "", raw, flags=re.I)
    raw = re.sub(r"\bon[a-z]+\s*=\s*(['\"]).*?\1", "", raw, flags=re.I)
    raw = re.sub(r"\bon[a-z]+\s*=\s*[^\s>]+", "", raw, flags=re.I)
    raw = re.sub(r"javascript\s*:", "", raw, flags=re.I)
    if not re.search(r"<\s*svg\b", raw, re.I):
        return ""
    return raw.strip()


class DocContext:
    def __init__(self, doc_id: str, article_dir: Path, out_dir: Path, stats: dict, issues: list):
        self.doc_id = doc_id
        self.article_dir = article_dir
        self.out_dir = out_dir
        self.stats = stats
        self.issues = issues
        self.heading_index = 0
        self.min_level = 3
        self.toc: list[tuple[int, str, str]] = []
        self.copied: set[str] = set()

    def prepare(self, lines: list[str]) -> list[str]:
        heading_positions = [(i, m) for i, line in enumerate(lines) if (m := HEADING_RE.match(line.strip()))]
        if heading_positions:
            first_i, first_m = heading_positions[0]
            nonempty_before = sum(1 for line in lines[:first_i] if line.strip())
            if len(first_m.group(1)) == 1 and nonempty_before <= 2:
                lines = list(lines)
                del lines[first_i]
                self.stats["article_h1_dropped"] += 1
                heading_positions = [(i, m) for i, line in enumerate(lines) if (m := HEADING_RE.match(line.strip()))]
        levels = [len(m.group(1)) for _, m in heading_positions if len(m.group(1)) > 1]
        self.min_level = min(levels) if levels else 3
        return lines

    def map_heading(self, level: int, title_html: str) -> tuple[int, str]:
        self.heading_index += 1
        new_level = max(3, min(6, 3 + level - self.min_level))
        anchor = f"{self.doc_id}-h{self.heading_index}"
        self.toc.append((new_level, anchor, title_html))
        return new_level, anchor

    def figure(self, alt: str, src: str) -> str:
        src = src.strip().replace("\\", "/")
        name = src.rsplit("/", 1)[-1].split("?")[0].split("#")[0]
        if not name:
            return ""
        candidates = [self.article_dir / "figures" / name, self.article_dir / name]
        source = next((p for p in candidates if p.is_file()), None)
        if source is None:
            self.issues.append({"type": "missing_figure", "article": self.doc_id, "path": src})
            self.stats["missing_figures"] += 1
            return f'<div class="figure-missing">图形文件缺失：{escape_text(name)}</div>'
        rel = f"assets/figures/{self.doc_id}/{name}"
        dest = self.out_dir / rel
        if rel not in self.copied:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if source.suffix.lower() == ".svg":
                data = source.read_text(encoding="utf-8", errors="replace")
                repaired = repair_svg_xml(data)
                try:
                    ET.fromstring(repaired)
                    if repaired != data:
                        self.stats["svg_xml_repaired"] += 1
                except ET.ParseError:
                    self.stats["invalid_svg"] += 1
                    self.issues.append({"type": "invalid_svg_source", "article": self.doc_id, "path": str(source)})
                dest.write_text(repaired, encoding="utf-8")
            else:
                shutil.copy2(source, dest)
            self.copied.add(rel)
            self.stats["figures_copied"] += 1
        return (
            f'<figure class="figure">'
            f'<img src="{escape_attr(rel)}" alt="{escape_attr(alt or name)}" loading="lazy">'
            f'<figcaption>{escape_text(alt)}</figcaption>'
            f"</figure>"
        )

    def inline_image_token(self, token: str) -> str:
        m = IMG_RE.match(token)
        if not m:
            return escape_text(token)
        alt, src = m.group(1), m.group(2).strip()
        if src.startswith("<svg") or "data:image/svg+xml" in src:
            cleaned = sanitize_svg(src.replace("data:image/svg+xml,", "").replace("data:image/svg+xml;utf8,", ""))
            return f'<figure class="figure svg-inline">{cleaned}</figure>' if cleaned else ""
        return self.figure(alt, src)

    def inline_link_token(self, token: str) -> str:
        m = LINK_RE.match(token)
        if not m:
            return escape_text(token)
        text, url = m.group(1), m.group(2).strip()
        if not re.match(r"^(https?://|mailto:|#|\.{0,2}/|[^:]+$)", url):
            return escape_text(text)
        return f'<a href="{escape_attr(url)}">{render_inline(text, self)}</a>'

    def render_inline(self, text: str) -> str:
        parts: list[str] = []
        pos = 0
        for m in INLINE_RE.finditer(text):
            parts.append(escape_text(text[pos:m.start()]))
            token = m.group(0)
            if token.startswith("`"):
                parts.append("<code>" + escape_text(token[1:-1]) + "</code>")
            elif token.startswith("!["):
                parts.append(self.inline_image_token(token))
            elif token.startswith("["):
                parts.append(self.inline_link_token(token))
            elif token.startswith(("\\(", "\\[", "$")):
                parts.append('<span class="math-inline">' + escape_text(token) + "</span>")
            elif token.startswith("**") or token.startswith("__"):
                parts.append("<strong>" + self.render_inline(token[2:-2]) + "</strong>")
            else:
                parts.append("<em>" + self.render_inline(token[1:-1]) + "</em>")
            pos = m.end()
        parts.append(escape_text(text[pos:]))
        return "".join(parts)

    def raw_svg(self, raw: str) -> str:
        cleaned = sanitize_svg(raw)
        if not cleaned:
            self.issues.append({"type": "invalid_inline_svg", "article": self.doc_id})
            return ""
        self.stats["inline_svg_kept"] += 1
        return f'<figure class="figure svg-inline">{cleaned}</figure>'


def render_inline(text: str, ctx: DocContext) -> str:
    return ctx.render_inline(text)


def extract_math_blocks(lines: list[str], ctx: DocContext) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s in ("$$", "\\["):
            end = "$$" if s == "$$" else "\\]"
            j = i + 1
            buf: list[str] = []
            found = False
            while j < len(lines) and j - i <= 40:
                t = lines[j].strip()
                if t == end:
                    found = True
                    break
                if not t:
                    break
                buf.append(lines[j])
                j += 1
            if found and buf:
                body = "\n".join(buf).strip()
                out.append(f'<div class="math-block">\\[{escape_text(body)}\\]</div>')
                i = j + 1
                continue
            out.append(lines[i])
            i += 1
            continue
        if s.startswith("$$") and s.endswith("$$") and len(s) > 4:
            out.append(f'<div class="math-block">\\[{escape_text(s[2:-2].strip())}\\]</div>')
            i += 1
            continue
        if s.startswith("\\[") and s.endswith("\\]") and len(s) > 4:
            out.append(f'<div class="math-block">\\[{escape_text(s[2:-2].strip())}\\]</div>')
            i += 1
            continue
        out.append(lines[i])
        i += 1
    return out


def render_blocks(lines: list[str], ctx: DocContext) -> str:
    parts: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            rendered = ctx.render_inline("\n".join(para))
            if re.fullmatch(r'(?:<figure\b[\s\S]*?</figure>|<div class="math-block">[\s\S]*?</div>)\s*', rendered):
                parts.append(rendered)
            else:
                parts.append("<p>" + rendered + "</p>")
            para.clear()

    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith('<div class="math-block">') or s.startswith('<figure class="figure svg-inline">'):
            flush()
            parts.append(s)
            i += 1
            continue
        if s == "<!--RAW_SVG_BEGIN-->":
            flush()
            j = i + 1
            buf: list[str] = []
            while j < len(lines) and lines[j].strip() != "<!--RAW_SVG_END-->":
                buf.append(lines[j])
                j += 1
            parts.append(ctx.raw_svg("\n".join(buf)))
            i = j + 1 if j < len(lines) else j
            continue
        if s.startswith("```"):
            flush()
            lang = s[3:].strip()
            j = i + 1
            buf = []
            while j < len(lines) and not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            content = re.sub(r"\\n(?![A-Za-z])", "\n", "\n".join(buf).strip())
            image_lines = [x.strip() for x in content.split("\n") if IMG_RE.fullmatch(x.strip())]
            svg_markers = ("<svg", "&lt;svg", "</svg>", "&lt;/svg&gt;", "<g ", "&lt;g ")
            if image_lines:
                parts.extend(ctx.render_inline(x) for x in image_lines)
                ctx.stats["code_fence_images_fixed"] += len(image_lines)
                rest = "\n".join(x for x in content.split("\n") if not IMG_RE.fullmatch(x.strip())).strip()
                if rest and not any(m in rest.lower() for m in svg_markers):
                    parts.append(f"<pre><code>{escape_text(rest)}</code></pre>")
            elif any(m in content.lower() for m in ("<svg", "&lt;svg")):
                cleaned = sanitize_svg(repair_svg_xml(html.unescape(content)))
                if cleaned:
                    parts.append(f'<figure class="figure svg-inline">{cleaned}</figure>')
                    ctx.stats["inline_svg_kept"] += 1
                else:
                    cls = f' class="language-{escape_attr(lang)}"' if lang else ""
                    parts.append(f"<pre><code{cls}>{escape_text(content)}</code></pre>")
            else:
                cls = f' class="language-{escape_attr(lang)}"' if lang else ""
                parts.append(f"<pre><code{cls}>{escape_text(content)}</code></pre>")
            i = j + 1 if j < len(lines) else j
            continue
        m = HEADING_RE.match(s)
        if m:
            flush()
            level = len(m.group(1))
            title_html = ctx.render_inline(m.group(2).strip())
            new_level, anchor = ctx.map_heading(level, title_html)
            parts.append(f'<h{new_level} id="{anchor}">{title_html}</h{new_level}>')
            i += 1
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            flush()
            parts.append("<hr>")
            i += 1
            continue
        if re.match(r"^>\s?", s):
            flush()
            buf = []
            while i < len(lines) and re.match(r"^>\s?", lines[i].strip()):
                buf.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            parts.append("<blockquote>" + ctx.render_inline("\n".join(buf)) + "</blockquote>")
            continue
        if re.match(r"^[-*]\s+", s):
            flush()
            items = []
            while i < len(lines) and re.match(r"^[-*]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
                i += 1
            parts.append("<ul>" + "".join(f"<li>{ctx.render_inline(x)}</li>" for x in items) + "</ul>")
            continue
        if re.match(r"^\d+\.\s+", s):
            flush()
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            parts.append("<ol>" + "".join(f"<li>{ctx.render_inline(x)}</li>" for x in items) + "</ol>")
            continue
        if not s:
            flush()
            i += 1
            continue
        para.append(s)
        i += 1
    flush()
    return "\n".join(p for p in parts if p)


def discover_articles() -> list[dict]:
    articles: list[dict] = []
    intro = ROOT / "引言" / "article.md"
    if intro.is_file():
        articles.append(
            {
                "doc_id": "intro",
                "chapter_no": 0,
                "chapter_name": "引言",
                "section_no": "",
                "section_name": "引言",
                "section_sort": (0, 0),
                "path": intro,
            }
        )
    for chap_dir in ROOT.iterdir():
        m = CHAPTER_RE.match(chap_dir.name)
        if not m or not chap_dir.is_dir():
            continue
        chapter_no, chapter_name = int(m.group(1)), m.group(2)
        for sec_dir in chap_dir.iterdir():
            m2 = SECTION_RE.match(sec_dir.name)
            if not m2 or not sec_dir.is_dir():
                continue
            article = sec_dir / "article.md"
            if not article.is_file():
                continue
            major, minor = int(m2.group(1)), int(m2.group(2))
            section_no = f"{major}.{minor}"
            articles.append(
                {
                    "doc_id": f"c{major:02d}s{minor:02d}",
                    "chapter_no": chapter_no,
                    "chapter_name": chapter_name,
                    "section_no": section_no,
                    "section_name": m2.group(3),
                    "section_sort": (major, minor),
                    "path": article,
                }
            )
    articles.sort(key=lambda a: (a["chapter_no"], a["section_sort"]))
    return articles


def detect_issue(text: str) -> str | None:
    stripped = text.strip()
    if len(stripped) < 60 or any(marker in stripped for marker in BROKEN_MARKERS):
        return "broken"
    if any(marker in text for marker in POLLUTED_MARKERS):
        return "polluted"
    return None


def verify_output(out_dir: Path, stats: dict, issues: list) -> list[str]:
    problems: list[str] = []
    doc = (out_dir / "index.html").read_text(encoding="utf-8")
    for m in re.finditer(r'<img src="([^"]+)"', doc):
        if not (out_dir / m.group(1)).is_file():
            problems.append("图片不存在：" + m.group(1))
    ids = re.findall(r'\sid="([^"]+)"', doc)
    duplicates = sorted({x for x in ids if ids.count(x) > 1})
    if duplicates:
        problems.append("重复 id：" + ", ".join(duplicates[:8]))
    anchors = re.findall(r'href="#([^"]+)"', doc)
    missing = sorted(set(anchors) - set(ids))
    if missing:
        problems.append("目录锚点缺失：" + ", ".join(missing[:8]))
    for leftover in ("```svg", "figures\\"):
        if leftover in doc:
            problems.append("残留错误写法：" + leftover.strip())
    import xml.etree.ElementTree as ET

    for svg in sorted((out_dir / "assets" / "figures").rglob("*.svg")):
        try:
            ET.parse(svg)
        except Exception as exc:
            stats["invalid_svg"] += 1
            issues.append({"type": "invalid_svg", "path": str(svg), "detail": str(exc)[:160]})
    if any(item["type"] in ("invalid_svg", "invalid_svg_source") for item in issues):
        problems.append("存在无法解析的 SVG，详见 issues.json")
    return problems


def build(only: str | None, out_name: str) -> dict:
    out_dir = OUT / out_name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "assets").mkdir(exist_ok=True)

    stats = {
        "articles_total": 0,
        "articles_broken": 0,
        "articles_polluted": 0,
        "article_h1_dropped": 0,
        "svg_fences_unwrapped": 0,
        "code_fence_images_fixed": 0,
        "double_backslash_math_fixed": 0,
        "broken_math_delimiters_fixed": 0,
        "overlong_newline_fixed": 0,
        "inline_svg_kept": 0,
        "figures_copied": 0,
        "svg_xml_repaired": 0,
        "missing_figures": 0,
        "invalid_svg": 0,
        "headings": 0,
    }
    issues: list[dict] = []
    chapters: list[dict] = []

    tokens = {t.strip() for t in only.split(",")} if only else set()
    articles = discover_articles()
    selected = [
        a
        for a in articles
        if not tokens
        or a["doc_id"] in tokens
        or a["section_no"] in tokens
        or a["path"].parent.name in tokens
    ]
    stats["articles_total"] = len(selected)
    print(f"[build] 选中 {len(selected)}/{len(articles)} 篇，输出目录：{out_dir}")

    for article in selected:
        raw = article["path"].read_text(encoding="utf-8", errors="replace")
        issue = detect_issue(raw)
        ctx = DocContext(article["doc_id"], article["path"].parent, out_dir, stats, issues)
        if issue:
            stats["articles_broken" if issue == "broken" else "articles_polluted"] += 1
            issues.append({"type": issue, "article": article["doc_id"], "path": str(article["path"])})
            label = "内容加载失败或过短" if issue == "broken" else "混入写作提示词/参考材料"
            body = (
                '<div class="article-notice"><strong>原文内容异常，已跳过正文</strong>'
                f"<p>{label}。源文件未做任何修改，修复后重新运行构建即可恢复。</p></div>"
            )
        else:
            text = normalize_math(raw, stats)
            text = unwrap_svg_fences(text, stats)
            lines = ctx.prepare(text.split("\n"))
            lines = extract_math_blocks(lines, ctx)
            body = render_blocks(lines, ctx)
            stats["headings"] += len(ctx.toc)

        article["toc"] = ctx.toc
        article["body"] = body
        if article["chapter_no"] == 0:
            chapters.append({"id": "chapter-intro", "title": "引言", "articles": [article], "heading_id": "intro-title"})
        else:
            existing = next((c for c in chapters if c.get("number") == article["chapter_no"]), None)
            if existing is None:
                existing = {
                    "id": f"chapter-{article['chapter_no']}",
                    "number": article["chapter_no"],
                    "title": f"第 {article['chapter_no']} 章 · {article['chapter_name']}",
                    "heading_id": f"ch-{article['chapter_no']}",
                    "articles": [],
                }
                chapters.append(existing)
            existing["articles"].append(article)
        print(f"  - {article['doc_id']:>7} {article['section_name']}  小标题 {len(ctx.toc)}")

    mathjax_dest = out_dir / "assets" / "mathjax" / "es5"
    if MATHJAX_SRC.is_dir() and not mathjax_dest.exists():
        shutil.copytree(MATHJAX_SRC, mathjax_dest)
        print("[build] 已复制本地 MathJax")

    toc_html = render_toc(chapters)
    content_html = render_content(chapters)
    document = (
        HTML_TEMPLATE.replace("__TOC__", toc_html)
        .replace("__CONTENT__", content_html)
        .replace("__VIDEO_URL__", VIDEO_URL)
    )
    (out_dir / "index.html").write_text(document, encoding="utf-8")
    problems = verify_output(out_dir, stats, issues)
    (out_dir / "issues.json").write_text(
        json.dumps({"stats": stats, "issues": issues, "verify": problems}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("[build] 统计：" + json.dumps(stats, ensure_ascii=False))
    if problems:
        print("[verify] 发现问题：" + json.dumps(problems, ensure_ascii=False))
    else:
        print("[verify] 自检通过：图片、锚点、id、SVG 均正常")
    return {"stats": stats, "issues": issues, "out_dir": str(out_dir)}


def render_toc(chapters: list[dict]) -> str:
    parts: list[str] = ['<div class="toc-search"><input id="toc-search" type="search" placeholder="搜索目录…" autocomplete="off"></div>']
    for chapter in chapters:
        parts.append('<div class="toc-chapter">')
        parts.append(
            f'<a class="toc-l1" href="#{chapter["heading_id"]}"><span class="toc-caret">▾</span>{escape_text(chapter["title"])}</a>'
        )
        parts.append('<div class="toc-children">')
        for article in chapter["articles"]:
            if article["chapter_no"] != 0:
                section_id = f"sec-{article['section_no'].replace('.', '-')}"
                section_title = f"{article['section_no']} {article['section_name']}"
                parts.append(f'<a class="toc-l2" href="#{section_id}">{escape_text(section_title)}</a>')
            if article["toc"]:
                parts.append('<div class="toc-grandchildren">')
                for level, anchor, title_html in article["toc"]:
                    if level > 4:
                        continue
                    parts.append(f'<a class="toc-l3" href="#{anchor}">{title_html}</a>')
                parts.append("</div>")
        parts.append("</div></div>")
    return "\n".join(parts)


def render_content(chapters: list[dict]) -> str:
    parts: list[str] = []
    for chapter in chapters:
        parts.append(f'<section class="chapter" id="{chapter["id"]}">')
        parts.append(f'<h1 class="chapter-title" id="{chapter["heading_id"]}">{escape_text(chapter["title"])}</h1>')
        for article in chapter["articles"]:
            if article["chapter_no"] != 0:
                section_id = f"sec-{article['section_no'].replace('.', '-')}"
                title = f"{article['section_no']} {article['section_name']}"
                parts.append(f'<section class="section" id="section-{article["doc_id"]}">')
                parts.append(f'<h2 class="section-title" id="{section_id}">{escape_text(title)}</h2>')
            parts.append(f'<article class="article-body" data-doc="{article["doc_id"]}">{article["body"]}</article>')
            if article["chapter_no"] != 0:
                parts.append("</section>")
        parts.append("</section>")
    return "\n".join(parts)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>线性代数 · 图文合订本</title>
<link rel="stylesheet" href="assets/style.css">
<script>
window.MathJax = {
  tex: {
    inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
    displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']],
    processEscapes: true
  },
  options: { skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'] },
  chtml: { scale: 1.02 }
};
</script>
<script defer src="assets/mathjax/es5/tex-chtml.js"></script>
<script defer src="assets/particles.js"></script>
<script defer src="assets/app.js"></script>
</head>
<body>
<canvas id="particle-bg" aria-hidden="true"></canvas>
<div id="vignette" aria-hidden="true"></div>
<button id="sidebar-toggle" aria-label="切换目录">☰ 目录</button>
<aside id="sidebar">
  <div class="sidebar-head">
    <div class="brand">线性代数</div>
    <div class="brand-sub">图文合订本 · 101 篇</div>
    <a class="video-cta" href="__VIDEO_URL__" target="_blank" rel="noopener noreferrer">
      <span class="play">▶</span><span>观看配套视频教程</span><span class="arrow">↗</span>
    </a>
  </div>
  <nav id="toc">__TOC__</nav>
</aside>
<main id="content">
  <div id="content-inner">
    <header class="hero">
      <a class="cover-link" href="__VIDEO_URL__" target="_blank" rel="noopener noreferrer" aria-label="点击观看配套视频教程">
        <img src="assets/线性代数课封面16-9.jpg" alt="线性代数课封面">
        <span class="cover-play">▶</span>
      </a>
      <div class="hero-meta">
        <div class="hero-kicker">LINEAR ALGEBRA · VISUAL JOURNEY</div>
        <div class="hero-note">点击封面观看配套视频教程</div>
      </div>
    </header>
    __CONTENT__
  </div>
  <footer>
    <span>由 <code>html-articles/build.py</code> 生成 · 源文章未被修改</span>
    <a class="footer-video" href="__VIDEO_URL__" target="_blank" rel="noopener noreferrer">▶ 配套视频教程</a>
  </footer>
</main>
<a class="video-mini" href="__VIDEO_URL__" target="_blank" rel="noopener noreferrer" title="配套视频教程" aria-label="配套视频教程">▶</a>
<button id="theme-toggle" aria-label="切换配色主题" title="切换配色主题">☀</button>
<button id="back-to-top" aria-label="回到顶部">↑</button>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="合并 article.md 为单个 HTML")
    parser.add_argument("--only", help="只处理指定小节，逗号分隔，如 intro,1.1,7.1")
    parser.add_argument("--out", default="", help="输出子目录名，默认直接写 html-articles；预览可用 _preview")
    args = parser.parse_args()
    result = build(args.only, args.out)
    print(f"[done] {result['out_dir']}/index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
