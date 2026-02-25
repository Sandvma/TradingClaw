import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
from pathlib import Path
import json
import numpy as np
import pandas as pd

from stable_baselines3 import PPO

from rl_trading.data.dataset import load_parquet_any, split_by_time
from rl_trading.env.trading_env import TradingEnv
from rl_trading.utils.feature_select import select_feature_cols


def _zscore_fit(df, cols: list[str]):
    import numpy as np
    x = df[cols].astype(float).fillna(0.0)
    mu = x.mean(axis=0).to_numpy(dtype=float)
    sd = x.std(axis=0, ddof=0).to_numpy(dtype=float)
    sd[sd == 0] = 1.0
    return mu, sd


def _zscore_apply(df, cols: list[str], mu, sd):
    x = df[cols].astype(float).fillna(0.0)
    z = (x.to_numpy(dtype=float) - mu) / sd
    out = df.copy()
    out[cols] = z
    return out


def max_drawdown(equity: np.ndarray) -> float:
    peak = np.maximum.accumulate(equity)
    dd = (equity / peak) - 1.0
    return float(dd.min())


def sharpe(returns: np.ndarray, steps_per_year: float) -> float:
    r = returns[np.isfinite(returns)]
    if r.size < 2:
        return 0.0
    mu = r.mean()
    sd = r.std(ddof=1)
    if sd == 0:
        return 0.0
    return float((mu / sd) * np.sqrt(steps_per_year))


def run_episode(model, env: TradingEnv, max_steps: int | None = None):
    obs, _ = env.reset()
    done = False
    rows = []
    steps = 0
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, done, _, info = env.step(action)
        rows.append({**info, "reward": float(reward)})
        steps += 1
        if max_steps is not None and steps >= max_steps:
            break
    return pd.DataFrame(rows)


def main():
    p = argparse.ArgumentParser(description="Evaluate on test split and emit finance-style metrics")
    p.add_argument("--config", default="rl_trading/configs/ppo_config.yaml")
    p.add_argument("--model", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--max_steps", type=int, default=500_000)
    args = p.parse_args()

    import yaml

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    df = load_parquet_any(args.data)
    split = split_by_time(
        df,
        train_start=cfg.get("train_start"),
        train_end=cfg.get("train_end"),
        test_start=cfg.get("test_start"),
        test_end=cfg.get("test_end"),
        test_frac=float(cfg.get("test_frac", 0.2)),
    )

    # --- Feature selection + scaling (fit on TRAIN only; apply to test) ---
    feature_prefix = cfg.get("feature_prefix")
    allowlist = cfg.get("feature_allowlist_regex")
    denylist = cfg.get("feature_denylist_regex")
    max_features = cfg.get("max_features")

    selected = None
    if feature_prefix or allowlist or denylist or max_features:
        selected = select_feature_cols(
            split.train.columns,
            feature_prefix=feature_prefix,
            allowlist_regex=allowlist,
            denylist_regex=denylist,
            max_features=max_features,
        )
        if not selected:
            raise ValueError("No features selected. Check feature_prefix/allowlist/denylist/max_features")
        mu, sd = _zscore_fit(split.train, selected)
        split.test = _zscore_apply(split.test, selected, mu, sd)
        cfg = dict(cfg)
        cfg["feature_cols"] = selected

    test_df = split.test
    if test_df.empty:
        raise ValueError("Empty test split")

    env = TradingEnv(
        test_df,
        window_size=int(cfg["window_size"]),
        action_mode=str(cfg.get("action_mode", "discrete3")),
        deadband=float(cfg.get("deadband", 0.02)),
        spread_cost_mult=float(cfg.get("spread_cost_mult", 0.5)),
        commission_bps=float(cfg.get("commission_bps", 0.0)),
        risk_lambda=float(cfg.get("risk_lambda", 0.0)),
        min_hold_steps=int(cfg.get("min_hold_steps", 0)),
        feature_prefix=cfg.get("feature_prefix"),
        feature_cols=cfg.get("feature_cols"),
        max_episode_steps=int(cfg.get("test_episode_steps", 500_000)),
    )

    algo_name = cfg.get("algo", "ppo").lower()
    
    if algo_name == "ppo":
        model = PPO.load(args.model)
    elif algo_name == "sac":
        from stable_baselines3 import SAC
        model = SAC.load(args.model)
    else:
        raise ValueError(f"Unknown algo: {algo_name}")
        
    ep = run_episode(model, env, max_steps=int(args.max_steps))

    # Equity curve from log-equity
    equity = np.exp(ep["equity_log"].to_numpy(dtype=float))
    # per-step "return" as reward (log-equity increment)
    rets = ep["pnl_log"].to_numpy(dtype=float)

    # Rough annualization: 1-min bars => 252*24*60
    steps_per_year = float(cfg.get("steps_per_year", 252 * 24 * 60))

    metrics = {
        **split.meta,
        "steps": int(len(ep)),
        "equity_end": float(equity[-1]) if len(equity) else 1.0,
        "equity_return": float(equity[-1] - 1.0) if len(equity) else 0.0,
        "max_drawdown": max_drawdown(equity) if len(equity) else 0.0,
        "sharpe": sharpe(rets, steps_per_year),
        "turnover": float(np.abs(np.diff(ep["position"].fillna(0.0).to_numpy(dtype=float))).sum()) if len(ep) > 1 else 0.0,
        "avg_spread_cost": float(ep["spread_cost"].mean()) if len(ep) else 0.0,
        "avg_commission_cost": float(ep["commission_cost"].mean()) if len(ep) else 0.0,
    }

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    ep.to_parquet(out_dir / "episode.parquet", index=False)

    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
