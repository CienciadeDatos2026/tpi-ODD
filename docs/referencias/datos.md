# Datos · paquete de fuentes de Properati

Link de los datos en drive. todos tienen el mismo paquete. 

Este paquete reúne los datos de Properati que el equipo de datos recibe para empezar. Vienen de sistemas distintos que nunca se integraron, cada uno con su formato, sus nombres y sus problemas. Encontrarlos, entenderlos y resolverlos es parte del trabajo.

> El catálogo de avisos es el dataset público de Properati. Los sistemas internos, las personas, las inmobiliarias, las consultas y los reclamos son ficticios y fueron creados para este laboratorio.

## Qué hay en el paquete

| Archivo o carpeta | Qué es |
| --- | --- |
| `catalogo_avisos.csv` | El catálogo del portal: avisos de venta y alquiler de todo el país. Es el archivo más grande. |
| `feed_inmobiliarias/` | Los avisos que las inmobiliarias grandes cargan por integración automática, un archivo por mes. |
| `red_nea/` | Los avisos de una red de inmobiliarias de Resistencia y Corrientes que el portal acaba de sumar. |
| `historial_publicacion.csv` | Lo que le pasó a cada aviso: cuándo se publicó, cuándo cambió de precio y cuándo se dio de baja. |
| `crm_properati.sqlite` | La base del CRM que usan las inmobiliarias clientes: inmobiliarias, asesores, publicaciones, captaciones, visitas, reservas y operaciones. |
| `usuarios.csv` | Las personas registradas en el portal y cómo llegaron. |
| `navegacion/` | Una muestra de lo que hacen los usuarios en el portal, un archivo por mes. |
| `consultas/` | Los mensajes que los compradores mandan por los avisos, un archivo por mes. |
| `reclamos.csv` | Lo que escriben las inmobiliarias clientes al soporte del portal. |
| `campanias.csv` | Las campañas de marketing y cuánto se gastó en cada una. |
| `emprendimientos/` | Las obras en pozo que se venden por el portal: ficha, unidades, avance mensual y comunicados a compradores. |
| `plan_obras_nea.csv` | Obras públicas anunciadas en Resistencia y Corrientes. |

No hay diccionario de datos: documentar qué contiene cada fuente y cómo se relaciona con las demás es parte de la entrega 1.

## Fechas

Cada sistema se exportó en una fecha distinta. Los sistemas internos llegan hasta el 31 de julio de 2026.
