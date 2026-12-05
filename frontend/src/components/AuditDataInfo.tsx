import {useEffect,useState} from 'react'
import {api} from '../services/api'
import type {DateFilter,DataSource} from '../types'
const sourceStatus=(s:string)=>({VERIFIED:'확인된 자료',ACCESS_REQUIRED:'접근 절차 필요',METADATA_ONLY:'소개 정보만 확보',UNAVAILABLE:'자료 미확보'} as Record<string,string>)[s]||'확인 중'
export function AuditDataInfo({regionId,filter}:{regionId:string;filter:DateFilter}){
 const [sources,setSources]=useState<DataSource[]>([]),[error,setError]=useState('')
 useEffect(()=>{let active=true;setSources([]);setError('')
 api.sources(regionId).then(s=>{if(active)setSources(s.data_sources)}).catch(()=>{if(active)setError('출처 정보를 불러오지 못했습니다.')})
 return()=>{active=false}},[regionId])
 return <details className="panel data-information"><summary><span>분석에 사용한 자료</span><small>관측 기간 · 출처 · 해석할 때 주의할 점</small></summary>
 <p>분석 기간: {filter.start} ~ {filter.end}</p>{error&&<p role="alert">{error}</p>}
 <p>이용 기록으로 현황을 확인하고, 거리·연결 중요도·이용 유형을 계산했습니다. 면적 변화는 가정에 따른 비교이며 AI 제안은 검토가 필요합니다.</p>
 <p>공간 보완율은 실제 환승률·이용량 증가율이 아닙니다. 실제 재고가 없어 필요한 재배치 대수는 확정할 수 없습니다.</p>
 <p>세종의 위치 자료는 2026년 5월 기준으로 과거 이용 시점과 다릅니다. 위치·시설·인구 자료의 기준일은 각 출처를 확인해 주세요.</p>
 {sources.map(s=><p key={s.source_id}><a href={s.source_url||undefined} target="_blank" rel="noreferrer">{s.dataset_name}</a> · {sourceStatus(s.verification_status)} · 수집 {s.collected_at?.slice(0,10)||'미확인'} · 자료 기간 {s.date_start||'미확인'} ~ {s.date_end||'미확인'}</p>)}
 <a href={import.meta.env.BASE_URL+'status'}>출처·자료 상태 자세히 보기</a></details>
}
