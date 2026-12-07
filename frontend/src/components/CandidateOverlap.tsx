import {useState} from 'react'
import {MapContainer,TileLayer,Circle,CircleMarker,Tooltip} from 'react-leaflet'
import type {LatLngBoundsExpression} from 'leaflet'
type Site={site_id:string;rank:number;district:string;latitude:number;longitude:number;standalone_count:number}
type Station={station_id:string;station_name:string;latitude:number;longitude:number;count:number;candidate_ids:string[]}
type State={selected_ids:string[];union_count:number;overlap_count:number;shared_station_ids:string[];candidate_effects:{site_id:string;standalone_count:number;included_count:number;additional_count:number}[]}
type City={city:string;candidates:Site[];stations:Station[];states:State[]}
const names:Record<string,string>={seoul:'서울',daejeon:'대전',sejong:'세종'}
function Local({value}:{value:City}) {
 const [selected,setSelected]=useState<string[]>([])
 const current=value.states.find(s=>s.selected_ids.join('|')===[...selected].sort().join('|'))!
 const stations=value.stations.filter(s=>s.candidate_ids.some(id=>selected.includes(id)))
 const points=value.candidates.map(s=>[s.latitude,s.longitude]) as LatLngBoundsExpression
 return <article className="candidate-overlap-city"><h4>{names[value.city]} · 두 번째 후보 함께 고르기</h4>
  <div className="table-wrap"><table><thead><tr><th>후보 선택</th><th>단독 포함</th><th>이미 포함</th><th>추가로 포함</th></tr></thead><tbody>{value.candidates.map(s=>{const effect=current.candidate_effects.find(e=>e.site_id===s.site_id)!;return <tr key={s.site_id} style={{background:selected.includes(s.site_id)?'#edf5ff':undefined}}><td><label><input type="checkbox" style={{appearance:'auto',accentColor:'#2467ad',width:18,height:18,padding:0}} aria-label={names[value.city]+' '+s.rank+'위 후보'} checked={selected.includes(s.site_id)} disabled={!selected.includes(s.site_id)&&selected.length===2} onChange={()=>setSelected(ids=>ids.includes(s.site_id)?ids.filter(id=>id!==s.site_id):[...ids,s.site_id])}/> {s.rank}위 · {s.district}</label><small style={{display:'block'}}>{s.site_id}</small></td><td>{effect.standalone_count.toLocaleString()}건</td><td>{effect.included_count.toLocaleString()}건</td><td>{effect.additional_count.toLocaleString()}건</td></tr>})}</tbody></table></div>
  <p className="overlap-summary">{selected.length?<>선택 {selected.length}곳 · 중복 제외 <b>{current.union_count.toLocaleString()}건</b> · 겹치는 이용 {current.overlap_count.toLocaleString()}건 · 공통 동네 대여소 {current.shared_station_ids.length}곳</>:'후보를 최대 두 곳 선택하면 겹치지 않고 추가되는 이용을 확인할 수 있습니다.'}</p>
  <MapContainer bounds={points} boundsOptions={{padding:[30,30]}} scrollWheelZoom={false} style={{height:300}}><TileLayer attribution="© OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>
   {value.candidates.map(s=><Circle key={s.site_id} center={[s.latitude,s.longitude]} radius={1000} pathOptions={{color:selected.includes(s.site_id)?'#2467ad':'#8d9bad',fillOpacity:selected.includes(s.site_id)?.1:.02,dashArray:selected.includes(s.site_id)?undefined:'4 5'}}><Tooltip>{s.rank}위 후보 · 비교 반경 1km</Tooltip></Circle>)}
   {stations.map(s=><CircleMarker key={s.station_id} center={[s.latitude,s.longitude]} radius={current.shared_station_ids.includes(s.station_id)?8:5} pathOptions={{color:current.shared_station_ids.includes(s.station_id)?'#c84945':'#16789b',fillOpacity:.85}}><Tooltip>{s.station_name} · {s.count}건{current.shared_station_ids.includes(s.station_id)?' · 두 후보가 함께 포함':''}</Tooltip></CircleMarker>)}
  </MapContainer><p className="muted">빨강: 두 후보에 공통인 동네 대여소 · 파랑: 한 후보에만 포함 · 원: 후보별 비교 반경 1km</p>
 </article>
}
export function CandidateOverlap({data}:{data?:{available:boolean;cities:City[]}}){
 if(!data?.available)return <p>후보 간 중복 비교 자료가 준비되지 않았습니다.</p>
 return <section className="panel candidate-overlap"><h3>두 곳을 고를 때, 같은 이용을 두 번 세지 않도록</h3><p>별도 비교: 2025년 12월 평일 22일 · 당시 기존 신규 후보 상위 3곳입니다. 현재 선택 기간의 설치 순위를 바꾸지 않습니다.</p><p>후보 주변 1km의 기존 동네 대여소에서 관측된 오전 거점행·오후 복귀 이동을 비교합니다. ‘추가로 포함’은 새로 발생할 이용 예측이 아닙니다.</p>
  {data.cities.map(c=><Local key={c.city} value={c}/>)}<p className="muted">선택된 후보의 추가 건수는 0입니다. 다른 후보의 이미 포함된 건수와 추가 건수를 비교하세요. 실제 환승·설치 효과·공간 커버 면적과는 다른 지표입니다.</p>
 </section>
}
