
import pandas as pd
import matplotlib.pyplot as plt
import argparse
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--csv", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    
    df = pd.read_csv(args.csv)
    
    # Plot
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    
    # Return
    df.plot(kind="bar", x="Model", y="Total Return", ax=axes[0], color="skyblue", legend=False)
    axes[0].set_title("Total Return")
    axes[0].set_ylabel("Return")
    
    # Sharpe
    df.plot(kind="bar", x="Model", y="Sharpe", ax=axes[1], color="lightgreen", legend=False)
    axes[1].set_title("Sharpe Ratio")
    
    # MDD
    df.plot(kind="bar", x="Model", y="MDD", ax=axes[2], color="salmon", legend=False)
    axes[2].set_title("Max Drawdown")
    axes[2].set_ylabel("Drawdown")
    axes[2].invert_yaxis() # MDD is negative usually
    
    plt.tight_layout()
    plt.savefig(args.out)
    print(f"Plot saved to {args.out}")

if __name__ == "__main__":
    main()
