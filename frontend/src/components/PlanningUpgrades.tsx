import {useEffect,useState} from 'react'
import {MapContainer,TileLayer,CircleMarker,Tooltip} from 'react-leaflet'
import type {DateFilter} from '../types'
const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
const labels:Record<string,string>={legacy300:'현재 300m 기준',observed_p25:'관측 간격(p25)',anchor125:'거점 주변 125m 격자'}
const gain=(v:number|null)=>v==null?'미확인':Math.abs(v).toFixed(1)+'분 '+(v>0?'단축':v<0?'느림':'동일')
function MonthRanks({city}:{city:any}){
 const [index,setIndex]=useState(0);const row=city.monthly[index]||city.monthly[0]
 if(!row)return null
 const values=row.points,maximum=Math.max(10,...values.map((p:any)=>p.rank||0))
 const point=(p:any,i:number)=>({x:20+i*600/Math.max(1,values.length-1),y:15+(p.rank-1)*110/maximum})
 return <section className="monthly-rank-view"><h4>후보의 월별 순위</h4>
 <select aria-label={names[city.city]+' 월별 후보 선택'} value={index} onChange={e=>setIndex(Number(e.target.value))}>{city.monthly.map((r:any,i:number)=><option key={r.site_id} value={i}>{r.site_id}</option>)}</select>
 <p>순위 확인 {row.known_months}/{row.displayed_months}개월 · 상위10위 {row.top10_months}/{row.known_months}개월. 빈 달은 0위가 아닙니다.</p>
 <svg viewBox="0 0 640 145" role="img" aria-label="월별 후보 순위 추이" style={{width:'100%',maxHeight:170}}>
 {values.map((p:any,i:number)=>{if(p.rank==null)return null;const a=point(p,i);const previous=i?values[i-1]:null;const b=previous?.rank!=null?point(previous,i-1):null;return <g key={p.month}>{b&&<line x1={b.x} y1={b.y} x2={a.x} y2={a.y} stroke="#3975ba" strokeWidth="2"/>}<circle cx={a.x} cy={a.y} r="3" fill="#3975ba"><title>{p.month}: {p.rank}위</title></circle></g>})}
 </svg>
 <p>{values[0]?.month} ~ {values.at(-1)?.month} · 위쪽일수록 높은 순위 · 한 달만 표시되면 변화 비교 불가</p>
 <details><summary>월별 수치 확인</summary><div className="table-wrap"><table><thead><tr><th>월</th><th>순위</th></tr></thead><tbody>{values.map((p:any)=><tr key={p.month}><td>{p.month}</td><td>{p.rank==null?'미평가·자료 없음':p.rank+'위'}</td></tr>)}</tbody></table></div></details>
 </section>
}
export function PlanningUpgrades({city,filter,mode}:{city:string;filter:DateFilter;mode:string}){
 const [data,setData]=useState<any>(),[error,setError]=useState(''),[window,setWindow]=useState('morning')
 useEffect(()=>{const c=new AbortController();setData(undefined);setError('')
 fetch(import.meta.env.BASE_URL.replace(/\/$/,'')+'/api/planning-upgrades?'+new URLSearchParams({city,scope:city==='all'?'common':'individual'}),{signal:c.signal,cache:'no-store'}).then(r=>r.json()).then(v=>{if(!c.signal.aborted)setData(v)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});return()=>c.abort()},[city,filter.start,filter.end])
 if(error)return <p role="alert">{error}</p>
 if(!data)return <p role="status">새 분석 버전을 확인 중입니다…</p>
 if(!data.available)return <p className="upgrade-state" role="status">{data.message}</p>
 return <section className="panel planning-upgrades"><p className="upgrade-state">입력·분석 버전 일치 · {data.version.slice(0,12)} · {data.period_start} ~ {data.period_end}</p>
 {mode==='relocation'&&<><h3>오전·오후에 자전거 흐름이 몰리는 곳</h3><select aria-label="불균형 지도 시간대" value={window} onChange={e=>setWindow(e.target.value)}><option value="morning">오전 7~10시</option><option value="evening">오후 17~20시</option></select>
 <p>주황: 대여 우세 · 청록: 반납 우세 · 실제 재고 부족을 뜻하지 않습니다.</p>
 <MapContainer key={city+window+data.version} center={city==='seoul'?[37.56,126.98]:city==='sejong'?[36.5,127.27]:[36.35,127.38]} zoom={11} style={{height:340}}><TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap contributors"/>
 {data.cities.flatMap((c:any)=>c.window_map[window].stations.map((s:any)=><CircleMarker key={c.city+s.station_id} center={[s.latitude,s.longitude]} radius={6} pathOptions={{color:s.net_outflow>0?'#d97949':'#168a93',fillOpacity:.8}}><Tooltip>{names[c.city]} · {s.station_name} · {s.direction} {Math.abs(s.net_outflow).toLocaleString()}건 · {s.same_direction_days}/{s.observed_days}일 같은 방향</Tooltip></CircleMarker>))}</MapContainer>
 {data.cities.map((c:any)=><p key={c.city}>{names[c.city]}: 조건 충족 {c.window_map[window].total}곳 중 순유출 절댓값 상위 {c.window_map[window].displayed}곳 표시</p>)}</>}
 {mode==='new'&&data.cities.map((c:any)=><article key={c.city} className="upgrade-city"><h3>{names[c.city]} · 후보 생성 비교</h3><p>{c.experiment_note} 동일100곳·TOP10·300m 일치 기준입니다.</p>
 <div className="table-wrap"><table className="variant-comparison"><thead><tr><th>방법</th><th>후보 생성 가능</th><th>TOP10 복구</th><th>TOP20 복구</th><th>동일 풀 무작위 TOP10 기대</th><th>동일 풀 수요순 TOP10</th></tr></thead><tbody>{Object.entries(c.experiments).map(([k,v]:[string,any])=><tr key={k}><td>{labels[k]}{k==='observed_p25'?' '+c.threshold_p25_m.toFixed(1)+'m':''}</td><td>{v.generated}/{v.n}</td><td>{v.hits10}/{v.n}</td><td>{v.hits20}/{v.n}</td><td>{v.random_expected10.toFixed(2)}곳</td><td>{v.demand_hits10}/{v.n}</td></tr>)}</tbody></table></div>
 <h4>경로·반복성을 고려한 별도 검토 순서</h4><p>{c.review_scope} 5분 가정에서도 양수→월별 반복성→기본 모델 시간 차이 순으로 검토합니다.</p>
 <div className="table-wrap"><table className="route-review"><thead><tr><th>후보</th><th>원래 점수순</th><th>별도 검토순</th><th>기본 모델 시간 차이</th><th>5분 가정</th><th>월TOP10 비율</th></tr></thead><tbody>{c.review_order.map((r:any)=><tr key={r.site_id}><td>{r.site_id}</td><td>{r.original_rank}위</td><td>{r.review_rank==null?'보류':r.review_rank+'위'}</td><td>{gain(r.model_gain_minutes)}</td><td>{gain(r.gain_5min)}</td><td>{(r.top10_fraction*100).toFixed(1)}% · {r.known_months}개월</td></tr>)}</tbody></table></div>
 <p>현재 OSM 기본 경로 모델입니다. 미확인은 불가능·효과0이 아니며 큰 시간 차이도 현장 검증이 필요합니다.</p><MonthRanks city={c}/></article>)}
 <p className="muted">{data.version_note}</p></section>
}
