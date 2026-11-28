"""Cliente LLM de la E4 con respaldo automático.

Orden por defecto: Gemini (Google AI Studio, plan gratis) y, si no responde, un proveedor
compatible con la API de OpenAI: Groq (gratis) o xAI/Grok (pago), según `LLM_RESPALDO` en `.env`.

- Errores pasajeros (servicio saturado, límite por minuto): se reintenta el mismo proveedor
  esperando lo que indique el servicio; si sigue fallando, ese pedido pasa al siguiente.
- Errores permanentes (falta la clave, cupo diario agotado): el proveedor se descarta para
  el resto de la sesión.

Las respuestas se guardan en `artifacts/e4_cache/llm_cache.json`: repetir la misma
pregunta no gasta cupo.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Protocol

from src.utils.paths import get_project_root

# Códigos HTTP que indican "probá con otro proveedor": cupo agotado o servicio caído.
CODIGOS_RESPALDO = {429, 500, 502, 503, 504}

# Proveedores con API compatible con OpenAI: (URL base, variable de la clave, variable del modelo, modelo por defecto).
# Los nombres de modelo cambian seguido: si uno deja de existir, cambiarlo en `.env`.
PRESETS_COMPATIBLES: Dict[str, tuple] = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY", "XAI_MODEL", "grok-3-mini"),
}


class ProveedorNoDisponible(Exception):
    """El proveedor no puede responder ahora.

    - `permanente=True`: no tiene sentido reintentar en esta sesión (falta la clave o se agotó el cupo diario).
    - `permanente=False`: es pasajero (servicio saturado o límite por minuto); `espera` sugiere cuántos segundos aguardar.
    """

    def __init__(self, mensaje: str, permanente: bool = False, espera: Optional[float] = None):
        super().__init__(mensaje)
        self.permanente = permanente
        self.espera = espera


def _espera_sugerida(texto: str) -> Optional[float]:
    """Lee 'try again in 1.98s', 'retry in 20s' o 'retryDelay': '20s' del mensaje de error."""
    m = re.search(r"(?:try again|retry) in ([\d.]+)\s*(ms|s)\b|retryDelay['\"]?:\s*['\"]([\d.]+)s", texto, re.IGNORECASE)
    if not m:
        return None
    if m.group(3):
        return float(m.group(3))
    valor = float(m.group(1))
    return valor / 1000 if m.group(2) == "ms" else valor


def _es_cupo_diario(texto: str) -> bool:
    return bool(re.search(r"per ?day|PerDay|\(TPD\)|\(RPD\)", texto, re.IGNORECASE))


@dataclass
class Respuesta:
    texto: str
    proveedor: str
    modelo: str
    desde_cache: bool = False


class Proveedor(Protocol):
    nombre: str
    modelo: str

    def generar(self, sistema: str, mensaje: str) -> str: ...


def cargar_env(ruta: Optional[Path] = None) -> None:
    """Carga `CLAVE=valor` de `.env` sin pisar variables ya definidas en el sistema."""
    ruta = Path(ruta or get_project_root() / ".env")
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


class ProveedorGemini:
    """Gemini mediante la librería oficial `google-genai`."""

    nombre = "gemini"

    def __init__(self, modelo: Optional[str] = None, api_key: Optional[str] = None, timeout: int = 90):
        self.modelo = modelo or os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash"
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.timeout = timeout
        self._cliente = None

    def generar(self, sistema: str, mensaje: str) -> str:
        if not self.api_key:
            raise ProveedorNoDisponible("falta GEMINI_API_KEY en .env", permanente=True)
        from google import genai
        from google.genai import errors, types

        if self._cliente is None:
            # Sin tiempo límite, una llamada que el servidor no contesta queda esperando para siempre.
            self._cliente = genai.Client(api_key=self.api_key,
                                         http_options=types.HttpOptions(timeout=self.timeout * 1000))
        try:
            r = self._cliente.models.generate_content(
                model=self.modelo,
                contents=mensaje,
                config=types.GenerateContentConfig(system_instruction=sistema, temperature=0),
            )
        except errors.APIError as e:
            if e.code in CODIGOS_RESPALDO:
                texto = str(e)
                diario = e.code == 429 and _es_cupo_diario(texto)
                motivo = "cupo diario agotado" if diario else ("límite por minuto" if e.code == 429 else "servicio saturado")
                raise ProveedorNoDisponible(f"Gemini respondió {e.code} ({motivo})", permanente=diario,
                                            espera=_espera_sugerida(texto)) from e
            raise
        except Exception as e:
            if isinstance(e, TimeoutError) or "timeout" in type(e).__name__.lower():
                raise ProveedorNoDisponible(f"Gemini no respondió en {self.timeout} s") from e
            raise
        return r.text or ""


class ProveedorCompatibleOpenAI:
    """Groq, xAI u otro servicio con el endpoint `/chat/completions` de OpenAI (sin librerías extra)."""

    def __init__(self, nombre: str = "groq", modelo: Optional[str] = None, api_key: Optional[str] = None,
                 base_url: Optional[str] = None, timeout: int = 60):
        if nombre not in PRESETS_COMPATIBLES and not base_url:
            raise ValueError(f"Proveedor desconocido '{nombre}'. Opciones: {sorted(PRESETS_COMPATIBLES)}")
        base, var_clave, var_modelo, modelo_def = PRESETS_COMPATIBLES.get(nombre, (base_url, "", "", modelo))
        self.nombre = nombre
        self.base_url = (base_url or base).rstrip("/")
        self.api_key = api_key or os.environ.get(var_clave)
        # `or`: una línea vacía en .env (GROQ_MODEL=) también usa el modelo por defecto.
        self.modelo = modelo or os.environ.get(var_modelo) or modelo_def
        self.var_clave = var_clave
        self.timeout = timeout

    def generar(self, sistema: str, mensaje: str) -> str:
        if not self.api_key:
            raise ProveedorNoDisponible(f"falta {self.var_clave} en .env", permanente=True)
        cuerpo = json.dumps({
            "model": self.modelo,
            "temperature": 0,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": mensaje}],
        }).encode("utf-8")
        pedido = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=cuerpo,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "tpi-text-to-sql/0.1",
            },
        )
        try:
            with urllib.request.urlopen(pedido, timeout=self.timeout) as r:
                datos = json.load(r)
        except urllib.error.HTTPError as e:
            detalle = e.read().decode("utf-8", errors="replace")[:300]
            if e.code in CODIGOS_RESPALDO:
                diario = e.code == 429 and _es_cupo_diario(detalle)
                raise ProveedorNoDisponible(f"{self.nombre} respondió {e.code}: {detalle[:160]}", permanente=diario,
                                            espera=_espera_sugerida(detalle)) from e
            raise RuntimeError(f"{self.nombre} respondió {e.code}: {detalle}") from e
        except urllib.error.URLError as e:
            raise ProveedorNoDisponible(f"{self.nombre} no responde: {e.reason}") from e
        return datos["choices"][0]["message"]["content"] or ""


def proveedores_por_defecto() -> List[Proveedor]:
    """Gemini primero y después el respaldo elegido en `LLM_RESPALDO` (groq por defecto)."""
    cargar_env()
    respaldo = os.environ.get("LLM_RESPALDO", "groq").strip().lower()
    return [ProveedorGemini(), ProveedorCompatibleOpenAI(respaldo)]


class ClienteLLM:
    """Prueba los proveedores en orden y guarda las respuestas en caché."""

    def __init__(self, proveedores: Optional[Iterable[Proveedor]] = None,
                 ruta_cache: Optional[Path] = None, usar_cache: bool = True, avisar: bool = True,
                 reintentos: int = 3, espera_maxima: float = 60.0, dormir=time.sleep):
        self.proveedores = list(proveedores) if proveedores is not None else proveedores_por_defecto()
        self.reintentos = reintentos          # reintentos por proveedor ante errores pasajeros
        self.espera_maxima = espera_maxima    # tope de segundos de espera entre reintentos
        self._dormir = dormir
        self.ruta_cache = Path(ruta_cache or get_project_root() / "artifacts" / "e4_cache" / "llm_cache.json")
        self.usar_cache = usar_cache
        self.avisar = avisar
        self.no_disponibles: Dict[str, str] = {}  # solo fallas permanentes: no se reintenta en esta sesión
        self._cache = self._leer_cache() if usar_cache else {}

    def _leer_cache(self) -> Dict[str, dict]:
        try:
            return json.loads(self.ruta_cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _guardar_cache(self) -> None:
        self.ruta_cache.parent.mkdir(parents=True, exist_ok=True)
        self.ruta_cache.write_text(json.dumps(self._cache, ensure_ascii=False, indent=1), encoding="utf-8")

    def _clave(self, sistema: str, mensaje: str) -> str:
        # La cadena de modelos forma parte de la clave: cambiar de modelo no reutiliza respuestas viejas.
        cadena = "|".join(f"{p.nombre}:{p.modelo}" for p in self.proveedores)
        return hashlib.sha256(f"{cadena}\n{sistema}\n---\n{mensaje}".encode("utf-8")).hexdigest()

    def generar(self, sistema: str, mensaje: str) -> Respuesta:
        clave = self._clave(sistema, mensaje)
        if self.usar_cache and clave in self._cache:
            c = self._cache[clave]
            return Respuesta(c["texto"], c["proveedor"], c["modelo"], desde_cache=True)

        fallas: Dict[str, str] = {}
        for p in self.proveedores:
            if p.nombre in self.no_disponibles:
                fallas[p.nombre] = self.no_disponibles[p.nombre]
                continue
            for intento in range(self.reintentos + 1):
                try:
                    texto = p.generar(sistema, mensaje)
                except ProveedorNoDisponible as e:
                    fallas[p.nombre] = str(e)
                    if e.permanente:
                        # Sin clave o sin cupo diario: no se vuelve a probar en esta sesión.
                        self.no_disponibles[p.nombre] = str(e)
                        self._avisar(f"{p.nombre} no disponible en esta sesión ({e}).")
                        break
                    if intento == self.reintentos:
                        self._avisar(f"{p.nombre} sigue sin responder ({e}); se usa el siguiente proveedor para este pedido.")
                        break
                    espera = min(e.espera if e.espera is not None else 2.0 * 2 ** intento, self.espera_maxima) + 0.5
                    self._avisar(f"{p.nombre}: {e}. Reintento en {espera:.0f} s.")
                    self._dormir(espera)
                    continue
                respuesta = Respuesta(texto, p.nombre, p.modelo)
                if self.usar_cache:
                    self._cache[clave] = {"texto": texto, "proveedor": p.nombre, "modelo": p.modelo}
                    self._guardar_cache()
                return respuesta

        motivos = "; ".join(f"{n}: {m}" for n, m in fallas.items())
        raise ProveedorNoDisponible(f"Ningún proveedor disponible ({motivos})")

    def _avisar(self, texto: str) -> None:
        if self.avisar:
            print(f"[LLM] {texto}")
