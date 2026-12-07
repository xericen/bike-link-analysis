import {CandidateOverlap} from './CandidateOverlap'
import {useEffect,useState} from 'react'
import {MapContainer,TileLayer,Polyline,CircleMarker,Tooltip} from 'react-leaflet'
const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
const n=(v:any,d=0)=>v==null?'미확인':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d})
export function ConnectionReview({city,compact=false,showOverlap=false}:{city:string;compact?:boolean;showOverlap?:boolean}){
 const [data,setData]=useState<any>(),[error,setError]=useState('')
 useEffect(()=>{const c=new AbortController();setData(undefined);setError('')
 fetch(import.meta.env.BASE_URL.replace(/\/$/,'')+'/api/connection-review?'+new URLSearchParams({city}),{signal:c.signal,cache:'no-store'}).then(async r=>{if(!r.ok)throw Error('연결 구간 조회 실패');return r.json()}).then(v=>{if(!c.signal.aborted)setData(v)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});return()=>c.abort()},[city])
 if(error)return <p role="alert">{error}</p>
 if(!data)return <p role="status">실제 연결 구간 자료를 불러오는 중…</p>
 if(!data.available)return <p>{data.message}</p>
 return <>{showOverlap&&<CandidateOverlap key={city} data={data.candidate_overlap}/>}<section className="panel connection-review"><h3>실제로 동네와 역을 잇는 이동</h3>
 <p>별도 공통월 검증: 2025년12월 · 주말·12월25일 제외22일 · 오전7~10시 / 오후17~20시 출발 기준</p>
 <p>거점500m 밖 동네와300m 안 대여소를 오간 기록입니다. 개인의 왕복·실제 환승을 확인한 것은 아닙니다. 현재 선택기간의 합계를 대체하지 않습니다.</p>
 {data.cities.map((c:any)=>{const r=c.links?.[0];if(!r)return <article key={c.city}><h4>{names[c.city]}</h4><p>조건에 맞는 동네↔거점 연결 구간이 없습니다.</p></article>;return <article key={c.city}><h4>{names[c.city]} · {r.station_name} ↔ {r.anchor_name}</h4>
 <p>오전 동네→거점 <strong>{n(r.morning)}건</strong> · 오후 거점→동네 <strong>{n(r.evening)}건</strong> · 두 방향 모두 관측 {r.both_days}/{r.eligible_days}일</p>
 <p>동네의 전체 오전 출발 {n(r.morning_origin_total)}건 중 해당 거점 방향 {n(r.morning_share*100,2)}%. 서울·대전은 지하철, 세종은 BRT 기준입니다.</p>
 {!compact&&<MapContainer key={c.city+data.version} center={[r.latitude,r.longitude]} zoom={13} style={{height:280}}><TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap contributors"/><CircleMarker center={[r.latitude,r.longitude]} radius={7}><Tooltip>{r.station_name}</Tooltip></CircleMarker>{r.edges.map((e:any)=><Polyline key={e.station_id} positions={[[r.latitude,r.longitude],[e.latitude,e.longitude]]} pathOptions={{color:'#2386ab',weight:3}}><Tooltip>{e.station_name} · 오전{e.morning} / 오후{e.evening}건 · OD직선</Tooltip></Polyline>)}</MapContainer>}
 </article>})}
 {!compact&&<><h4>도시 배치를 고려한 참고 비교</h4><div className="table-wrap"><table className="connection-baseline"><thead><tr><th>도시</th><th>관측 공백→역</th><th>도착지 교환 기준</th><th>차이</th><th>교환율</th></tr></thead><tbody>{data.cities.map((c:any)=><tr key={c.city}><td>{names[c.city]}</td><td>{n(c.baseline.observed_share*100,2)}%</td><td>{n(c.baseline.random_mean_share*100,2)}%</td><td>{n(c.baseline.difference_percentage_points,3)}%p</td><td>{n(c.baseline.mean_changed_fraction*100,1)}%</td></tr>)}</tbody></table></div>
 <p>같은 도시·시각·거리구간과 도착지 수요를 유지한 탐색 비교입니다. 낮은 교환율과 미수렴 가능성이 있어 인과효과·도시 우위·통계적 유의성을 주장하지 않습니다.</p>
 <h4>기존 상위3후보의 연결 수요 비교</h4><div className="table-wrap"><table className="connection-candidates"><thead><tr><th>도시·후보</th><th>기존순위</th><th>주변수요순</th><th>연결수요순</th><th>연결수요</th></tr></thead><tbody>{data.cities.flatMap((c:any)=>c.candidates.map((r:any)=><tr key={c.city+r.site_id}><td>{names[c.city]} · {r.site_id}</td><td>{r.rank}</td><td>{r.demand_rank}</td><td>{r.connection_rank}</td><td>{n(r.connection_demand)}건</td></tr>))}</tbody></table></div>
 <p>각 도시 기존3후보 내부 비교이며 전체후보·새기간 검증이 아닙니다. 후보 주변1km가 겹치면 수요가 중복됩니다. 운영순위는 바꾸지 않았습니다.</p>
 {data.masking?.available&&<><h4>같은 후보 풀에서 점수 방법 비교</h4><div className="table-wrap"><table className="connection-masking"><thead><tr><th>도시</th><th>방법</th><th>생성 가능</th><th>TOP10 복구</th><th>TOP20 복구</th><th>추천10곳의 연결동네 수 평균</th></tr></thead><tbody>{data.masking.cities.flatMap((c:any)=>Object.entries(c.metrics).map(([key,v]:[string,any])=><tr key={c.city+key}><td>{names[c.city]}</td><td>{({equal:'종합점수',demand:'주변수요순',connection:'연결수요순'} as Record<string,string>)[key]||key}</td><td>{v.generated}/{v.n}</td><td>{v.hits10}/{v.n}</td><td>{v.hits20}/{v.n}</td><td>{n(v.mean_unique_linked_homes_top10,2)}</td></tr>))}</tbody></table></div><p>도시별100곳을 하나씩 가리고 양끝 관련 OD를 제거했습니다. 후보풀·TOP10·300m 기준은 동일합니다. 이미 살펴본12월 탐색이므로 독립검증·설치효과 입증은 아닙니다.</p></>}
 <h4>연계가 유리한 후보와 불리한 후보</h4><p>{data.route_period_label} 모델경로 · 12월 이동 분석과 구분합니다.</p>
 <div className="table-wrap"><table className="connection-routes"><thead><tr><th>도시·후보</th><th>거점</th><th>직접 걷기→연계</th><th>대여반납 한계시간</th><th>5분 가정</th><th>같은 양끝 우회계수</th></tr></thead><tbody>{data.routes.map((r:any)=><tr key={r.city+r.site_id}><td>{names[r.city]} {r.rank}위 · {r.requires_detour_audit?'보행우회 재확인':''}</td><td>{r.anchor_name}</td><td>{n(r.before_minutes,1)}→{n(r.after_minutes,1)}분</td><td>{r.break_even_pickup_return_seconds==null?'미확인':r.break_even_pickup_return_seconds<=0?'0초여도 불리':n(r.break_even_pickup_return_seconds/60,2)+'분'}</td><td>{r.assumptions.find((a:any)=>a.pickup_return_seconds===300).verdict}</td><td>{n(r.bike_detour_ratio,2)}</td></tr>)}</tbody></table></div>
 {data.route_expansion?.available&&<><h4>현재 도로망으로 추가 확인한 거리</h4><p>12월 선정 후보 중 도시별 신규1·기존1곳만 추가 조회했습니다. 후보→최근접 거점의 동일 양끝 비교이며 반납소 경유 전체여정과 다릅니다.</p><div className="table-wrap"><table className="connection-expansion"><thead><tr><th>도시·대상</th><th>거점</th><th>직선거리</th><th>도보 모델거리</th><th>자전거 모델거리</th><th>자전거 우회계수</th></tr></thead><tbody>{data.route_expansion.rows.map((r:any)=><tr key={r.city+r.kind}><td>{names[r.city]} · {r.kind==='new'?'신규':'기존'} · {r.site_id}</td><td>{r.anchor_name}</td><td>{n(r.straight_m)}m</td><td>{r.routes.foot?.distance_m==null?'미확인':n(r.routes.foot.distance_m)+'m'}</td><td>{r.routes.bike?.distance_m==null?'미확인':n(r.routes.bike.distance_m)+'m'}</td><td>{n(r.routes.bike?.detour_ratio,2)}</td></tr>)}</tbody></table></div><p>2026-12-03 현재 OSM 모델·스냅50m 초과 제외. 실제 GPS·과거 도로망·공식 자전거도로 비율이 아닙니다.</p></>}
 <p>한계시간보다 대여·반납이 오래 걸리면 모델상 이점이 사라집니다. 실제 시간절감이 아니며, 공식 자전거도로 비율·현장측정은 미확보입니다.</p></>}
 <p>자료: 2025년 12월 공공자전거 이용 기록 · 팀 검증 자료</p></section></>
}
