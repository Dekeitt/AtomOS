# Hoja de ruta

Objetivo: un sistema operativo autónomo, persistente, programable y con
interfaz de escritorio que compita por el menor tamaño y RAM dentro de
una categoría funcional definida. No sacrificar una función de la
categoría sólo para bajar la cifra.

| Hito | Presupuesto propuesto (ROM total) | Criterio de aceptación |
|---|---:|---|
| H01 serie | 512 B (verificado localmente) | Reset, editor, lectura/guardado, intérprete lineal y pruebas de cortes |
| H02 placa | 512 B si cabe; si no, 1 KiB. [Diseño en papel](board.md) comprobado por programa; **sin construir** | Arranque en W65C02 real, RX/WAI/TX, NVRAM físicamente probada, medidor de corriente |
| H03 pantalla | **1 KiB paralelo / 2 KiB SPI (verificado localmente)** | Driver monocromo directo, fuente propia, navegación visible y métricas de VRAM/SRAM; entrada todavía por UART |
| H04 Desktop | **2 KiB (verificado localmente)** | Teclado matricial lógico sin UART, navegación por aplicaciones, editor persistente, calculadora, ejecución de programas; placa pendiente |
| H05 aplicaciones | **2 KiB (verificado localmente)**; NVRAM 1 KiB | [Ocho notas, intérprete con control de flujo, programas nativos, ABI v1 y comparación con código nativo](apps.md) |
| H07 bajo consumo | **2 KiB (verificado localmente)**, 9 B libres | [Pantalla que se apaga, guardado automático y escrituras comprobadas](power.md); corriente pendiente de la placa |
| H06 récord | No predeterminado. [Tamaños comparados](comparison.md): **sin récord demostrable**; faltan consumo, latencia y revisión externa | Comparación con sistemas equivalentes, placa reproducible y prueba externa |

## Siguientes fases

| Fase | Hitos | Estado |
|---|---|---|
| 1. Estabilización del escritorio | H04, H05 | Prácticamente completa en emulación. Límite: 2 KiB |
| 2. Ultra Low Power | H07 | Suspensión de pantalla y recuperación de errores hechas en emulación. Falta decidir con medidas reales: oscilador y contraste |
| 3. Candidatura al récord, parte virtual | H06 | Tamaños comparados, seis sistemas ajenos arrancados y [contrato propuesto](contract.md). Falta un segundo emulador de CPU, revisión externa y licencia |
| 4. Primer prototipo físico | H02, H03 | **Aplazado al final**, compra incluida. Diseño comprobado por programa |
| 5. Candidatura al récord, parte física | H06 | Consumo, latencia y persistencia reales |

Mientras tanto se trabaja [en emulación](verification.md). La fase 5 depende de
la 4.

El récord de tamaño como consola o como entorno
programable **ya está descartado** ([comparación](comparison.md)); la candidatura
tendría que ser la de escritorio, con su contrato funcional fijado antes.

Los presupuestos son hipótesis para gestionar el diseño, no promesas.
No copiar binarios ni código de NanoOS o dekeOS. Para H02, diseñar la
placa o escoger una placa compatible; medir corriente en reposo, reloj
activo y tiempo UART, y revisar si se necesita tratamiento de DCD/overrun.

## Métricas que no se pueden maquillar

Publicar para cada perfil: ROM real y bytes ocupados, ROM de periféricos
o firmware necesario, SRAM mapeada y pico observado, NVRAM, VRAM, requisitos
de periféricos, ciclos e instrucciones de trabajo, latencia y energía en
hardware, y programa que reproduce cada medida. Conservar pruebas
anteriores y usar límites coherentes; no comparar el tamaño flat de AtomOS
con un ELF sin incluir los costes de carga equivalentes.

H01 compite como entorno autónomo de consola mínima; no se compara
directamente con dekeOS (escritorio y aplicaciones) ni con NanoOS
(procesos, MMU y FAT). [Comparado](comparison.md)
con bootOS, WozMon y varios Forth: no hay récord de consola. Para
escritorio comparar sólo con entornos que cumplan el mismo contrato
funcional, informando si dependen de firmware o memoria externa.

H03, H04, H05 y H07 adelantados en emulación sin declarar superado H02. La placa
[ya diseñada](board.md) se comprará y montará al final.
Sin ella no hay consumo, latencia ni persistencia física que comparar en H06.
Ni H05 ni H07 necesitaron ampliar la ROM; quedan 76 y 9 B libres.
