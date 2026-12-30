# H01 — línea base

2026-12-30. Ejecutado localmente con Python y py65 1.2.0. No representa
latencia de UART, reloj físico, consumo ni rendimiento en silicio.

    make build test bench

ROM completa: 512 B; ocupada: 498 B (incluye 6 B de vectores); relleno: 14 B.
SHA-256: `c462d9c4e289c5dc6a21b366a7c0ef93dc645472e62be2a34eb864a7c69cbfe1`.

| Acción | Instrucciones | Ciclos modelados | Escrituras NVRAM |
|---|---:|---:|---:|
| Arranque en frío | 66 | 223 | 0 |
| Editar nota de 60 B | 1869 | 5887 | 0 |
| Leer nota de 60 B | 846 | 2928 | 0 |
| Guardar nota de 60 B | 625 | 1911 | 65 |
| Escribir programa ejemplo | 249 | 811 | 0 |
| Ejecutar programa ejemplo | 218 | 641 | 0 |
| Arranque con nota de 60 B | 819 | 2423 | 0 |

Estado de página cero máximo mapeado: 68 B; pila máxima observada: 5 B.
SRAM del contrato: 512 B; NVRAM: 128 B; ROM: 512 B. Las capacidades no
deben sustituirse por el high-water al comparar sistemas. Un controlador
de pantalla futuro contará su VRAM por separado aunque esté fuera de SRAM.

El contador acumula las instrucciones y ciclos devueltos por py65 desde
entrada reset hasta WAI; no incluye ciclos de reset hardware, tiempo real
de transmisión de caracteres ni latencia de acceso. En reposo el harness
no ejecuta instrucciones frente a 10.000 intervalos lógicos sin RX. No
significa cero ciclos de reloj de la placa ni consumo cero.

## Verificación

11 pruebas unitarias/end-to-end (con subpruebas), ejecutadas contra
el código máquina real, con bus estricto y RAM inicial sucia.
198 escenarios de corte de alimentación (66 posiciones × 3 estados
previos), y 258 guardados para verificación de desbordamiento de generación.
Se prueba edición, longitud, intérprete, persistencia, corrupción
representativa, ROM, pila y reposo. Simulaciones de corte son a nivel de
escritura atómica de byte; no validan alimentación ni chips reales.
