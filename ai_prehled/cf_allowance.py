"""Estimate the shared Workers AI free allowance from locally accounted text requests."""
from datetime import timedelta, timezone

from telemetry import iso, meta, parse_stamp


# Neurons per million input/output tokens. Only single-rate text models are included.
# Source: https://developers.cloudflare.com/workers-ai/platform/pricing/ (2026-12-03).
NEURON_RATES = {
    "@cf/meta/llama-3.2-3b-instruct": (4625, 30475),
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": (26668, 204805),
    "@cf/meta/llama-3.1-8b-instruct-fp8-fast": (4119, 34868),
}
DAILY_NEURONS = 10_000


def cloudflare_allowance(db, account_id, now):
    """Return a local estimate, or None when the current UTC day cannot be priced."""
    now = now.astimezone(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = iso(midnight)
    try:
        age = now - parse_stamp(meta(db, "updated"))
    except (ValueError, TypeError):
        return None
    if not timedelta(0) <= age <= timedelta(minutes=5):
        return None

    # Connection IDs do not identify Cloudflare organizations. Only one unambiguous
    # connection is eligible, and history must cover the beginning of the UTC day.
    accounts = db.execute("SELECT id FROM accounts WHERE provider='cloudflare-ai'").fetchall()
    if len(accounts) != 1 or accounts[0][0] != account_id:
        return None
    if not db.execute("SELECT 1 FROM facts WHERE stamp<? LIMIT 1", (start,)).fetchone():
        return None
    rows = db.execute("""
        SELECT account,model,stamp,tin,tout FROM facts
        WHERE provider='cloudflare-ai' AND stamp>=?
    """, (start,))
    weighted_tokens = 0
    seen = False
    until = iso(now)
    for account, model, stamp, tin, tout in rows:
        if account != account_id or stamp > until:
            return None
        rates = NEURON_RATES.get(model.removeprefix("cloudflare-ai/"))
        if rates is None or type(tin) is not int or type(tout) is not int or min(tin, tout) < 0:
            return None
        if tin == 0 and tout == 0:
            # A zero-filled record can stand in for missing token accounting.
            return None
        weighted_tokens += tin * rates[0] + tout * rates[1]
        seen = True
    if not seen and not db.execute("""
        SELECT 1 FROM facts WHERE provider='cloudflare-ai' AND account=? AND stamp<? LIMIT 1
    """, (account_id, start)).fetchone():
        return None

    used = weighted_tokens / 1_000_000
    remaining = max(0, DAILY_NEURONS - used)
    return dict(used=used, total=DAILY_NEURONS, remaining=remaining,
                remaining_pct=100 * remaining / DAILY_NEURONS,
                reset=iso(midnight + timedelta(days=1)))
