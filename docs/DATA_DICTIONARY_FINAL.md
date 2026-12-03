# Diccionario y procedencia

El CSV de desarrollo conserva `text` (texto para clasificar), `label` (consulta, pedido, reclamo, fuera_de_tema, ofensivo o spam) y `origin`. Las 180 filas historicas tienen `origin=unknown`: su procedencia no quedo documentada. Esta categoria expresa una brecha; no satisface el requisito de origen real/simulado de la consigna. No contiene una evaluacion real final.

Los valores permitidos para nuevos registros son `real` (interaccion autentica confirmada), `simulated` (frase construida), `controlled` (mensaje enviado como parte de una prueba) y `unknown` (sin evidencia de origen). La prueba externa solo acepta `real` y requiere `reviewed_label=true`, que significa que la etiqueta ya fue revisada, no que el texto haya sido simplemente exportado.

Los archivos privados de preparacion usan `record_id` aleatorio, `contact_ref` para consultar el mapa privado de la VM, `source_month`, texto para revision, etiquetas y notas. Ninguno debe publicarse automaticamente. El mapa con telefonos permanece privado. Para publicacion se eliminan `contact_ref` y los identificadores operativos, y se revisan nombres y otros identificadores en el texto.

Al 2 de diciembre, el propietario confirmo origen real y uso autorizado de C08: 23 mensajes, 21 candidatos tras excluir coincidencias con entrenamiento. Los otros contactos no tienen confirmacion de origen. El lote no acredita todavia 30 registros reales utilizables.

Las tablas `evidence/model_tables/` contienen resultados de validacion descriptiva: exactitud, macro-F1, precision, recall, F1 y soporte por clase. Las matrices tienen filas reales y columnas predichas. No son resultados de una prueba final independiente.
