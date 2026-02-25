import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from rl_trading.data.dataset import load_parquet_any, split_by_time
from rl_trading.env.trading_env import TradingEnv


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


def policy_action(policy: str, env: TradingEnv, obs):
    # env.action_mode determines expected action space
    if env.action_mode == 'discrete3':
        # 0=-1, 1=0, 2=+1
        mapping = {'short': 0, 'flat': 1, 'long': 2}
        return mapping[policy]
    else:
        mapping = {'short': np.array([-1.0], dtype=np.float32), 'flat': np.array([0.0], dtype=np.float32), 'long': np.array([1.0], dtype=np.float32)}
        return mapping[policy]


def run_episode(env: TradingEnv, policy: str, max_steps: int):
    obs, _ = env.reset()
    done = False
    rows = []
    steps = 0
    while not done and steps < max_steps:
        action = policy_action(policy, env, obs)
        obs, reward, done, _, info = env.step(action)
        rows.append({**info, 'reward': float(reward)})
        steps += 1
    return pd.DataFrame(rows)


def main():
    p = argparse.ArgumentParser(description='Baseline policies report (flat/long/short)')
    p.add_argument('--config', default='rl_trading/configs/ppo_config.yaml')
    p.add_argument('--data', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--max_steps', type=int, default=200000)
    args = p.parse_args()

    import yaml
    with open(args.config, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)

    df = load_parquet_any(args.data)
    split = split_by_time(
        df,
        train_start=cfg.get('train_start'),
        train_end=cfg.get('train_end'),
        test_start=cfg.get('test_start'),
        test_end=cfg.get('test_end'),
        test_frac=float(cfg.get('test_frac', 0.2)),
    )

    test_df = split.test
    if test_df.empty:
        raise ValueError('Empty test split')

    env = TradingEnv(
        test_df,
        window_size=int(cfg['window_size']),
        action_mode=str(cfg.get('action_mode', 'discrete3')),
        deadband=float(cfg.get('deadband', 0.02)),
        spread_cost_mult=float(cfg.get('spread_cost_mult', 0.5)),
        commission_bps=float(cfg.get('commission_bps', 0.0)),
        risk_lambda=float(cfg.get('risk_lambda', 0.0)),
        min_hold_steps=int(cfg.get('min_hold_steps', 0)),
        feature_prefix=cfg.get('feature_prefix'),
        feature_cols=cfg.get('feature_cols'),
        max_episode_steps=int(cfg.get('test_episode_steps', 500000)),
    )

    steps_per_year = float(cfg.get('steps_per_year', 252*24*60))

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    results = {}
    for pol in ['flat','long','short']:
        ep = run_episode(env, pol, max_steps=int(args.max_steps))
        equity = np.exp(ep['equity_log'].to_numpy(dtype=float))
        rets = ep['reward'].to_numpy(dtype=float)
        metrics = {
            **split.meta,
            'policy': pol,
            'steps': int(len(ep)),
            'equity_end': float(equity[-1]) if len(equity) else 1.0,
            'equity_return': float(equity[-1] - 1.0) if len(equity) else 0.0,
            'max_drawdown': max_drawdown(equity) if len(equity) else 0.0,
            'sharpe': sharpe(rets, steps_per_year),
            'turnover': float(np.abs(np.diff(ep['position'].fillna(0.0).to_numpy(dtype=float))).sum()) if len(ep) > 1 else 0.0,
            'avg_spread_cost': float(ep['spread_cost'].mean()) if len(ep) else 0.0,
            'avg_commission_cost': float(ep['commission_cost'].mean()) if len(ep) else 0.0,
        }
        results[pol] = metrics
        # Write per-policy artifacts
        pol_dir = out_dir / pol
        pol_dir.mkdir(parents=True, exist_ok=True)
        (pol_dir / 'metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
        ep.to_parquet(pol_dir / 'episode.parquet', index=False)

    (out_dir / 'baseline_summary.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
