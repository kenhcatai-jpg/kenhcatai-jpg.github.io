#!/usr/bin/env python3
"""
Static 51 U.S. State & DC Weather Alert + Grid Readiness Landing Page Generator.
Generates alerts/<state-slug>.html for all 50 U.S. states + District of Columbia with:
- Exact Grow by Mediavine script in <head>
- Unique state-tailored metadata, WebPage + FAQPage JSON-LD
- Live NWS active alerts fetch (api.weather.gov/alerts/active?area=<XX>) with offline fallback
- Deep link into /alerts.html?state=<XX>&scenario=<scenario>
- Beehiiv v3 newsletter signup embed
- 100% EleSurvivor contextual gear recommendations (rel="sponsored noopener noreferrer" + UTMs)
- Neighboring state & Evergreen Gear Guide cross-links
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://mwnwire.live"
BEEHIIV_FORM_ID = "55e73051-3a73-4e9a-9d8b-5d00992606bf"
BEEHIIV_ATTR_SRC = "https://subscribe-forms.beehiiv.com/attribution.js"
# Disabled until site reaches 10,000 monthly sessions to optimize mobile speed and reduce banner fatigue.
GROW_SCRIPT = ""

# (code, name, slug, grid_operator, primary_scenario, hazards, prep_tip, neighbors)
STATES_DATA = [
    ("AL", "Alabama", "alabama", "SERC / Alabama Power", "hurricane", "Tornadoes, Gulf hurricanes, and severe summer thunderstorms", "Stage a storm-shelter go-bag and backup phone power before spring Dixie Alley tornado outbreaks.", ["FL", "GA", "MS", "TN"]),
    ("AK", "Alaska", "alaska", "Railbelt / Isolated Grids", "winter_freeze", "Sub-zero blizzards, ice storms, and seismic outages", "Keep 72+ hours of cold-weather heating layers, battery reserves, and off-grid water boiling capability.", ["WA", "OR", "HI", "MT"]),
    ("AZ", "Arizona", "arizona", "WECC / APS & SRP", "grid_outage", "Extreme 110°F+ heatwaves, monsoon windstorms, and peak-load blackouts", "Store extra drinking water (2 gal/person/day in extreme heat) and keep cooling & phone power ready.", ["CA", "NV", "NM", "UT"]),
    ("AR", "Arkansas", "arkansas", "MISO / SPP", "grid_outage", "Tornadoes, ice storms, and flash flooding", "Maintain NOAA weather radio alerts overnight during severe storm watches and keep backup power charged.", ["LA", "MO", "MS", "OK", "TN", "TX"]),
    ("CA", "California", "california", "CAISO (PG&E, SCE, SDG&E)", "grid_outage", "Wildfires, Public Safety Power Shutoffs (PSPS), atmospheric rivers, and earthquakes", "Prepare for multi-day PSPS shutoffs with portable USB backup power, N95 smoke masks, and offline checklists.", ["AZ", "NV", "OR", "WA"]),
    ("CO", "Colorado", "colorado", "WECC / Xcel Energy", "winter_freeze", "Heavy Front Range blizzards, high-wind power shutoffs, and mountain wildfires", "Keep vehicle jump-start reserves and off-grid meal boiling gear ready for sudden spring/winter snowstorms.", ["KS", "NE", "NM", "OK", "UT", "WY"]),
    ("CT", "Connecticut", "connecticut", "ISO New England (ISO-NE)", "winter_freeze", "Nor'easters, coastal storm surges, and ice-laden tree line outages", "Charge backup power banks before coastal wind advisories and protect pipes during sub-freezing blackouts.", ["MA", "NY", "RI", "NJ"]),
    ("DE", "Delaware", "delaware", "PJM Interconnection", "hurricane", "Atlantic coastal flooding, tropical storms, and winter wind outages", "Pack waterproof document pouches and maintain 72-hour drinking water ahead of coastal flood warnings.", ["MD", "NJ", "PA", "VA"]),
    ("DC", "District of Columbia", "district-of-columbia", "PJM / Pepco", "grid_outage", "Summer heat-grid strain, severe derecho storms, and winter ice events", "Keep apartment-friendly compact battery backups and no-cook 72-hour meals on hand for urban outages.", ["MD", "VA", "DE", "PA"]),
    ("FL", "Florida", "florida", "FRCC / FPL & Duke Energy", "hurricane", "Major Atlantic & Gulf hurricanes, storm surge, and multi-day grid blackouts", "Stock 3–5 days of water, fill evacuation fuel tanks early, and keep phone + vehicle jump-start batteries at 100%.", ["AL", "GA", "SC", "LA"]),
    ("GA", "Georgia", "georgia", "SERC / Georgia Power", "hurricane", "Inland hurricane winds, severe thunderstorms, and occasional winter ice", "Prepare for tree-downed distribution outages with charged power banks and safe outdoor boiling gear.", ["AL", "FL", "NC", "SC", "TN"]),
    ("HI", "Hawaii", "hawaii", "Hawaiian Electric (Isolated Island Grids)", "hurricane", "Pacific tropical cyclones, high-wind wildfire risk, and tsunami advisories", "Keep 72-hour island self-sufficiency supplies including potable water, battery power, and evacuation kits.", ["CA", "AK", "WA", "OR"]),
    ("ID", "Idaho", "idaho", "WECC / Idaho Power", "winter_freeze", "Mountain winter storms, wildfire smoke, and rural line outages", "Store winter vehicle recovery power and off-grid water boiling stoves for remote cold snaps.", ["MT", "NV", "OR", "UT", "WA", "WY"]),
    ("IL", "Illinois", "illinois", "PJM / MISO (ComEd & Ameren)", "winter_freeze", "Lake-effect blizzards, polar vortex freezes, and Midwest derechos", "Keep multi-day phone power and thermal layering ready for sub-zero windchill outages.", ["IN", "IA", "KY", "MO", "WI"]),
    ("IN", "Indiana", "indiana", "MISO / PJM", "winter_freeze", "Tornado outbreaks, ice storms, and severe thunderstorm wind damage", "Stage basement shelter supplies, backup flashlights, and charged power banks ahead of severe watches.", ["IL", "KY", "MI", "OH"]),
    ("IA", "Iowa", "iowa", "MISO / MidAmerican", "winter_freeze", "Derechos, blizzards, and spring tornado outbreaks", "Protect household communications and vehicle batteries during extreme winter cold snaps.", ["IL", "MN", "MO", "NE", "SD", "WI"]),
    ("KS", "Kansas", "kansas", "SPP (Evergy)", "grid_outage", "Severe tornadoes, hailstorms, high winds, and winter ice storms", "Monitor live NWS severe warnings continuously and keep portable battery reserves in your storm shelter.", ["CO", "MO", "NE", "OK"]),
    ("KY", "Kentucky", "kentucky", "SERC / PJM / TVA", "grid_outage", "Severe tornadoes, flash flooding, and damaging ice storms", "Keep 72-hour clean drinking water and off-grid boiling gear ready in case flood advisories trigger boil-water notices.", ["IL", "IN", "MO", "OH", "TN", "VA", "WV"]),
    ("LA", "Louisiana", "louisiana", "MISO / Entergy", "hurricane", "Gulf hurricanes, coastal storm surge, and prolonged humid blackouts", "Store extra water for post-storm heat, keep vehicle jump-starters ready for evacuation, and charge backup batteries early.", ["AR", "MS", "TX", "FL"]),
    ("ME", "Maine", "maine", "ISO New England (ISO-NE)", "winter_freeze", "Heavy ice storms, coastal nor'easters, and rural multi-day power outages", "Maintain extended cold-weather power reserves, storm stoves, and vehicle jump-start readiness.", ["NH", "MA", "VT", "NY"]),
    ("MD", "Maryland", "maryland", "PJM (BGE & Pepco)", "grid_outage", "Chesapeake coastal storms, summer heat-grid stress, and winter ice", "Keep 72-hour water, phone backup power, and surge-protected electronics before storm fronts arrive.", ["DC", "DE", "PA", "VA", "WV"]),
    ("MA", "Massachusetts", "massachusetts", "ISO New England (ISO-NE)", "winter_freeze", "Nor'easters, coastal blizzard surges, and heavy wet snow line breaks", "Charge portable power banks and insulate pipes ahead of winter storm warnings.", ["CT", "NH", "NY", "RI", "VT"]),
    ("MI", "Michigan", "michigan", "MISO (DTE & Consumers Energy)", "winter_freeze", "Lake-effect snowstorms, freezing rain ice outages, and summer windstorms", "Keep backup phone power, cold-weather vehicle jump-starters, and safe outdoor boiling gear on standby.", ["IN", "OH", "WI", "IL"]),
    ("MN", "Minnesota", "minnesota", "MISO (Xcel Energy)", "winter_freeze", "Arctic polar vortex freezes, heavy blizzards, and summer severe storms", "Prepare cold-weather battery reserves (cold drains lithium faster) and 72-hour thermal shelter supplies.", ["IA", "ND", "SD", "WI"]),
    ("MS", "Mississippi", "mississippi", "SERC / MISO / TVA", "hurricane", "Gulf hurricanes, Dixie Alley tornadoes, and severe heat-humidity outages", "Stage storm-shelter power banks, potable water, and evacuation vehicle gear ahead of severe outlooks.", ["AL", "AR", "LA", "TN"]),
    ("MO", "Missouri", "missouri", "MISO / SPP (Ameren & Evergy)", "grid_outage", "Severe tornadoes, Midwest ice storms, and river flooding", "Keep live NWS alerts accessible offline and maintain 72-hour food, water, and USB backup power.", ["AR", "IL", "IA", "KS", "KY", "NE", "OK", "TN"]),
    ("MT", "Montana", "montana", "WECC / NorthWestern Energy", "winter_freeze", "Extreme sub-zero winter blizzards, high winds, and summer wildfire smoke", "Store vehicle jump-start packs and off-grid hot-meal stoves for long rural power restoration windows.", ["ID", "ND", "SD", "WY"]),
    ("NE", "Nebraska", "nebraska", "SPP (OPPD & NPPD)", "winter_freeze", "Plains blizzards, severe tornadoes, and high-wind power outages", "Keep 72-hour storm-shelter water, battery backups, and cold-weather vehicle starters ready.", ["CO", "IA", "KS", "MO", "SD", "WY"]),
    ("NV", "Nevada", "nevada", "WECC (NV Energy)", "grid_outage", "Extreme desert heatwaves, wildfire smoke, and Sierra winter storms", "Store extra hydration water and portable USB backup power for peak-summer grid stress events.", ["AZ", "CA", "ID", "OR", "UT"]),
    ("NH", "New Hampshire", "new-hampshire", "ISO New England (ISO-NE)", "winter_freeze", "Heavy wet snowstorms, freezing rain, and rural wooded outages", "Keep off-grid boiling gear, thermal blankets, and vehicle jump-starters charged all winter.", ["ME", "MA", "VT", "NY"]),
    ("NJ", "New Jersey", "new-jersey", "PJM (PSE&G & JCP&L)", "hurricane", "Coastal nor'easters, tropical storm flooding, and summer grid peaks", "Prepare waterproof go-bags, backup phone batteries, and 72-hour potable water for coastal advisories.", ["DE", "NY", "PA", "CT"]),
    ("NM", "New Mexico", "new-mexico", "WECC / SPP (PNM)", "grid_outage", "Wildfires, high-wind dust storms, flash flooding, and extreme heat", "Keep N95 air protection, extra drinking water, and portable power reserves ready during Red Flag warnings.", ["AZ", "CO", "OK", "TX", "UT"]),
    ("NY", "New York", "new-york", "NYISO (ConEd & National Grid)", "winter_freeze", "Lake-effect blizzards, coastal hurricanes, and summer urban grid strain", "Keep apartment or home 72-hour battery backups, flashlights, and offline alert checklists ready.", ["CT", "MA", "NJ", "PA", "VT"]),
    ("NC", "North Carolina", "north-carolina", "SERC (Duke Energy)", "hurricane", "Atlantic hurricanes, mountain flash flooding, and winter ice storms", "Prepare for multi-day coastal or mountain outages with potable water, power banks, and off-grid stoves.", ["GA", "SC", "TN", "VA"]),
    ("ND", "North Dakota", "north-dakota", "MISO / SPP", "winter_freeze", "Severe prairie blizzards, extreme windchills, and spring river flooding", "Maintain high-capacity cold-weather vehicle jump-starters and 72-hour indoor thermal supplies.", ["MN", "MT", "SD", "NE"]),
    ("OH", "Ohio", "ohio", "PJM (AEP & FirstEnergy)", "winter_freeze", "Severe thunderstorms, tornadoes, lake-effect snow, and ice outages", "Keep charged power banks, NOAA alert access, and 72-hour household water on hand.", ["IN", "KY", "MI", "PA", "WV"]),
    ("OK", "Oklahoma", "oklahoma", "SPP (OG&E & PSO)", "grid_outage", "Tornado Alley outbreaks, severe hail, ice storms, and summer heatwaves", "Stage a storm-shelter kit with backup phone power, flashlights, and 72-hour drinking water.", ["AR", "CO", "KS", "MO", "NM", "TX"]),
    ("OR", "Oregon", "oregon", "WECC (PGE & Pacific Power)", "winter_freeze", "Winter ice storms, wildfire smoke/shutoffs, and Cascadia seismic readiness", "Keep 72-hour water, portable USB backup power, and safe outdoor boiling gear ready year-round.", ["CA", "ID", "NV", "WA"]),
    ("PA", "Pennsylvania", "pennsylvania", "PJM (PECO, PPL & Duquesne)", "winter_freeze", "Ice storms, heavy snow, flash flooding, and summer severe thunderstorms", "Charge backup batteries ahead of winter storm watches and keep vehicle jump-starters in your trunk.", ["DE", "MD", "NJ", "NY", "OH", "WV"]),
    ("RI", "Rhode Island", "rhode-island", "ISO New England (ISO-NE)", "hurricane", "Coastal nor'easters, tropical storms, and high-wind outages", "Keep 72-hour drinking water, flashlights, and portable phone power ready before coastal storm warnings.", ["CT", "MA", "NY", "NJ"]),
    ("SC", "South Carolina", "south-carolina", "SERC (Duke Energy & Dominion)", "hurricane", "Atlantic hurricanes, coastal surge, severe thunderstorms, and rare ice storms", "Fill evacuation fuel tanks early and pack waterproof documents plus 72-hour power and water reserves.", ["GA", "NC", "FL", "VA"]),
    ("SD", "South Dakota", "south-dakota", "SPP / MISO", "winter_freeze", "Severe plains blizzards, freezing rain, and summer severe thunderstorms", "Keep cold-weather vehicle jump-starters and off-grid hot-meal stoves ready for winter travel or outages.", ["IA", "MN", "MT", "NE", "ND", "WY"]),
    ("TN", "Tennessee", "tennessee", "TVA / SERC", "grid_outage", "Severe tornadoes, flash flooding, ice storms, and summer heat-grid load", "Keep overnight NWS alert monitoring active and maintain 72-hour potable water and backup USB power.", ["AL", "AR", "GA", "KY", "MS", "MO", "NC", "VA"]),
    ("TX", "Texas", "texas", "ERCOT / SPP / MISO", "grid_outage", "ERCOT grid stress during 100°F+ heatwaves & winter freezes, Gulf hurricanes, and tornadoes", "Prepare for both summer rolling blackouts and winter freezes with 72-hour water, phone backup power, and off-grid cooking.", ["AR", "LA", "NM", "OK"]),
    ("UT", "Utah", "utah", "WECC (Rocky Mountain Power)", "winter_freeze", "Heavy mountain snowstorms, wildfire smoke, extreme heat, and seismic risk", "Store 72-hour potable water, backup USB power, and cold-weather vehicle jump-start gear.", ["AZ", "CO", "ID", "NV", "NM", "WY"]),
    ("VT", "Vermont", "vermont", "ISO New England (ISO-NE)", "winter_freeze", "Heavy wet snow, ice storms, and valley flash flooding", "Keep off-grid boiling stoves, thermal layers, and portable battery reserves ready for rural outages.", ["MA", "NH", "NY", "ME"]),
    ("VA", "Virginia", "virginia", "PJM (Dominion Energy)", "hurricane", "Atlantic hurricanes, derecho windstorms, and winter ice outages", "Charge portable power banks and stock 72-hour drinking water before tropical or winter storm watches.", ["DC", "KY", "MD", "NC", "TN", "WV"]),
    ("WA", "Washington", "washington", "WECC (PSE & Seattle City Light)", "winter_freeze", "Pacific windstorms, atmospheric river flooding, wildfire smoke, and seismic readiness", "Prepare 72-hour water, backup USB batteries, and safe outdoor boiling gear for windstorm blackouts.", ["ID", "OR", "CA", "AK"]),
    ("WV", "West Virginia", "west-virginia", "PJM (Appalachian Power & Mon Power)", "winter_freeze", "Appalachian ice storms, flash flooding, and rural mountain power outages", "Maintain off-grid meal boiling capability, potable water, and vehicle jump-start reserves.", ["KY", "MD", "OH", "PA", "VA"]),
    ("WI", "Wisconsin", "wisconsin", "MISO (We Energies & Alliant)", "winter_freeze", "Sub-zero blizzards, freezing rain, and severe summer windstorms", "Keep cold-weather battery backups, insulated water storage, and vehicle jump-starters charged.", ["IL", "IA", "MI", "MN"]),
    ("WY", "Wyoming", "wyoming", "WECC (Rocky Mountain Power)", "winter_freeze", "Extreme high-wind blizzards, sub-zero freezes, and rural highway closures", "Carry vehicle jump-start power and maintain 72-hour cold-weather shelter & boiling gear at home.", ["CO", "ID", "MT", "NE", "SD", "UT"]),
]

STATE_BY_CODE = {row[0]: row for row in STATES_DATA}

# NYT Live Tracker minimalist 12x8 U.S. tile-grid coordinates (50 states + DC)
US_MAP_TILES = [
    ("AK", 0, 0), ("ME", 11, 0),
    ("VT", 10, 1), ("NH", 11, 1),
    ("WA", 1, 2), ("ID", 2, 2), ("MT", 3, 2), ("ND", 4, 2), ("MN", 5, 2), ("WI", 6, 2), ("MI", 7, 2), ("NY", 9, 2), ("MA", 10, 2), ("RI", 11, 2),
    ("OR", 1, 3), ("NV", 2, 3), ("WY", 3, 3), ("SD", 4, 3), ("IA", 5, 3), ("IL", 6, 3), ("IN", 7, 3), ("OH", 8, 3), ("PA", 9, 3), ("NJ", 10, 3), ("CT", 11, 3),
    ("CA", 1, 4), ("UT", 2, 4), ("CO", 3, 4), ("NE", 4, 4), ("MO", 5, 4), ("KY", 6, 4), ("WV", 7, 4), ("VA", 8, 4), ("MD", 9, 4), ("DE", 10, 4), ("DC", 11, 4),
    ("AZ", 2, 5), ("NM", 3, 5), ("KS", 4, 5), ("AR", 5, 5), ("TN", 6, 5), ("NC", 7, 5), ("SC", 8, 5),
    ("OK", 4, 6), ("LA", 5, 6), ("MS", 6, 6), ("AL", 7, 6), ("GA", 8, 6),
    ("HI", 0, 7), ("TX", 4, 7), ("FL", 8, 7),
]

STATE_HERO_STYLE = """<style>
.state-hero-nyt{display:grid;grid-template-columns:minmax(0,1fr) 316px;gap:22px;align-items:center;background:#fff;border:1px solid #e5e7eb;border-top:3px solid #B80000;border-radius:6px;padding:22px 24px;margin:0 0 22px}
.state-hero-copy{min-width:0}
.live-kicker{display:inline-flex;align-items:center;gap:7px;font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#B80000;margin-bottom:8px}
.live-dot{width:8px;height:8px;border-radius:50%;background:#B80000;box-shadow:0 0 0 3px rgba(184,0,0,.18);display:inline-block}
.state-hero-nyt h1{font-family:"Newsreader",Georgia,serif;font-size:clamp(1.55rem,2.5vw,2.15rem);line-height:1.15;margin:0 0 10px;color:#111827;letter-spacing:-.01em}
.state-hero-nyt p{margin:0 0 16px;color:#4b5563;font-size:14.5px;line-height:1.55}
.state-hero-actions{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.state-grid-pill{font-size:12px;font-weight:600;color:#374151;background:#f3f4f6;border:1px solid #e5e7eb;border-radius:4px;padding:6px 10px}
.state-map-panel{background:#f9fafb;border:1px solid #e5e7eb;border-radius:6px;padding:10px 12px 8px}
.state-map-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;font-size:10.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#6b7280}
.state-map-badge{background:#B80000;color:#fff;padding:1px 6px;border-radius:3px;font-size:10.5px;font-weight:800;letter-spacing:.04em}
.us-map-svg{width:100%;height:auto;display:block}
.us-map-svg a.us-tile{cursor:pointer;text-decoration:none;outline:none}
.us-map-svg a.us-tile rect{transition:fill .15s ease,stroke .15s ease}
.us-map-svg a.us-tile:not(.is-active):hover rect,.us-map-svg a.us-tile:not(.is-active):focus-visible rect{fill:#D1D5DB;stroke:#64748B;stroke-width:1.2}
.us-map-svg a.us-tile:not(.is-active):hover text,.us-map-svg a.us-tile:not(.is-active):focus-visible text{fill:#111827}
.us-map-svg a.us-tile.is-active:hover rect,.us-map-svg a.us-tile.is-active:focus-visible rect{fill:#991B1B;stroke:#7F1D1D;stroke-width:1.4}
.us-map-svg text{font:600 9.5px/1 Inter,system-ui,-apple-system,sans-serif;fill:#64748B;text-anchor:middle;dominant-baseline:central;pointer-events:none}
.us-map-svg text.active{font-weight:800;font-size:10.5px;fill:#FFFFFF}
.state-map-cap{margin-top:6px;font-size:11px;color:#6b7280;display:flex;justify-content:space-between;align-items:center;gap:8px}
@media (max-width:780px){.state-hero-nyt{grid-template-columns:1fr;gap:16px;padding:16px}.state-map-panel{max-width:320px;width:100%;margin:0 auto}}
</style>"""


def build_us_svg_map(active_code: str, active_name: str) -> str:
    """Build a lightweight interactive NYT-style U.S. vector tile map with 51 clickable state links."""
    parts = [
        f'<svg class="us-map-svg" viewBox="0 0 358 242" role="group" '
        f'aria-label="Interactive United States map highlighting {esc(active_name)} ({esc(active_code)})">'
    ]
    for st_code, col, row in US_MAP_TILES:
        st_row = STATE_BY_CODE[st_code]
        st_name, st_slug = st_row[1], st_row[2]
        label = esc(f"{st_name} ({st_code}) Live Alerts")
        href = f"/alerts/{esc(st_slug)}.html"
        x = 6 + col * 29
        y = 6 + row * 29
        cx = x + 13
        cy = y + 13
        if st_code == active_code:
            parts.append(
                f'<a class="us-tile is-active" href="{href}" aria-label="{label}" title="{label}" aria-current="page">'
                f'<rect x="{x}" y="{y}" width="26" height="26" rx="4" fill="#B80000" stroke="#7F1D1D" stroke-width="1.2"/>'
                f'<text x="{cx}" y="{cy}" class="active">{st_code}</text>'
                f'</a>'
            )
        else:
            parts.append(
                f'<a class="us-tile" href="{href}" aria-label="{label}" title="{label}">'
                f'<rect x="{x}" y="{y}" width="26" height="26" rx="4" fill="#E5E7EB"/>'
                f'<text x="{cx}" y="{cy}">{st_code}</text>'
                f'</a>'
            )
    parts.append("</svg>")
    return "".join(parts)

GUIDES_LINKS = [
    ("Best 72-Hour Blackout & Power Outage Kit", "/guides/best-72-hour-blackout-power-outage-kit.html"),
    ("Emergency Water Filtration & Storage Guide", "/guides/emergency-water-filtration-storage-guide.html"),
    ("Emergency Power Bank & Off-Grid Charging Guide", "/guides/solar-power-bank-emergency-charging-guide.html"),
    ("Hurricane & Severe Storm Evacuation Go-Bag", "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html"),
    ("Winter Freeze & Ice Storm Home Survival Kit", "/guides/winter-freeze-ice-storm-home-survival-kit.html"),
]


def esc(s: str) -> str:
    return html.escape(str(s or ""), quote=True)


def with_state_utm(raw_url: str, state_code: str) -> str:
    parsed = urllib.parse.urlsplit(raw_url)
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    qs["utm_source"] = ["mwnwire"]
    qs["utm_medium"] = ["state_alert"]
    qs["utm_campaign"] = [f"state_{state_code.lower()}"]
    new_query = urllib.parse.urlencode([(k, v[0]) for k, v in qs.items()])
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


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


def _load_state_profiles() -> dict:
    p = Path("data/state_profiles.json")
    if not p.exists():
        p = Path(__file__).resolve().parents[1] / "data/state_profiles.json"
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def _load_state_news_index() -> list[tuple[str, str, str, str]]:
    """Return [(title, summary, rel_href, published_at), ...] from data/news.json + data/slugs.json."""
    news_p = Path("data/news.json")
    slugs_p = Path("data/slugs.json")
    if not news_p.exists() or not slugs_p.exists():
        return []
    try:
        news_items = json.loads(news_p.read_text(encoding="utf-8")).get("articles") or []
        slugs_map = json.loads(slugs_p.read_text(encoding="utf-8"))
    except Exception:
        return []
    out: list[tuple[str, str, str, str]] = []
    for a in news_items:
        u = str(a.get("url") or "")
        rel = slugs_map.get(u, "")
        if not rel or not rel.startswith("articles/"):
            continue
        out.append((
            str(a.get("title") or ""),
            str(a.get("summary") or ""),
            "/" + rel.lstrip("/"),
            str(a.get("published_at") or "")[:10],
        ))
    return out


def _load_striking_boosts() -> tuple[dict, set[str]]:
    """Load data/striking_links.json and known GSC-impression article paths."""
    striking_links: dict = {}
    sl_path = Path("data/striking_links.json")
    if sl_path.exists():
        try:
            loaded = json.loads(sl_path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                striking_links = loaded
        except Exception:
            pass

    gsc_paths: set[str] = set()
    for p in (Path("../mwn-reels-studio/data/gsc_striking_distance.json"), Path("../mwn-reels-studio/data/gsc_metrics.json"), Path("data/gsc_metrics.json")):
        if not p.exists():
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8-sig"))
            if not isinstance(obj, dict):
                continue
            win28 = (obj.get("windows") or {}).get("28d") or {}
            for row in (win28.get("pages") or win28.get("top_pages") or []):
                if isinstance(row, dict) and int(row.get("impressions") or 0) > 0:
                    rp = str(row.get("path") or row.get("page") or "").strip()
                    if rp:
                        if rp.startswith("http"):
                            from urllib.parse import urlparse
                            rp = urlparse(rp).path
                        gsc_paths.add("/" + rp.lstrip("/"))
        except Exception:
            pass
    return striking_links, gsc_paths


def _match_state_articles(
    name: str,
    grid_op: str,
    news_idx: list[tuple[str, str, str, str]],
    limit: int = 4,
    state_slug: str = "",
    striking_links: dict | None = None,
    gsc_paths: set[str] | None = None,
) -> list[tuple[str, str, str]]:
    st_pat = re.compile(r"\b" + re.escape(name) + r"\b", re.I)
    grid_tokens = [t for t in re.findall(r"[A-Za-z]{3,}", grid_op) if t.upper() in {"ERCOT", "PJM", "CAISO", "MISO", "NYISO", "SPP", "SERC", "TVA", "FRCC", "WECC"}]
    grid_pat = re.compile(r"\b(?:" + "|".join(map(re.escape, grid_tokens)) + r")\b", re.I) if grid_tokens else None
    matched: list[tuple[str, str, str]] = []
    seen_href: set[str] = set()
    idx_by_href = {href: (title, href, pub) for title, _, href, pub in news_idx}

    if isinstance(striking_links, dict) and state_slug:
        alert_boosts = (striking_links.get("alerts") or {}).get(state_slug) or []
        if isinstance(alert_boosts, list):
            for it in alert_boosts:
                if isinstance(it, dict):
                    href = "/" + str(it.get("href") or it.get("path") or "").strip().lstrip("/")
                    title = str(it.get("title") or "").strip()
                    pub = str(it.get("published_at") or "")[:10]
                else:
                    href = "/" + str(it or "").strip().lstrip("/")
                    title, pub = "", ""
                if href in idx_by_href:
                    t, h, p = idx_by_href[href]
                    if h not in seen_href:
                        matched.append((title or t, h, pub or p))
                        seen_href.add(h)
                elif href and href != "/" and title and href not in seen_href:
                    matched.append((title, href, pub))
                    seen_href.add(href)
                if len(matched) >= limit:
                    return matched

    if gsc_paths:
        for title, summary, href, pub in news_idx:
            if href in seen_href or href not in gsc_paths:
                continue
            if st_pat.search(f"{title} {summary}") or (grid_pat and grid_pat.search(f"{title} {summary}")):
                matched.append((title, href, pub))
                seen_href.add(href)
            if len(matched) >= limit:
                return matched

    for title, summary, href, pub in news_idx:
        if href in seen_href:
            continue
        if st_pat.search(f"{title} {summary}"):
            matched.append((title, href, pub))
            seen_href.add(href)
        if len(matched) >= limit:
            return matched
    if grid_pat:
        grid_added = 0
        for title, summary, href, pub in news_idx:
            if href in seen_href:
                continue
            if grid_pat.search(f"{title} {summary}"):
                matched.append((title, href, pub))
                seen_href.add(href)
                grid_added += 1
            if len(matched) >= limit or grid_added >= 2:
                break
    return matched


def _fetch_nws_snapshot(code: str, offline: bool = False) -> list[dict]:
    if offline:
        return []
    try:
        req = urllib.request.Request(
            f"https://api.weather.gov/alerts/active?area={urllib.parse.quote(code)}",
            headers={"Accept": "application/geo+json", "User-Agent": "MWN-State-Builder/1.0 (contact@mwnwire.live)"},
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        feats = data.get("features") if isinstance(data, dict) else None
        return feats[:3] if isinstance(feats, list) else []
    except Exception:
        return []


def build_state_html(
    row: tuple,
    gear_catalog: dict,
    now_iso: str,
    profile: dict | None = None,
    state_articles: list[tuple[str, str, str]] | None = None,
    nws_snapshot: list[dict] | None = None,
) -> str:
    code, name, slug, grid_op, scenario, hazards, prep_tip, neighbors = row
    prof = profile if isinstance(profile, dict) else {}
    utilities = prof.get("utilities") or []
    em_agency = prof.get("em_agency") or {}
    nws_offices = str(prof.get("nws_offices") or f"NWS {name} Forecast Offices")
    key_counties = str(prof.get("key_counties") or f"Major {name} metros")
    peak_seasons = str(prof.get("peak_seasons") or hazards)
    local_brief = str(prof.get("local_brief") or prep_tip)
    primary_util = utilities[0]["name"] if utilities else grid_op

    canonical = f"{BASE_URL}/alerts/{slug}.html"
    short_grid = grid_op.split("(")[0].split("/")[0].strip()
    title = f"{name} ({code}) Alerts & {short_grid} Outage Guide"
    if len(title) <= 58:
        title = f"{title} — MWN"
    elif len(title) > 65:
        title = f"{name} ({code}) Weather Alerts & Outage Guide"
    desc = f"Live NWS alerts for {name} ({code}), {primary_util} outage contacts, {short_grid} seasonal risks, and a 72-hour readiness checklist."
    if len(desc) > 160:
        desc = f"Live NWS alerts for {name} ({code}), {primary_util} outage numbers, and a free offline 72-hour blackout checklist."

    gear_items = (gear_catalog.get("scenarios") or {}).get(scenario) or (gear_catalog.get("scenarios") or {}).get("grid_outage") or []
    gear_cards_html = []
    for idx, g in enumerate(gear_items[:1]):
        g_url = with_state_utm(g["url"], code)
        gear_cards_html.append(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 14px;border:1px solid #e5e7eb;border-radius:6px;background:#fff;">'
            f'<div><strong style="font-size:14.5px;color:#0f172a;">{esc(g["title"])}</strong> '
            f'<span style="font-size:13px;color:#475569;">({esc(g["price"])})</span></div>'
            f'<a class="gear-cta" href="{esc(g_url)}" target="_blank" rel="sponsored noopener noreferrer">View {esc(code)} Kit ↗</a>'
            f'</div>'
        )

    util_rows_html = "".join(
        f"<tr>"
        f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;'><strong>{esc(u['name'])}</strong></td>"
        f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;'>{esc(u['coverage'])}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;font-weight:600;'>{esc(u['phone'])}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;'><a href='{esc(u['url'])}' target='_blank' rel='nofollow noopener' style='color:#b80000;font-weight:600;'>Outage Map ↗</a></td>"
        f"</tr>"
        for u in utilities
    )
    county_list = [c.strip() for c in key_counties.split(",") if c.strip()]
    em_line_html = (
        f'<p style="margin:10px 0 0;font-size:13.5px;color:#334155;"><strong>{esc(name)} Emergency Agency:</strong> '
        f'<a href="{esc(em_agency.get("url", "#"))}" target="_blank" rel="nofollow noopener" style="color:#0f172a;text-decoration:underline;">{esc(em_agency.get("name", f"{name} Emergency Management"))}</a> · '
        f'<strong>NWS:</strong> {esc(nws_offices)} · '
        f'<strong>Key Metros/Counties:</strong> {esc(", ".join(county_list))}.</p>'
    )

    state_news_html = ""
    if state_articles:
        items_li = "".join(
            f'<li><a href="{esc(href)}" style="color:#0f172a;font-weight:600;">{esc(atitle)}</a> <span style="font-size:12px;color:#6b7280;">({esc(pub)})</span></li>'
            for atitle, href, pub in state_articles
        )
        state_news_html = (
            f'<section class="tool-section">'
            f'<h2>Recent {esc(name)} &amp; {esc(short_grid)} Reports</h2>'
            f'<ul style="margin:8px 0 0;padding-left:20px;line-height:1.75;font-size:14px;">{items_li}</ul>'
            f'</section>'
        )

    nws_ssr_html = ""
    if nws_snapshot:
        snap_cards = []
        for feat in nws_snapshot[:3]:
            props = feat.get("properties") or {}
            snap_cards.append(
                f'<article class="alert-item">'
                f'<div class="alert-top"><span class="sev-badge">{esc(props.get("severity") or "Alert")}</span></div>'
                f'<h3>{esc(props.get("event") or "Weather Alert")}</h3>'
                f'<div class="alert-meta"><strong>Areas:</strong> {esc(str(props.get("areaDesc") or code)[:160])}</div>'
                f'<p class="alert-desc">{esc(str(props.get("headline") or props.get("description") or "")[:220])}</p>'
                f'</article>'
            )
        nws_ssr_html = "".join(snap_cards)
    else:
        nws_ssr_html = (
            f'<div class="alert-empty">NWS monitoring active for <strong>{esc(name)} ({esc(code)})</strong> '
            f'via {esc(nws_offices)} covering {esc(key_counties)}.</div>'
        )

    neighbor_links = []
    for nb in neighbors:
        nb_row = STATE_BY_CODE.get(nb)
        if nb_row:
            neighbor_links.append(
                f'<a class="tool-btn tool-btn-ghost" href="/alerts/{esc(nb_row[2])}.html">{esc(nb_row[1])} ({esc(nb_row[0])}) →</a>'
            )

    scenario_guide = {
        "hurricane": ("Hurricane & Storm Evacuation Go-Bag Checklist", "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html"),
        "winter_freeze": ("Winter Freeze & Ice Storm Home Survival Kit", "/guides/winter-freeze-ice-storm-home-survival-kit.html"),
    }.get(scenario, ("Best 72-Hour Blackout & Power Outage Kit", "/guides/best-72-hour-blackout-power-outage-kit.html"))
    guides_html = f'<li><a href="{esc(scenario_guide[1])}">{esc(name)} Guide: {esc(scenario_guide[0])}</a></li>'

    ld_webpage = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": title,
        "description": desc,
        "url": canonical,
        "dateModified": now_iso,
        "isPartOf": {"@type": "WebSite", "name": "Meridian World News (MWN)", "url": BASE_URL},
    }
    ld_faq = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": f"Who is the electric utility and outage contact in {name}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Major {name} electric utilities include {', '.join(u['name'] + ' (' + u['phone'] + ')' for u in utilities) or grid_op}, operating under {grid_op}."
                }
            },
            {
                "@type": "Question",
                "name": f"When is peak power outage season in {name}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Peak outage drivers in {name} ({key_counties}) occur during {peak_seasons}. {prep_tip}"
                }
            },
            {
                "@type": "Question",
                "name": f"Which NWS offices issue warnings for {name} ({code})?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Local warnings for {name} are issued by {nws_offices} and tracked live on this page alongside {em_agency.get('name', name + ' Emergency Management')}."
                }
            }
        ]
    }

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="index, follow, max-image-preview:large" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(canonical)}" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <meta name="theme-color" content="#000000" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Meridian World News (MWN)" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(canonical)}" />
  <meta property="og:image" content="{BASE_URL}/assets/og-mwn-clean.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <meta name="twitter:image" content="{BASE_URL}/assets/og-mwn-clean.png" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;0,6..72,700;1,6..72,400&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/styles.css" />
  {STATE_HERO_STYLE}
  <script src="/analytics.js" defer></script>
  <script src="/pwa.js?v=5" defer></script>
  {GROW_SCRIPT}
  <script type="application/ld+json">{json.dumps(ld_webpage, ensure_ascii=False)}</script>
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
        <a class="nav-link nav-link-alerts active" href="/alerts.html?state={esc(code)}">Alerts &amp; Tool</a>
        <a class="nav-link" href="/guides/best-72-hour-blackout-power-outage-kit.html">Gear Guides</a>
        <a class="nav-link" href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=state_nav&amp;utm_campaign=state_{esc(code.lower())}" target="_blank" rel="sponsored noopener noreferrer" style="color:#b80000;">Survival Gear ↗</a>
      </div>
    </nav>
  </header>

  <main class="container alerts-main">
    <nav aria-label="Breadcrumb" style="font-size:12.5px;color:#6b7280;margin-bottom:10px;">
      <a href="/" style="color:inherit;">Home</a> › <a href="/alerts.html" style="color:inherit;">U.S. Alerts</a> › <strong>{esc(name)} ({esc(code)})</strong>
    </nav>

    <section class="state-hero-nyt" style="grid-template-columns:1fr;" aria-label="{esc(name)} Live Weather Tracker Overview">
      <div class="state-hero-copy">
        <div class="live-kicker"><span class="live-dot" aria-hidden="true"></span>LIVE NWS · {esc(code)}</div>
        <h1>{esc(name)} ({esc(code)}) Weather Alerts &amp; {esc(short_grid)} Outages</h1>
        <p>{esc(name)} NWS warnings, {esc(primary_util)} contacts, and {esc(short_grid)} readiness.</p>
        <div class="state-hero-actions">
          <a class="mwn-pwa-btn" href="/alerts.html?state={esc(code)}&amp;scenario={esc(scenario)}" style="text-decoration:none;white-space:nowrap;">{esc(code)} 72h Tool →</a>
          <button type="button" class="tool-btn" data-pwa-install-btn data-pwa-category="Alerts &amp; Tool">Save {esc(code)} App</button>
          <span class="state-grid-pill">{esc(grid_op)}</span>
        </div>
        <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
      </div>
    </section>

    <section class="tool-section" id="state-live-alerts">
      <div class="tool-section-head">
        <h2>Live NWS Weather Alerts — {esc(name)} ({esc(code)})</h2>
        <button type="button" id="state-refresh-btn" class="tool-btn">Refresh Live Feed</button>
      </div>
      <div id="state-alerts-status" class="alert-meta">Checking live NWS feed for {esc(name)} ({esc(code)})…</div>
      <div id="state-alerts-list" class="alert-list">{nws_ssr_html}</div>
    </section>

    <section class="tool-section">
      <h2>{esc(name)} Grid Profile, Seasonal Risks &amp; Local Utilities</h2>
      <p style="font-size:14.5px;line-height:1.65;color:#1f2937;margin:8px 0 12px;">{esc(local_brief)} <strong>{esc(name)} Priority:</strong> {esc(prep_tip)}</p>
      <div class="calc-metrics" style="margin-top:10px;">
        <div class="metric-box">
          <div class="metric-label">Balancing Authority</div>
          <div class="metric-val" style="font-size:17px;">{esc(grid_op)}</div>
          <div class="metric-sub">{esc(key_counties)}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Peak Outage Seasons</div>
          <div class="metric-val" style="font-size:14.5px;line-height:1.35;">{esc(peak_seasons)}</div>
          <div class="metric-sub">{esc(hazards)}</div>
        </div>
      </div>
      <div style="overflow-x:auto;margin-top:14px;">
        <table style="width:100%;border-collapse:collapse;font-size:13.5px;">
          <thead>
            <tr style="border-bottom:2px solid #cbd5e1;text-align:left;color:#475569;">
              <th style="padding:8px;">{esc(name)} Electric Utility</th>
              <th style="padding:8px;">Service Territory</th>
              <th style="padding:8px;">Outage Phone</th>
              <th style="padding:8px;">Live Map</th>
            </tr>
          </thead>
          <tbody>{util_rows_html}</tbody>
        </table>
      </div>
      {em_line_html}
    </section>

    {state_news_html}

    <section class="tool-section">
      <div class="strip-head" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;">{esc(name)} Emergency Kit Pick</h2>
        <span style="font-size:11px;font-weight:700;color:#6b7280;letter-spacing:0.04em;">PARTNER · ELESURVIVOR</span>
      </div>
      <div class="gear-grid" style="margin-top:10px;">
        {"".join(gear_cards_html)}
      </div>
    </section>

    <section class="tool-section" id="mwn-newsletter-box" data-nl-placement="state_alert" data-nl-category="Readiness" aria-label="{esc(name)} Briefing Signup">
      <h2>{esc(name)} Storm &amp; Grid Alerts by Email</h2>
      <script async src="https://subscribe-forms.beehiiv.com/v3/loader.js" data-beehiiv-form="{BEEHIIV_FORM_ID}"></script>
      <script async src="{BEEHIIV_ATTR_SRC}"></script>
    </section>

    <section class="tool-section">
      <h2>{esc(name)} Checklist &amp; Nearby States</h2>
      <ul style="margin:6px 0 12px;padding-left:20px;line-height:1.7;font-size:14.5px;">
        {guides_html}
      </ul>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        {"".join(neighbor_links)}
        <a class="tool-btn" href="/alerts.html?state={esc(code)}">All 51 Jurisdictions →</a>
      </div>
    </section>
  </main>

  <aside class="container" style="margin:0 auto 24px;max-width:960px;" aria-label="Interactive U.S. State Alert Map">
    <div class="state-map-panel" style="max-width:420px;margin:0 auto;">
      <div class="state-map-head">
        <span>U.S. 51-Jurisdiction Alert Map</span>
        <span class="state-map-badge">{esc(code)}</span>
      </div>
      {build_us_svg_map(code, name)}
    </div>
  </aside>

  <footer class="bbc-footer">
    <div class="container">
      <div class="footer-brand-row">
        <div class="monogram monogram-sm"><span>M</span><span>W</span><span>N</span></div>
        <div class="footer-nav">
          <a href="/">Home</a>
          <a href="/alerts.html">Alerts &amp; Tool</a>
          <a href="https://t.me/mwnwire" target="_blank" rel="noopener noreferrer">Telegram (@mwnwire)</a>
          <a href="/guides/best-72-hour-blackout-power-outage-kit.html">Gear Guides</a>
          <a href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=state_footer&amp;utm_campaign=state_{esc(code.lower())}" target="_blank" rel="sponsored noopener noreferrer">Survival Gear (EleSurvivor)</a>
          <a href="/about.html">About MWN</a>
          <a href="/privacy.html">Privacy</a>
          <a href="/sitemap.xml">Sitemap</a>
        </div>
      </div>
      <p class="footer-legal"><strong>Meridian World News (MWN)</strong> — Live {esc(name)} weather alerts powered by the National Weather Service (api.weather.gov).</p>
    </div>
  </footer>

  <script>
    (function () {{
      var STATE_CODE = {json.dumps(code)};
      var STATE_NAME = {json.dumps(name)};
      var statusEl = document.getElementById("state-alerts-status");
      var listEl = document.getElementById("state-alerts-list");

      function esc(s) {{
        return String(s || "").replace(/[&<>"']/g, function (m) {{
          return {{ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }}[m];
        }});
      }}

      function renderFeatures(features) {{
        if (!features || !features.length) {{
          listEl.innerHTML = '<div class="alert-empty">No active National Weather Service alerts for <strong>' + esc(STATE_NAME) + ' (' + esc(STATE_CODE) + ')</strong> right now.</div>';
          return;
        }}
        listEl.innerHTML = features.slice(0, 10).map(function (f) {{
          var p = f.properties || {{}};
          var sev = (p.severity || "Unknown").toLowerCase();
          var sevCls = sev === "extreme" ? "sev-extreme" : sev === "severe" ? "sev-severe" : sev === "moderate" ? "sev-moderate" : "";
          var exp = p.expires ? new Date(p.expires).toLocaleString("en-US", {{ month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }}) : "Until further notice";
          return '<article class="alert-item ' + sevCls + '">' +
            '<div class="alert-top"><span class="sev-badge">' + esc(p.severity || "Alert") + '</span><span class="alert-meta" style="margin:0;">' + esc(p.urgency || "") + '</span></div>' +
            '<h3>' + esc(p.event || "Weather Alert") + '</h3>' +
            '<div class="alert-meta"><strong>Areas:</strong> ' + esc(p.areaDesc || STATE_CODE) + '<br><strong>Expires:</strong> ' + esc(exp) + '</div>' +
            '<p class="alert-desc">' + esc((p.headline || p.description || "").slice(0, 260)) + '</p>' +
          '</article>';
        }}).join("");
      }}

      async function fetchStateAlerts() {{
        statusEl.textContent = "Fetching live NWS alerts for " + STATE_NAME + " (" + STATE_CODE + ")…";
        try {{
          var res = await fetch("https://api.weather.gov/alerts/active?area=" + encodeURIComponent(STATE_CODE), {{
            headers: {{ "Accept": "application/geo+json" }}
          }});
          if (!res.ok) throw new Error("HTTP " + res.status);
          var data = await res.json();
          var features = Array.isArray(data.features) ? data.features : [];
          var t = new Date().toLocaleTimeString("en-US", {{ hour: "2-digit", minute: "2-digit" }});
          statusEl.textContent = "Updated " + t + " · " + features.length + " active NWS alert(s) for " + STATE_NAME + ".";
          renderFeatures(features);
        }} catch (_) {{
          statusEl.textContent = "NWS API temporarily unreachable or offline — open the full offline 72-hour tool anytime.";
          listEl.innerHTML = '<div class="alert-empty">Could not load live alerts right now. <a href="/alerts.html?state=' + esc(STATE_CODE) + '">Open Offline 72-Hour Calculator →</a></div>';
        }}
      }}

      var btn = document.getElementById("state-refresh-btn");
      if (btn) btn.addEventListener("click", fetchStateAlerts);
      fetchStateAlerts();
    }})();
  </script>
  <script src="/newsletter.js?v=7" defer></script>
</body>
</html>
"""


def main(offline: bool = False):
    import sys
    offline = offline or ("--offline" in sys.argv[1:])
    gear_path = Path("data/gear.json")
    gear_catalog = json.loads(gear_path.read_text(encoding="utf-8")) if gear_path.exists() else {}
    profiles = _load_state_profiles()
    news_idx = _load_state_news_index()
    striking_links, gsc_paths = _load_striking_boosts()
    out_dir = Path("alerts")
    out_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")

    for row in STATES_DATA:
        code, name, slug, grid_op = row[0], row[1], row[2], row[3]
        prof = profiles.get(code)
        st_articles = _match_state_articles(
            name,
            grid_op,
            news_idx,
            limit=4,
            state_slug=slug,
            striking_links=striking_links,
            gsc_paths=gsc_paths,
        )
        nws_snap = _fetch_nws_snapshot(code, offline=offline)
        html_out = build_state_html(
            row,
            gear_catalog,
            now_iso,
            profile=prof,
            state_articles=st_articles,
            nws_snapshot=nws_snap,
        )
        (out_dir / f"{slug}.html").write_text(html_out, encoding="utf-8")

    print(f"Built {len(STATES_DATA)} enriched static state alert pages in {out_dir}/ (profiles={len(profiles)}, offline={offline}).")


if __name__ == "__main__":
    main()
