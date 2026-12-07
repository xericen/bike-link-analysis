"""Serve a verified precomputed upload; never generate overlaps on a screen request."""
import copy
import hashlib
import re
from functools import lru_cache
from pathlib import Path
from backend.presentation.json_evidence import object_json

BASE = Path(__file__).resolve().parents[2] / 'data/derived/candidate-overlap'


@lru_cache(maxsize=2)
def load(path, stamp, size, expected):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('Overlap bundle changed')
    value = object_json(raw)
    if value['period'] != ['2025-12-01', '2025-12-31'] or len(value['cities']) != 3:
        raise ValueError('Overlap scope mismatch')
    return value


def read(city, source_version):
    try:
        pointer = object_json((BASE / 'active.json').read_text())
        version = pointer['version']
        if not isinstance(version, str) or not re.fullmatch('[0-9a-f]{64}', version):
            raise ValueError('Invalid version')
        path = BASE / version / 'results.json'
        stat = path.stat()
        value = copy.deepcopy(load(str(path), stat.st_mtime_ns, stat.st_size, pointer['sha256']))
        if value['source_version'] != source_version:
            raise ValueError('Source revision mismatch')
        value['cities'] = [r for r in value['cities'] if city == 'all' or r['city'] == city]
        return {**value, 'available': True}
    except (OSError, ValueError, KeyError, TypeError):
        return {'available': False, 'message': '후보 간 중복 비교 자료를 확인해야 합니다.'}
