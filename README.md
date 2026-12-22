# dnfm-calendar

던전앤파이터 모바일 **점검 · 이벤트 · 상점** 일정을 구독할 수 있는 캘린더(ICS)입니다.

- 구독 주소: <https://t2block.github.io/dnfm-calendar/dnfm.ics>
- 안내 페이지: <https://t2block.github.io/dnfm-calendar/>

## 포함 범위

| 분류 | 게시판 |
| --- | --- |
| 점검 | [공지사항](https://dnfm.nexon.com/News/Notice)의 **점검** 말머리 |
| 이벤트 | [이벤트](https://dnfm.nexon.com/News/Event)의 진행중이벤트 + 종료이벤트 (당첨안내는 제외) |
| 상점 | [칸나의 상점](https://dnfm.nexon.com/News/Store)의 판매중 + 판매종료 |

공지사항의 다른 말머리(공지, 확인중인현상)는 넣지 않습니다.

기간: **2026년 10월 1일 이후에도 진행 중인 항목만** 넣습니다. 종료일(포함)이 2026-10-01보다 앞선 항목은 제외하고, 2026년 10월 전에 시작했더라도 10월 1일 이후까지 이어지는 항목은 넣습니다.

## 규칙

- 종일 일정. DTSTART = 시작일, DTEND = 종료일 다음 날(ICS 종일 일정의 종료는 배타적).
- 종료 시각이 오전 6시처럼 이른 시각이어도 종료일 당일까지 포함합니다. 정확한 시각은 설명의 기간 원문에 있습니다.
- 종료일이 없는 항목(상시 / 별도 안내 시까지)은 시작일 하루짜리로 등록하고 설명에 표시합니다.
- 점검은 점검 당일 하루 일정입니다. 날짜는 제목의 M/D(요일)에서, 제목에 없으면 본문에서 가져옵니다.
- 이벤트·상점 기간은 목록의 기간 표시에서, 목록에 기간이 없으면 게시글 본문의 "이벤트 기간/판매 기간"에서 가져옵니다.
- 시작일을 확인할 수 없는 게시글은 넣지 않고 docs/report.json의 skipped에 기록합니다.
- 각 일정의 URL과 DESCRIPTION에 게시글 링크를 넣습니다.

## 갱신

아직 자동으로 갱신되지 않습니다. 새 공지를 반영하려면 아래 수동 실행 절차로 다시 만들어 커밋해야 합니다.

사이트는 Cloudflare 브라우저 검사를 사용해서 일반 HTTP 요청은 403이 됩니다. 그래서 스크립트는 헤드리스 Chrome으로 게시판을 연 뒤, 페이지가 사용하는 공개 목록 엔드포인트(/News/게시판/GetThreads)를 호출합니다.

## 파일

- scripts/fetch.mjs – 게시판 목록 수집 → data/threads.json
- scripts/fetch_views.mjs – 목록에 기간이 없는 게시글 본문 수집 → data/views/ (캐시)
- scripts/build.py – 기간 파싱 및 docs/dnfm.ics, docs/report.json 생성
- scripts/cdp.mjs, scripts/periods.py, scripts/bodytext.py, scripts/bodyperiod.py – 보조 모듈

수동 실행:

    node scripts/fetch.mjs data
    python3 scripts/build.py --data data --out docs --plan
    node scripts/fetch_views.mjs data
    python3 scripts/build.py --data data --out docs
