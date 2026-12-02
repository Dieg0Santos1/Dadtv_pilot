# Panel remoto con el bot detenido

`backend/dashboard_server.py` es una aplicación FastAPI separada. Usa el mismo SQLite operativo en **modo de solo lectura**, con la misma cuenta lógica que `DadTvBot`. Sirve `/admin/dashboard` y las rutas de analítica. Requiere el token administrativo existente para los datos. Carga el clasificador local para mostrar agregados históricos **inferidos**; consulta Supabase en modo lectura para ventas y renovaciones confirmadas. No inicia cola ni trabajador, no llama a OpenAI, no envía WhatsApp y no puede comprar o recargar. La clave de servicio de Supabase permanece en la VM; el navegador recibe solo agregados.

El servidor responde a `POST /webhook/wasender` con `{"ok":true,"ignored":true,"bot_paused":true}` sin leer ni guardar el cuerpo. Por tanto, **los mensajes recibidos mientras este panel sustituye al bot no se procesan después**. Esta es la pausa global solicitada por el dueño; no usar esta modalidad si se necesita conservar mensajes para responderlos más tarde.

## VM Windows

El paquete opcional `dadtvplay-dashboard-only-v7.zip` actualiza el servicio NSSM `DadTvDashboard` en `127.0.0.1:8000` y deja `DadTvBot` detenido. Ambos no pueden ocupar el puerto a la vez. El script deja `DadTvBot` en inicio manual y `DadTvDashboard` en inicio automático para evitar conflictos tras reiniciar Windows. Conserva `.env` y la base de datos, y respalda los archivos que sustituye. V7 añade las mismas rutas de métricas y sesión al `main.py` del bot y los scripts de prueba con un solo contacto. El formulario de acceso desaparece al entrar y vuelve si la sesión caduca o se cierra.

### Actualizar desde Git en la VM, sin transferir paquetes

Con Git para Windows disponible, clona **una sola vez** este repositorio público en una carpeta separada de la instalación operativa. No inicialices Git en `C:\DadTvPlay-Pilot`: esa carpeta contiene `.env` y la base SQLite. En PowerShell como administrador:

```powershell
git clone https://github.com/Dieg0Santos1/Dadtv_pilot.git C:\DadTvPilotSource
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\DadTvPilotSource\scripts\deploy-dashboard-only.ps1'
```

En actualizaciones siguientes:

```powershell
git -C C:\DadTvPilotSource pull --ff-only origin main
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\DadTvPilotSource\scripts\deploy-dashboard-only.ps1'
```

El script comprueba que `DadTvBot` esté detenido, respalda los archivos que sustituye, reinicia únicamente `DadTvDashboard` y verifica `/health`. Desde VS Code abierto en la VM también se pueden ejecutar esos comandos en la terminal integrada; Codex en esa VM puede editar y desplegar allí si tiene acceso al repositorio y al servicio. No se debe copiar `.env` al repositorio ni compartir su contenido en el chat.

Si el túnel ngrok existente sigue encaminando `https://size-crinkly-banana.ngrok-free.dev` a `127.0.0.1:8000`, el panel estará en `https://size-crinkly-banana.ngrok-free.dev/admin/dashboard` desde cualquier dispositivo. La ruta `/health` debe indicar `mode=dashboard_only` y `bot_active=false`. La URL solo funcionará mientras el túnel esté activo; el despliegue de ngrok como servicio no forma parte de este paquete.

Las **predicciones nuevas** pueden comenzar en cero: instalar código nuevo mientras el bot estaba detenido no genera eventos retroactivos. La vista **Histórico inferido** reclasifica localmente los textos de `inbox` guardados antes del primer evento PROY, sin modificar SQLite ni presentar esas clases como decisiones tomadas en el pasado. Incluye mensajes de pruebas controladas y etiquetas no revisadas. La vista **Predicciones del bot PROY** muestra únicamente `model_events` persistidos por el flujo real.

«Predicciones recientes» muestra hasta 20 eventos `model_events` con fecha, intención, confianza, ruta y estado para auditar la integración del clasificador. No genera datos de ejemplo. Permanece vacío si el bot estuvo detenido o todavía no procesó mensajes con esta versión. Los dos rankings de plataformas se paginan de diez en diez en el navegador, sin cambiar el cálculo de los totales.

Las compras confirmadas se cuentan por `pagos_ventas.tipo=venta` y `venta_id` distinto, enlazadas con `ventas → cuentas_servicios → servicios`. Las renovaciones del período son pagos `tipo=renovacion`. Si una venta perdió el enlace a su servicio, queda en “sin plataforma identificable”; los pagos de combos sin `venta_id` se excluyen. Los rankings incluyen plataformas del catálogo con cero consultas o ventas. La fracción histórica de ventas pagadas que alguna vez registraron una renovación se calcula sobre **todo el historial**, con numerador y denominador; los demás recuentos respetan el período elegido. Incluye compras recientes todavía no elegibles para renovar, por lo que **no es una probabilidad predictiva**. El panel separa claramente consultas de ventas.

Al ingresar el token una vez, el servidor entrega una cookie firmada `HttpOnly`, `Secure` y `SameSite=Strict` durante siete días. El token no se guarda en `localStorage`. “Cerrar sesión” elimina esa cookie. Si se cambia `ADMIN_API_TOKEN`, las sesiones anteriores dejan de funcionar.

## Cambio posterior al bot

Para reanudar WhatsApp, primero se detiene `DadTvDashboard` y se cambia su inicio a manual; luego se inicia `DadTvBot` y se verifica que `/health` reporte `mode=live`. Este cambio debe hacerse solo cuando el dueño pida reactivar el bot. Si el túnel conserva el mismo destino local, la URL del webhook no cambia. El script de despliegue **no** realiza ese cambio.

Tras autorización expresa para la demo, ejecutar `scripts/switch-to-live-demo.ps1` como administrador en la VM. Si el bot no arranca en modo `live`, el script intenta restaurar el panel. Para volver a la pausa global, ejecutar `scripts/switch-to-paused-dashboard.ps1`; si el panel falla, el bot queda detenido. Ninguno de los dos scripts compra, recarga ni envía mensajes por sí mismo. Con el bot activo, el dashboard selecciona por defecto «Predicciones del bot PROY».

Para una prueba con **un solo contacto**, usar `scripts/activate-single-contact-demo.ps1` en lugar de `switch-to-live-demo.ps1`. El script pregunta el número en la consola, crea un respaldo de `.env`, restringe `BOT_ALLOWED_PHONES` a ese contacto y desactiva temporalmente compras, renovaciones y recargas por WhatsApp. Valida la configuración y el estado antes de anunciar éxito. Al terminar, ejecutar `switch-to-paused-dashboard.ps1`; con el bot detenido se puede restaurar el respaldo mediante `restore-single-contact-env.ps1 -BackupPath <ruta-del-respaldo>`. No copiar el respaldo ni `.env` al repositorio.

Para guardar evidencia sin teléfonos ni texto, ejecutar `scripts/capture-live-evidence.py` antes y después de un mensaje de prueba, usando el Python de `C:\DadTvPlay-Pilot\.venv`. Guarda archivos en `C:\DadTvEvidence` con hora UTC, estado, hash del modelo, métricas y las últimas predicciones. El dueño debe revisar los archivos y anonimizar las capturas de WhatsApp antes de compartirlos.

Para la rúbrica PROY, el modo de solo lectura permite revisar datos históricos desde otra red, pero **no demuestra** el recorrido de un mensaje nuevo por el modelo. Ese recorrido exige una ventana controlada con `DadTvBot` activo y capturas/logs anonimizados.
