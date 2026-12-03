"""Deliberately peeking feature — the negative test for the as-of guard (INV-16).

TEST_PLAN §6 requires a negative test: a feature that deliberately looks into
the future MUST be caught by the guard. A passing guard proves nothing unless
it can fail, so this module ships one such feature.

It is deliberately NOT registered in any default registry and MUST NOT be
registered: it exists to be run against `atr.features.asof.assert_as_of_safe`,
which must raise `LeakageGuardError` for it.

May import `common`, `config`, `storage` (ARCHITECTURE §3).
"""

from __future__ import annotations

import pandas as pd


class PeekingFeature:
    """A feature that reads the *next* bar, i.e. the future (INV-16).

    It satisfies the :class:`atr.features.registry.Feature` protocol so it can
    be handed to the harness exactly like a real feature.
    """

    id = "CANARY-PEEK"
    name = "peeking_canary"
    unit = "fraction"
    window = 2
    min_periods = 2

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the return implied by the *next* bar's close.

        Row `i` uses ``close_{i+1}``, which is only known after bar `i+1`
        closes. The last row of any frame is null because no next bar exists.
        """
        close = bars["close"].astype("float64")
        next_close = close.shift(-1)
        return close / next_close - 1.0
