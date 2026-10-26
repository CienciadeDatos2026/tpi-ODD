# Properati: la organización

> El catálogo de avisos es el dataset público de Properati con el que comenzamos los laboratorios. La historia, los sistemas internos, las personas, las inmobiliarias, las consultas y los reclamos de este documento son ficticios y fueron creados para este laboratorio. Cualquier parecido con decisiones reales de la empresa es casual.

## Quiénes somos

Properati es un portal inmobiliario con avisos de venta y alquiler de todo el país. Tiene dos negocios que comparten datos pero no siempre se hablan:

- **El portal.** Los compradores buscan, guardan favoritos y consultan gratis. Las inmobiliarias publican sus propiedades.
- **El CRM.** Es un sistema de gestión para inmobiliarias: reciben las consultas del portal, asignan asesores, agendan visitas y registran reservas y ventas. Lo usa menos de la mitad de las inmobiliarias clientes, sobre todo las del AMBA, Córdoba y Rosario.

**Cómo gana plata.** Cada inmobiliaria paga una suscripción mensual en pesos según su plan: *Básico*, *Profesional* o *Premium*. El plan Básico es solo para publicar; Profesional y Premium incluyen el CRM. El portal no cobra comisión por venta, así que **una venta concretada no le deja un peso directo**: lo que le importa es que la inmobiliaria sienta que el portal le trae negocios y siga pagando.

Hay unas 2.500 inmobiliarias clientes y cerca de 80.000 usuarios registrados. Los precios de venta se publican casi siempre en dólares; los alquileres y la suscripción, en pesos.

## El año que pasó (julio 2025 – julio 2026)

| Cuándo | Qué pasó |
| --- | --- |
| Segundo semestre 2025 | Vuelve el crédito hipotecario. Los bancos relanzan líneas en UVA y mes a mes se otorgan más créditos. Empiezan a aparecer compradores que hace años no podían entrar al mercado. |
| Octubre 2025 | Se empieza a guardar la navegación de los usuarios y el texto de las consultas en un formato que se puede analizar. Lo anterior se perdió. |
| Enero 2026 | Sale la app nueva (versión 3) y el CRM pasa a un sistema nuevo. Las consultas y la navegación cambian de formato desde ese mes. |
| Marzo 2026 | Se actualizan las tarifas de los tres planes. |
| Abril 2026 | Las inmobiliarias grandes pasan a cargar sus avisos solo por el **feed de integración automática**. Desde ese momento parte de las altas ya no entra por el catálogo. |
| 2026 | Se suma la **red regional del NEA**. Manda en planillas de Excel sus avisos de Resistencia y Corrientes, incluidos los publicados desde agosto de 2025. |
| 31 de julio 2026 | Se exportan los sistemas internos para el equipo de datos. |

Mientras tanto, en Chaco y Corrientes se anunciaron y empezaron decenas de obras urbanas: agua potable, pavimento, desagües, ciclovías. La red regional del NEA dice que algunas «cambian el valor de barrios enteros». Y varias desarrolladoras informaron a sus compradores nuevas fechas de entrega para emprendimientos en pozo.

## Por qué existe el equipo de datos

En la última reunión de dirección se juntaron tres preocupaciones:

1. **Se van inmobiliarias.** Cientos dejaron de pagar en el último año. Cuando se van, dicen que las consultas no terminan en ventas, que el catálogo está lleno de duplicados y que el soporte tarda.
2. **El mercado cambió y no sabemos cuánto.** El crédito movió la demanda hacia otro tipo de comprador y otras zonas. Las campañas y los ejecutivos de cuenta se siguen repartiendo como el año pasado.
3. **Queremos crecer en el NEA.** Hay pocos avisos y casi ninguna inmobiliaria con CRM. Antes de invertir, la dirección quiere números.

Los datos para responder todo esto existen, pero están en sistemas que nunca se integraron. Nadie tiene un diccionario de datos. Cada área confía en sus propios números y ninguna coincide con la de al lado.

## Los sistemas, según quien los usa

Esto es lo que cuenta cada área sobre sus datos. No necesariamente es cierto.

- **Catálogo** · *Responsable de catálogo:* «Es la fuente oficial. Bueno, era. Desde abril las inmobiliarias grandes cargan por el feed y no sé si todo llega al catálogo. Las superficies y los ambientes muchas veces los dejan vacíos y los ponen en la descripción.»
- **Feed de inmobiliarias** · *Integraciones:* «Cada inmobiliaria manda su JSON como quiere. Algunas mandan el mismo aviso dos veces con distinto código. No validamos nada, solo lo guardamos.»
- **Red NEA** · *Desarrollo de negocios:* «Mandan un Excel por ciudad, armado a mano. Las direcciones y los barrios los escribe cada uno como le parece.»
- **CRM** · *Producto:* «Las tablas están en una base que creció sin diseño. No hay claves foráneas, cada cosa se fue agregando cuando hizo falta.»
- **Consultas** · *Atención al cliente:* «Hasta diciembre las exportaba el sistema viejo, que guardaba todo con otros nombres y en otra codificación. El sector al que se derivó cada consulta lo carga una persona a mano, a veces apurada.»
- **Navegación** · *Producto:* «Con la app nueva cambió el formato de los eventos. Es una muestra, no todo lo que pasa en el portal.»
- **Usuarios** · *Marketing:* «El canal por el que llegó cada usuario lo carga cada campaña con el nombre que se le ocurre. Hay gente registrada dos veces.»
- **Reclamos** · *Cuentas:* «La prioridad la asigna quien atiende el reclamo. No estoy segura de que tenga mucho que ver con lo urgente que era.»
- **Emprendimientos** · *Desarrollos:* «Las desarrolladoras nos mandan el avance de obra cada mes y comunicados para los compradores. Los comunicados nunca dicen "nos atrasamos": dicen otra cosa.»

## Lo que se dice en los pasillos

Opiniones que circulan en la empresa. Algunas son ciertas, otras a medias y otras falsas. **Ninguna está comprobada.** Buena parte del trabajo es ponerlas a prueba con los datos.

- «Las inmobiliarias que se van son las chicas, que no usan el CRM.»
- «Desde que subimos la tarifa, se fueron más.»
- «Un aviso caro no se vende nunca, por más fotos que tenga.»
- «Las consultas que preguntan solo el precio no sirven para nada.»
- «Con el crédito, la gente busca departamentos chicos en barrios que antes no miraba.»
- «Corrientes es más chica, así que conviene empezar por Resistencia.»
- «Los usuarios que llegan por Instagram no compran.»
- «En el NEA no hay demanda; si la hubiera, habría más avisos.»
- «Las obras públicas no cambian nada: siempre se anuncian y nunca se hacen.»
- «Si un emprendimiento no avisa que se atrasa, los compradores no se enteran.»
- «Hay inmobiliarias que bajan y suben el mismo aviso para que aparezca como nuevo.»
- «Desde abril se publica menos; el mercado se frenó.»

## Cómo usar este contexto

Antes de abrir un notebook, cada equipo tiene que poder escribir:

- **Supuestos**: lo que dan por cierto para avanzar y que conviene revisar más adelante. Por ejemplo, que un aviso dado de baja se vendió, o que una consulta es un comprador real.
- **Hipótesis**: afirmaciones que se pueden poner a prueba con los datos y que, si resultan ciertas o falsas, cambian la decisión de quien pidió el trabajo. Escríbanlas para que se puedan refutar, por ejemplo: «los avisos publicados más de 15 % por encima de su zona tardan el doble en recibir la primera consulta».
- **Qué dato confirmaría o refutaría cada una**, y en qué fuente está.

Las frases de los pasillos y los relatos de cada sistema son un buen punto de partida, pero no reemplazan mirar los datos. Si algo de este documento contradice lo que ven en los datos, gana lo que ven en los datos, y conviene contarlo.

## Los actores y lo que les interesa

| Actor | Qué le interesa | Qué le preocupa |
| --- | --- | --- |
| Dirección del portal | Que las inmobiliarias sigan pagando y crecer hacia nuevas zonas | Perder clientes y entrar tarde a mercados nuevos |
| Inmobiliarias clientes | Recibir consultas que terminen en ventas y vender rápido | Pagar por avisos que nadie consulta |
| Compradores | Encontrar rápido lo que buscan y confiar en los avisos | Avisos repetidos, precios que no son reales |
| Propietarios | Vender al mejor precio y en poco tiempo | Que la inmobiliaria publique barato para vender rápido |
| Desarrolladoras | Vender las unidades antes de terminar la obra | Que una demora frene las ventas |

Algunas situaciones son decisiones internas del portal. Otras son herramientas que el portal quiere ofrecer a sus inmobiliarias clientes, pero antes de venderlas tiene que demostrar que sirven.

## Fuentes externas

Algunas situaciones necesitan datos de afuera: datos abiertos, APIs públicas o scraping. **El scraping se hace solo sobre los sitios que publica la cátedra, nunca sobre portales reales.**

Antes de la entrega 4 se publican los **documentos internos** de la organización: políticas, protocolos y manual de tasación.
