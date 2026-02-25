import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
from pathlib import Path
import yaml
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_trading.env.trading_env import TradingEnv


def train_one(cfg: dict, data_path: Path, out_dir: Path):
    env = DummyVecEnv([
        lambda: TradingEnv(
            str(data_path),
            window_size=int(cfg["window_size"]),
            commission_bps=float(cfg.get("commission_bps", float(cfg.get("transaction_cost", 0.0001)) * 10000.0)),
            risk_lambda=float(cfg.get("risk_lambda", 0.1)),
        )
    ])

    model = PPO(
        "MlpPolicy",
        env,
        verbose=1,
        learning_rate=float(cfg["learning_rate"]),
        gamma=float(cfg["gamma"]),
        n_steps=int(cfg["n_steps"]),
        batch_size=int(cfg["batch_size"]),
        tensorboard_log=str(cfg.get("tensorboard_log", "./tensorboard")),
    )

    model.learn(total_timesteps=int(cfg["total_timesteps"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save(out_dir / "model.zip")
    print(f"Model saved to {out_dir / 'model.zip'}")


def main():
    p = argparse.ArgumentParser(description="Train PPO for multiple symbols (Parquet files with .csv extension supported)")
    p.add_argument("--config", default="rl_trading/configs/ppo_config.yaml", help="Base YAML config")
    p.add_argument("--symbols", nargs="+", required=True, help="Symbols, e.g. EURUSD USDJPY GBPUSD")
    p.add_argument("--data_dir", default="rl_trading/data/cleaned", help="Directory containing *_cleaned.csv files")
    p.add_argument("--out_root", default="outputs/ppo_multi", help="Root directory to save models")
    args = p.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    data_dir = Path(args.data_dir).expanduser().resolve()
    out_root = Path(args.out_root).expanduser().resolve()

    for sym in args.symbols:
        fname = f"{sym}_cleaned.csv"
        data_path = data_dir / fname
        if not data_path.exists():
            raise FileNotFoundError(f"Missing data file: {data_path}")

        out_dir = out_root / sym
        print("\n" + "=" * 80)
        print(f"Training {sym} using {data_path}")
        print(f"Output -> {out_dir}")
        print("=" * 80)

        train_one(cfg, data_path, out_dir)


if __name__ == "__main__":
    main()
