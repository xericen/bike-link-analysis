const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
const f=(v:any,d=1)=>v==null?'해당 없음':Number(v).toFixed(d)
const pct=(v:any)=>v==null?'해당 없음':f(v*100)+'%'
export function StationBottleneck({data:d}:{data:any}){
 if(!d?.available)return null
 return <section className="station-bottleneck">
 <h3>후보 생성과 점수 순위, 어디에서 막혔을까요?</h3>
 <p>아래 추가 진단은 2025년 12월 기준입니다. 개별 도시의 전체기간 결과와 합산하지 않습니다.</p>
 <p>{d.sampling_note} 후보 비생성도 전체 복구율 분모에 포함합니다.</p>
 <div className="table-wrap"><table className="bottleneck-ranks"><thead><tr><th>도시</th><th>후보 있으나 미복구</th><th>최근접 후보 순위 p25 / p50 / p75</th><th>상위15% / 15~50% / 50% 밖</th><th>복구 TOP10 / 20 / 30</th></tr></thead><tbody>{d.cities.map((c:any)=>{const a=c.rank_diagnosis;return <tr key={c.city}><td>{names[c.city]}</td><td>{a.n}곳</td><td>{f(a.nearest_rank_percent.p25)} / {f(a.nearest_rank_percent.median)} / {f(a.nearest_rank_percent.p75)}%</td><td>{a.within15} / {a.between15and50} / {a.over50}곳</td><td>{a.hits10} / {a.hits20} / {a.hits30}곳</td></tr>})}</tbody></table></div>
 <p>순위는 각 사례의 전체 허용 후보 풀 기준입니다. 가장 가까운 후보의 순위와 300m 안에서 가장 높은 순위는 다를 수 있습니다. TOP20·30은 추천 수를 늘린 진단이며 TOP10보다 우수한 동일 예산 방법이라는 뜻이 아닙니다.</p>
 <details><summary>사례별 순위와 점수 항목</summary>{d.cities.map((c:any)=><div key={c.city}><h4>{names[c.city]}</h4><div className="table-wrap"><table><thead><tr><th>가린 대여소</th><th>후보 수</th><th>최근접 후보 순위</th><th>최근접 후보 거리</th><th>300m 안 최상위</th><th>인구 / 시설 / 수요 / 공백 점수 백분위</th></tr></thead><tbody>{c.rank_diagnosis.cases.map((r:any)=><tr key={r.station_id}><td>{r.station_name}<small>{r.station_id}</small></td><td>{r.pool_size}</td><td>{r.nearest_candidate_rank}위 · {f(r.nearest_candidate_rank_percent)}%</td><td>{f(r.nearest_candidate_distance_m)}m</td><td>{r.best_matching_rank}위</td><td>{['population','facility','demand','gap'].map(k=>f(r.feature_percentiles[k]==null?null:r.feature_percentiles[k]*100)).join(' / ')}</td></tr>)}</tbody></table></div></div>)}</details>
 <h3>인기순 없이 무작위 100곳을 다시 가렸습니다</h3>
 <div className="table-wrap"><table className="bottleneck-uniform"><thead><tr><th>도시</th><th>후보 생성 가능률</th><th>전체 복구 TOP10</th><th>조건부 복구율</th><th>후보 있던 사례 오차 p50 / p90</th></tr></thead><tbody>{d.cities.map((c:any)=>{const a=c.uniform_metrics;return <tr key={c.city}><td>{names[c.city]}</td><td>{a.generated}/{a.n} · {pct(a.generation_rate)}</td><td>{a.hits10}/{a.n}</td><td>{a.hits10}/{a.generated} · {pct(a.conditional_recovery_rate)} (n={a.conditional_n})</td><td>{f(a.conditional_error_m.median)} / {f(a.conditional_error_m.p90)}m</td></tr>})}</tbody></table></div>
 <p>오차는 가린 위치에서 추천 TOP10 중 가장 가까운 지점까지의 거리이며, 후보가 있던 사례만 계산합니다. 기존 층화표본의 세종 n=6과 새 무작위표본의 분모를 구분합니다.</p>
 <h3>같은 후보 풀·같은 TOP10의 세 방법 비교</h3>
 <p>새 무작위 표본 100곳 기준입니다. 무작위는 30회 전체의 평균과 최솟값~최댓값을 표시합니다.</p>
 <div className="table-wrap"><table className="bottleneck-comparison"><thead><tr><th>도시</th><th>방법</th><th>복구 수 / 100</th><th>30회 범위</th></tr></thead><tbody>{d.cities.flatMap((c:any)=>c.comparison.map((r:any)=><tr key={c.city+r.method}><td>{names[c.city]}</td><td>{r.method}</td><td>{f(r.hits,2)} / {r.n}</td><td>{r.replicates?r.min+'~'+r.max+'곳':'단일 고정 순위'}</td></tr>))}</tbody></table></div>
 <h3>300m 제약을 실제 거리 분포와 비교했습니다</h3>
 <div className="table-wrap"><table className="bottleneck-distance"><thead><tr><th>도시</th><th>300m 미만 대여소 쌍 / 전체 쌍</th><th>최근접 거리 p25 / p50</th><th>등록한 간격 변형</th></tr></thead><tbody>{d.cities.map((c:any)=><tr key={c.city}><td>{names[c.city]}</td><td>{c.distances.pairs_under_300m.toLocaleString()} / {c.distances.unordered_pairs.toLocaleString()} · {f(c.distances.pair_ratio_under_300m*100,3)}%</td><td>{f(c.distances.nearest.p25)} / {f(c.distances.nearest.median)}m</td><td>{f(c.registered_spacing_m)}m · p25 기준</td></tr>)}</tbody></table></div>
 <p>쌍 비율의 분모는 모든 비순서 대여소 쌍입니다. 최근접 거리의 분모는 대여소 수로 서로 다릅니다. 현재 참조 위치이며 과거 설치 규칙은 아닙니다.</p>
 <p><strong>12월은 확증 평가에서 제외합니다.</strong> p25 간격 변형은 등록만 했으며 12월 성능을 계산하거나 운영에 적용하지 않았습니다. 기존에 본 기간 이후의 새 자료에서 설정을 고정한 채 연구 전체 1회만 평가합니다. 현재 두 도시의 자료를 이미 살펴봤으므로 대전→서울의 기존 기간 전이도 독립 hold-out으로 부르지 않습니다.</p>
 </section>
}
