#!/usr/bin/env python3
"""
Evergreen Preparedness Gear Guides Generator (5 Guides, 100% EleSurvivor).
Generates guides/<slug>.html with:
- Exact Grow by Mediavine script in <head>
- Article + FAQPage JSON-LD, Open Graph, Twitter Cards
- Comparison tables & buying rationale using verified EleSurvivor catalog (data/gear.json)
- Strict FTC disclosure + rel="sponsored noopener noreferrer" + full UTMs
- Beehiiv v3 newsletter signup embed + cross-links to /alerts.html and /alerts/<state>.html
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://mwnwire.live"
BEEHIIV_FORM_ID = "55e73051-3a73-4e9a-9d8b-5d00992606bf"
BEEHIIV_ATTR_SRC = "https://subscribe-forms.beehiiv.com/attribution.js"
# Disabled until site reaches 10,000 monthly sessions to optimize mobile speed and reduce banner fatigue.
GROW_SCRIPT = ""

# Verified 100% EleSurvivor product catalog (matches data/gear.json)
PRODUCTS = {
    "power1024": {
        "title": "Portable Power Station 1024Wh 1800W, Home & RV Backup",
        "tag": "WHOLE-HOME BACKUP",
        "price": "$429.00",
        "spec": "1024Wh LiFePO4 · 1800W AC",
        "power_wh": 1024,
        "best_for": "Fridges, routers, CPAP & medical gear during multi-day blackouts",
        "why": "1024Wh LiFePO4 1800W power station to run essentials, routers, and medical gear through long blackouts.",
        "img": "/assets/gear/portable-power-station-1024wh-1800w-home-rv-backup.webp",
        "base_url": "https://elesurvivor.com/products/portable-power-station-1024wh-1800w-home-rv-backup",
    },
    "auvely": {
        "title": "Auvely® Emergency Power Bank",
        "tag": "BACKUP POWER",
        "price": "$49.99",
        "best_for": "Phones, NOAA weather radios & LED emergency lights",
        "spec": "~100 Wh class · Compact USB reserve",
        "why": "Keeps smartphones, NOAA alert radios, and medical sensors online when grid lines fail for 24–72+ hours.",
        "img": "/assets/gear/auvely-emergency-power-bank.webp",
        "base_url": "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank",
    },
    "voltsafe": {
        "title": "VoltSafe 4-in-1 Jump Starter",
        "tag": "VEHICLE & POWER",
        "price": "$99.99",
        "best_for": "Dead car batteries, tire air, floodlight & USB power",
        "spec": "4-in-1 vehicle jump-start + ~80 Wh USB reserve",
        "why": "Starts dead vehicles in sub-zero freezes or hurricane evacuations while doubling as a high-output emergency USB battery and LED floodlight.",
        "img": "/assets/gear/voltsafe-4-in-1-jump-starter.webp",
        "base_url": "https://elesurvivor.com/products/voltsafe-4-in-1-jump-starter",
    },
    "stormstove": {
        "title": "Avero StormStove",
        "tag": "OFF-GRID COOKING",
        "price": "$59.99",
        "best_for": "Boiling drinking water & warming 72-hour meals outdoors",
        "spec": "Compact portable stove · Zero grid dependency",
        "why": "Boils safe drinking water during boil-water advisories and heats hot meals when electric ranges are dark.",
        "img": "/assets/gear/avero-stormstove.webp",
        "base_url": "https://elesurvivor.com/products/avero-stormstove",
    },
    "highcountry": {
        "title": "HIGHCOUNTRY COOK SYSTEM",
        "tag": "FAMILY MEAL SYSTEM",
        "price": "$199.00",
        "best_for": "Multi-day family meal prep & high-volume water boiling",
        "spec": "All-in-one family storm cooking system",
        "why": "Built for households of 2–6 people needing reliable hot meals and water purification during extended hurricane or winter blackouts.",
        "img": "/assets/gear/highcountry-cook-system.webp",
        "base_url": "https://elesurvivor.com/products/highcountry-cook-system",
    },
}

GUIDES = [
    {
        "slug": "best-72-hour-blackout-power-outage-kit",
        "kicker": "GRID & BLACKOUT READINESS",
        "title": "Best 72-Hour Blackout & Power Outage Kit (2026 U.S. Household Guide)",
        "seo_title": "Best 72-Hour Blackout & Power Outage Kit (2026) — MWN",
        "desc": "A practical, no-fluff 72-hour power outage kit covering backup phone power, vehicle recovery, and off-grid water boiling for U.S. grid blackouts.",
        "scenario": "grid_outage",
        "products": ["power1024", "auvely", "voltsafe", "stormstove"],
        "states": [("Texas", "texas"), ("California", "california"), ("Florida", "florida"), ("New York", "new-york")],
        "intro": "When rolling blackouts, summer heat domes, or severe storms knock out regional grids like ERCOT, CAISO, or PJM, the first 72 hours determine whether a household stays safe and informed or scrambles in the dark. This guide focuses strictly on high-impact essentials: communications power, vehicle mobility, and safe off-grid water boiling.",
        "sections": [
            ("1. Communications & Alert Power First", "Cell towers often stay on backup generators for 24–48 hours, but dead phones cut off NWS warnings and family check-ins. Aim for at least 100–250 Wh of portable USB reserve per adult, kept topped up at 80–100% before storm watches."),
            ("2. Safe Water Boiling & Off-Grid Meals", "Electric stoves and municipal water pressure can drop simultaneously during wide blackouts. Keep a compact outdoor stove (never operate fuel stoves indoors) so you can boil water for 1 full minute during boil-water advisories and prepare hot food."),
            ("3. Keep Your Vehicle Ready to Move", "Garage doors, gas station pumps, and battery chargers fail during outages. A dedicated 4-in-1 jump starter ensures you can start a stranded vehicle and adds a second layer of USB backup power and LED lighting."),
        ],
        "faqs": [
            ("How much backup power do I need for a 72-hour blackout?", "For phones, NOAA weather radios, and LED lights, a 2-adult household typically needs 450–650 Wh over 72 hours. Use our free offline 72-hour calculator on /alerts.html to size your exact household."),
            ("Can I use a camp or storm stove indoors during a blackout?", "No. Always operate fuel-burning stoves outdoors in a well-ventilated area to prevent carbon monoxide buildup."),
            ("How long does food stay safe in a closed refrigerator?", "According to FEMA and USDA guidance, an unopened refrigerator stays cold for about 4 hours and a full unopened freezer holds temperature for up to 48 hours."),
        ],
    },
    {
        "slug": "emergency-water-filtration-storage-guide",
        "kicker": "WATER & SANITATION",
        "title": "Emergency Water Filtration & Storage Guide (3-Day to 2-Week Plan)",
        "seo_title": "Emergency Water Filtration & Storage Guide (2026) — MWN",
        "desc": "How much emergency water U.S. households really need for blackouts, floods, and boil-water notices—plus how to boil and store water safely off-grid.",
        "scenario": "grid_outage",
        "products": ["stormstove", "highcountry", "auvely"],
        "states": [("Louisiana", "louisiana"), ("Texas", "texas"), ("Arizona", "arizona"), ("North Carolina", "north-carolina")],
        "intro": "Water is the fastest-depleting lifeline in any grid outage, flood, or main break. FEMA's baseline is 1 gallon per person per day for 72 hours, but extreme heatwaves, infants, nursing mothers, and pets quickly push real household demand to 1.5–2 gallons per person daily.",
        "sections": [
            ("1. Calculate Your Real 72-Hour & 14-Day Volume", "A family of 4 needs a minimum of 12 gallons for 72 hours (or 56 gallons for 2 weeks). Split storage across sealed commercial jugs, food-grade 5-gallon containers, and emergency bathtub liners filled before storm landfall."),
            ("2. Boil-Water Advisories: The Gold Standard", "When floodwaters or pressure drops trigger a municipal boil-water notice, bringing clear water to a rolling boil for 1 full minute (3 minutes above 6,500 ft) neutralizes bacteria, viruses, and protozoa—even if the electric grid is out."),
            ("3. Off-Grid Boiling Gear Matters", "If your kitchen has an electric range, a boil-water notice during a blackout becomes an immediate crisis. Pairing sealed water storage with an outdoor storm stove or family cook system closes that gap permanently."),
        ],
        "faqs": [
            ("How long can I store commercially bottled water?", "Unopened store-bought water can be rotated every 12 months when kept in a cool, dark place away from direct sunlight and fuel fumes."),
            ("How long should I boil water during a boil-water advisory?", "CDC guidelines recommend a full rolling boil for 1 minute (3 minutes at elevations above 6,500 feet), then letting it cool naturally in clean covered containers."),
            ("Do pets need separate emergency water?", "Yes—budget roughly 0.25 to 0.5 gallons per pet per day depending on size and ambient heat."),
        ],
    },
    {
        "slug": "solar-power-bank-emergency-charging-guide",
        "kicker": "OFF-GRID POWER",
        "title": "Emergency Power Bank & Off-Grid Charging Guide for Outages",
        "seo_title": "Emergency Power Bank & Off-Grid Charging Guide — MWN",
        "desc": "How to size portable emergency power banks and 4-in-1 jump starters so phones, NOAA radios, and emergency lights never go dark during U.S. outages.",
        "scenario": "grid_outage",
        "products": ["auvely", "voltsafe", "stormstove"],
        "states": [("California", "california"), ("Texas", "texas"), ("Michigan", "michigan"), ("Washington", "washington")],
        "intro": "You do not need a $2,000 whole-home generator to survive a 72-hour blackout safely. For most households, a layered portable battery setup—combining an everyday emergency power bank with a 4-in-1 vehicle jump starter—covers 95% of real-world communication and lighting needs at a fraction of the cost.",
        "sections": [
            ("1. Layer 1: Dedicated Phone & Radio Power Bank", "A modern smartphone battery holds roughly 15–18 Wh. Accounting for conversion losses, a 100 Wh-class emergency power bank delivers 4–5 full phone charges plus NOAA radio top-ups—enough to keep one adult connected for 3–5 days in low-power mode."),
            ("2. Layer 2: Vehicle Jump Starter as Dual-Purpose Reserve", "A 4-in-1 jump starter sits in your car or hallway closet ready to crank a dead battery in freezing weather, inflate a low tire before evacuation, and add another ~80 Wh of USB emergency output plus an LED work light."),
            ("3. Battery Care Habits That Prevent Failures", "Lithium batteries lose charge faster in sub-zero cold and degrade if stored empty. Check charge levels on the 1st of every season (Spring, Summer, Fall, Winter) and keep power banks inside an insulated interior room."),
        ],
        "faqs": [
            ("How many phone charges does a 100 Wh emergency power bank provide?", "After DC conversion efficiency (~75–80%), a 100 Wh power bank delivers roughly 4 to 5 full smartphone recharges."),
            ("Should I keep an emergency power bank in my car year-round?", "Extreme summer dashboard heat (140°F+) and sub-zero freezes shorten lithium battery life. Store primary phone power banks indoors and inspect trunk jump starters every quarter."),
            ("What uses the most battery during a blackout?", "Poor cell signal causes phones to boost radio power. Switching to Low Power Mode and downloading offline tools like MWN Alerts (/alerts.html) doubles standby life."),
        ],
    },
    {
        "slug": "hurricane-severe-storm-evacuation-go-bag-checklist",
        "kicker": "HURRICANE & STORM PREP",
        "title": "Hurricane & Severe Storm Evacuation Go-Bag Checklist (72-Hour Plan)",
        "seo_title": "72-Hour Hurricane Evacuation Go-Bag Checklist — MWN",
        "desc": "What to pack in a 72-hour hurricane evacuation go-bag: vehicle readiness, backup phone power, waterproof documents, and family storm cooking gear.",
        "scenario": "hurricane",
        "products": ["auvely", "voltsafe", "highcountry", "stormstove"],
        "states": [("Florida", "florida"), ("Louisiana", "louisiana"), ("North Carolina", "north-carolina"), ("South Carolina", "south-carolina")],
        "intro": "Coastal hurricanes and inland tropical storms often force a split-second choice: evacuate ahead of landfall or shelter through 3–7 days of flooded roads and downed transmission lines. A pre-packed 72-hour go-bag lets you leave in under 15 minutes without forgetting mission-critical gear.",
        "sections": [
            ("1. Evacuation Vehicle Readiness", "Highway gridlock and flooded shoulders punish neglected vehicles. Keep fuel tanks above half during hurricane season and carry a 4-in-1 jump starter with tire inflation and emergency floodlight in the trunk."),
            ("2. Waterproof Documents, Cash & Comms", "Pack driver's licenses, insurance policies, prescription lists, and small-bill cash inside a sealed waterproof pouch. Pair them with a fully charged emergency power bank so GPS navigation and NWS alerts stay live."),
            ("3. Post-Storm Water & Hot Meals", "Once the eye passes, boil-water advisories and multi-day utility restoration are common. A reliable outdoor cook system lets families boil water and prepare hot meals safely when restaurants and power lines are closed."),
        ],
        "faqs": [
            ("When should I finalize my hurricane go-bag?", "Stage your core bag at the start of Atlantic hurricane season (June 1) and top off water, fuel, and battery banks as soon as a Tropical Storm or Hurricane Watch is issued."),
            ("How much cash should I pack in a hurricane go-bag?", "Keep $100–$300 in small bills ($5s, $10s, $20s) because card terminals and ATMs frequently go offline after storm landfall."),
            ("How do I track live hurricane warnings offline?", "Open /alerts.html on your phone before the storm hits to cache your state's latest NWS alerts and use the 72-hour checklist with zero internet."),
        ],
    },
    {
        "slug": "winter-freeze-ice-storm-home-survival-kit",
        "kicker": "WINTER FREEZE & ICE STORMS",
        "title": "Winter Freeze & Ice Storm Home Survival Kit (Sub-Zero Blackout Guide)",
        "seo_title": "Winter Freeze & Ice Storm Home Survival Kit — MWN",
        "desc": "How to prepare your home and vehicle for sub-zero blizzards and ice-storm blackouts: cold-weather power, off-grid hot meals, and dead-battery recovery.",
        "scenario": "winter_freeze",
        "products": ["auvely", "stormstove", "voltsafe", "highcountry"],
        "states": [("Minnesota", "minnesota"), ("Michigan", "michigan"), ("New York", "new-york"), ("Texas", "texas")],
        "intro": "Ice storms and polar vortex freezes create a uniquely dangerous blackout: indoor temperatures can plunge below 45°F within 12–24 hours, pipes burst, and freezing cold drains car batteries overnight. Preparing a single warm-room plan with reliable power and hot-meal capability keeps your household safe until crews clear iced lines.",
        "sections": [
            ("1. Create One Insulated Warm Room", "Close off unused rooms, hang heavy blankets over doorways and windows, and gather sleeping bags and wool layers in one interior room to conserve body heat."),
            ("2. Hot Liquids & Safe Outdoor Boiling", "Warm water, soup, and tea dramatically improve morale and core warmth during freezing outages. Use a compact storm stove outdoors (never indoors) to boil water and heat 72-hour meals safely."),
            ("3. Cold-Weather Battery & Car Recovery", "Sub-zero temperatures can cut car battery cranking power by 40–50% and drain phones faster. Keep an emergency power bank inside your coat pocket or warm room, and keep a 4-in-1 jump starter ready for morning starts."),
        ],
        "faqs": [
            ("How do I prevent pipes from freezing during a winter blackout?", "Open under-sink cabinet doors, insulate exposed outdoor spigots ahead of the storm, and let interior faucets on exterior walls drip at a slow trickle."),
            ("Why do phones and car batteries die faster in freezing weather?", "Cold slows electrochemical reactions inside lithium-ion and lead-acid batteries, reducing available voltage and capacity by 30–50% until warmed."),
            ("Is it safe to run a camp stove or charcoal grill inside for heat?", "Never. Indoor combustion produces lethal carbon monoxide. Always cook outdoors in open air and rely on layered insulation indoors."),
        ],
    },
]


def _gear_img_dims(img_path: str) -> tuple[int, int]:
    """Read real pixel dimensions from local WebP gear assets to prevent CLS."""
    rel = str(img_path or "").lstrip("/")
    p = Path(rel)
    if not p.exists():
        p = Path(__file__).resolve().parents[1] / rel
    if p.exists():
        b = p.read_bytes()
        if len(b) >= 30 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            chunk = b[12:16]
            if chunk == b"VP8X":
                return (1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little"))
            if chunk == b"VP8 ":
                return (int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF)
            if chunk == b"VP8L":
                bits = int.from_bytes(b[21:25], "little")
                return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
    return (800, 600)


def esc(s: str) -> str:
    return html.escape(str(s or ""), quote=True)


def with_guide_utm(base_url: str, guide_slug: str, slot: str = "card") -> str:
    qs = urllib.parse.urlencode({
        "utm_source": "mwnwire",
        "utm_medium": "guide",
        "utm_campaign": guide_slug,
        "utm_content": slot,
    })
    return f"{base_url}?{qs}"


def _load_guides_content() -> dict:
    p = Path("data/guides_content.json")
    if not p.exists():
        p = Path(__file__).resolve().parents[1] / "data/guides_content.json"
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _load_guide_spoke_links(
    striking_links_path: Path = Path("data/striking_links.json"),
    news_path: Path = Path("data/news.json"),
    slugs_path: Path = Path("data/slugs.json"),
    articles_path: Path = Path("data/articles.json"),
) -> dict[str, list[dict]]:
    """Load boosted & indexed Readiness/GSC spoke article links keyed by guide slug."""
    by_guide: dict[str, list[dict]] = {g["slug"]: [] for g in GUIDES}
    seen_by_guide: dict[str, set[str]] = {g["slug"]: set() for g in GUIDES}

    def _read_json(p: Path, default):
        if not p.exists():
            return default
        try:
            return json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            return default

    news_obj = _read_json(news_path, {})
    slugs_map = _read_json(slugs_path, {})
    articles_map = _read_json(articles_path, {})
    striking_links = _read_json(striking_links_path, {})

    href_to_title: dict[str, str] = {}
    readiness_pool: list[dict] = []
    explicit_by_guide: dict[str, list[dict]] = {g["slug"]: [] for g in GUIDES}
    if isinstance(news_obj, dict) and isinstance(slugs_map, dict):
        for a in news_obj.get("articles") or []:
            if not isinstance(a, dict):
                continue
            u = str(a.get("url") or "")
            rel = str(slugs_map.get(u) or "").strip()
            if not rel or not rel.startswith("articles/"):
                continue
            href = "/" + rel.lstrip("/")
            rep = articles_map.get(u) if isinstance(articles_map, dict) else None
            if isinstance(rep, dict) and rep.get("noindex"):
                continue
            title = str(a.get("title") or "").strip()
            if not title:
                continue
            href_to_title[href] = title
            eg_meta = rep.get("evergreen_seo") if isinstance(rep, dict) else None
            if isinstance(eg_meta, dict):
                raw_hub = str(eg_meta.get("hub_target") or eg_meta.get("pillar_guide") or "").strip()
                if raw_hub.startswith("/guides/") and raw_hub.endswith(".html"):
                    g_key = Path(raw_hub).stem
                    if g_key in explicit_by_guide:
                        explicit_by_guide[g_key].append({"href": href, "title": title})
            if a.get("category") == "Readiness" or (isinstance(rep, dict) and (rep.get("evergreen_seo") or rep.get("niche_seo"))):
                readiness_pool.append({
                    "href": href,
                    "title": title,
                    "text": f"{title} {a.get('summary') or ''}".lower(),
                })

    for g_slug, items in explicit_by_guide.items():
        for it in items:
            if len(by_guide[g_slug]) >= 6:
                break
            if it["href"] not in seen_by_guide[g_slug]:
                by_guide[g_slug].append(it)
                seen_by_guide[g_slug].add(it["href"])

    if isinstance(striking_links, dict):
        guide_boosts = striking_links.get("guides") or {}
        if isinstance(guide_boosts, dict):
            for g_slug, items in guide_boosts.items():
                if g_slug not in by_guide or not isinstance(items, list):
                    continue
                for it in items:
                    if len(by_guide[g_slug]) >= 6:
                        break
                    if isinstance(it, dict):
                        href = "/" + str(it.get("href") or it.get("path") or "").strip().lstrip("/")
                        title = str(it.get("title") or href_to_title.get(href) or "").strip()
                    else:
                        href = "/" + str(it or "").strip().lstrip("/")
                        title = href_to_title.get(href, "")
                    if href and href != "/" and title and href not in seen_by_guide[g_slug]:
                        by_guide[g_slug].append({"href": href, "title": title})
                        seen_by_guide[g_slug].add(href)

    for g in GUIDES:
        g_slug = g["slug"]
        tokens = [t for t in re.findall(r"[a-z0-9]{3,}", f"{g['slug']} {g['title']} {g.get('scenario', '')}".lower()) if t not in {"best", "guide", "kit", "for", "and", "the", "with", "home"}]
        for item in readiness_pool:
            if len(by_guide[g_slug]) >= 6:
                break
            href = item["href"]
            if href in seen_by_guide[g_slug]:
                continue
            if any(tok in item["text"] for tok in tokens):
                by_guide[g_slug].append({"href": href, "title": item["title"]})
                seen_by_guide[g_slug].add(href)
    return by_guide


def _render_table(headers: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th style='padding:10px 8px;'>{esc(h)}</th>" for h in headers)
    trs = []
    for row in rows:
        tds = "".join(f"<td style='padding:10px 8px;border-bottom:1px solid #e5e7eb;vertical-align:top;'>{esc(c)}</td>" for c in row)
        trs.append(f"<tr>{tds}</tr>")
    return (
        "<div style='overflow-x:auto;margin-top:10px;'>"
        "<table style='width:100%;border-collapse:collapse;font-size:13.5px;line-height:1.5;'>"
        f"<thead><tr style='border-bottom:2px solid #cbd5e1;text-align:left;color:#475569;'>{th}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody>"
        "</table></div>"
    )


def build_guide_html(g: dict, now_iso: str, deep_content: dict | None = None, spoke_links: list[dict] | None = None) -> str:
    slug = g["slug"]
    canonical = f"{BASE_URL}/guides/{slug}.html"
    prods = [PRODUCTS[k] for k in g["products"][:4] if k in PRODUCTS]
    deep = deep_content if isinstance(deep_content, dict) else {}
    faqs = deep.get("faqs") or g["faqs"]

    # Comparison table rows (no outbound EleSurvivor links here to keep total links capped at 3-4/page)
    table_rows = []
    for idx, p in enumerate(prods):
        table_rows.append(
            f"<tr>"
            f"<td style='padding:10px 8px;border-bottom:1px solid #e5e7eb;'><strong>{esc(p['title'])}</strong><br><span style='font-size:12px;color:#6b7280;'>{esc(p['tag'])}</span></td>"
            f"<td style='padding:10px 8px;border-bottom:1px solid #e5e7eb;'>{esc(p['best_for'])}</td>"
            f"<td style='padding:10px 8px;border-bottom:1px solid #e5e7eb;'>{esc(p['spec'])}</td>"
            f"<td style='padding:10px 8px;border-bottom:1px solid #e5e7eb;'><strong>{esc(p['price'])}</strong></td>"
            f"<td style='padding:10px 8px;border-bottom:1px solid #e5e7eb;'><a class='gear-cta' href='#recommended-picks' style='white-space:nowrap;'>See Pick ↓</a></td>"
            f"</tr>"
        )

    # Product cards (3-4 EleSurvivor sponsored links total per guide page)
    cards_html = []
    for idx, p in enumerate(prods):
        href = with_guide_utm(p["base_url"], slug, f"card_{idx + 1}")
        pw, ph = _gear_img_dims(p["img"])
        top_badge = '<span style="display:inline-block;margin-left:6px;padding:1px 6px;border-radius:3px;background:#b80000;color:#fff;font-size:10px;font-weight:700;">EDITOR PICK</span>' if idx == 0 else ""
        cards_html.append(
            f'<article class="gear-card">'
            f'<img src="{esc(p["img"])}" alt="{esc(p["title"])}" width="{pw}" height="{ph}" loading="lazy" decoding="async" />'
            f'<div class="gear-body">'
            f'<div class="gear-tag">{esc(p["tag"])}{top_badge}</div>'
            f'<h3>{esc(p["title"])}</h3>'
            f'<p>{esc(p["why"])}</p>'
            f'<p style="font-size:12px;font-weight:600;color:#0f172a;margin-top:4px;">Best for: {esc(p["best_for"])}</p>'
            f'<div class="gear-foot">'
            f'<span class="gear-price">{esc(p["price"])}</span>'
            f'<a class="gear-cta" href="{esc(href)}" target="_blank" rel="sponsored noopener noreferrer">View on EleSurvivor ↗</a>'
            f'</div>'
            f'</div>'
            f'</article>'
        )

    raw_sections = deep.get("sections") or g["sections"]
    sec_blocks = []
    for sec in raw_sections:
        h = sec[0]
        paras_html = "".join(
            f'<p style="margin:0 0 10px;font-size:15px;line-height:1.7;color:#1f2937;">{esc(p_txt)}</p>'
            for p_txt in sec[1:] if str(p_txt).strip()
        )
        sec_blocks.append(f'<div style="margin-bottom:20px;"><h3 style="margin:0 0 8px;font-size:18px;color:#0f172a;">{esc(h)}</h3>{paras_html}</div>')
    sections_html = "".join(sec_blocks)

    sizing_html = ""
    if deep.get("sizing_headers") and deep.get("sizing_rows"):
        sizing_html = (
            f'<section class="tool-section">'
            f'<h2>{esc(deep.get("sizing_title") or "Technical Sizing Matrix")}</h2>'
            f'<p style="font-size:14.5px;line-height:1.65;color:#1f2937;margin-bottom:10px;">{esc(deep.get("sizing_intro") or "")}</p>'
            f'{_render_table(deep["sizing_headers"], deep["sizing_rows"])}'
            f'</section>'
        )

    benchmarks_html = ""
    if deep.get("benchmarks_headers") and deep.get("benchmarks_rows"):
        benchmarks_html = (
            f'<section class="tool-section">'
            f'<h2>{esc(deep.get("benchmarks_title") or "Multi-Brand U.S. Benchmark Comparison")}</h2>'
            f'<p style="font-size:14.5px;line-height:1.65;color:#1f2937;margin-bottom:10px;">{esc(deep.get("benchmarks_intro") or "")}</p>'
            f'{_render_table(deep["benchmarks_headers"], deep["benchmarks_rows"])}'
            f'</section>'
        )

    methodology_html = (
        f'<div style="background:#f8fafc;border:1px solid #cbd5e1;border-left:4px solid #b80000;border-radius:6px;padding:12px 14px;margin-bottom:18px;font-size:13px;line-height:1.55;color:#334155;">'
        f'<div><strong>Reviewed by <a href="/about.html#daniel-mercer" style="color:#0f172a;text-decoration:underline;">Daniel Mercer</a></strong> (Senior U.S. Grid &amp; Preparedness Editor) · Updated {esc(now_iso[:10])}</div>'
        f'<div style="margin-top:4px;"><strong>Review Methodology:</strong> {esc(deep.get("methodology") or "Evaluated against FEMA, CDC, NWS, USDA, and DOE/EIA readiness standards.")}</div>'
        f'<div style="margin-top:4px;"><strong>FTC Partner Disclosure:</strong> Product links in the Recommended Kit section go to commercial partner <strong>EleSurvivor</strong> (<code>rel="sponsored"</code>). MWN may earn a commission at no extra cost to you; third-party brand comparisons are independent.</div>'
        f'</div>'
    )

    faqs_html = "".join(
        f'<details style="border:1px solid #e5e7eb;border-radius:8px;padding:12px 14px;margin-bottom:10px;background:#fff;">'
        f'<summary style="font-weight:700;cursor:pointer;font-size:14.5px;">{esc(q)}</summary>'
        f'<p style="margin:8px 0 0;font-size:14px;line-height:1.6;color:#374151;">{esc(a)}</p>'
        f'</details>'
        for q, a in faqs
    )

    other_guides_html = "".join(
        f'<li><a href="/guides/{esc(og["slug"])}.html">{esc(og["title"])}</a></li>'
        for og in GUIDES if og["slug"] != slug
    )

    state_chips_html = "".join(
        f'<a class="tool-btn tool-btn-ghost" href="/alerts/{esc(st_slug)}.html">{esc(st_name)} Alerts →</a>'
        for st_name, st_slug in g["states"]
    )

    raw_hero_img = prods[0]["img"] if prods else "/assets/og-mwn-clean.png"
    hero_img_abs = raw_hero_img if raw_hero_img.startswith("https://") else f"{BASE_URL}{raw_hero_img}"

    ld_article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": g["title"],
        "description": g["desc"],
        "image": hero_img_abs,
        "datePublished": "2026-12-09T00:00:00+00:00",
        "dateModified": now_iso,
        "author": {
            "@type": "Person",
            "name": "Daniel Mercer",
            "jobTitle": "Senior U.S. Grid & Preparedness Editor",
            "url": f"{BASE_URL}/about.html#daniel-mercer",
            "worksFor": {"@type": "NewsMediaOrganization", "name": "Meridian World News (MWN)", "url": BASE_URL},
            "sameAs": [
                "https://www.youtube.com/@mwnwire",
                "https://bsky.app/profile/mwnwire.live",
                "https://t.me/mwnwire",
            ],
        },
        "publisher": {"@type": "NewsMediaOrganization", "name": "Meridian World News (MWN)", "url": BASE_URL},
        "mainEntityOfPage": canonical,
    }
    ld_faq = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faqs
        ],
    }

    spoke_section_html = ""
    if spoke_links:
        spoke_items = "".join(
            f'<li><a href="{esc(it["href"])}">{esc(it["title"])}</a></li>'
            for it in spoke_links[:6]
            if it.get("href") and it.get("title")
        )
        if spoke_items:
            spoke_section_html = (
                '<section class="tool-section" id="related-readiness-deep-dives" aria-label="Related Readiness Deep-Dives">'
                '<div style="font-size:11px;font-weight:800;letter-spacing:0.06em;color:#b80000;text-transform:uppercase;margin-bottom:4px;">Related Readiness Deep-Dives</div>'
                '<h2>Related U.S. Preparedness &amp; Field Reports</h2>'
                f'<ul style="margin:0;padding-left:20px;line-height:1.9;font-size:14.5px;">{spoke_items}</ul>'
                '</section>'
            )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="index, follow, max-image-preview:large" />
  <title>{esc(g.get("seo_title") or g["title"])}</title>
  <meta name="description" content="{esc(g["desc"])}" />
  <link rel="canonical" href="{esc(canonical)}" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <meta name="theme-color" content="#000000" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Meridian World News (MWN)" />
  <meta property="og:title" content="{esc(g["title"])}" />
  <meta property="og:description" content="{esc(g["desc"])}" />
  <meta property="og:url" content="{esc(canonical)}" />
  <meta property="og:image" content="{esc(hero_img_abs)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(g["title"])}" />
  <meta name="twitter:description" content="{esc(g["desc"])}" />
  <meta name="twitter:image" content="{esc(hero_img_abs)}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;0,6..72,700;1,6..72,400&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/styles.css" />
  <script src="/analytics.js" defer></script>
  <script src="/pwa.js?v=5" defer></script>
  {GROW_SCRIPT}
  <script type="application/ld+json">{json.dumps(ld_article, ensure_ascii=False)}</script>
  <script type="application/ld+json">{json.dumps(ld_faq, ensure_ascii=False)}</script>
</head>
<body>
  <header class="bbc-header">
    <div class="container header-top">
      <div class="header-left"></div>
      <a href="/" class="monogram" aria-label="MWN Home"><span>M</span><span>W</span><span>N</span></a>
      <div class="header-right"></div>
    </div>
    <nav class="bbc-nav" aria-label="Primary sections">
      <div class="container nav-scroll">
        <a class="nav-link nav-link-home" href="/">Home</a>
        <a class="nav-link" href="/?cat=US%20%26%20Canada">US &amp; Canada</a>
        <a class="nav-link" href="/?cat=Earth">Earth</a>
        <a class="nav-link" href="/?cat=Readiness">Readiness</a>
        <a class="nav-link nav-link-alerts" href="/alerts.html?scenario={esc(g['scenario'])}">Alerts &amp; Tool</a>
        <a class="nav-link active" href="/guides/best-72-hour-blackout-power-outage-kit.html">Gear Guides</a>
      </div>
    </nav>
  </header>

  <main class="container alerts-main">
    <nav aria-label="Breadcrumb" style="font-size:12.5px;color:#6b7280;margin-bottom:10px;">
      <a href="/" style="color:inherit;">Home</a> › <a href="/alerts.html" style="color:inherit;">Readiness &amp; Alerts</a> › <strong>Gear Guide</strong>
    </nav>

    <div class="alerts-hero">
      <div>
        <div style="font-size:11.5px;font-weight:800;letter-spacing:0.06em;color:#b80000;margin-bottom:6px;">{esc(g["kicker"])} · EVERGREEN BUYING GUIDE</div>
        <h1>{esc(g["title"])}</h1>
        <p>{esc(g["desc"])}</p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
        <a class="mwn-pwa-btn" href="/alerts.html?scenario={esc(g['scenario'])}" style="text-decoration:none;white-space:nowrap;">Calculate Your 72h Kit →</a>
        <button type="button" class="tool-btn" data-pwa-install-btn data-pwa-category="Readiness">Save Offline Tool</button>
      </div>
      <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
    </div>

    {methodology_html}

    <aside class="readiness-inline-cta" aria-label="72-Hour Readiness Action &amp; Offline Alerts">
      <div class="readiness-inline-cta-kicker">72-HOUR READINESS ACTION</div>
      <p>Save live NWS storm &amp; blackout alerts offline on your phone, or jump straight to our tested EleSurvivor kit picks below.</p>
      <div class="readiness-inline-cta-actions">
        <a class="readiness-inline-cta-btn" href="#recommended-picks">Jump to Recommended 72-Hour Gear ↓</a>
        <button type="button" class="readiness-inline-cta-pwa" data-pwa-install-btn data-pwa-category="Readiness" data-ga-event="pwa_install_click">Save Offline Alerts</button>
      </div>
      <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
    </aside>

    <section class="tool-section">
      <h2>Quick Comparison: Essential Kit Specifications</h2>
      <p style="font-size:14.5px;line-height:1.65;color:#1f2937;margin-bottom:14px;">{esc(g["intro"])}</p>
      <div style="overflow-x:auto;">
        <table style="width:100%;border-collapse:collapse;font-size:13.5px;">
          <thead>
            <tr style="border-bottom:2px solid #e5e7eb;text-align:left;color:#475569;">
              <th style="padding:10px 8px;">Gear Item</th>
              <th style="padding:10px 8px;">Best For</th>
              <th style="padding:10px 8px;">Key Role</th>
              <th style="padding:10px 8px;">Price</th>
              <th style="padding:10px 8px;">Details</th>
            </tr>
          </thead>
          <tbody>
            {"".join(table_rows)}
          </tbody>
        </table>
      </div>
    </section>

    {sizing_html}

    {benchmarks_html}

    <section class="tool-section" id="recommended-picks">
      <div class="strip-head" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
        <h2 style="margin:0;">Recommended Kit Breakdown</h2>
        <span style="font-size:11px;font-weight:700;color:#6b7280;letter-spacing:0.04em;">PARTNER · ELESURVIVOR</span>
      </div>
      <div class="gear-grid">
        {"".join(cards_html)}
      </div>
    </section>

    <section class="tool-section">
      <h2>How to Build &amp; Maintain This Kit</h2>
      <div style="margin-top:12px;">
        {sections_html}
      </div>
      <div style="margin-top:14px;">
        <a class="mwn-pwa-btn" href="/alerts.html?scenario={esc(g['scenario'])}" style="text-decoration:none;display:inline-block;">Run Offline 72-Hour Calculator &amp; Checklist →</a>
      </div>
    </section>

    <section class="tool-section">
      <h2>Frequently Asked Questions</h2>
      <div style="margin-top:12px;">
        {faqs_html}
      </div>
    </section>

    <section class="tool-section" id="mwn-newsletter-box" data-nl-placement="gear_guide" data-nl-category="Readiness" aria-label="Daily U.S. Storm &amp; Grid Briefing Signup">
      <h2>Get Free Daily U.S. Storm &amp; Grid Readiness Briefings</h2>
      <p class="alert-meta" style="margin-bottom:12px;">Receive our 7:00 AM Eastern severe weather &amp; blackout readiness briefing straight to your inbox.</p>
      <script async src="https://subscribe-forms.beehiiv.com/v3/loader.js" data-beehiiv-form="{BEEHIIV_FORM_ID}"></script>
      <script async src="{BEEHIIV_ATTR_SRC}"></script>
    </section>

    {spoke_section_html}

    <section class="tool-section">
      <h2>Live State Weather Alerts &amp; More Gear Guides</h2>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 16px;">
        {state_chips_html}
        <a class="tool-btn" href="/alerts.html">All 50 States + ZIP Lookup →</a>
      </div>
      <ul style="margin:0;padding-left:20px;line-height:1.9;font-size:14.5px;">
        {other_guides_html}
      </ul>
    </section>
  </main>

  <footer class="bbc-footer">
    <div class="container">
      <div class="footer-brand-row">
        <div class="monogram monogram-sm"><span>M</span><span>W</span><span>N</span></div>
        <div class="footer-nav">
          <a href="/">Home</a>
          <a href="/alerts.html">Alerts &amp; Tool</a>
          <a href="/guides/best-72-hour-blackout-power-outage-kit.html">Gear Guides</a>
          <a href="/about.html">About MWN</a>
          <a href="/privacy.html">Privacy</a>
          <a href="/sitemap.xml">Sitemap</a>
        </div>
      </div>
      <p class="footer-legal"><strong>Meridian World News (MWN)</strong> — Independent U.S. news, live NWS alerts, and household emergency readiness guides.</p>
    </div>
  </footer>
  <script src="/newsletter.js?v=7" defer></script>
</body>
</html>
"""


def main():
    out_dir = Path("guides")
    out_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    content_map = _load_guides_content()
    spoke_map = _load_guide_spoke_links()
    for g in GUIDES:
        (out_dir / f"{g['slug']}.html").write_text(
            build_guide_html(g, now_iso, deep_content=content_map.get(g["slug"]), spoke_links=spoke_map.get(g["slug"])),
            encoding="utf-8",
        )
    print(f"Built {len(GUIDES)} evergreen gear guide pages in {out_dir}/ (1,800-2,500w Pillar Reviews + capped EleSurvivor CTAs).")


if __name__ == "__main__":
    main()
