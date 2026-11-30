# 서울 2025년12월 거치대 자료 보강
작성일:2026-11-28 · 팀234 · 리뷰 qczzjjzymdxmludnqafyeaqoxazpuapi

## 출처·확보 범위
- 고은서의 GitHub 업로드: [고정 커밋 ce0934e](https://github.com/xericen/bike-link-analysis/commit/ce0934eb70b3af3855742b4e23b7bf845f5b5fb5).
- 파일: 빅데/공공자전거 대여소 정보(25.12월 기준).xlsx, 시트 대여소현황.
- 내려받은 원본: data/raw/seoul-stations-202512-github.xlsx.
- 파일명에 기재된 기준월이2025년12월이다. 원본에 공식 다운로드 URL을 확인하지 못해 임의 기관명을 붙이지 않고 **팀 업로드 자료**로 표시했다.
- 원본 SHA256: dd6877f4781cefcd6513a6610b9f3a217017f99097ac00c47077d90f0912c010.
- 2,799개, 공식번호 중복0, 좌표 누락0. 거치대 수는 **LCD·QR 두 열의 합계33,780개**이며 실시간 운영 재고나 가용 자전거 수가 아니다.
- 컬럼: 공식 대여소 번호·이름·자치구·주소·위도·경도·설치시기·LCD 거치대·QR 거치대·운영방식. 복수행 헤더를 실제 위치에 맞춰 해석했다.
- 세종 버스카드 거래이력은 이번에 수령하지 않았다. 전달받은 신청·수령 대기 소식으로 대체 수치를 만들지 않았다.

## ID 검증
공식 숫자번호를 ST-숫자로 변환하지 않는다. 예: 공식108은 검증된 기존 ST-10에 대응한다.
이름 NFKC/공백 정규화 후 **양쪽 이름이 각각 유일하고**, 기존 마스터 좌표와 Haversine 거리≤30m인 경우에만 연결했다. 가까운 위치만으로 연결하거나 이름 중복을 자동 확정하지 않았다. 30m는 보수적 조인 허용오차이며 최적 기준을 입증한 값이 아니다.

|검증 결과|건수|
|---|---:|
|ID 연결|2,680|
|이름 미일치|84|
|기존 마스터 좌표 미확보|25|
|이름 중복·모호|8|
|좌표 차이30m 초과|2|
|미연결 합계|119|

연결된 거치대 열 합계32,323개, 미연결 자료 합계1,457개다. 미연결 원본119개는 이유와 함께 보존했다. 원래 마스터의 이름·좌표·capacity 필드는 덮어쓰지 않고, 시점이 구분된 보강 자료로 제공한다.
정규화·대응표·미연결 목록: data/reference/seoul_capacity_202512.json.

## 표시와 산정 방식
### 대여소 상세
거치대 수, 공식 번호, 선택 기간의 실제 대여량·반납량, 관측일 수, **거치대당 하루 대여량**을 표시한다.
거치대당 하루 대여=선택 기간 대여량/(파일의 LCD+QR 거치대 수×도시 관측일 수).
이용 기록·거치대 연결이 없으면 null/미연결이며0으로 채우지 않는다. 도시 관측일을 분모로 하므로 대여소별 실제 영업일이나 설치 시점을 반영한 회전율·수용률로 해석하지 않는다.
- ST-10 서교동 사거리: 공식108, 거치대10개.
- 공통2025-12: 대여612건·반납640건·31관측일 →1.974193548387097건/거치대/일.
- 서울2025년전체: 대여14,603건·365관측일 →4.000821917808219건/거치대/일.
다른 기간에도2025-12 시설 스냅샷을 참고한 것이며 당시 실제 수용 규모와 동일하다고 단정하지 않는다.

### 개선 후보
- 새 후보 상위3곳에 **주변500m 기존 대여소 수와 거치대 합계**를 나란히 표시한다. 전체 상위10개는 API에 있다.
- 공간 집계에는 원본2,799개 좌표를 이용한다. ID 미연결 위치도 공간상 시설 존재가 확인되므로 포함하되, 기존 ID와 연결된 수를 따로 보여준다. 이 개수는 선택기간 이용기록 존재 수와 같지 않을 수 있다.
- 예: 서울1위 grid-961000-1952500 주변500m 대여소2개·거치대27개·기존 ID 연결1개.
- 재배치 검토는 **기존 순서 그대로** 상위3개에 거치대 규모와 거치대당 대여량을 보강한다. 이 지표로 새로운 운영 우선순위를 학습하거나 대수를 산출하지 않았다.
- 기존 대여소 보완 탭에는 자료 범위·연결 현황을 보여주고, 정확한 수치는 해당 대여소 상세에서 확인한다.
- 전체 도시 선택에도 **서울 보강 자료**로 명시해 공통12월 결과를 표시한다. 대전·세종에 서울 거치대 수를 적용하지 않는다.

## API·AI·성능
GET /api/station-capacity?city=seoul&date_start=2025-12-01&date_end=2025-12-31&station_id=ST-10
- city=all은 서울 부분 보강을 공통월에 제공한다. 개별 서울은2025-01-01~12-31.
- 준비되지 않은 기간은 계산하지 않고 미준비 안내. 대전·세종은 이번 거치대 미확보로 응답한다.
- 기존 Solar 도구 get_station_details, get_site_planning, get_relocation_candidates의 결과에 rack_context를 추가했다. 기존 도구·기본 수치는 유지한다.
- 프롬프트에 시설 시점 차이·실제 재고와의 구분을 추가했다. 도구3개의 실제 함수 호출에서 근거 반환을 확인했다. **외부 유료 Solar 모델 답변은 이번에 호출하지 않았다.**

실시간 계산을 피하기 위해 두 관측기간 결과를 오프라인 작성했다. 새 버전 폴더에 저장하고 내용SHA256과 입력 크기/mtime을 확인한다. 입력·산출물 변경은 미준비로 전환하고 구버전을 성공으로 대신하지 않는다. 원본 KPI 캐시와 운영 점수는 수정하지 않았다.
data/derived/station-capacity/의 로컬 번들은 Git 제외 대상이며 다른 환경에서 재생성해야 한다. 최초 원본·정규화 스냅샷·버전은 자동 덮어쓰지 않는다. 매칭 원본을 수정할 때에는 새 시점/버전을 등록해야 한다.

## 재현
```bash
# 원본 다운로드·ID 조인. 기존 정규화 파일이 있으면 덮어쓰지 않고 중단.
python -m scripts.preprocess.import_seoul_capacity
# 두 기간 보강 조회 결과 사전 작성. 기존 동일 버전은 보존.
python -m scripts.preprocess.precompute_seoul_capacity
# 원본 재파싱/재매칭·조회·도구 확인
python -m scripts.validate.seoul_capacity
python -m scripts.validate.seoul_capacity_browser
python -m pytest backend/tests -q
python -m compileall -q backend scripts
npm --prefix frontend run build
```

## 검증 결과
- 백엔드332 tests passed(기존324+신규8), 경고40건. ID 모호성·거리오차·잘못된 ID 변환 금지·분모·미연결null·입력 변경 차단·응답 복사 검증.
- Python compileall·React TypeScript/Vite·web 일반빌드 통과.
- 원본 파싱/매칭 재실행 결과 저장된2,680/119목록과 완전 일치.
- 실제 로컬 API 두 기간 HTTP200, 약35~97ms(준비된 결과의 로컬 측정이며 외부 배포 콜드스타트 아님).
- 웹·React 개선후보/재배치 표와 대여소 상세, 모바일390px 확인. web 전체 공통월과 대전 전환 시 서울 자료 미노출도 점검했다. 캡처·정확한 결과는 [브라우저 기록](seoul-capacity-20261128/browser.json).
- [최종 데이터·API·도구 감사](seoul-capacity-20261128/audit.json). api-tools.json은 사전 계산 보완 도중의 초기 점검 기록이며 최종 버전은 audit.json 기준이다.
- 기존 KPI revision e830d4d1d65fbd2f25d771678f3fc182779b7dabaffb1e7dca65777012cb9a59와 앞선 planning-upgrades 버전 ready 유지.
- 원본/분석 DB·기존점수 덮어쓰기·Git push·배포·서버재시작 없음.

## 변경 파일
scripts/preprocess/import_seoul_capacity.py, precompute_seoul_capacity.py;
backend/presentation/station_capacity.py, backend/main.py, backend/agents/solar.py;
backend/tests/test_station_capacity.py;
frontend/src/components/CapacityContext.tsx, frontend/src/pages/Improvements.tsx, StationAnalysis.tsx;
web component.bike.link/view.ts, view.pug 및 integrations/prepared 동기화본;
scripts/validate/seoul_capacity.py, seoul_capacity_browser.py;
data/reference/seoul_capacity_202512.json;
README.md, docs/DATA_SOURCES.md, 본 문서·증빙 폴더, .gitignore, 프로젝트 devlog 쌍.

## 남은 확인
119개는 자동 연결하지 않았다. 2025-12 시설 스냅샷과 다른 기간 사이의 신설·이전·철거, 실제 재고와 가용 거치공간은 별도 자료가 필요하다. 높은 이용량/거치대만으로 증설 필요·부족을 확정하지 않는다. 세종 거래이력 수령 후 컬럼·노선·정류장ID·기간·가명처리 범위를 확인해야 한다.
