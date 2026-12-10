"""SmartJob V17.3.2: common (extracted from V17.3)."""
from datetime import datetime
from urllib.parse import urlsplit


def valid_url(url):
    try:
        p = urlsplit(url or '')
        return p.scheme in ('https', 'http') and bool(p.hostname)
    except ValueError:
        return False


def salary(d):
    low, high = d.get('min_amount'), d.get('max_amount')
    def fmt(v):
        try:
            return f'{float(v):,.2f}'.rstrip('0').rstrip('.')
        except (ValueError, TypeError):
            return ''
    lo, hi = fmt(low), fmt(high)
    if not (lo or hi):
        return 'Not stated'
    amount = f'{lo}–{hi}' if lo and hi and lo != hi else lo or hi
    return f"{d.get('currency') or ''} {amount} / {d.get('interval') or 'period not stated'}".strip()


def now_local():
    return datetime.now().astimezone().isoformat(timespec='seconds')
