import sys
# Add repo root so `rl_trading` is importable

import argparse
from pathlib import Path
import subprocess


def run(cmd):
    print("\n$", " ".join(cmd))
    subprocess.check_call(cmd)


def main():
    p = argparse.ArgumentParser(description="Train + evaluate walk-forward for multiple symbols (SAC)")
    p.add_argument("--config", default="rl_trading/configs/sac_config.yaml")
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--data_dir", default="data/cleaned")
    p.add_argument("--out_models", default="outputs/sac_pro")
    p.add_argument("--out_reports", default="reports/sac_pro")
    p.add_argument("--max_steps", type=int, default=200000)
    args = p.parse_args()

    root = Path.cwd()
    data_dir = (root / args.data_dir).resolve()
    out_models = (root / args.out_models).resolve()
    out_reports = (root / args.out_reports).resolve()

    out_models.mkdir(parents=True, exist_ok=True)
    out_reports.mkdir(parents=True, exist_ok=True)

    script_dir = Path(__file__).parent.resolve()

    for sym in args.symbols:
        data_path = data_dir / f"{sym}_cleaned.csv"
        # Try both with and without _cleaned suffix just in case
        if not data_path.exists():
            data_path = data_dir / f"{sym}.csv"
        
        if not data_path.exists():
            print(f"Warning: Data file not found for {sym} at {data_path}. Skipping.")
            continue

        mdir = out_models / sym
        rdir = out_reports / sym
        
        mdir.mkdir(parents=True, exist_ok=True)
        rdir.mkdir(parents=True, exist_ok=True)

        print(f"\nProcessing {sym} (SAC)...")
        
        # Determine paths to sub-scripts relative to this script
        train_script = script_dir / "train_walkforward.py"
        eval_script = script_dir / "evaluate_report.py"

        # Train SAC
        cmd_train = [sys.executable, str(train_script), "--config", args.config, "--data", str(data_path), "--out", str(mdir)]
        run(cmd_train)
        
        # Evaluate SAC
        cmd_eval = [sys.executable, str(eval_script), "--config", args.config, "--model", str(mdir / "model.zip"), "--data", str(data_path), "--out", str(rdir), "--max_steps", str(args.max_steps)]
        run(cmd_eval)


if __name__ == "__main__":
    main()
