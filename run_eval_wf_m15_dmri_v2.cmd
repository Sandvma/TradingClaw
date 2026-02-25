@echo off
cd /d C:\Users\svmal\clawd
mkdir rl_trading\reports\wf_m15_dmri_v2\EURUSD 2>nul
C:\Python313\python.exe rl_trading\train\evaluate_report.py --config rl_trading\configs\ppo_config.yaml --model rl_trading\outputs\wf_m15_dmri_v2\EURUSD\model.zip --data rl_trading\data\feature_store\EURUSD_m15_dmri.parquet --out rl_trading\reports\wf_m15_dmri_v2\EURUSD --max_steps 200000 > rl_trading\reports\wf_m15_dmri_v2\EURUSD\eval.log 2>&1
