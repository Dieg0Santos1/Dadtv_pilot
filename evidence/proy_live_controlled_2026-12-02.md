# Demo controlada PROY · 2 de diciembre de 2026

Alcance: un contacto de prueba autorizado. El script `activate-single-contact-demo.ps1` informó `DadTvBot Running`, `DadTvDashboard Stopped`, configuración limitada a un contacto, compras, renovaciones y recargas desactivadas. El respaldo de `.env` quedó en la VM; no se copia aquí.

Verificación externa de Codex: `GET https://size-crinkly-banana.ngrok-free.dev/health` devolvió HTTP 200 y `{"ok":true,"mode":"live"}`. `GET /admin/dashboard` devolvió HTTP 200. Estas dos comprobaciones no prueban por sí solas el procesamiento de WhatsApp.

Observaciones reportadas por el dueño desde la VM y WhatsApp:

1. El primer mensaje de prueba no obtuvo respuesta porque su conversación tenía `human_paused=True`. Se confirmó ese estado mediante la API administrativa y se cambió solo ese chat a `paused=False`.
2. Un mensaje nuevo de consulta recibió respuesta. En `GET /admin/analytics/recent`, el dueño observó `intent=consulta`, `confidence=0.3867`, `route=clarification`, `status=ok`. La confianza inferior al umbral llevó a una aclaración; no debe contarse como consulta segura en el resumen.
3. El mensaje controlado `Quiero comprar HBO Max por un mes` produjo una respuesta con opciones de HBO. El dueño comprobó en la API administrativa una predicción `pedido` nueva y un contador de pedidos incrementado. No se capturó aquí el valor exacto de confianza ni el total numérico del contador.

Limitación de la evidencia: las capturas de WhatsApp y dashboard, el JSON de `capture-live-evidence.py` y el log operativo anonimizado todavía no se recibieron ni se incorporaron al repositorio. Las observaciones del dueño no sustituyen esos artefactos para una revisión independiente. No hubo confirmación de compra ni pago en esta prueba.
