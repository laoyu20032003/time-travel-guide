#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_book.py — 从 book/ 源文件生成 index.html。

源文件：
  book/manifest.json       唯一的卷/章顺序清单（章节只写 UUID）
  book/chapters/<uuid>.html  章节正文（不含章号、节号）
  book/volumes/<uuid>.html   卷首语
  book/pages/<id>.html       封面、凡例、索引、附录、技能卡等
  book/keywords.json         关键词 -> 稳定 ID
  book/template.html         页面外壳（CSS/JS）

生成：
  index.html               显示用最终书稿

编号规则：
  章号 = 在 manifest.json 中的全书顺序（从 1 开始）
  节号 = 章号.该章内顺序（从 1 开始）
  正文里的交叉引用写成 {{ref:<section-uuid>}} / {{sec:<section-uuid>}} /
  {{ch:<chapter-uuid>}}，构建时替换成当前编号。

用法：
  python tools/build_book.py
  python tools/build_book.py --output index.html
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BOOK = ROOT / "book"
DEFAULT_OUTPUT = ROOT / "index.html"

TOKEN_RE = re.compile(r"\{\{(ref|sec|ch|vol|vollabel):([0-9a-f-]{36})\}\}")
STAT_KEYS = ("volumes", "chapters", "sections")

CN_DIGITS = "零一二三四五六七八九"


def cn_num(n: int) -> str:
    """1..99 -> 一..九十九（用于卷号）。"""
    if not 1 <= n <= 99:
        raise ValueError(f"volume number out of range: {n}")
    if n < 10:
        return CN_DIGITS[n]
    tens, ones = divmod(n, 10)
    return ("" if tens == 1 else CN_DIGITS[tens]) + "十" + (CN_DIGITS[ones] if ones else "")


def is_active_volume(vol: dict) -> bool:
    """常规卷始终存在；临时卷在还没有章节时不计入目录与卷数。"""
    return bool(vol["chapters"]) or not vol.get("provisional", False)


def text_of(el: Tag | None) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def parse_source_section(path: Path) -> BeautifulSoup:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    return soup


def render_tokens(text: str, section_by_id: dict, chapter_by_id: dict,
                  volume_by_id: dict) -> str:
    def repl(m: re.Match) -> str:
        kind, uid = m.group(1), m.group(2)
        if kind == "ch":
            ch = chapter_by_id.get(uid)
            return f"第 {ch['no']} 章" if ch else m.group(0)
        if kind in ("vol", "vollabel"):
            vol = volume_by_id.get(uid)
            if not vol:
                return m.group(0)
            return vol["_label"] if kind == "vollabel" else vol["_short"]
        sec = section_by_id.get(uid)
        if not sec:
            return m.group(0)
        if kind == "sec":
            return sec["code"]
        return f"第 {sec['code']} 节"
    return TOKEN_RE.sub(repl, text)


def replace_tokens_in_soup(soup: BeautifulSoup, section_by_id: dict, chapter_by_id: dict,
                           volume_by_id: dict) -> int:
    count = 0
    for node in list(soup.descendants):
        if not isinstance(node, NavigableString):
            continue
        if node.parent and node.parent.name in ("script", "style"):
            continue
        s = str(node)
        if "{{" not in s:
            continue
        new = render_tokens(s, section_by_id, chapter_by_id, volume_by_id)
        if new != s:
            node.replace_with(new)
            count += 1
    return count


def build_sidebar(manifest: dict, chapter_by_id: dict) -> tuple[str, dict]:
    parts: list[str] = []
    legacy_map: dict[str, str] = {}

    def add_button(target: str, no: str, title: str, badge: str = "", plain: bool = False) -> None:
        cls = "tree-item plain" if plain else "tree-item"
        badge_html = f'<span class="badge">{html_mod.escape(badge)}</span>' if badge else ""
        parts.append(
            f'<button class="{cls}" data-target="{html_mod.escape(target)}">'
            f'<span class="no">{html_mod.escape(no)}</span>{html_mod.escape(title)}{badge_html}</button>'
        )

    for item in manifest["frontmatter"]:
        title = "章节索引（{} 章）".format(sum(len(v["chapters"]) for v in manifest["volumes"])) if item["id"] == "p-index" else item["nav_title"]
        add_button(item["id"], item.get("nav_no", "·"), title, item.get("badge", ""), plain=True)

    for vol in manifest["volumes"]:
        if not is_active_volume(vol):
            continue
        parts.append(f'<div class="tree-group">{html_mod.escape(vol["_label"])}</div>')
        for ch_entry in vol["chapters"]:
            cid = ch_entry["id"]
            ch = chapter_by_id[cid]
            legacy = ch.get("legacy_id", "")
            if legacy:
                legacy_map[legacy] = f"p-{cid}"
            add_button(f"p-{cid}", f"{ch['no']:02d}", ch["nav_title"], ch.get("badge", ""))

    if manifest.get("appendices"):
        parts.append('<div class="tree-group">附录 · 工艺问答录</div>')
        for item in manifest["appendices"]:
            add_button(item["id"], item.get("nav_no", "附"), item["nav_title"], item.get("badge", ""))

    for group in manifest.get("skills", []):
        parts.append(f'<div class="tree-group">{html_mod.escape(group["title"])}</div>')
        for item in group["items"]:
            add_button(item["id"], item.get("nav_no", "") or "", item["nav_title"], item.get("badge", ""))

    return "\n".join(parts), legacy_map


def build_index_table(manifest: dict, chapter_by_id: dict, section_counts: dict) -> str:
    rows: list[str] = []
    for vol in manifest["volumes"]:
        if not is_active_volume(vol):
            continue
        chs = vol["chapters"]
        for idx, entry in enumerate(chs):
            ch = chapter_by_id[entry["id"]]
            cnt = section_counts.get(entry["id"], 0)
            rng = f"{ch['no']}.1–{ch['no']}.{cnt}" if cnt else "—"
            cells = []
            if idx == 0:
                cells.append(f'<td rowspan="{len(chs)}">{html_mod.escape(vol["_label"])}</td>')
            cells.append(f'<td>{ch["no"]:02d} {html_mod.escape(ch["nav_title"])}</td>')
            cells.append(f"<td>{html_mod.escape(rng)}</td>")
            cells.append(f"<td>{cnt}</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
    return (
        "<table>\n<thead><tr><th>卷</th><th>章</th><th>节号</th><th>节数</th></tr></thead>\n<tbody>\n"
        + "\n".join(rows)
        + "\n</tbody>\n</table>"
    )


def build_keyword_html(keywords: list[dict], section_by_id: dict, chapter_by_id: dict) -> str:
    items: list[str] = []
    for kw in keywords:
        kind, uid, term = kw["kind"], kw["id"], kw["term"]
        if kind == "section":
            sec = section_by_id.get(uid)
            label = sec["code"] if sec else "?"
        else:
            ch = chapter_by_id.get(uid)
            label = f"第{ch['no']}章" if ch else "?"
        items.append(f"{html_mod.escape(term)} <b>{html_mod.escape(str(label))}</b>")
    return "　".join(items)


def plan_chapter(entry: dict, ch_no: int, intro_html: str) -> dict:
    """First pass: parse a chapter and assign its section numbers (no rendering yet)."""
    path = BOOK / entry["file"]
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    src = soup.select_one("section.chapter-source")
    if src is None:
        raise ValueError(f"missing .chapter-source in {path}")
    chapter_id = entry["id"]
    sections: list[dict] = []
    for i, block in enumerate(src.select("[data-sec-id]"), start=1):
        sid = block.get("data-sec-id")
        title = (block.get("data-sec-title") or "").strip()
        code = f"{ch_no}.{i}"
        sections.append({
            "id": sid,
            "code": code,
            "title": title,
            "chapter_id": chapter_id,
            "chapter_no": ch_no,
            "index": i,
        })
    return {
        "entry": entry,
        "ch_no": ch_no,
        "soup": soup,
        "src": src,
        "sections": sections,
        "intro_html": intro_html,
    }


def render_chapter(plan: dict, section_by_id: dict, chapter_by_id: dict,
                   volume_by_id: dict) -> str:
    """Second pass: fill all generated numbers/text now that every chapter/section is numbered."""
    soup = plan["soup"]
    src = plan["src"]
    sections = plan["sections"]
    entry = plan["entry"]
    ch_no = plan["ch_no"]
    intro_html = plan["intro_html"]
    chapter_id = entry["id"]

    # chapter number badge
    for el in src.select("[data-ch-num]"):
        el.string = f"{ch_no:02d}"

    # fill section headings
    blocks = src.select("[data-sec-id]")
    for block, rec in zip(blocks, sections):
        code, title = rec["code"], rec["title"]
        heading = (
            block.find("div", class_="no", recursive=False)
            or block.find("div", class_="clause-no", recursive=False)
            or block.find("div", class_="ev", recursive=False)
        )
        if heading is not None:
            heading.string = f"{code} · {title}" if title else code

    # regenerate .secs list
    secs_ol = src.find("ol", class_="secs")
    if secs_ol is not None:
        secs_ol.clear()
        for sec in sections:
            li = soup.new_tag("li")
            b = soup.new_tag("b")
            b.string = sec["code"]
            li.append(b)
            li.append(sec["title"])
            secs_ol.append(li)

    # fill range spans in sub-h headings
    current_span = None
    current_nums: list[str] = []

    def flush_range() -> None:
        nonlocal current_span, current_nums
        if current_span is not None:
            if current_nums:
                if len(current_nums) == 1:
                    current_span.string = f"第 {current_nums[0]} 节"
                else:
                    current_span.string = f"第 {current_nums[0]}–{current_nums[-1]} 节"
            else:
                current_span.string = ""
        current_span = None
        current_nums = []

    for child in list(src.children):
        if not isinstance(child, Tag):
            continue
        classes = set(child.get("class") or [])
        if child.name == "h3" and "sub-h" in classes:
            flush_range()
            span = child.find("span", attrs={"data-range": True})
            if span is not None:
                current_span = span
                current_nums = []
        elif child.get("data-sec-id"):
            sec = section_by_id.get(child.get("data-sec-id"))
            if sec:
                current_nums.append(sec["code"])
    flush_range()

    # cross references inside chapter
    replace_tokens_in_soup(soup, section_by_id, chapter_by_id, volume_by_id)

    # wrap as view
    view = soup.new_tag("section", attrs={
        "class": "view chapter-view",
        "id": f"p-{chapter_id}",
        "data-chapter-id": chapter_id,
        "data-legacy-id": entry.get("legacy_id", ""),
    })
    legacy = entry.get("legacy_id")
    if legacy:
        alias = soup.new_tag("span", attrs={"id": legacy, "class": "legacy-anchor"})
        view.append(alias)
    if intro_html.strip():
        intro_soup = BeautifulSoup(intro_html, "html.parser")
        for child in list(intro_soup.contents):
            view.append(child.extract() if isinstance(child, Tag) else NavigableString(str(child)))
    for child in list(src.children):
        view.append(child.extract())
    return str(view)


def render_page(page_id: str, manifest: dict, section_by_id: dict, chapter_by_id: dict,
                volume_by_id: dict, section_counts: dict, keywords: list[dict]) -> str:
    if page_id == "p-index":
        src = (BOOK / "pages" / "p-index.html").read_text(encoding="utf-8")
        intro = (
            f"全书 {manifest['_active_volume_count']} 卷，共 {len(chapter_by_id)} 章、{len(section_by_id)} 节。"
            "正文按章内节号编排（如 30.1、30.2）；章、节顺序由全书目录统一维护，"
            "构建时自动生成编号、目录与交叉引用。左边栏选章，或在这里按节号查。"
        )
        src = src.replace("{{INDEX_INTRO}}", intro)
        src = src.replace("{{INDEX_TABLE}}", build_index_table(manifest, chapter_by_id, section_counts))
        src = src.replace("{{KEYWORDS}}", build_keyword_html(keywords, section_by_id, chapter_by_id))
        soup = BeautifulSoup(src, "html.parser")
        replace_tokens_in_soup(soup, section_by_id, chapter_by_id, volume_by_id)
        return str(soup)
    path = BOOK / "pages" / f"{page_id}.html"
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    replace_tokens_in_soup(soup, section_by_id, chapter_by_id, volume_by_id)
    return str(soup)


def build(output: Path) -> None:
    manifest = load_json(BOOK / "manifest.json")
    keywords = load_json(BOOK / "keywords.json")
    template = (BOOK / "template.html").read_text(encoding="utf-8")

    # volume labels are generated from manifest order; never store "卷N" in source text
    volume_by_id: dict[str, dict] = {}
    for vi, vol in enumerate(manifest["volumes"], start=1):
        if vol["id"] in volume_by_id:
            raise ValueError(f"duplicate volume id in manifest: {vol['id']}")
        vol["_short"] = f"卷{cn_num(vi)}"
        vol["_label"] = f'{vol["_short"]} · {vol["name"]}'
        volume_by_id[vol["id"]] = vol
    manifest["_active_volume_count"] = sum(1 for vol in manifest["volumes"] if is_active_volume(vol))

    # chapter metadata (title/nav/badge from file attributes)
    chapters_flat: list[dict] = []
    for vol in manifest["volumes"]:
        for entry in vol["chapters"]:
            soup = BeautifulSoup((BOOK / entry["file"]).read_text(encoding="utf-8"), "html.parser")
            src = soup.select_one("section.chapter-source")
            if src is None:
                raise ValueError(f"missing .chapter-source in {entry['file']}")
            if src.get("data-chapter-id") != entry["id"]:
                raise ValueError(f"chapter id mismatch in {entry['file']}: {src.get('data-chapter-id')} != {entry['id']}")
            chapters_flat.append({
                **entry,
                "title": src.get("data-title", ""),
                "nav_title": src.get("data-nav-title", "") or src.get("data-title", ""),
                "badge": src.get("data-badge", ""),
                "legacy_id": src.get("data-legacy-id", entry.get("legacy_id", "")),
            })

    chapter_by_id: dict[str, dict] = {}
    for i, ch in enumerate(chapters_flat, start=1):
        if ch["id"] in chapter_by_id:
            raise ValueError(f"duplicate chapter id in manifest: {ch['id']}")
        ch["no"] = i
        chapter_by_id[ch["id"]] = ch

    # pass 1: plan every chapter and register all section IDs before any rendering
    section_by_id: dict[str, dict] = {}
    section_counts: dict[str, int] = {}
    chapter_plans: list[dict] = []
    for vol in manifest["volumes"]:
        intro_path = BOOK / vol["intro_file"]
        intro_html = intro_path.read_text(encoding="utf-8") if intro_path.exists() else ""
        intro_html = intro_html.replace("{{VOLLABEL}}", vol["_label"])
        for idx, entry in enumerate(vol["chapters"]):
            ch = chapter_by_id[entry["id"]]
            plan = plan_chapter(entry, ch["no"], intro_html if idx == 0 else "")
            chapter_plans.append(plan)
            section_counts[entry["id"]] = len(plan["sections"])
            for sec in plan["sections"]:
                if sec["id"] in section_by_id:
                    raise ValueError(f"duplicate section id: {sec['id']}")
                section_by_id[sec["id"]] = sec

    # pass 2: render every chapter with the complete ID -> number map
    chapter_html = [render_chapter(plan, section_by_id, chapter_by_id, volume_by_id) for plan in chapter_plans]

    sidebar, legacy_map = build_sidebar(manifest, chapter_by_id)

    content_parts: list[str] = []
    for item in manifest["frontmatter"]:
        content_parts.append(render_page(item["id"], manifest, section_by_id, chapter_by_id, volume_by_id, section_counts, keywords))
    content_parts.extend(chapter_html)
    for item in manifest.get("appendices", []):
        content_parts.append(render_page(item["id"], manifest, section_by_id, chapter_by_id, volume_by_id, section_counts, keywords))
    for group in manifest.get("skills", []):
        for item in group["items"]:
            content_parts.append(render_page(item["id"], manifest, section_by_id, chapter_by_id, volume_by_id, section_counts, keywords))

    stats = {
        "volumes": manifest["_active_volume_count"],
        "chapters": len(chapter_by_id),
        "sections": len(section_by_id),
    }
    out = template.replace("%%SIDEBAR%%", sidebar)
    out = out.replace("%%CONTENT%%", "\n\n".join(content_parts))
    out = out.replace("%%LEGACY_MAP%%", json.dumps(legacy_map, ensure_ascii=False))
    for k, v in stats.items():
        out = out.replace("{{STAT:%s}}" % k, str(v))

    leftover = re.findall(r"\{\{(?:ref|sec|ch|vol|vollabel|STAT):[^}]+\}\}", out)
    if leftover:
        raise ValueError(f"unresolved tokens in output: {leftover[:10]}")
    if "%%" in out:
        raise ValueError("unresolved %% placeholder in output")

    output.write_text(out, encoding="utf-8")
    print(f"OK chapters={stats['chapters']} sections={stats['sections']} volumes={stats['volumes']} out={output}")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="从 book/ 源文件构建《穿越指南》index.html")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 HTML")
    return ap.parse_args()


def main() -> None:
    build(parse_args().output)


if __name__ == "__main__":
    main()