# -*- coding: utf-8 -*-
"""把四份构建文档和两份玩法说明生成到 web/docs/。

数据源：
- 文档/斗蛐蛐 材料基础属性 vX.docx
- 文档/斗蛐蛐 判定规则.docx
- 文档/斗蛐蛐 场景试跑.docx
- 文档/斗蛐蛐 敏感性检验.docx
- 对战说明.md / 擂台说明.md

四份 docx 每次 build_all 都会重建；本脚本在 web 步骤最后运行，保证网页内容跟数据同步。
"""
import html
import os
import re
import shutil
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

import catalog

try:
    from PIL import Image
except Exception:  # pragma: no cover - 缺 Pillow 时退回原图
    Image = None

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(BASE, "web")
DOCS_DIR = os.path.join(WEB, "docs")
IMG_DIR = os.path.join(DOCS_DIR, "img")
DOC_SOURCE_DIR = os.path.join(BASE, "文档")

THEME_BOOT = """  <script>
    /* 首屏前定主题，避免先白后黑：?theme= → localStorage → 系统 */
    (function () {
      var t = null;
      try { t = new URLSearchParams(location.search).get("theme"); } catch (e) {}
      if (t !== "dark" && t !== "light") {
        try { t = localStorage.getItem("dd.theme"); } catch (e) {}
      }
      if (t !== "dark" && t !== "light") {
        t = (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : "light";
      }
      document.documentElement.setAttribute("data-theme", t);
    })();
  </script>"""


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def web_version():
    """和主站共用 style.css / theme.js 的缓存版本号。"""
    index = os.path.join(WEB, "index.html")
    try:
        with open(index, encoding="utf-8") as f:
            vals = [int(v) for v in re.findall(r"\?v=(\d+)", f.read())]
        if vals:
            return str(max(vals))
    except OSError:
        pass
    return catalog.VERSION


def topnav():
    return """<nav class="topnav">
  <a href="../index.html#/select">选材</a>
  <a href="../index.html#/duel">对战</a>
  <a href="./index.html" class="on" aria-current="page">文档</a>
  <button id="themeBtn" class="navbtn" type="button" aria-pressed="false">☾ 深色</button>
</nav>"""


def site_footer():
    return ('<footer>材料斗蛐蛐 · <a href="../index.html#/select">选材台</a> / '
            '<a href="../index.html#/duel">擂台</a> · <a href="./index.html">文档</a></footer>')


def page_shell(browser_title, description, version, body):
    return ('<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n'
            '  <meta charset="utf-8" />\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
            f'  <title>{esc(browser_title)}</title>\n'
            '  <meta name="color-scheme" content="light dark" />\n'
            f'  <meta name="description" content="{esc(description)}" />\n'
            '  <link rel="icon" href="../favicon.svg" type="image/svg+xml" />\n'
            f'{THEME_BOOT}\n'
            f'  <link rel="stylesheet" href="../style.css?v={version}" />\n'
            '</head>\n<body>\n'
            f'{body}\n'
            f'<script src="../theme.js?v={version}"></script>\n'
            '</body>\n</html>\n')


def iter_blocks(doc):
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, doc)
        elif child.tag == qn("w:tbl"):
            yield Table(child, doc)


def has_picture(p):
    return any(el.tag == qn("a:blip") for el in p._p.iter())


def para_has_content(p):
    return bool(p.text.strip()) or has_picture(p)


class ImageStore:
    """docx 内的图片 → 压缩后的 webp / 原图兜底。"""

    def __init__(self, doc, prefix):
        self.doc = doc
        self.prefix = prefix
        self.n = 0
        self.cache = {}

    def save(self, rid, alt=""):
        if rid in self.cache:
            return self.cache[rid]
        try:
            part = self.doc.part.related_parts[rid]
            blob = part.blob
        except Exception:
            self.cache[rid] = None
            return None
        self.n += 1
        stem = f"{self.prefix}-{self.n:03d}"
        if Image is not None:
            try:
                im = Image.open(BytesIO(blob))
                im.load()
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGBA")
                try:
                    resample = Image.Resampling.LANCZOS
                except AttributeError:
                    resample = Image.LANCZOS
                im.thumbnail((320, 320), resample)
                name = stem + ".webp"
                im.save(os.path.join(IMG_DIR, name), "WEBP", quality=86, method=6)
                info = ("img/" + name, im.size[0], im.size[1])
                self.cache[rid] = info
                return info
            except Exception:
                # 极少数 Office 图元（EMF/WMF）Pillow 打不开，原样落盘交给浏览器
                pass
        ext = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
               "image/webp": "webp", "image/svg+xml": "svg"}.get(
                   getattr(part, "content_type", ""), "png")
        name = stem + "." + ext
        with open(os.path.join(IMG_DIR, name), "wb") as f:
            f.write(blob)
        info = ("img/" + name, 0, 0)
        self.cache[rid] = info
        return info


def image_tag(store, rid, alt):
    info = store.save(rid, alt)
    if not info:
        return ""
    src, w, h = info
    dims = f' width="{w}" height="{h}"' if w and h else ""
    return (f'<img src="{esc(src)}" alt="{esc(alt or "文档插图")}"{dims} '
            'loading="lazy" decoding="async">')


def run_html(run, store, alt):
    pieces = []
    if run.text:
        pieces.append(esc(run.text).replace("\n", "<br>"))
    for blip in run._r.iter(qn("a:blip")):
        rid = blip.get(qn("r:embed"))
        if rid:
            pieces.append(image_tag(store, rid, alt))
    inner = "".join(pieces)
    if not inner:
        return ""
    if run.bold:
        inner = "<strong>" + inner + "</strong>"
    if run.italic:
        inner = "<em>" + inner + "</em>"
    return inner


def para_inner(p, store, alt=""):
    return "".join(run_html(r, store, alt) for r in p.runs)


def cell_para_html(cell, store, alt):
    parts = []
    for p in cell.paragraphs:
        if not para_has_content(p):
            continue
        parts.append(f"<p>{para_inner(p, store, alt)}</p>")
    return "".join(parts)


def cell_inner(cell, store, alt):
    parts = []
    for p in cell.paragraphs:
        if not para_has_content(p):
            continue
        inner = para_inner(p, store, alt)
        if inner:
            parts.append(inner)
    return "<br>".join(parts)


def cell_has_picture(cell):
    return any(has_picture(p) for p in cell.paragraphs)


def is_card_table(table):
    if len(table.rows) != 1 or len(table.columns) != 2:
        return False
    cells = table.rows[0].cells
    return any(cell_has_picture(c) for c in cells)


def render_docx_table(table, store, alt):
    rows = list(table.rows)
    if not rows:
        return ""
    has_header = len(rows) > 1
    out = ['<div class="doc-table-wrap"><table class="doc-table">']
    start = 0
    if has_header:
        head = rows[0]
        cells = "".join(f'<th scope="col">{cell_inner(c, store, alt)}</th>' for c in head.cells)
        out.append("<thead><tr>" + cells + "</tr></thead>")
        start = 1
    body_rows = rows[start:]
    if body_rows:
        out.append("<tbody>")
        for row in body_rows:
            cells = "".join(f"<td>{cell_inner(c, store, alt)}</td>" for c in row.cells)
            out.append("<tr>" + cells + "</tr>")
        out.append("</tbody>")
    out.append("</table></div>")
    return "".join(out)


def material_section(heading_html, heading_plain, table, store, hid):
    left, right = table.rows[0].cells
    if cell_has_picture(right):
        fig_cell, text_cell = right, left
    elif cell_has_picture(left):
        fig_cell, text_cell = left, right
    else:
        return ""
    text_html = cell_para_html(text_cell, store, heading_plain)
    fig_html = ""
    for p in fig_cell.paragraphs:
        if not para_has_content(p):
            continue
        inner = para_inner(p, store, heading_plain + " 九维雷达图")
        if inner:
            fig_html += inner
    return ('<section class="doc-material">'
            f'<h3 id="{hid}">{heading_html}</h3>'
            '<div class="doc-material-body">'
            f'<div class="doc-material-text">{text_html}</div>'
            f'<div class="doc-material-fig">{fig_html}</div>'
            '</div></section>')


def parse_heading(p):
    name = p.style.name if p.style is not None else ""
    m = re.match(r"Heading\s+(\d+)$", name)
    return int(m.group(1)) if m else 0


def render_docx(path, prefix, fallback_title):
    doc = Document(path)
    store = ImageStore(doc, prefix)
    blocks = []
    for block in iter_blocks(doc):
        if isinstance(block, Paragraph):
            if para_has_content(block):
                blocks.append(block)
        else:
            blocks.append(block)

    # 文档开头两段普通文字是 Word 里的标题和副标题；网页页头会重排它们。
    lead = []
    start = 0
    while start < len(blocks) and len(lead) < 2:
        b = blocks[start]
        if isinstance(b, Paragraph) and b.style is not None and b.style.name == "Normal":
            text = b.text.strip()
            if text:
                lead.append(text)
                start += 1
                continue
        break
    title = lead[0] if lead else fallback_title
    subtitle = lead[1] if len(lead) > 1 else ""

    out = []
    toc = []
    counter = [0]
    material_count = [0]
    table_count = [0]

    def nid(kind="sec"):
        counter[0] += 1
        return f"{kind}-{counter[0]}"

    i = start
    while i < len(blocks):
        b = blocks[i]
        if isinstance(b, Paragraph):
            style = b.style.name if b.style is not None else ""
            level = parse_heading(b)
            heading_inner = para_inner(b, store, "")
            heading_plain = b.text.strip()
            if level:
                next_is_card = (i + 1 < len(blocks) and isinstance(blocks[i + 1], Table)
                                and is_card_table(blocks[i + 1]))
                if next_is_card and level >= 2:
                    hid = nid("mat")
                    out.append(material_section(heading_inner, heading_plain,
                                                blocks[i + 1], store, hid))
                    material_count[0] += 1
                    i += 2
                    continue
                hid = nid("sec")
                tag_level = min(level + 1, 6)
                out.append(f'<h{tag_level} id="{hid}">{heading_inner}</h{tag_level}>')
                if level == 1:
                    toc.append((hid, heading_plain))
                i += 1
                continue
            if style == "List Bullet":
                items = []
                while i < len(blocks):
                    cur = blocks[i]
                    if not isinstance(cur, Paragraph):
                        break
                    cstyle = cur.style.name if cur.style is not None else ""
                    if cstyle != "List Bullet":
                        break
                    inner = para_inner(cur, store, "")
                    if inner:
                        items.append(inner)
                    i += 1
                if items:
                    out.append("<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>")
                continue
            inner = para_inner(b, store, "")
            if inner:
                out.append("<p>" + inner + "</p>")
            i += 1
            continue

        # 表格：卡片的 1×2 表已经跟随标题处理，其余按表格输出
        out.append(render_docx_table(b, store, ""))
        table_count[0] += 1
        i += 1

    return {
        "title": title,
        "subtitle": subtitle,
        "content": "\n".join(out),
        "toc": toc,
        "images": store.n,
        "materials": material_count[0],
        "tables": table_count[0],
    }


# ---------- Markdown：两份玩法说明 ----------

def md_plain(s):
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return s.replace("**", "").replace(chr(96), "")


def _md_link(m):
    label, url = m.group(1), m.group(2)
    if not re.match(r"^(https?://|\.{0,2}/|#)", url):
        return m.group(0)
    return f'<a href="{url}">{label}</a>'


def md_inline(s):
    s = html.escape(s, quote=False)
    codes = []

    def stash(m):
        codes.append(m.group(1))
        return "\x00" + str(len(codes) - 1) + "\x00"

    s = re.sub(r"\x60([^\x60]+)\x60", stash, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _md_link, s)
    for i, code in enumerate(codes):
        s = s.replace("\x00" + str(i) + "\x00", "<code>" + code + "</code>")
    return s


LIST_RE = re.compile(r"^(\s*)([-*+]|\d+\.)\s+(.*)$")


def md_is_sep(line):
    s = line.strip()
    if not s or "-" not in s:
        return False
    s = s.strip("|")
    cells = [c.strip() for c in s.split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def md_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def md_list_line(line):
    m = LIST_RE.match(line)
    if not m:
        return None
    indent = len(m.group(1).replace("\t", "    "))
    return indent, m.group(2).endswith("."), m.group(3)


def md_render_list(lines):
    roots = []
    stack = []
    for line in lines:
        parsed = md_list_line(line)
        if not parsed:
            continue
        indent, ordered, text = parsed
        node = {"text": text, "ordered": ordered, "children": []}
        while stack and indent <= stack[-1][0]:
            stack.pop()
        if stack:
            stack[-1][1]["children"].append(node)
        else:
            roots.append(node)
        stack.append((indent, node))

    def render_nodes(nodes):
        pieces = []
        i = 0
        while i < len(nodes):
            ordered = nodes[i]["ordered"]
            group = []
            while i < len(nodes) and nodes[i]["ordered"] == ordered:
                group.append(nodes[i])
                i += 1
            tag = "ol" if ordered else "ul"
            inner = "".join(render_node(n) for n in group)
            pieces.append(f"<{tag}>{inner}</{tag}>")
        return "".join(pieces)

    def render_node(node):
        inner = "<li>" + md_inline(node["text"])
        if node["children"]:
            inner += render_nodes(node["children"])
        return inner + "</li>"

    return render_nodes(roots)


def markdown_to_content(src, fallback_title):
    lines = src.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    toc = []
    title = ""
    counter = [0]
    i = 0

    def nid():
        counter[0] += 1
        return f"sec-{counter[0]}"

    def starts_block(line, idx):
        if not line.strip():
            return True
        if re.match(r"^\s*#{1,6}\s+", line):
            return True
        if line.lstrip().startswith("\x60\x60\x60"):
            return True
        if LIST_RE.match(line):
            return True
        if re.match(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$", line):
            return True
        if "|" in line and idx + 1 < len(lines) and md_is_sep(lines[idx + 1]):
            return True
        return False

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.lstrip().startswith("\x60\x60\x60"):
            fence = line.lstrip()[3:].strip()
            i += 1
            code = []
            while i < len(lines) and not lines[i].lstrip().startswith("\x60\x60\x60"):
                code.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            cls = f' class="language-{esc(fence)}"' if fence else ""
            out.append(f"<pre><code{cls}>" + esc("\n".join(code)) + "</code></pre>")
            continue
        m = re.match(r"^\s*(#{1,6})\s+(.*?)\s*$", line)
        if m:
            level = len(m.group(1))
            text = m.group(2)
            if level == 1 and not title:
                title = md_plain(text).strip()
                i += 1
                continue
            tag_level = 2 if level == 1 else level
            hid = nid()
            out.append(f'<h{tag_level} id="{hid}">{md_inline(text)}</h{tag_level}>')
            if level == 2:
                toc.append((hid, md_plain(text).strip()))
            i += 1
            continue
        if re.match(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$", line):
            out.append("<hr>")
            i += 1
            continue
        if "|" in line and i + 1 < len(lines) and md_is_sep(lines[i + 1]):
            header = md_row(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                rows.append(md_row(lines[i]))
                i += 1
            t = ['<div class="doc-table-wrap"><table class="doc-table"><thead><tr>']
            t += [f'<th scope="col">{md_inline(c)}</th>' for c in header]
            t.append("</tr></thead>")
            if rows:
                t.append("<tbody>")
                for row in rows:
                    t.append("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in row) + "</tr>")
                t.append("</tbody>")
            t.append("</table></div>")
            out.append("".join(t))
            continue
        if LIST_RE.match(line):
            block = []
            while i < len(lines) and LIST_RE.match(lines[i]):
                block.append(lines[i])
                i += 1
            out.append(md_render_list(block))
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and not starts_block(lines[i], i):
            para.append(lines[i].strip())
            i += 1
        out.append("<p>" + md_inline(" ".join(para)) + "</p>")
    return {
        "title": title or fallback_title,
        "subtitle": "",
        "content": "\n".join(out),
        "toc": toc,
        "images": 0,
        "materials": 0,
        "tables": 0,
    }


# ---------- 页面 ----------

def toc_html(toc):
    if not toc:
        return ""
    items = "".join(f'<li><a href="#{hid}">{esc(label)}</a></li>' for hid, label in toc)
    return f'<nav class="docs-toc" aria-label="本页目录"><h2>本页目录</h2><ul>{items}</ul></nav>'


def doc_specs():
    attrs_name = f"斗蛐蛐 材料基础属性 v{catalog.VERSION}.docx"
    return [
        {
            "slug": "basic-attrs", "kind": "docx",
            "source": os.path.join(DOC_SOURCE_DIR, attrs_name),
            "short": "材料基础属性", "section": "核心参考", "badge": f"v{catalog.VERSION}",
            "kind_label": "构建文档",
            "desc": f"{len(catalog.MATERIALS)} 种材料的九维档位、九轴雷达图、判定数据与标签索引。",
            "prefix": "attrs",
        },
        {
            "slug": "rules", "kind": "docx", "source": catalog.OUT_RULES,
            "short": "判定规则", "section": "核心参考", "badge": f"v{catalog.VERSION}",
            "kind_label": "构建文档",
            "desc": "判定五步、九维口径、标签规则、现行场景参数与这套规则的边界。",
            "prefix": "rules",
        },
        {
            "slug": "scenario", "kind": "docx", "source": catalog.OUT_SCENE,
            "short": "场景试跑", "section": "试跑与分析", "badge": f"v{catalog.VERSION}",
            "kind_label": "构建文档",
            "desc": "三个场景的权重、逐名结果、问题清单与下一步（覆盖当前全部材料）。",
            "prefix": "scenario",
        },
        {
            "slug": "sensitivity", "kind": "docx", "source": catalog.OUT_SENS,
            "short": "敏感性检验", "section": "试跑与分析", "badge": f"v{catalog.VERSION}",
            "kind_label": "构建文档",
            "desc": "权重 ±20%、档位 ±1、每场景 200 次扰动，检验前三名稳不稳。",
            "prefix": "sensitivity",
        },
        {
            "slug": "guide-battle", "kind": "md",
            "source": os.path.join(BASE, "对战说明.md"),
            "short": "对战说明", "section": "玩法说明", "badge": "说明",
            "kind_label": "玩法说明",
            "desc": "数据来源、场景来源、判定规则、擂台机制和当前局限。",
            "prefix": "guide-battle",
        },
        {
            "slug": "guide-arena", "kind": "md",
            "source": os.path.join(BASE, "擂台说明.md"),
            "short": "擂台说明", "section": "玩法说明", "badge": "说明",
            "kind_label": "玩法说明",
            "desc": "牌堆怎么来、一局怎么玩、评级、赔率与已知局限。",
            "prefix": "guide-arena",
        },
    ]


def render_doc_page(spec, parsed, version):
    subtitle = parsed.get("subtitle") or spec["desc"]
    body = []
    body.append(topnav())
    body.append('<header class="docs-head"><div class="docs-head-inner">')
    body.append(f'<p class="docs-kicker"><a href="./index.html">文档</a> / {esc(spec["section"])}</p>')
    body.append(f'<h1>{esc(parsed["title"])}</h1>')
    body.append(f'<p class="docs-sub">{esc(subtitle)}</p>')
    body.append(f'<p class="docs-meta"><span class="docs-badge">{esc(spec["badge"])}</span>'
                f'<span>{esc(spec["kind_label"])}</span></p>')
    body.append("</div></header>")
    body.append('<main class="docs-main docs-page">')
    body.append('<p class="docs-back"><a href="./index.html">← 全部文档</a></p>')
    body.append(toc_html(parsed["toc"]))
    body.append('<article class="doc-content">')
    body.append(parsed["content"])
    body.append("</article></main>")
    body.append(site_footer())
    return page_shell(spec["short"] + " · 材料斗蛐蛐文档", spec["desc"], version, "\n".join(body))


def render_index(specs, version):
    body = [topnav()]
    body.append('<header class="docs-head"><div class="docs-head-inner">')
    body.append('<p class="docs-kicker">材料斗蛐蛐</p>')
    body.append("<h1>文档</h1>")
    body.append('<p class="docs-sub">材料属性、判定口径与试跑分析，随构建数据一起更新；'
                '另有对战和擂台的玩法说明。</p>')
    body.append('<p class="docs-meta"><span class="docs-badge">站内文档</span>'
                f'<span>{len(specs)} 份</span></p>')
    body.append("</div></header>")
    body.append('<main class="docs-main docs-index">')
    current = None
    for spec in specs:
        if spec["section"] != current:
            if current is not None:
                body.append("</div>")
            current = spec["section"]
            body.append(f'<h2 class="docs-section-title">{esc(current)}</h2>')
            body.append('<div class="docs-grid">')
        body.append('<a class="docs-card" href="./' + spec["slug"] + '.html">')
        body.append(f'<span class="docs-badge">{esc(spec["badge"])}</span>')
        body.append(f'<h3>{esc(spec["short"])}</h3>')
        body.append(f'<p>{esc(spec["desc"])}</p>')
        body.append('<span class="docs-more">阅读 →</span>')
        body.append("</a>")
    if current is not None:
        body.append("</div>")
    body.append('<p class="docs-note">四份主文档由构建脚本生成；玩法说明来自仓库根目录的 Markdown。'
                'AI 出题、联网检索和擂台仍然在「选材 / 对战」页里。</p>')
    body.append("</main>")
    body.append(site_footer())
    return page_shell("文档 · 材料斗蛐蛐", "材料斗蛐蛐的文档：基础属性、判定规则、场景试跑、敏感性检验、对战与擂台说明。",
                      version, "\n".join(body))


def main():
    os.makedirs(DOCS_DIR, exist_ok=True)
    if os.path.isdir(IMG_DIR):
        shutil.rmtree(IMG_DIR)
    os.makedirs(IMG_DIR)
    for name in os.listdir(DOCS_DIR):
        if name.endswith(".html"):
            os.remove(os.path.join(DOCS_DIR, name))

    version = web_version()
    specs = doc_specs()
    for spec in specs:
        if not os.path.exists(spec["source"]):
            raise FileNotFoundError(spec["source"])
        if spec["kind"] == "docx":
            parsed = render_docx(spec["source"], spec["prefix"], spec["short"])
        else:
            with open(spec["source"], encoding="utf-8") as f:
                parsed = markdown_to_content(f.read(), spec["short"])
        text = render_doc_page(spec, parsed, version)
        with open(os.path.join(DOCS_DIR, spec["slug"] + ".html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"  · {spec['short']}: {len(parsed['content'])} 字符，图 {parsed['images']}，"
              f"材料卡 {parsed['materials']}，表格 {parsed['tables']}")
    with open(os.path.join(DOCS_DIR, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_index(specs, version))
    print(f"  ✓ 站内文档 {len(specs)} 份，图片 {sum(1 for _ in os.scandir(IMG_DIR))}，使用 v{version} 缓存版本")


if __name__ == "__main__":
    main()
