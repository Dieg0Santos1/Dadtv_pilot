# Datos reales para la evaluación PROY

El corpus versionado `backend/data/training_data.csv` tiene 180 filas `text,label,origin`. Todas llevan `origin=unknown`: la columna hace explícita la procedencia no documentada, **no la resuelve**. No se puede atribuir ninguna de sus filas a clientes reales, aunque algunas puedan proceder de conversaciones. No se lo etiqueta retrospectivamente como `real` ni `simulated` por suposición. Una fila nueva comprobada podrá ser `real`, `simulated` o `controlled`; el conjunto de evaluación exige `real`.

Antes de extraer contenido, `scripts/audit-message-source.py` permite contar en la VM los textos entrantes de `inbox` y los contactos distintos, excluyendo los números de prueba que figuran en `BOT_ALLOWED_PHONES`. Es una lectura de SQLite que no imprime teléfonos ni mensajes. El conteo **no** demuestra que cada fila sea un cliente real ni que exista autorización para publicarla. En la copia local del 2 de diciembre de 2026 aparecieron 15 textos de un único contacto de prueba y cero después de excluirlo; la VM puede tener un volumen diferente y debe comprobarse allí.

El dueño ejecutó el auditor en la VM el 2 de diciembre y reportó **611 textos entrantes de 10 contactos**, de los cuales **50 textos de 9 contactos** quedan tras excluir los teléfonos de prueba configurados. Son **candidatos**, no 50 registros reales acreditados: falta revisar qué contactos son clientes, autorización, anonimización y etiqueta por dos revisores. Conservar la salida del auditor como evidencia de conteo, sin exportar la base SQLite.

## Captura autorizada y archivo privado

1. DadTvPlay confirma por escrito qué conversaciones pueden usarse y si la autorización permite compartir un CSV anonimizado en el Aula Virtual o en un repositorio público. Son permisos distintos.
2. Una persona con acceso legítimo a la VM extrae una muestra del SQLite operativo a una carpeta privada. No se publica la base, sus mensajes crudos ni los comprobantes.
3. Para cada mensaje seleccionado, se eliminan nombres, teléfonos, correos, códigos de operación, direcciones, enlaces personales y credenciales. Se conserva solo el texto necesario para clasificar la intención. Si la anonimización destruye el sentido, se excluye la fila.
4. Dos revisores etiquetan de forma independiente las seis clases; registran desacuerdos y una etiqueta adjudicada. Se calcula el acuerdo entre revisores. `ya pagué` se trata como intención relacionada con pago, nunca como pago verificado.
5. Se reservan **al menos 30 filas reales nuevas** con `origin=real` únicamente para evaluación externa. Se excluyen coincidencias normalizadas con entrenamiento y validación. No se miran hasta congelar modelo y umbrales.
6. Se guarda el CSV final fuera del repositorio hasta verificar que la autorización permite publicación. Para la entrega se comparte mediante un canal privado autorizado o un archivo cifrado con contraseña transmitida por otro medio.

Esquema privado propuesto: `record_id,text,label,origin,source_system,source_period,authorization_ref,reviewer_1,reviewer_2,reviewed_label`. `record_id` es un identificador aleatorio, no un teléfono ni un ID de WhatsApp. `source_period` puede ser un mes, no una marca de tiempo exacta. `authorization_ref` apunta a una constancia custodiada por DadTvPlay, no a datos personales.

El script `backend/train_proy_comparison.py --external-test <ruta-privada>` acepta el subconjunto mínimo `text,label,origin,reviewed_label`, exige `origin=real` y `reviewed_label=true`, detecta algunos patrones de datos personales y rechaza frases idénticas al entrenamiento. **Esos filtros no sustituyen una revisión humana ni acreditan autorización.**
