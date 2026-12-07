"""Overlap fixtures are synthetic test inputs only; no service artifact replacement."""
import hashlib
import json
import pytest
from backend.research.candidate_overlap import analyze, distance_m
from backend.presentation import candidate_overlap as reader


def fixture():
    candidates=[{'site_id':'A','rank':1,'latitude':37.,'longitude':127.},
                {'site_id':'B','rank':2,'latitude':37.,'longitude':127.01},
                {'site_id':'C','rank':3,'latitude':38.,'longitude':127.}]
    stations=[{'station_id':'shared','latitude':37.,'longitude':127.005,'count':10},
              {'station_id':'a_only','latitude':37.,'longitude':126.991,'count':3},
              {'station_id':'b_only','latitude':37.,'longitude':127.019,'count':5}]
    return candidates,stations


def test_union_and_order_specific_marginal_counts():
    value=analyze(*fixture());pair=value['pairs'][0]
    assert (pair['a_count'],pair['b_count'],pair['overlap_count'],pair['union_count'])==(13,15,10,18)
    assert pair['after_a_add_b']==5 and pair['after_b_add_a']==3
    state=next(s for s in value['states'] if s['selected_ids']==['A'])
    effect=next(s for s in state['candidate_effects'] if s['site_id']=='B')
    assert effect['included_count']==10 and effect['additional_count']==5


def test_zero_connection_flow_is_zero_not_missing_or_demand_forecast():
    value=analyze(*fixture());site=value['candidates'][2]
    assert site['standalone_count']==0
    assert len(value['states'])==7  # empty, three singles, three pairs; no triple substitution
    for pair in value['pairs']:
        assert pair['union_count']==pair['a_count']+pair['b_count']-pair['overlap_count']


def test_full_precision_radius_inclusion():
    candidates,stations=fixture();radius=distance_m(candidates[0],stations[0])
    assert analyze(candidates[:1],stations[:1],radius)['candidates'][0]['standalone_count']==10
    assert analyze(candidates[:1],stations[:1],radius-0.00001)['candidates'][0]['standalone_count']==0


@pytest.mark.parametrize('bad',[float('nan'),float('inf'),91.])
def test_invalid_coordinate_never_becomes_full_overlap(bad):
    candidates,stations=fixture();stations[0]['latitude']=bad
    with pytest.raises(ValueError):analyze(candidates,stations)


@pytest.mark.parametrize('bad',[-1,True,1.5])
def test_only_nonnegative_integer_observations(bad):
    candidates,stations=fixture();stations[0]['count']=bad
    with pytest.raises(ValueError):analyze(candidates,stations)


def test_duplicate_stations_are_not_double_counted():
    candidates,stations=fixture()
    with pytest.raises(ValueError):analyze(candidates,stations+[stations[0]])
    # Empty/zero observations must not hide an invalid candidate coordinate.
    candidates[0]['latitude']=float('nan')
    with pytest.raises(ValueError):analyze(candidates,[])


def test_reader_missing_corrupt_and_wrong_source_are_unavailable(tmp_path,monkeypatch):
    monkeypatch.setattr(reader,'BASE',tmp_path)
    assert reader.read('all','source')['available'] is False
    (tmp_path/'active.json').write_text('null')
    assert reader.read('all','source')['available'] is False
    packet={'period':['2025-12-01','2025-12-31'],'source_version':'source','cities':[{'city':c} for c in ('seoul','daejeon','sejong')]}
    raw=json.dumps(packet).encode();v=hashlib.sha256(raw).hexdigest();folder=tmp_path/v;folder.mkdir();(folder/'results.json').write_bytes(raw)
    (tmp_path/'active.json').write_text(json.dumps({'version':v,'sha256':v}))
    assert reader.read('seoul','source')['cities']==[{'city':'seoul'}]
    assert reader.read('seoul','another')['available'] is False
    (folder/'results.json').write_text('{}')
    assert reader.read('all','source')['available'] is False
