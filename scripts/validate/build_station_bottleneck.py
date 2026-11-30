"""Frozen diagnostic batch: baseline parity, uniform100, 30 random repeats. Never optimize December."""
import json,time
from pathlib import Path
from datetime import datetime,timezone
from backend.research import station_bottleneck as b,station_protocol as p,method_validation as m,recovery_evaluation as e
from scripts.validate.build_station_protocol import save
OLD=m.ROOT/"docs/station-protocol-20261124-v1"
OUT=m.ROOT/"docs/station-bottleneck-20261125-v1"
def run():
    scopes=json.loads((m.ROOT/"data/reference/individual_scopes.json").read_text())["cities"]
    paths=[Path(__file__),Path(b.__file__),OLD/"summary.json",OLD/"protocol.json",OLD/"inputs.json"]
    paths += [OLD/(c+"-"+s+".json") for c in m.CITIES for s in ("common","individual")]
    protocol={"created_at":datetime.now(timezone.utc).isoformat(),"seed":b.SEED,"sample_n":100,"random_replicates":30,
      "baseline":{"pool":"original500m","minimum_existing_distance_m":300,"score":"legacy_equal; original feature order and ID ties","top_k":[10,20,30],"matching_radius_m":300},
      "sampling":"Uniform without replacement from all coordinate-valid positive-rental boundary stations; sorted ID population, no popularity weighting, no reroll, overlap with older samples allowed.",
      "old_sample":"Nov24 sample is rental-tercile x spatial-quadrant stratified, not popularity-ranked. Earlier top10 high-usage samples are separate.",
      "nearest_rank":"Closest allowed candidate by geographic distance; score rank divided by complete eligible pool. Best within300m score rank separately recorded.",
      "distance":"All unordered active-location pairs strict<300m; nearest-active p25/p50 excluding self. Coordinate reference dates may differ from trip period.",
      "variant":{"id":"legacy_equal_observed_p25","rule":"Replace fixed300m gate by city active-nearest p25 from this descriptive audit. All other rules fixed.",
         "december_performance_evaluated":False,"operational_adoption":False},
      "holdout":{"status":"awaiting_new_unseen_period","primary_setting":"legacy_equal_observed_p25","baseline":"legacy_equal_300m",
         "latest_seen_end":{c:scopes[c]["end"] for c in m.CITIES},"study_evaluation_budget":1,
         "receipt":"holdout-reservation.json","december_discarded_for_confirmatory_evaluation":True,
         "cross_city_note":"Both Daejeon and Seoul historical results have been examined; existing-period transfer is exploratory, not independent hold-out."},
      "inputs":{str(path.relative_to(m.ROOT)):m.sha(path) for path in paths},
      "reporting":"No selection by outcome, no new spacing-variant performance on December; random mean/min/max over all30, not best result."}
    save(OUT/"protocol.json",protocol)
    result={"built_at":datetime.now(timezone.utc).isoformat(),"cities":{},"metrics":{},"holdout":protocol["holdout"],
      "sampling_note":"기존100곳은 이용량×공간 층화. 과거 인기순10곳과 구분. 새100곳은 전체 유효 이용 대여소에서 단순 무작위 추출.",
      "denominator_note":"후보 비생성도 전체 복구율 분모에 포함. 조건부 비율·오차는 생성된 사례만.",
      "performance_scope":"2025년12월은 탐색·병목 진단 전용입니다. 새 거리제약 변형의12월 성능은 계산하지 않았습니다.",
      "operational_update":False}
    for c in m.CITIES:
        for scope in ("common","individual"):
            raw=json.loads((OLD/(c+"-"+scope+".json")).read_text())
            result["metrics"][c+"-"+scope]=b.metrics(raw["rows"])
    thresholds={}
    for ci,city in enumerate(m.CITIES):
        started=time.perf_counter();print(city,"load common observations",flush=True)
        boundary,stations,facilities,districts,anchors,od,info=e.load(city,m.START,m.END)
        static=p.prepare(boundary,stations,facilities,districts,anchors,city);graph=p.od_index(static,od)
        population=b.active(stations,boundary);distances=b.distance_audit(population)
        thresholds[city]=distances["nearest"]["p25"]
        save(OUT/(city+"-variant-registration.json"),{"variant":protocol["variant"],"minimum_existing_distance_m":thresholds[city],
             "distance_audit":distances,"performance_evaluated":False})
        uniform=b.uniform_sample(stations,boundary,b.SEED+ci)
        save(OUT/(city+"-uniform-sample.json"),{"seed":b.SEED+ci,"eligible_n":len(population),"targets":[{"station_id":r["station_id"],"rental_count":r["rental_count"]} for r in uniform]})
        old=json.loads((OLD/(city+"-common.json")).read_text());lookup={r["station_id"]:r for r in stations}
        original=[];random=[]
        for cohort,targets,out in (("stratified",[lookup[r["station_id"]] for r in old["rows"]],original),("uniform",uniform,random)):
            for j,target in enumerate(targets):
                row=b.evaluate(static,graph,target,city,b.SEED+ci*100000+(0 if cohort=="stratified" else 10000)+j)
                out.append(row)
                if cohort=="stratified":
                    prior=old["rows"][j]
                    assert row["station_id"]==prior["station_id"]
                    for method in ("legacy_equal","legacy_demand"):
                        for field in ("candidate_count","candidate_generated","best_rank","hit10","hit20"):
                            assert row["methods"][method][field]==prior["methods"][method][field],(city,j,method,field)
                assert row["audit"]["hidden_rental_feature"]==row["audit"]["hidden_return_feature"]==0
            print(city,cohort,len(out),"done",round(time.perf_counter()-started,1),flush=True)
        save(OUT/(city+"-raw.json"),{"city":city,"period_start":m.START,"period_end":m.END,"stratified":original,"uniform":random})
        value={"city":city,"period_start":m.START,"period_end":m.END,"population_n":len(population),
          "distances":distances,"registered_spacing_m":thresholds[city],"variant_performance_evaluated":False,
          "uniform_metrics":b.metrics(random),"stratified_metrics":b.metrics(original),
          "rank_diagnosis":b.rank_summary(original),"uniform_rank_diagnosis":b.rank_summary(random),
          "comparison":b.comparisons(random),"stratified_comparison":b.comparisons(original)}
        result["cities"][city]=value
    assert result["cities"]["seoul"]["rank_diagnosis"]["n"]==17
    assert result["cities"]["daejeon"]["rank_diagnosis"]["n"]==9
    assert result["metrics"]["sejong-common"]["conditional_n"]==6
    save(OUT/"registered-thresholds.json",thresholds);save(OUT/"summary.json",result)
    inputs=json.loads((OLD/"inputs.json").read_text())
    for rel,record in inputs.items():
        st=(m.ROOT/rel).stat();assert (st.st_size,st.st_mtime_ns)==(record["size"],record["mtime_ns"]),rel
    artifacts={p.name:m.sha(p) for p in OUT.glob("*.json")}
    save(OUT/"audit.json",{"passed":True,"baseline_parity_cases":300,"uniform_cases":300,"random_replicates":30,
      "protocol_sha256":m.sha(OUT/"protocol.json"),"artifacts":artifacts,"original_inputs_unchanged":True,"operational_update":False})
    return result
if __name__=="__main__":run()
