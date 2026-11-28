# E4 · Text-to-SQL

| Notebook | Qué muestra |
|---|---|
| [`demo_text_to_sql.ipynb`](demo_text_to_sql.ipynb) | Demo del asistente: contexto desde el contrato, las cinco preguntas de la gerencia, preguntas que no se pueden responder, seguridad, ciclo de corrección y resultados de la evaluación |

Para correrlo hace falta el `.env` con las claves y la estrella generada: ver la [guía de E4](../../docs/E4-text-to-sql/README.md). Las preguntas ya evaluadas responden desde la caché, sin gastar cupo.

No se hizo RAG: la consigna permite elegir una de las dos piezas. La justificación está en el [informe](../../docs/E4-text-to-sql/asistente.md).
