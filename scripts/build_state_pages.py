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
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://mwnwire.live"
BEEHIIV_FORM_ID = "55e73051-3a73-4e9a-9d8b-5d00992606bf"
BEEHIIV_ATTR_SRC = "https://subscribe-forms.beehiiv.com/attribution.js"
GROW_SCRIPT = '<script data-grow-initializer="">!(function(){window.growMe||((window.growMe=function(e){window.growMe._.push(e);}),(window.growMe._=[]));var e=document.createElement("script");(e.type="text/javascript"),(e.src="https://faves.grow.me/main.js"),(e.defer=!0),e.setAttribute("data-grow-faves-site-id","U2l0ZTo0OTdhNTFlZS01M2I0LTQ3YTktYjExYi00ODNlOGYyOWRhZTI=");var t=document.getElementsByTagName("script")[0];t.parentNode.insertBefore(e,t);})();</script>'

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
                f'<title>{label}</title>'
                f'<rect x="{x}" y="{y}" width="26" height="26" rx="4" fill="#B80000" stroke="#7F1D1D" stroke-width="1.2"/>'
                f'<text x="{cx}" y="{cy}" class="active">{st_code}</text>'
                f'</a>'
            )
        else:
            parts.append(
                f'<a class="us-tile" href="{href}" aria-label="{label}" title="{label}">'
                f'<title>{label}</title>'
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


def build_state_html(row: tuple, gear_catalog: dict, now_iso: str) -> str:
    code, name, slug, grid_op, scenario, hazards, prep_tip, neighbors = row
    canonical = f"{BASE_URL}/alerts/{slug}.html"
    title = f"{name} ({code}) Weather Alerts & Blackout Guide — MWN"
    if len(title) > 65:
        title = f"{name} ({code}) Weather Alerts & Outage Guide"
    desc = f"Live NWS weather alerts for {name} ({code}), regional grid tips ({grid_op}), and a free offline 72-hour blackout checklist."
    if len(desc) > 160:
        desc = f"Live NWS weather alerts for {name} ({code}), power outage readiness tips, and a free offline 72-hour blackout checklist."

    gear_items = (gear_catalog.get("scenarios") or {}).get(scenario) or (gear_catalog.get("scenarios") or {}).get("grid_outage") or []
    gear_cards_html = []
    for idx, g in enumerate(gear_items[:3]):
        g_url = with_state_utm(g["url"], code)
        gw, gh = _gear_img_dims(g["img"])
        top_badge = '<span style="display:inline-block;margin-left:6px;padding:1px 6px;border-radius:3px;background:#b80000;color:#fff;font-size:10px;font-weight:700;">TOP PICK</span>' if idx == 0 else ""
        gear_cards_html.append(
            f'<article class="gear-card">'
            f'<img src="{esc(g["img"])}" alt="{esc(g["title"])}" width="{gw}" height="{gh}" loading="lazy" decoding="async" />'
            f'<div class="gear-body">'
            f'<div class="gear-tag">{esc(g["tag"])}{top_badge}</div>'
            f'<h3>{esc(g["title"])}</h3>'
            f'<p>{esc(g["why"])}</p>'
            f'<div class="gear-foot">'
            f'<span class="gear-price">{esc(g["price"])}</span>'
            f'<a class="gear-cta" href="{esc(g_url)}" target="_blank" rel="sponsored noopener noreferrer">View Gear ↗</a>'
            f'</div>'
            f'</div>'
            f'</article>'
        )

    neighbor_links = []
    for nb in neighbors:
        nb_row = STATE_BY_CODE.get(nb)
        if nb_row:
            neighbor_links.append(
                f'<a class="tool-btn tool-btn-ghost" href="/alerts/{esc(nb_row[2])}.html">{esc(nb_row[1])} ({esc(nb_row[0])}) Alerts →</a>'
            )

    guides_html = "".join(
        f'<li><a href="{esc(u)}">{esc(t)}</a></li>' for t, u in GUIDES_LINKS
    )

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
                "name": f"How do I check active National Weather Service alerts in {name}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"This page queries the official NWS API (api.weather.gov) live for {name} ({code}). You can also open the MWN Alerts & 72-Hour Blackout Tool to look up your exact 5-digit ZIP code and save up to 3 locations offline."
                }
            },
            {
                "@type": "Question",
                "name": f"What are the biggest weather and power outage risks in {name}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Key hazards in {name} ({grid_op}) include: {hazards}. {prep_tip}"
                }
            },
            {
                "@type": "Question",
                "name": f"How much water and backup power should a {name} household store for 72 hours?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "FEMA recommends at least 1 gallon of water per person per day (3 gallons per person for 72 hours, more in extreme heat), plus portable battery reserves for phones, NOAA weather radios, and essential lighting."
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

    <section class="state-hero-nyt" aria-label="{esc(name)} Live Weather Tracker Overview">
      <div class="state-hero-copy">
        <div class="live-kicker"><span class="live-dot" aria-hidden="true"></span>LIVE NWS TRACKER · {esc(code)}</div>
        <h1>{esc(name)} ({esc(code)}) Severe Weather Alerts &amp; Power Outage Readiness</h1>
        <p>Live National Weather Service alerts for {esc(name)}, regional grid profile ({esc(grid_op)}), and offline 72-hour emergency preparation.</p>
        <div class="state-hero-actions">
          <a class="mwn-pwa-btn" href="/alerts.html?state={esc(code)}&amp;scenario={esc(scenario)}" style="text-decoration:none;white-space:nowrap;">Open Interactive 72h Tool →</a>
          <button type="button" class="tool-btn" data-pwa-install-btn data-pwa-category="Alerts &amp; Tool">Save Tool to Phone</button>
          <a class="mwn-tg-btn" href="https://t.me/mwnwire" target="_blank" rel="noopener noreferrer">Follow MWN on Telegram (@mwnwire)</a>
          <span class="state-grid-pill">Grid: {esc(grid_op)}</span>
        </div>
        <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
      </div>
      <aside class="state-map-panel" aria-label="{esc(name)} U.S. location map">
        <div class="state-map-head">
          <span>U.S. Alert Tracker</span>
          <span class="state-map-badge">{esc(code)}</span>
        </div>
        {build_us_svg_map(code, name)}
        <div class="state-map-cap">
          <span><strong>{esc(name)}</strong> highlighted</span>
          <span>Click any state</span>
        </div>
      </aside>
    </section>

    <section class="tool-section" id="state-live-alerts">
      <div class="tool-section-head">
        <h2>Live NWS Weather Alerts — {esc(name)} ({esc(code)})</h2>
        <button type="button" id="state-refresh-btn" class="tool-btn">Refresh Live Feed</button>
      </div>
      <div id="state-alerts-status" class="alert-meta">Checking live National Weather Service feed for {esc(name)}…</div>
      <div id="state-alerts-list" class="alert-list"></div>
    </section>

    <section class="tool-section">
      <h2>{esc(name)} Regional Grid &amp; Hazard Profile</h2>
      <div class="calc-metrics" style="margin-top:12px;">
        <div class="metric-box">
          <div class="metric-label">Grid / Power Region</div>
          <div class="metric-val" style="font-size:18px;">{esc(grid_op)}</div>
          <div class="metric-sub">Regional transmission &amp; utility footprint</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Primary Hazards</div>
          <div class="metric-val" style="font-size:16px;line-height:1.3;">{esc(hazards)}</div>
          <div class="metric-sub">Top weather &amp; blackout drivers</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">72-Hour Baseline</div>
          <div class="metric-val" style="font-size:18px;">3 gal / person</div>
          <div class="metric-sub">Plus backup USB power &amp; NOAA alerts</div>
        </div>
      </div>
      <p style="margin-top:14px;font-size:14.5px;line-height:1.6;"><strong>{esc(name)} Readiness Priority:</strong> {esc(prep_tip)} Use our <a href="/alerts.html?state={esc(code)}&amp;scenario={esc(scenario)}" style="color:#b80000;font-weight:600;">offline 72-hour calculator &amp; ZIP lookup tool</a> to size water, backup battery watt-hours, and food for your exact household.</p>
    </section>

    <section class="tool-section">
      <div class="strip-head" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;">Recommended Emergency Gear for {esc(name)}</h2>
        <span style="font-size:11px;font-weight:700;color:#6b7280;letter-spacing:0.04em;">PARTNER · ELESURVIVOR</span>
      </div>
      <p class="alert-meta" style="margin:6px 0 12px;font-size:12px;">Partner disclosure: Gear links below go to our commercial partner EleSurvivor; MWN may earn a partner share at no extra cost to you.</p>
      <div class="gear-grid">
        {"".join(gear_cards_html)}
      </div>
    </section>

    <section class="tool-section" id="mwn-newsletter-box" data-nl-placement="state_alert" data-nl-category="Readiness" aria-label="Daily U.S. Storm &amp; Grid Briefing Signup">
      <h2>Get Free Daily U.S. Storm &amp; Blackout Briefings</h2>
      <p class="alert-meta" style="margin-bottom:12px;">7:00 AM U.S. Eastern briefing covering severe weather watches, power grid stress, and readiness checklists — 100% free.</p>
      <script async src="https://subscribe-forms.beehiiv.com/v3/loader.js" data-beehiiv-form="{BEEHIIV_FORM_ID}"></script>
      <script async src="{BEEHIIV_ATTR_SRC}"></script>
    </section>

    <section class="tool-section">
      <h2>Evergreen Preparedness Gear Guides</h2>
      <ul style="margin:10px 0 0;padding-left:20px;line-height:1.9;font-size:14.5px;">
        {guides_html}
      </ul>
    </section>

    <section class="tool-section">
      <h2>Nearby &amp; Related State Alert Pages</h2>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;">
        {"".join(neighbor_links)}
        <a class="tool-btn" href="/alerts.html?state={esc(code)}">All 50 States + ZIP Lookup →</a>
      </div>
    </section>
  </main>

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


def main():
    gear_path = Path("data/gear.json")
    gear_catalog = json.loads(gear_path.read_text(encoding="utf-8")) if gear_path.exists() else {}
    out_dir = Path("alerts")
    out_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")

    for row in STATES_DATA:
        slug = row[2]
        html_out = build_state_html(row, gear_catalog, now_iso)
        (out_dir / f"{slug}.html").write_text(html_out, encoding="utf-8")

    print(f"Built {len(STATES_DATA)} static state alert pages in {out_dir}/ (with Grow.me, Beehiiv & EleSurvivor).")


if __name__ == "__main__":
    main()
