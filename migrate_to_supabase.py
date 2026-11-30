#!/usr/bin/env python3
"""
MX-5 ND2 차계부 — SQLite (car_log.db) -> Supabase 100% 데이터 이관 스크립트

특징:
- 외부 패키지 설치 불필요 (Python 표준 라이브러리만 사용)
- 중복 실행 안전 (UPSERT + PostgreSQL 시퀀스 자동 동기화)
- SQLite 빈 문자열('') 등 비정형 숫자 타입 자동 정제
- 용인 서킷 + 1분 짐카나 기준 소모품 수명 자동 반영 (원본 유지 원할 시 --keep-old-lifespans)
- 실행 전 시뮬레이션 지원 (--dry-run)

사용법:
  1) config.js 에 SUPABASE_URL, SUPABASE_ANON_KEY 를 입력하거나 환경변수 설정
  2) Supabase SQL Editor 에서 schema.sql 먼저 실행
  3) 시뮬레이션 확인: python migrate_to_supabase.py --dry-run
  4) 실제 이관 실행:  python migrate_to_supabase.py
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 용인 서킷 + 1분 짐카나 기준 업데이트 대상 소모품 수명
YONGIN_LIFESPAN_UPDATES = {
    "엔진 오일": {
        "lifespan_circuit": 35.0,
        "lifespan_gymkhana": 80.0,
    },
    "디퍼런셜 오일": {
        "lifespan_circuit": 40.0,
        "lifespan_gymkhana": 90.0,
    },
    "브레이크액": {
        "lifespan_circuit": 40.0,
        "lifespan_gymkhana": 120.0,
    },
    "수동 미션 오일": {
        "lifespan_circuit": 65.0,
        "lifespan_gymkhana": 200.0,
    },
    "점화 플러그": {
        "lifespan_circuit": 130.0,
        "lifespan_gymkhana": 280.0,
    },
    "엔진 냉각수": {
        "lifespan_months_short": 36.0,
        "lifespan_km_short": 60000.0,
        "lifespan_months_long": 48.0,
        "lifespan_km_long": 60000.0,
        "lifespan_circuit": 0.0,
        "lifespan_gymkhana": 0.0,
    },
}


def to_int(val, default=0):
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return default


def to_int_or_none(val):
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


def to_float(val, default=0.0):
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def to_str(val, default=""):
    if val is None:
        return default
    return str(val)


def to_str_or_none(val):
    if val is None or val == "":
        return None
    return str(val)


# 테이블별 컬럼 스펙 및 UPSERT 충돌 키 정의
# drop_id=True 인 테이블은 unique key 기준으로 안전하게 merge (기존 시드와 ID 충돌 방지)
TABLE_SPECS = [
    (
        "app_settings",
        "key",
        False,
        lambda r: {
            "key": to_str(r.get("key")),
            "value": to_str(r.get("value")),
        },
    ),
    (
        "settings",
        "key",
        True,
        lambda r: {
            "key": to_str(r.get("key")),
            "value": to_str(r.get("value")),
        },
    ),
    (
        "consumables_config",
        "item_name",
        True,
        lambda r: {
            "item_name": to_str(r.get("item_name")),
            "spec": to_str(r.get("spec")),
            "lifespan_months_short": to_float(r.get("lifespan_months_short"), 0.0),
            "lifespan_km_short": to_float(r.get("lifespan_km_short"), 0.0),
            "lifespan_months_long": to_float(r.get("lifespan_months_long"), 0.0),
            "lifespan_km_long": to_float(r.get("lifespan_km_long"), 0.0),
            "lifespan_circuit": to_float(r.get("lifespan_circuit"), 0.0),
            "lifespan_gymkhana": to_float(r.get("lifespan_gymkhana"), 0.0),
            "is_custom": to_int(r.get("is_custom"), 0),
            "sort_order": to_int(r.get("sort_order"), 0),
            "purchase_url": to_str(r.get("purchase_url")),
            "detailed_memo": to_str(r.get("detailed_memo")),
        },
    ),
    (
        "consumables",
        "item_name",
        True,
        lambda r: {
            "item_name": to_str(r.get("item_name")),
            "last_replaced_date": to_str_or_none(r.get("last_replaced_date")),
            "last_replaced_odometer": to_int(r.get("last_replaced_odometer"), 0),
            "last_replaced_circuit_sessions": to_int(r.get("last_replaced_circuit_sessions"), 0),
            "last_replaced_gymkhana_runs": to_int(r.get("last_replaced_gymkhana_runs"), 0),
            "last_bled_date": to_str_or_none(r.get("last_bled_date")),
            "last_bled_cycle_ref": to_str_or_none(r.get("last_bled_cycle_ref")),
        },
    ),
    (
        "fueling",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "date": to_str(r.get("date")),
            "odometer": to_int(r.get("odometer"), 0),
            "fuel_volume": to_float(r.get("fuel_volume"), 0.0),
            "cost": to_int(r.get("cost"), 0),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "maintenance",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "date": to_str(r.get("date")),
            "odometer": to_int_or_none(r.get("odometer")),
            "item": to_str(r.get("item")),
            "notes": to_str(r.get("notes")),
            "cost": to_int(r.get("cost"), 0),
            "align_f_camber": to_str(r.get("align_f_camber")),
            "align_f_toe": to_str(r.get("align_f_toe")),
            "align_f_caster": to_str(r.get("align_f_caster")),
            "align_r_camber": to_str(r.get("align_r_camber")),
            "align_r_toe": to_str(r.get("align_r_toe")),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "track_sessions",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "date": to_str(r.get("date")),
            "odometer": to_int_or_none(r.get("odometer")),
            "session_type": to_str(r.get("session_type")),
            "count": to_int(r.get("count"), 0),
            "cost": to_int(r.get("cost"), 0),
            "circuit_name": to_str(r.get("circuit_name")),
            "lap_time": to_str(r.get("lap_time")),
            "tire_pressure": to_str(r.get("tire_pressure")),
            "suspension_damping": to_str(r.get("suspension_damping")),
            "weather": to_str(r.get("weather")),
            "air_temp": to_str(r.get("air_temp")),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "drive_logs",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "date": to_str(r.get("date")),
            "odometer": to_int_or_none(r.get("odometer")),
            "distance": to_int_or_none(r.get("distance")),
            "memo": to_str(r.get("memo")),
            "photo_path": to_str_or_none(r.get("photo_path")),
            "cost": to_int(r.get("cost"), 0),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "insurance",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "renewal_date": to_str(r.get("renewal_date")),
            "expiration_date": to_str(r.get("expiration_date")),
            "cost": to_int(r.get("cost"), 0),
            "odometer": to_int_or_none(r.get("odometer")),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "vehicle_tax",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "date": to_str(r.get("date")),
            "cost": to_int(r.get("cost"), 0),
            "notes": to_str(r.get("notes")),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "odometer_updates",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "date": to_str(r.get("date")),
            "odometer": to_int(r.get("odometer"), 0),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
    (
        "route_archive",
        "id",
        False,
        lambda r: {
            "id": to_int(r.get("id")),
            "title": to_str(r.get("title")),
            "category": to_str(r.get("category")),
            "location_text": to_str(r.get("location_text")),
            "route_link": to_str(r.get("route_link")),
            "memo": to_str(r.get("memo")),
            "photo_path": to_str(r.get("photo_path")),
            "created_at": to_str_or_none(r.get("created_at")),
        },
    ),
]


def load_config_js(config_path):
    """config.js 에서 SUPABASE_URL, SUPABASE_ANON_KEY 를 자동 추출"""
    if not os.path.exists(config_path):
        return "", ""
    with open(config_path, "r", encoding="utf-8") as f:
        text = f.read()
    m_url = re.search(r'SUPABASE_URL\s*:\s*["\']([^"\']+)["\']', text)
    m_key = re.search(r'SUPABASE_ANON_KEY\s*:\s*["\']([^"\']+)["\']', text)
    return (m_url.group(1).strip() if m_url else ""), (m_key.group(1).strip() if m_key else "")


def find_default_db():
    for candidate in ("car_log.db", "car_lob.db"):
        p = os.path.join(BASE_DIR, candidate)
        if os.path.exists(p):
            return p
    return os.path.join(BASE_DIR, "car_log.db")


def supabase_request(url, api_key, method="GET", body=None, extra_headers=None):
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, raw
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} 오류 ({url}): {err_body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"네트워크 오류 ({url}): {e.reason}") from e


def table_exists_sqlite(conn, table_name):
    cur = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
    )
    return cur.fetchone() is not None


def migrate(db_path, supabase_url, supabase_key, apply_new_lifespans=True, dry_run=False):
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"SQLite DB 파일을 찾을 수 없습니다: {db_path}")

    print("=" * 64)
    print("  MX-5 ND2 차계부 — SQLite -> Supabase 데이터 이관")
    print("=" * 64)
    print(f"  원본 DB      : {db_path}")
    print(f"  모드         : {'DRY-RUN (실제 전송 없음)' if dry_run else 'LIVE UPSERT'}")
    print(f"  신규 수명적용: {'예 (용인 서킷 + 1분 짐카나 기준)' if apply_new_lifespans else '아니오 (기존 DB 값 유지)'}")
    print("-" * 64)

    if not dry_run:
        if (
            not supabase_url
            or not supabase_key
            or "YOUR_PROJECT_ID" in supabase_url
            or "YOUR_SUPABASE_ANON_KEY" in supabase_key
        ):
            raise ValueError(
                "SUPABASE_URL 과 SUPABASE_ANON_KEY 가 설정되지 않았습니다.\n"
                "config.js 를 수정하거나 --url / --key 옵션 또는 환경변수를 지정해 주세요."
            )
        supabase_url = supabase_url.rstrip("/")
        # 사전 연결 확인
        ping_url = f"{supabase_url}/rest/v1/app_settings?select=key&limit=1"
        status, _ = supabase_request(ping_url, supabase_key, method="GET")
        print(f"  [OK] Supabase 연결 확인 완료 (HTTP {status})")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    total_rows = 0
    summary = []

    try:
        for tbl, conflict_col, _drop_id, mapper in TABLE_SPECS:
            if not table_exists_sqlite(conn, tbl):
                print(f"  [SKIP] {tbl:20s} — SQLite 테이블 없음")
                continue

            raw_rows = [dict(r) for r in conn.execute(f"SELECT * FROM {tbl}").fetchall()]
            if not raw_rows:
                print(f"  [0건 ] {tbl:20s} — 데이터 없음")
                summary.append((tbl, 0))
                continue

            mapped_rows = []
            for r in raw_rows:
                item = mapper(r)
                # 용인 서킷 + 1분 짐카나 신규 수명 자동 반영
                if tbl == "consumables_config" and apply_new_lifespans:
                    updates = YONGIN_LIFESPAN_UPDATES.get(item["item_name"])
                    if updates:
                        item.update(updates)
                mapped_rows.append(item)

            if dry_run:
                print(f"  [검증] {tbl:20s} — {len(mapped_rows):4d}건 변환 성공 (on_conflict={conflict_col})")
            else:
                # 100건씩 청크 업서트 (중복 실행해도 안전하게 병합)
                chunk_size = 100
                endpoint = f"{supabase_url}/rest/v1/{tbl}?on_conflict={urllib.parse.quote(conflict_col)}"
                for i in range(0, len(mapped_rows), chunk_size):
                    chunk = mapped_rows[i : i + chunk_size]
                    supabase_request(
                        endpoint,
                        supabase_key,
                        method="POST",
                        body=chunk,
                        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
                    )
                print(f"  [완료] {tbl:20s} — {len(mapped_rows):4d}건 UPSERT 성공")

            total_rows += len(mapped_rows)
            summary.append((tbl, len(mapped_rows)))

        if not dry_run:
            print("-" * 64)
            try:
                rpc_url = f"{supabase_url}/rest/v1/rpc/sync_car_log_sequences"
                supabase_request(rpc_url, supabase_key, method="POST", body={})
                print("  [OK] PostgreSQL ID 시퀀스 동기화 완료 (sync_car_log_sequences)")
            except Exception as exc:
                print(f"  [WARN] 시퀀스 동기화 RPC 호출 실패 (schema.sql 실행 여부 확인): {exc}")
    finally:
        conn.close()

    print("=" * 64)
    if dry_run:
        print(f"  DRY-RUN 완료: 총 {total_rows}건 검증됨 (실제 Supabase 전송 없음)")
    else:
        print(f"  이관 완료! 총 {total_rows}건이 Supabase 에 안전하게 반영되었습니다.")
        print("  (동일 스크립트를 다시 실행해도 중복 생성되지 않고 안전하게 갱신됩니다.)")
    print("=" * 64)


def main():
    parser = argparse.ArgumentParser(description="MX-5 차계부 SQLite -> Supabase 이관 스크립트")
    parser.add_argument("--db", default=find_default_db(), help="SQLite DB 경로 (기본: car_log.db)")
    parser.add_argument("--url", default="", help="Supabase Project URL (미지정 시 환경변수 또는 config.js 참조)")
    parser.add_argument("--key", default="", help="Supabase API Key (service_role 또는 anon key)")
    parser.add_argument(
        "--keep-old-lifespans",
        action="store_true",
        help="용인 서킷+짐카나 신규 수명을 덮어쓰지 않고 기존 SQLite 수명 값을 그대로 이관",
    )
    parser.add_argument("--dry-run", action="store_true", help="Supabase 전송 없이 로컬 변환/검증만 수행")
    args = parser.parse_args()

    cfg_url, cfg_key = load_config_js(os.path.join(BASE_DIR, "config.js"))
    sb_url = args.url or os.environ.get("SUPABASE_URL", "") or cfg_url
    sb_key = (
        args.key
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
        or os.environ.get("SUPABASE_ANON_KEY", "")
        or cfg_key
    )

    try:
        migrate(
            db_path=args.db,
            supabase_url=sb_url,
            supabase_key=sb_key,
            apply_new_lifespans=not args.keep_old_lifespans,
            dry_run=args.dry_run,
        )
    except Exception as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
