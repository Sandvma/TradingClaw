from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional
from pathlib import Path
import pandas as pd
import numpy as np


@dataclass
class TimeSplit:
    train: pd.DataFrame
    test: pd.DataFrame
    meta: dict[str, Any]


def infer_point_size(close: np.ndarray) -> float:
    """
    Infer broker 'point' size from close prices.
    Goal: convert a 'spread' column expressed in points into price units.

    Heuristic:
    - Use a low quantile of absolute price changes to estimate tick size.
    - Convert to a power-of-10 step.

    This is a best-effort inference; if you know the instrument digits, prefer setting it explicitly.
    """
    x = np.asarray(close, dtype=float)
    if x.size < 3:
        return 1e-5
    diffs = np.abs(np.diff(x))
    diffs = diffs[np.isfinite(diffs) & (diffs > 0)]
    if diffs.size == 0:
        return 1e-5

    # Robust "typical small move"
    d = float(np.quantile(diffs, 0.05))
    if d <= 0 or not np.isfinite(d):
        return 1e-5

    # Map to nearest 10^{-k}
    k = int(round(-np.log10(d)))
    k = int(np.clip(k, 0, 8))
    point = 10.0 ** (-k)

    # sanity clamps
    point = float(np.clip(point, 1e-8, 1.0))
    return point


def _is_parquet_by_magic(path: Path) -> bool:
    """Return True if the file starts with Parquet magic bytes (PAR1).

    Nota práctica: en tu flujo actual hay archivos con extensión .csv que en realidad son Parquet.
    Este chequeo evita intentar leerlos como texto.
    """
    try:
        with path.open("rb") as f:
            return f.read(4) == b"PAR1"
    except OSError:
        return False


def load_parquet_any(path: str | Path) -> pd.DataFrame:
    """Carga datasets Parquet/CSV de forma robusta.

    Soporta el caso "archivo Parquet con nombre .csv" (detectado por magic bytes PAR1).

    Orden de intento:
    1) Si parece Parquet: pandas.read_parquet
       - Si falla por falta de engine (pyarrow/fastparquet), intenta polars si está instalado.
       - Si no hay engine disponible, falla con un error explícito.
    2) Si NO parece Parquet: pandas.read_csv
    """
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Data file not found: {p}")

    looks_parquet = (p.suffix.lower() == ".parquet") or _is_parquet_by_magic(p)

    if looks_parquet:
        # Try pandas first (requires pyarrow or fastparquet)
        try:
            return pd.read_parquet(p)
        except Exception as e_pandas:
            # Optional: polars fallback (no pandas parquet engine needed)
            try:
                import polars as pl  # type: ignore

                return pl.read_parquet(str(p)).to_pandas()
            except Exception as e_polars:
                raise ValueError(
                    "El archivo parece ser Parquet (PAR1), pero no se pudo leer. "
                    "Soluciones: instala 'pyarrow' o 'fastparquet' para pandas, o instala 'polars'. "
                    f"\nRuta: {p}\nError pandas: {e_pandas}\nError polars: {e_polars}"
                ) from e_pandas

    # CSV
    try:
        return pd.read_csv(p)
    except Exception as e:
        raise ValueError(f"Could not read {p} as CSV. Last error: {e}") from e


def _normalize_time_col(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(c).strip().lower() for c in out.columns]
    if "time" not in out.columns:
        if "datetime" in out.columns:
            out = out.rename(columns={"datetime": "time"})
        elif "date" in out.columns:
            out = out.rename(columns={"date": "time"})
    if "time" not in out.columns:
        raise ValueError("Dataset must contain a time/datetime/date column.")

    out["time"] = pd.to_datetime(out["time"], errors="coerce")
    out = out.dropna(subset=["time"]).sort_values("time").reset_index(drop=True)
    return out


def split_by_time(
    df: pd.DataFrame,
    *,
    train_start: Optional[str] = None,
    train_end: Optional[str] = None,
    test_start: Optional[str] = None,
    test_end: Optional[str] = None,
    test_frac: float = 0.2,
) -> TimeSplit:
    """
    Split a time-ordered dataframe into train/test.

    Modes:
    1) Explicit: provide train_start/train_end and/or test_start/test_end.
    2) Fractional: use last test_frac as test if explicit bounds not provided.

    Returns TimeSplit(train, test, meta).
    """
    df2 = _normalize_time_col(df)

    meta: dict[str, Any] = {
        "n_rows": int(len(df2)),
        "train_start": train_start,
        "train_end": train_end,
        "test_start": test_start,
        "test_end": test_end,
        "test_frac": float(test_frac),
    }

    t = df2["time"]

    # Build masks if any explicit bounds are provided
    any_explicit = any([train_start, train_end, test_start, test_end])

    if any_explicit:
        def _ts(x):
            return None if x is None else pd.to_datetime(x)

        tr_s = _ts(train_start) if train_start else None
        tr_e = _ts(train_end) if train_end else None
        te_s = _ts(test_start) if test_start else None
        te_e = _ts(test_end) if test_end else None

        if tr_s is None and te_s is None:
            # if only ends are given, default starts to min time
            tr_s = t.min()
        if tr_e is None and te_e is None:
            # if only starts are given, default ends to max time
            te_e = t.max()

        train_mask = pd.Series(True, index=df2.index)
        test_mask = pd.Series(True, index=df2.index)

        if tr_s is not None:
            train_mask &= (t >= tr_s)
        if tr_e is not None:
            train_mask &= (t <= tr_e)

        if te_s is not None:
            test_mask &= (t >= te_s)
        if te_e is not None:
            test_mask &= (t <= te_e)

        train = df2.loc[train_mask].copy()
        test = df2.loc[test_mask].copy()

        # If the two windows overlap (common mistake), enforce chronological separation
        if not train.empty and not test.empty:
            last_train_time = train["time"].max()
            test = test.loc[test["time"] > last_train_time].copy()

        meta.update({
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
            "train_time_min": None if train.empty else str(train["time"].min()),
            "train_time_max": None if train.empty else str(train["time"].max()),
            "test_time_min": None if test.empty else str(test["time"].min()),
            "test_time_max": None if test.empty else str(test["time"].max()),
            "mode": "explicit",
        })
        return TimeSplit(train=train.reset_index(drop=True), test=test.reset_index(drop=True), meta=meta)

    # Fractional split
    if not (0.0 < test_frac < 1.0):
        raise ValueError("test_frac must be between 0 and 1.")

    n = len(df2)
    cut = int(round(n * (1.0 - test_frac)))
    cut = max(1, min(n - 1, cut))

    train = df2.iloc[:cut].copy()
    test = df2.iloc[cut:].copy()

    meta.update({
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "train_time_min": str(train["time"].min()),
        "train_time_max": str(train["time"].max()),
        "test_time_min": str(test["time"].min()),
        "test_time_max": str(test["time"].max()),
        "mode": "fraction",
    })
    return TimeSplit(train=train.reset_index(drop=True), test=test.reset_index(drop=True), meta=meta)
