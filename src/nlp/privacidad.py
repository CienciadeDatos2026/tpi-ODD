"""Limpieza del texto y enmascarado de datos personales.

Se aplica ANTES de cualquier otro uso del texto. Reemplaza mails, enlaces, documentos, matrículas,
teléfonos y nombres por marcas como `[telefono]`.

Son reglas: no garantizan encontrar todo. Los nombres solo se detectan cuando los anuncia una palabra
("corredor responsable", "contacto:", "sr.") o van pegados a una matrícula; un nombre suelto se escapa.
Se eligió así para no borrar calles y barrios con nombre de persona, que sirven para comparar avisos.
Los precios, superficies, números de lote y códigos de aviso se conservan.
"""
from __future__ import annotations

import re
import unicodedata

MARCAS = ("email", "url", "documento", "matricula", "telefono", "nombre")


def limpiar(texto: str | None) -> str:
    """Minúsculas, sin tildes (ñ pasa a n, m² a m2) y sin espacios repetidos."""
    if not isinstance(texto, str):
        return ""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_tildes.lower()).strip()


# ------------------------------------------------------------------ mails, enlaces, documentos, matrículas
_EMAIL = re.compile(r"[\w.+-]*\w\s?@\s?\w[\w-]*(?:(?:\.|,|\. )(?:com|ar|net|org|info|edu|gob|biz|es)\b|\.[\w-]+)*")
_EMAIL_SIN_ARROBA = re.compile(r"\b[\w.]+(?:hotmail|gmail|yahoo|outlook)\s?\.\s?com(?:\.ar)?")
_URL = re.compile(r"(?:https?://|www\.)\S+|\bwa\.me/\S+|\b[\w-]+(?:\.[\w-]+)*\.com(?:\.ar)?(?:/\S*)?|(?<!\S)@\w{3,}")
_RESTO_CON_ARROBA = re.compile(r"\S*\w\S*@\S+|\S+@\S*\w\S*")      # cualquier arroba pegada a texto que quede
_DOCUMENTO = re.compile(r"\b(cuit|cuil|dni)\b[\s.:°ºnro#]{0,6}\d{1,2}[-. ]?\d{3}[-. ]?\d{3}(?:[-. ]?\d)?")
_CUIT_SUELTO = re.compile(r"(?<!\d)(?:20|23|24|27|30|33|34)-\d{8}-\d(?!\d)")
_COLEGIOS = (r"c\.?u\.?c\.?i\.?c\.?b\.?a\.?|c\.?m\.?c\.?p\.?s?\.?[imz]?\.?|c\.?c\.?p\.?i\.?m\.?|"
             r"c\.?p\.?m\.?c\.?a\.?l\.?|cmclz|cmzc|cdcpdjlp|cpi|csi|matricula|mat|reg(?:istro)?")
_MATRICULA = re.compile(rf"(?<![a-z])({_COLEGIOS})(?![a-z])((?:[\s.:°#\-]|n[ro°o]{{0,2}}(?![a-z])){{0,8}})\d{{2,6}}\b")

# ------------------------------------------------------------------ teléfonos
# El texto viene muchas veces pegado ("agente999-999999999"), por eso no se exige separación con letras.
_DINERO_ANTES = re.compile(r"(?:\$|u\$s|u\$d|usd|us\$|pesos|dolares)\s*$")
_CODIGO_ANTES = re.compile(r"(?:\bid|#|\bcod(?:igo)?|\bref(?:erencia)?|\bpartida|\bnomenclatura|\baviso)[\s.:#°]*$")
_TEL_ANUNCIADO = re.compile(
    r"((?<![a-z])(?:tel(?:efono)?s?|t\.e\.|cel(?:ular)?|whats ?app|wsp|wpp?|movil|llama(?:r|nos)? al)(?![a-z])"
    r"(?:(?: de contacto| fijo| al| nro\.?| n°)(?![a-z]))?[\s.:°/\-]{0,5})(\+?\(?\d(?:[\d\s().\-/]{2,30}\d))")
_TEL_INTERNACIONAL = re.compile(r"\+\s?\d[\d ()\-]{7,20}\d")
_TEL_FORMA = re.compile(
    r"(?<![\d$.,/\-])(?:\(\d{2,5}\)[ \-]{0,3}\d[\d \-]{4,11}\d"
    r"|(?:\d{1,4}[ \-]){2,3}\d{4}"
    r"|\d{2,5}(?:[ \-]{1,3}\d{1,4}){0,2}[ \-]{1,3}\d{6,10}"
    r"|\d{3,5}(?:[ \-]{1,3}\d{2,4}){2,4}"
    r"|\d{3}-\d{3}-\d{2}-\d{2}"
    r"|\d{4,6}-\d{6,8}"
    r"|\d{5,6}-\d{4}"
    r"|\d{4}-\d{4})(?!\d|-\d)")
_TEL_ENCADENADO = re.compile(r"(\[telefono\]\s?/{1,2}\s?)\d(?:[\d \-]{4,12})\d")
_TEL_PEGADO = re.compile(r"(?<![\d$.,])(?<!\d-)\d{8,15}(?!\d|-\d)")
_ANIOS = re.compile(r"(?:19|20)\d\d-(?:19|20)\d\d")
_FECHA = re.compile(r"\d{1,2}[ \-]\d{1,2}[ \-]\d{4}")


def _reemplazar_telefono(m: re.Match) -> str:
    numero = m.group(0)
    antes = m.string[max(0, m.start() - 16):m.start()]
    if (_DINERO_ANTES.search(antes) or _CODIGO_ANTES.search(antes) or _ANIOS.fullmatch(numero)
            or _FECHA.fullmatch(numero) or sum(c.isdigit() for c in numero) < 8):
        return numero
    return "[telefono]"


def _reemplazar_telefono_anunciado(m: re.Match) -> str:
    return m.group(1) + "[telefono]" if sum(c.isdigit() for c in m.group(2)) >= 4 else m.group(0)


# ------------------------------------------------------------------ nombres
_NO_SON_NOMBRE = set("""
a al ante asesor asesora atencion aviso cel celular cliente clientes col colegiado comercial con consulta consultas
contacto cmcp cmcpci cmcpm cmcpsi cmcpsm corredor corredora cpi csi cualquier cucicba de del directo e el email en es
esta este horario id informacion inmobiliaria inmobiliario interesado la las los lunes mail martillero martillera mas
mat matricula mls n negocios no nro nuestra nuestro o oficina operaciones para por propiedad propiedades publica publico
que ref reg responsable sabados se si su sucursal tasador tel telefono todas todos un una venta ventas alquiler visita
coordinar web whatsapp wsp y zona como interviene intervienen profesional
""".split())
_PARTICULAS = {"de", "del", "di", "da", "la", "los", "van"}
_PALABRA = re.compile(r"[ \t]*([a-z]+(?:'[a-z]+)?\.?)")
_ANUNCIOS = [re.compile(p) for p in (
    r"(?:corredor|corredora|martillero|martillera)(?: (?:publico|inmobiliario|y corredor)){0,3} responsable[\s:.,\-–]*",
    r"(?:corredor|corredora|martillero|martillera)(?: (?:publico|inmobiliario|y corredor)){0,3}(?![a-z])[\s:\-–]*",
    r"(?<!sucursal )(?<![a-z])responsable\s*[:.]\s*",
    r"(?<![a-z])matriculad[oa](?![a-z])\s*:?\s*",
    r"(?<![a-z])(?:contacto|contactos|asesor|asesora|agente|info|consultas?|consultar a)\s*:[\s,]*",
    r"(?<![a-z])contacto\.(?=[a-z]+ [a-z]+ ?\d)",
    r"(?<![a-z])(?:sr|sra|srta)\.?[ ]+",
    r"(?<![a-z])(?:comunicarse con|contactarse con|contactar a|llamar a) +",
)]
_TITULO = re.compile(r"(?:dr|dra|sr|sra|lic|arq|ing|mart|cpn|cp)\.?[ ]+")
_ANTES_DE_MATRICULA = re.compile(
    r"(?<![a-z])([a-z]{3,})[ ]+([a-z]{3,})(?=[ \-–,]*(?:cpi|cucicba|c\.u\.c\.i\.c\.b\.a|cmcp[a-z]*|martiller[oa]|"
    r"corredora? (?:publico|inmobiliario|responsable))(?![a-z]))")


def _largo_del_nombre(texto: str, desde: int) -> int:
    """Posición donde termina el nombre que empieza en `desde` (o `desde` si no hay un nombre)."""
    titulo = _TITULO.match(texto, desde)
    pos = titulo.end() if titulo else desde
    fin, palabras = desde, 0
    while palabras < 4:
        m = _PALABRA.match(texto, pos)
        if not m:
            break
        palabra = m.group(1).rstrip(".")
        if palabra in _PARTICULAS and palabras:
            pos = m.end()          # "juan di prueba": la partícula solo cuenta si después sigue el apellido
            continue
        if palabra in _NO_SON_NOMBRE:
            break
        pos = fin = m.end()
        palabras += 1
        if m.group(1).endswith(".") and len(palabra) > 1:
            break                  # un punto después de una palabra larga cierra la oración
    return fin


def _enmascarar_nombres(texto: str) -> str:
    for anuncio in _ANUNCIOS:
        partes, copiado, buscar = [], 0, 0
        while (m := anuncio.search(texto, buscar)):
            fin = _largo_del_nombre(texto, m.end())
            if fin > m.end():
                partes += [texto[copiado:m.end()], "[nombre]"]
                copiado = buscar = fin
            else:
                buscar = m.end()
        texto = "".join(partes) + texto[copiado:]

    def antes_de_matricula(m: re.Match) -> str:
        if m.group(1) in _NO_SON_NOMBRE or m.group(2) in _NO_SON_NOMBRE:
            return m.group(0)
        return "[nombre]"

    return _ANTES_DE_MATRICULA.sub(antes_de_matricula, texto)


def enmascarar(texto: str | None) -> str:
    """Limpia el texto y reemplaza los datos personales detectados por marcas."""
    t = limpiar(texto)
    if not t:
        return ""
    t = _EMAIL.sub("[email]", t)
    t = _EMAIL_SIN_ARROBA.sub("[email]", t)
    t = _URL.sub("[url]", t)
    t = _RESTO_CON_ARROBA.sub("[email]", t)
    t = _DOCUMENTO.sub(r"\1 [documento]", t)
    t = _CUIT_SUELTO.sub("[documento]", t)
    t = _enmascarar_nombres(t)     # antes de las matrículas: el número ayuda a ubicar el nombre
    t = _MATRICULA.sub(r"\1\2[matricula]", t)
    t = _TEL_ANUNCIADO.sub(_reemplazar_telefono_anunciado, t)
    t = _TEL_INTERNACIONAL.sub(_reemplazar_telefono, t)
    t = _TEL_FORMA.sub(_reemplazar_telefono, t)
    t = _TEL_PEGADO.sub(_reemplazar_telefono, t)
    return _TEL_ENCADENADO.sub(r"\1[telefono]", t)
