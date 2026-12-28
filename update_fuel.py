"""자동차 표시연비 API를 전부 받아 fuel.json으로 저장하는 스크립트.

인증키는 코드에 적지 않는다. GitHub Secrets의 DATA_GO_KR_KEY에서 읽는다.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_URL = os.environ.get(
    "FUEL_API_URL", "https://apis.data.go.kr/B553530/CAREFF/CAREFF_LIST")
OUT = Path("fuel.json")
ROWS = 100          # 한 번에 받을 건수
MAX_PAGES = 500     # 무한 반복 방지
MIN_RATIO = 0.8     # 지난번 건수의 80% 미만이면 비정상으로 보고 저장하지 않음


def stop(message):
    sys.exit(f"[중단] {message} (기존 fuel.json은 그대로 둡니다)")


def call(key, page):
    query = urllib.parse.urlencode({
        "serviceKey": key, "pageNo": page, "numOfRows": ROWS, "apiType": "json"})
    reason = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(f"{API_URL}?{query}", timeout=30) as res:
                text = res.read().decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            reason = f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}"
        except OSError as e:
            reason = f"연결 실패: {e}"
        time.sleep(3 * (attempt + 1))
    else:
        stop(f"{page}페이지 호출 실패. {reason}".replace(key, "***"))
    try:
        data = json.loads(text)
    except ValueError:
        stop(f"JSON이 아닌 응답: {text[:300]}".replace(key, "***"))
    return data.get("response", data)


def parse(data):
    header = data.get("header") or {}
    code = str(header.get("resultCode", "")).strip()
    if code and code.strip("0"):
        stop(f"API 오류 {code}: {header.get('resultMsg')}")
    body = data.get("body")
    if not isinstance(body, dict):
        stop(f"예상과 다른 응답 구조: {json.dumps(data, ensure_ascii=False)[:300]}")
    items = body.get("items") or []
    if isinstance(items, dict):
        items = items.get("item") or []
    if isinstance(items, dict):
        items = [items]
    return items, int(body.get("totalCount") or 0)


def main():
    # Encoding 키, Decoding 키 어느 쪽을 넣어도 동작하도록 맞춘다.
    key = urllib.parse.unquote(os.environ.get("DATA_GO_KR_KEY", "").strip())
    if not key:
        stop("DATA_GO_KR_KEY가 없습니다. GitHub Secrets를 확인하세요")

    cars, total = [], 0
    for page in range(1, MAX_PAGES + 1):
        items, total = parse(call(key, page))
        cars += items
        if not items or len(cars) >= total:
            break
        time.sleep(0.2)

    if not cars or len(cars) < total:
        stop(f"전체 {total}건 중 {len(cars)}건만 받았습니다")
    if OUT.exists():
        before = json.loads(OUT.read_text(encoding="utf-8")).get("count", 0)
        if len(cars) < before * MIN_RATIO:
            stop(f"건수가 {before}건에서 {len(cars)}건으로 급감했습니다")

    now = datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")
    OUT.write_text(json.dumps({
        "updated_at": now,
        "source": "한국에너지공단_자동차 표시연비 목록 조회 서비스",
        "count": len(cars),
        "items": cars,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장 완료: {len(cars)}건")
    print("항목 이름:", ", ".join(cars[0]))


if __name__ == "__main__":
    main()
