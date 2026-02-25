import gymnasium as gym
import numpy as np
import pandas as pd

from rl_trading.data.dataset import infer_point_size, load_parquet_any


class TradingEnv(gym.Env):
    """Gymnasium trading environment (single instrument).

    Good-practice choices for RL-trading:
    - walk-forward evaluation (outside this env)
    - observations use scale-stable features (log-returns, ranges, etc.)
    - reward models log-equity change from holding a position across a price move
    - costs incorporate spread + commission, plus optional turnover penalty

    Columns supported (case-insensitive):
    - time: Datetime/time/date
    - OHLC: open/high/low/close
    - optional: volume or tickvol
    - optional: spread (in points, broker-style)

    Action modes:
    - action_mode='discrete3' (recommended): {-1, 0, +1}
    - action_mode='continuous': target position in [-1, 1] with deadband
    """

    metadata = {"render.modes": ["human"]}

    def __init__(
        self,
        data: pd.DataFrame | str,
        window_size: int = 50,
        action_mode: str = "discrete3",
        deadband: float = 0.02,
        spread_cost_mult: float = 0.5,
        commission_bps: float = 0.0,
        risk_lambda: float = 0.0,
        min_hold_steps: int = 0,
        feature_prefix: str | None = None,
        feature_cols: list[str] | None = None,
        max_episode_steps: int | None = None,
    ):
        super().__init__()

        # Acepta DataFrame o ruta a archivo.
        # Importante: en tu flujo hay archivos Parquet con nombre .csv; load_parquet_any lo maneja.
        if isinstance(data, (str, bytes)):
            df = load_parquet_any(str(data))
        else:
            df = data.copy()

        # Flatten MultiIndex columns
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]

        # Normalize names
        df.columns = [str(c).strip().lower() for c in df.columns]
        if "time" not in df.columns:
            if "datetime" in df.columns:
                df = df.rename(columns={"datetime": "time"})
            elif "date" in df.columns:
                df = df.rename(columns={"date": "time"})
        if "volume" not in df.columns:
            if "tickvol" in df.columns:
                df = df.rename(columns={"tickvol": "volume"})
            else:
                df["volume"] = 0.0

        req = {"time", "open", "high", "low", "close"}
        miss = req - set(df.columns)
        if miss:
            raise ValueError(f"Missing columns in data: {miss}. Available: {list(df.columns)}")

        df["time"] = pd.to_datetime(df["time"], errors="coerce")
        df = df.dropna(subset=["time", "open", "high", "low", "close"]).copy()
        df = df.sort_values("time").reset_index(drop=True)

        self.df = df
        self.window_size = int(window_size)
        self.action_mode = str(action_mode)
        self.deadband = float(deadband)
        self.spread_cost_mult = float(spread_cost_mult)
        self.commission_bps = float(commission_bps)
        self.risk_lambda = float(risk_lambda)
        self.min_hold_steps = int(min_hold_steps)
        self.max_episode_steps = None if max_episode_steps is None else int(max_episode_steps)

        self._hold_count = 0

        self.point_size = infer_point_size(self.df["close"].to_numpy())

        # --- Features ---
        self.feature_prefix = feature_prefix
        self.feature_cols = feature_cols

        if self.feature_cols is None and self.feature_prefix:
            self.feature_cols = [c for c in self.df.columns if str(c).startswith(self.feature_prefix)]

        if self.feature_cols:
            # Use externally provided feature columns
            missing = [c for c in self.feature_cols if c not in self.df.columns]
            if missing:
                raise ValueError(f"Missing feature columns: {missing}")
            feats = self.df[self.feature_cols].astype(float).fillna(0.0).to_numpy()
            self.feats = feats.astype(np.float32)
            self.n_features = self.feats.shape[1]
        else:
            # Compute a small default set (scale-stable)
            close = self.df["close"].astype(float)
            ret = np.log(close).diff().fillna(0.0)
            hl = (self.df["high"].astype(float) - self.df["low"].astype(float)) / close.replace(0, np.nan)
            hl = hl.fillna(0.0)
            oc = (self.df["close"].astype(float) - self.df["open"].astype(float)) / close.replace(0, np.nan)
            oc = oc.fillna(0.0)

            # spread in returns units (approx)
            if "spread" in self.df.columns:
                spread_price = self.df["spread"].astype(float) * self.point_size
                spread_ret = (spread_price / close.replace(0, np.nan)).fillna(0.0)
            else:
                spread_ret = pd.Series(0.0, index=self.df.index)

            vol = self.df["volume"].astype(float)
            vol_feat = np.log1p(vol).diff().fillna(0.0)

            feats = np.vstack([ret.to_numpy(), hl.to_numpy(), oc.to_numpy(), spread_ret.to_numpy(), vol_feat.to_numpy()]).T
            self.feats = feats.astype(np.float32)
            self.n_features = self.feats.shape[1]
        self.observation_space = gym.spaces.Box(
            low=-np.inf,
            high=np.inf,
            shape=(self.window_size * self.n_features + 1,),
            dtype=np.float32,
        )
        if self.action_mode == "discrete3":
            self.action_space = gym.spaces.Discrete(3)  # 0=-1, 1=0, 2=+1
        elif self.action_mode == "continuous":
            self.action_space = gym.spaces.Box(low=-1.0, high=1.0, shape=(1,), dtype=np.float32)
        else:
            raise ValueError(f"Unknown action_mode={self.action_mode}")

        self.reset()

    def _get_observation(self):
        w = self.feats[self.current_idx - self.window_size : self.current_idx]
        obs = w.flatten()
        return np.append(obs, self.position).astype(np.float32)
    def step(self, action):
        """Advance one step.

        Timing convention (bar-based, no lookahead):
        - Observation at index t uses features up to t-1.
        - Action selects the target position for the interval (t-1 -> t).
        - Reward uses price change close[t-1] -> close[t] and the *target* position.
        """

        # --- Map action -> proposed target position ---
        if self.action_mode == "discrete3":
            a = int(action)
            proposed = {0: -1.0, 1: 0.0, 2: 1.0}.get(a, 0.0)
        else:
            proposed = float(np.clip(action[0], -1.0, 1.0))
            # deadband to reduce churn
            if abs(proposed - float(self.position)) < self.deadband:
                proposed = float(self.position)

        # --- Min-hold constraint ---
        if self.min_hold_steps > 0 and self._hold_count < self.min_hold_steps:
            target_pos = float(self.position)
        else:
            target_pos = float(proposed)

        # Episode end safety
        if self.current_idx >= len(self.df):
            obs = np.zeros(self.observation_space.shape, dtype=np.float32)
            return obs, 0.0, True, False, {}

        # --- Price move for this step: close[t-1] -> close[t] ---
        close_t = float(self.df["close"].iloc[self.current_idx])
        close_prev = float(self.df["close"].iloc[self.current_idx - 1])
        ret_t = float(np.log(max(1e-12, close_t)) - np.log(max(1e-12, close_prev)))

        # --- Trading costs depend on *position change* ---
        prev_pos = float(self.position)
        delta_pos = abs(target_pos - prev_pos)

        # Spread in return units (approx). Prefer real spread column if present.
        if "spread" in self.df.columns:
            spread_price = float(self.df["spread"].iloc[self.current_idx]) * float(self.point_size)
            spread_ret = float(spread_price / max(1e-12, close_t))
        else:
            spread_ret = 0.0

        spread_cost = self.spread_cost_mult * spread_ret * delta_pos
        commission_cost = (self.commission_bps / 10_000.0) * delta_pos

        # --- Raw PnL proxy (log-return of equity) ---
        pnl_log = target_pos * ret_t - spread_cost - commission_cost

        # --- Shaping penalties (DO NOT treat as real PnL) ---
        vol_penalty = self.risk_lambda * abs(ret_t) * abs(target_pos)

        reward = float(pnl_log - vol_penalty)

        # --- Bookkeeping ---
        self.equity_log_raw += float(pnl_log)
        self.equity_log_shaped += float(reward)

        if target_pos == prev_pos:
            self._hold_count += 1
        else:
            self._hold_count = 0

        self.position = target_pos
        self.current_idx += 1
        self.steps += 1

        done = self.current_idx >= len(self.df)
        if self.max_episode_steps is not None and self.steps >= self.max_episode_steps:
            done = True

        obs = self._get_observation() if not done else np.zeros(self.observation_space.shape, dtype=np.float32)
        info = {
            "time": None if self.current_idx >= len(self.df) else str(self.df["time"].iloc[self.current_idx - 1]),
            "position": self.position,
            "ret": ret_t,
            "spread_cost": spread_cost,
            "commission_cost": commission_cost,
            "vol_penalty": vol_penalty,
            "pnl_log": float(pnl_log),
            "equity_log_raw": float(self.equity_log_raw),
            "equity_log": float(self.equity_log_raw),  # backward-compat
            
            "equity_log_shaped": float(self.equity_log_shaped),
        }
        return obs, reward, done, False, info
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.current_idx = self.window_size
        self.position = 0.0
        self.equity_log_raw = 0.0
        self.equity_log_shaped = 0.0
        self.steps = 0
        self._hold_count = 0
        return self._get_observation(), {}

    def render(self, mode="human"):
        print(f"Idx:{self.current_idx} Pos:{self.position:.2f} Price:{self.df['close'].iloc[self.current_idx]:.5f}")
