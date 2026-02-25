import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_trading.env.trading_env import TradingEnv

def evaluate(model_path, data_path, window_size, episodes=10, max_steps=20000, algo="ppo"):
    """Quick evaluation.

    Note: datasets can be millions of rows; we cap steps per episode to keep this fast.
    """
    if algo == "ppo":
        model = PPO.load(model_path)
    elif algo == "sac":
        # SAC requires custom objects sometimes if we saved using different pickle protocol, 
        # but usually .load() is fine.
        from stable_baselines3 import SAC
        model = SAC.load(model_path)
    else:
        raise ValueError(f"Unknown algo: {algo}")

    env = DummyVecEnv([lambda: TradingEnv(str(data_path), window_size=window_size, action_mode="continuous" if algo=="sac" else "discrete3")])

    total_reward = 0.0
    total_steps = 0

    for _ep in range(episodes):
        obs = env.reset()
        done = False
        steps = 0
        while not done and steps < max_steps:
            action, _states = model.predict(obs, deterministic=True)
            obs, reward, done, info = env.step(action)
            total_reward += float(reward.mean())
            steps += 1
            total_steps += 1

    avg_reward = total_reward / max(1, episodes)
    avg_reward_per_step = total_reward / max(1, total_steps)
    print(f"Average reward over {episodes} episodes (capped @ {max_steps} steps): {avg_reward:.6f}")
    print(f"Average reward per step: {avg_reward_per_step:.10f}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate a trained PPO model")
    parser.add_argument("--model", required=True, help="Path to saved model zip")
    parser.add_argument("--data", required=True, help="Path to parquet data file")
    parser.add_argument("--window", type=int, default=50)
    parser.add_argument("--episodes", type=int, default=10)
    parser.add_argument("--max_steps", type=int, default=20000)
    parser.add_argument("--algo", default="ppo", help="Algorithm: ppo | sac")
    args = parser.parse_args()
    evaluate(args.model, args.data, args.window, args.episodes, args.max_steps, algo=args.algo)
