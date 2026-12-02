# Cambios PROY respecto de APF3

- Panel administrativo para consultas, pedidos, reclamos, interés por plataforma y derivaciones humanas. Las predicciones se guardan en SQLite; el panel consulta la base en cada carga.
- Normalización de nombres de plataformas a partir del catálogo real. Los conteos de interés no representan ventas.
- Inferencia formal `POST /admin/model/predict` con validación de entrada y salida. Espera máxima de 0,75 s y respuesta segura ante error.
- Registro de clase, confianza, margen, ruta, estado, versión SHA-256, fecha y huella de entrada; referencia al mensaje original de la bandeja de entrada.
- Comparación reproducible con línea base, configuración APF3 reproducida, APF3 con controles de integridad y búsqueda PROY por CV. Se conserva el artefacto APF3 porque el candidato no mejora la validación descriptiva.
- La ficha de coherencia declara explícitamente los criterios que aún no cumplen por falta de procedencia y muestra externa real. La mejora de modelo permanece exploratoria.
- Correcciones de recepción de primer contacto WaSender y consulta de catálogo que ya estaban en el código local, con pruebas añadidas.
- Unificación de rutas comerciales, histórico inferido y sesión privada entre el panel con bot detenido y `main.py` con bot activo. La cookie solo autoriza lecturas; los controles que modifican chats siguen requiriendo Bearer. Scripts preparados para alternar servicios y capturar evidencia sin mensajes ni teléfonos; falta instalarlos y ejecutar la prueba real de WhatsApp.
