# Panel remoto con el bot detenido

`backend/dashboard_server.py` es una aplicación FastAPI separada. Usa el mismo SQLite operativo en **modo de solo lectura**, con la misma cuenta lógica que `DadTvBot`. Sirve `/admin/dashboard` y las tres rutas de analítica. Requiere el token administrativo existente para los datos. No carga el clasificador, no inicia cola ni trabajador, no llama a Supabase/OpenAI, no envía WhatsApp y no puede comprar o recargar.

El servidor responde a `POST /webhook/wasender` con `{"ok":true,"ignored":true,"bot_paused":true}` sin leer ni guardar el cuerpo. Por tanto, **los mensajes recibidos mientras este panel sustituye al bot no se procesan después**. Esta es la pausa global solicitada por el dueño; no usar esta modalidad si se necesita conservar mensajes para responderlos más tarde.

## VM Windows

El paquete `dadtvplay-dashboard-only-v2.zip` coloca el servicio NSSM `DadTvDashboard` en `127.0.0.1:8000` y deja `DadTvBot` detenido. Ambos no pueden ocupar el puerto a la vez. El script deja `DadTvBot` en inicio manual y `DadTvDashboard` en inicio automático para evitar conflictos tras reiniciar Windows. Conserva `.env` y la base de datos, y respalda los archivos que sustituye. V2 corrige el paso de verificación de PowerShell a Python que falló en la primera instalación.

Si el túnel ngrok existente sigue encaminando `https://size-crinkly-banana.ngrok-free.dev` a `127.0.0.1:8000`, el panel estará en `https://size-crinkly-banana.ngrok-free.dev/admin/dashboard` desde cualquier dispositivo. La ruta `/health` debe indicar `mode=dashboard_only` y `bot_active=false`. La URL solo funcionará mientras el túnel esté activo; el despliegue de ngrok como servicio no forma parte de este paquete.

El panel puede comenzar con cero predicciones: instalar código nuevo mientras el bot estaba detenido no genera eventos retroactivos. Nunca se deben reconstruir métricas inventadas de chats anteriores. Cuando se reactive el bot y procese mensajes nuevos, `model_events` se poblará y el panel volverá a mostrar esos datos incluso durante una pausa posterior.

## Cambio posterior al bot

Para reanudar WhatsApp, primero se detiene `DadTvDashboard` y se cambia su inicio a manual; luego se inicia `DadTvBot` y se verifica que `/health` reporte `mode=live`. Este cambio debe hacerse solo cuando el dueño pida reactivar el bot. Si el túnel conserva el mismo destino local, la URL del webhook no cambia. El script de despliegue **no** realiza ese cambio.

Para la rúbrica PROY, el modo de solo lectura permite revisar datos históricos desde otra red, pero **no demuestra** el recorrido de un mensaje nuevo por el modelo. Ese recorrido exige una ventana controlada con `DadTvBot` activo y capturas/logs anonimizados.
