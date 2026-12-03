# Auditoría técnica frente a la consigna final · 2 de diciembre de 2026

Estado: integración del MVP comprobada en una demo controlada; **la evaluación final y siete criterios de coherencia aún no están acreditados**. Fuente de criterios: `Innovacion_TD_Consigna_PF_Final.pdf`, condición 6 y sección 4.2 de APF3. No se asignan notas ni se declara cierre académico.

| Criterio de coherencia | Resultado actual | Evidencia y brecha |
|---|---|---|
| Escala del negocio | No verificado | 180 frases de desarrollo; no hay volumen esperado contrastado con mensajes reales de DadTvPlay. |
| Rangos y unidades | Cumple en el CSV de desarrollo | 180 textos no vacíos, etiquetas entre seis clases. Recalcular en el dataset final. |
| Consistencia lógica y temporal | No verificado | Las frases originales no conservan secuencia, fecha ni conversación de origen. |
| Relaciones plausibles | No verificado | Falta revisión humana de las etiquetas y del contexto comercial. |
| Señal ni nula ni perfecta | Cumple solo en validación descriptiva | El modelo supera la línea base; macro-F1 0,8374, menor que 1. Falta prueba real externa. |
| Contrato de Datos APF2 | Incompleto | `text`, `label` y `origin` existen, pero las 180 filas históricas llevan `origin=unknown`; faltan procedencia y trazabilidad temporal. |
| Mezcla real y simulada rotulada | No cumple | No hay 30 filas reales autorizadas, anonimizadas y revisadas. Las 180 filas antiguas no se reclasifican por suposición. |

`backend/data/training_data.csv` conserva explícitamente `origin=unknown` para cada fila histórica. El reporte de entrenamiento vuelve a calcular estos estados. `scripts/export-review-candidates.py` extrae a un archivo **privado** los mensajes candidatos del SQLite de la VM, enmascara patrones obvios y deja `origin=unknown`. Un mapa separado de teléfonos, que permanece en la VM, permite al dueño comprobar qué contactos son clientes y cuáles son pruebas. El enmascarado no reconoce nombres propios ni verifica autorización; por tanto el CSV aún no está listo para publicarse. Dos revisores deben comprobar origen, anonimato y etiquetas, resolver desacuerdos y reservar al menos 30 casos reales fuera de entrenamiento/validación. El script de evaluación exige `origin=real` y `reviewed_label=true` para ese conjunto, y rechaza coincidencias normalizadas con el entrenamiento.

## Evaluación

`backend/train_proy_comparison.py` usa la misma partición de desarrollo y el mismo preprocesamiento para línea base, APF3 entregado, APF3 corregido y candidato PROY. Selecciona configuración solo con entrenamiento y validación. Reporta exactitud, macro-F1, precisión/recall/F1/soporte por clase y matriz de confusión con orden de clases explícito. La validación de 36 frases da 0,8333 de exactitud y 0,8374 de macro-F1 para los tres modelos de regresión logística; **no es prueba final independiente**. `external_test=null` hasta disponer de al menos 30 mensajes reales nuevos. No se publica un 36/36 ni una mejora inexistente.

## Comprobante y dashboard

El bot recibe una imagen desde WaSender, la descifra, comprueba MIME/tamaño y la sube a Storage; después llama a `verify-whatsapp-receipt`. El código de la Edge Function en el proyecto DadTvStore usa OpenAI vision para extraer monto, fecha, hora, identificador de operación, nombre y teléfono del receptor si aparecen. Rechaza imágenes que no parecen comprobantes y puede dejar un caso pendiente; cuando todas sus reglas documentales se cumplen, llama al RPC `bot_aprobar_recarga` para acreditar saldo. **La imagen y el OCR no prueban directamente el abono en Yape/Plin; no es una pasarela de pago.** El clasificador de seis intenciones no procesa ni valida el comprobante. Hay pruebas unitarias de imagen inválida y del cliente de verificación, y una prueba real previa reportada por el dueño; falta un registro anonimizado de esa transacción y verificar que la Edge Function desplegada corresponda al código local. **El dashboard actual no presenta estado individual de comprobantes**; este requisito sigue abierto.

El dashboard cuenta `model_events` por período de 1, 7, 30 o 90 días y deduplica intenciones y plataformas por conversación de 30 minutos. `product_interest_conversations` incluye consultas/pedidos, no ventas. Ventas confirmadas se consultan aparte en Supabase; la demo del 2 de diciembre registró dos mensajes, un pedido y un interés por HBO Max, sin venta. Las pruebas de `backend/tests/test_analytics.py` cubren períodos, deduplicación y separación entre intereses y ventas. Capturas del chat/panel y log anonimizado aún faltan para el paquete visual.

## Endpoint y reproducción

`POST /admin/model/predict` tiene el contrato en `docs/PROY_API_CONTRACT.md`; requiere token, valida el texto y devuelve intención/confianza/margen/hash o 422/503. No verifica pagos ni registra ventas. La suite completa del 2 de diciembre pasó 149 pruebas. El modelo exportado tiene SHA-256 `e160a5adc3dfb3c7be65759ced6287d3a6817bf8e5f961916eeb22050d79297f`.

## Dependencias para el cierre

1. Ejecutar `scripts/export-review-candidates.py` en la VM y mantener su CSV privado. Identificar al menos 30 mensajes genuinos autorizados; dos revisores los etiquetan, anonimizan y preparan el CSV final. No usar esos 30 para entrenar.
2. Ejecutar `backend/train_proy_comparison.py --external-test <csv-revisado>` una sola vez con la configuración congelada. Guardar métricas y matrices reales, incluso si empeoran.
3. Aportar capturas anonimizadas del chat, del panel y del estado de comprobante, y log operativo de la misma prueba. Confirmar versión desplegada de la Edge Function. 
4. DadTvPlay aporta acta/correo de autorización, validación de negocio, indicador antes/después, costos y decisión sobre mostrar comprobantes pendientes en el panel.


Actualizacion del 2 de diciembre: el panel incorpora en codigo un resumen de recargas por estado (pendiente/aprobada/rechazada), periodo y tenant, sin OCR ni datos personales. Una prueba verifica aislamiento entre tiendas, fechas y fallo de consulta. Falta desplegar y comprobar visualmente esta nueva vista; no equivale a una verificacion bancaria. Correccion de procedencia: el propietario confirmo posteriormente que C08 corresponde a una consulta autentica y autorizo su uso. Sus 23 filas producen 21 candidatos tras excluir dos coincidencias con entrenamiento; siguen pendientes revision de privacidad, dos etiquetas independientes y suficiencia de contexto. Los otros contactos permanecen sin confirmar. No se ejecuto evaluacion sobre esos candidatos. Las pruebas desde su numero se documentaran como controladas.
