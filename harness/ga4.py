"""GA4 Data API: organic users, signups and a health check on page_view."""
from __future__ import annotations

from .google_auth import credentials

SCOPES = ["https://www.googleapis.com/auth/analytics.readonly"]


def client():
    from google.analytics.data_v1beta import BetaAnalyticsDataClient

    return BetaAnalyticsDataClient(credentials=credentials(SCOPES))


def _host_filter(hostnames):
    from google.analytics.data_v1beta.types import Filter, FilterExpression

    if not hostnames:
        return None
    return FilterExpression(
        filter=Filter(field_name="hostName", in_list_filter=Filter.InListFilter(values=list(hostnames)))
    )


def run(cli, property_id, start, end, dimensions, metrics, hostnames=None):
    from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, RunReportRequest

    req = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[Dimension(name=d) for d in dimensions],
        metrics=[Metric(name=m) for m in metrics],
        dimension_filter=_host_filter(hostnames),
    )
    resp = cli.run_report(req)
    out = []
    for row in resp.rows:
        rec = {d: v.value for d, v in zip(dimensions, row.dimension_values)}
        rec.update({m: float(v.value) for m, v in zip(metrics, row.metric_values)})
        out.append(rec)
    return out


def summarize(channel_rows: list[dict], event_rows: list[dict], signup_event: str) -> dict:
    organic = next((r for r in channel_rows if r.get("sessionDefaultChannelGroup") == "Organic Search"), {})
    events = {r["eventName"]: r["eventCount"] for r in event_rows}
    warnings = []
    if events.get("page_view", 0) == 0:
        warnings.append("page_view is not firing: traffic numbers are unreliable.")
    return {
        "organic_users": int(organic.get("totalUsers", 0)),
        "organic_sessions": int(organic.get("sessions", 0)),
        "all_users": int(sum(r.get("totalUsers", 0) for r in channel_rows)),
        "signups": int(events.get(signup_event, 0)),
        "events": events,
        "warnings": warnings,
    }


def pull(cfg, start="28daysAgo", end="yesterday", cli=None) -> dict:
    if not cfg.ga4_property_id:
        return {"skipped": True, "warnings": ["ga4_property_id not set"]}
    cli = cli or client()
    channels = run(cli, cfg.ga4_property_id, start, end,
                   ["sessionDefaultChannelGroup"], ["totalUsers", "sessions"], cfg.ga4_hostnames)
    events = run(cli, cfg.ga4_property_id, start, end, ["eventName"], ["eventCount"], cfg.ga4_hostnames)
    return summarize(channels, events, cfg.signup_event)
