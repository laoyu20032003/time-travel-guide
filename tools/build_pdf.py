#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_pdf.py — 把《穿越指南》单文件 HTML 排成适合打印的 A4 白底 PDF。

做什么：
  1. 把网页界面（侧栏、翻页按钮、提示条）隐藏，按原书顺序展开全部正文。
  2. 把米黄纸底改为接近白色；把深色条文块改成浅色方框 + 正常深色文字。
  3. 插图按原比例、彩色保留，不再被网页的 max-height + cover 裁切。
  4. 自动把正文里嵌入的《短剧类型学报告》和 39 篇技能卡逐篇打印，再合并进来。
  5. 合并后统一加页码、PDF 书签与元信息。

用法：
  python tools/build_pdf.py
  python tools/build_pdf.py --input index.html --output 穿越指南-v0.4.pdf
  python tools/build_pdf.py --no-embeds          # 只打印正文，不含报告与技能卡
  python tools/build_pdf.py --no-page-numbers    # 不加页码
  python tools/build_pdf.py --no-outline         # 不生成 PDF 书签

依赖：Python 3.10+、playwright（含 chromium）、pymupdf。
  pip install playwright pymupdf
  python -m playwright install chromium
"""

from __future__ import annotations

import argparse
import html as html_mod
import io
import os
import re
import sys
import tempfile
import urllib.parse
from pathlib import Path

try:
    import pymupdf
    from playwright.sync_api import sync_playwright
except ImportError as exc:  # pragma: no cover
    sys.exit("缺少依赖：请先执行  python -m pip install playwright pymupdf，再执行  python -m playwright install chromium")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_INPUT = ROOT / "index.html"
DEFAULT_OUTPUT = ROOT / "穿越指南-v0.4.pdf"

A4_MARGIN = {"top": "16mm", "bottom": "18mm", "left": "17mm", "right": "17mm"}

# 主书稿打印样式：只改打印观感，不改磁盘上的 HTML。
MAIN_PRINT_CSS = r"""
html, body {
  height: auto !important;
  overflow: visible !important;
  background: #fffefa !important;
  color: #1b1916 !important;
  -webkit-print-color-adjust: exact !important;
  print-color-adjust: exact !important;
}
body { font-size: 10.5pt !important; line-height: 1.78 !important; }
.app { display: block !important; height: auto !important; overflow: visible !important; }
.sidebar, .menu-btn, .mask, .pager, .ext-tip, .ext-btn, .ext-row, .ext-pending { display: none !important; }
.content { height: auto !important; overflow: visible !important; background: #fffefa !important; }
.inner { max-width: none !important; width: auto !important; margin: 0 !important; padding: 0 !important; }

/* 每个 view 从新页开始，封面除外 */
.view {
  display: block !important;
  animation: none !important;
  break-before: page;
  page-break-before: always;
}
#p-cover {
  break-before: auto !important;
  page-break-before: auto !important;
}

p { margin: 0 0 7pt; orphans: 3; widows: 3; }
.muted { color: #6c665a !important; }
a { color: #7a2e27 !important; text-decoration: none !important; }
code { font-family: Consolas, "Courier New", monospace !important; font-size: 9pt !important; background: #f2efe8 !important; padding: 0 2pt !important; }
b, strong { color: #171512; }

/* 封面 */
.cover { padding: 18pt 0 0 !important; min-height: 245mm !important; display: flex !important; flex-direction: column !important; justify-content: center !important; }
.cover-grid { grid-template-columns: 1.12fr .88fr !important; gap: 24pt !important; align-items: center !important; }
.kicker, .eyebrow { font-size: 8.5pt !important; }
.cover h1 { font-size: 53pt !important; line-height: 1.04 !important; white-space: nowrap !important; }
.cover .lead { font-size: 14pt !important; margin: 18pt 0 6pt !important; }
.cover .sub { font-size: 9pt !important; margin-bottom: 16pt !important; }
.meta { gap: 6pt !important; }
.meta li { font-size: 8.5pt !important; padding: 3pt 8pt !important; background: #fbf9f3 !important; border-color: #d8d1c0 !important; }
.cover-fig img { width: 100% !important; max-width: 100% !important; max-height: 92mm !important; height: auto !important; object-fit: contain !important; border-radius: 0 !important; box-shadow: none !important; }
.cover-fig::after { inset: 7pt !important; }

/* 标题与分隔线 */
h2.title { font-size: 20pt !important; line-height: 1.35 !important; break-after: avoid !important; page-break-after: avoid !important; }
h3.sub-h { font-size: 13.5pt !important; margin: 18pt 0 8pt !important; break-after: avoid !important; page-break-after: avoid !important; }
h3.sub-h span { font-size: 8.5pt !important; }
.rule { margin: 9pt 0 13pt !important; break-after: avoid !important; page-break-after: avoid !important; }

/* 卡片统一改浅底、细框、无阴影 */
.notes-grid { grid-template-columns: 1fr 1fr !important; gap: 9pt !important; }
.note-card, .ch, .case, .tech, .poem, .callout, .art, .appendix {
  background: #fbf9f3 !important;
  border-color: #d8d1c0 !important;
  box-shadow: none !important;
  color: #1f1d1a !important;
  -webkit-box-decoration-break: clone;
  box-decoration-break: clone;
}
.note-card { padding: 11pt 12pt !important; }
.note-card p { font-size: 9.4pt !important; line-height: 1.75 !important; }
table { font-size: 9.2pt !important; margin: 4pt 0 12pt !important; }
th, td { padding: 5.5pt 7pt !important; border-bottom-color: #d8d1c0 !important; color: #2a2824 !important; }
th { color: #5b564c !important; background: #f4f1e8 !important; }
thead { display: table-header-group; }
tr { break-inside: avoid !important; page-break-inside: avoid !important; }
td:first-child { letter-spacing: .02em !important; }

/* 卷首／章卡 */
.vol-band { margin: 0 0 14pt !important; break-after: avoid !important; page-break-after: avoid !important; }
.vol-tag { background: #fbf9f3 !important; font-size: 8.5pt !important; padding: 3pt 9pt !important; }
.vol-lead { font-size: 10.2pt !important; line-height: 1.8 !important; margin: 10pt 0 12pt !important; }
.ch { padding: 13pt 15pt 12pt !important; break-inside: avoid !important; page-break-inside: avoid !important; }
.ch::before { width: 2pt !important; background: #e4dcc8 !important; }
.ch-head { gap: 10pt !important; margin-bottom: 8pt !important; break-inside: avoid !important; break-after: avoid !important; }
.ch-num { width: 30pt !important; height: 30pt !important; font-size: 9pt !important; background: #fbf9f3 !important; }
.ch-head h3 { font-size: 15pt !important; line-height: 1.4 !important; }
.ch-pos { font-size: 9.5pt !important; line-height: 1.65 !important; }
.secs { gap: 3pt !important; margin-bottom: 8pt !important; }
.secs li { font-size: 9.5pt !important; line-height: 1.65 !important; }
.secs b { font-size: 8pt !important; min-width: 22pt !important; }
.points { margin-top: 8pt !important; padding-top: 8pt !important; gap: 3pt !important; }
.points li { font-size: 9.4pt !important; line-height: 1.7 !important; }

/* 插图：保持彩色与原始比例，不裁切 */
.fig-in { margin: 11pt 0 !important; padding: 8pt 0 !important; break-inside: avoid !important; page-break-inside: avoid !important; border-color: #d8d1c0 !important; }
.fig-in img { width: auto !important; max-width: 100% !important; max-height: 92mm !important; height: auto !important; object-fit: contain !important; display: block !important; margin: 0 auto !important; border-radius: 0 !important; box-shadow: none !important; background: #ffffff !important; }
.fig-in.tall img { max-width: 58% !important; max-height: 122mm !important; padding: 0 !important; background: #fffefa !important; }
.vol-fig { margin: 0 0 14pt !important; break-inside: avoid !important; page-break-inside: avoid !important; }
.vol-fig img { width: auto !important; max-width: 100% !important; max-height: 95mm !important; height: auto !important; object-fit: contain !important; display: block !important; margin: 0 auto !important; border-radius: 0 !important; box-shadow: none !important; background: #ffffff !important; }
figcaption { font-size: 8.2pt !important; line-height: 1.5 !important; color: #6c665a !important; margin-top: 4pt !important; }

/* 正条文 */
.art { margin: 8pt 0 0 !important; padding: 10pt 12pt !important; border-radius: 0 !important; break-inside: auto; }
.art .no { font-size: 8.2pt !important; margin-bottom: 4pt !important; color: #8f352b !important; break-after: avoid !important; page-break-after: avoid !important; }
.art p { font-size: 10pt !important; line-height: 1.78 !important; margin-bottom: 6pt !important; color: #292722 !important; }

/* 深色条文块 → 浅底方框 + 深色正常文字 */
.clause {
  background: #f8f6ef !important;
  color: #1f1d1a !important;
  border: 1px solid #cfc6b4 !important;
  border-left: 3px solid #9a3b30 !important;
  box-shadow: none !important;
  padding: 11pt 13pt !important;
  margin: 10pt 0 !important;
  font-size: 9.8pt !important;
  line-height: 1.78 !important;
  break-inside: avoid !important;
  page-break-inside: avoid !important;
}
.clause p { color: #1f1d1a !important; margin-bottom: 4pt !important; }
.clause-no { color: #8f352b !important; font-size: 8pt !important; margin-bottom: 5pt !important; }
.clause .bat { font-size: 9.4pt !important; line-height: 1.75 !important; }
.clause .bat.a { color: #8a3a30 !important; }
.clause .bat.b { color: #2e5b55 !important; }

/* 其他小卡 */
.case, .tech, .poem { padding: 10pt 12pt !important; break-inside: avoid !important; page-break-inside: avoid !important; }
.case .quote { font-size: 9.7pt !important; line-height: 1.75 !important; }
.case .judge, .tech p, .poem-note { font-size: 9.4pt !important; line-height: 1.72 !important; }
.tech-grid, .poem-grid { gap: 8pt !important; }
.poem-text { font-size: 12pt !important; line-height: 1.65 !important; }
.callout { padding: 10pt 12pt !important; break-inside: avoid !important; }
.appendix { padding: 12pt 14pt !important; margin-top: 10pt !important; break-inside: avoid !important; page-break-inside: avoid !important; }
.appendix h3 { font-size: 12pt !important; margin-bottom: 6pt !important; }
.appendix ol { font-size: 9.5pt !important; line-height: 1.72 !important; }

/* 索引：压紧一行，允许跨页，表头重复 */
#p-index table { font-size: 8.9pt !important; }
#p-index th, #p-index td { padding: 3.25pt 5pt !important; }
#p-index tr { break-inside: avoid !important; page-break-inside: avoid !important; }
#p-index h3.sub-h { margin-top: 14pt !important; }
#p-index table + h3.sub-h { break-before: auto !important; }
"""

# 嵌入页（技能卡、报告）通用打印样式：每个文件样式不同，用 !important 统一压白、收边。
EMBED_PRINT_CSS = r"""
html, body {
  height: auto !important;
  overflow: visible !important;
  background: #fffefa !important;
  color: #1f1d1a !important;
  -webkit-print-color-adjust: exact !important;
  print-color-adjust: exact !important;
}
body { font-size: 10.5pt !important; line-height: 1.78 !important; }
.wrap, .container, .page, .content, main, article {
  max-width: none !important;
  width: auto !important;
  margin: 0 !important;
  padding: 0 !important;
}
p { margin-top: 0 !important; margin-bottom: 7pt !important; orphans: 3; widows: 3; }
h1 { font-size: 22pt !important; line-height: 1.35 !important; margin: 0 0 7pt !important; break-after: avoid !important; page-break-after: avoid !important; }
h1 small { font-size: 9.5pt !important; }
h2 { font-size: 14.5pt !important; line-height: 1.45 !important; margin: 18pt 0 7pt !important; break-after: avoid !important; page-break-after: avoid !important; }
h3 { font-size: 12pt !important; line-height: 1.5 !important; margin: 13pt 0 6pt !important; break-after: avoid !important; page-break-after: avoid !important; }
h4 { break-after: avoid !important; page-break-after: avoid !important; }
.dek { font-size: 10.5pt !important; line-height: 1.75 !important; }
.kicker, .muted, .small, .foot, figcaption, .lg { color: #6c665a !important; }
a { color: #7a2e27 !important; text-decoration: none !important; }
code { font-family: Consolas, "Courier New", monospace !important; font-size: 9pt !important; background: #f2efe8 !important; }
img { max-width: 100% !important; height: auto !important; max-height: 105mm !important; object-fit: contain !important; border-radius: 0 !important; box-shadow: none !important; }
figure { margin: 10pt 0 !important; break-inside: avoid !important; page-break-inside: avoid !important; }
table { width: 100% !important; font-size: 9pt !important; margin: 7pt 0 12pt !important; background: #fbf9f3 !important; }
th, td { padding: 5pt 6pt !important; border-color: #d8d1c0 !important; color: #2a2824 !important; vertical-align: top !important; }
th { background: #f2efe6 !important; color: #3d3a33 !important; }
thead { display: table-header-group; }
tr { break-inside: avoid !important; page-break-inside: avoid !important; }
.quote, .box, .callout, .card, .chip, .quote, .ext-pending {
  background: #fbf9f3 !important;
  border-color: #d8d1c0 !important;
  box-shadow: none !important;
  color: #1f1d1a !important;
  break-inside: avoid !important;
  page-break-inside: avoid !important;
}
.box p, .callout p, .quote p { color: #292722 !important; }
.card b { color: #9a3b30 !important; }
.cards { gap: 7pt !important; break-inside: avoid !important; }
.chip { break-inside: avoid !important; }
.bar { break-inside: avoid !important; page-break-inside: avoid !important; }
.bar .lb { width: 218px !important; flex: none !important; }
.bar .tk { min-width: 80px !important; }
.bar .vv { width: 110px !important; flex: none !important; white-space: nowrap !important; font-size: 8.5pt !important; }
.two { display: block !important; }
.two > * { min-width: 0 !important; }
.two + h2 { margin-top: 18pt !important; }
.cards { grid-template-columns: repeat(3, 1fr) !important; }
.step li { break-inside: avoid !important; page-break-inside: avoid !important; }
footer { margin-top: 18pt !important; padding-top: 8pt !important; border-top-color: #d8d1c0 !important; break-inside: avoid !important; }
"""

# 把仍然很深的“文字块”改成浅底深字；跳过图片、图表色条、没有文字的色块。
LIGHTEN_JS = r"""
() => {
  const rgbOf = (s) => {
    const m = (s || "").match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)/);
    if (!m) return null;
    return { r: +m[1], g: +m[2], b: +m[3], a: m[4] === undefined ? 1 : +m[4] };
  };
  const lum = (c) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  };
  const skip = new Set(["IMG", "SVG", "CANVAS", "VIDEO", "IFRAME", "PATH", "RECT", "CIRCLE", "LINE", "POLYLINE", "POLYGON", "TEXT", "BR", "HR"]);
  document.querySelectorAll("body *").forEach((el) => {
    if (skip.has(el.tagName)) return;
    const cs = getComputedStyle(el);
    const bg = rgbOf(cs.backgroundColor);
    const txt = (el.innerText || "").trim();
    if (!bg || bg.a < 0.55) return;
    if (lum(bg) >= 0.42) return;
    if (txt.length < 8 && !el.classList.contains("clause")) return;
    el.style.setProperty("background-color", "#f8f6ef", "important");
    el.style.setProperty("background-image", "none", "important");
    el.style.setProperty("color", "#1f1d1a", "important");
    el.style.setProperty("box-shadow", "none", "important");
    el.querySelectorAll("*").forEach((ch) => {
      if (skip.has(ch.tagName)) return;
      const cc = rgbOf(getComputedStyle(ch).color);
      if (cc && cc.a > 0.35 && lum(cc) > 0.64) ch.style.setProperty("color", "#1f1d1a", "important");
    });
  });
}
"""

# 等字体与所有图片真正就绪，防止 PDF 里掉图或回退字体。
WAIT_READY_JS = r"""
async () => {
  try { await Promise.race([document.fonts.ready, new Promise((r) => setTimeout(r, 4000))]); } catch (e) {}
  const imgs = Array.from(document.images || []);
  imgs.forEach((img) => { img.loading = "eager"; });
  await Promise.all(imgs.map((img) => {
    if (img.complete) return Promise.resolve();
    return new Promise((resolve) => {
      img.addEventListener("load", resolve, { once: true });
      img.addEventListener("error", resolve, { once: true });
      setTimeout(resolve, 8000);
    });
  }));
}
"""

MAIN_PREPARE_JS = r"""
(css) => {
  const style = document.createElement("style");
  style.id = "pdf-print-style";
  style.textContent = css;
  document.head.appendChild(style);
  document.documentElement.classList.add("pdf-mode");
  document.body.classList.add("pdf-mode");

  // 先记下主书稿各节标题，供合并后生成 PDF 书签。
  const sections = Array.from(document.querySelectorAll("section.view"))
    .filter((el) => el.id !== "p-db" && !el.id.startsWith("p-sk"))
    .map((el) => {
      const id = el.id;
      const isChapter = el.classList.contains("chapter-view");
      let title = "";
      if (id === "p-cover") {
        title = "封面";
      } else if (id === "p-appx") {
        title = "附录 · 工艺问答录";
      } else {
        const h = el.querySelector("h2.title") || el.querySelector(".ch-head h3") || el.querySelector("h1");
        title = h ? (h.innerText || "").trim() : "";
        if (isChapter) {
          const numEl = el.querySelector(".ch-num");
          const num = numEl ? (numEl.innerText || "").trim() : "";
          title = (num.padStart(2, "0") + " " + title).trim();
        }
      }
      return { id, title, is_chapter: isChapter };
    });

  // 报告和 39 张技能卡是独立 HTML，稍后单独打印再合并；主稿里先移除，避免出现空页。
  document.querySelectorAll("#p-db, section.view[id^='p-sk']").forEach((el) => el.remove());
  document.querySelectorAll("iframe").forEach((el) => el.remove());
  return sections;
}
"""


def file_uri(path: Path) -> str:
    return path.resolve().as_uri()


def resolve_html_src(src: str, base_dir: Path) -> Path | None:
    """把 iframe 的 src（file:// 或相对路径）解析成本地文件。"""
    if not src:
        return None
    parsed = urllib.parse.urlparse(src)
    if parsed.scheme == "file":
        raw = urllib.parse.unquote(parsed.path)
        if os.name == "nt" and raw.startswith("/") and len(raw) > 2 and raw[2] == ":":
            raw = raw[1:]
        p = Path(raw)
    elif parsed.scheme in ("http", "https"):
        return None
    else:
        p = (base_dir / urllib.parse.unquote(src)).resolve()
    return p if p.exists() else None


def prepare_page(page) -> None:
    page.wait_for_load_state("load", timeout=120000)
    page.evaluate(WAIT_READY_JS)


def print_page_to(page, out_path: Path) -> None:
    page.emulate_media(media="print")
    page.pdf(
        path=str(out_path),
        format="A4",
        margin=A4_MARGIN,
        print_background=True,
        display_header_footer=False,
        prefer_css_page_size=False,
    )


def collect_iframe_sources(page, base_dir: Path) -> list[Path]:
    srcs = page.eval_on_selector_all(
        "iframe.ext-frame",
        "els => els.map(e => e.getAttribute('src') || '')",
    )
    result: list[Path] = []
    seen: set[str] = set()
    for src in srcs:
        p = resolve_html_src(src, base_dir)
        if p is None:
            print(f"[warn] 跳过无法找到的嵌入页：{src}", file=sys.stderr)
            continue
        key = str(p.resolve()).lower()
        if key not in seen:
            seen.add(key)
            result.append(p)
    return result


def extract_html_title(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return path.stem
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if not m:
        return path.stem
    title = html_mod.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
    title = re.sub(r"\s+", " ", title)
    # 技能卡标题形如「如何生火 · 工艺问答录之一」，书签里保留前半即可。
    if " · 工艺问答录" in title:
        title = title.split(" · 工艺问答录")[0]
    return title or path.stem


def _find_text_page(doc, text: str, start: int, end: int) -> int:
    """在 [start, end) 里找包含 text 的第一页；先精确搜，再退回去空白后比对。"""
    if not text:
        return -1
    start = max(0, start)
    end = min(end, doc.page_count)
    for i in range(start, end):
        if doc[i].search_for(text):
            return i
    needle = re.sub(r"\s+", "", text)
    if len(needle) < 4:
        return -1
    for i in range(start, end):
        flat = re.sub(r"\s+", "", doc[i].get_text("text"))
        if needle in flat:
            return i
    return -1


def make_outline(doc, main_pages: int, sections: list[dict], embed_marks: list[tuple[int, str]]) -> list[list]:
    """根据主稿各节标题与嵌入页起始页，生成一级 PDF 书签。"""
    toc: list[list] = []
    cursor = 0
    index_end = -1
    for sec in sections:
        sid = sec.get("id", "")
        title = (sec.get("title") or "").strip()
        if not title:
            continue
        if sid == "p-cover":
            page = 0
        elif sid == "p-appx":
            # 每一节都从新页开始，所以从上一节起始页的下一页找，避免命中上一节正文里的“工艺问答录”。
            page = _find_text_page(doc, "附录 · 工艺问答录", cursor + 1, main_pages)
        else:
            start = cursor
            if sec.get("is_chapter") and index_end >= 0:
                start = max(start, index_end + 1)
            page = _find_text_page(doc, title, start, main_pages)
        if page < 0:
            continue
        toc.append([1, title, page + 1])
        cursor = page
        if sid == "p-index":
            tail = _find_text_page(doc, "另有一卷附录《工艺问答录》", page, main_pages)
            index_end = tail if tail >= 0 else page + 2
    for start_page, title in embed_marks:
        if title and 0 <= start_page < doc.page_count:
            toc.append([1, title, start_page + 1])
    return toc


def shrink_large_images(doc, threshold: int = 500_000, max_side: int = 1800, quality: int = 86) -> int:
    """把超过 threshold 字节的大图压成 JPEG，最长边不超过 max_side；小图原样不动。"""
    try:
        from PIL import Image
    except Exception:
        return 0
    cache: dict[int, bytes | None] = {}
    replaced = 0
    for page in doc:
        for info in page.get_images(full=True):
            xref = info[0]
            if xref not in cache:
                try:
                    raw = doc.extract_image(xref)
                    data = raw["image"]
                except Exception:
                    cache[xref] = None
                    continue
                if len(data) < threshold:
                    cache[xref] = None
                    continue
                try:
                    im = Image.open(io.BytesIO(data))
                    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                        rgba = im.convert("RGBA")
                        bg = Image.new("RGB", rgba.size, (255, 255, 255))
                        bg.paste(rgba, mask=rgba.split()[-1])
                        im = bg
                    else:
                        im = im.convert("RGB")
                    im.thumbnail((max_side, max_side), Image.LANCZOS)
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
                    new_data = buf.getvalue()
                    cache[xref] = new_data if len(new_data) < len(data) else None
                except Exception:
                    cache[xref] = None
            if cache[xref]:
                try:
                    page.replace_image(xref, stream=cache[xref])
                    replaced += 1
                except Exception:
                    pass
    return replaced


def merge_pdfs(
    parts: list[Path],
    output: Path,
    add_page_numbers: bool,
    use_outline: bool,
    main_sections: list[dict],
    embed_titles: list[str],
    optimize_images: bool,
) -> tuple[int, int, int]:
    merged = pymupdf.open()
    page_starts: list[int] = []
    page_offset = 0
    for part in parts:
        page_starts.append(page_offset)
        with pymupdf.open(str(part)) as src:
            merged.insert_pdf(src)
            page_offset += src.page_count

    if use_outline:
        embed_marks = [
            (page_starts[i + 1], embed_titles[i] if i < len(embed_titles) else f"附篇 {i + 1}")
            for i in range(len(parts) - 1)
        ]
        toc = make_outline(merged, page_starts[1] if len(page_starts) > 1 else merged.page_count, main_sections, embed_marks)
        if toc:
            merged.set_toc(toc)
    else:
        toc = []

    merged.set_metadata({
        "title": "穿越指南 · 第 0.4 版",
        "author": "穿越仙人（715131524@qq.com）",
        "subject": "穿越生存手册（A4 打印版）",
        "creator": "build_pdf.py",
        "producer": "Playwright Chromium + PyMuPDF",
        "keywords": "穿越, 生存手册, 古代生活, 工艺问答录",
    })

    total = merged.page_count
    if add_page_numbers:
        for i, page in enumerate(merged, start=1):
            if i == 1:
                continue  # 封面不压页码
            label = f"{i} / {total}"
            rect = pymupdf.Rect(0, page.rect.height - 34, page.rect.width, page.rect.height - 14)
            page.insert_textbox(
                rect,
                label,
                fontname="helv",
                fontsize=8.5,
                color=(0.42, 0.39, 0.35),
                align=pymupdf.TEXT_ALIGN_CENTER,
            )

    optimized = shrink_large_images(merged) if optimize_images else 0

    output.parent.mkdir(parents=True, exist_ok=True)
    merged.save(str(output), garbage=4, deflate=True, clean=True)
    merged.close()
    return total, len(toc), optimized


def pick_output_path(path: Path) -> Path:
    """目标 PDF 被预览器占用时，自动改用同目录的「-打印版」文件名。"""
    candidates = [path]
    candidates += [path.with_name(f"{path.stem}-打印版{path.suffix}")]
    candidates += [path.with_name(f"{path.stem}-打印版-{i}{path.suffix}") for i in range(2, 10)]
    for cand in candidates:
        try:
            cand.parent.mkdir(parents=True, exist_ok=True)
            with open(cand, "ab"):
                pass
            if cand != path:
                print(f"[warn] 目标文件被占用，改写到：{cand}", file=sys.stderr)
            return cand
        except PermissionError:
            continue
    raise PermissionError(f"无法写入输出文件：{path}")


def build(
    input_html: Path,
    output_pdf: Path,
    include_embeds: bool,
    page_numbers: bool,
    outline: bool,
    optimize_images: bool,
) -> None:
    input_html = input_html.resolve()
    output_pdf = pick_output_path(output_pdf.resolve())
    if not input_html.exists():
        raise FileNotFoundError(input_html)

    with tempfile.TemporaryDirectory(prefix="travel_guide_pdf_") as td:
        tmp = Path(td)
        parts: list[Path] = []
        main_sections: list[dict] = []
        embed_titles: list[str] = []

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)

            # 1) 主书稿
            page = context.new_page()
            page.goto(file_uri(input_html), wait_until="load", timeout=120000)
            prepare_page(page)
            embeds = collect_iframe_sources(page, input_html.parent) if include_embeds else []
            embed_titles = [extract_html_title(p) for p in embeds]
            main_sections = page.evaluate(MAIN_PREPARE_JS, MAIN_PRINT_CSS) or []
            page.evaluate(LIGHTEN_JS)
            prepare_page(page)
            main_pdf = tmp / "00_main.pdf"
            print_page_to(page, main_pdf)
            page.close()
            parts.append(main_pdf)

            # 2) 嵌入的报告与技能卡：逐篇打印，保持原书顺序
            if embeds:
                ep = context.new_page()
                for idx, src_path in enumerate(embeds, start=1):
                    ep.goto(file_uri(src_path), wait_until="load", timeout=120000)
                    prepare_page(ep)
                    ep.evaluate(
                        "(css) => { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); }",
                        EMBED_PRINT_CSS,
                    )
                    ep.evaluate(LIGHTEN_JS)
                    prepare_page(ep)
                    part = tmp / f"embed_{idx:02d}.pdf"
                    print_page_to(ep, part)
                    parts.append(part)
                ep.close()

            browser.close()

        total_pages, toc_count, optimized = merge_pdfs(
            parts,
            output_pdf,
            page_numbers,
            outline,
            main_sections,
            embed_titles,
            optimize_images,
        )

    size_mb = output_pdf.stat().st_size / 1024 / 1024
    print(
        f"OK  pages={total_pages}  embeds={len(embeds)}  bookmarks={toc_count}  "
        f"images_optimized={optimized}  size={size_mb:.1f}MB  out={output_pdf}"
    )


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="把《穿越指南》HTML 排成 A4 白底打印版 PDF")
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="输入 HTML")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 PDF")
    ap.add_argument("--no-embeds", action="store_true", help="不合并内嵌的报告与 39 篇技能卡")
    ap.add_argument("--no-page-numbers", action="store_true", help="不添加页码")
    ap.add_argument("--no-outline", action="store_true", help="不生成 PDF 书签")
    ap.add_argument("--keep-original-images", action="store_true", help="不压缩超过 500KB 的插图（文件会更大）")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    build(
        input_html=args.input,
        output_pdf=args.output,
        include_embeds=not args.no_embeds,
        page_numbers=not args.no_page_numbers,
        outline=not args.no_outline,
        optimize_images=not args.keep_original_images,
    )


if __name__ == "__main__":
    main()