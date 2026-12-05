# 코드 점검·수정 결과 — 2026-12-04
리뷰 qczzjjzymdxmludnqafyeaqoxazpuapi

## 점검 범위
최근추가한연결구간·경로확장·거치대표시·공식선형중첩계산의실제코드와API호출경로를중점검토했다. 기존분석/서비스/Solar는전체백엔드테스트로회귀확인하고ReactTypeScript/Vite·WIZ빌드및실브라우저를검증했다.
304개관련파일이모두수동정밀감사를받았다는뜻은아니며,프로젝트전체무결성이나모든자유질문정확성을보장하지않는다.

## 발견과 수정
### 1. 잘못된 경로 좌표에서 NaN인데 포함비율100%가 될 수 있음
- 대상:backend/research/cycleway_overlap.py.
- 재현:공식선은정상한국좌표,비교경로위도137.5°/잘못된좌표계를입력.기존코드는경로쪽범위검사를생략해투영길이NaN을만들었다. `min(1,NaN)`이1로남아가짜100%를반환했다.
- 영향:공식선형이아직실서비스에연결되지않아기존화면에100%를게시한사실은없다.추가자료연결시계산오류가날잠재문제였다.
- 수정:경로/공식선모두실LineString/MultiLineString·유효geometry·한국WGS84범위·양의유한미터길이검사.실제공식선URL/ISO기준일·유한비음수허용오차검사.잘못된입력은ValueError,정상같은선은여전히100%.
- 테스트:잘못된위도/투영좌표/퇴화선·NaN/무한/음수/bool/빈허용오차·잘못된날짜·정상동일선검사.

### 2. 손상된 버전 JSON이 서버500 발생
- 대상:backend/presentation/connection_review.py,station_capacity.py.
- 재현:active.json에유효JSON인null/배열/잘못된version자료형을넣으면기존예외처리에빠진TypeError가API밖으로전파됐다.
- 수정:자료형오류도명시적미준비안내로전환.손상된자료로구버전수치를대신반환하지않는다.
- 테스트:임시fixture의null/배열/숫자version·거치대null포인터.실제버전파일은손상시키지않았다.

### 3. 추가 도로망 결과가 docs 복사본을 검증없이 읽음
- 대상:backend/presentation/connection_review.py와신규connection_routes.py,scripts/collect/expand_connection_routes.py.
- 문제:본체결과는SHA검사하지만추가경로만docs JSON을그대로읽어,문서편집/복사오염이실제API값에바로영향을줄수있었다.
- 수정:불변버전data/derived/connection-route-expansion/<version>/results.json과원자적active포인터를읽도록통일.기간/행스키마/SHA검사·응답복사·변경파일캐시무효화.배치완료시검증된폴더만활성화한다.
- 마이그레이션:기존docs복사본과이미보존한불변파일의바이트일치를확인한뒤기존버전2bb77ce1ca0d4f357b95a35c7b19d64b7cb320087c0be8e755bda812693c0780를활성화.외부경로재요청·원본덮어쓰기없음.
- 테스트:SHA불일치차단·응답호출자변경격리·잘못된기간활성화차단.
- 결과6행은기존그대로이며문서복사본은더이상런타임입력이아니다.

### 4. 이전 대여소의 늦은 실패가 최신 거치대 정보 삭제 가능
- 대상:web component.bike.link/view.ts.
- 문제:성공경로에는대여소ID검사가있었지만catch는페이지generation만검사했다.같은도시에서A→B를빠르게선택후A요청이늦게실패하면정상B자료를available:false로지울수있었다.새대여소조회시이전거치대카드도잠시남을수있었다.
- 수정:거치대별요청순번을성공/실패모두검사.대여소선택시기존카드무효화.대여소본체요청도분석generation을확인해도시/기간/메뉴변경후이전응답배제.
- 실제브라우저회귀:서울ST-891의거치대요청만브라우저안에서1,500ms지연된HTTP500으로주입하고ST-2045의정상실API응답은통과.이전실패가도착한뒤에도최신55거치대/하루5.38건표시유지.운영데이터/서버응답은변조하지않았다.수치는실B응답이며합성성과로게시하지않는다.

### 5. 화면 종료 지도 정리·빈 연결구간 방어 부족
- 대상:web view.ts/view.pug,React ConnectionReview.tsx.
- 문제:새connectionMap이ngOnDestroy에서정리되지않았고연결구간이비면React/WIZ지도코드가첫행좌표를바로참조했다.
- 수정:종료시지도remove/참조해제·진행중응답무효화.렌더await뒤generation재확인.첫구간이없으면마커생성건너뛰고안내표시.
- 기존지도나분석기능삭제없음.브라우저메뉴/도시전환에서페이지오류없이동작확인.

## 검증
- 전체pytest **360 passed**,경고48개.기존343+이번회귀17개.
- Python compileall오류0.
- React TypeScript/Vite빌드성공,WIZ일반빌드성공.
- 기존실제UI검사재사용하되과거증빙은덮어쓰지않고새날짜폴더에작성:
  - 연결구간:React3개별/WIZ3개별+전체7조합.
  - 거치대:후보/재배치/상세/전체/타도시비노출9점검.
  - 모바일390px가로넘침없음,페이지오류0.
  - 추가별도비동기실패주입검사통과.
- 실제로컬connection-reviewAPI all/seoul/daejeon/sejong HTTP200·본체/검증된추가경로available확인.
- 거치대모듈코드변경으로기존코드해시가달라져오프라인사전계산을새버전으로작성.이번활성5d29d624b913c8303d6f4a4e6e9fba28e5cbfe1f2bb0f23f2f2335ae31dceb23의**두기간periods전체가이전7edcc5...번들과완전히동일**하다.숫자/점수수정없음.
- 연결구간활성2998f...와추가경로6행수치유지.이전버전/원시DB/원본보존.
- Shapely/pytest관련사용중단예정경고는남아있으며이번검사실패는아니다.
- 외부유료Solar호출·새OSRM호출·push·배포·서버재시작없음.

## 증빙·재현
[비동기실패주입](code-audit-20261204/capacity-race.json),[수치동일검사](code-audit-20261204/regression.json),
[연결화면7조합](code-audit-20261204/connection/browser.json),[거치대9점검](code-audit-20261204/capacity/browser.json).
브라우저문서는실제이번실행결과이며과거측정값을재사용한것이아니다.

```bash
python -m pytest backend/tests -q
python -m compileall -q backend scripts
npm --prefix frontend run build
python -m scripts.validate.code_audit_browser_20261204
python -m scripts.validate.capacity_race_20261204
python -m scripts.validate.wiz_source_snapshot
```

## 변경 파일
- backend/research/cycleway_overlap.py
- backend/presentation/connection_review.py,connection_routes.py,station_capacity.py
- scripts/collect/expand_connection_routes.py
- backend/tests/test_code_audit_20261204.py
- scripts/validate/code_audit_browser_20261204.py,capacity_race_20261204.py
- frontend/src/components/ConnectionReview.tsx
- web src/app/component.bike.link/view.ts,view.pug 및 통합 환경 스냅샷동기화본/source-manifest
- 본문서·docs/code-audit-20261204증빙
- 프로젝트devlog.md/날짜별상세로그

## 남은 제한
독립기간정확도·공식자전거도로실선형·현장실측·사람-AI작업시간은이코드감사로충족되지않는다.보호요약뒤실제모델전체문항검증을새로하지않았다.이번결과는재현된코드문제수정및지정된회귀검사통과이며“어떤입력에도오류없음”을보증하지않는다.
