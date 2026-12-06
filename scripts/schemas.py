"""Esquemas JSON para Firecrawl (formato json). Contrato fijo: no modificar desde scripts de extracción."""

_str = {"type": ["string", "null"]}
_int = {"type": ["integer", "null"]}

# Página o portal con VARIOS fondos (listado).
LISTADO_FONDOS = {
    "type": "object",
    "properties": {
        "fondos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nombre": {"type": "string"},
                    "institucion": _str,
                    "estado": {**_str, "description": "abierto, cerrado, próximamente, etc."},
                    "categoria": _str,
                    "monto_max_texto": {**_str, "description": "monto máximo tal como aparece, p. ej. '$3.000.000'"},
                    "fecha_inicio_texto": _str,
                    "fecha_fin_texto": _str,
                    "beneficiarios": {**_str, "description": "quiénes pueden postular, textual"},
                    "url_detalle": _str,
                    "url_bases": {**_str, "description": "enlace al PDF o página de bases"},
                },
                "required": ["nombre"],
            },
        }
    },
    "required": ["fondos"],
}

LISTADO_PROMPT = (
    "Extrae cada fondo concursable listado. Copia montos y fechas tal como aparecen en el texto, "
    "sin inventar. Si un dato no está, usa null."
)

# Bases de UN fondo (normalmente un PDF).
BASES_FONDO = {
    "type": "object",
    "properties": {
        "nombre": {"type": "string"},
        "institucion": _str,
        "comuna": _str,
        "anio": _int,
        "monto_max_texto": _str,
        "beneficiarios": {**_str, "description": "tipos de organizaciones que pueden postular, textual"},
        "requisitos": {
            "type": "array",
            "description": "requisitos de admisibilidad y documentos obligatorios",
            "items": {
                "type": "object",
                "properties": {
                    "documento": {"type": "string", "description": "documento o requisito, resumido"},
                    "condicion": {**_str, "description": "condición (vigencia, plazo, firma, etc.)"},
                    "cita_textual": {"type": "string", "description": "frase COPIADA LITERALMENTE de las bases"},
                    "pagina": {**_int, "description": "número de página del PDF si se puede saber"},
                },
                "required": ["documento", "cita_textual"],
            },
        },
        "hitos": {
            "type": "array",
            "description": "calendario: postulación, subsanación/admisibilidad, evaluación, adjudicación, rendición",
            "items": {
                "type": "object",
                "properties": {
                    "etapa": {"type": "string", "description": "nombre de la etapa tal como aparece"},
                    "fecha_inicio_texto": _str,
                    "fecha_fin_texto": _str,
                    "cita_textual": _str,
                },
                "required": ["etapa"],
            },
        },
    },
    "required": ["nombre", "requisitos"],
}

BASES_PROMPT = (
    "Son las bases de un fondo concursable para organizaciones comunitarias en Chile. "
    "Extrae los requisitos de admisibilidad y documentos obligatorios; en cita_textual copia la frase "
    "exacta del documento, sin parafrasear. Extrae las fechas del calendario tal como aparecen. "
    "No inventes datos: usa null si no aparecen."
)

# Nómina de adjudicados / no adjudicados / admisibles.
NOMINA = {
    "type": "object",
    "properties": {
        "concurso": _str,
        "anio": _int,
        "filas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "organizacion": {"type": "string"},
                    "proyecto": _str,
                    "monto_texto": _str,
                    "estado": {**_str, "description": "adjudicado, no adjudicado, admisible, inadmisible"},
                    "direccion": _str,
                    "unidad_vecinal": _str,
                },
                "required": ["organizacion"],
            },
        },
    },
    "required": ["filas"],
}

NOMINA_PROMPT = (
    "Extrae cada fila de la nómina: nombre de la organización, proyecto, monto y estado. "
    "No incluyas RUT ni nombres de personas naturales (representantes): omítelos."
)
