"""Daily report: Search Console + GA4, compared with the last good run,
with a monthly goal scorecard."""
from __future__ import annotations

import datetime as dt
import html

from . import state


def pct_change(new: float, old: float | None) -> str:
    if old in (None, 0):
        return "–"
    ch = (new - old) / old * 100
    return f"{'+' if ch >= 0 else ''}{ch:.0f}%"


def scorecard(cfg, ga4: dict, today: dt.date | None = None) -> dict:
    """Progress toward monthly goals, with a simple linear pace check."""
    today = today or dt.date.today()
    goals = cfg.goals or {}
    rows = []
    for key, label in (("organic_users", "Organic users (28d)"), ("signups", "Organic signups (28d)")):
        target = goals.get(f"{key}_target")
        base = goals.get(f"{key}_baseline")
        actual = ga4.get(key) if not ga4.get("skipped") else None
        if target is None:
            continue
        status = "no data"
        if actual is not None and base is not None and goals.get("start") and goals.get("end"):
            start = dt.date.fromisoformat(str(goals["start"]))
            end = dt.date.fromisoformat(str(goals["end"]))
            frac = min(max((today - start).days / max((end - start).days, 1), 0), 1)
            expected = base + (target - base) * frac
            status = "on track" if actual >= expected else "behind"
            rows.append(dict(label=label, baseline=base, target=target, actual=actual,
                             expected=round(expected), status=status))
        else:
            rows.append(dict(label=label, baseline=base, target=target, actual=actual,
                             expected=None, status=status))
    return {"rows": rows}


def build(cfg, gsc28: dict, gsc7: dict, ga4: dict, previous: dict | None) -> dict:
    prev28 = (previous or {}).get("gsc28", {})
    return {
        "generated": dt.datetime.now().isoformat(timespec="minutes"),
        "gsc28": gsc28,
        "gsc7": gsc7,
        "ga4": ga4,
        "scorecard": scorecard(cfg, ga4),
        "changes": {
            k: pct_change(gsc28.get("non_brand", {}).get(k, 0), prev28.get("non_brand", {}).get(k))
            for k in ("clicks", "impressions")
        },
    }


def _table(rows, cols):
    head = "".join(f"<th align=left>{html.escape(c)}</th>" for c in cols)
    body = ""
    for r in rows:
        cells = []
        for c in cols:
            v = r.get(c, "")
            if isinstance(v, float):
                v = f"{v:.3f}" if c == "ctr" else f"{v:.1f}"
            cells.append(f"<td>{html.escape(str(v))}</td>")
        body += "<tr>" + "".join(cells) + "</tr>"
    return f"<table cellpadding=4 style='border-collapse:collapse;font-size:13px'><tr>{head}</tr>{body}</table>"


def render(cfg, rep: dict) -> str:
    g28, g7, ga = rep["gsc28"], rep["gsc7"], rep["ga4"]
    parts = [f"<h2>{html.escape(cfg.site_name)} · SEO daily report</h2>",
             f"<p style='color:#666'>Search Console {g28['start']} to {g28['end']}</p>"]
    warns = ga.get("warnings", [])
    if warns:
        parts.append("<p style='color:#b00'><b>Warnings:</b> " + " ".join(map(html.escape, warns)) + "</p>")
    sc = rep["scorecard"]["rows"]
    if sc:
        parts.append("<h3>Goal scorecard</h3>" + _table(sc, ["label", "baseline", "expected", "actual", "target", "status"]))
    summary = [
        dict(window="28 days", segment="Non-brand", **g28["non_brand"]),
        dict(window="28 days", segment="Brand", **g28["brand"]),
        dict(window="7 days", segment="Non-brand", **g7["non_brand"]),
        dict(window="7 days", segment="Brand", **g7["brand"]),
    ]
    parts.append("<h3>Search Console</h3>" + _table(summary, ["window", "segment", "clicks", "impressions", "ctr", "position"]))
    ch = rep["changes"]
    parts.append(f"<p>Non-brand vs last report: clicks {ch['clicks']}, impressions {ch['impressions']}</p>")
    parts.append("<h3>Top queries (28d)</h3>" + _table(g28["top_queries"], ["query", "clicks", "impressions", "position"]))
    parts.append("<h3>Top pages (28d)</h3>" + _table(g28["top_pages"], ["page", "clicks", "impressions", "position"]))
    if not ga.get("skipped"):
        parts.append(f"<h3>GA4 (28d)</h3><p>Organic users {ga['organic_users']} · organic sessions "
                     f"{ga['organic_sessions']} · signups {ga['signups']}</p>")
    return "\n".join(parts)


def run_daily(cfg, gsc_mod=None, ga4_mod=None, send=None) -> dict:
    from . import ga4 as _ga4, gsc as _gsc, mailer

    gsc_mod, ga4_mod, send = gsc_mod or _gsc, ga4_mod or _ga4, send or mailer.send
    previous = state.read(cfg, "last_daily.json")
    gsc28 = gsc_mod.pull_window(cfg, 28)
    gsc7 = gsc_mod.pull_window(cfg, 7)
    try:
        ga = ga4_mod.pull(cfg)
    except Exception as e:  # GA4 trouble should not kill the report
        ga = {"skipped": True, "warnings": [f"GA4 failed: {e}"]}
    rep = build(cfg, gsc28, gsc7, ga, previous)
    html_out = render(cfg, rep)
    (cfg.root / "reports").mkdir(exist_ok=True)
    (cfg.root / "reports" / f"daily-{dt.date.today()}.html").write_text(html_out)
    state.write(cfg, "last_daily.json", rep)
    send(cfg.report_to, f"{cfg.site_name} SEO daily · {dt.date.today()}", html_out)
    return rep
