# RL Trading Project

Este repositorio contiene un proyecto **aislado** para desarrollar un agente de trading basado en Aprendizaje por Refuerzo (RL). No tiene ninguna dependencia ni interacción con el código actual de MT5.

## Estructura del proyecto
```
rl_trading/
├─ data/               # scripts para descargar/limpiar datos
│   └─ ingest.py
├─ env/                # entorno Gym‑like para RL
│   └─ trading_env.py
├─ models/             # definiciones de redes (PPO, SAC, etc.)
│   └─ agents.py
├─ train/              # scripts de entrenamiento y evaluación
│   ├─ train_ppo.py
│   └─ evaluate.py
├─ configs/            # archivos de configuración (hiper‑parámetros)
│   └─ ppo_config.yaml
├─ notebooks/           # notebooks exploratorios
│   └─ data_analysis.ipynb
├─ requirements.txt   # dependencias Python
└─ README.md
```

## Primeros pasos
1. **Instalar dependencias**
   ```bash
   pip install -r rl_trading/requirements.txt
   ```
2. **Descargar datos** (ejemplo con Yahoo Finance)
   ```bash
   python rl_trading/data/ingest.py --symbols EURUSD=X BTC-USD --start 2015-01-01 --end 2025-12-31
   ```
3. **Entrenar un agente PPO**
   ```bash
   python rl_trading/train/train_ppo.py --config rl_trading/configs/ppo_config.yaml
   ```
4. **Evaluar**
   ```bash
   python rl_trading/train/evaluate.py --model_path outputs/ppo/model.zip
   ```

Los scripts están preparados para trabajar con **datasets Parquet** y usan **Stable‑Baselines3** para los algoritmos. La carpeta `rl_trading` está totalmente aislada del resto del proyecto (`mt5_brain.py`, `optim_backtest.py`, etc.).

> **Próximo paso:** si te parece bien esta estructura, crearé los archivos básicos (`requirements.txt`, configuraciones, esqueletos de código).