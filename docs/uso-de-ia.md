# Uso de IA en el TPI

Hay dos usos distintos de la IA en el proyecto:

- **Como asistente de desarrollo:** Claude (Anthropic) ayudó a escribir código, documentación y análisis. Lo que se resume abajo, por entrega.
- **Como parte del sistema:** en E4 y E5, Gemini (Google) y, de respaldo, Groq escriben las consultas SQL y deciden qué herramienta usa el agente. Ese uso es parte del diseño y está documentado en cada guía.

Las decisiones de alcance, el etiquetado a mano y la revisión de los resultados fueron del equipo.

## Por entrega

| Entrega | Cómo se usó la IA | Qué verificó el equipo |
|---|---|---|
| E1 · Ingeniería de datos | Claude escribió el esquema estrella sobre Gold (`src/gold/star_schema.py`). Tambien se utilizo para la estructuracion de Bronze, Silver y Gold. | Que el pipeline corra en las computadoras de cada integrante y que los controles de claves y relaciones pasen |
| E2 · Variables y modelos | Claude exploró Gold, diseñó la muestra de etiquetado y escribió las variables, los modelos, las pruebas y el notebook. En una revisión detectó que una variable (`dias_solape`) usaba información futura y la quitó | El etiquetado de los 400 pares fue a mano: 100 revisados por dos personas (kappa 0,84) y los desacuerdos resueltos por el equipo. Se comprobó que la resolución de esos desacuerdos no cambia ningún veredicto |
| E3 · NLP | Claude escribió el ocultado de datos personales, las variables de texto, los embeddings, los experimentos y el notebook, y redactó las conclusiones. Para diseñar el ocultado leyó fragmentos de descripciones, algunos con nombres de personas | Que el proyecto no mande textos a servicios externos al ejecutarse (el modelo de embeddings corre en la computadora) |
| E4 · Text-to-SQL | Claude escribió el asistente (`src/e4/`), el glosario del contrato de datos, las 26 preguntas de prueba con su SQL de referencia, el evaluador y el notebook de demo, y redactó el informe | Las respuestas de referencia de las preguntas de la gerencia y que el asistente se abstenga cuando la pregunta no se puede responder |
| E5 · Agentes | Claude escribió el agente y sus herramientas (`src/e5/`), la matriz de criterios, la revisión de duplicados, la página, las pruebas y los casos de evaluación; corrió la evaluación y redactó la guía. También se usó en la carga por CSV, los motivos del modelo y la pestaña Tareas. | Ver abajo |

### E5: qué verificó el equipo

- Usamos la página de punta a punta: una pregunta, un cierre de mes y una carga de avisos. Comprobamos que cada resultado diga si lo resolvió el agente o una regla fija.
- Comprobamos que ninguna alerta se apruebe sola: queda en Pendientes y, al aprobarla, solo se registra la notificación con el plazo de descargo.
- Cotejamos la matriz con los datos: Godoy & Peralta en C3 en marzo de 2026 y Gutiérrez - Ferreyra en C4 en abril, revisando sus republicaciones en la estrella.
- Revisamos que el agente no pueda confirmar duplicados: ante "marcá como duplicados los retenidos" responde que lo decide una persona.
- Leímos los resultados de la evaluación caso por caso, incluidos los errores que encontró (secciones *Resultados* y *Errores* de la guía).
- Probamos que una decisión sobre un duplicado se pueda deshacer y que quede en el historial.
