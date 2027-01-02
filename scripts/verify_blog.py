#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
똑똑한 육아 살림노트 — 배포 전 자동 검증 스크립트 (Python 3 표준 라이브러리 전용)

사용법:
    python3 scripts/verify_blog.py
    python3 scripts/verify_blog.py /path/to/blog-root

검사 항목:
  1. 필수 파일 및 XML/JSON 유효성 (index.html, sitemap.xml, rss.xml, robots.txt, 아이콘, JSON-LD)
  2. 홈 연동 & 로컬 링크/이미지·CSS 파일 존재
  3. HTML 구조·글 구성 원칙 (요약 정리 위치·세로 불렛 리스트, 목차 앵커, 표 data-label, 키워드/해시태그, 태그 균형)
  4. 문체·금지 표현 (한 줄 정리, 시간 의존 표현, 해요체)
  5. 개인정보 유출 방지 (예외 없음)
  6. 기본 오탈자/맞춤법 및 중복 공백/문장부호

문제가 하나라도 있으면 항목별 파일명·라인과 내용을 출력하고 exit 1,
전부 통과하면 요약을 출력하고 exit 0을 반환합니다.
"""

from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

# ---------------------------------------------------------------------------
# 상수 설정
# ---------------------------------------------------------------------------

REQUIRED_FILES = ("index.html", "sitemap.xml", "rss.xml", "robots.txt", "favicon.ico", "apple-touch-icon.png")
SITE_ORIGIN = "https://brandonccccc.github.io"
VALID_CATEGORIES = ("육아템", "해외직구", "생활상식")
VOID_ELEMENTS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
# 종료 태그를 생략할 수 있는(브라우저가 자동으로 닫아 주는) 태그
OPTIONAL_END_TAGS = {
    "p", "li", "dt", "dd", "option", "thead", "tbody", "tfoot",
    "tr", "td", "th", "colgroup",
}
# 새 태그를 만나면 자동으로 닫혀야 하는 그룹
AUTO_CLOSE_ON_OPEN = {
    "li": {"li"},
    "dt": {"dt", "dd"},
    "dd": {"dt", "dd"},
    "p": {"p"},
    "tr": {"tr", "td", "th"},
    "td": {"td", "th"},
    "th": {"td", "th"},
    "thead": {"tr", "td", "th", "thead", "tbody", "tfoot"},
    "tbody": {"tr", "td", "th", "thead", "tbody", "tfoot"},
    "tfoot": {"tr", "td", "th", "thead", "tbody", "tfoot"},
    "option": {"option"},
    "optgroup": {"option", "optgroup"},
}
RAW_TEXT_TAGS = {"script", "style"}

# 4. 문체 검사 규칙
FORBIDDEN_PHRASES = ("한 줄 정리",)
TIME_PAREN_RE = re.compile(r"(오늘|어제|내일)\(")
TIME_WORD_RE = re.compile(r"(오늘|어제|내일)(?!날)")
TONE_RE = re.compile(
    r"았어요|었어요|했어요|해요|있어요|없어요|같아요|할게요|거예요|잖아요|"
    r"[아어여]요|에요|예요|네요|세요|군요|지요|데요|나요"
)

# 문체 검사 allowlist: (파일(저장소 루트 기준 상대경로), 허용 구문, 사유)
# - 기존 글에 이미 들어 있는 원문 인용구만 예외 처리한다. 새 글에는 추가하지 않는다.
TONE_ALLOWLIST = [
    (
        "posts/ainuri-first-puzzle-review.html",
        "맞춰 보세요",
        "교보문고 상품 상세 이미지에 인쇄된 안내 문구를 그대로 인용(alt·figcaption)한 것이라 "
        "글쓴이의 해요체 문체가 아니다.",
    ),
]

# 4-2. 휴머나이즈 KR(im-not-ai, MIT) 핵심 AI 티 검사 — 오류로 차단
AI_TELL_ERROR_RULES = [
    ("이중 피동('~되어지~')", r"되어[지진집]"),
    ("번역투('~에 있어서')", r"에\s*있어서"),
    ("번역투('~에 의해')", r"에\s*의해\b"),
    ("AI 관용구('결론적으로')", r"결론적으로"),
    ("AI 관용구('시사하는 바가 크다')", r"시사하는\s*바가\s*크"),
    ("AI 관용구('주목할 만하~')", r"주목할\s*만[하한합]"),
    ("AI 관용구('종합하자면/요약하자면')", r"(종합하자면|요약하자면)"),
    ("AI 과장 표현('혁신적인')", r"혁신적인"),
    ("AI 과장 표현('패러다임')", r"패러다임"),
    ("AI 어휘('본질적으로')", r"본질적으로"),
    ("AI 비유('렌즈로 보~')", r"렌즈로\s*보"),
    ("AI 상투('핵심을 찔')", r"핵심을\s*찔"),
]
# 참고 경고용 (차단하지 않고 note로 출력)
AI_TELL_WARN_RULES = [
    ("번역투 후보('~를/을 통해')", r"[을를]\s*통해"),
    ("번역투 후보('가지고 있~')", r"가지고\s*있"),
    ("기계적 병렬 후보('첫째·둘째·셋째')", r"첫째.*둘째.*셋째"),
]

# 5. 개인정보 유출 방지: (표시 이름, 정규식) — 예외 없음
PRIVACY_PATTERNS = [
    ("이름(최병진)", r"최병진"),
    ("이름(신지윤)", r"신지윤"),
    ("아이 이름(유이)", r"유이"),
    ("네이버 아이디(byeongjin180)", r"byeongjin180"),
    ("스토케 주문번호(02777271)", r"02777271"),
    ("동네(봉천동)", r"봉천동"),
    ("동네(마북동)", r"마북동"),
    ("지역(관악구)", r"관악구"),
    ("전화번호 패턴(010-)", r"010-"),
]
PRIVACY_SCAN_EXTENSIONS = {".html", ".htm", ".xml", ".js"}
PRIVACY_SKIP_DIRS = {".git", "scripts", "node_modules"}

# 6. 오탈자/맞춤법: (잘못된 표기, 권장 표기)
TYPO_RULES = [
    ("얼는", "어는"),
    ("됬", "됐"),
    ("되요", "돼요"),
    ("안되", "안 돼 / 안 되"),
    ("몇일", "며칠"),
    ("어떻해", "어떻게"),
    ("왠만", "웬만"),
    ("오랫만", "오랜만"),
    ("금새", "금세"),
    ("역활", "역할"),
    ("할께", "할게"),
    ("갯수", "개수"),
    ("붙혀", "붙여"),
    ("않됨", "안 됨"),
    ("데고", "되고"),
]

URL_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")


# ---------------------------------------------------------------------------
# 결과 수집
# ---------------------------------------------------------------------------

class Report:
    def __init__(self) -> None:
        self.groups: list[dict] = []
        self._current: dict | None = None

    def start_group(self, title: str) -> None:
        self._current = {"title": title, "errors": [], "notes": []}
        self.groups.append(self._current)

    def error(self, file: str, line: int | None, message: str) -> None:
        self._current["errors"].append((file, line, message))

    def note(self, text: str) -> None:
        self._current["notes"].append(text)

    @property
    def error_count(self) -> int:
        return sum(len(g["errors"]) for g in self.groups)

    def print(self) -> None:
        for idx, g in enumerate(self.groups, 1):
            status = "통과" if not g["errors"] else f"실패 {len(g['errors'])}건"
            print(f"[{idx}] {g['title']} — {status}")
            for file, line, message in g["errors"]:
                loc = f"{file}:{line}" if line else file
                print(f"    ✗ {loc} — {message}")
            for n in g["notes"]:
                print(f"    · {n}")
        print("-" * 60)
        if self.error_count == 0:
            print("검증 통과: 6개 항목, 오류 0건")
        else:
            print(f"검증 실패: 오류 {self.error_count}건")


# ---------------------------------------------------------------------------
# 간단한 HTML 트리 파서 (표준 라이브러리 HTMLParser 기반)
# ---------------------------------------------------------------------------

class Node:
    __slots__ = ("tag", "attrs", "line", "children", "parent", "text")

    def __init__(self, tag: str, attrs: dict[str, str], line: int, parent: "Node | None"):
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.children: list["Node | str"] = []
        self.parent = parent
        self.text = ""

    def classes(self) -> list[str]:
        return self.attrs.get("class", "").split()

    def iter_nodes(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.iter_nodes()

    def find_all(self, tag: str | None = None, cls: str | None = None, id_: str | None = None):
        for node in self.iter_nodes():
            if tag and node.tag != tag:
                continue
            if cls and cls not in node.classes():
                continue
            if id_ and node.attrs.get("id") != id_:
                continue
            yield node

    def text_content(self) -> str:
        parts: list[str] = []

        def walk(n: "Node"):
            for c in n.children:
                if isinstance(c, str):
                    parts.append(c)
                elif c.tag not in RAW_TEXT_TAGS:
                    walk(c)

        walk(self)
        return "".join(parts)

    def own_text(self) -> str:
        return "".join(c for c in self.children if isinstance(c, str))


class TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", {}, 1, None)
        self.stack: list[Node] = [self.root]
        self.errors: list[tuple[int, str]] = []
        self.text_records: list[dict] = []  # {"line", "text", "node", "kind"}
        self.attr_records: list[dict] = []  # {"line", "text", "tag", "attr"}
        self.comments: list[dict] = []
        self.unclosed: list[Node] = []

    # --- 내부 유틸 ---
    def _auto_close_for_open(self, tag: str) -> None:
        close_set = AUTO_CLOSE_ON_OPEN.get(tag)
        if not close_set:
            return
        # 스택 위쪽에서 같은 그룹의 태그가 나올 때까지 그 사이의 생략 가능 태그를 닫는다.
        for i in range(len(self.stack) - 1, 0, -1):
            node = self.stack[i]
            if node.tag in close_set:
                # 그 사이에 있는 태그들이 모두 생략 가능한 태그여야 조용히 닫을 수 있다.
                between = self.stack[i + 1:]
                if all(n.tag in OPTIONAL_END_TAGS for n in between):
                    del self.stack[i:]
                return
            if node.tag in {"table", "ul", "ol", "div", "section", "article", "body"}:
                return

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        line, _ = self.getpos()
        attr_dict: dict[str, str] = {}
        for k, v in attrs:
            if k is None:
                continue
            attr_dict[k.lower()] = "" if v is None else v
        self._auto_close_for_open(tag)
        parent = self.stack[-1]
        node = Node(tag, attr_dict, line, parent)
        parent.children.append(node)
        if tag in VOID_ELEMENTS:
            return
        self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        line, _ = self.getpos()
        attr_dict = {k.lower(): ("" if v is None else v) for k, v in attrs if k is not None}
        parent = self.stack[-1]
        node = Node(tag, attr_dict, line, parent)
        parent.children.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        line, _ = self.getpos()
        if tag in VOID_ELEMENTS:
            return
        # 스택에서 가장 가까운 같은 태그를 찾는다.
        match_idx = None
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                match_idx = i
                break
        if match_idx is None:
            self.errors.append((line, f"닫는 태그 </{tag}>에 해당하는 여는 태그가 없습니다"))
            return
        intervening = self.stack[match_idx + 1:]
        bad = [n for n in intervening if n.tag not in OPTIONAL_END_TAGS]
        if bad:
            b = bad[-1]
            self.errors.append(
                (line, f"태그 순서 오류: <{b.tag}>({b.line}행)가 닫히기 전에 </{tag}>가 나왔습니다")
            )
        del self.stack[match_idx:]

    def handle_data(self, data: str) -> None:
        if not data:
            return
        parent = self.stack[-1]
        parent.children.append(data)
        line, _ = self.getpos()
        # 스크립트/스타일 내부(JSON-LD 등)는 본문 텍스트 검사 대상에서 제외
        if parent.tag in RAW_TEXT_TAGS or parent.tag == "#document":
            return
        if data.strip():
            self.text_records.append({"line": line, "text": data, "node": parent, "kind": "text"})

    def handle_comment(self, data: str) -> None:
        line, _ = self.getpos()
        self.comments.append({"line": line, "text": data})

    def handle_decl(self, decl: str) -> None:
        pass

    def handle_pi(self, data: str) -> None:
        pass

    def finish(self) -> None:
        leftover = self.stack[1:]
        for node in leftover:
            if node.tag not in OPTIONAL_END_TAGS:
                self.unclosed.append(node)
        self.stack = [self.root]


def parse_html(path: Path) -> tuple[TreeBuilder, str]:
    raw = path.read_text(encoding="utf-8")
    parser = TreeBuilder()
    parser.feed(raw)
    parser.close()
    parser.finish()
    # 속성(alt/title/aria-label/content) 텍스트 레코드 수집
    for node in parser.root.iter_nodes():
        for attr in ("alt", "title", "aria-label"):
            val = node.attrs.get(attr)
            if val and val.strip():
                parser.attr_records.append(
                    {"line": node.line, "text": val, "tag": node.tag, "attr": attr}
                )
        if node.tag == "meta" and node.attrs.get("name", "").lower() in {"keywords", "description"}:
            val = node.attrs.get("content", "")
            if val and val.strip():
                parser.attr_records.append(
                    {"line": node.line, "text": val, "tag": node.tag, "attr": node.attrs.get("name", "")}
                )
    return parser, raw


def snippet(text: str, limit: int = 70) -> str:
    s = re.sub(r"\s+", " ", text).strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# 검증 본체
# ---------------------------------------------------------------------------

class BlogVerifier:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.report = Report()
        self.html_files = sorted(
            p for p in root.rglob("*")
            if p.is_file() and p.suffix.lower() in {".html", ".htm"}
            and not any(part in {".git", "scripts", "node_modules"} for part in p.parts)
        )
        self.posts = sorted((root / "posts").glob("*.html")) if (root / "posts").is_dir() else []
        self.parsed: dict[Path, TreeBuilder] = {}
        self.raw: dict[Path, str] = {}
        self.ids: dict[Path, set[str]] = {}

    def rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def parse_all(self) -> None:
        for f in self.html_files:
            if f in self.parsed:
                continue
            try:
                parser, raw = parse_html(f)
            except Exception as exc:  # 파일 읽기/파싱 실패도 오류로 보고
                parser, raw = None, ""
                self.report.error(self.rel(f), None, f"HTML 파일을 읽지 못했습니다: {exc}")
            self.parsed[f] = parser
            self.raw[f] = raw
            if parser is not None:
                ids = set()
                for node in parser.root.iter_nodes():
                    if "id" in node.attrs and node.attrs["id"]:
                        ids.add(node.attrs["id"])
                self.ids[f] = ids

    def run(self) -> int:
        if not self.root.is_dir():
            print(f"블로그 루트 폴더를 찾을 수 없습니다: {self.root}")
            return 1
        self.parse_all()
        self.check_required_and_validity()
        self.check_home_and_local_links()
        self.check_structure()
        self.check_style()
        self.check_privacy()
        self.check_typos_and_punctuation()
        self.report.print()
        return 0 if self.report.error_count == 0 else 1

    # ---------------- 1. 필수 파일 및 XML/JSON 유효성 ----------------
    def check_required_and_validity(self) -> None:
        r = self.report
        r.start_group("필수 파일 및 XML/JSON 유효성")
        for name in REQUIRED_FILES:
            p = self.root / name
            if not p.is_file():
                r.error(name, None, "필수 파일이 없습니다")

        # sitemap.xml
        sitemap = self.root / "sitemap.xml"
        loc_urls: list[str] = []
        if sitemap.is_file():
            try:
                tree = ET.parse(sitemap)
                root_el = tree.getroot()
                for el in root_el.iter():
                    if el.tag.rsplit("}", 1)[-1] == "loc" and el.text:
                        loc_urls.append(el.text.strip())
                if not loc_urls:
                    r.error("sitemap.xml", 1, "<loc> URL이 하나도 없습니다")
            except ET.ParseError as exc:
                line, col = exc.position
                r.error("sitemap.xml", line, f"XML 파싱 오류: {exc}")
            for post in self.posts:
                rel_post = f"posts/{post.name}"
                if not any(url.rstrip("/").endswith(rel_post) for url in loc_urls):
                    r.error("sitemap.xml", None, f"{rel_post} URL이 sitemap.xml에 없습니다")
            # 홈 URL 포함 여부 확인
            if loc_urls and not any(url.rstrip("/") == SITE_ORIGIN for url in loc_urls):
                r.error("sitemap.xml", None, f"홈 URL({SITE_ORIGIN}/)이 sitemap.xml에 없습니다")

        rss_count = self.check_rss()

        # JSON-LD
        jsonld_re = re.compile(
            r'<script\b[^>]*type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            re.IGNORECASE | re.DOTALL,
        )
        for f in self.posts:
            raw = self.raw.get(f, "")
            matches = list(jsonld_re.finditer(raw))
            if not matches:
                r.error(self.rel(f), None, "JSON-LD(<script type=\"application/ld+json\">)가 없습니다")
                continue
            for m in matches:
                line = raw.count("\n", 0, m.start()) + 1
                block = m.group(1).strip()
                if not block:
                    r.error(self.rel(f), line, "JSON-LD 내용이 비어 있습니다")
                    continue
                try:
                    data = json.loads(block)
                except json.JSONDecodeError as exc:
                    r.error(self.rel(f), line + exc.lineno - 1, f"JSON-LD 파싱 오류: {exc.msg}")
                    continue
                if not isinstance(data, dict) or "@context" not in data or "@type" not in data:
                    r.error(self.rel(f), line, "JSON-LD에 @context 또는 @type이 없습니다")
        r.note(f"필수 파일 {len(REQUIRED_FILES)}개, 글 {len(self.posts)}편, sitemap URL {len(loc_urls)}개, rss 글 {rss_count}개 확인")

    def check_rss(self) -> int:
        """rss.xml: 한국어 글이 빠짐없이 한 번씩, 최신순으로 들어 있는지 확인하고 글 수를 반환한다."""
        r = self.report
        rss = self.root / "rss.xml"
        if not rss.is_file():
            return 0  # 필수 파일 검사에서 이미 보고
        try:
            items = ET.parse(rss).getroot().findall("./channel/item")
        except ET.ParseError as exc:
            r.error("rss.xml", exc.position[0], f"XML 파싱 오류: {exc}")
            return 0

        expected = {f"{SITE_ORIGIN}/posts/{p.name}" for p in self.posts}
        seen: set[str] = set()
        prev_date = None
        for item in items:
            link = (item.findtext("link") or "").strip()
            label = link or "(link 없음)"
            for tag in ("title", "description"):
                if not (item.findtext(tag) or "").strip():
                    r.error("rss.xml", None, f"{label} 항목의 <{tag}>이 비어 있습니다")
            if link not in expected:
                r.error("rss.xml", None, f"한국어 글 주소가 아니거나 파일이 없는 링크입니다: {label}")
            if link in seen:
                r.error("rss.xml", None, f"같은 글이 중복되었습니다: {label}")
            seen.add(link)
            if (item.findtext("guid") or "").strip() != link:
                r.error("rss.xml", None, f"<guid>가 <link>와 다릅니다: {label}")
            try:
                date = parsedate_to_datetime((item.findtext("pubDate") or "").strip())
                if date.tzinfo is None:
                    raise ValueError("시간대 없음")
            except (TypeError, ValueError, IndexError):
                r.error("rss.xml", None, f"<pubDate>가 없거나 형식이 잘못되었습니다: {label}")
                continue
            if prev_date is not None and date > prev_date:
                r.error("rss.xml", None, f"최신순이 아닙니다: {label}")
            prev_date = date
        for url in sorted(expected - seen):
            r.error("rss.xml", None, f"{url}이 rss.xml에 없습니다")
        return len(items)

    # ---------------- 2. 홈 연동 & 로컬 링크/이미지·CSS 존재 ----------------
    def check_home_and_local_links(self) -> None:
        r = self.report
        r.start_group("홈 연동 & 로컬 링크/이미지·CSS 파일 존재")
        index = self.root / "index.html"
        index_parser = self.parsed.get(index)
        post_names = {p.name for p in self.posts}

        if index_parser is not None:
            index_text = self.raw[index]

            # 필터 버튼
            filter_values: dict[str, int] = {}
            for btn in index_parser.root.find_all("button"):
                if "data-filter" in btn.attrs:
                    filter_values[btn.attrs["data-filter"]] = btn.line
            for cat, line in filter_values.items():
                if cat != "전체" and cat not in VALID_CATEGORIES:
                    r.error("index.html", line, f"필터 버튼 data-filter=\"{cat}\"가 허용 카테고리({', '.join(VALID_CATEGORIES)})가 아닙니다")

            # 글 카드
            linked_posts: dict[str, int] = {}
            cards = [n for n in index_parser.root.iter_nodes() if "post-card" in n.classes()]
            if not cards:
                r.error("index.html", None, "글 카드(article.post-card)가 하나도 없습니다")
            for card in cards:
                cat = card.attrs.get("data-category")
                if not cat:
                    r.error("index.html", card.line, "post-card에 data-category가 없습니다")
                elif cat not in VALID_CATEGORIES:
                    r.error("index.html", card.line, f"data-category=\"{cat}\"가 허용 카테고리({', '.join(VALID_CATEGORIES)})가 아닙니다")
                elif cat not in filter_values:
                    r.error("index.html", card.line, f"data-category=\"{cat}\"에 해당하는 필터 버튼(data-filter)이 없습니다")
                anchors = list(card.find_all("a"))
                card_hrefs = [a.attrs.get("href", "") for a in anchors]
                found_post = None
                for href in card_hrefs:
                    m = re.match(r"^(?:\./)?posts/([^/#?]+\.html)(?:[?#].*)?$", href)
                    if m:
                        found_post = m.group(1)
                        break
                if not found_post:
                    r.error("index.html", card.line, "post-card 안에 posts/*.html 링크가 없습니다")
                    continue
                if found_post not in post_names:
                    r.error("index.html", card.line, f"존재하지 않는 글 파일을 가리킵니다: posts/{found_post}")
                if found_post in linked_posts:
                    r.error("index.html", card.line, f"같은 글이 여러 카드에 중복 연결되었습니다: posts/{found_post}")
                linked_posts[found_post] = card.line

            for post in self.posts:
                if post.name not in linked_posts:
                    r.error("index.html", None, f"posts/{post.name} 링크가 홈(index.html)에 없습니다")
                if f"posts/{post.name}" not in index_text:
                    pass  # 위 카드 검사에서 이미 보고

            # 로컬 링크/리소스 존재 확인 (모든 HTML 파일)
            for f, parser in self.parsed.items():
                if parser is None:
                    continue
                rel_f = self.rel(f)
                for node in parser.root.iter_nodes():
                    # 이미지 / 스크립트 / 스타일시트 / 아이콘
                    targets: list[tuple[str, str]] = []
                    if node.tag == "img" and node.attrs.get("src"):
                        targets.append(("src", node.attrs["src"]))
                    if node.tag == "script" and node.attrs.get("src"):
                        targets.append(("src", node.attrs["src"]))
                    if node.tag == "link" and node.attrs.get("href"):
                        targets.append(("href", node.attrs["href"]))
                    if node.tag == "a" and node.attrs.get("href"):
                        targets.append(("href", node.attrs["href"]))
                    if node.tag == "source" and node.attrs.get("src"):
                        targets.append(("src", node.attrs["src"]))
                    for attr, value in targets:
                        val = value.strip()
                        if not val or val.startswith("#") or val.startswith("//"):
                            continue
                        if URL_SCHEME_RE.match(val):
                            continue  # http(s), mailto, tel, data: 등 외부/인라인
                        parsed = urlparse(val)
                        path_part = unquote(parsed.path)
                        if not path_part:
                            continue
                        if path_part.startswith("/"):
                            target = self.root / path_part.lstrip("/")
                        else:
                            target = (f.parent / path_part).resolve()
                        # 저장소 루트 밖을 가리키면 오류
                        try:
                            target.relative_to(self.root.resolve())
                        except ValueError:
                            r.error(rel_f, node.line, f"<{node.tag} {attr}=\"{val}\">가 블로그 폴더 밖을 가리킵니다")
                            continue
                        if not target.is_file():
                            r.error(rel_f, node.line, f"<{node.tag} {attr}=\"{val}\"> 대상 로컬 파일이 없습니다 ({self.rel(target)})")
                            continue
                        # 다른 로컬 HTML의 앵커(#id) 확인
                        if node.tag == "a" and parsed.fragment and target.suffix.lower() in {".html", ".htm"}:
                            if target in self.ids and parsed.fragment not in self.ids[target]:
                                r.error(rel_f, node.line, f"링크 앵커 #{parsed.fragment}가 {self.rel(target)}에 없습니다")

                # 같은 문서 내 #앵커 존재 확인
                for node in parser.root.iter_nodes():
                    if node.tag == "a":
                        href = node.attrs.get("href", "").strip()
                        if href.startswith("#") and len(href) > 1:
                            anchor = href[1:]
                            if anchor not in self.ids.get(f, set()):
                                r.error(rel_f, node.line, f"문서 내 앵커 #{anchor}에 해당하는 id가 없습니다")

        if index_parser is not None:
            n_cards = sum(1 for _ in index_parser.root.find_all("article", cls="post-card"))
            n_buttons = sum(1 for _ in index_parser.root.find_all("button"))
            r.note(f"홈 카드 {n_cards}개, 필터 버튼 {n_buttons}개 확인")

    # ---------------- 3. HTML 구조·글 구성 원칙 ----------------
    def check_structure(self) -> None:
        r = self.report
        r.start_group("HTML 구조·글 구성 원칙")

        for f in self.html_files:
            parser = self.parsed.get(f)
            if parser is None:
                continue
            rel_f = self.rel(f)

            # 태그 균형 오류
            for line, msg in parser.errors:
                r.error(rel_f, line, msg)
            for node in parser.unclosed:
                r.error(rel_f, node.line, f"<{node.tag}> 태그가 닫히지 않았습니다")

            # id 중복
            seen: dict[str, int] = {}
            for node in parser.root.iter_nodes():
                nid = node.attrs.get("id")
                if not nid:
                    continue
                if nid in seen:
                    r.error(rel_f, node.line, f"id=\"{nid}\"가 중복됩니다 (첫 번째: {seen[nid]}행)")
                else:
                    seen[nid] = node.line

        for f in self.posts:
            parser = self.parsed.get(f)
            if parser is None:
                continue
            rel_f = self.rel(f)
            root = parser.root

            # h2#summary + .summary-box
            summary_h2s = [n for n in root.find_all("h2") if n.attrs.get("id") == "summary"]
            summary_boxes = list(root.find_all("div", cls="summary-box"))
            summary_h2 = summary_h2s[0] if summary_h2s else None
            summary_box = summary_boxes[0] if summary_boxes else None
            if summary_h2 is None:
                r.error(rel_f, None, "h2#summary(요약 정리)가 없습니다")
            else:
                if not re.search(r"요약\s*정리", summary_h2.text_content()):
                    r.error(rel_f, summary_h2.line, f"h2#summary 제목이 '요약 정리'가 아닙니다: {snippet(summary_h2.text_content())}")
                # h2#summary가 .summary-box 안에 있는지 확인
                inside = False
                cur = summary_h2.parent
                while cur is not None:
                    if "summary-box" in cur.classes():
                        inside = True
                        break
                    cur = cur.parent
                if not inside:
                    r.error(rel_f, summary_h2.line, "h2#summary가 .summary-box 바깥에 있습니다")
            if summary_box is None:
                r.error(rel_f, None, ".summary-box가 없습니다")
            else:
                # 요약 정리는 세로 불렛 리스트(<ul><li>)로 작성한다
                summary_uls = list(summary_box.find_all("ul"))
                summary_lis = list(summary_box.find_all("li"))
                if not summary_uls:
                    r.error(rel_f, summary_box.line, ".summary-box 안에 불렛 리스트(<ul>)가 없습니다")
                elif len(summary_lis) < 2:
                    r.error(
                        rel_f,
                        summary_uls[0].line,
                        f".summary-box 불렛 리스트의 <li>가 {len(summary_lis)}개뿐입니다 (최소 2개 필요)",
                    )

            # .note.toc
            tocs = [n for n in root.iter_nodes() if "note" in n.classes() and "toc" in n.classes()]
            if not tocs:
                r.error(rel_f, None, "목차(.note.toc)가 없습니다")
            else:
                toc = tocs[0]
                if summary_box is not None and summary_box.line >= toc.line:
                    r.error(rel_f, summary_box.line, f".summary-box(요약 정리, {summary_box.line}행)가 목차(.note.toc, {toc.line}행)보다 뒤에 있습니다")
                if summary_h2 is not None and summary_h2.line >= toc.line:
                    r.error(rel_f, summary_h2.line, f"h2#summary({summary_h2.line}행)가 목차(.note.toc, {toc.line}행)보다 뒤에 있습니다")

                # 목차 앵커 검사
                toc_anchors = [a for a in toc.find_all("a") if a.attrs.get("href", "").startswith("#")]
                if not toc_anchors:
                    r.error(rel_f, toc.line, "목차(.note.toc)에 #앵커 링크가 없습니다")
                for a in toc_anchors:
                    href = a.attrs.get("href", "")
                    anchor = href[1:]
                    if not anchor or anchor not in self.ids.get(f, set()):
                        r.error(rel_f, a.line, f"목차 앵커 {href}에 해당하는 id가 문서에 없습니다: {snippet(a.text_content())}")
                if toc_anchors and toc_anchors[0].attrs.get("href") != "#summary":
                    r.error(rel_f, toc_anchors[0].line, f"목차 첫 항목이 #summary(요약 정리)가 아닙니다: {toc_anchors[0].attrs.get('href')}")

            # 표의 td에 data-label
            for table in root.find_all("table"):
                for td in table.find_all("td"):
                    if "data-label" not in td.attrs or not td.attrs.get("data-label", "").strip():
                        r.error(rel_f, td.line, f"표(table)의 <td>에 data-label이 없습니다: {snippet(td.text_content())}")

            # meta keywords
            kw_meta = [m for m in root.find_all("meta") if m.attrs.get("name", "").lower() == "keywords"]
            if not kw_meta:
                r.error(rel_f, None, "<meta name=\"keywords\">가 없습니다")
            else:
                content = kw_meta[0].attrs.get("content", "").strip()
                if not content:
                    r.error(rel_f, kw_meta[0].line, "<meta name=\"keywords\"> content가 비어 있습니다")

            # 해시태그
            hashtag_boxes = [n for n in root.iter_nodes() if "hashtags" in n.classes()]
            if not hashtag_boxes:
                r.error(rel_f, None, "하단 해시태그(.hashtags)가 없습니다")
            else:
                tags = []
                for span in hashtag_boxes[0].find_all("span"):
                    t = span.text_content().strip()
                    if t:
                        tags.append(t)
                if not tags:
                    r.error(rel_f, hashtag_boxes[0].line, "해시태그(.hashtags)가 비어 있습니다")
                elif not any(t.startswith("#") and len(t) > 1 for t in tags):
                    r.error(rel_f, hashtag_boxes[0].line, "해시태그(.hashtags) 안에 #태그가 없습니다")

            # 필수 메타 (title, description, canonical) 존재 확인
            for mname in ("description",):
                found = [m for m in root.find_all("meta") if m.attrs.get("name", "").lower() == mname]
                if not found or not found[0].attrs.get("content", "").strip():
                    r.error(rel_f, None, f"<meta name=\"{mname}\">가 없거나 비어 있습니다")

        r.note(f"HTML 파일 {len(self.html_files)}개, 글 {len(self.posts)}편 구조 검사 완료")

    # ---------------- 4. 문체·금지 표현 ----------------
    def _tone_allowlisted(self, rel_f: str, text: str) -> bool:
        for file_, phrase, _reason in TONE_ALLOWLIST:
            if file_ == rel_f and phrase in text:
                return True
        return False

    def check_style(self) -> None:
        r = self.report
        r.start_group("문체·금지 표현")
        allowed_hits = 0
        for f in self.html_files:
            parser = self.parsed.get(f)
            if parser is None:
                continue
            rel_f = self.rel(f)
            records = parser.text_records + parser.attr_records
            # 문서 전체 제목도 확인
            for rec in records:
                text = rec["text"]
                line = rec["line"]

                for phrase in FORBIDDEN_PHRASES:
                    if phrase in text:
                        r.error(rel_f, line, f"금지 표현 '{phrase}' 발견: {snippet(text)}")

                # 시간 의존 표현
                for m in TIME_PAREN_RE.finditer(text):
                    r.error(rel_f, line, f"시간 의존 표현 '{m.group(0)}' 발견: {snippet(text)}")
                for m in TIME_WORD_RE.finditer(text):
                    frag = m.group(0)
                    # '오늘(12-20)'처럼 괄호 패턴은 위에서 이미 보고했으면 중복 보고 생략
                    if text[m.start():m.start() + len(frag) + 1].endswith("(") and frag in ("오늘", "어제", "내일"):
                        continue
                    r.error(rel_f, line, f"시간 의존 표현 '{frag}' 발견: {snippet(text)}")

                # 해요체/반말 종결
                for m in TONE_RE.finditer(text):
                    if self._tone_allowlisted(rel_f, text):
                        allowed_hits += 1
                        continue
                    # 문맥 일부를 함께 보여 준다
                    start = max(0, m.start() - 12)
                    end = min(len(text), m.end() + 12)
                    ctx = text[start:end].replace("\n", " ")
                    r.error(rel_f, line, f"해요체/반말 종결 '{m.group(0)}' 발견: …{ctx}…")

                # 휴머나이즈 KR 핵심 AI 티 검사 (오류)
                for label, pat in AI_TELL_ERROR_RULES:
                    m = re.search(pat, text)
                    if m:
                        r.error(rel_f, line, f"AI 티({label}) 발견: {snippet(text)}")

                # 휴머나이즈 KR 참고 경고 (비차단)
                for label, pat in AI_TELL_WARN_RULES:
                    if re.search(pat, text):
                        r.note(f"[AI 티 참고] {rel_f}:{line} — {label}: {snippet(text)}")

        if allowed_hits:
            r.note(f"원문 인용 allowlist로 예외 처리한 해요체 구문 {allowed_hits}건 (사유는 스크립트 주석 참고)")
        for file_, phrase, reason in TONE_ALLOWLIST:
            if not (self.root / file_).is_file():
                r.error(file_, None, f"문체 allowlist 대상 파일이 없습니다: {phrase}")
        r.note(f"검사 대상 텍스트 레코드 {sum(len(p.text_records) + len(p.attr_records) for p in self.parsed.values() if p)}건")

    # ---------------- 5. 개인정보 유출 방지 ----------------
    def check_privacy(self) -> None:
        r = self.report
        r.start_group("개인정보 유출 방지")
        compiled = [(name, re.compile(pat, re.IGNORECASE)) for name, pat in PRIVACY_PATTERNS]
        scanned = 0
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in PRIVACY_SKIP_DIRS]
            for fn in filenames:
                p = Path(dirpath) / fn
                if p.suffix.lower() not in PRIVACY_SCAN_EXTENSIONS:
                    continue
                scanned += 1
                try:
                    content = p.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for lineno, line in enumerate(content.splitlines(), 1):
                    for name, rx in compiled:
                        m = rx.search(line)
                        if m:
                            r.error(self.rel(p), lineno, f"개인정보 패턴 {name} 발견: {snippet(line)}")
        r.note(f"HTML/XML/JS 파일 {scanned}개에서 개인정보 패턴 {len(PRIVACY_PATTERNS)}종 검사 (예외 없음)")

    # ---------------- 6. 오탈자/맞춤법·중복 공백/문장부호 ----------------
    def check_typos_and_punctuation(self) -> None:
        r = self.report
        r.start_group("기본 오탈자/맞춤법 및 중복 공백/문장부호")
        for f in self.html_files:
            parser = self.parsed.get(f)
            if parser is None:
                continue
            rel_f = self.rel(f)
            records = parser.text_records + parser.attr_records
            for rec in records:
                text = rec["text"]
                line = rec["line"]

                for wrong, right in TYPO_RULES:
                    idx = text.find(wrong)
                    if idx != -1:
                        ctx = text[max(0, idx - 15): idx + len(wrong) + 15].replace("\n", " ")
                        r.error(rel_f, line, f"오탈자 '{wrong}' → '{right}': …{ctx}…")

                # 중복 공백 (줄 안쪽에서 2칸 이상)
                for m in re.finditer(r"\S {2,}\S", text):
                    r.error(rel_f, line, f"중복 공백 발견: {snippet(text)}")
                    break

                # 문장부호 앞 공백
                for m in re.finditer(r"[가-힣A-Za-z0-9\)\]}]\s+[,.;:?!]", text):
                    r.error(rel_f, line, f"문장부호 앞 공백 발견: …{text[max(0, m.start()-10): m.end()+10]}…")

                # 중복 문장부호
                for m in re.finditer(r"([,;:!?])\1|(?<!\.)\.\.(?!\.)", text):
                    # 말줄임표(...)는 허용, 그 외 .. / ,, / !! / ?? 등은 오류
                    r.error(rel_f, line, f"중복 문장부호 '{m.group(0)}' 발견: {snippet(text)}")

                # 괄호 안쪽 공백
                for m in re.finditer(r"\(\s+[가-힣A-Za-z0-9]|[가-힣A-Za-z0-9]\s+\)", text):
                    r.error(rel_f, line, f"괄호 안쪽 공백 발견: {snippet(text)}")

        r.note(f"오탈자 규칙 {len(TYPO_RULES)}종 및 공백·문장부호 규칙 검사 완료")


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        print("사용법: python3 scripts/verify_blog.py [블로그 루트 폴더]")
        return 2
    if len(argv) == 2:
        root = Path(argv[1]).expanduser().resolve()
    else:
        root = Path(__file__).resolve().parent.parent
    print(f"블로그 검증 시작: {root}")
    print("=" * 60)
    return BlogVerifier(root).run()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
