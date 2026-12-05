# 코드 재점검 및 추가 수정
작성일2026-12-04 · 리뷰qczzjjzymdxmludnqafyeaqoxazpuapi

## 기존5항목 재확인
앞선 [코드 감사](CODE_AUDIT_20261204.md)의 수정이 현재코드에남아있으며이번전체회귀검사에도통과했다.
1. 잘못된경로좌표·비유한길이는ValueError,NaN이100%중첩률로바뀌지않음.
2. 연결/거치대포인터null등은미준비응답.실제API정상자료4도시200.
3. 추가경로는문서복사본이아닌검증된불변버전+SHA로조회.
4. 이전대여소A의1.5초지연HTTP500을실제테스트브라우저에만주입해도정상B(ST-2045)의실거치대정보유지.
5. WIZ종료시지도remove·요청무효화·빈연결구간안내보존.실제메뉴/도시전환·모바일페이지오류0.
과거수정본을다시덮어쓴것이아니라확인후새로발견한문제를추가수정했다.

## 추가로 발견한4개 문제
### 1. 감사 JSON 내부 null에서 남아 있던500
planning-upgrades/audit.json이JSONnull이면audit.get에서AttributeError가발생했다.포인터null처리만으로는막히지않았다.
**수정:** 공통object_json경계검사로JSON객체외루트를거절.연결/가림/추가경로/계획결과reader에적용.정상nullable필드는유지.
**회귀:** 임시폴더의감사null은서버예외가아닌available:false.실운영파일은손상시키지않음.

### 2. 비정상 경로 수치를 ‘연결 확인’으로 승인
기존추가경로validate는routes가dict인지만보아model_connected의distance_m=NaN도통과시켰다.
**수정:** JSON의NaN/Infinity/-Infinity및1e999같은숫자오버플로거절.확인경로거리/시간/우회계수/스냅을유한수·범위검사하고스냅50m초과/거리0은확인상태승인금지.원래미확인상태는그대로보존.
**회귀:** NaN·무한·음수·0우회계수·과다스냅거절.기존17개감사fixture의정상경로도필수시간/스냅을포함하도록보완했다.이는판정을약화한것이아니라엄격한입력계약을유지하기위함이다.

### 3. 통신 실패 캐시가 계속 남아 재시도되지 않음
기존수집배치는RequestFailed까지파일로저장하고파일이있으면다음오프라인실행에서도그대로읽었다.
**수정:** 과거실패캐시는보존하면서새시도파일을추가저장.다음명시적배치에서요청예산이있을때만통신실패재시도.예산0이면외부요청없음.손상캐시/잘못된외부응답형식은연결확인으로승격하지않음.정상캐시는재사용.
**회귀:** fixture캐시의실패파일보존·새성공읽기·모의네트워크호출개수검증.테스트가새OSRM요청을실행한것이아님.

### 4. 같은 배치를 반복하면 FileExistsError 및 중복실행 가능
동일결과버전폴더가있어도무조건mkdir(exist_ok=False)로중단했고,경로결과검증전에docs복사본을갱신했다.
**수정:** 동일파일이면기존불변버전재사용,내용이다르면중단.파일잠금으로동시배치중복차단.검증·엄격JSON직렬화·활성화를통과한뒤에만문서복사본작성.
**회귀:** 모의배치연속3회·예산0의외부호출0·실패후예산1의재시도1회.실제원본·실제버전포인터를바꾸지않는tmp_path테스트.

## 검증 결과
- 전체 **376 tests passed**,48경고.이전360+신규16.
- Python compileall오류0.
- React TypeScript/Vite·WIZ일반빌드성공.
- 실제브라우저연결화면7조합·거치대9점검·별도늦은실패주입통과.모바일390px가로넘침없음·페이지오류0.
- 실제connection-review4범위모두HTTP200.이번로컬약229~464ms이며외부배포/OS콜드캐시성능이아님.
- 기존추가경로6행전체값은과거docs사본과동일.연결구간버전2998f...·추가경로2bb77c...유지.기존planning-upgrades ready확인.
- 원본/DB/추천점수/화면디자인변경없음.이번에는기존5항목의화면수정코드를추가로손대지않고백엔드/수집기검사만보강했다.
- 유료Solar·새OSRM실호출·Git커밋/push·배포·서버재시작없음.

## 증빙
- [16개 화면점검 및 별도 경합검사](code-followup-20261204)
- [정상API·수치불변](code-followup-20261204/regression.json)
- [실패주입](code-followup-20261204/race/capacity-race.json)
- backend/tests/test_code_followup_20261204.py:비정상JSON/경로/캐시/반복배치회귀16개.

## 변경 파일
- backend/presentation/json_evidence.py(신규)
- backend/presentation/connection_review.py,connection_routes.py,planning_upgrade_view.py
- scripts/collect/route_cache.py(신규),expand_connection_routes.py
- backend/tests/test_code_followup_20261204.py(신규)
- backend/tests/test_code_audit_20261204.py(정상fixture계약보완)
- scripts/validate/code_followup_browser_20261204.py(신규)
- 본문서·docs/code-followup-20261204/화면/검증기록
- 프로젝트devlog.md/상세로그
웹/React화면소스·기존분석수치는이번재점검에서수정하지않음.

## 재현
```bash
python -m pytest backend/tests -q
python -m compileall -q backend scripts
npm --prefix frontend run build
python -m scripts.validate.code_followup_browser_20261204
python -m scripts.validate.wiz_source_snapshot
```
배치회귀테스트는requests.get을모의응답으로대체하며실제공공라우터를호출하지않는다.

## 남은 범위
전체코드모든입력의무결성보증은아니다.실제재고·설치효과·미사용기간일반화·공식자전거도로실선형·사람평가는여전히별도자료/실측이필요하다.모든자유질문의Solar실호출을이번에반복하지않았다.48경고는pytest/Shapely의사용중단예정알림등이며별도라이브러리업데이트범위를남겼다.
