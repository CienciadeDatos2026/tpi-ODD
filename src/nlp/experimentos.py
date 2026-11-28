"""Experimentos de la entrega 3: cuánto aporta el texto.

Las hipótesis de T00 a T07 se escribieron antes de correrlos; T08 a T11 se agregaron después (ver sus
comentarios). Mismos pares, mismas particiones y misma validación que en E2. `T00` es el modelo sin nada de
texto y `T01` es el modelo final de E2 (E11), que ya compara las letras de los títulos.
"""
from src.ml.experimentos import TODOS
from src.ml.modelado import Experimento

SIN_TITULO = ("similitud_titulo_jaccard",)  # la única variable de texto de E2
TEXTO = ["texto_basico", "texto_tfidf", "texto_pistas"]

EXPERIMENTOS_TEXTO = [
    Experimento("T00", "Sin nada de texto el modelo rinde parecido: los números alcanzan.",
                "boosting", TODOS, cambio="Modelo de E2 sin la similitud de títulos", referencia="E00",
                imputar=False, excluir=SIN_TITULO),
    Experimento("T01", "La similitud de títulos de E2 ya aporta algo frente a no usar texto.",
                "boosting", TODOS, cambio="Modelo final de E2 (E11)", referencia="T00", imputar=False),
    Experimento("T02", "Saber si la descripción es idéntica y cuánto difiere en largo ayuda.",
                "boosting", TODOS + ["texto_basico"], cambio="Sumar descripción idéntica y diferencia de largo",
                referencia="T01", imputar=False),
    Experimento("T03", "Comparar palabras con TF-IDF recupera duplicados con la descripción apenas cambiada.",
                "boosting", TODOS + ["texto_tfidf"], cambio="Sumar similitud TF-IDF de descripción y título",
                referencia="T01", imputar=False),
    Experimento("T04", "Piso, lote, unidad y códigos distintos separan unidades de un mismo edificio o loteo.",
                "boosting", TODOS + ["texto_pistas"], cambio="Sumar pistas extraídas con reglas",
                referencia="T01", imputar=False),
    Experimento("T05", "Las tres representaciones juntas superan al modelo de E2.",
                "boosting", TODOS + TEXTO, cambio="Sumar todo el texto", referencia="T01", imputar=False),
    Experimento("T06", "El texto solo, sin precio ni distancia, no alcanza para igualar al modelo sin texto.",
                "boosting", TEXTO, cambio="Solo variables de texto", referencia="T00", imputar=False),
    Experimento("T07", "Con todo el texto, la regresión logística queda cerca del boosting.",
                "logistica", TODOS + TEXTO, cambio="Misma información que T05 con la otra familia",
                referencia="T05", indicadores_faltantes=True, log=True),
    # T08 se planteó DESPUÉS de mirar los errores de T07 (pares distintos con una descripción genérica igual):
    # medido sobre los mismos datos, su resultado es optimista.
    Experimento("T08", "Una descripción igual solo es evidencia si es poco común: saber cuánto se repite evita "
                       "falsos positivos.",
                "logistica", TODOS + TEXTO + ["texto_generica"], cambio="Sumar repeticiones y largo de la descripción",
                referencia="T07", indicadores_faltantes=True, log=True),
    # T09 se agregó en la revisión, DESPUÉS de ver los resultados. Es el control para comparar con y sin texto
    # dentro de la misma familia: T00 es boosting y T07 y T08 son regresión logística.
    Experimento("T09", "Con la misma familia, sin nada de texto la regresión logística rinde parecido que con él.",
                "logistica", TODOS, cambio="T07 sin ninguna variable de texto", referencia="T07",
                excluir=SIN_TITULO, indicadores_faltantes=True, log=True),
    # T10 y T11: hipótesis escritas antes de correrlos, ya conocidos los resultados de T00 a T09.
    Experimento("T10", "Comparar significados con embeddings reconoce descripciones reescritas y mejora al modelo "
                       "de E2.",
                "boosting", TODOS + ["texto_embeddings"], cambio="Sumar parecido por embeddings", referencia="T01",
                imputar=False),
    Experimento("T11", "Con TF-IDF y pistas ya en el modelo, los embeddings todavía aportan señal nueva.",
                "logistica", TODOS + TEXTO + ["texto_generica", "texto_embeddings"],
                cambio="Sumar embeddings al modelo propuesto", referencia="T08", indicadores_faltantes=True,
                log=True),
]
