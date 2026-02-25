import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
from pathlib import Path
import json
import yaml

from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv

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
    import numpy as np
    x = df[cols].astype(float).fillna(0.0)
    z = (x.to_numpy(dtype=float) - mu) / sd
    out = df.copy()
    out[cols] = z
    return out


def make_env(df, cfg, max_episode_steps=None):
    return DummyVecEnv([
        lambda: TradingEnv(
            df,
            window_size=int(cfg["window_size"]),
            action_mode=str(cfg.get("action_mode", "discrete3")),
            deadband=float(cfg.get("deadband", 0.02)),
            spread_cost_mult=float(cfg.get("spread_cost_mult", 0.5)),
            commission_bps=float(cfg.get("commission_bps", 0.0)),
            risk_lambda=float(cfg.get("risk_lambda", 0.0)),
            min_hold_steps=int(cfg.get("min_hold_steps", 0)),
            feature_prefix=cfg.get("feature_prefix"),
            feature_cols=cfg.get("feature_cols"),
            max_episode_steps=max_episode_steps,
        )
    ])


def main():
    p = argparse.ArgumentParser(description="Walk-forward train/test split and train PPO")
    p.add_argument("--config", default="rl_trading/configs/ppo_config.yaml")
    p.add_argument("--data", required=True, help="Path to *_cleaned.csv (Parquet)")
    p.add_argument("--out", required=True, help="Output dir")
    p.add_argument("--offline_data", default=None, help="Path to .npz dataset for offline RL")
    args = p.parse_args()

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

    if split.train.empty or split.test.empty:
        raise ValueError(f"Bad split: train_rows={len(split.train)} test_rows={len(split.test)} meta={split.meta}")

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "meta.json").write_text(json.dumps(split.meta, indent=2), encoding="utf-8")

    # --- Feature selection + scaling (fit on TRAIN only; apply to both train/test) ---
    feature_prefix = cfg.get("feature_prefix")
    allowlist = cfg.get("feature_allowlist_regex")
    denylist = cfg.get("feature_denylist_regex")
    max_features = cfg.get("max_features")

    # If prefix is set, select a deterministic subset (or all if no allowlist/max_features)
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
        # Persist feature list
        (out_dir / "feature_cols.json").write_text(json.dumps(selected, indent=2), encoding="utf-8")

        # Fit z-score on train, apply to both
        mu, sd = _zscore_fit(split.train, selected)
        split.train = _zscore_apply(split.train, selected, mu, sd)
        split.test = _zscore_apply(split.test, selected, mu, sd)
        (out_dir / "scaler.json").write_text(
            json.dumps({"type": "zscore", "cols": selected, "mean": mu.tolist(), "std": sd.tolist()}, indent=2),
            encoding="utf-8",
        )

        # Ensure env uses explicit feature cols (avoid re-scanning/parquet order differences)
        cfg = dict(cfg)
        cfg["feature_cols"] = selected

    # cap training episode length to keep optimization tractable
    train_env = make_env(split.train, cfg, max_episode_steps=int(cfg.get("train_episode_steps", 200_000)))

    algo_name = cfg.get("algo", "ppo").lower()
    
    if algo_name == "ppo":
        from stable_baselines3 import PPO
        model = PPO(
            "MlpPolicy",
            train_env,
            verbose=1,
            learning_rate=float(cfg["learning_rate"]),
            gamma=float(cfg["gamma"]),
            n_steps=int(cfg["n_steps"]),
            batch_size=int(cfg["batch_size"]),
            tensorboard_log=str(cfg.get("tensorboard_log", "./tensorboard")),
        )
    elif algo_name == "sac":
        from stable_baselines3 import SAC
        model = SAC(
            "MlpPolicy",
            train_env,
            verbose=1,
            learning_rate=float(cfg["learning_rate"]),
            gamma=float(cfg["gamma"]),
            buffer_size=int(cfg.get("buffer_size", 1_000_000)),
            learning_starts=int(cfg.get("learning_starts", 100)),
            batch_size=int(cfg["batch_size"]),
            tau=float(cfg.get("tau", 0.005)),
            train_freq=int(cfg.get("train_freq", 1)),
            gradient_steps=int(cfg.get("gradient_steps", 1)),
            ent_coef=str(cfg.get("ent_coef", "auto")),
            tensorboard_log=str(cfg.get("tensorboard_log", "./tensorboard")),
        )
    elif algo_name == "cql":
        from rl_trading.models.cql_sac import CQLSAC
        # Offline training requires a dataset
        if not args.offline_data:
            raise ValueError("Algo is CQL but no --offline_data provided.")
            
        model = CQLSAC(
            "MlpPolicy",
            train_env,
            verbose=1,
            learning_rate=float(cfg["learning_rate"]),
            gamma=float(cfg["gamma"]),
            buffer_size=int(cfg.get("buffer_size", 1_000_000)),
            batch_size=int(cfg["batch_size"]),
            tau=float(cfg.get("tau", 0.005)),
            gradient_steps=int(cfg.get("gradient_steps", 1)),
            ent_coef=str(cfg.get("ent_coef", "auto")),
            cql_alpha=float(cfg.get("cql_alpha", 1.0)),
            tensorboard_log=str(cfg.get("tensorboard_log", "./tensorboard")),
        )
        
        # Populate buffer
        model.populate_buffer(args.offline_data)
        
        # Offline learning
        model.learn_offline(total_timesteps=int(cfg["total_timesteps"]))
        
    else:
        raise ValueError(f"Unknown algo: {algo_name}")

    if algo_name != "cql":
        model.learn(total_timesteps=int(cfg["total_timesteps"]))
        
    model.save(out_dir / "model.zip")
    print(f"Saved model -> {out_dir / 'model.zip'}")


if __name__ == "__main__":
    main()
