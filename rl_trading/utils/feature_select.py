from __future__ import annotations

import re
from typing import Iterable


def select_feature_cols(
    cols: Iterable[str],
    *,
    feature_prefix: str | None = None,
    allowlist_regex: list[str] | None = None,
    denylist_regex: list[str] | None = None,
    max_features: int | None = None,
) -> list[str]:
    """Select feature columns deterministically.

    1) Start from prefix match if feature_prefix given, else use all.
    2) Apply allowlist regex (if provided): keep if matches ANY.
    3) Apply denylist regex (if provided): drop if matches ANY.
    4) Sort for determinism.
    5) Truncate to max_features (if provided).
    """

    cols = list(cols)

    if feature_prefix:
        base = [c for c in cols if str(c).startswith(feature_prefix)]
    else:
        base = cols[:]

    if allowlist_regex:
        pats = [re.compile(p) for p in allowlist_regex]
        base = [c for c in base if any(p.search(c) for p in pats)]

    if denylist_regex:
        pats = [re.compile(p) for p in denylist_regex]
        base = [c for c in base if not any(p.search(c) for p in pats)]

    base = sorted(dict.fromkeys(base))

    if max_features is not None:
        base = base[: int(max_features)]

    return base
