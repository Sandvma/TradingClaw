
import sys, os
import numpy as np
import argparse
from pathlib import Path
import yaml
from tqdm import tqdm

# Add repo root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from stable_baselines3.common.buffers import ReplayBuffer
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_trading.env.trading_env import TradingEnv
from rl_trading.data.dataset import load_parquet_any


def heuristic_policy(obs, env):
    """
    Simple trend following heuristic:
    - If return is positive (last step), buy/hold long (1.0).
    - If return is negative, sell/hold short (-1.0).
    - Add some noise.
    """
    # obs structure depends on env. attributes. 
    # In TradingEnv, last element is position.
    # Feats are: ret, hl, oc, spread, vol.
    # We can try to peek at the env's current data or just use the obs if we know the index.
    
    # Let's use a simpler random-biased approach
    # 70% chance to follow the sign of the last return
    # 30% random
    
    # We need to reverse engineer obs to get 'ret' or just use env.df directly if we had access.
    # But here we only have obs. 
    # The env puts 'ret' at index 0 of the feature vector (repeated window_size times).
    # The observation is flat: [f1_t-w, f2_t-w, ..., f1_t, ..., pos]
    # Actually checking TradingEnv._get_observation:
    # obs = w.flatten() + position. 
    # n_features = 5. window_size = 50.
    # So the last feature vector is at obs[-(5+1):-1] roughly.
    
    # For simplicity, let's just do a random policy with some persistence.
    return np.random.uniform(-1, 1, size=(1,))


def generate_dataset(data_path, output_path, config_path, buffer_size=100_000):
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Use a large window of data (e.g. train split)
    df = load_parquet_any(data_path)
    
    # Create Env
    env = TradingEnv(
        df,
        window_size=int(cfg["window_size"]),
        action_mode="continuous",  # Offline RL usually fits continuous policies
        deadband=float(cfg.get("deadband", 0.02)),
        spread_cost_mult=float(cfg.get("spread_cost_mult", 0.5)),
        commission_bps=float(cfg.get("commission_bps", 0.0)),
        risk_lambda=float(cfg.get("risk_lambda", 0.0)),
    )
    
    # Create ReplayBuffer
    # We need to know observation shape and action shape
    import gymnasium as gym
    
    # Dummy buffer needs a dummy model-like object or just manual fill
    # SB3 ReplayBuffer requires: buffer_size, observation_space, action_space
    buffer = ReplayBuffer(
        buffer_size,
        env.observation_space,
        env.action_space,
        device="cpu",
        handle_timeout_termination=False
    )

    obs, _ = env.reset()
    
    print(f"Generating {buffer_size} transitions from {data_path}...")
    
    for _ in tqdm(range(buffer_size)):
        # Mixed Policy:
        # 40% Random
        # 40% Buy and Hold (1.0)
        # 20% Sell and Hold (-1.0)
        # This ensures we cover the state space but also have some "good" trajectories (trends)
        
        rand = np.random.random()
        if rand < 0.4:
            action = env.action_space.sample()
        elif rand < 0.8:
            action = np.array([1.0], dtype=np.float32) # Long
        else:
            action = np.array([-1.0], dtype=np.float32) # Short (+ noise potentially)

        next_obs, reward, done, _, info = env.step(action)
        
        # Add to buffer
        buffer.add(obs, next_obs, action, reward, done, [info])
        
        obs = next_obs
        if done:
            obs, _ = env.reset()

    # Save buffer
    print(f"Saving buffer to {output_path}...")
    
    if buffer.full:
        pos = buffer.buffer_size
    else:
        pos = buffer.pos
        
    np.savez_compressed(
        output_path,
        observations=buffer.observations[:pos],
        actions=buffer.actions[:pos],
        rewards=buffer.rewards[:pos],
        next_observations=buffer.next_observations[:pos],
        dones=buffer.dones[:pos]
    )
    print(f"Saved {pos} transitions.")
    print("Done.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--config", default="configs/sac_config.yaml")
    parser.add_argument("--size", type=int, default=100_000)
    args = parser.parse_args()
    
    generate_dataset(args.data, args.out, args.config, args.size)
