# Sistemas de trading algorítmico funcionales basados en redes neuronales con aprendizaje por refuerzo

## Resumen ejecutivo

Este informe analiza **cómo construir sistemas de trading algorítmico “funcionales”** basados en **redes neuronales + aprendizaje por refuerzo (RL/DRL)**, qué algoritmos y arquitecturas son más aplicables, cuáles son los **riesgos de sobreajuste y fuga de información**, y qué exige el paso a producción (infraestructura, ejecución, monitoreo y cumplimiento). No se asume mercado objetivo, horizonte temporal ni capital: **parámetros no especificados** (esto afecta diseño de estado/acción, costos, latencia y benchmarks). citeturn12view0turn14view0turn30view1

Resultados empíricos “representativos” (no garantía de reproducibilidad ni rentabilidad futura):  
- En el caso **Dow 30** (2016–2020) un enfoque *ensemble* PPO/A2C/DDPG reporta **retorno anual 13.0%**, **Sharpe 1.30** y **max drawdown -9.7%** (con costos de transacción modelados), superando DJIA y una asignación min-var en esas métricas, en ese periodo de prueba. citeturn12view1  
- Un marco “full-stack” como **FinRL** reporta, para un periodo de prueba (2020–2021) sobre Dow 30, Sharpe y retornos anualizados altos (p. ej., *ensemble* con **Sharpe 2.81** y **retorno anualizado 52.61%**), pero en un contexto de mercado alcista y con supuestos de backtest que deben auditarse cuidadosamente. citeturn14view0turn13view0  
- En HFT con libro de órdenes (INTC) se reporta un enfoque end-to-end con PPO que logra beneficios netos en test bajo supuestos de **impacto propio ~0** (por operar 1 unidad) e incorporando spread (cruce bid/ask) como costo; esto es valioso como demostración técnica, pero no equivale a un sistema institucional con *market impact* real. citeturn39view2turn16view2

Conclusiones prácticas (enfatizando robustez):  
1) Para “funcionar”, el sistema debe integrar **costos (comisión, spread, slippage), límites de riesgo y validación leak-free**; sin eso, el DRL tiende a “ganar” por artefactos del simulador. citeturn12view0turn30view2turn7search3  
2) En trading, la prioridad suele ser **estabilidad + control de riesgo**; por ello son comunes: **actor-critic** (PPO/SAC) y enfoques con **penalizaciones de riesgo** o medidas convexas (*deep hedging*). citeturn3search11turn10search4turn37search7  
3) El *stack* open source es útil para investigación y prototipos (FinRL, TensorTrade, Qlib), pero el “último kilómetro” (ejecución real, auditoría, cumplimiento, monitoreo) requiere ingeniería y controles operativos explícitos. citeturn38view1turn38view2turn30view1turn28search0

Tabla–timeline sugerida (hitos técnicos y de evaluación):  
- 1998: RL para trading con optimización directa (RRL). citeturn10search1  
- 2000: control de *data snooping* en backtests (Reality Check). citeturn7search3  
- 2015–2018: DQN / DDPG / PPO / SAC consolidan DRL moderno (discreto y continuo). citeturn3search12turn3search13turn4search0turn3search11  
- 2017–2021: DRL en portafolios y plataformas (PGPortfolio, Qlib, FinRL). citeturn26view1turn42search0turn14view0  
- 2016–2025: regulación y controles operativos para negociación algorítmica (MiFID II/RTS 6; Market Access Rule). citeturn30view1turn28search12

```mermaid
flowchart LR
  A[Fuentes de datos<br/>Tick/OHLCV/LOB/News] --> B[Ingesta + Calidad<br/>ajustes, alineación, gaps]
  B --> C[Feature Store<br/>técnicos, microestructura, embeddings]
  C --> D[Entorno RL (Gym-style)<br/>simulador + costos + restricciones]
  D --> E[Agente DRL<br/>PPO/SAC/DDPG/DQN]
  E --> F[Entrenamiento + tuning<br/>semillas, CV purgada, walk-forward]
  F --> G[Backtest leak-free<br/>costos, slippage, impacto]
  G --> H[Motor de ejecución<br/>OMS/EMS, riesgo pre-trade, kill-switch]
  H --> I[Monitoreo producción<br/>drift, límites, alertas, auditoría]
  I --> F
```

## Definición y alcance de “funcional”

**Definición operativa**: un sistema DRL de trading es “funcional” si puede **pasar de datos crudos a decisiones ejecutables**, con **re-entrenamiento controlado**, **backtesting realista** y **controles de riesgo y cumplimiento**; no basta con un notebook que “gana” en un dataset. citeturn39view2turn12view0turn30view1

Criterios mínimos (medibles) para considerarlo funcional:
- **Reproducibilidad**: resultados consistentes entre ejecuciones (semillas, versiones, datos). Herramientas como Gymnasium y librerías estandarizadas buscan reducir fricción y problemas de comparabilidad. citeturn42search5turn27search2  
- **Éxito fuera de muestra**: desempeño en *out-of-sample* (OOS) y/o *walk-forward*; reportar no solo retorno sino **Sharpe / volatilidad / max drawdown / turnover y costos**. En el estudio de *ensemble* Dow 30 se reportan explícitamente retorno anual, volatilidad anual, Sharpe y max drawdown. citeturn12view1turn12view0  
- **Costos y fricciones**: comisiones, spread, slippage; en microestructura, el cruce bid/ask incorpora costos de transacción de forma directa. citeturn16view2turn12view1  
- **Gestión de riesgo integrada**: límites de exposición, *drawdown limits*, y capacidad de “apagado” (cancelación masiva de órdenes). RTS 6 exige *kill functionality* y pruebas/validación en cambios materiales. citeturn30view1turn30view2  
- **Operabilidad**: pipeline *train–test–trade* y monitoreo; por ejemplo FinRL explicita su enfoque por capas (entorno/agente/aplicación) y pipeline. citeturn13view3turn2view1turn38view0  

Parámetros **no especificados** que condicionan el diseño (y por tanto deben fijarse antes de producción): mercado/activos, frecuencia (HFT vs diario), tipo de ejecución (market/limit), latencia objetivo, comisiones y modelo de slippage/impacto, restricciones regulatorias por jurisdicción, y presupuesto de infraestructura.

## Algoritmos de aprendizaje por refuerzo aplicables al trading

El trading puede formularse como un proceso secuencial donde el agente escoge acciones (p. ej., **comprar/vender/mantener** o **pesos de portafolio**) para maximizar una recompensa (p. ej., retorno ajustado por riesgo y costos). citeturn13view3turn11view0turn26view0

### Familias principales y cuándo encajan

**Value-based (discreto)**  
- **DQN**: aprendizaje de Q-valores con red profunda, típico para acciones discretas (buy/sell/hold). Se apoya en mecanismos como *experience replay* y objetivos estabilizados, y fue clave para control con DRL. citeturn3search12  
- En trading discreto, DQN/DDQN pueden funcionar para reglas simples, pero sufren cuando la acción adecuada es continua (tamaño de posición) y cuando el entorno es no estacionario.

**Policy gradient / Actor-Critic (continuo o mixto)**  
- **A3C**: paraleliza actores y propone un actor-critic asíncrono como enfoque general y estable en varios dominios. citeturn4search0  
- **A2C**: variante síncrona “práctica” (común en implementaciones) de A3C. citeturn4search1  
- **PPO (on-policy)**: optimización de política con actualizaciones acotadas (clipping) para estabilidad; común en trading por estabilidad relativa frente a hiperparámetros. citeturn15view0turn10search3  
- **DDPG (off-policy, determinista)**: actor-critic para acción continua; útil para asignación de pesos/tamaño de posición, pero históricamente sensible a hiperparámetros y ruido. citeturn3search13  
- **SAC (off-policy, máximo-entropía)**: prioriza exploración y robustez; se posiciona como candidato fuerte cuando se necesita mejor estabilidad y eficiencia de muestras. citeturn3search11  

**On-policy vs Off-policy (implicaciones prácticas)**  
- On-policy (PPO/A2C) suele ser más estable pero menos eficiente en datos; en finanzas, generar “experiencia” es caro si se intenta simular con alta fidelidad. citeturn15view0turn12view0  
- Off-policy (DDPG/SAC/DQN) reutiliza buffers de experiencia y puede ser más eficiente, pero también puede amplificar problemas de *distribution shift* y requerir cuidado con el *replay* y la normalización. citeturn3search11turn3search13  

### Aprendizaje por imitación (para arrancar y reducir exploración riesgosa)

En trading real, la exploración “ciega” puede ser costosa o peligrosa; por eso, un enfoque práctico es **pre-entrenar** con demostraciones (estrategias heurísticas o humanas) y luego afinar con RL:
- **DAgger** reduce acumulación de errores al iterar recolección de datos bajo la política aprendida (útil cuando el comportamiento expertizado es accesible). citeturn4search11  
- **GAIL** aprende políticas imitando distribuciones de estados-acciones vía un esquema adversarial. citeturn4search2  

En finanzas, esto se usa típicamente como “*warm start*”: por ejemplo, imitar un conjunto de reglas de riesgo y luego optimizar retornos netos.

## Arquitecturas neuronales y representación del estado

En trading, gran parte del rendimiento depende de **cómo se representa el estado** (features, ventanas temporales, microestructura) y de si el problema es mejor visto como **POMDP** (observación parcial). En prácticas reales, se suelen alimentar ventanas temporales y variables internas (posición, inventario, PnL no realizado). citeturn35view0turn16view2turn13view3

### Arquitecturas típicas

- **MLP (perceptrón multicapa)**: baseline fuerte cuando el estado ya es un vector de features (técnicos, fundamentales, microestructura agregada). En HFT con PPO se menciona el uso de un MLP como política base (elección pragmática frente a modelos más complejos). citeturn15view0turn39view2  
- **CNN**: útil para patrones locales en series (p. ej., “imagen” tiempo×features) y para libro de órdenes si se modela como estructura espacial (niveles bid/ask). CNNs fueron formalizadas y popularizadas como bloques para extracción jerárquica de patrones. citeturn5search3turn37search2  
- **RNN/LSTM**: capturan dependencias temporales; LSTM se diseñó para manejar gradientes y memoria a largo plazo. citeturn5search2  
- **Transformer**: atención auto-regresiva para dependencias largas y multimodales; relevante cuando se combinan precio-volumen con texto/sentimiento. citeturn5search4turn31search3  
- **TCN (convolución temporal con dilataciones)**: alternativa a RNN/Transformer para secuencias largas con paralelismo; TCN se formaliza como arquitectura genérica evaluada frente a recurrentes. citeturn5search1  

### Ejemplo de arquitectura de microestructura

Para libro de órdenes, un referente es **DeepLOB**, que combina convoluciones para estructura espacial del LOB y módulos recurrentes (LSTM) para dependencias temporales. Esto no es RL per se, pero es muy relevante para **representación del estado** en RL/HFT. citeturn37search2turn37search6  

image_group{"layout":"carousel","aspect_ratio":"16:9","query":["reinforcement learning agent environment trading diagram","limit order book diagram bid ask levels","DeepLOB limit order book neural network architecture","Transformer self-attention diagram"] ,"num_per_query":1}

## Datos y preprocesamiento para entornos de trading

### Modalidades de datos (y qué implican)

- **OHLCV** (velas): útil para swing/intradía; permite backtests relativamente sencillos. FinRL explicita OHLCV y técnicos como parte del estado. citeturn13view3turn14view0  
- **Tick / trade-by-trade** y **LOB (Level II)**: necesario para ejecución realista, HFT, o modelar spread y colas; también eleva enormemente complejidad de latencia, sincronización y costos. El marco HFT con PPO usa datos LOB y asume operar 1 unidad (impacto ~0) y modela costos con spread. citeturn39view2turn16view2  
- **Noticias y sentimiento**: pueden aportar señal, pero requieren alineación temporal estricta y evitar *look-ahead*. Hay evidencia clásica de relación entre contenido mediático y actividad/retornos de corto plazo. citeturn31search0  
- **Sentimiento en redes**: estudios como “Twitter mood predicts…” exploran predicción/relación con índices; útil como ejemplo de pipelines de sentimiento, aunque su explotación sistemática es no trivial. citeturn31search1turn31search5  

### Preprocesamiento crítico (evitar fugas y “alpha falsa”)

1) **Alineación temporal** (timestamps, timezone, latencia informativa). Una fuga típica: usar indicadores calculados con cierre futuro o noticias publicadas después del evento.  
2) **Ajustes de datos** (splits/dividendos en acciones; cambios de símbolo; supervivencia).  
3) **Normalización y estabilidad**: escalado robusto, winsorización, manejo de outliers y gaps.  
4) **Construcción de episodios**: partición train/validation/test sin solapamiento informativo. El estudio *ensemble* Dow 30 muestra un esquema explícito de *splitting* (in-sample/out-of-sample) y re-entrenamiento periódico. citeturn12view0turn12view1  
5) **Etiquetas y horizontes**: en RL no hay “label” directo, pero sí hay *reward* dependiente del futuro; esto afecta validación (ver sección de evaluación).

Herramientas de datos/entornos: Gymnasium busca estandarizar la interfaz agente-entorno (útil para reproducibilidad y comparación entre implementaciones). citeturn42search1turn27search2  

## Recompensas, costos de transacción y gestión de riesgo

### Diseño de recompensas (reward shaping) orientado a trading real

En trading, recompensas ingenuas (p. ej., PnL instantáneo sin costos) inducen comportamientos no operables, como hiper-rotación extrema (“*churn*”) o explotación de fallas del simulador.

Recompensas comunes (no exhaustivas) en marcos prácticos:
- **Cambio de valor de portafolio / log-return** y variantes (FinRL lista ambos como opciones). citeturn13view3  
- **Sharpe ratio** como objetivo o criterio de selección; el *ensemble* Dow 30 usa Sharpe para seleccionar el modelo en ventanas. citeturn11view0turn12view0  
- Penalización explícita por riesgo: varianza, drawdown, límites por exposición/inventario (muy común en market making / hedging). En “Deep Hedging” se discute RL aplicado a estructuras de recompensa no lineales (medidas convexas de riesgo). citeturn37search7  

Definiciones (para reportar de forma comparable):  
- **Sharpe ratio** proviene de trabajos clásicos de evaluación de desempeño; se usa como retorno excedente por unidad de volatilidad. citeturn6search0turn26view0  
- **Maximum drawdown (MDD)** puede definirse como la mayor caída pico-a-valle en un periodo; un marco de portfolio RL lo formaliza y lo usa como métrica. citeturn26view0turn26view1  

### Costos y fricciones: comisión, spread, slippage, impacto

- En el paper *ensemble* se reportan métricas “con transaction cost” y se comparan curvas de retorno acumulado bajo ese supuesto. citeturn12view1  
- En microestructura, un enfoque minimalista pero realista es: ejecutar compras al **best ask** y ventas al **best bid** para incorporar el spread como costo; eso es explícito en el estudio HFT. citeturn16view2  
- Para ejecución institucional, el **market impact** domina; el modelo clásico de ejecución óptima analiza costos temporales/permanentes e introduce la idea de frontera eficiente costo–riesgo. citeturn6search2  

Reglas prácticas de diseño (para que el sistema sea “funcional”):
- Incluir **costos** en la recompensa y/o en el simulador (comisión + spread + slippage dependiente de volumen y volatilidad). citeturn6search2turn12view1  
- Agregar **restricciones duras** (posición máxima, *stop out*, límites intradía) además de penalizaciones suaves; RTS 6 y normas de *market access* enfatizan controles y límites. citeturn30view0turn28search12  

## Evaluación y validación: backtesting, walk-forward, leakage y overfitting

### Por qué la evaluación en trading DRL es especialmente delicada

- Los backtests sufren *data snooping* y selección múltiple: cuando se prueban muchas variantes, es fácil obtener “buenos resultados” por azar. El “Reality Check” formaliza el problema del *data snooping*. citeturn7search3  
- En estrategia cuantitativa, hay trabajo específico sobre **probabilidad de sobreajuste en backtests** y sobre cómo “deflactar” Sharpe para corregir sesgo de selección y no-normalidad. citeturn7search1turn7search2  

### Buenas prácticas de validación (orientadas a ejecución inmediata)

1) **Separación temporal estricta**: train/valid/test sin solapamiento; en finanzas, etiquetas/recompensas dependen de ventanas futuras, por lo que hay que evitar que muestras de entrenamiento “toquen” el horizonte de test. (La literatura práctica propone purgado y embargo). citeturn6search3turn7search0  
2) **Walk-forward / rolling retrain**: entrenar en ventana creciente o deslizante y evaluar en bloques; el *ensemble* Dow 30 re-entrena cada 3 meses y elige agente por Sharpe en validación antes de operar el siguiente trimestre. citeturn11view0turn12view0  
3) **Múltiples semillas y robustez**: reportar media/varianza entre seeds y entre regímenes (alcista/bajista/crash).  
4) **Costos realistas** en backtest: sin esto, Sharpe y retorno tienden a estar inflados. citeturn12view1turn16view2  
5) **Métricas mínimas a reportar** (idealmente junto con intervalos de confianza): retorno anualizado, volatilidad anualizada, Sharpe, max drawdown, turnover, número de trades, *hit ratio*, distribución de PnL por trade, *exposure time* y *capacity*. El paper *ensemble* define/usa parte de estas métricas (retorno anual, vol anual, Sharpe, MDD). citeturn12view0turn12view1  

Gráficos sugeridos (para auditar que “funciona” y no es artefacto):
- Curva de equity y curva de drawdown (OOS).  
- Sharpe rolling (p. ej., 3m/6m) y retorno rolling.  
- Histograma de retornos por trade y por día.  
- Sensibilidad a costos: performance vs (comisión, slippage).  
- Rendimiento por régimen (crash vs normal), como se ilustra en el *ensemble* con el evento de 2020. citeturn12view1  

## Ecosistema práctico: frameworks, repositorios, operación y cumplimiento

### Frameworks/librerías (para construir el stack)

- **PyTorch** y **TensorFlow**: frameworks base para redes neuronales y entrenamiento; se usan por compatibilidad con GPU/CPU y ecosistemas de producción. citeturn27search0turn27search5  
- **Stable Baselines3 (SB3)**: implementaciones “confiables” en PyTorch; hay paper y repositorio activos; útil para experimentar PPO/A2C/DDPG/SAC en entornos estilo Gym. citeturn42search2turn40search0  
- **RLlib (Ray)**: librería escalable para RL distribuido y despliegue con checkpoints/evaluación; útil si se requiere entrenamiento paralelo y *fault tolerance*. citeturn40search4turn40search21  
- **Gymnasium**: estándar de interfaz agente-entorno (sucesor mantenido de Gym), relevante para reproducibilidad. citeturn42search5turn27search2  

### Implementaciones open source relevantes (tabla comparativa)

Notas de lectura:
- “Estado” se reporta con evidencia disponible (releases/advertencias).  
- “Resultados reportados” se limita a lo explícito en papers/README; si falta, se marca **no especificado**.  

| Nombre | Lenguaje | Licencia | Estado (evidencia) | Resultados reportados (según fuentes) | Link |
|---|---|---|---|---|---|
| FinRL | Python | MIT (+ disclaimer de marca) citeturn33search9 | Release visible (v0.3.6 en 2023) citeturn41search0 | En paper reporta métricas OOS en Dow 30 (p. ej., Sharpe y retorno anualizado altos en 2020–2021). citeturn14view0turn13view0 | citeturn38view0 |
| FinRL-Meta | Python | MIT citeturn38view3 | Releases visibles (v0.3.6, 2026-06) citeturn41search1 | Enfocado a datasets/entornos/benchmarks; resultados financieros agregados: no especificado en esta fuente. citeturn33search13 | citeturn38view3 |
| FinRL-Trading | Python | Apache-2.0 citeturn33search20 | Proyecto presenta “backtesting + live trading”; estado detallado no especificado aquí. citeturn8search12turn41search2 | Resultados cuantitativos estandarizados: no especificado (README orientado a plataforma). citeturn8search12 | citeturn8search12 |
| TensorTrade | Python | Apache-2.0 citeturn38view1 | Releases activos (v1.0.4 “Latest” 2026-02-06) citeturn38view1 | Framework para construir agentes/entornos; resultados benchmark: no especificado en la fuente consultada. citeturn38view1 | citeturn38view1 |
| gym-anytrading | Python | MIT citeturn8search2 | Entornos Gym para trading; estado de mantenimiento no especificado aquí. citeturn39view0 | Es un *environment* (no estrategia): resultados no especificado. citeturn39view0 | citeturn39view0 |
| Qlib | Python | MIT citeturn38view2 | Releases visibles (p. ej., v0.9.7 en 2025-08-15) citeturn41search6 | Paper de plataforma end-to-end de investigación cuantitativa; soporte para paradigmas incluyendo RL. citeturn42search0turn38view2 | citeturn38view2 |
| PGPortfolio | Python | GPL-3.0 citeturn39view3 | Repositorio implementa paper y advierte bugs/overlap en versión del artículo. citeturn39view3 | Paper reporta MDD/fAPV/SR en backtests cripto (Poloniex) con periodos 2016–2017. citeturn26view0turn26view1 | citeturn39view3 |
| DRL_for_Active_High_Frequency_Trading | Python | MIT citeturn39view2 | Repo sin releases; paper y código disponibles. citeturn39view2 | Paper reporta evaluación OOS (20 días) con PPO en LOB; incluye costos vía spread; métricas tipo Sharpe/MDD anualizado: no especificado en esa fuente. citeturn16view2turn39view2 | citeturn39view2 |
| BTGym | Python | LGPL-3.0 citeturn33search2 | Declara “research/development grade” y no “money-maker”; útil para experimentos. citeturn39view1 | Framework/entorno; resultados comparables: no especificado. citeturn39view1 | citeturn39view1 |
| crypto-rl | Python | No especificada (no se observa LICENSE en la lista de archivos mostrada) citeturn35view0 | “Research only”, sin live trading. citeturn35view0 | Toolkit para grabar/reproducir LOB y entrenar DQN (ejemplo). Métricas estandarizadas: no especificado. citeturn35view0 | citeturn35view0 |

### Estudios de caso (con métricas cuando existen)

| Caso | Activos/mercado | Periodo de prueba | Retorno anualizado | Sharpe | Max drawdown | # trades | Fuente |
|---|---|---:|---:|---:|---:|---:|---|
| *Ensemble* PPO/A2C/DDPG vs DJIA y min-var | Dow 30 | 2016/01/04–2020/05/08 | 13.0% (ensemble) | 1.30 | -9.7% | No especificado | citeturn12view1turn12view0 |
| FinRL (stock trading Dow 30) | Dow 30 | 2020/07/01–2021/06/30 | 52.61% (ensemble reportado) | 2.81 | -7.09% | No especificado | citeturn14view0turn13view0 |
| Portfolio DRL (EIIE CNN/RNN/LSTM) | Cripto (Poloniex) | 3 backtests 2016–2017 (30-min bars) | No especificado (usa fAPV) | SR reportado (p. ej., 0.087, 0.059, 0.076 para CNN en 3 tests) | MDD reportado | No especificado | citeturn26view0turn26view1 |
| HFT PPO con LOB (INTC) | NASDAQ LOB (LOBSTER) | Test “20 días” (según paper) | No especificado | No especificado | No especificado | No especificado (solo comparativos cualitativos) | citeturn17search0turn16view2turn39view2 |

### Consideraciones operativas y de infraestructura

- **Latencia y ejecución**: cuanto mayor la frecuencia, más dominan microestructura, colas y *market impact*. Aunque un experimento de 1 unidad puede ignorar impacto, eso no escala a capital real. citeturn16view2turn6search2  
- **Motor de ejecución**: separar entrenamiento de ejecución; en producción se requiere OMS/EMS con reglas, reconexión, reconciliación, y auditoría. Plataformas open source como Lean (no RL específico) son ejemplos de motores event-driven con licencia permisiva, pero el *overlay* RL debe integrarse con extremo cuidado. citeturn40search6turn40search2  
- **Monitoreo**: alertas por límites, drift, degradación de Sharpe, aumento de slippage, y cambios de régimen; finanzas es no estacionario y con retroalimentación. citeturn15view0turn16view2  

### Aspectos regulatorios y cumplimiento (visión general; jurisdicción no especificada)

Un sistema “funcional” en trading real debe incorporar controles exigidos por regulación y/o mejores prácticas (además de lo técnico):

- **UE (MiFID II / RTS 6)**: exige organización, pruebas, despliegue controlado, validación anual, límites predefinidos y **kill switch**. citeturn30view0turn30view1turn30view2  
- **España (CNMV)**: publica contenidos sobre negociación algorítmica en el marco MiFID II/MiFIR y objetivos de estructuras de tarifas que no incentiven condiciones desordenadas o abuso. citeturn28search3turn28search7  
- **EE. UU. (SEC / Market Access Rule 15c3-5)**: requiere controles de gestión de riesgo y supervisión “razonablemente diseñados” asociados al acceso al mercado (pre-trade y reportes). citeturn28search0turn28search12  
- **FINRA**: emite guías sobre supervisión y prácticas de control para firmas que usan estrategias algorítmicas. citeturn28search1turn28search5  

### Riesgos y limitaciones (técnicos y de mercado)

- **No estacionariedad y cambio de régimen**: lo que aprende el agente puede degradarse rápido; el paper HFT enfatiza que el entorno es estocástico/no estacionario y discute limitaciones de *sample inefficiency* y recompensas esparsas. citeturn16view2turn15view0  
- **Sobreajuste y selección múltiple**: altamente probable si se hace tuning sin controles; usar técnicas para cuantificar sobreajuste de backtests y ajustar Sharpe. citeturn7search1turn7search2turn7search3  
- **Brecha simulación–realidad**: un simulador no reproduce colas, rechazos, latencia, y *impact*; por eso los sistemas deben incluir pruebas de estrés, despliegue controlado y monitoreo. citeturn30view0turn30view2  
- **Adversarialidad / retroalimentación**: el mercado reacciona; estrategias exitosas cambian el propio entorno, especialmente con capital significativo (impacto). citeturn6search2  

### Mejores prácticas (síntesis para producción)

1) Fijar parámetros no especificados (mercado, frecuencia, costos, latencia) antes de entrenar.  
2) Construir entorno con **costos + límites + ejecución realista** desde el inicio. citeturn16view2turn30view1  
3) Validación leak-free con walk-forward, purgado/embargo y control de *data snooping*. citeturn7search3turn6search3turn7search1  
4) Reportar métricas completas (retorno, Sharpe, MDD, turnover, trades) y sensibilidad a costos. citeturn12view1  
5) En producción: *kill switch*, límites pre-trade, auditoría, y pruebas de estrés. citeturn30view1turn28search12