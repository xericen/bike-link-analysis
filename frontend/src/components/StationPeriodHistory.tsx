import {useEffect,useState} from 'react'
import {api} from '../services/api'
import type {DateFilter,RoleHistory} from '../types'
import {SectionCard,SimpleDataTable} from './AnalysisUI'
import {Empty,ErrorBox,Skeleton,number} from './State'

export function StationPeriodHistory({city,stationId,filter}:{city:string;stationId:string;filter:DateFilter}) {
  const [requested,setRequested]=useState(false),[data,setData]=useState<RoleHistory>(),[error,setError]=useState('')
  useEffect(()=>{
    if(!requested||!stationId)return
    let active=true
    api.roleHistory(city,stationId,filter.end,filter.start).then(x=>{if(active)setData(x)}).catch(()=>{if(active)setError('기간별 이용을 불러오지 못했습니다. 다시 시도해 주세요.')})
    return()=>{active=false}
  },[requested,city,stationId,filter.start,filter.end])
  return <SectionCard title="같은 대여소의 최근 이용 변화" note="선택 종료일 기준 7·14·30일 · 관측일당 평균">
    {!requested?<button className="text-button" onClick={()=>setRequested(true)}>기간별 이용 변화 확인</button>:error?<><ErrorBox message={error}/><button onClick={()=>{setError('');setRequested(false)}}>다시 시도</button></>:!data?<Skeleton rows={2}/>:!data.available?<Empty>{data.message||'해당 기간의 단기 비교 자료가 준비되지 않았습니다.'}</Empty>:<>
      <SimpleDataTable headers={['기간','관측일','하루 평균 대여','집중 시간','군집 유형','가중 연결 순위']} rows={data.windows.map(w=>[w.date_start+' ~ '+w.date_end,w.observed_day_count+'일',w.rental_count==null||!w.observed_day_count?'N/A':number(w.rental_count/w.observed_day_count)+'건',w.peak_hour==null?'N/A':w.peak_hour+'시',w.cluster_role||'N/A',w.weighted_degree_rank==null?'N/A':w.weighted_degree_rank+'위'])}/>
      <p className="muted">{data.message} 대여량 변화와 군집 변화는 실제 운영 효과를 뜻하지 않습니다.</p>
    </>}
  </SectionCard>
}
