#!/usr/bin/env python3
"""Refresh the public light-novel catalogue from AniList's public GraphQL API."""
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "catalog.json"
ENDPOINT = "https://graphql.anilist.co"

QUERY = """
query ($page: Int) {
  Page(page: $page, perPage: 50) {
    pageInfo { hasNextPage }
    media(type: MANGA, format: NOVEL, isAdult: false, sort: UPDATED_AT_DESC) {
      id
      title { romaji english native }
      description(asHtml: false)
      startDate { year }
      volumes
      status
      countryOfOrigin
      format
      updatedAt
      siteUrl
      coverImage { extraLarge large }
      genres
      tags { name rank }
      staff(sort: RELEVANCE, perPage: 5) { edges { role node { name { full native } } } }
    }
  }
}
"""

def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()[:520]

def category(tags):
    t = " ".join(tags).lower()
    if any(x in t for x in ["school", "青春", "校园", "romance"]):
        return "青春校园"
    if any(x in t for x in ["isekai", "fantasy", "异世界", "奇幻", "adventure"]):
        return "异世界冒险"
    if any(x in t for x in ["mystery", "心理", "推理", "悬疑"]):
        return "心理悬疑"
    if any(x in t for x in ["slice of life", "治愈", "日常"]):
        return "治愈日常"
    return "科幻幻想"

def request_page(page):
    body = json.dumps({"query": QUERY, "variables": {"page": page}}).encode()
    req = urllib.request.Request(
        ENDPOINT, data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "QingYueShufang/1.0"}
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("errors"):
        raise RuntimeError(str(payload["errors"][:1]))
    return payload["data"]["Page"]

def main():
    items, seen = [], set()
    # Fetch up to 3 pages (150 entries) per daily run, sorted by update time.
    for page in range(1, 4):
        result = request_page(page)
        for m in result.get("media", []):
            mid = str(m.get("id", ""))
            title_obj = m.get("title") or {}
            title = title_obj.get("english") or title_obj.get("romaji") or title_obj.get("native")
            if not mid or mid in seen or not title:
                continue
            seen.add(mid)
            tags = list(m.get("genres") or [])
            tags += [x.get("name") for x in (m.get("tags") or []) if x.get("rank", 0) >= 40 and x.get("name")]
            staff = (m.get("staff") or {}).get("edges") or []
            author = next((e.get("node", {}).get("name", {}).get("full") for e in staff
                           if "story" in (e.get("role") or "").lower() or "original" in (e.get("role") or "").lower()), None)
            items.append({
                "id": "ani-" + mid,
                "title": title,
                "original": title_obj.get("native") or title_obj.get("romaji") or "",
                "author": author or "作者信息请查看来源",
                "year": (m.get("startDate") or {}).get("year"),
                "volumes": m.get("volumes"),
                "publicationStatus": m.get("status"),
                "countryOfOrigin": m.get("countryOfOrigin"),
                "format": m.get("format"),
                "updatedAt": m.get("updatedAt"),
                "category": category(tags),
                "tags": tags[:10],
                "desc": clean(m.get("description")) or "暂无简介，请查看公开书目来源。",
                "source": m.get("siteUrl") or "https://anilist.co/",
                "dataSource": "AniList（公开书目）",
                "cover": ((m.get("coverImage") or {}).get("extraLarge") or (m.get("coverImage") or {}).get("large")),
                "coverProvider": "AniList",
                "coverRecord": m.get("siteUrl"),
            })
        if not result.get("pageInfo", {}).get("hasNextPage"):
            break
        time.sleep(1.2)  # respect public API service limits
    items.sort(key=lambda x: (x.get("updatedAt") or 0), reverse=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "source": "AniList public GraphQL API",
        "count": len(items),
        "items": items
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {len(items)} public novel records.")

if __name__ == "__main__":
    main()
