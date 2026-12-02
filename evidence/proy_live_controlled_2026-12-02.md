# Demo controlada PROY · 2 de diciembre de 2026

Alcance: un contacto de prueba autorizado. El script `activate-single-contact-demo.ps1` informó `DadTvBot Running`, `DadTvDashboard Stopped`, configuración limitada a un contacto, compras, renovaciones y recargas desactivadas. El respaldo de `.env` quedó en la VM; no se copia aquí.

Verificación externa de Codex: `GET https://size-crinkly-banana.ngrok-free.dev/health` devolvió HTTP 200 y `{"ok":true,"mode":"live"}`. `GET /admin/dashboard` devolvió HTTP 200. Estas dos comprobaciones no prueban por sí solas el procesamiento de WhatsApp.

Observaciones reportadas por el dueño desde la VM y WhatsApp:

1. El primer mensaje de prueba no obtuvo respuesta porque su conversación tenía `human_paused=True`. Se confirmó ese estado mediante la API administrativa y se cambió solo ese chat a `paused=False`.
2. Un mensaje nuevo de consulta recibió respuesta. En `GET /admin/analytics/recent`, el dueño observó `intent=consulta`, `confidence=0.3867`, `route=clarification`, `status=ok`. La confianza inferior al umbral llevó a una aclaración; no debe contarse como consulta segura en el resumen.
3. El mensaje controlado `Quiero comprar HBO Max por un mes` produjo una respuesta con opciones de HBO. El snapshot administrativo compartido por el dueño registra `intent=pedido`, `confidence=0.7433169625`, `margin=0.6705941967`, `route=quote`, `status=ok`. El resumen de 24 horas registra dos mensajes clasificados, una conversación, un pedido, un interés por HBO Max, cero fallos y una aclaración. **Interés por producto no equivale a venta confirmada.** El SHA-256 del modelo coincide con el artefacto versionado.

El JSON compartido por el dueño se conserva en una [copia reducida](proy_live_snapshot_2026-12-02.json), sin las huellas `input_sha256` ni texto o teléfono. Limitación: el archivo fue pegado por el dueño; Codex no lo descargó directamente de la VM. Las capturas de WhatsApp y dashboard y el log operativo anonimizado todavía no se recibieron. No hubo confirmación de compra ni pago en esta prueba.
