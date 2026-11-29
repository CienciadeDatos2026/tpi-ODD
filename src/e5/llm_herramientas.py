"""Cliente de chat con herramientas (function calling) para el agente.

Gemini y Groq exponen el mismo formato de la API de OpenAI (`/chat/completions` con `tools`), así que un solo
cliente sirve para los dos. Igual que en E4:
- Gemini primero (`gemini-3.5-flash-lite`, el de más cupo gratis) y Groq de respaldo.
- Errores pasajeros (saturado, límite por minuto): se reintenta esperando lo que indica el servicio.
- Errores permanentes (falta la clave, cupo diario agotado): ese proveedor se descarta en la sesión.
- Caché en `artifacts/e5/llm_cache.json`: repetir el mismo caso no gasta cupo y la demo responde al instante.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from src.e4.llm import (CODIGOS_RESPALDO, ProveedorNoDisponible, _es_cupo_diario, _espera_sugerida,
                        cargar_env)
from src.utils.paths import get_project_root

PROVEEDORES = {
    # nombre: (URL base, variable de la clave, variable del modelo, modelo por defecto)
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", "E5_GEMINI_MODEL",
               "gemini-3.5-flash-lite"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
}


@dataclass
class RespuestaChat:
    mensaje: Dict[str, Any]          # {"role": "assistant", "content": ..., "tool_calls": [...]}
    proveedor: str
    modelo: str
    tokens: int = 0
    desde_cache: bool = False
    segundos: float = 0.0


@dataclass
class ProveedorChat:
    nombre: str
    modelo: str = ""
    api_key: Optional[str] = None
    base_url: str = ""
    timeout: int = 90

    def __post_init__(self):
        base, var_clave, var_modelo, modelo_def = PROVEEDORES[self.nombre]
        self.base_url = self.base_url or base
        self.var_clave = var_clave
        self.api_key = self.api_key or os.environ.get(var_clave)
        self.modelo = self.modelo or os.environ.get(var_modelo) or modelo_def

    def _mensajes(self, mensajes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Gemini devuelve una firma de razonamiento (`extra_content`) que hay que reenviarle tal cual;
        a otro proveedor esa marca le es ajena, así que se quita."""
        if self.nombre == "gemini":
            return mensajes
        limpios = copy.deepcopy(mensajes)
        for m in limpios:
            for llamada in m.get("tool_calls") or []:
                llamada.pop("extra_content", None)
        return limpios

    def chat(self, mensajes: List[Dict[str, Any]], herramientas: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not self.api_key:
            raise ProveedorNoDisponible(f"falta {self.var_clave} en .env", permanente=True)
        cuerpo = json.dumps({"model": self.modelo, "temperature": 0, "messages": self._mensajes(mensajes),
                             "tools": herramientas}).encode("utf-8")
        pedido = urllib.request.Request(f"{self.base_url}/chat/completions", data=cuerpo, headers={
            "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
            "User-Agent": "tpi-agente/0.1"})
        try:
            with urllib.request.urlopen(pedido, timeout=self.timeout) as r:
                datos = json.load(r)
        except urllib.error.HTTPError as e:
            detalle = e.read().decode("utf-8", errors="replace")[:400]
            if e.code in CODIGOS_RESPALDO:
                diario = e.code == 429 and _es_cupo_diario(detalle)
                raise ProveedorNoDisponible(f"{self.nombre} respondió {e.code}", permanente=diario,
                                            espera=_espera_sugerida(detalle)) from e
            raise RuntimeError(f"{self.nombre} respondió {e.code}: {detalle}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ProveedorNoDisponible(f"{self.nombre} no responde: {e}") from e
        return datos


def proveedores_por_defecto() -> List[ProveedorChat]:
    cargar_env()
    return [ProveedorChat("gemini"), ProveedorChat("groq")]


@dataclass
class ClienteHerramientas:
    proveedores: Optional[List[Any]] = None
    ruta_cache: Optional[Path] = None
    usar_cache: bool = True
    reintentos: int = 3
    espera_maxima: float = 60.0
    dormir: Callable[[float], None] = time.sleep
    avisar: Callable[[str], None] = print
    no_disponibles: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.proveedores is None:
            self.proveedores = proveedores_por_defecto()
        self.ruta_cache = Path(self.ruta_cache or get_project_root() / "artifacts" / "e5" / "llm_cache.json")
        self._cache = self._leer() if self.usar_cache else {}

    def _leer(self) -> Dict[str, Any]:
        try:
            return json.loads(self.ruta_cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _guardar(self) -> None:
        self.ruta_cache.parent.mkdir(parents=True, exist_ok=True)
        self.ruta_cache.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")

    def _clave(self, mensajes, herramientas) -> str:
        cadena = "|".join(f"{p.nombre}:{p.modelo}" for p in self.proveedores)
        texto = json.dumps({"c": cadena, "m": mensajes, "h": herramientas}, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()

    def chat(self, mensajes: List[Dict[str, Any]], herramientas: List[Dict[str, Any]]) -> RespuestaChat:
        clave = self._clave(mensajes, herramientas)
        if self.usar_cache and clave in self._cache:
            c = self._cache[clave]
            return RespuestaChat(c["mensaje"], c["proveedor"], c["modelo"], c.get("tokens", 0), desde_cache=True)

        fallas = {}
        for p in self.proveedores:
            if p.nombre in self.no_disponibles:
                fallas[p.nombre] = self.no_disponibles[p.nombre]
                continue
            for intento in range(self.reintentos + 1):
                inicio = time.time()
                try:
                    datos = p.chat(mensajes, herramientas)
                except ProveedorNoDisponible as e:
                    fallas[p.nombre] = str(e)
                    if e.permanente:
                        self.no_disponibles[p.nombre] = str(e)
                        self.avisar(f"{p.nombre} no disponible en esta sesión ({e}).")
                        break
                    if intento == self.reintentos:
                        self.avisar(f"{p.nombre} sigue sin responder ({e}); paso al siguiente.")
                        break
                    espera = min(e.espera if e.espera is not None else 2.0 * 2 ** intento, self.espera_maxima) + 0.5
                    self.avisar(f"{p.nombre}: {e}. Reintento en {espera:.0f} s.")
                    self.dormir(espera)
                    continue
                original = datos["choices"][0]["message"]
                mensaje = {"role": "assistant", "content": original.get("content") or ""}
                if original.get("tool_calls"):
                    mensaje["tool_calls"] = original["tool_calls"]
                tokens = int((datos.get("usage") or {}).get("total_tokens") or 0)
                if self.usar_cache:
                    self._cache[clave] = {"mensaje": mensaje, "proveedor": p.nombre, "modelo": p.modelo,
                                          "tokens": tokens}
                    self._guardar()
                return RespuestaChat(mensaje, p.nombre, p.modelo, tokens, segundos=round(time.time() - inicio, 1))
        raise ProveedorNoDisponible("Ningún proveedor disponible (" + "; ".join(f"{k}: {v}" for k, v in fallas.items()) + ")")
