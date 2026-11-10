"""Contratos de datos y definiciones de esquemas para la capa Silver."""

from typing import Dict, List

# Esquema formal para silver_avisos
SILVER_AVISOS_SCHEMA: Dict[str, str] = {
    # Identificadores y procedencia
    "surrogate_aviso_id": "VARCHAR",
    "id_origen": "VARCHAR",
    "fuente_origen": "VARCHAR",
    "id_inmobiliaria": "VARCHAR",
    "nombre_inmobiliaria": "VARCHAR",
    
    # Tipología y operación
    "tipo_propiedad": "VARCHAR",
    "tipo_operacion": "VARCHAR",
    
    # Aspectos económicos
    "precio": "DOUBLE",
    "moneda": "VARCHAR",
    "precio_usd_normalizado": "DOUBLE",
    
    # Métricas físicas
    "superficie_total_m2": "DOUBLE",
    "superficie_cubierta_m2": "DOUBLE",
    "ambientes": "INTEGER",
    "dormitorios": "INTEGER",
    "banios": "INTEGER",
    
    # Georreferenciación
    "latitud": "DOUBLE",
    "longitud": "DOUBLE",
    "pais": "VARCHAR",
    "provincia_norm": "VARCHAR",
    "localidad_norm": "VARCHAR",
    "barrio_norm": "VARCHAR",
    "direccion_limpia": "VARCHAR",
    
    # Contenido textual
    "titulo_original": "VARCHAR",
    "titulo_limpio": "VARCHAR",
    "descripcion_original": "VARCHAR",
    "descripcion_limpia": "VARCHAR",
    
    # Fechas y estado
    "fecha_alta": "DATE",
    "fecha_baja": "DATE",
    "es_activo": "BOOLEAN",
    
    # Enriquecimiento CRM / Feed
    "cantidad_fotos": "INTEGER",
    "apto_credito": "BOOLEAN",
    
    # Flags de calidad y anomalías (insumos directos para Gold)
    "coordenadas_invalidas_flag": "BOOLEAN",
    "superficie_inconsistente_flag": "BOOLEAN",
    "outlier_superficie_flag": "BOOLEAN",
    "outlier_ambientes_flag": "BOOLEAN",
    "precio_faltante_flag": "BOOLEAN",
    "fecha_dudosa_flag": "BOOLEAN"
}

# Esquema formal para silver_inmobiliarias
SILVER_INMOBILIARIAS_SCHEMA: Dict[str, str] = {
    "id_inmobiliaria": "VARCHAR",
    "razon_social": "VARCHAR",
    "cuit": "VARCHAR",
    "provincia": "VARCHAR",
    "zona": "VARCHAR",
    "plan": "VARCHAR",
    "tarifa_mensual_ars": "DOUBLE",
    "fecha_alta": "DATE",
    "fecha_baja": "DATE",
    "origen_sistema": "VARCHAR"
}

# Esquema formal para silver_historial_eventos
SILVER_HISTORIAL_EVENTOS_SCHEMA: Dict[str, str] = {
    "id_evento": "VARCHAR",
    "surrogate_aviso_id": "VARCHAR",
    "id_aviso_origen": "VARCHAR",
    "fecha_evento": "DATE",
    "tipo_evento": "VARCHAR",
    "precio_anterior": "DOUBLE",
    "precio_nuevo": "DOUBLE",
    "moneda": "VARCHAR",
    "motivo_baja": "VARCHAR",
    "precio_conflicto_flag": "BOOLEAN"
}

# Esquema formal para silver_captaciones
SILVER_CAPTACIONES_SCHEMA: Dict[str, str] = {
    "id_captacion": "VARCHAR",
    "surrogate_aviso_id": "VARCHAR",
    "id_inmobiliaria": "VARCHAR",
    "fecha_captacion": "DATE",
    "precio_pedido_dueno": "DOUBLE",
    "tasacion": "DOUBLE",
    "moneda": "VARCHAR",
    "tipo_contrato": "VARCHAR"
}

# Esquema formal para silver_avisos_quarantine
SILVER_AVISOS_QUARANTINE_SCHEMA: Dict[str, str] = {
    "surrogate_aviso_id": "VARCHAR",
    "fuente_origen": "VARCHAR",
    "id_origen": "VARCHAR",
    "raw_record_json": "VARCHAR",
    "quarantine_reason": "VARCHAR",
    "quarantine_timestamp": "TIMESTAMP"
}

# Vocabularios controlados
TIPOS_PROPIEDAD_VALIDOS: List[str] = [
    "departamento",
    "casa",
    "ph",
    "terreno_lote",
    "cochera",
    "local_comercial",
    "oficina",
    "otro"
]

TIPOS_OPERACION_VALIDOS: List[str] = [
    "venta",
    "alquiler",
    "alquiler_temporal"
]

MONEDAS_VALIDAS: List[str] = [
    "USD",
    "ARS"
]

# Límites geográficos de Argentina (Bounding Box)
LATITUD_MIN_ARG = -55.0
LATITUD_MAX_ARG = -21.0
LONGITUD_MIN_ARG = -73.0
LONGITUD_MAX_ARG = -53.0

