"""Expanding-window walk-forward splits by DATE (all symbols share the calendar).

For each fold the test block is a contiguous range of dates. Training uses only dates before
the test block, minus a purge gap of `horizon` dates, because a training label at date d looks
`horizon` bars ahead and would otherwise overlap the test period.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Fold:
    train_idx: np.ndarray
    test_idx: np.ndarray
    train_end: object
    test_start: object
    test_end: object


def walk_forward_splits(dates: pd.Series, horizon: int, n_folds: int = 5, min_train_dates: int = 120) -> list[Fold]:
    uniq = np.array(sorted(pd.unique(dates)))
    remaining = len(uniq) - min_train_dates
    if remaining < n_folds * 5:
        raise ValueError(f"Not enough history: {len(uniq)} dates, need > {min_train_dates + n_folds * 5}")
    size = remaining // n_folds
    folds = []
    dvals = dates.to_numpy()
    for k in range(n_folds):
        t0 = min_train_dates + k * size
        t1 = len(uniq) if k == n_folds - 1 else t0 + size
        train_last = t0 - horizon  # purge: drop the last `horizon` dates before the test block
        if train_last <= 0:
            continue
        train_dates = set(uniq[:train_last])
        test_dates = set(uniq[t0:t1])
        train_idx = np.flatnonzero([d in train_dates for d in dvals])
        test_idx = np.flatnonzero([d in test_dates for d in dvals])
        folds.append(Fold(train_idx, test_idx, uniq[train_last - 1], uniq[t0], uniq[t1 - 1]))
    return folds
