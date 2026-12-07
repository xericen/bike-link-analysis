"""Reproduce Yurim's upload, cross-check current frozen OD, then publish locally."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
from collections import Counter
from zipfile import ZipFile
from backend.research.candidate_overlap import analyze

ROOT = Path(__file__).resolve().parents[2]
COMMIT = '33ea836c94c777266770405bd3dd1749f4a74cbc'
ARCHIVE_SHA256 = 'd89b52b459d399a29bf827379640fd5299667fcdaf048643f041951319ce8f60'
NAMES = {'서울':'seoul', '대전':'daejeon', '세종':'sejong'}


def run(archive):
    if hashlib.sha256(Path(archive).read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError('Archive does not match the reviewed GitHub upload')
    source_base = ROOT / 'data/derived/connection-review'
    pointer = json.loads((source_base / 'active.json').read_text())
    raw = (source_base / pointer['version'] / 'results.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != pointer['sha256']:
        raise ValueError('Current OD artifact hash mismatch')
    review = json.loads(raw)
    with ZipFile(archive) as z:
        def rows(name):
            return list(csv.DictReader(io.StringIO(z.read(name).decode('utf-8-sig'))))
        provenance = rows('근거/출처와지문.csv')
        for row in provenance:
            name = '근거/' + Path(row['원본내경로']).name
            if hashlib.sha256(z.read(name)).hexdigest() != row['SHA256']:
                raise ValueError('Uploaded evidence changed: ' + name)
        sites = rows('근거/후보3곳_세방법비교.csv')
        expected_pairs = rows('분석/후보조합별_중복이용.csv')
        cities = []
        for name, city in NAMES.items():
            current = next(c for c in review['cities'] if c['city'] == city)
            nearest = {s['대여소ID']: s for s in rows(f'근거/{name}_최근접거점.csv')}
            weight = Counter()
            for row in rows(f'근거/{name}_연결구간.csv'):
                weight[row['동네대여소ID']] += int(row['오전_동네에서역_건']) + int(row['오후_역에서동네_건'])
            local = Counter()
            for row in current['connection_flows']:
                local[row['home']] += row['count']
            if weight != local:
                raise ValueError('Uploaded station flows differ from current frozen OD: ' + city)
            candidates = []
            for row in sorted((s for s in sites if s['도시'] == name), key=lambda s: int(s['기존순위'])):
                current_site = next(s for s in current['candidates'] if s['site_id'] == row['후보ID'])
                p = {'site_id':row['후보ID'], 'rank':int(row['기존순위']), 'district':row['지역'], 'latitude':float(row['위도']), 'longitude':float(row['경도'])}
                if p['rank'] != current_site['rank'] or any(p[k] != current_site[k] for k in ['latitude','longitude']):
                    raise ValueError('Candidate mismatch')
                candidates.append(p)
            stations = []
            for sid, count in weight.items():
                row = nearest[sid]
                if row['구분'] != '공백':
                    raise ValueError('Home station is not an anchor-gap station')
                stations.append({'station_id':sid, 'station_name':row['명칭'], 'latitude':float(row['위도']), 'longitude':float(row['경도']), 'count':count})
            result = analyze(candidates, stations)
            for site in result['candidates']:
                expected = next(s for s in current['candidates'] if s['site_id'] == site['site_id'])
                if site['standalone_count'] != expected['connection_demand']:
                    raise ValueError('Standalone count mismatch')
            for pair in result['pairs']:
                expected = next(r for r in expected_pairs if r['도시'] == name and r['A후보ID'] == pair['a_id'] and r['B후보ID'] == pair['b_id'])
                mapping = {'a_count':'A단독_건','b_count':'B단독_건','overlap_count':'중복_건','union_count':'중복제외합계_건','after_a_add_b':'A선택후_B추가_건','after_b_add_a':'B선택후_A추가_건'}
                if any(pair[k] != int(expected[v]) for k,v in mapping.items()):
                    raise ValueError('Uploaded pair table mismatch')
            cities.append({'city':city, **result})
    report = {'schema':1,'period':['2025-12-01','2025-12-31'],'eligible_weekdays':22,'radius_m':1000,
              'source_commit':COMMIT,'archive_sha256':hashlib.sha256(Path(archive).read_bytes()).hexdigest(),
              'source_version':pointer['version'],'validation':{'evidence_hashes':len(provenance),'station_flow_totals_match':True,'standalone_matches':9,'pair_matches':9},
              'cities':cities,'limitation':'기존 동네 대여소의 평일 오전 거점행·오후 복귀 이동입니다. 실제 환승·후보 설치 후 신규 이용 예측이 아닙니다.'}
    content = json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    version = hashlib.sha256(content).hexdigest()
    base = ROOT / 'data/derived/candidate-overlap';folder = base/version;folder.mkdir(parents=True,exist_ok=True)
    path = folder/'results.json'
    if path.exists() and path.read_bytes() != content:
        raise ValueError('Immutable bundle differs')
    if not path.exists():path.write_bytes(content)
    active = base/'active.next.json';active.write_text(json.dumps({'version':version,'sha256':version}));os.replace(active,base/'active.json')
    audit = ROOT/'docs/candidate-overlap-20261207';audit.mkdir(parents=True,exist_ok=True)
    (audit/'validation.json').write_text(json.dumps({k:v for k,v in report.items() if k!='cities'},ensure_ascii=False,indent=2))
    (audit/'pairs.json').write_text(json.dumps([{'city':c['city'],'pairs':c['pairs']} for c in cities],ensure_ascii=False,indent=2))
    print(json.dumps(report['validation']))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('--archive',required=True,type=Path)
    run(parser.parse_args().archive)
