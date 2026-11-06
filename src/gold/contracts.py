"""Contratos de datos, esquemas canónicos y aserciones de calidad para la capa Gold."""

from typing import Dict, Any, List

# 1. Esquema: avisos_unificados
AVISOS_UNIFICADOS_SCHEMA: Dict[str, str] = {
    "surrogate_aviso_id": "VARCHAR",
    "id_origen": "VARCHAR",
    "fuente_origen": "VARCHAR",
    "id_inmobiliaria": "VARCHAR",
    "razon_social_inmobiliaria": "VARCHAR",
    "plan_inmobiliaria": "VARCHAR",
    "tipo_propiedad": "VARCHAR",
    "tipo_operacion": "VARCHAR",
    "precio_usd_normalizado": "DOUBLE",
    "superficie_total_m2": "DOUBLE",
    "superficie_cubierta_m2": "DOUBLE",
    "ambientes": "BIGINT",
    "dormitorios": "BIGINT",
    "latitud": "DOUBLE",
    "longitud": "DOUBLE",
    "provincia_norm": "VARCHAR",
    "localidad_norm": "VARCHAR",
    "barrio_norm": "VARCHAR",
    "direccion_limpia": "VARCHAR",
    "titulo_limpio": "VARCHAR",
    "descripcion_limpia": "VARCHAR",
    "fecha_alta": "DATE",
    "fecha_baja": "DATE",
    "es_activo": "BOOLEAN",
    "id_bloque_espacial": "VARCHAR",
    "id_grupo_propiedad": "VARCHAR",
    "propiedad_canonica_flag": "BOOLEAN",
    "zona_decision": "VARCHAR",
}

# 2. Esquema: pares_candidatos
PARES_CANDIDATOS_SCHEMA: Dict[str, str] = {
    "id_par": "VARCHAR",
    "surrogate_aviso_a": "VARCHAR",
    "surrogate_aviso_b": "VARCHAR",
    "fuente_a": "VARCHAR",
    "fuente_b": "VARCHAR",
    "es_cruce_interfuente": "BOOLEAN",
    "misma_inmobiliaria_flag": "BOOLEAN",
    "distancia_metros": "DOUBLE",
    "ratio_dif_precio": "DOUBLE",
    "ratio_dif_superficie": "DOUBLE",
    "dif_ambientes": "BIGINT",
    "similitud_titulo_jaccard": "DOUBLE",
    "score_similitud_global": "DOUBLE",
    "mismo_edificio_distinto_depto": "BOOLEAN",
    "es_terreno_lote_flag": "BOOLEAN",
    "zona_decision": "VARCHAR",
}

# 3. Esquema: eventos_republicacion
EVENTOS_REPUBLICACION_SCHEMA: Dict[str, str] = {
    "id_republicacion": "VARCHAR",
    "id_inmobiliaria": "VARCHAR",
    "nombre_inmobiliaria": "VARCHAR",
    "surrogate_aviso_anterior": "VARCHAR",
    "surrogate_aviso_nuevo": "VARCHAR",
    "id_aviso_anterior_origen": "VARCHAR",
    "id_aviso_nuevo_origen": "VARCHAR",
    "fecha_baja_anterior": "DATE",
    "fecha_alta_nuevo": "DATE",
    "dias_transcurridos": "BIGINT",
    "precio_anterior_usd": "DOUBLE",
    "precio_nuevo_usd": "DOUBLE",
    "diferencia_precio_usd": "DOUBLE",
    "pct_variacion_precio": "DOUBLE",
    "motivo_baja_declarado": "VARCHAR",
    "republicacion_sospechosa_flag": "BOOLEAN",
    "motivo_legitimo_flag": "BOOLEAN",
    "evidencia_auditable": "VARCHAR",
}

# 4. Esquema: flags_contradiccion
FLAGS_CONTRADICCION_SCHEMA: Dict[str, str] = {
    "id_contradiccion": "VARCHAR",
    "surrogate_aviso_id": "VARCHAR",
    "id_origen": "VARCHAR",
    "fuente_origen": "VARCHAR",
    "id_inmobiliaria": "VARCHAR",
    "tipo_contradiccion": "VARCHAR",
    "campo_estructurado": "VARCHAR",
    "valor_estructurado": "VARCHAR",
    "valor_detectado_texto": "VARCHAR",
    "fragmento_evidencia": "VARCHAR",
    "nivel_severidad": "VARCHAR",
    "requiere_revision_humana": "BOOLEAN",
}

# 5. Esquema: resumen_inmobiliaria_mes
RESUMEN_INMOBILIARIA_MES_SCHEMA: Dict[str, str] = {
    "id_inmobiliaria": "VARCHAR",
    "anio_mes": "VARCHAR",
    "razon_social": "VARCHAR",
    "provincia": "VARCHAR",
    "plan": "VARCHAR",
    "total_avisos_activos": "BIGINT",
    "total_altas_mes": "BIGINT",
    "total_bajas_mes": "BIGINT",
    "republicaciones_sospechosas": "BIGINT",
    "republicaciones_legitimas": "BIGINT",
    "republico_mas_de_5_flag": "BOOLEAN",
    "total_alertas_contradiccion": "BIGINT",
    "indice_calidad_catalogo": "DOUBLE",
    "nivel_riesgo_sancion": "VARCHAR",
}

# Dominios Controlados
ZONAS_DECISION = {"unificacion_automatica", "revision_humana", "descarte", "no_unificar"}
NIVELES_SEVERIDAD = {"ALTA", "MEDIA", "BAJA"}
TIPOS_CONTRADICCION = {
    "CONTRADICCION_AMBIENTES",
    "CONTRADICCION_DORMITORIOS",
    "CONTRADICCION_SUPERFICIE",
    "SUPERFICIE_INCONSISTENTE",
    "PRECIO_TEXTUAL_FALTANTE",
    "CONTRADICCION_OPERACION",
}

