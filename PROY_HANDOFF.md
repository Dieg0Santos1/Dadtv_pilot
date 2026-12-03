# PROY · entrega técnica para el informe

Actualizacion de despliegue: el panel de revision documental de comprobantes se instalo en la VM y el propietario confirmo conteos visibles. Ver [`evidence/receipt_panel_2026-12-02.md`](evidence/receipt_panel_2026-12-02.md) para alcance y evidencia pendiente. El paquete publico se genera con `python scripts/build-final-handoff.py`; incluye manifiesto de commit y hashes, sin mensajes privados. La prueba externa con 30 registros reales sigue sin poder ejecutarse.

**Estado al 2 de diciembre de 2026:** la VM ejecuta `DadTvBot` en modo `live` para **un único contacto de prueba**. El script de activación verificó la restricción y desactivó temporalmente compras, renovaciones y recargas. La URL pública devolvió HTTP 200 con `{"ok":true,"mode":"live"}`; el dueño confirmó por WhatsApp una respuesta a un pedido de HBO y compartió un [snapshot administrativo anonimizado](evidence/proy_live_snapshot_2026-12-02.json) con la predicción `pedido` y el contador del dashboard. Esta es una demo controlada del recorrido mensaje → predicción → acción → persistencia → panel. Faltan capturas y log operativo de esa misma prueba, además de la evaluación externa con registros reales revisados y la validación empresarial documentada. Véase [`evidence/proy_live_controlled_2026-12-02.md`](evidence/proy_live_controlled_2026-12-02.md).

**Código publicado:** rama [`main`](https://github.com/Dieg0Santos1/Dadtv_pilot) del repositorio. El paquete del bot se genera con [`scripts/build-proy-package.py`](scripts/build-proy-package.py); el panel independiente se puede actualizar desde Git según [`docs/DASHBOARD_ONLY.md`](docs/DASHBOARD_ONLY.md). Ninguno debe incluir `.env` ni la base de datos.

**Panel con bot pausado:** [`docs/DASHBOARD_ONLY.md`](docs/DASHBOARD_ONLY.md) describe el servicio independiente que puede sustituir temporalmente al bot en el puerto 8000. En la prueba actual el panel lo sirve `DadTvBot` desde `main.py`; el servicio `DadTvDashboard` está detenido. La vista de historial clasifica mensajes antiguos de forma retrospectiva y los distingue de predicciones nuevas; las compras y renovaciones se consultan en Supabase sin mutaciones.

## Arquitectura y nivel de demo

```mermaid
flowchart LR
  U[Cliente WhatsApp] --> W[WaSender webhook]
  W --> B[FastAPI en VM Windows / NSSM]
  B --> M[Modelo APF3 JSON: TF-IDF + regresión logística]
  B --> Q[(SQLite: cola, historial, estado, model_events)]
  B --> S[(Supabase DadTvStore: catálogo, cuenta, compras)]
  B --> O[OpenAI: redacción, si está configurado]
  A[Administrador] --> D[Panel /admin/dashboard]
  D --> B
```

El backend utiliza el modelo exportado en el servidor. La entrada del mensaje queda en `inbox` y su predicción en `model_events`, vinculadas por cuenta e identificador de proveedor; el panel consulta SQLite. La tienda pública y Supabase son componentes comerciales existentes. **Nivel A técnico de la demo controlada:** interfaz, backend, base de datos y modelo se conectaron en un recorrido real por WhatsApp; el dueño reportó predicción y contador nuevos. Para acreditarlo ante terceros faltan capturas del WhatsApp y panel, y log anonimizado de la misma entrada. La URL es `https://size-crinkly-banana.ngrok-free.dev`; su vigencia debe comprobarse el día de sustentación. El panel está en `https://size-crinkly-banana.ngrok-free.dev/admin/dashboard` y requiere autenticación.

## Requisitos y evidencia

| Requisito | Estado comprobado | Evidencia o pendiente |
|---|---|---|
| Seis intenciones conectadas al flujo | Implementado; pruebas de rutas locales | `backend/bot/engine.py`, `backend/tests/test_intent_model.py` |
| Panel de consultas, pedidos, reclamos y producto | Implementado y probado en demo aislada | `backend/dashboard/`, `backend/tests/test_analytics.py`, [`evidence/proy_dashboard_demo.json`](evidence/proy_dashboard_demo.json) |
| Producto normalizado, sin llamar venta a una consulta | Implementado | `backend/bot/analytics.py`; conteo por conversación de 30 min en `repository.py` |
| Reclamo → atención humana | Código y prueba local; operativa histórica APF3 | `backend/bot/engine.py`, `backend/tests/test_analytics.py`; falta captura de esta versión en VM |
| Endpoint formal de inferencia | Implementado y probado; 422 vacío, 503 sin modelo/resultado inválido | [`docs/PROY_API_CONTRACT.md`](docs/PROY_API_CONTRACT.md), `backend/main.py` |
| Predicción persistida con versión | Implementado en SQLite; demo local verificada | `model_events`, `model_event_products`, `input_sha256`, demo JSON |
| Fallo, demora, resultado inválido | Pruebas locales; respuesta segura y sin cargo | `backend/tests/test_analytics.py` |
| Comparación APF3 → corregido → PROY | Ejecutada en desarrollo, **descriptiva** | [`evidence/proy_model_comparison.json`](evidence/proy_model_comparison.json) |
| Siete criterios de coherencia | Recalculados; varios no cumplen o no son verificables | `coherence_seven_criteria` en reporte JSON; la mejora no es calificable aún según consigna |
| ≥30 mensajes reales autorizados y prueba externa intacta | **Pendiente**; 0 acreditados en este trabajo | [`docs/REAL_DATA_PROTOCOL.md`](docs/REAL_DATA_PROTOCOL.md) |
| Dashboard y flujo en URL pública de esta versión | **Demo controlada ejecutada**, snapshot administrativo recibido; capturas y log pendientes | `/health` público indicó `live`; el [snapshot de VM](evidence/proy_live_snapshot_2026-12-02.json) registra dos mensajes, un pedido, un interés por HBO Max y la ruta `quote` con confianza 0,7433. El dueño confirmó la respuesta por WhatsApp. Capturas de pantalla y log aún no entregados. |
| Probabilidad de renovación | **No implementada**: no existe conjunto de renovaciones/no renovaciones etiquetado | El panel independiente muestra la fracción histórica de ventas pagadas que alguna vez registraron una renovación. Es descriptiva, no una probabilidad predictiva ni individual. Véase `docs/DASHBOARD_ONLY.md`. |
| Ofertas guiadas por popularidad | **No implementadas**: la popularidad es descriptiva y puede sesgar recomendaciones | Primero validar stock, pertinencia y consentimiento comercial; medir conversión real. |
| Validación empresarial, indicador APF1 antes/después, costos en soles y normativa implementada | **Pendientes de evidencia de DadTvPlay** | No estimar cifras sin mediciones ni afirmar cumplimiento legal. |

## Observaciones APF3 → cambio → evidencia

| Observación del reporte | Cambio aplicado | Evidencia / límite |
|---|---|---|
| Dataset mixto sin procedencia acreditada; 180 filas y cuatro clases <30 | Columna `origin=unknown` por fila, validador de duplicados/PII y exportador privado de candidatos para dos revisores | `train_proy_comparison.py`, `REAL_DATA_PROTOCOL.md`; **origen sigue sin acreditarse**, 0 casos reales externos |
| Prueba APF3 y APF2 inspeccionadas | Excluidas de selección; prueba externa **obligatoria** después de congelar configuración | `train_proy_comparison.py`; `external_test=null` hasta recibir ≥30 mensajes reales revisados |
| Sin grilla ni CV de hiperparámetros | GridSearchCV 8 combinaciones, 3 pliegues estratificados solo sobre entrenamiento | `proy_search` en reporte JSON |
| Falta umbral mínimo preregistrado | Se mantienen umbrales operativos configurables; no se afirma un umbral de calidad preregistrado retroactivamente | `Settings.intent_confidence_threshold`, `.intent_margin_threshold`; evaluación futura pendiente |
| Contrato de inferencia solo lógico | Endpoint protegido y esquema de entrada/salida | `POST /admin/model/predict`, pruebas 401/422/200 |
| 119 pruebas reportadas vs 101 recolectadas por el revisor | Instaladas dependencias de `requirements-dev.txt`; suite actual completa | 149 aprobadas en este entorno Windows, incluida la validación de un solo contacto; la cifra histórica 119 corresponde a otra versión/entorno y no se usa como resultado actual |
| Riesgo de privacidad en SQLite/logs operativos | Panel oculta texto/teléfonos de predicción y usa Bearer; documentos distinguen lo pendiente | Es necesario definir retención, accesos, aviso y autorización antes de declarar cumplimiento |
| Dos integrantes vs requisito 3–4 | Sin cambio técnico posible | Regularización académica a cargo del grupo |

## Resultados reproducibles del modelo

El CSV de desarrollo versionado contiene 180 frases con origen **no documentado**. Partición APF3: `train_test_split` estratificado, 20 % antigua cuarentena inspeccionada (`random_state=42`); del resto, 108 entrenamiento y 36 validación (`random_state=23`). TF-IDF y modelo se ajustan exclusivamente con entrenamiento. La búsqueda PROY usa `StratifiedKFold(3, shuffle=True, random_state=73)` dentro de esas 108 filas.

| Configuración en las mismas 36 frases de validación descriptiva | Accuracy | Macro-F1 |
|---|---:|---:|
| APF3 entregado, configuración reproducida | 0,8333 | 0,8374 |
| APF3 corregido, controles de integridad; mismos hiperparámetros | 0,8333 | 0,8374 |
| PROY, seleccionada por CV | 0,8333 | 0,8374 |

El candidato **no mejora**; se conserva el artefacto APF3, SHA-256 `e160a5adc3dfb3c7be65759ced6287d3a6817bf8e5f961916eeb22050d79297f`. La tabla no es evaluación final independiente ni prueba de generalización. Matrices de confusión, línea base Dummy, configuración y siete criterios completos están en [`evidence/proy_model_comparison.json`](evidence/proy_model_comparison.json). El script ejecutable es [`backend/train_proy_comparison.py`](backend/train_proy_comparison.py); dependencias en [`backend/requirements-training.txt`](backend/requirements-training.txt). `backend/bot/model/intent_apf3.json` es el artefacto servido.

## Base de datos, privacidad y costos

SQLite operativo: `inbox` guarda proveedor, teléfono, texto y estado de cola; `outbox` respuestas; `sessions` pausa y cotización; `history` conversación; `model_events` clase, confianza, margen, ruta, estado, versión, hora, huella de entrada y conversación; `model_event_products` plataformas mencionadas. Supabase conserva catálogo, clientes, billetera y operaciones comerciales. El panel independiente de solo lectura agrega ventas confirmadas y renovaciones directamente desde `pagos_ventas`, `ventas`, `cuentas_servicios` y `servicios`, sin copiarlas a SQLite. La normalización de productos usa nombres presentes en el catálogo real, no una séptima clase del modelo.

El panel requiere token administrativo y no muestra texto o teléfono de las predicciones. El SQLite original sigue almacenando mensajes personales; no se verificaron política de retención, base de tratamiento, copias cifradas ni control de acceso al servidor. No afirmar cumplimiento normativo. Python, FastAPI y SQLite no tienen costo de licencia conocido; el costo de VM, ngrok, WaSender, OpenAI y mantenimiento en soles **no fue medido** aquí. DadTvPlay debe facilitar facturación, uso y horas para el análisis económico final.

## Reproducción y demo

1. Python 3.12: instalar `backend/requirements.lock`, `backend/requirements-dev.txt` y, para reentrenar, `backend/requirements-training.txt` en un entorno virtual. Ejecutar `python -m pytest -q backend/tests` (resultado local del 2 de diciembre: **149 passed, 1 warning**, [salida completa](evidence/proy_pytest.txt)) y `PYTHONPATH=backend python backend/train_proy_comparison.py` (en PowerShell: `$env:PYTHONPATH='backend'`).
2. Ejecutar `PYTHONPATH=backend python backend/scripts/demo_proy_dashboard.py`. Crea SQLite temporal, envía un mensaje sintético `Quiero Netflix`, comprueba 0→1 predicción y 0→1 interés, y rechaza texto vacío con 422. Evidencia [`evidence/proy_dashboard_demo.json`](evidence/proy_dashboard_demo.json). No usa WaSender, pagos ni clientes.
3. En la VM, la demo de un contacto usa `scripts/activate-single-contact-demo.ps1`, que respalda `.env` y comprueba el límite de acceso. El 2 de diciembre se ejecutó y el dueño confirmó el flujo de pedido y el contador del panel. Para sustentarla, guardar captura del panel antes/después y log sin teléfono ni texto mediante `scripts/capture-live-evidence.py`. Las respuestas 422 y 503 se comprobaron con pruebas locales aisladas; no simular fallos en el servicio de producción. Al terminar, usar `scripts/switch-to-paused-dashboard.ps1` y restaurar el respaldo con `scripts/restore-single-contact-env.ps1` solo si se desea volver a la configuración previa.
4. Para demo pública, comprobar desde otra red el dominio de ngrok antes de la sustentación. Proveer al jurado un token temporal de prueba por canal privado y revocarlo después; nunca incluir el token en el repositorio o el informe público.

**Dependencias de DadTvPlay y del grupo:** el dueño indicó el 2 de diciembre que existe autorización escrita, permiso para publicar un CSV anonimizado y dos revisores, pero la constancia y los registros aún no fueron vistos por Codex. En la VM, `scripts/audit-message-source.py` contó 611 textos de 10 contactos y 50 textos de 9 contactos después de excluir teléfonos de prueba configurados. Son candidatos, no casos reales acreditados: pueden incluir otras pruebas y deben verificarse origen de cliente, autorización, anonimización y dos etiquetas independientes; reservar al menos 30 para evaluación externa. También faltan validación documentada del dueño y dos recomendaciones, base y medición del indicador APF1, costos/facturas, revisión de privacidad, capturas y logs anonimizados de la demo en VM, y constancia académica por tamaño del grupo. Sin ello, el informe debe indicar pendientes.

**Prompts y validación humana:** [`docs/CODEX_PROMPTS_PROY.md`](docs/CODEX_PROMPTS_PROY.md). No se subieron claves, tokens, contactos ni comprobantes.

**Auditoría final en curso:** [`docs/FINAL_TECH_AUDIT.md`](docs/FINAL_TECH_AUDIT.md) enumera los siete criterios, el alcance documental del verificador de comprobantes y las evidencias que siguen pendientes. El CSV histórico ahora explicita `origin=unknown` por fila; eso mejora la trazabilidad de la incertidumbre, pero no acredita los 30 casos reales exigidos. El script de evaluación ahora incluye la línea base y métricas por clase para la futura prueba externa.


Actualizacion del 2 de diciembre: el panel incorpora en codigo un resumen de recargas por estado (pendiente/aprobada/rechazada), periodo y tenant, sin OCR ni datos personales. Una prueba verifica aislamiento entre tiendas, fechas y fallo de consulta. Falta desplegar y comprobar visualmente esta nueva vista; no equivale a una verificacion bancaria. Correccion de procedencia: el propietario confirmo posteriormente que C08 corresponde a una consulta autentica y autorizo su uso. Sus 23 filas producen 21 candidatos tras excluir dos coincidencias con entrenamiento; siguen pendientes revision de privacidad, dos etiquetas independientes y suficiencia de contexto. Los otros contactos permanecen sin confirmar. No se ejecuto evaluacion sobre esos candidatos. Las pruebas desde su numero se documentaran como controladas.


Correccion 2026-12-03: consulta explicita de saldo independiente de ML; suite actual: 151 pruebas aprobadas. Ver evidence/proy_pytest.txt. Despliegue y verificacion de esta correccion en VM pendientes.


Correccion 2026-12-03: se reprodujo la consulta de disponibilidad con confianza 0.4289 y se incorporo catalog_fallback de solo consulta. El modelo exportado y sus metricas no cambian. Suite actual: 152 pruebas aprobadas. Despliegue de este ajuste pendiente.
