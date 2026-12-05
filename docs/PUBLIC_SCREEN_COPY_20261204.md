# 사용자 화면 문구 정리 — 5개 페이지
리뷰 qczzjjzymdxmludnqafyeaqoxazpuapi · 2026-12-04

## 적용
web 현재5페이지(한눈에보기/개선지역찾기/자전거이용분석/AI분석보고서/분석결론)를확인하고React의대응화면/공통컴포넌트도정리했다. 기존디자인·수치·분석알고리즘·API·내부검증은유지했다.

|화면|표시 변경|
|---|---|
|한눈에보기|공통자료정보의버전해시제거,자료상태한글표시.관측기간·지도·핵심수치유지|
|개선지역찾기|‘입력·분석버전일치·해시’→‘분석기간’.재계산/코드갱신안내제거.연결구간출처의SQL·버전문구를이용기록/검증자료로정리|
|자전거이용분석|공통푸터해시제거.유사대여소근거의원시JSON을이름·유사도목록으로변경.군집/PageRank/OD결과보존|
|AI분석보고서|함수명→쉬운분석명,원시JSON/인자/모델ID/토큰표시제거.답변에사용한분석·확보여부·실제근거카드유지.검증실패/미지원안내는유지|
|분석결론|AI토큰최적화기록은화면에서제거,‘AI오류·사용량’→‘AI답변검증’.성과·반례·검증한계·알고리즘/Spark근거유지|

공통출처패널은기간/원본출처/시점차이/실제효과미확정에집중했다. 화면용중복readiness요청은React푸터에서제거했지만서버의신선도·출처·자료계약검증은삭제하지않았다.
AI추천질문에노출되던get_*문구도쉬운표현으로바꿨다. 사용된도구ID·토큰회계·원시근거·버전은백엔드/개발기록에그대로있고화면에출력하지않는다.
AI오류결과를‘확인완료’로표기하지않도록available:false또는error를자료부족으로분기한다.
실제데이터항목인‘원본코드N’과분석대여소ID,PageRank/K-means등의분석명은내부버전해시와다르므로보존했다.

## 검증
- React TypeScript/Vite·WIZ일반빌드성공.
- 백엔드376tests passed,48기존경고,compileall성공.
- Chromium 웹/React5화면,개선3탭,자료정보펼침,AI저장응답재생등26점검·페이지오류0.
- 390px모바일모든5화면가로넘침없음.
- 본문에서요청문구/64자리해시/b48f52a3a65d/get_*함수명/원시JSON표시없음을검사.
- AI는기존실제응답을테스트브라우저에서재생했다.해당재생단계POST는모두브라우저안에서응답해유료호출이외부로가지않게차단.실제새Solar응답검증은아니다.
- 초기화면검사에서WIZ입력창을textarea로가정해실패했다.실제접근성라벨‘분석질문’과‘메시지보내기’로수정후전체재실행통과.
- [실행 기록](public-copy-20261204/browser.json),동일폴더페이지별PC캡처·AI재생캡처.
- 소스스냅샷동기화. Git push/배포/서버재시작미수행.

## 변경 파일
web:src/app/component.bike.link/view.pug,view.ts.
React:
frontend/src/services/toolLabels.ts;
frontend/src/components/PlanningUpgrades.tsx,ConnectionReview.tsx,AuditDataInfo.tsx,PlanningPanel.tsx,CandidateEvidence.tsx,State.tsx,TransitPanel.tsx,MethodValidation.tsx;
frontend/src/pages/AIAgent.tsx,EvidencePanels.tsx.
검증:scripts/validate/public_copy_20261204.py,planning_upgrades_browser.py,agent_question_scope_browser.py(변경된문구계약반영).
web 통합 환경 스냅샷동기화본/source-manifest.
본기록/docs/public-copy-20261204증빙,프로젝트devlog쌍.
