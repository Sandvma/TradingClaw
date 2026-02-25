
import sys
import argparse
import pandas as pd
import numpy as np
import json
import yaml

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pathlib import Path
from stable_baselines3 import PPO, SAC
from stable_baselines3.common.vec_env import DummyVecEnv

# Add repo root

from rl_trading.env.trading_env import TradingEnv
from rl_trading.data.dataset import load_parquet_any, split_by_time
from rl_trading.models.cql_sac import CQLSAC

def train_ppo(env, total_timesteps, config):
    model = PPO(
        "MlpPolicy",
        env,
        verbose=1,
        learning_rate=float(config["learning_rate"]),
        gamma=float(config["gamma"]),
        n_steps=int(config["n_steps"]),
        batch_size=int(config["batch_size"]),
        ent_coef=0.0, # PPO usually standard
        tensorboard_log=str(config.get("tensorboard_log", "./tensorboard")),
    )
    model.learn(total_timesteps=total_timesteps)
    return model

def train_sac(env, total_timesteps, config):
    model = SAC(
        "MlpPolicy",
        env,
        verbose=1,
        learning_rate=float(config["learning_rate"]),
        gamma=float(config["gamma"]),
        buffer_size=int(config["buffer_size"]),
        batch_size=int(config["batch_size"]),
        tau=float(config["tau"]),
        ent_coef=str(config.get("ent_coef", "auto")),
        tensorboard_log=str(config.get("tensorboard_log", "./tensorboard")),
    )
    model.learn(total_timesteps=total_timesteps)
    return model

def train_cql(env, total_timesteps, config, offline_data_path):
    model = CQLSAC(
        "MlpPolicy",
        env,
        verbose=1,
        learning_rate=float(config["learning_rate"]),
        gamma=float(config["gamma"]),
        buffer_size=int(config["buffer_size"]),
        batch_size=int(config["batch_size"]),
        tau=float(config["tau"]),
        ent_coef=str(config.get("ent_coef", "auto")),
        cql_alpha=float(config.get("cql_alpha", 1.0)),
        tensorboard_log=str(config.get("tensorboard_log", "./tensorboard")),
    )
    # Load offline data
    model.populate_buffer(offline_data_path)
    # Train offline
    model.learn_offline(total_timesteps=total_timesteps)
    return model

def evaluate(model, df, config, name, steps=None):
    env = TradingEnv(
        df,
        window_size=int(config["window_size"]),
        action_mode=str(config.get("action_mode", "continuous")), # Evaluation always continuous if possible or match training
        deadband=float(config.get("deadband", 0.0)),
        spread_cost_mult=float(config.get("spread_cost_mult", 1.0)),
        commission_bps=float(config.get("commission_bps", 0.0)),
        risk_lambda=float(config.get("risk_lambda", 0.0)),
    )
    
    obs, _ = env.reset()
    done = False
    total_reward = 0
    equity = [1.0]
    
    max_steps = steps if steps is not None else len(df)
    current_step = 0
    
    while not done and current_step < max_steps:
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, done, _, info = env.step(action)
        total_reward += reward
        equity.append(np.exp(info['equity_log']))
        current_step += 1
        
    equity = np.array(equity)
    returns = np.diff(equity) / equity[:-1]
    
    sharpe = 0.0
    if returns.std() > 0:
        sharpe = (returns.mean() / returns.std()) * np.sqrt(252*24*60) # roughly 1 min bars
        
    mdd = (equity / np.maximum.accumulate(equity) - 1).min()
    
    return {
        "Model": name,
        "Total Return": float(equity[-1] - 1.0),
        "Sharpe": float(sharpe),
        "MDD": float(mdd),
        "Steps": len(equity)
    }

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--steps", type=int, default=100000)
    p.add_argument("--eval_steps", type=int, default=100000)
    p.add_argument("--offline_data", required=True, help="Path to offline dataset for CQL")
    args = p.parse_args()
    
    # Configs (hardcoded or loaded)
    # We use a mix for simplicity
    base_config = {
        "window_size": 50,
        "learning_rate": 3e-4,
        "gamma": 0.99,
        "batch_size": 256,
        "n_steps": 2048,
        "buffer_size": 1000000,
        "tau": 0.005,
        "ent_coef": "auto",
        "action_mode": "continuous", # Benchmark on continuous mostly
        "deadband": 0.02,
        "spread_cost_mult": 0.5,
        "commission_bps": 0.0,
        "risk_lambda": 0.01
    }
    
    # Load Data
    df = load_parquet_any(args.data)
    
    # Split: Train (2015-2020), Test (2021)
    # Or just use last 20%
    train_size = int(len(df) * 0.8)
    train_df = df.iloc[:train_size]
    test_df = df.iloc[train_size:]
    
    print(f"Train size: {len(train_df)}, Test size: {len(test_df)}")
    
    output_dir = Path(args.out)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    results = []
    
    # Filter config for env
    env_keys = ["window_size", "action_mode", "deadband", "spread_cost_mult", "commission_bps", "risk_lambda"]
    env_config = {k:v for k,v in base_config.items() if k in env_keys}

    # 1. PPO (Baseline)
    # Note: PPO usually needs discrete, but SB3 PPO supports continuous box too.
    # Let's try PPO continuous. 
    print("\nTraining PPO (Continuous)...")
    env_ppo = TradingEnv(train_df, **env_config)
    model_ppo = train_ppo(env_ppo, args.steps, base_config)
    res_ppo = evaluate(model_ppo, test_df, base_config, "PPO", steps=args.eval_steps)
    results.append(res_ppo)
    model_ppo.save(output_dir / "ppo_model")
    
    # 2. SAC
    print("\nTraining SAC...")
    env_sac = TradingEnv(train_df, **env_config)
    model_sac = train_sac(env_sac, args.steps, base_config)
    res_sac = evaluate(model_sac, test_df, base_config, "SAC", steps=args.eval_steps)
    results.append(res_sac)
    model_sac.save(output_dir / "sac_model")
    
    # 3. CQL
    print("\nTraining CQL (Offline)...")
    # For CQL we need the offline dataset. We assume the passed dataset matches the train split roughly.
    # Or we verify/regenerate. For now, trust the user provided path.
    env_cql = TradingEnv(train_df, **env_config)
    model_cql = train_cql(env_cql, args.steps, base_config, args.offline_data)
    res_cql = evaluate(model_cql, test_df, base_config, "CQL", steps=args.eval_steps)
    results.append(res_cql)
    model_cql.save(output_dir / "cql_model")
    
    # Report
    res_df = pd.DataFrame(results)
    print("\nBenchmark Results:")
    print(res_df)
    
    res_df.to_csv(output_dir / "benchmark_results.csv", index=False)
    
    # Save detail text
    md = "# Benchmark Results\n\n"
    md += res_df.to_markdown()
    (output_dir / "report.md").write_text(md, encoding='utf-8')

if __name__ == "__main__":
    main()
