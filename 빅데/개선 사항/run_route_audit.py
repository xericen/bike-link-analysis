# 개선을 위한 기존 경로 분석을 확대하기 위한 1차 코드
import json
import math
import time
import hashlib
import requests

from pathlib import Path
from datetime import datetime, timezone


# ==========================================
# 1. 기본 경로 설정
# ==========================================

ROOT = Path(__file__).resolve().parents[2]

FOLDER = ROOT / "data" / "processed" / "research"
CACHE = ROOT / "data" / "raw" / "route-audit"

INPUT_FILE = FOLDER / "decision-inputs.json"
OUTPUT_FILE = FOLDER / "route-audit.json"

CACHE.mkdir(parents=True, exist_ok=True)

SOURCE = "https://routing.openstreetmap.de/about.html"

HEADERS = {
    "User-Agent": (
        "BikeLinkAnalysis/1.0 "
        "(university research)"
    )
}

REQUEST_INTERVAL = 1.1
MAX_SNAP_DISTANCE = 50

last_request_time = 0


# ==========================================
# 2. 직선거리 계산
# ==========================================

def calculate_distance(a, b):

    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return (
        6371008.8
        * 2
        * math.asin(min(1, math.sqrt(value)))
    )


# ==========================================
# 3. API 요청 및 캐시
# ==========================================

def get_route(origin, destination, mode):

    global last_request_time

    if mode == "bike":
        profile = "cycling"
        endpoint = "routed-bike"
    else:
        profile = "foot"
        endpoint = "routed-foot"

    url = (
        f"https://routing.openstreetmap.de/"
        f"{endpoint}/route/v1/{profile}/"
        f"{origin[1]},{origin[0]};"
        f"{destination[1]},{destination[0]}"
    )

    params = {
        "overview": "simplified",
        "geometries": "geojson",
        "steps": "false"
    }

    cache_key = hashlib.sha256(
        (url + json.dumps(params, sort_keys=True)).encode()
    ).hexdigest()

    cache_file = CACHE / f"{cache_key}.json"

    # 캐시가 있으면 API 재요청하지 않음
    if cache_file.exists():

        with open(cache_file, encoding="utf-8") as f:
            return json.load(f)

    wait = REQUEST_INTERVAL - (
        time.monotonic() - last_request_time
    )

    if wait > 0:
        time.sleep(wait)

    try:

        last_request_time = time.monotonic()

        response = requests.get(
            url,
            params=params,
            headers=HEADERS,
            timeout=30
        )

        response.raise_for_status()

        body = response.json()

        body["_retrieved_at"] = (
            datetime.now(timezone.utc).isoformat()
        )

        cache_file.write_text(
            json.dumps(body, ensure_ascii=False),
            encoding="utf-8"
        )

        return body

    except (requests.RequestException, ValueError) as error:

        return {
            "code": "Unavailable",
            "error_type": type(error).__name__
        }


# ==========================================
# 4. 경로 분석
# ==========================================

def analyze_route(origin, destination, straight_distance, mode):

    body = get_route(origin, destination, mode)

    if body.get("code") != "Ok" or not body.get("routes"):

        return {
            "status": "unavailable",
            "provider_code": body.get("code")
        }

    route = body["routes"][0]

    snap_distances = [
        point["distance"]
        for point in body["waypoints"]
    ]

    status = (
        "ok"
        if max(snap_distances) <= MAX_SNAP_DISTANCE
        else "snap_uncertain"
    )

    return {
        "status": status,
        "distance_m": round(route["distance"], 2),
        "duration_s": round(route["duration"], 2),

        "snap_distances_m": snap_distances,

        "detour_ratio": (
            round(route["distance"] / straight_distance, 3)
            if straight_distance > 0
            else None
        ),

        "geometry": route.get("geometry"),

        "retrieved_at": body.get("_retrieved_at")
    }


# ==========================================
# 5. 입력 데이터 확인
# ==========================================

def load_inputs():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"입력 파일을 찾을 수 없습니다: {INPUT_FILE}"
        )

    with open(INPUT_FILE, encoding="utf-8") as f:
        return json.load(f)


# ==========================================
# 6. 후보지 추출
# ==========================================

def get_candidates(data):

    candidates = []

    # 신규 후보 TOP 3 + 기존 취약 대여소 TOP 1
    for row in data["new_top3"][:3]:

        candidates.append({
            **row,
            "kind": "신규 입지",
            "candidate_id": row["site_id"]
        })

    for row in data["ranking"][:1]:

        candidates.append({
            **row,
            "kind": "기존 취약",
            "candidate_id": row["station_id"]
        })

    return candidates


# ==========================================
# 7. 전체 분석
# ==========================================

def run():

    inputs = load_inputs()

    rows = []

    for city, data in inputs["cities"].items():

        candidates = get_candidates(data)

        anchors = data["anchors"]

        if not anchors:
            print(city, "대중교통 거점 데이터 없음")
            continue

        for candidate in candidates:

            origin = (
                float(candidate["latitude"]),
                float(candidate["longitude"])
            )

            # 직선거리 기준 가장 가까운 대중교통 거점
            target = min(
                anchors,
                key=lambda s: calculate_distance(
                    origin,
                    (float(s["lat"]), float(s["lon"]))
                )
            )

            destination = (
                float(target["lat"]),
                float(target["lon"])
            )

            straight_distance = calculate_distance(
                origin,
                destination
            )

            result = {
                "city": city,

                "period_start": data["period_start"],
                "period_end": data["period_end"],

                "candidate_id": candidate["candidate_id"],
                "kind": candidate["kind"],

                "anchor_id": target["stop_id"],
                "anchor_name": target["name"],

                "latitude": origin[0],
                "longitude": origin[1],

                "straight_distance_m": round(
                    straight_distance, 2
                ),

                "routes": {}
            }

            # 도보 및 자전거 경로 분석
            for mode in ("foot", "bike"):

                result["routes"][mode] = analyze_route(
                    origin,
                    destination,
                    straight_distance,
                    mode
                )

            rows.append(result)

            print(
                city,
                candidate["candidate_id"],
                {
                    mode: value["status"]
                    for mode, value in result["routes"].items()
                },
                flush=True
            )

    # ======================================
    # 8. 도시별 순위 계산
    # ======================================

    for city in inputs["cities"]:

        cohort = [
            row for row in rows
            if row["city"] == city
        ]

        for mode in ("foot", "bike"):

            valid = [
                row for row in cohort
                if row["routes"][mode]["status"] == "ok"
            ]

            valid.sort(
                key=lambda row: row["routes"][mode]["distance_m"]
            )

            for rank, row in enumerate(valid, 1):
                row["routes"][mode]["distance_rank"] = rank

    # ======================================
    # 9. 결과 저장
    # ======================================

    result = {
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "source": SOURCE,

        "attribution": (
            "© OpenStreetMap contributors; FOSSGIS OSRM"
        ),

        "candidate_count": len(rows),

        "rows": rows,

        "limitations": [
            "가장 가까운 직선거리 기준 대중교통 거점 하나만 분석함.",
            "실제 현장 자전거 통행 가능 여부를 보장하지 않음.",
            "OSM 도로망의 현재 상태를 기준으로 계산함.",
            "스냅 거리가 50m를 초과하는 경로는 신뢰성 확인이 필요함.",
            "경로 결과는 자전거도로 비율이나 경사도를 의미하지 않음."
        ]
    }

    FOLDER.mkdir(parents=True, exist_ok=True)

    OUTPUT_FILE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("\n분석 완료!")
    print("분석 후보:", len(rows))
    print("저장 위치:", OUTPUT_FILE)


if __name__ == "__main__":
    run()