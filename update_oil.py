"""오피넷에서 서울의 한 달 치 일평균 유가를 받아 월평균을 oil-price.json에 저장한다.

인증키는 코드에 적지 않는다. GitHub Secrets의 OPINET_KEY에서 읽는다.
"""
import calendar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_URL = os.environ.get(
    "OIL_API_URL", "https://www.opinet.co.kr/api/dateAreaAvgRecentPrice.do")
OUT = Path("oil-price.json")
AREA = "01"  # 서울
PRODUCTS = {"B027": "휘발유", "B034": "고급휘발유", "D047": "경유", "K015": "LPG"}


def stop(message):
    sys.exit(f"[중단] {message} (기존 oil-price.json은 그대로 둡니다)")


def call(key, date):
    """date까지의 7일치 서울 일평균 가격을 받는다."""
    query = urllib.parse.urlencode(
        {"code": key, "out": "json", "area": AREA, "date": date})
    request = urllib.request.Request(
        f"{API_URL}?{query}", headers={"User-Agent": "seoul-oil-price-updater/1.0"})
    reason = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as res:
                text = res.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            reason = f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}"
        except OSError as e:
            reason = f"연결 실패: {e}"
        time.sleep(3 * (attempt + 1))
    else:
        stop(f"{date} 호출 실패. {reason}".replace(key, "***"))
    try:
        rows = json.loads(text)["RESULT"]["OIL"]
    except (ValueError, KeyError, TypeError):
        stop(f"예상과 다른 응답: {text[:300]}".replace(key, "***"))
    if not rows:
        stop(f"{date} 결과가 비어 있습니다. 인증키가 맞는지 확인하세요")
    return rows


def main():
    key = os.environ.get("OPINET_KEY", "").strip()
    if not key:
        stop("OPINET_KEY가 없습니다. GitHub Secrets를 확인하세요")

    now = datetime.now(timezone(timedelta(hours=9)))
    last_month = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    month = os.environ.get("TARGET_MONTH", "").strip() or last_month
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month) or month > last_month:
        stop(f"'{month}'은 쓸 수 없습니다. {last_month} 이전 달을 2026-11처럼 입력하세요")

    prefix = month.replace("-", "")
    days = calendar.monthrange(int(month[:4]), int(month[5:]))[1]
    prices = {code: {} for code in PRODUCTS}  # 제품별 {날짜: 가격}. 겹친 날짜는 한 번만 남는다.
    for day in sorted({7, 14, 21, 28, days}):
        for row in call(key, f"{prefix}{day:02d}"):
            date = str(row["DATE"]).replace("-", "")
            code = row["PRODCD"]
            if str(row["AREA_CD"]) != AREA:
                stop(f"서울이 아닌 지역이 왔습니다: {row}")
            if code in prices and date.startswith(prefix) and float(row["PRICE"]) > 0:
                prices[code][date] = float(row["PRICE"])
        time.sleep(0.3)

    for code, name in PRODUCTS.items():
        if len(prices[code]) != days:
            stop(f"{month} {name} 가격이 {days}일 중 {len(prices[code])}일치만 있습니다")

    result = {name: round(sum(prices[c].values()) / days, 2)
              for c, name in PRODUCTS.items()}
    months = {}
    if OUT.exists():
        months = json.loads(OUT.read_text(encoding="utf-8"))["months"]
    months[month] = {**result, "days": days}
    months = dict(sorted(months.items(), reverse=True))
    OUT.write_text(json.dumps({
        "updated_at": now.isoformat(timespec="seconds"),
        "source": "한국석유공사 오피넷, 서울 일일 평균가격의 월 산술평균",
        "region": "서울",
        "unit": "원/L",
        "latest": next(iter(months)),
        "months": months,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장 완료: {month} 서울 평균 ({days}일)")
    for name, price in result.items():
        print(f"  {name}: {price:,.2f}원/L")


if __name__ == "__main__":
    main()
