# 똑똑한 육아 살림노트

직접 써 본 육아템·살림 기록과 해외직구 가격·관부가세 비교를 짧고 쉽게 정리하는 개인 블로그입니다.

- 주소: https://brandonccccc.github.io
- 방식: GitHub Pages + 순수 정적 HTML/CSS (Jekyll 사용 안 함, `.nojekyll`)

## 폴더 구조

```
.
├── index.html                 # 홈 (소개 + 카테고리 필터 + 글 카드 목록)
├── posts/
│   └── stokke-tripp-trapp-us-direct-buy.html   # 1호 글
├── scripts/
│   └── verify_blog.py         # 배포 전 자동 검증 스크립트 (Python 3 표준 라이브러리)
├── assets/
│   ├── css/style.css          # 공통 스타일 (모바일·아이패드 반응형)
│   └── img/                   # 글에 들어가는 스크린샷 이미지
├── robots.txt
├── sitemap.xml
├── rss.xml
├── favicon.ico
├── apple-touch-icon.png
└── .nojekyll
```

## 새 글 추가하기

1. `posts/` 폴더에 기존 글 HTML을 복사해 파일명을 바꾸고, 제목·날짜·본문·`canonical` 주소만 수정합니다.
2. `index.html`의 `<div class="post-list">` 안에 `<article class="post-card" data-category="해외직구">...</article>` 카드를 하나 추가합니다. (`해외직구` 자리에 새 카테고리 이름을 쓰면 필터 버튼도 하나 추가하면 됩니다.)
3. `sitemap.xml`에 새 글 주소를 추가하고, `rss.xml` 맨 위에 새 글 `<item>`을 추가합니다(한국어 글만, 최신순).
4. 커밋하기 전에 아래 **배포 전 검증**을 실행해 `exit 0`으로 통과하는지 확인한 뒤 `main` 브랜치에 push하면 1~2분 안에 배포됩니다.
5. 새 글도 기존 글처럼 `<head>` 끝에 GA4 측정 스니펫(`G-1YSFKWE7ZT`)을 그대로 넣습니다. 기존 글 `<head>` 끝의 `<!-- Google tag (gtag.js) -->` 주석부터 `gtag('config', 'G-1YSFKWE7ZT');`까지 복사해 `</head>` 바로 앞에 붙이면 됩니다.
6. 검색 노출 형식을 지킵니다.
   - `<title>`은 25~35자로 쓰고 블로그 이름과 `— 공식 가이드 기준`을 붙이지 않습니다. `og:title`, JSON-LD `headline`도 같은 문구로 맞춥니다.
   - `description`은 90자 안팎으로 검색어와 결론을 앞에 씁니다(기관명 나열 금지). `og:description`, JSON-LD `description`도 같은 문구로 맞춥니다.
   - 본문 끝 `back-link` 바로 위에 `<nav class="related">` 함께 보는 글 3개를 넣습니다.
   - JSON-LD는 `BlogPosting`(`author`, `publisher` 모두 `Organization`)과 `BreadcrumbList` 두 개를 넣습니다.
   - 아이콘 링크 3줄(`/favicon.ico`, `/assets/img/favicon-192.png`, `/apple-touch-icon.png`)을 그대로 둡니다.

## 배포 전 검증

- 글을 수정·추가하거나 배포 전에는 반드시 블로그 폴더에서 `python3 scripts/verify_blog.py`를 실행합니다.
- 오류가 하나라도 있으면 `파일명:라인 — 내용`을 출력하고 `exit 1`로 끝나므로, 표시된 항목을 고친 뒤 다시 실행합니다. 전부 통과하면 요약을 출력하고 `exit 0`으로 끝납니다.
- 외부 패키지 설치 없이 Python 3 표준 라이브러리만으로 동작합니다.
- 검사 항목: 필수 파일·`sitemap.xml`·`rss.xml`(누락·중복·최신순·날짜 형식)·JSON-LD JSON 유효성 / 홈 카드·카테고리 필터·로컬 이미지·CSS 파일 존재 / `요약 정리` 위치·세로 불렛 리스트(`<ul><li>` 최소 2개)·목차 앵커·표 `data-label`·키워드·해시태그·HTML 태그 균형 / 금지 표현(`한 줄 정리`)·시간 의존 표현·해요체(원문 인용은 스크립트 allowlist로만 예외) / 개인정보 패턴(예외 없음) / 오탈자·중복 공백·문장부호.
- 새 글에 해요체 원문 인용이 필요하면 `scripts/verify_blog.py`의 `TONE_ALLOWLIST`에 파일·구문·사유를 적어 추가합니다. 원고 문체 자체를 바꾸는 용도로 쓰지 않습니다.

## 주의

- 글 구성 원칙: `요약 정리`(`.summary-box`, `<h2 id="summary">요약 정리</h2>`)는 제목·메타·도입 문단 바로 아래, 목차(`.note.toc`)와 본문 섹션보다 위에 배치합니다. 목차의 첫 항목도 `요약 정리`로 둡니다.
- `요약 정리`는 상단에 세로 불렛 리스트(`<ul><li>`)로 작성합니다. 줄글 대신 항목을 `<li>`로 나눠 세로로 배치하고, `<li>`는 최소 2개 이상 둡니다.
- 작성 톤 원칙: 해요체 금지, 담백한 하십시오체(`~합니다 / ~했습니다 / ~입니다`) 사용.
- 스크린샷에는 주문번호·주소·이메일·실명 같은 개인정보를 담지 않습니다.
- 가격·세일·재고는 시점마다 변동되므로, 글에 "기준일"을 함께 적습니다.
