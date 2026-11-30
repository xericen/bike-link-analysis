# 06 팀234 역할표 — 실제 담당자 확인 필요

Git의 프로젝트 관련 저자는 주로 ReviewOps/ReviewOps Agent 계정이다. 자동화 계정을 학생 이름이나 실제 분담으로 해석할 수 없어 담당자는 확정하지 않았다.

|영역|구현·증빙 위치|담당 실명|팀 확인|
|---|---|---|---|
|데이터 수집·정규화·품질|scripts/collect, scripts/preprocess, data-contract·sources·원본검증 문서|확인 필요|미확인|
|공간·네트워크·군집 분석|backend/analysis, backend/research, 후보·검증 JSON|확인 필요|미확인|
|FastAPI·사전집계·Solar|backend/services, backend/agents, API·토큰·응답검증|확인 필요|미확인|
|웹·React 화면·지도|src/app/component.bike.link, frontend, integrations/prepared|확인 필요|미확인|
|검증·보고서·발표|backend/tests, scripts/validate, docs 및 이 발표 묶음|확인 필요|미확인|

## 이번에 조회한 Git 근거
프로젝트 backend/frontend/scripts/docs 경로로 한정한 기존 커밋에는 f36d19a(도시별 앵커),1be0e8d(취약 후보·순위),a150564(사전집계),e55b9af(보고서 정합성) 등이 있다. 이 작업에서 새 커밋·push를 생성하지 않았다.
자동계정의커밋건수는실제팀원기여량으로사용하지않는다. 미커밋작업·공동작성·외부발표준비는Git만으로확인되지않는다.

## 팀에서 채워야 할 내용
실제이름,담당범위,직접수행한분석/화면/자료/검증,관련파일또는커밋,함께검토한사람을기입하고모든팀원이확인한다. 한사람의여러역할·공동작업을허용한다. 기여확인전임의균등배분이나이름추정은하지않는다.
