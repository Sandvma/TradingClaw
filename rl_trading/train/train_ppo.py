import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
import yaml
from pathlib import Path
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_trading.env.trading_env import TradingEnv

def main():
    parser = argparse.ArgumentParser(description="Train PPO on trading env")
    parser.add_argument("--config", default="rl_trading/configs/ppo_config.yaml", help="Path to YAML config")
    args = parser.parse_args()

    with open(args.config, "r") as f:
        cfg = yaml.safe_load(f)

    data_path = Path(cfg["data_path"]).expanduser().resolve()
    env = DummyVecEnv([lambda: TradingEnv(str(data_path), window_size=cfg["window_size"])])

    model = PPO(
        "MlpPolicy",
        env,
        verbose=1,
        learning_rate=cfg["learning_rate"],
        gamma=cfg["gamma"],
        n_steps=cfg["n_steps"],
        batch_size=cfg["batch_size"],
        tensorboard_log=cfg.get("tensorboard_log", "./tensorboard"),
    )
    model.learn(total_timesteps=cfg["total_timesteps"])
    out_dir = Path(cfg.get("output_dir", "outputs/ppo"))
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save(out_dir / "model.zip")
    print(f"Model saved to {out_dir / 'model.zip'}")

if __name__ == "__main__":
    main()
