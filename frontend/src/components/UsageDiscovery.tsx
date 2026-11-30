const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
const num=(v:number|null|undefined,d=0)=>v==null?'N/A':v.toLocaleString('ko-KR',{maximumFractionDigits:d})
export function UsageDiscovery({data}:{data:any}){
 if(!data)return null
 if(!data.available)return <p role="status">{data.message}</p>
 return <section className="panel usage-discovery-panel">
 {data.cities.map((c:any)=><article className="research-city" key={c.city}>
 <h3>{names[c.city]} · 관측 {num(c.observed_days)}일</h3>
 {c.highlight&&<p className="pattern-highlight">대표 관측 · {c.highlight.text}</p>}
 <h4>대여·반납이 반복해서 몰리는 곳</h4>
 <p>시간대별로 전체 관측일의 75% 이상 같은 방향이었던 곳입니다. 실제 자전거 부족을 뜻하지 않습니다.</p>
 <div className="table-wrap"><table className="discovery-imbalance"><thead><tr><th>시간·방향</th><th>해당 대여소</th><th>변동량이 가장 큰 곳</th><th>대여−반납</th><th>같은 방향인 날</th><th>여러 달 반복</th></tr></thead><tbody>
 {c.imbalance.groups.map((g:any)=><tr key={g.window+g.direction}><td>{g.window==='morning'?'오전 7~10시':'오후 17~20시'} · {g.direction}</td><td>{g.candidate_count}곳</td><td>{g.top[0]?g.top[0].station_name+' · '+g.top[0].station_id:'조건 충족 없음'}</td><td>{g.top[0]?g.top[0].direction+' '+num(g.top[0].absolute_net)+'건':'N/A'}</td><td>{g.top[0]?g.top[0].same_direction_days+'/'+g.top[0].observed_days+'일':'N/A'}</td><td>{g.top[0]?(g.top[0].observed_months>1?g.top[0].same_direction_months+'/'+g.top[0].observed_months+'개월':'한 달만 관측'):'N/A'}</td></tr>)}
 </tbody></table></div>
 <h4>거리별 대여소 이용</h4>
 <div className="table-wrap"><table className="discovery-pairs"><thead><tr><th>두 대여소 사이 거리</th><th>대여소 쌍 수</th><th>쌍당 하루 대여 중앙값</th></tr></thead><tbody>{c.neighbors.pair_bands?.map((b:any)=><tr key={b.min_m}><td>{b.min_m}m 이상 ~ {b.max_m}m 미만</td><td>{num(b.pair_count)}쌍</td><td>{num(b.combined_daily_rentals.median,2)}건/관측일</td></tr>)}</tbody></table></div>
 <div className="advanced-improvement"><h4>시간대별 상위 대여소 · 실제 수치</h4>
 {c.imbalance.groups.map((g:any)=><div key={g.window+g.direction}><h4>{g.window==='morning'?'오전':'오후'} · {g.direction}</h4><div className="table-wrap"><table><thead><tr><th>대여소</th><th>대여</th><th>반납</th><th>하루 평균 순유출</th><th>같은 방향</th><th>여러 달 반복</th></tr></thead><tbody>{g.top.map((s:any)=><tr key={s.station_id}><td><a href={import.meta.env.BASE_URL+'stations?station='+encodeURIComponent(s.station_id)+'&region='+c.city}>{s.station_name} · {s.station_id}</a></td><td>{num(s.rental_count)}</td><td>{num(s.return_count)}</td><td>{num(s.net_per_observed_day,2)}건</td><td>{s.same_direction_days}/{s.observed_days}일</td><td>{s.observed_months>1?s.same_direction_months+'/'+s.observed_months+'개월':'N/A'}</td></tr>)}</tbody></table></div></div>)}
 <p>{data.rule_note}</p><p>{data.zero_day_note}</p>
 </div></article>)}
 <p>{data.pair_note}</p><p>{data.limitation}</p>
 <p className="advanced-improvement">후보 생성 변형의 현재 비교는 ‘후보 생성 비교’에 표시합니다. 이미 살펴본 자료의 탐색이며 미사용 기간 독립 평가는 아직 하지 않았습니다.</p>
 </section>
}
