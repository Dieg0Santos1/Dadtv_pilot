# Contrato de inferencia y analítica PROY

Las rutas administrativas de control requieren `Authorization: Bearer <ADMIN_API_TOKEN>` por HTTPS. Las rutas **de lectura del dashboard** aceptan ese encabezado o una cookie firmada, `HttpOnly`, `Secure` y `SameSite=Strict` que caduca a los siete días. `POST /admin/dashboard/login` exige Bearer; `POST /admin/dashboard/logout` borra la cookie. La cookie no autoriza `POST /admin/conversations/pause` ni otros controles que alteran el bot. El token no se guarda en `localStorage`.

## Inferencia sin efectos comerciales

`POST /admin/model/predict` acepta `{"text":"Quiero HBO"}`. `text` debe contener entre 1 y 4096 caracteres y no ser solo espacios. Respuesta 200: `intent` en las seis clases, `confidence` y `margin` entre 0 y 1, `in_vocabulary` booleano, `model_sha256` y `action="read_only"`. Un texto inválido devuelve 422; modelo ausente, demorado más de 0,75 s o salida inválida devuelve 503 sin exponer el texto. Esta ruta no envía WhatsApp, no registra eventos y no verifica pagos.

En el flujo de WhatsApp, el backend llama al mismo artefacto exportado antes de elegir la ruta. Si la confianza o el margen no alcanzan los umbrales configurados en `.env`, pide aclaración. Si el modelo falla, tarda o produce una clase no válida, contesta con una salida segura y registra `status=error|timeout|invalid`. La confirmación de compra y la verificación de comprobantes permanecen en las reglas comerciales y la función de validación de Supabase.

## Eventos y panel

`GET /admin/analytics?days=1|7|30|90` devuelve conteos por intención y producto mencionado en conversaciones distintas. `GET /admin/analytics/recent` devuelve hasta 20 predicciones sin texto ni teléfono. `GET /admin/analytics/handovers` muestra chats derivados al asesor. `GET /admin/analytics/commerce?days=1|7|30|90` agrega pagos reales de Supabase sin exponer filas de clientes. `GET /admin/analytics/history?days=1|7|30|90` reclasifica mensajes anteriores al primer evento PROY, rotulados como histórico inferido que puede incluir pruebas. Las rutas se sirven tanto en `main.py` con bot activo como en `dashboard_server.py` con bot detenido. El panel está en `/admin/dashboard`.

SQLite guarda `model_events`: `event_key` (identificador del mensaje del proveedor), `contact_digest`, `conversation_id`, `occurred_at`, `intent`, `confidence`, `margin`, `route`, `status`, `model_sha256`, `input_sha256`. La entrada original ya está en `inbox.message` y se puede relacionar por `account` y `provider_id` con `event_key`. `model_event_products` guarda `product_key` y `product_name`. Las consultas son intereses detectados; **no son ventas confirmadas**. Una conversación nueva comienza después de 30 minutos sin eventos del mismo contacto. La misma plataforma o intención cuenta una vez por conversación dentro del período consultado.

La huella de entrada permite cotejo, pero los mensajes crudos en `inbox` e `history` exigen definir retención, acceso y aviso antes de acreditar cumplimiento de privacidad. No se copian esos datos al repositorio.


Actualizacion 2026-12-03: comandos completos de consulta de saldo usan la ruta balance_readonly. Consultan la cuenta autenticada por el remitente, respetan la pausa y no llaman al clasificador ni generan model_events. No confirman ni cobran pedidos. Las frases de reclamo que mencionan saldo siguen por el clasificador.


2026-12-03: catalog_fallback permite responder consultas explicitas de disponibilidad con baja confianza si la clase propuesta es consulta/pedido y hay un producto mencionado en el catalogo real. Solo ofrece opciones o informa falta de stock; no confirma compras. Conserva la confianza original en model_events. No cuenta como mejora de exactitud del clasificador ni modifica umbrales/modelo.
