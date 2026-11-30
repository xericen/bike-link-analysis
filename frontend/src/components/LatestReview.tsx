import {useEffect,useState} from 'react'
import {UsageDiscovery} from './UsageDiscovery'
const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
export function LatestReview({city}:{city:string}){
 const [value,setValue]=useState<any>(),[error,setError]=useState('')
 useEffect(()=>{const c=new AbortController();setValue(undefined);setError('')
 fetch(import.meta.env.BASE_URL.replace(/\/$/,'')+'/api/method-validation?'+new URLSearchParams({city,scope:city==='all'?'common':'individual'}),{signal:c.signal,cache:'no-store'}).then(async r=>{const v=await r.json();if(!r.ok)throw new Error(v.detail||'분석 결과 조회 실패');return v}).then(setValue).catch(e=>{if(e.name!=='AbortError')setError(e.message)});return()=>c.abort()},[city])
 if(error)return <p role="alert">{error}</p>
 if(!value)return <p role="status">현재 기간의 분석 결과를 불러오는 중입니다…</p>
 const report=value.station_protocol
 return <><UsageDiscovery data={value.usage_discovery}/>
 <section className="panel latest-review-panel"><h2>추천 결과 확인</h2>
 {report?.available?<><p>{report.period_start} ~ {report.period_end} · {city==='all'?'세 도시 공통 기간':'선택 도시 전체 보유 기간'}</p>
 <p>실제 대여소 100곳을 하나씩 가린 뒤, 추천 상위 10곳이 원래 위치 주변 300m 안에 나타나는지 확인했습니다.</p>
 <div className="table-wrap"><table className="latest-review-summary"><thead><tr><th>도시</th><th>가린 대여소</th><th>주변에 추천 가능한 위치가 있던 곳</th><th>상위 10곳에서 다시 찾은 곳</th></tr></thead><tbody>{report.cities.map((c:any)=><tr key={c.city}><td>{names[c.city]}</td><td>{c.evaluation.n}곳</td><td>{c.evaluation.methods.legacy_equal.generated}/{c.evaluation.n}곳</td><td>{c.evaluation.methods.legacy_equal.hits10}/{c.evaluation.n}곳</td></tr>)}</tbody></table></div>
 <p>추천 가능한 위치가 없던 곳도 전체 표본에 포함했습니다. 현재 결과만으로 신규 설치 위치의 정확성이나 실제 개선 효과가 입증되지는 않았습니다.</p>
 <p>분석 기간·표본·계산 기준이 다른 이전 실험은 이 화면에 섞지 않습니다.</p></>:<p role="status">{report?.message||'현재 기간의 점검 자료를 확인할 수 없습니다.'}</p>}
 </section></>
}
