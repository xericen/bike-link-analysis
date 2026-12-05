"""Readable, deterministic summaries of tool facts; no new model inference."""
from datetime import date
import math

def number(value):
    if isinstance(value, bool):
        return "예" if value else "아니요"
    if isinstance(value, int):
        return format(value, ",")
    if isinstance(value, float) and math.isfinite(value):
        if value.is_integer():
            return format(int(value), ",")
        displayed=format(value, ",.3f").rstrip("0").rstrip(".")
        return "약 "+(displayed if float(displayed.replace(",","")) != 0 else str(value))
    return str(value)

def day(value):
    try:
        d=date.fromisoformat(str(value))
        return f"{d.year}년 {d.month}월 {d.day}일"
    except (ValueError, TypeError):
        return str(value)

def summarize(report, evidence, context=None):
    paragraphs=["확인된 분석 자료를 바탕으로 쉽게 정리했습니다. AI 설명 중 확인되지 않은 내용은 제외했습니다."]
    if context and context.get("date_start") and context.get("date_end"):
        paragraphs.append("분석 기간: "+day(context["date_start"])+" ~ "+day(context["date_end"]))
    for call in evidence:
        packet=call.get("result",{})
        if call.get("tool")!="get_connection_review" or not packet.get("available"):continue
        paragraphs.append("별도 공통월 관측: 2025년12월, 주말·성탄절 제외22평일. 현재 선택기간을 대체하지 않습니다.")
        for city in packet.get("cities",[]):
            row=city["links"][0]
            paragraphs.append(row["station_id"]+" "+row["station_name"]+" ↔ "+row["anchor_name"]+
              ": 오전 "+number(row["morning"])+"건 / 전체 오전출발 "+number(row["morning_origin_total"])+"건 = "+
              number(row["morning_share"]*100)+"%, 오후 "+number(row["evening"])+"건, 두 방향 모두 "+
              number(row["both_days"])+"/22일 관측. 개인 왕복·실제 환승은 미확인입니다.")
        paragraphs.append("경로 부분은 별도 공통10개월의 현재 도로망 모델이며 실제 현장 단축시간이 아닙니다.")
        for row in packet.get("routes",[]):
            before=row.get("before_minutes");after=row.get("after_minutes")
            if before is None or after is None:
                paragraphs.append(row["site_id"]+" "+str(row["anchor_name"])+": 경로 미확인. 0분이나 통행 불가로 판단하지 않습니다.")
            else:
                paragraphs.append(row["site_id"]+" "+str(row["anchor_name"])+": 직접 도보 "+
                  format(before,".1f")+"분 → 자전거 연계 "+format(after,".1f")+"분, "+
                  ("연계가 느림" if after>before else "모델상 연계가 빠름")+
                  ". 실제 원인은 현장 확인 필요·미확인입니다.")
    described=set()
    handled_labels=set()
    for call in evidence:
        r=call.get("result",{})
        if call.get("tool")!="get_region_overview" or r.get("error") or r.get("total_rentals") is None:
            continue
        name=r.get("region_name",r.get("region_id","선택 도시"))
        key=(r.get("region_id"),r.get("period_start"),r.get("period_end"))
        if key in described:
            continue
        described.add(key)
        lines=[name]
        if r.get("period_start") and r.get("period_end") and (not context or (r["period_start"],r["period_end"]) != (context.get("date_start"),context.get("date_end"))):
            lines.append("이 자료의 기간: "+day(r["period_start"])+" ~ "+day(r["period_end"]))
        lines.append("이 기간의 총 자전거 이용은 "+number(r["total_rentals"])+"건입니다.")
        handled_labels.add(name+" 이용 건수")
        observed=r.get("observed_dates",[])
        if observed:
            handled_labels.add(name+" 실제 관측일수")
            lines.append("이용 자료가 확인된 날짜는 "+number(len(set(observed)))+"일입니다.")
        daily=r.get("daily",[])
        if daily:
            for most,choose in ((True,max),(False,min)):
                value=choose(row["rental_count"] for row in daily)
                raw_dates=[row["date"] for row in daily if row["rental_count"]==value]
                dates=[day(d) for d in raw_dates]
                handled_labels.add(name+" "+("일별 최대" if most else "일별 최소")+" ("+", ".join(raw_dates)+")")
                lines.append("하루 이용이 가장 "+("많은" if most else "적은")+" 날은 "+", ".join(dates)+"이며, "+number(value)+"건입니다.")
        paragraphs.append("\n".join(lines))
    for call in evidence:
        result=call.get("result",{})
        if call.get("tool")!="get_project_conclusion" or not result.get("available"):continue
        paragraphs.append("별도 결론의 선정기간: "+result.get("period_label",result.get("scope_note","별도 공통10개월 또는 개별전체기간"))+
                          ". 아래는 현재 도로망 모델이며 현재 선택12월의 실제 통행시간이 아닙니다.")
        for city in result.get("cities",[]):
            for row in city.get("candidates",[]):
                route=row.get("route",{});before=route.get("before_minutes");after=route.get("after_minutes")
                label=row["site_id"]+" "+str(route.get("anchor_name") or "")
                if not isinstance(before,(int,float)) or not isinstance(after,(int,float)):
                    paragraphs.append(label+": 경로 미확인. 실제 시간과 통행 가능 여부는 추가 확인이 필요합니다.")
                else:
                    paragraphs.append(label+": 직접 도보 "+format(before,".1f")+"분 → 자전거 연계 "+format(after,".1f")+"분, "+
                      ("연계가 느림" if after>before else "모델상 연계가 빠름")+". 느리거나 크게 우회하는 실제 원인은 현장 확인 필요·미확인입니다.")
    # Preserve other tool facts, including station/candidate IDs, instead of inventing interpretation.
    facts=[x for x in report.get("key_findings",[]) if x["label"] not in handled_labels]
    if facts:
        lines=[]
        for fact in facts[:12]:
            label=fact["label"].replace("실제 관측일수","자료가 확인된 날짜 수")
            label=label.replace("주변1km 관측 대여","주변 1km에서 기록된 대여")
            value=fact["value"]
            if "기본 경로 모델 연결 여부(1=확인,0=미확인)" in label:
                label=label.replace("기본 경로 모델 연결 여부(1=확인,0=미확인)","현재 도로망 모델의 연결 경로")
                lines.append("• "+label+": "+("찾음" if value==1 else "추가 확인 필요"))
            elif "기본 경로 도보 대비 모델 단축(음수=느림)" in label:
                label=label.replace("기본 경로 도보 대비 모델 단축(음수=느림)","도보와 비교한 자전거 연계 시간")
                lines.append("• "+label+": "+number(abs(value))+"분 "+("느림" if value<0 else "빠름" if value>0 else "차이 없음"))
            else:
                lines.append("• "+label+": "+number(value)+fact.get("unit",""))
        paragraphs.append("함께 확인한 내용\n"+"\n".join(lines))
    if not described and not facts:
        paragraphs.append("이번 조회에서는 요약할 수 있는 확인된 수치를 찾지 못했습니다.")
    if described:
        paragraphs.append("이용 건수는 사람 수가 아니라 자전거를 빌린 기록 수입니다. 같은 사람이 여러 번 빌리면 여러 건으로 계산됩니다.")
    paragraphs.append("해석할 때 주의할 점\n이용 건수가 많다는 이유만으로 자전거 운영이 더 좋다고 판단할 수는 없습니다. 자전거가 실제로 부족했는지, 대여소를 늘리면 얼마나 좋아지는지는 재고 기록과 설치 전후 자료를 더 확인해야 합니다.")
    return "\n\n".join(paragraphs)
