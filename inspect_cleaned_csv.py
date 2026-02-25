import os
import pandas as pd
folder = r"C:\Users\svmal\clawd\Data Cleaned"
for fname in os.listdir(folder):
    if not fname.lower().endswith('.csv'):
        continue
    path = os.path.join(folder, fname)
    try:
        df = pd.read_csv(path, encoding='latin-1')
        print(f"{fname}: columns={list(df.columns)} rows={len(df)}")
    except Exception as e:
        print(f"Error reading {fname}: {e}")
