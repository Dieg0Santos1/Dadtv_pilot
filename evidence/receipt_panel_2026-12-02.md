# Panel de comprobantes: comprobacion de despliegue

El 2 de diciembre de 2026 el propietario ejecuto `deploy-proy-dashboard.ps1` y confirmo `/health OK`. Desde fuera de la VM se obtuvo `{"ok":true,"mode":"live"}` y se verifico que el HTML publico incluye la seccion `receipt-review`. El propietario abrio el panel autenticado, selecciono 90 dias y confirmo que aparecen conteos. No compartio los tres valores exactos ni una captura; por tanto este documento no inventa esas cifras.

La consulta usa `recargas.tenant_id` y el periodo de creacion del registro; devuelve solo conteos por estado. Las pruebas locales cubren aislamiento de tenant, fechas, ausencia de OCR/datos personales y consulta fallida. La vista muestra una revision documental, no una conexion bancaria con Yape. Los rechazos ocurridos antes de guardar una recarga no se cuentan.

Pendiente: captura anonimizada del panel y evidencia de una misma imagen pasando por extraccion, decision y resultado persistido. La recarga por WhatsApp permanece desactivada en la configuracion de prueba de un contacto.
