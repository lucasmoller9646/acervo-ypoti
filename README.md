# Acervo Ypoti — catalogación automática de fotos y videos

Cataloga con IA todo el material de la unidad compartida **Marketing Ypoti** y lo registra en la planilla
**Catálogo Acervo Ypoti** (carpeta `_SISTEMA`).

## Cómo se usa (equipo)

1. Subí fotos y videos nuevos a **`00_ENTRADA`**. Nada más.
2. Cada 2 horas el sistema los toma, les asigna un código (`YPT-2026-00123`), los clasifica, escribe una fila
   en la planilla, los renombra (`YPT-2026-00123_confinamiento_aerea.jpg`) y los mueve a `ACERVO/<año>`
   (o a `DESCARTE` si la calidad es 1/5 — nunca se borra nada).
3. Para buscar: filtros de la pestaña **Catalogo**, o el buscador normal de Drive (la descripción de cada archivo
   tiene las etiquetas).
4. Si una etiqueta está mal, corregila en la planilla. El sistema no vuelve a escribir filas ya clasificadas.
   La columna **Notas (manual)** es libre.

## Estructura de la unidad compartida

| Carpeta | Uso |
|---|---|
| `00_ENTRADA` | Única carpeta donde se sube material nuevo |
| `ACERVO/<año>` | Material catalogado |
| `DESCARTE` | Calidad 1/5 (desenfocado, oscuro, accidental) |
| `_SISTEMA` | Planilla e importación de Megusta. No tocar. |

## Qué es automático y qué es IA

Ver la pestaña **Vocabulario** de la planilla. Resumen:

- **Automático (sin IA):** código, tipo, formato, fecha de captura, orientación, resolución, duración, tamaño,
  origen/cámara, estancia por GPS (polígonos del repositorio NDVI), tema y evento según la carpeta original,
  grupo de fotos casi iguales.
- **IA (Claude Haiku):** tema principal y secundarios, categoría animal (incluye *animal gordo listo para faena*),
  raza (cebú / híbrido), cantidad de animales, personas, rostro reconocible, plano, escenario, luz, logo Ypoti,
  marcas de terceros, material original o pieza gráfica, espacio para texto, nota de calidad, descripción,
  palabras clave.
- Fotos: la IA ve la miniatura (640 px). Videos: la IA ve un mosaico de 4 cuadros (10 %, 35 %, 60 % y 85 % de la
  duración), extraídos con ffmpeg sin descargar el video entero.
- Fotos casi iguales del mismo día: solo la primera va a la IA; las demás heredan su clasificación.

## Configuración (una vez)

Secrets del repositorio (Settings → Secrets and variables → Actions):

| Secret | De dónde sale |
|---|---|
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Cliente OAuth (tipo Web) del proyecto de Google Cloud, app *Interna* |
| `GOOGLE_REFRESH_TOKEN` | OAuth Playground con esas credenciales, alcances `drive` y `spreadsheets`, cuenta lucasmoller@ypoti.com |
| `ANTHROPIC_API_KEY` | console.anthropic.com → API keys |

Variable opcional `ACERVO_SINCRONIZAR_MEGUSTA` = `0` para dejar de mirar la carpeta original de Megusta.

## Ejecutar a mano

Actions → *Catalogar acervo* → *Run workflow* → modo `completo` | `catalogar` | `inventario`.
La pestaña **Uso** registra cada ejecución (archivos, llamadas a la IA y tokens).
