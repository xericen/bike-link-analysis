import {useEffect,useState} from 'react'
import type {DateFilter} from '../types'
const n=(v:any,d=0)=>v==null?'미연결':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d})
export function CapacityContext({city,filter,stationId,mode='existing'}:{city:string;filter:DateFilter;stationId?:string;mode?:string}){
 const [data,setData]=useState<any>()
 useEffect(()=>{const c=new AbortController();setData(undefined)
 if(!['all','seoul'].includes(city))return()=>c.abort()
 const q=new URLSearchParams({city,date_start:filter.start||'',date_end:filter.end||'',...(stationId?{station_id:stationId}:{})})
 fetch(import.meta.env.BASE_URL.replace(/\/$/,'')+'/api/station-capacity?'+q,{signal:c.signal,cache:'no-store'}).then(r=>r.json()).then(v=>{if(!c.signal.aborted)setData(v)}).catch(()=>{if(!c.signal.aborted)setData({available:false})});return()=>c.abort()
 },[city,filter.start,filter.end,stationId])
 if(!['all','seoul'].includes(city))return null
 if(!data)return <p role="status">서울 거치대 자료 확인 중…</p>
 if(!data.available)return <p role="status">거치대 자료 연결을 확인해야 합니다. 미확보를 0으로 표시하지 않습니다.</p>
 return <section className="panel capacity-context"><h3>서울 거치 규모 함께 보기</h3>
 <p>{data.period_start} ~ {data.period_end} 이용 기록 · 거치대 {data.snapshot_label}</p>
 {stationId?<>{data.station?<p className="capacity-station">{data.station.station_name} · 거치대 <strong>{n(data.station.rack_count)}개</strong> · 거치대당 하루 대여 {n(data.station.rentals_per_rack_per_observed_day,2)}건 ({data.observed_days}관측일 기준)</p>:<p>선택 대여소는 거치대 자료와 검증 연결되지 않았습니다.</p>}</>:<>
 <p>원본 {n(data.source_rows)}개 중 ID 검증 연결 {n(data.matched_rows)}개 · 미연결 {n(data.unmatched_count)}개. 원본 LCD·QR 거치대 열 합계 {n(data.source_rack_total)}개입니다.</p>
 {mode==='new'&&<><p>후보 주변 500m의 기존 거치 규모입니다. 후보 순위는 변경하지 않았습니다.</p><div className="table-wrap"><table className="capacity-candidates"><thead><tr><th>후보</th><th>주변 기존 대여소</th><th>거치대 합계</th><th>기존 ID 연결</th></tr></thead><tbody>{data.candidates.slice(0,3).map((r:any)=><tr key={r.site_id}><td>{r.rank}위 · {r.site_id}</td><td>{n(r.station_count_500m)}개</td><td>{n(r.rack_total_500m)}개</td><td>{n(r.id_matched_station_count)}개</td></tr>)}</tbody></table></div></>}
 {mode==='relocation'&&<><p>기존 재배치 검토 순서에 거치 규모를 덧붙였습니다.</p><div className="table-wrap"><table className="capacity-relocation"><thead><tr><th>대여소</th><th>거치대</th><th>거치대당 하루 대여</th></tr></thead><tbody>{data.relocation.slice(0,3).map((r:any)=><tr key={r.station_id}><td>{r.station_name} · {r.station_id}</td><td>{r.rack_count==null?'미연결':n(r.rack_count)+'개'}</td><td>{r.rentals_per_rack_per_observed_day==null?'미연결':n(r.rentals_per_rack_per_observed_day,2)+'건'}</td></tr>)}</tbody></table></div></>}
 </>}
 <p>{data.period_note} 거치대 수는 실제 재고·부족 여부·필요 재배치 대수가 아닙니다.</p>
 <a href={data.source_url} target="_blank" rel="noreferrer">출처: 팀 업로드 대여소 자료</a></section>
}
