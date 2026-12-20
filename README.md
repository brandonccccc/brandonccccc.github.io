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
├── assets/
│   ├── css/style.css          # 공통 스타일 (모바일·아이패드 반응형)
│   └── img/                   # 글에 들어가는 스크린샷 이미지
├── robots.txt
├── sitemap.xml
└── .nojekyll
```

## 새 글 추가하기

1. `posts/` 폴더에 기존 글 HTML을 복사해 파일명을 바꾸고, 제목·날짜·본문·`canonical` 주소만 수정합니다.
2. `index.html`의 `<div class="post-list">` 안에 `<article class="post-card" data-category="해외직구">...</article>` 카드를 하나 추가합니다. (`해외직구` 자리에 새 카테고리 이름을 쓰면 필터 버튼도 하나 추가하면 됩니다.)
3. `sitemap.xml`에 새 글 주소를 추가하고 `main` 브랜치에 push하면 1~2분 안에 배포됩니다.

## 주의

- 글 구성 원칙: `요약 정리`(`.summary-box`, `<h2 id="summary">요약 정리</h2>`)는 제목·메타·도입 문단 바로 아래, 목차(`.note.toc`)와 본문 섹션보다 위에 배치합니다. 목차의 첫 항목도 `요약 정리`로 둡니다.
- 작성 톤 원칙: 해요체 금지, 담백한 하십시오체(`~합니다 / ~했습니다 / ~입니다`) 사용.
- 스크린샷에는 주문번호·주소·이메일·실명 같은 개인정보를 담지 않습니다.
- 가격·세일·재고는 시점마다 변동되므로, 글에 "기준일"을 함께 적습니다.
