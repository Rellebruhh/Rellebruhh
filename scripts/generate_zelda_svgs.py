#!/usr/bin/env python3
"""Generate Legend of Zelda themed animated SVGs for the Rellebruhh profile README.

Zero external dependencies: uses Python 3.12 standard library + either GITHUB_TOKEN
via urllib (in GitHub Actions) or the pre-authenticated `gh` CLI locally.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Rellebruhh")
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    repositories(first: 50, ownerAffiliations: OWNER, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
            weekday
          }
        }
      }
    }
  }
}
""".strip()

MONTH_ABBR = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def fetch_github_data(username: str) -> dict:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        payload = json.dumps(
            {"query": GRAPHQL_QUERY, "variables": {"login": username}}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/vnd.github+json",
                "User-Agent": "zelda-readme-generator",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
    else:
        proc = subprocess.run(
            [
                "gh",
                "api",
                "graphql",
                "-F",
                f"login={username}",
                "-f",
                f"query={GRAPHQL_QUERY}",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        parsed = json.loads(proc.stdout)

    if "errors" in parsed:
        raise RuntimeError(f"GitHub GraphQL error: {parsed['errors']}")
    user = parsed.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user {username!r} not found in response")
    return user


def compute_metrics(user: dict) -> dict:
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]

    days = []
    for w_idx, week in enumerate(weeks):
        for day in week["contributionDays"]:
            days.append(
                {
                    "week_idx": w_idx,
                    "date": day["date"],
                    "count": int(day["contributionCount"]),
                    "weekday": int(day["weekday"]),
                }
            )

    days_sorted = sorted(days, key=lambda d: d["date"])
    active_days = sum(1 for d in days_sorted if d["count"] > 0)

    peak_day = max(days_sorted, key=lambda d: d["count"]) if days_sorted else {
        "count": 0,
        "date": "1970-01-01",
        "week_idx": 0,
        "weekday": 0,
    }
    peak_dt = dt.date.fromisoformat(peak_day["date"])
    peak_date_fmt = f"{MONTH_ABBR[peak_dt.month]} {peak_dt.day:02d}"

    longest_streak = 0
    running = 0
    for d in days_sorted:
        if d["count"] > 0:
            running += 1
            if running > longest_streak:
                longest_streak = running
        else:
            running = 0

    current_streak = 0
    if days_sorted:
        idx = len(days_sorted) - 1
        if days_sorted[idx]["count"] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and days_sorted[idx]["count"] > 0:
            current_streak += 1
            idx -= 1

    monthly_map: dict[str, int] = defaultdict(int)
    for d in days_sorted:
        monthly_map[d["date"][:7]] += d["count"]

    sorted_months = sorted(monthly_map.keys())[-12:]
    monthly_totals = []
    for ym in sorted_months:
        month_num = int(ym.split("-")[1])
        monthly_totals.append(
            {
                "ym": ym,
                "abbr": MONTH_ABBR[month_num],
                "letter": MONTH_ABBR[month_num][0],
                "count": monthly_map[ym],
            }
        )

    repos = user["repositories"]["nodes"]
    public_repos = int(user["repositories"]["totalCount"])
    total_stars = sum(int(r["stargazerCount"]) for r in repos)

    return {
        "login": user["login"],
        "total_contributions": int(cal["totalContributions"]),
        "commits": int(cc["totalCommitContributions"]),
        "prs": int(cc["totalPullRequestContributions"]),
        "issues": int(cc["totalIssueContributions"]),
        "reviews": int(cc["totalPullRequestReviewContributions"]),
        "new_repos": int(cc["totalRepositoryContributions"]),
        "restricted": int(cc["restrictedContributionsCount"]),
        "public_repos": public_repos,
        "total_stars": total_stars,
        "active_days": active_days,
        "peak_count": peak_day["count"],
        "peak_date": peak_date_fmt,
        "peak_week_idx": peak_day["week_idx"],
        "peak_weekday": peak_day["weekday"],
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "monthly_totals": monthly_totals,
        "weeks_count": len(weeks),
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def triforce_facets_svg(cx: float, cy: float, size: float) -> str:
    """Render a 3D-beveled Golden Triforce circumcentered at (cx, cy) with outer half-width `size`."""
    h_total = size * math.sqrt(3)
    top_y = cy - (2.0 / 3.0) * h_total
    mid_y = top_y + h_total * 0.5
    bot_y = top_y + h_total

    triangles = [
        # Top triangle (Power)
        ((cx, top_y), (cx - size * 0.5, mid_y), (cx + size * 0.5, mid_y)),
        # Bottom-left triangle (Wisdom)
        ((cx - size * 0.5, mid_y), (cx - size, bot_y), (cx, bot_y)),
        # Bottom-right triangle (Courage)
        ((cx + size * 0.5, mid_y), (cx, bot_y), (cx + size, bot_y)),
    ]

    parts = []
    for p_top, p_left, p_right in triangles:
        gx = (p_top[0] + p_left[0] + p_right[0]) / 3.0
        gy = (p_top[1] + p_left[1] + p_right[1]) / 3.0
        # Left lit facet
        parts.append(
            f'<polygon points="{p_top[0]:.2f},{p_top[1]:.2f} {p_left[0]:.2f},{p_left[1]:.2f} {gx:.2f},{gy:.2f}" fill="#fef08a"/>'
        )
        # Right medium facet
        parts.append(
            f'<polygon points="{p_top[0]:.2f},{p_top[1]:.2f} {p_right[0]:.2f},{p_right[1]:.2f} {gx:.2f},{gy:.2f}" fill="#eab308"/>'
        )
        # Bottom shaded facet
        parts.append(
            f'<polygon points="{p_left[0]:.2f},{p_left[1]:.2f} {p_right[0]:.2f},{p_right[1]:.2f} {gx:.2f},{gy:.2f}" fill="#a16207"/>'
        )
        # Crisp gold outline
        parts.append(
            f'<polygon points="{p_top[0]:.2f},{p_top[1]:.2f} {p_left[0]:.2f},{p_left[1]:.2f} {p_right[0]:.2f},{p_right[1]:.2f}" fill="none" stroke="#fde047" stroke-width="1.2" stroke-linejoin="round"/>'
        )
    return "\n    ".join(parts)


def build_hero_svg(username: str) -> str:
    triforce = triforce_facets_svg(135.0, 100.0, 40.0)

    # Sacred rune tick marks around the rotating Sheikah ring
    rune_ticks = []
    for i in range(12):
        angle = math.radians(i * 30)
        x1 = 135.0 + 61.0 * math.cos(angle)
        y1 = 100.0 + 61.0 * math.sin(angle)
        x2 = 135.0 + 68.0 * math.cos(angle)
        y2 = 100.0 + 68.0 * math.sin(angle)
        color = "#f5c542" if i % 3 == 0 else "#38bdf8"
        width = "2.2" if i % 3 == 0 else "1.2"
        rune_ticks.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>'
        )
    rune_ticks_svg = "\n      ".join(rune_ticks)

    particles = [
        (78, 162, 2.0, "#38bdf8", "0s", "5.5s"),
        (194, 158, 2.3, "#fde047", "1.1s", "6.2s"),
        (114, 174, 1.8, "#a7f3d0", "2.4s", "5.0s"),
        (172, 168, 1.9, "#38bdf8", "0.7s", "6.8s"),
        (828, 154, 2.1, "#fde047", "1.8s", "5.8s"),
        (854, 170, 1.8, "#38bdf8", "0.4s", "6.4s"),
        (792, 176, 2.0, "#fde047", "3.0s", "5.2s"),
    ]
    particle_elems = []
    for idx, (px, py, pr, col, delay, dur) in enumerate(particles):
        particle_elems.append(
            f'<circle cx="{px}" cy="{py}" r="{pr}" fill="{col}" class="spore spore-{idx}" style="animation-delay:{delay};animation-duration:{dur};"/>'
        )
    particles_svg = "\n  ".join(particle_elems)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 200" width="100%" role="img" aria-label="Jonrelle Gabrinao - Sheikah Slate">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070b14"/>
      <stop offset="52%" stop-color="#0f1a2e"/>
      <stop offset="100%" stop-color="#080d18"/>
    </linearGradient>
    <radialGradient id="triforceAura" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#facc15" stop-opacity="0.34"/>
      <stop offset="55%" stop-color="#38bdf8" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#070b14" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="goldBorder" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#854d0e"/>
      <stop offset="25%" stop-color="#facc15"/>
      <stop offset="50%" stop-color="#fef08a"/>
      <stop offset="75%" stop-color="#eab308"/>
      <stop offset="100%" stop-color="#854d0e"/>
    </linearGradient>
    <linearGradient id="cyanTrace" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.8"/>
      <stop offset="50%" stop-color="#22d3ee" stop-opacity="0.3"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.8"/>
    </linearGradient>
    <pattern id="sheikahGrid" width="32" height="32" patternUnits="userSpaceOnUse">
      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#1e293b" stroke-width="0.7" stroke-opacity="0.55"/>
    </pattern>
  </defs>
  <style>
    .eyebrow {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; font-weight: 700; letter-spacing: 2px; fill: #38bdf8; }}
    .hero-name {{ font-family: 'Cinzel', Georgia, 'Times New Roman', serif; font-size: 29px; font-weight: 700; letter-spacing: 1.5px; fill: #fef3c7; }}
    .handle-txt {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13px; font-weight: 700; fill: #38bdf8; }}
    .role-title {{ font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; font-size: 18.5px; font-weight: 700; fill: #f5c542; }}
    .sub-line {{ font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; font-size: 13px; fill: #94a3b8; }}
    .trace-anim {{ stroke-dasharray: 18 10; animation: dashScroll 18s linear infinite; }}
    .aura-pulse {{ animation: auraBreath 4s ease-in-out infinite; transform-origin: 135px 100px; }}
    .spore {{ animation-name: sporeFloat; animation-timing-function: ease-in-out; animation-iteration-count: infinite; opacity: 0; }}
    @keyframes dashScroll {{ to {{ stroke-dashoffset: -280; }} }}
    @keyframes auraBreath {{ 0%, 100% {{ opacity: 0.72; transform: scale(0.96); }} 50% {{ opacity: 1; transform: scale(1.06); }} }}
    @keyframes sporeFloat {{
      0% {{ transform: translateY(0px); opacity: 0; }}
      20% {{ opacity: 0.85; }}
      80% {{ opacity: 0.65; }}
      100% {{ transform: translateY(-78px); opacity: 0; }}
    }}
  </style>

  <!-- Base Frame -->
  <rect x="2" y="2" width="896" height="196" rx="14" fill="url(#bgGrad)"/>
  <rect x="2" y="2" width="896" height="196" rx="14" fill="url(#sheikahGrid)"/>

  <!-- Ornate Outer Gold & Inner Animated Sheikah Cyan Border -->
  <rect x="6" y="6" width="888" height="188" rx="12" fill="none" stroke="url(#goldBorder)" stroke-width="2"/>
  <rect x="13" y="13" width="874" height="174" rx="9" fill="none" stroke="url(#cyanTrace)" stroke-width="1.2" class="trace-anim"/>

  <!-- Hylian Corner Filigree -->
  <polygon points="16,28 16,16 28,16" fill="#f5c542" opacity="0.85"/>
  <polygon points="884,28 884,16 872,16" fill="#f5c542" opacity="0.85"/>
  <polygon points="16,172 16,184 28,184" fill="#f5c542" opacity="0.85"/>
  <polygon points="884,172 884,184 872,184" fill="#f5c542" opacity="0.85"/>

  <!-- Floating Silent Princess Spores -->
  {particles_svg}

  <!-- Left Sacred Triforce & Rotating Sheikah Rune Seal -->
  <circle cx="135" cy="100" r="76" fill="url(#triforceAura)" class="aura-pulse"/>
  <g>
    <animateTransform attributeName="transform" type="rotate" from="0 135 100" to="360 135 100" dur="40s" repeatCount="indefinite"/>
    <circle cx="135" cy="100" r="65" fill="none" stroke="#38bdf8" stroke-width="1.2" stroke-dasharray="6 6" opacity="0.65"/>
    <circle cx="135" cy="100" r="56" fill="none" stroke="#d4af37" stroke-width="1" stroke-dasharray="2 8" opacity="0.7"/>
    {rune_ticks_svg}
  </g>
  <g>
    {triforce}
  </g>

  <!-- Right Identity & Occupation Block -->
  <text x="248" y="52" class="eyebrow">&#9672; SHEIKAH SLATE</text>

  <rect x="736" y="34" width="124" height="26" rx="13" fill="#0b192e" stroke="#38bdf8" stroke-width="1.2"/>
  <text x="798" y="51" text-anchor="middle" class="handle-txt">@{esc(username)}</text>

  <text x="248" y="94" class="hero-name">JONRELLE GABRINAO</text>
  <text x="248" y="128" class="role-title">AI/ML Researcher &amp; Systems Engineer</text>

  <!-- Subtle Divider Accent -->
  <line x1="248" y1="146" x2="860" y2="146" stroke="#1e293b" stroke-width="1.2"/>
  <line x1="248" y1="146" x2="420" y2="146" stroke="#d4af37" stroke-width="1.5"/>

  <text x="248" y="169" class="sub-line">BS Physics @ UP Diliman  &#8226;  AI, Embedded &amp; Systems</text>
</svg>
"""


def rupee_tier_colors(count: int) -> tuple[str, str, str]:
    """Return (top_face, left_face, right_face) colors for Zelda Rupee tiers."""
    if count <= 0:
        return ("#182336", "#101827", "#0a101a")
    if count <= 2:
        # Green Rupee
        return ("#4ade80", "#16a34a", "#14532d")
    if count <= 6:
        # Blue Rupee
        return ("#38bdf8", "#0284c7", "#0c4a6e")
    if count <= 19:
        # Purple Rupee
        return ("#c084fc", "#9333ea", "#581c87")
    # Gold Rupee (20+)
    return ("#fef08a", "#eab308", "#a16207")


def iso_project(
    w: float, d: float, h: float, x0: float, y0: float, dx_w: float, dy_w: float, dx_d: float, dy_d: float
) -> tuple[float, float]:
    px = x0 + w * dx_w + d * dx_d
    py = y0 + w * dy_w + d * dy_d - h
    return px, py


def prism_faces(
    w: float,
    d: float,
    h: float,
    x0: float,
    y0: float,
    dx_w: float,
    dy_w: float,
    dx_d: float,
    dy_d: float,
    half: float = 0.43,
) -> tuple[str, str, str, tuple[float, float]]:
    """Compute (left_pts, right_pts, top_pts, top_center) for an isometric prism of height h."""
    cx, cy = iso_project(w, d, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)
    ux, uy = half * dx_w, half * dy_w
    vx, vy = half * dx_d, half * dy_d

    # Base diamond vertices: Back, Right, Front, Left
    bx, by = cx - ux - vx, cy - uy - vy
    rx, ry = cx + ux - vx, cy + uy - vy
    fx, fy = cx + ux + vx, cy + uy + vy
    lx, ly = cx - ux + vx, cy - uy + vy

    # Top diamond vertices shifted up by h
    tbx, tby = bx, by - h
    trx, try_ = rx, ry - h
    tfx, tfy = fx, fy - h
    tlx, tly = lx, ly - h

    left_pts = f"{tlx:.1f},{tly:.1f} {tfx:.1f},{tfy:.1f} {fx:.1f},{fy:.1f} {lx:.1f},{ly:.1f}"
    right_pts = f"{tfx:.1f},{tfy:.1f} {trx:.1f},{try_:.1f} {rx:.1f},{ry:.1f} {fx:.1f},{fy:.1f}"
    top_pts = f"{tbx:.1f},{tby:.1f} {trx:.1f},{try_:.1f} {tfx:.1f},{tfy:.1f} {tlx:.1f},{tly:.1f}"
    return left_pts, right_pts, top_pts, (cx, cy - h)


def build_3d_contrib_svg(user: dict, metrics: dict) -> str:
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    num_weeks = len(weeks)
    peak_count = max(metrics["peak_count"], 1)

    x0, y0 = 172.0, 96.0
    dx_w, dy_w = 12.0, 4.0
    dx_d, dy_d = -10.8, 5.3

    # Plinth (Sheikah Slate isometric slab underneath all pillars)
    w_min, w_max = -0.85, num_weeks - 0.15
    d_min, d_max = -0.85, 6.85
    p_back = iso_project(w_min, d_min, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)
    p_right = iso_project(w_max, d_min, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)
    p_front = iso_project(w_max, d_max, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)
    p_left = iso_project(w_min, d_max, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)

    slab_depth = 11.0
    plinth_top = f"{p_back[0]:.1f},{p_back[1]:.1f} {p_right[0]:.1f},{p_right[1]:.1f} {p_front[0]:.1f},{p_front[1]:.1f} {p_left[0]:.1f},{p_left[1]:.1f}"
    plinth_left = (
        f"{p_left[0]:.1f},{p_left[1]:.1f} {p_front[0]:.1f},{p_front[1]:.1f} "
        f"{p_front[0]:.1f},{p_front[1]+slab_depth:.1f} {p_left[0]:.1f},{p_left[1]+slab_depth:.1f}"
    )
    plinth_right = (
        f"{p_front[0]:.1f},{p_front[1]:.1f} {p_right[0]:.1f},{p_right[1]:.1f} "
        f"{p_right[0]:.1f},{p_right[1]+slab_depth:.1f} {p_front[0]:.1f},{p_front[1]+slab_depth:.1f}"
    )

    # Month labels along unobstructed front-left edge (d = 8.2), skipping initial partial week < 2
    month_labels = []
    seen_months = set()
    last_label_w = -5
    for w_idx, week in enumerate(weeks):
        if w_idx < 2 or not week["contributionDays"]:
            continue
        first_date = week["contributionDays"][0]["date"]
        ym = first_date[:7]
        month_num = int(first_date[5:7])
        if ym not in seen_months and (w_idx - last_label_w) >= 4:
            seen_months.add(ym)
            last_label_w = w_idx
            mx, my = iso_project(w_idx, 8.2, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)
            month_labels.append(
                f'<text x="{mx:.1f}" y="{my + 11:.1f}" text-anchor="middle" class="axis-lbl">{MONTH_ABBR[month_num]}</text>'
            )

    # Day labels along unobstructed left edge (w = -1.75)
    day_labels = []
    for d_idx, lbl in ((0, "Sun"), (3, "Wed"), (6, "Sat")):
        lx, ly = iso_project(-1.75, d_idx, 0.0, x0, y0, dx_w, dy_w, dx_d, dy_d)
        day_labels.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="end" class="axis-lbl">{lbl}</text>'
        )

    # 3D Isometric Pillars rendered strictly back-to-front (painter's algorithm)
    pillars_svg = []
    peak_top_coord = None
    for w_idx, week in enumerate(weeks):
        day_by_wd = {int(day["weekday"]): day for day in week["contributionDays"]}
        for d_idx in range(7):
            day = day_by_wd.get(d_idx)
            if day is None:
                continue
            count = int(day["contributionCount"])
            top_col, left_col, right_col = rupee_tier_colors(count)

            if count <= 0:
                h_final = 2.6
                l_pts, r_pts, t_pts, _ = prism_faces(
                    w_idx, d_idx, h_final, x0, y0, dx_w, dy_w, dx_d, dy_d
                )
                pillars_svg.append(
                    f'<g stroke="#080e1a" stroke-width="0.45" stroke-linejoin="round">'
                    f'<polygon points="{l_pts}" fill="{left_col}"/>'
                    f'<polygon points="{r_pts}" fill="{right_col}"/>'
                    f'<polygon points="{t_pts}" fill="{top_col}"/>'
                    f'</g>'
                )
            else:
                h_final = 14.0 + 50.0 * (math.log1p(count) / math.log1p(peak_count))
                h_start = 2.6
                l0, r0, t0, _ = prism_faces(
                    w_idx, d_idx, h_start, x0, y0, dx_w, dy_w, dx_d, dy_d
                )
                l1, r1, t1, top_c = prism_faces(
                    w_idx, d_idx, h_final, x0, y0, dx_w, dy_w, dx_d, dy_d
                )
                if w_idx == metrics["peak_week_idx"] and d_idx == metrics["peak_weekday"]:
                    peak_top_coord = top_c

                dur_s = f"{0.45 + (w_idx / max(num_weeks - 1, 1)) * 0.75:.2f}s"
                anim_tpl = (
                    '<animate attributeName="points" values="{p0};{p1}" dur="{dur}" '
                    'begin="0s" fill="freeze" calcMode="spline" keySplines="0.22 1 0.36 1" keyTimes="0;1"/>'
                )
                pillars_svg.append(
                    f'<g stroke="#0a1220" stroke-width="0.55" stroke-linejoin="round">'
                    f'<polygon points="{l1}" fill="{left_col}">{anim_tpl.format(p0=l0, p1=l1, dur=dur_s)}</polygon>'
                    f'<polygon points="{r1}" fill="{right_col}">{anim_tpl.format(p0=r0, p1=r1, dur=dur_s)}</polygon>'
                    f'<polygon points="{t1}" fill="{top_col}">{anim_tpl.format(p0=t0, p1=t1, dur=dur_s)}</polygon>'
                    f'</g>'
                )

    # Floating Golden Beacon above peak contribution tower
    beacon_svg = ""
    if peak_top_coord is not None:
        bx, by = peak_top_coord
        beacon_svg = f"""
  <g class="peak-beacon">
    <line x1="{bx:.1f}" y1="{by - 3:.1f}" x2="{bx:.1f}" y2="{by - 15:.1f}" stroke="#fef08a" stroke-width="1.2" stroke-dasharray="2 2"/>
    <polygon points="{bx:.1f},{by - 29:.1f} {bx - 7:.1f},{by - 17:.1f} {bx + 7:.1f},{by - 17:.1f}" fill="#facc15" stroke="#fef08a" stroke-width="1"/>
    <text x="{bx:.1f}" y="{by - 35:.1f}" text-anchor="middle" class="beacon-lbl">PEAK {metrics['peak_count']}</text>
  </g>"""

    # Navi Fairy flight path hovering over the 3D skyline
    navi_path = "M 145,126 C 275,78 435,200 570,160 C 695,122 785,228 730,288 C 655,348 420,288 270,224 C 165,180 100,156 145,126 Z"

    # Rupee Legend Items (top-right, cleanly separated from title)
    legend_items = [
        ("0", "#182336", 576),
        ("1-2", "#4ade80", 626),
        ("3-6", "#38bdf8", 692),
        ("7-19", "#c084fc", 758),
        ("20+", "#fef08a", 832),
    ]
    legend_svg = []
    for label, col, lx in legend_items:
        legend_svg.append(
            f'<polygon points="{lx},25 {lx+5},21 {lx+10},25 {lx+10},32 {lx+5},36 {lx},32" fill="{col}" stroke="#0f172a" stroke-width="0.8"/>'
            f'<text x="{lx+14}" y="32" class="legend-txt">{label}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 405" width="100%" role="img" aria-label="3D Animated Contributions">
  <defs>
    <linearGradient id="overworldBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070b14"/>
      <stop offset="55%" stop-color="#0d172a"/>
      <stop offset="100%" stop-color="#060a12"/>
    </linearGradient>
    <radialGradient id="naviGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.95"/>
      <stop offset="35%" stop-color="#38bdf8" stop-opacity="0.75"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <style>
    .panel-title {{ font-family: 'Cinzel', Georgia, serif; font-size: 14px; font-weight: 700; letter-spacing: 0.9px; fill: #f5c542; }}
    .legend-txt {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; fill: #cbd5e1; }}
    .axis-lbl {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; fill: #7dd3fc; opacity: 0.88; }}
    .beacon-lbl {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; font-weight: 700; fill: #fef08a; }}
    .footer-txt {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; fill: #e2e8f0; }}
    .peak-beacon {{ animation: floatBeacon 2.6s ease-in-out infinite; }}
    .wing-l {{ animation: flapL 0.25s ease-in-out infinite alternate; transform-origin: 0px 0px; }}
    .wing-r {{ animation: flapR 0.25s ease-in-out infinite alternate; transform-origin: 0px 0px; }}
    @keyframes floatBeacon {{ 0%, 100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-5px); }} }}
    @keyframes flapL {{ from {{ transform: rotate(-18deg); }} to {{ transform: rotate(12deg); }} }}
    @keyframes flapR {{ from {{ transform: rotate(18deg); }} to {{ transform: rotate(-12deg); }} }}
  </style>

  <!-- Card Background & Sheikah Frame -->
  <rect x="2" y="2" width="896" height="401" rx="14" fill="url(#overworldBg)" stroke="#d4af37" stroke-width="1.6"/>
  <rect x="10" y="10" width="880" height="385" rx="10" fill="none" stroke="#1e3a5f" stroke-width="1"/>

  <!-- Header & Rupee Tier Legend -->
  <text x="24" y="33" class="panel-title">&#9650; 3D CONTRIBUTIONS</text>
  {"".join(legend_svg)}
  <line x1="24" y1="47" x2="876" y2="47" stroke="#1e293b" stroke-width="1.2"/>

  <!-- 3D Isometric Sheikah Slate Plinth -->
  <polygon points="{plinth_left}" fill="#091120" stroke="#1e3a5f" stroke-width="0.9"/>
  <polygon points="{plinth_right}" fill="#060c17" stroke="#1e3a5f" stroke-width="0.9"/>
  <polygon points="{plinth_top}" fill="#0c1526" stroke="#38bdf8" stroke-opacity="0.45" stroke-width="1.1"/>

  <!-- Axis Labels (Unobstructed Edges) -->
  {"".join(month_labels)}
  {"".join(day_labels)}

  <!-- 3D Extruded Contribution Rupee Pillars -->
  {"".join(pillars_svg)}

  <!-- Peak Tower Beacon -->
  {beacon_svg}

  <!-- Navi Fairy Companion Orbiting the 3D Skyline -->
  <g>
    <animateMotion dur="15s" repeatCount="indefinite" path="{navi_path}"/>
    <circle cx="0" cy="0" r="14" fill="url(#naviGlow)"/>
    <ellipse cx="-6" cy="-4" rx="5.5" ry="2.6" fill="#bae6fd" fill-opacity="0.8" class="wing-l"/>
    <ellipse cx="6" cy="-4" rx="5.5" ry="2.6" fill="#bae6fd" fill-opacity="0.8" class="wing-r"/>
    <circle cx="0" cy="0" r="4.2" fill="#ffffff"/>
  </g>

  <!-- Bottom Telemetry Strip -->
  <rect x="24" y="367" width="852" height="26" rx="6" fill="#060b14" stroke="#1e3a5f" stroke-width="1"/>
  <text x="450" y="384" text-anchor="middle" class="footer-txt">
    &#9670; {metrics['total_contributions']} Contributions   &#8226;   {metrics['active_days']} Active Days   &#8226;   {metrics['longest_streak']}d Best Streak   &#8226;   Peak: {metrics['peak_count']} ({esc(metrics['peak_date'])})
  </text>
</svg>
"""


def heart_path(cx: float, cy: float, scale: float = 1.0) -> str:
    """Create a crisp symmetrical heart centered around (cx, cy)."""
    s = scale
    return (
        f"M {cx:.1f},{cy + 6.5*s:.1f} "
        f"C {cx - 10*s:.1f},{cy - 0.5*s:.1f} {cx - 10*s:.1f},{cy - 7.5*s:.1f} {cx - 4.5*s:.1f},{cy - 7.5*s:.1f} "
        f"C {cx - 1.5*s:.1f},{cy - 7.5*s:.1f} {cx:.1f},{cy - 5*s:.1f} {cx:.1f},{cy - 4*s:.1f} "
        f"C {cx:.1f},{cy - 5*s:.1f} {cx + 1.5*s:.1f},{cy - 7.5*s:.1f} {cx + 4.5*s:.1f},{cy - 7.5*s:.1f} "
        f"C {cx + 10*s:.1f},{cy - 7.5*s:.1f} {cx + 10*s:.1f},{cy - 0.5*s:.1f} {cx:.1f},{cy + 6.5*s:.1f} Z"
    )


def build_tracker_svg(metrics: dict) -> str:
    total = metrics["total_contributions"]
    filled_hearts = min(10, max(1, round(total / 40)))
    rupee_label_x = 72 + max(3, len(str(total))) * 15 + 10

    hearts_svg = []
    for i in range(10):
        row = i // 5
        col = i % 5
        hx = 68.0 + col * 46.0
        hy = 102.0 + row * 24.0
        is_filled = i < filled_hearts
        is_last_filled = i == filled_hearts - 1
        fill_col = "#f43f5e" if is_filled else "#0f172a"
        stroke_col = "#fb7185" if is_filled else "#334155"
        cls = ' class="heart-beat"' if is_last_filled else ""
        hearts_svg.append(
            f'<path d="{heart_path(hx, hy, 1.0)}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="1.3"{cls}/>'
        )

    # Stamina wheel arc calculation (outer ring = total/500 goal, inner = active_days/120)
    r_outer = 36.0
    c_outer = 2 * math.pi * r_outer
    ratio_outer = min(1.0, max(0.15, total / 500.0))
    offset_outer = c_outer * (1.0 - ratio_outer)

    r_inner = 26.5
    c_inner = 2 * math.pi * r_inner
    ratio_inner = min(1.0, max(0.12, metrics["active_days"] / 120.0))
    offset_inner = c_inner * (1.0 - ratio_inner)

    # Card 3: 12-Month Activity Bar Chart (full height as fallback + smooth grow from 0s)
    months = metrics["monthly_totals"]
    max_m = max((m["count"] for m in months), default=1)
    max_m = max(max_m, 1)

    bars_svg = []
    base_x = 622.0
    bar_step = 20.0
    bar_w = 13.0
    base_y = 236.0
    max_bar_h = 110.0
    for idx, m in enumerate(months):
        bx = base_x + idx * bar_step
        cnt = m["count"]
        bh = 4.0 if cnt == 0 else max(10.0, max_bar_h * (cnt / max_m))
        by = base_y - bh
        is_peak_month = cnt == max_m and cnt > 0
        bar_col = "#facc15" if is_peak_month else "#38bdf8"
        dur = f"{0.45 + idx * 0.05:.2f}s"
        bars_svg.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh:.1f}" rx="2.5" fill="{bar_col}" fill-opacity="0.9">'
            f'<animate attributeName="y" from="{base_y:.1f}" to="{by:.1f}" dur="{dur}" begin="0s" fill="freeze"/>'
            f'<animate attributeName="height" from="0" to="{bh:.1f}" dur="{dur}" begin="0s" fill="freeze"/>'
            f'</rect>'
        )
        if cnt > 0:
            bars_svg.append(
                f'<text x="{bx + bar_w/2:.1f}" y="{by - 6:.1f}" text-anchor="middle" class="bar-val">{cnt}</text>'
            )
        bars_svg.append(
            f'<text x="{bx + bar_w/2:.1f}" y="{base_y + 16:.1f}" text-anchor="middle" class="bar-lbl">{esc(m["letter"])}</text>'
        )

    wisdom_total = metrics["prs"] + metrics["reviews"]

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 292" width="100%" role="img" aria-label="Purah Pad Contribution Tracker">
  <defs>
    <linearGradient id="padBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070b14"/>
      <stop offset="50%" stop-color="#0d1729"/>
      <stop offset="100%" stop-color="#070b14"/>
    </linearGradient>
    <linearGradient id="cardGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#0f1b31"/>
      <stop offset="100%" stop-color="#080f1d"/>
    </linearGradient>
  </defs>
  <style>
    .hud-title {{ font-family: 'Cinzel', Georgia, serif; font-size: 14.5px; font-weight: 700; letter-spacing: 1px; fill: #38bdf8; }}
    .sync-txt {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; fill: #94a3b8; }}
    .card-hdr {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; font-weight: 700; letter-spacing: 1px; fill: #f5c542; }}
    .big-num {{ font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; font-size: 24px; font-weight: 800; fill: #fef08a; }}
    .stat-lbl {{ font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; font-size: 12px; fill: #94a3b8; }}
    .stat-val {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; font-weight: 700; fill: #f8fafc; }}
    .bar-lbl {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; fill: #94a3b8; }}
    .bar-val {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; font-weight: 700; fill: #e2e8f0; }}
    .heart-beat {{ animation: pulseHeart 1.4s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
    .stamina-outer {{ stroke-dasharray: {c_outer:.1f}; stroke-dashoffset: {offset_outer:.1f}; animation: sweepOuter 1.0s ease-out; }}
    .stamina-inner {{ stroke-dasharray: {c_inner:.1f}; stroke-dashoffset: {offset_inner:.1f}; animation: sweepInner 1.2s ease-out; }}
    @keyframes pulseHeart {{ 0%, 100% {{ transform: scale(1); }} 45% {{ transform: scale(1.18); }} }}
    @keyframes sweepOuter {{ from {{ stroke-dashoffset: {c_outer:.1f}; }} to {{ stroke-dashoffset: {offset_outer:.1f}; }} }}
    @keyframes sweepInner {{ from {{ stroke-dashoffset: {c_inner:.1f}; }} to {{ stroke-dashoffset: {offset_inner:.1f}; }} }}
  </style>

  <!-- Outer Slate Frame -->
  <rect x="2" y="2" width="896" height="288" rx="14" fill="url(#padBg)" stroke="#38bdf8" stroke-width="1.5"/>
  <text x="26" y="33" class="hud-title">&#10070; PURAH PAD TRACKER</text>
  <text x="874" y="33" text-anchor="end" class="sync-txt">Updated: {esc(metrics['synced_date'])} UTC</text>
  <line x1="24" y1="44" x2="876" y2="44" stroke="#1e293b" stroke-width="1.2"/>

  <!-- CARD 1: VITALITY & RUPEES -->
  <rect x="24" y="54" width="272" height="220" rx="10" fill="url(#cardGrad)" stroke="#1e3a5f" stroke-width="1.2"/>
  <text x="40" y="76" class="card-hdr">VITALITY &amp; RUPEES</text>
  {"".join(hearts_svg)}

  <!-- Faceted Gold Rupee Icon + Total -->
  <g transform="translate(50, 149)">
    <polygon points="0,-12 8.5,-4.5 8.5,6.5 0,14 -8.5,6.5 -8.5,-4.5" fill="#eab308" stroke="#fef08a" stroke-width="1.1"/>
    <polygon points="0,-6.5 3.8,-1.8 3.8,3.8 0,8.2 -3.8,3.8 -3.8,-1.8" fill="#fef08a" fill-opacity="0.7"/>
  </g>
  <text x="72" y="156" class="big-num">{total}</text>
  <text x="{rupee_label_x}" y="154" class="stat-lbl">RUPEES</text>

  <line x1="40" y1="174" x2="280" y2="174" stroke="#1e293b" stroke-width="1"/>
  <text x="40" y="195" class="stat-lbl">Longest Streak</text>
  <text x="280" y="195" text-anchor="end" class="stat-val">{metrics['longest_streak']} days</text>
  <text x="40" y="217" class="stat-lbl">Current Streak</text>
  <text x="280" y="217" text-anchor="end" class="stat-val">{metrics['current_streak']} days</text>
  <text x="40" y="239" class="stat-lbl">Peak Day</text>
  <text x="280" y="239" text-anchor="end" class="stat-val">{metrics['peak_count']} ({esc(metrics['peak_date'])})</text>
  <text x="40" y="261" class="stat-lbl">Active Days</text>
  <text x="280" y="261" text-anchor="end" class="stat-val">{metrics['active_days']} days</text>

  <!-- CARD 2: ACTIVITY BREAKDOWN -->
  <rect x="314" y="54" width="272" height="220" rx="10" fill="url(#cardGrad)" stroke="#1e3a5f" stroke-width="1.2"/>
  <text x="330" y="76" class="card-hdr">ACTIVITY BREAKDOWN</text>

  <!-- Zonai Stamina Wheel -->
  <g transform="translate(450, 125)">
    <circle cx="0" cy="0" r="{r_outer}" fill="none" stroke="#1e293b" stroke-width="6.5"/>
    <circle cx="0" cy="0" r="{r_outer}" fill="none" stroke="#22c55e" stroke-width="6.5" stroke-linecap="round" transform="rotate(-90)" class="stamina-outer"/>
    <circle cx="0" cy="0" r="{r_inner}" fill="none" stroke="#1e293b" stroke-width="5"/>
    <circle cx="0" cy="0" r="{r_inner}" fill="none" stroke="#38bdf8" stroke-width="5" stroke-linecap="round" transform="rotate(-90)" class="stamina-inner"/>
    <!-- Center Mini Triforce -->
    <polygon points="0,-12 -6.5,-0.5 6.5,-0.5" fill="#facc15"/>
    <polygon points="-6.5,-0.5 -13,11 0,11" fill="#eab308"/>
    <polygon points="6.5,-0.5 0,11 13,11" fill="#fef08a"/>
  </g>

  <line x1="330" y1="174" x2="570" y2="174" stroke="#1e293b" stroke-width="1"/>
  <text x="330" y="195" class="stat-lbl">&#9650; Commits</text>
  <text x="570" y="195" text-anchor="end" class="stat-val" style="fill:#fb7185;">{metrics['commits']}</text>
  <text x="330" y="217" class="stat-lbl">&#9650; PRs &amp; Reviews</text>
  <text x="570" y="217" text-anchor="end" class="stat-val" style="fill:#38bdf8;">{wisdom_total}</text>
  <text x="330" y="239" class="stat-lbl">&#9650; Private</text>
  <text x="570" y="239" text-anchor="end" class="stat-val" style="fill:#4ade80;">{metrics['restricted']}</text>
  <text x="330" y="261" class="stat-lbl">&#9670; Public Repos</text>
  <text x="570" y="261" text-anchor="end" class="stat-val" style="fill:#f5c542;">{metrics['public_repos']}</text>

  <!-- CARD 3: 12-MONTH ACTIVITY -->
  <rect x="604" y="54" width="272" height="220" rx="10" fill="url(#cardGrad)" stroke="#1e3a5f" stroke-width="1.2"/>
  <text x="620" y="76" class="card-hdr">12-MONTH ACTIVITY</text>
  <line x1="618" y1="236" x2="862" y2="236" stroke="#334155" stroke-width="1.2"/>
  {"".join(bars_svg)}
</svg>
"""


def build_divider_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 36" width="100%" role="img" aria-label="Hylian Triforce Section Divider">
  <defs>
    <linearGradient id="divLeft" gradientUnits="userSpaceOnUse" x1="30" y1="0" x2="412" y2="0">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0"/>
      <stop offset="70%" stop-color="#38bdf8" stop-opacity="0.75"/>
      <stop offset="100%" stop-color="#f5c542" stop-opacity="1"/>
    </linearGradient>
    <linearGradient id="divRight" gradientUnits="userSpaceOnUse" x1="488" y1="0" x2="870" y2="0">
      <stop offset="0%" stop-color="#f5c542" stop-opacity="1"/>
      <stop offset="30%" stop-color="#38bdf8" stop-opacity="0.75"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <style>
    .crest-glow { animation: crestPulse 3.5s ease-in-out infinite; transform-origin: 450px 18px; }
    @keyframes crestPulse { 0%, 100% { opacity: 0.85; transform: scale(0.97); } 50% { opacity: 1; transform: scale(1.04); } }
  </style>
  <rect x="30" y="17" width="382" height="2" rx="1" fill="url(#divLeft)"/>
  <rect x="488" y="17" width="382" height="2" rx="1" fill="url(#divRight)"/>
  <polygon points="412,18 420,13 428,18 420,23" fill="#38bdf8" opacity="0.9"/>
  <polygon points="472,18 480,13 488,18 480,23" fill="#38bdf8" opacity="0.9"/>
  <g class="crest-glow">
    <polygon points="450,5 443,17 457,17" fill="#fef08a"/>
    <polygon points="443,17 436,29 450,29" fill="#eab308"/>
    <polygon points="457,17 450,29 464,29" fill="#facc15"/>
  </g>
</svg>
"""


def main() -> None:
    regenerate_static = "--all" in sys.argv[1:]
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    user = fetch_github_data(USERNAME)
    metrics = compute_metrics(user)

    # Always refresh dynamic data SVGs
    outputs = {
        ASSETS_DIR / "zelda-3d-contrib.svg": build_3d_contrib_svg(user, metrics),
        ASSETS_DIR / "zelda-tracker.svg": build_tracker_svg(metrics),
    }

    # Preserve manual edits to static SVGs unless missing or --all is passed
    hero_path = ASSETS_DIR / "zelda-hero.svg"
    if regenerate_static or not hero_path.exists():
        outputs[hero_path] = build_hero_svg(metrics["login"])

    divider_path = ASSETS_DIR / "zelda-divider.svg"
    if regenerate_static or not divider_path.exists():
        outputs[divider_path] = build_divider_svg()

    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
        # Strictly validate XML structure
        ET.parse(path)

    print(
        f"Generated {len(outputs)} Zelda SVG(s) for @{metrics['login']}: "
        f"{metrics['total_contributions']} contributions across {metrics['weeks_count']} weeks "
        f"(active_days={metrics['active_days']}, peak={metrics['peak_count']} on {metrics['peak_date']}, "
        f"longest_streak={metrics['longest_streak']}d, current_streak={metrics['current_streak']}d)."
    )


if __name__ == "__main__":
    main()
