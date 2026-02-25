import argparse
import os
import sys
from pathlib import Path

import polars as pl
import yaml


def main():
    p = argparse.ArgumentParser(description="Build RL feature-store from M15 parquet using DMRI_Extractor feature pipeline")
    p.add_argument("--infile", required=True, help="Input M15 parquet (time/open/high/low/close/volume/spread)")
    p.add_argument("--outfile", required=True, help="Output parquet path")
    p.add_argument(
        "--dmri_root",
        default=r"C:\\Users\\svmal\\DMRI_Extractor",
        help="Path to DMRI_Extractor repo",
    )
    p.add_argument("--pipeline", default=r"rl_trading\\configs\\dmri_m15_min.yaml", help="Pipeline yaml (relative to clawd root)")
    p.add_argument("--prefix", default="dmri_", help="Prefix for generated feature columns")
    args = p.parse_args()

    clawd_root = Path(__file__).resolve().parents[2]
    dmri_root = Path(args.dmri_root).resolve()
    pipeline_path = (clawd_root / args.pipeline).resolve()

    if not dmri_root.exists():
        raise FileNotFoundError(f"DMRI root not found: {dmri_root}")
    if not pipeline_path.exists():
        raise FileNotFoundError(f"Pipeline config not found: {pipeline_path}")

    # Make DMRI importable
    sys.path.insert(0, str(dmri_root))

    from features.pipeline import FeaturePipeline  # type: ignore

    cfg = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))

    # Rewrite DMRI container config paths to absolute paths under dmri_root
    gen = cfg.get("feature_generation", {}) or {}
    cc = gen.get("container_configs", []) or []
    abs_cc = []
    for rel in cc:
        rel = str(rel)
        # If already absolute, keep
        if os.path.isabs(rel):
            abs_cc.append(rel)
        else:
            abs_cc.append(str((dmri_root / rel).resolve()))
    gen["container_configs"] = abs_cc
    cfg["feature_generation"] = gen

    # DMRI expects capitalized OHLCV and a 'Date' column.
    df = pl.read_parquet(args.infile)

    # Normalize and ensure Volume exists
    cols = {c.lower(): c for c in df.columns}
    time_col = cols.get("time")
    if not time_col:
        raise ValueError(f"Input must contain 'time' column. Columns={df.columns}")

    def get(col):
        c = cols.get(col)
        return pl.col(c) if c else None

    # Build a DMRI-compatible frame by selecting/renaming from the input.
    select_cols = [
        pl.col(time_col).alias("Date"),
        pl.col(cols["open"]).alias("Open"),
        pl.col(cols["high"]).alias("High"),
        pl.col(cols["low"]).alias("Low"),
        pl.col(cols["close"]).alias("Close"),
    ]

    if "volume" in cols:
        select_cols.append(pl.col(cols["volume"]).alias("Volume"))
    else:
        select_cols.append(pl.lit(0.0).alias("Volume"))

    # Keep spread if present (optional)
    if "spread" in cols:
        select_cols.append(pl.col(cols["spread"]).alias("spread"))

    out = df.select(select_cols)

    # Run DMRI pipeline (no selection, no labels)
    pipe = FeaturePipeline(cfg)
    df_feat, meta = pipe.execute(out, out)

    # Build final df for RL: lowercase base columns + prefixed features
    base = df_feat.select([
        pl.col("Date").alias("time"),
        pl.col("Open").alias("open"),
        pl.col("High").alias("high"),
        pl.col("Low").alias("low"),
        pl.col("Close").alias("close"),
        pl.col("Volume").alias("volume"),
    ])

    # Preserve spread from the input (DMRI pipeline may drop it)
    if "spread" in out.columns:
        base = base.join(out.select([pl.col("Date").alias("time"), pl.col("spread")]), on="time", how="left")

    # Feature columns: everything except essentials
    essentials = {"Date", "Open", "High", "Low", "Close", "Volume", "spread"}
    feat_cols = [c for c in df_feat.columns if c not in essentials]

    feats = df_feat.select([pl.col(c).alias(args.prefix + c) for c in feat_cols])

    final = pl.concat([base, feats], how="horizontal")
    out_path = Path(args.outfile)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.write_parquet(str(out_path))

    # Write metadata alongside
    meta_path = out_path.with_suffix(out_path.suffix + ".meta.json")
    import json

    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    print(f"Wrote feature store rows={final.height:,} cols={len(final.columns)} -> {out_path}")
    print(f"Meta -> {meta_path}")


if __name__ == "__main__":
    main()
