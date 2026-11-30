export type CandidateNoteValue={site_id:string;reason:string;space_label:string;route_label:string;route_note:string;field_label:string}
export function CandidateNote({value,error}:{value?:CandidateNoteValue;error?:string}){
 if(!value)return <p className="candidate-reason">{error?'추가 근거를 불러오지 못했습니다. 경로·현장 확인이 필요합니다.':'선정 이유와 확인 상태를 불러오는 중입니다.'}</p>
 return <div className="candidate-note"><p className="candidate-reason">{value.reason}</p><div className="candidate-statuses"><span>{value.space_label}</span><span title={value.route_note}>{value.route_label}</span><span>{value.field_label}</span></div></div>
}
