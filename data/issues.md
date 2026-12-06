# Issues de datos (consolidado)

Regla: no se inventan datos; ante falla se baja `confianza` y se registra aquí.

## Croma (normativa)
- Ley 19.418 no está indexada en Croma LeyChile: `norm("Ley 19418")` = found:false; búsquedas por número 19418, DFL 58/1997 y DFL 1/2006 = 0 resultados.
- Alternativa en la demo: `GET /normas?ley=19418` muestra dictámenes de Contraloría que citan la ley (p. ej. 74643/2014 sobre Fondeve, 17723/2016).

## Firecrawl
- `ERR_TUNNEL_CONNECTION_FAILED` en PDFs de documentos.munistgo.cl y pmv.dideco.cl. Los PDFs se descargaron directo (curl) y se leyeron con pypdf: página exacta y cita verificable.
- La extracción JSON alucinó en Ñuñoa (visor PDF): filas "Organización A", "Calle Falsa 123". Descartadas; se usaron los PDFs.
- Santander: bases servidas en visor PDF.js; sin texto verificable, 0 requisitos.
- Ñuñoa: bases 2026 (FONDEVE, Corazón de Barrio, Ñuñoa más Segura) descargadas directo desde nunoa.cl y leídas con pypdf; el calendario no trae año (se asume 2026).

## fondosgob
- 'Fondo Nacional de Desarrollo Regional - FNDR 8% Comunitario' figura abierto pero fecha_fin_texto=23/05/2025 ya pasó; verificar estado
- 'CONCURSO DE VINCULACIÓN CON LA COMUNIDAD 8% PARA GRANDES EVENTOS GOBIERNO REGIONAL DE ANTOFAGASTA AÑO 2026' figura abierto pero fecha_fin_texto=06/03/2026 ya pasó; verificar estado
- 'FONDO DE FORTALECIMIENTO DE ORGANIZACIONES DE INTERÉS PÚBLICO (FFOIP)' figura abierto pero fecha_fin_texto=24/04/2026 ya pasó; verificar estado
- 'SUBVENCIÓN MUNICIPAL PUDAHUEL 2026' figura abierto pero fecha_fin_texto=28/04/2026 ya pasó; verificar estado

## lapintana
- bases https://pmv.dideco.cl/Bases-Fondo-PMV-2026-Con-Todas-Las-Organizaciones.pdf: InternalServerError: Internal Server Error: Failed to scrape. The URL failed to load in the browser with error code "ERR_TUNNEL_CONNECTION_FAILED". Firecrawl encountered an internal proxy error while establishing the tunnel. This is an internal Firecrawl proxy error. Please retry or contact support. - No additional error details provided.

## munistgo
- no se encontró link de calendario en el home (sin palabra 'calendario'/'cronograma')
- nomina https://documentos.munistgo.cl/wp-content/uploads/2026/07/NOMINA-BENEFICIARIOS-FONDOS-CONCURSABLES-2026.pdf: InternalServerError: Internal Server Error: Failed to scrape. The URL failed to load in the browser with error code "ERR_TUNNEL_CONNECTION_FAILED". Firecrawl encountered an internal proxy error while establishing the tunnel. This is an internal Firecrawl proxy error. Please retry or contact support. - No additional error details provided.
- bases https://documentos.munistgo.cl/wp-content/uploads/2026/03/Fondos-Concursables-2026-mod23.pdf: InternalServerError: Internal Server Error: Failed to scrape. The URL failed to load in the browser with error code "ERR_TUNNEL_CONNECTION_FAILED". Firecrawl encountered an internal proxy error while establishing the tunnel. This is an internal Firecrawl proxy error. Please retry or contact support. - No additional error details provided.
- nomina https://documentos.munistgo.cl/fondos-concursables-2026-proyectos-admisibles-e-inadmisibles/: InternalServerError: Internal Server Error: Failed to scrape. The URL failed to load in the browser with error code "ERR_TUNNEL_CONNECTION_FAILED". Firecrawl encountered an internal proxy error while establishing the tunnel. This is an internal Firecrawl proxy error. Please retry or contact support. - No additional error details provided.

## normalize
# Issues de normalize.py

- munistgo: tipos_org de FONSEVE y de los fondos temáticos = lista general (las bases no restringen destinatarios salvo FONDEVE -> junta_vecinos); es una inferencia.
- munistgo: el calendario p.8 tiene una inconsistencia ('Aprobación del Concejo' 18 de mayo a 02 de mayo): se omitió esa etapa. Las fechas del calendario son 'referenciales' según el PDF.
- munistgo: hito rendicion solo con fecha_fin (15-12-2026, p.37); las bases no dan inicio explícito.
- munistgo nómina: 502 filas parseadas; 0 omitidas por RUT de persona natural (<50.000.000). La nómina trae RUT, que permite distinguir personas (RUT<50M) de personas jurídicas; ninguna fila restante es persona natural.
- munistgo nómina: 176 filas vienen en una sola línea de texto, sin poder separar organización de proyecto; en esas `organizacion` contiene organización+proyecto y `proyecto`=None.
- munistgo nómina: 240 montos truncados por el PDF (p. ej. '$960,00') -> monto=None (no se asume el valor real).
- munistgo nómina: el PDF no indica el tipo de fondo por fila -> fondo_nombre=None. No trae direcciones: el mapa será a nivel de comuna (lat/lon=None). RUT descartados.
- nunoa (adjudicados): 86 filas; 12 filas FONDEVE omitidas (organización y proyecto vienen pegados sin separador); 0 líneas no reconocidas/omitidas. anio=2025 tomado de la URL del PDF (/2025/), el texto no lo indica. 'proyecto' = lineamiento (el PDF no lista nombre de proyecto ni monto).
- nunoa (no adjudicados): 174 filas; 19 filas FONDEVE omitidas (organización y proyecto vienen pegados sin separador); 0 líneas no reconocidas/omitidas. anio=2025 tomado de la URL del PDF (/2025/), el texto no lo indica. 'proyecto' = lineamiento (el PDF no lista nombre de proyecto ni monto).
- nunoa 2026 (FONDEVE, Corazón de Barrio, Ñuñoa más Segura): el calendario p.2 no trae año en las fechas de postulación/evaluación/adjudicación ('14 de mayo'); se asumió 2026 (decreto del 13-05-2026) -> fecha inferida, confianza -0.2.
- nunoa 2026: sin hito 'subsanacion': las bases no fijan etapa de subsanación (solo 'Revisión de admisibilidad' 1-4 de junio). Hito adjudicacion = Aprobación del Concejo (17-jun) a Publicación de resultados (18-jun), fechas 'podrán variar' según las bases. Rendición: solo fecha_fin 31-12-2026.
- nunoa 2026: tipos_org inferidos: FONDEVE solo juntas de vecinos (organizaciones funcionales/copropiedad solo vía patrocinio de una JJVV); Corazón de Barrio incluye otra_osc por mención de fundaciones y corporaciones en la presentación; Más Segura = juntas de vecinos y organizaciones funcionales (comités de seguridad y copropiedades quedan bajo 'entre otras').
- nunoa 2026: la p.7 de cada PDF solo trae firma electrónica; los nombres de autoridades firmantes y direcciones no se copiaron. Montos: FONDEVE $5.000.000 por proyecto; Corazón de Barrio y Más Segura $3.000.000 por proyecto (fondo total $100.000.000 c/u, no modelado).
- nunoa: sin direcciones, RUT ni montos en las nóminas; mapa a nivel de comuna. Se revisaron manualmente los nombres cortos sin palabra de organización: todos son organizaciones (p. ej. 'Teatro La Raíz'), ninguna fila omitida por persona natural.
- lapintana: PDF escaneado sin texto (OCR no hecho) -> fondo mínimo, confianza 0.1, sin requisitos, fechas ni monto.
- fondosgob «FONDO DE FORTALECIMIENTO DE ORGANIZACION»: cita de requisito descartada (no está en el markdown cacheado): «Aquellas organizaciones que no poseen la calidad de interés público, deben solic»
- fondosgob: solo 9 fondos en los listados extraídos (Firecrawl devolvió una muestra de cada categoría); requisitos solo para FFOIP y Subvención Pudahuel (items 'bases'). Sin 'pagina' (web).
- fondosgob: monto_max = mayor monto citado en el texto ('Entre $X y $Y' -> Y); 'No aplica'/'-' -> None.
- santander: cita de requisito descartada (no está en el markdown cacheado): «Los postulantes deberán presentar un documento de identificación de la organizac»
- santander: cita de requisito descartada (no está en el markdown cacheado): «Los estatutos de la organización deben estar vigentes y debidamente inscritos.»
- santander: cita de requisito descartada (no está en el markdown cacheado): «Es necesario presentar un informe que detalle las actividades recientes ejecutad»
- santander: fechas sin año ('miércoles 06 de mayo'): año 2026 tomado del nombre del fondo (inferido, -0.2).
- santander: item santander_bases_1 ignorado (placeholders 'Copia la frase exacta...'). El markdown de santander_bases_1_pdf es solo el visor PDF.js (sin texto de bases), por lo que ninguna cita de requisito verifica -> 0 requisitos. Sin monto_max publicado.
- santander: tipos_org tomado de la lista 'entre ellas...' del markdown (juntas de vecinos, clubes de adulto mayor/deportivos, centros culturales, fundaciones/corporaciones).

## santander
- bases https://banco.santander.cl/informacion/resultados-de-concursos/archivos/bases-fondos-concursables-2026 sin contenido real (1418 chars, placeholder=True); reintento con parsers=pdf

