# Weekly Fondos Balanz — instrucciones para Claude

Este repo publica el tablero Weekly Fondos en https://weekly-fondos-dashboard.vercel.app/.
Vercel redeploya solo con cada push a `main`. El sitio es estático: lo único que
cambia cada semana es `index.html`.

## Cuando te piden "actualizá el weekly fondos"

El colaborador ya cargó los inputs en los Excel y corrió la macro
`Weekly_Master.xlsm` (botón "Actualizar y generar reporte" de la hoja Panel).
La macro deja el archivo `index.html` en la carpeta de OneDrive
`FCI - Matias\Weekly Fondos`. Tu trabajo empieza ahí.

1. **Conseguí el `index.html` nuevo.**
   - Si el colaborador lo adjuntó al chat, usá ese archivo.
   - Si la carpeta `Weekly Fondos` está conectada a la sesión, tomalo de ahí.
   - Si no tenés ninguna de las dos, pedile que adjunte el `index.html` de esa
     carpeta. No lo busques en otro lado ni uses versiones con fecha en el nombre.
   - Copialo siempre byte a byte. Nunca lo reescribas ni lo reconstruyas a mano.

2. **Traé lo último del repo:** `git pull origin main`.

3. **Recalculá con CAFCI** sobre una copia del archivo nuevo (no sobre el de
   OneDrive):

   ```
   python3 scripts/completar_desde_cafci.py <ruta_de_la_copia>
   ```

   Reemplaza en todos los fondos la volatilidad (21 retornos, raíz de 252), el
   rendimiento 7 días y el YTD con la API CAFCI (https://cafci.vercel.app),
   sobre la clase de referencia y en la moneda de la clase. Mostrale al
   colaborador la tabla que imprime (anterior → nuevo).
   - Si termina con "NO SE COMPLETÓ", el archivo queda como lo dejó la macro.
     Explicale el motivo (API caída, planilla del cierre todavía no publicada,
     fondo nuevo sin código CNV) y preguntale si publica con los datos de la
     macro o espera. Si es un fondo nuevo, buscá su código en
     `https://cafci.vercel.app/api/catalogo?buscar=<nombre>`, agregalo a
     `CODIGO_CNV` en el script, commitealo y volvé a correrlo.
   - Si la sesión no llega a `cafci.vercel.app`, pasa lo mismo: avisá y
     preguntá.

4. **Validá e instalá:**

   ```
   python3 scripts/validar_index.py <ruta_de_la_copia> --instalar
   ```

   - Salida 0: sin observaciones.
   - Salida 1: hay advertencias. Mostráselas al colaborador tal cual, en
     castellano simple, y preguntale si publica igual o corrige y vuelve a
     correr la macro. No publiques sin su respuesta.
   - Salida 2: hay errores. No publiques. Explicale qué falló.
   - Salida 3: es idéntico a lo publicado. Avisale que no hay nada nuevo;
     lo más probable es que falte correr la macro.

5. **Publicá** (solo con salida 0, o salida 1 confirmada por el colaborador):

   ```
   git add index.html
   git commit -m "Actualizar Weekly Fondos al cierre DD/MM/AAAA (volatilidad, 7D e YTD de CAFCI)"
   git push origin main
   ```

   Usá la fecha de cierre que informa el validador. Se publica directo a
   `main`; no abras ramas ni pull requests para la actualización semanal.

6. **Verificá la página.** Esperá el deploy (suele tardar menos de un minuto) y
   confirmá que https://weekly-fondos-dashboard.vercel.app/ contiene
   `const REPORT_DATE = "DD/MM/AAAA"` con la fecha nueva. Si a los 5 minutos
   sigue la fecha vieja, avisale al colaborador en vez de reintentar.

7. **Cerrá con un resumen corto:** fecha de cierre, patrimonio total, los
   fondos que más cambiaron con el recálculo de CAFCI y las advertencias que
   quedaron publicadas, si hubo.

## Qué no hacer

- No edites a mano los datos dentro de `index.html`. Volatilidad, 7 días e YTD
  los pone `completar_desde_cafci.py`; el resto (patrimonio, TNA, TIR,
  duration, composición, comentarios) se corrige en los Excel y se vuelve a
  correr la macro.
- No abras ni modifiques los Excel de origen (`Tabla weekly Fondos.xlsx`,
  `Comments - Daily.xlsx`, `Weekly_Master.xlsm`). Tienen autoguardado.
- No toques `WEEKLY/`, `factsheets.json` ni `scripts/index-factsheets.mjs` en
  una actualización semanal.

## Cómo está armado

| Archivo | Rol |
|---|---|
| `index.html` | Tablero completo en un solo archivo: template + Chart.js + datos de la semana. Lo genera la macro. |
| `WEEKLY/` | PDF de factsheets, `AAAAMMDD.NombreFondo.esp.pdf`. Se actualizan una vez por mes. |
| `factsheets.json` | Índice del factsheet más reciente por fondo. Lo regenera solo un GitHub Action cuando cambia `WEEKLY/`. |
| `scripts/completar_desde_cafci.py` | Recalcula volatilidad, 7D e YTD con la API CAFCI antes de publicar. |
| `scripts/validar_index.py` | Validación previa a publicar. |
| `scripts/index-factsheets.mjs` | Generador de `factsheets.json`. |
| `.vercelignore` | Evita que estos archivos internos se sirvan en la página pública. |

El código del tablero no se edita en este repo: sale de `template.html`, que
vive en la carpeta de OneDrive junto a la macro. Un cambio de diseño o de
lógica se hace ahí y llega al repo con la siguiente corrida. Si el validador
avisa que "el código del tablero cambió", confirmá con el colaborador que
alguien modificó `template.html` a propósito.

## Actualización mensual de factsheets

Subir los PDF nuevos a `WEEKLY/` con el nombre `AAAAMMDD.NombreFondo.esp.pdf`
y hacer push. El índice se regenera solo; no edites `factsheets.json` a mano.
