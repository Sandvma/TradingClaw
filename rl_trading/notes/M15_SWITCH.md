# Switch RL dataset to M15

Goal: train/evaluate RL agents on M15 bars instead of native M1.

## Why
- Less noise than M1.
- Closer to discretionary/context TFs.
- Faster training (fewer steps).

## How
1) Resample per symbol from the cleaned dataset (Parquet stored as *_cleaned.csv):

```pwsh
cd C:\Users\svmal\clawd
python rl_trading\data\resample_m15.py --infile "rl_trading\data\cleaned\EURUSD_cleaned.csv" --outfile "rl_trading\data\m15\EURUSD_m15.parquet"
python rl_trading\data\resample_m15.py --infile "rl_trading\data\cleaned\GBPUSD_cleaned.csv" --outfile "rl_trading\data\m15\GBPUSD_m15.parquet"
python rl_trading\data\resample_m15.py --infile "rl_trading\data\cleaned\USDJPY_cleaned.csv" --outfile "rl_trading\data\m15\USDJPY_m15.parquet"
```

2) Train walk-forward using the M15 file:

```pwsh
python rl_trading\train\train_walkforward.py --config rl_trading\configs\ppo_config.yaml --data rl_trading\data\m15\EURUSD_m15.parquet --out rl_trading\outputs\wf_m15\EURUSD
```

3) Evaluate report:

```pwsh
python rl_trading\train\evaluate_report.py --config rl_trading\configs\ppo_config.yaml --model rl_trading\outputs\wf_m15\EURUSD\model.zip --data rl_trading\data\m15\EURUSD_m15.parquet --out rl_trading\reports\wf_m15\EURUSD --max_steps 200000
```

## Config notes
- `steps_per_year` updated to M15: 252*24*4 = 24192.
