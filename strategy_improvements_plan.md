# Plan de Mejora de Estrategias - 2026-02-05

## Análisis de Rendimiento Reciente

### Estrategias con Problemas Severos:
1. **TPC_PULLBACK**: Win rate 14.3% (1 de 7 trades ganadores) - SUSPENDIDA
2. **NY_PULLBACK_TREND**: Win rate 32.0% (8 de 25 trades ganadores) - SUSPENDIDA
3. **MEANREV_LIQUIDITY_SWEEP**: Win rate 33.3% (7 de 21 trades ganadores) - SUSPENDIDA
4. **BREAKOUT_LONDON_ASIA_RANGE**: Win rate 20.0% - SUSPENDIDA
5. **SQZ_EXPAND**: Win rate desconocido - SUSPENDIDA

### Estrategia Funcional:
- **ORB_RETEST**: Win rate 55.6% (5 de 9 trades ganadores) - ACTIVA

## Recomendaciones de Ajuste para Reactivación Futura

### Para NY_PULLBACK_TREND:
1. Cambiar timeframe de entrada de M5 a M15 (mayor precisión)
2. Ajustar tolerancia de pullback de 0.001 a 0.0005
3. Agregar filtro de volumen mínimo
4. Modificar TP/SL: Cambiar de 1.2×ATR/1.6×ATR a 1.0×ATR/2.0×ATR
5. Agregar filtro de ATR mínima para evitar mercados planos

### Para MEANREV_LIQUIDITY_SWEEP:
1. Excluir temporalmente pares problemáticos: GBPUSD, USDCAD, USDJPY
2. Cambiar periodo de rango de 20 a 15 barras (más sensible)
3. Agregar filtro de ATR mínima
4. Mejorar condiciones de rechazo (requerir mayor cuerpo de vela de confirmación)
5. Ajustar TP/SL: Cambiar de 1.2×ATR/1.6×ATR a 0.8×ATR/1.8×ATR

### Para TPC_PULLBACK:
1. Cambiar timeframe de confirmación de M15 a M30
2. Ajustar criterios de pullback (mayor tolerancia de distancia a EMA)
3. Agregar filtro de momentum (evitar pullbacks en mercados débiles)
4. Modificar TP/SL: Cambiar a 1.0×ATR/2.2×ATR

## Plan de Implementación

### Fase 1 (Inmediata):
- [COMPLETADO] Suspender todas las estrategias excepto ORB_RETEST
- [COMPLETADO] Documentar hallazgos en memoria diaria
- [COMPLETADO] Actualizar configuración para reflejar suspensiones

### Fase 2 (Próxima Semana):
- Analizar más a fondo los patrones de entrada/salida de ORB_RETEST
- Realizar backtesting de los ajustes propuestos para NY_PULLBACK_TREND
- Crear entorno de prueba para validar los nuevos parámetros

### Fase 3 (Futura Reactivación):
- Reactivar NY_PULLBACK_TREND con parámetros ajustados
- Limitar exposición inicial (máximo 1 trade por día durante primera semana)
- Monitorear rendimiento diario y semanal
- Reactivar otras estrategias gradualmente según resultados

## Consideraciones de Riesgo

### Medidas de Seguridad Implementadas:
- Kill switch diario al 2% de pérdida
- Límite de 3 posiciones concurrentes
- Circuit breakers por símbolo y estrategia
- Cooldown de 20 minutos entre trades por símbolo

### Adicionales Sugeridos:
- Implementar stop de pérdida por sesión (máximo $10 por sesión)
- Agregar verificación de correlación entre pares antes de entrar múltiples posiciones
- Monitoreo de horarios problemáticos (20:00, 11:00, 16:00) con reducción de tamaño o suspensión

## Métricas de Éxito para Reactivación

Una estrategia podrá reactivarse cuando alcance:
- Win rate > 50% en backtesting con datos de al menos 2 semanas
- Profit factor > 1.0 en backtesting
- Expectancy positiva (ganancia media por trade > 0)
- Máximo 3 trades perdedores consecutivos en secuencia de prueba