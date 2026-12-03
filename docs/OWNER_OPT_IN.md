# Activar el bot solo para chats elegidos

`BOT_DEFAULT_PAUSED=true` deja el servicio y el webhook activos, pero el bot no procesa mensajes de ningún chat hasta que el propietario habilita ese contacto. Los contactos existentes se pausan durante el despliegue y se cancelan respuestas pendientes. Los nuevos contactos quedan pausados en su primer mensaje.

Desde el WhatsApp del negocio, el propietario envía `bot on` dentro del chat del cliente para habilitarlo. `bot off` lo pausa otra vez. WaSender debe enviar al webhook los eventos `message.sent` y `messages.upsert`; el control autenticado se aplica por chat.

Estos comandos se envían como mensajes normales de WhatsApp y el cliente puede verlos. El bot solo deja de responder al contacto pausado; no puede ocultar ni borrar el mensaje de control.

El despliegue también establece `BOT_TEST_CONTACTS_ONLY=false` y `BOT_SEND_ENABLED=true` para aceptar cualquier remitente y poder contestar a los chats habilitados. Conserva sin cambios los interruptores comerciales de compra, recarga y renovación existentes.
