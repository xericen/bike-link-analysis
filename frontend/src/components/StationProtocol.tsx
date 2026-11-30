import {UsageDiscovery} from './UsageDiscovery'
import {StationBottleneck} from './StationBottleneck'
import {useEffect,useState} from 'react'
const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
const methods:Record<string,string>={legacy_equal:'기존 점수',legacy_demand:'주변 수요만',legacy_adjacent:'기존 대여소 근접',dense_kde:'125m 고정 수요',dense_kde_diag50:'50m 간격 진단'}
const corr:Record<string,string>={combined_percentile:'허용조건 전 격자점수',nearby_rental1000:'주변 대여량',kde300:'수요 평활화',facilities500:'시설 수'}
const fixed=(v:any,d=2)=>v==null?'N/A':Number(v).toFixed(d)
export function StationProtocol({data}:{data:any}){
 if(!data?.available)return null
 return <section className="panel station-protocol-panel">
 <h2>100곳을 하나씩 가려 확인했습니다</h2>
 <p>{data.period_start} ~ {data.period_end} · {data.scope==='common'?'전체 공통 기간':'선택 도시 전체 기간'}</p>
 <p>이전 가림 대상은 제외하고 이용량·위치에 따라 표본을 정했습니다. 후보가 없던 곳도 분모에 포함합니다.</p>
 <div className="table-wrap"><table className="protocol-summary"><thead><tr><th>도시</th><th>표본</th><th>기존 후보 생성 가능</th><th>기존 복구 TOP10</th><th>후보 생성 가능률</th><th>조건부 복구율</th><th>후보 있던 사례 오차 중앙값</th></tr></thead><tbody>{data.cities.map((c:any)=>{const a=c.evaluation.methods;return <tr key={c.city}><td>{names[c.city]}</td><td>{c.evaluation.n}곳</td><td>{a.legacy_equal.generated}곳</td><td>{a.legacy_equal.hits10}/{c.evaluation.n}곳</td><td>{fixed(c.diagnostics?.generation_rate*100,1)}%</td><td>{fixed(c.diagnostics?.conditional_recovery_rate*100,1)}% (n={c.diagnostics?.conditional_n})</td><td>{fixed(c.diagnostics?.conditional_error_m?.median,1)}m</td></tr>})}</tbody></table></div>
 <p>후보가 있던 사례의 오차는 가린 위치에서 추천 TOP10 중 가장 가까운 지점까지의 거리입니다. 실제 설치 효과를 뜻하지 않습니다.</p>
 <p>조건부 복구율은 후보가 있던 사례 중 TOP10으로 복구한 비율입니다. 세종 공통12월은 n=6이며, 개별 전체기간은 실제 분모를 따로 표시합니다.</p>
 <StationBottleneck data={data.bottleneck}/>
 <div className="advanced-improvement">
 <p>{data.sampling_note}</p>
 {data.cities.map((c:any)=><article key={c.city}><h3>{names[c.city]} · 표본 {c.evaluation.n}곳 / 공간블록 {c.evaluation.block_count}개</h3>
 <div className="table-wrap"><table><thead><tr><th>고정 방법</th><th>생성 가능</th><th>TOP10</th><th>TOP20</th><th>무작위 TOP10 기대</th><th>TOP10 비율 변동범위</th></tr></thead><tbody>{Object.entries(c.evaluation.methods).map(([key,value]:[string,any])=><tr key={key}><td>{methods[key]}</td><td>{value.generated}/{value.n}</td><td>{value.hits10}/{value.n}</td><td>{value.hits20}/{value.n}</td><td>{fixed(value.random_expected_hits10)}</td><td>{value.hits10===0||value.hits10===value.n?'표본 내 변동 없음 · 확정 아님':value.hit10_interval?value.hit10_interval.map((x:number)=>(x*100).toFixed(1)+'%').join(' ~ '):'N/A'}</td></tr>)}</tbody></table></div>
 <h4>거리 분포 · 현재 위치 자료</h4>
 <p>좌표 확인 마스터 {c.distances.located_master.nearest_other_station_m.n}곳, 경계 안 실제 이용 대여소 {c.distances.active_in_boundary.nearest_other_station_m.n}곳.</p>
 <p>이용 대여소의 최근접 다른 대여소 거리: 중앙값 {fixed(c.distances.active_in_boundary.nearest_other_station_m.median,1)}m · 상위90% 지점 {fixed(c.distances.active_in_boundary.nearest_other_station_m.p90,1)}m. 300m 이내 {c.distances.active_in_boundary.other_within_m['300']}곳.</p>
 <p>최근접 지하철역/BRT 앵커 거리: 중앙값 {fixed(c.distances.active_in_boundary.nearest_anchor_m.median,1)}m. {data.distance_note}</p>
 <h4>이용량과의 관계 · 자기 이용량 제외</h4><p>{c.conditional_score_note}</p>
 <div className="table-wrap"><table><thead><tr><th>위치 특징</th><th>유효 표본</th><th>Spearman 상관</th><th>공간블록 변동범위</th></tr></thead><tbody>{Object.entries(c.evaluation.correlations).map(([key,value]:[string,any])=><tr key={key}><td>{corr[key]}</td><td>{value.n}</td><td>{fixed(value.spearman,3)}</td><td>{value.interval?value.interval.map((x:number)=>x.toFixed(3)).join(' ~ '):'N/A'}</td></tr>)}</tbody></table></div>
 </article>)}
 <p>{data.interval_note}</p>
 <p>상위5% 순위 분포도 기록했지만 후보 수마다 추천 개수가 달라지므로 같은 예산의 TOP10·20을 기본 비교로 사용합니다. 50m 방법은 신규 설치 추천이 아닙니다. 세종의 없는 월별 승하차량은 대체하지 않았습니다.</p>
 </div></section>
}

export function IndividualProtocol({city}:{city:string}){
 const [value,setValue]=useState<any>();const [error,setError]=useState('')
 useEffect(()=>{const c=new AbortController();setValue(undefined);setError('');fetch(import.meta.env.BASE_URL.replace(/\/$/,'')+'/api/method-validation?city='+encodeURIComponent(city)+'&scope=individual',{signal:c.signal,cache:'no-store'}).then(async r=>{const v=await r.json();if(!r.ok)throw new Error(v.detail||'검증 결과 조회 실패');return v}).then(v=>setValue(v)).catch(e=>{if(e.name!=='AbortError')setError(e.message)});return()=>c.abort()},[city])
 if(error)return <p role="alert">{error}</p>
 return value?<><UsageDiscovery data={value.usage_discovery}/><StationProtocol data={value.station_protocol}/></>:<p role="status">100곳 단일 가림 결과 조회 중…</p>
}
