"""Observed home-station flow unions, not forecasts of future candidate demand."""
import math
from itertools import combinations


def distance_m(a, b):
    points = [(float(p['latitude']), float(p['longitude'])) for p in (a, b)]
    if any(not math.isfinite(v) for p in points for v in p):
        raise ValueError('Non-finite coordinates')
    if any(not -90 <= lat <= 90 or not -180 <= lon <= 180 for lat, lon in points):
        raise ValueError('Invalid coordinates')
    (lat1, lon1), (lat2, lon2) = [tuple(map(math.radians, p)) for p in points]
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 12742017.6 * math.asin(math.sqrt(min(1., max(0., h))))


def analyze(candidates, stations, radius_m=1000):
    if not math.isfinite(radius_m) or radius_m <= 0:
        raise ValueError('Invalid radius')
    ids = [p['site_id'] for p in candidates]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate candidates')
    for candidate in candidates:
        distance_m(candidate, candidate)
    keys = [p['station_id'] for p in stations]
    if len(set(keys)) != len(keys):
        raise ValueError('Duplicate stations')
    for row in stations:
        if type(row['count']) is not int or row['count'] < 0:
            raise ValueError('Counts must be non-negative observed integers')
        distance_m(row, row)
    weights = {s['station_id']: s['count'] for s in stations}
    groups = {p['site_id']: {s['station_id'] for s in stations if s['count'] > 0 and distance_m(s, p) <= radius_m} for p in candidates}
    total = lambda keys: sum(weights[k] for k in keys)
    states = []
    for size in range(min(2, len(ids)) + 1):
        for selection in combinations(ids, size):
            included = set().union(*(groups[s] for s in selection))
            shared = set.intersection(*(groups[s] for s in selection)) if size == 2 else set()
            states.append({'selected_ids': sorted(selection), 'union_count': total(included),
                           'overlap_count': total(shared), 'shared_station_ids': sorted(shared),
                           'candidate_effects': [{'site_id': sid, 'standalone_count': total(groups[sid]),
                             'included_count': total(groups[sid] & included),
                             'additional_count': total(groups[sid] - included)} for sid in ids]})
    pairs = []
    for a, b in combinations(candidates, 2):
        ga, gb = groups[a['site_id']], groups[b['site_id']]
        pairs.append({'a_id': a['site_id'], 'b_id': b['site_id'], 'a_rank': a['rank'], 'b_rank': b['rank'],
                      'distance_m': distance_m(a, b), 'a_count': total(ga), 'b_count': total(gb),
                      'overlap_count': total(ga & gb), 'union_count': total(ga | gb),
                      'after_a_add_b': total(gb - ga), 'after_b_add_a': total(ga - gb),
                      'shared_station_ids': sorted(ga & gb)})
    return {'candidates': [{**p, 'standalone_count': total(groups[p['site_id']])} for p in candidates],
            'stations': [{**s, 'candidate_ids': [sid for sid in ids if s['station_id'] in groups[sid]]}
                         for s in stations if any(s['station_id'] in groups[sid] for sid in ids)],
            'states': states, 'pairs': pairs}
