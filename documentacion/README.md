# Documentación del portal del MEM

Guías para modificar, ajustar y mantener el portal. Están escritas para alguien que llega nuevo al proyecto:
léalas en orden la primera vez y después úselas como consulta.

| Guía | Para qué sirve |
|---|---|
| [1. Cómo funciona](01-como-funciona.md) | El recorrido de los datos desde XM hasta la página y qué hace cada archivo |
| [2. Trabajar en su computador](02-trabajar-en-local.md) | Instalar, descargar datos, ver la página y correr las pruebas antes de subir un cambio |
| [3. Cambios frecuentes](03-cambios-frecuentes.md) | Recetas paso a paso: cambiar textos, agregar una variable, un gráfico o un conjunto de SIMEM, colores, nombres de agentes |
| [4. Mantenimiento](04-mantenimiento.md) | Qué revisar cada día, cada mes y cada año, y cómo actualizar a mano |
| [5. Solución de problemas](05-solucion-de-problemas.md) | Síntoma, causa probable y qué hacer |
| [6. Glosario](06-glosario.md) | Términos del mercado eléctrico y nombres que usa el código |

## Reglas del proyecto

Estas reglas aplican a cualquier cambio. Si un cambio las rompe, no se publica.

1. **Solo datos reales con fuente.** Toda cifra sale de XM (Sinergox o SIMEM). Si un dato no está publicado, la
   página dice "sin dato" o "XM aún no publica…"; nunca se estima, se completa ni se inventa.
2. **Cada gráfico dice de dónde sale.** Debajo de cada gráfico hay un párrafo "Fuente:" con la métrica de Sinergox o
   el código del conjunto de SIMEM.
3. **Cada dato con su fecha.** XM publica cada variable con un rezago distinto; la página muestra la fecha de corte
   de cada bloque y no mezcla fechas sin decirlo.
4. **Registro ejecutivo.** Títulos técnicos y términos del sector (MEM, SIN, CND, ASIC, OEF, ENFICC…), sin lenguaje
   coloquial. Los titulares describen lo que muestran los datos; no atribuyen causas.
5. **Portal general del mercado.** No se enfoca en un agente en particular.
6. **Todo cambio pasa por una rama y un pull request**, con las pruebas en verde (ver la guía 2).
