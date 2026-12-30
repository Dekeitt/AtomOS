# ADR 0001 — Una sola ROM, un único lugar para cada estado

Fecha: 2026-12-30. Estado: H01 aceptado, hardware físico pendiente.

## Qué conservamos de los predecesores

| Decisión | Referencia | Adaptación a W65C02 |
|---|---|---|
| Ejecución en el sitio | [dekeOS ADR 0001](https://github.com/Dekeitt/DekeOS/blob/main/docs/adr/0001-arquitectura.md) | Reset vector directo a ROM, sin loader ni copia de datos |
| Una pieza y bucle de sucesos | dekeOS | Sin procesos, syscalls ni cambio de contexto; WAI al esperar RX |
| CPU dormida en reposo | [NanoOS H20](https://github.com/Dekeitt/nano-os/blob/main/docs/20-idle-tickless.md) | IRQ de RX sólo despierta, I enmascarado; cero tick periódico |
| Persistencia de dos versiones | dekeOS | Dos registros NVRAM contiguos, byte final de commit, sin FAT |
| Reducir copias y memoria gráfica | dekeOS y [NanoOS H32](https://github.com/Dekeitt/nano-os/blob/main/docs/34-light-kernel.md) | Un buffer de nota; futuro OLED de páginas, sin framebuffer en SRAM |
| Presupuestos y pruebas acumulativas | NanoOS | ROM plana de 512 B y prueba de toda dirección, cada corte y wrap |

No se porta código AArch64: las instrucciones, drivers y formatos de
AtomOS son nuevos. La ausencia de MMU no es una optimización opcional:
W65C02 no aporta aislamiento de privilegios. El ahorro procede de eliminar
capas, no de trasladarlas a un firmware oculto.

## Mapa de la placa H01

| Dirección | Tamaño | Hardware requerido |
|---|---:|---|
| $0000–$00FF | 256 B | SRAM/página cero |
| $0100–$01FF | 256 B | SRAM/pila de hardware |
| $4000–$4001 | 2 registros | ACIA compatible MC6850 |
| $8000–$807F | 128 B | NVRAM de acceso byte, escritura duradera y atómica |
| $FE00–$FFF9 | 506 B | ROM de código y datos, incl. relleno |
| $FFFA–$FFFF | 6 B | Vectores NMI, RESET, IRQ/BRK |

Los restantes accesos son inválidos en las pruebas, incluso si una placa
real acaba decodificando chips mayores. 512 B SRAM, 512 B ROM y 128 B NVRAM
son capacidad **direccionada por el contrato**, no tamaños comerciales.
El coste total del hardware debe medirse y declararse en una placa real.

### Estado exacto de página cero

00 longitud; 01 slot activo; 02 generación; 03–04 puntero NVRAM;
05 checksum; 06 límite temporal; 07 acumulador; 08–43 nota (60 B).
68 bytes de intervalo total. La pila vive en el último extremo de la
página 1. No se pone a cero la RAM completa; se inicializa únicamente lo
que se va a leer. Los buffers se reutilizan y el código no se modifica.

### I/O y reposo

MC6850: control/estado en $4000, datos en $4001. Reset maestro $03 y
configuración $95 (divisor 16, 8N1, RX IRQ habilitada, TX IRQ deshabilitada).
Relojes RX/TX externos y CTS/DCD activos; conexión IRQB de nivel a la CPU.
Una placa real necesita dimensionar transceptor/clock, decodificación y
controles de bus. El bucle RX comprueba el bit de listo y usa WAI; con
SEI un IRQB despierta sin guardar contexto, después vuelve a leer estado.
La IRQ de RX permanece afirmada hasta consumir el dato, evitando perder
un despertar entre el sondeo y WAI. TX sondea sólo durante salida; todavía
no tiene timeouts ni gestión de errores de línea/overrun.

Todos los vectores apuntan a reset: NMI/BRK reinician, no hay recuperación
por aplicación. El programa de la nota es acotado y no accede a memoria
arbitraria, pero no es una sandbox para código máquina externo.

Referencias de hardware: [W65C02S datasheet](https://www.wdc65xx.com/wdc/documentation/w65c02s.pdf)
y [MC6850](https://www.theoddys.com/acorn/semiconductor_datasheets/MC6850.pdf).
py65 modela las instrucciones; el adaptador de placa modela despertar WAI
con IRQ de nivel enmascarada, RX en cola y TX instantáneo. No simula la
electrónica ni el tiempo UART o la latencia de NVRAM.

## Guardado: publicar el marcador en último lugar

Dos registros de 64 B:

| Offset | Dato |
|---|---|
| 0 | $A5 si publicado; cualquier otro significa inválido |
| 1 | Generación módulo 256 |
| 2 | Longitud 0..60 |
| 3 | XOR de generación, longitud y bytes de nota |
| 4..63 | Datos |

Se comprueba marcador, longitud y checksum antes de copiar una nota.
Si ambas copias son válidas, se selecciona la más nueva por diferencia
modular con signo; en funcionamiento normal las generaciones consecutivas
difieren en uno, incluso al pasar 255→0. En empate se elige A.
Se escribe sólo sobre la otra copia: invalidar, generación, longitud,
datos, checksum y por último publicar. No se sobrescribe la copia vigente.
Cada commit usa longitud+5 escrituras de byte. Esto no es un sistema de
archivos convencional; intercambiar formatos será otra decisión explícita.

**Contrato de atomicidad:** cada escritura de byte individual se completa
de forma duradera antes de la siguiente. Un corte antes de una escritura
o justo después no mezcla versiones. El modelo no garantiza esto con
EEPROM de escrituras lentas, controladores con cachés, brownouts, fallos
eléctricos o corrupción arbitraria. Se eligió XOR para reducir la ROM;
no detecta todas las corrupciones. H02 debe evaluar CRC-8 y energía de
reserva en hardware real, medir ambos y no afirmar atomicidad física
sin pruebas.

## Diseño gráfico: decisión inicial

La implementación H03 posterior se documenta en [ADR 0002](oled.md).

No introducir VirtIO, framebuffer de 32 bits ni un compositor general.
Primera pantalla candidata: controlador monocromo con su propia RAM de
128×64 píxeles (1 KiB de VRAM declarado por separado). La CPU escribe
columnas/páginas usando datos de fuente en ROM y renderiza una sola fila
de texto cuando cambia. Si es posible, reserva sólo 1–8 bytes de trabajo
para emitir cada glifo y redibuja áreas dañadas desde el estado de nota.
No mantener una copia espejo de toda la pantalla. Fuente, comandos de
inicialización y driver cuentan en la ROM; la memoria del controlador
también cuenta en la memoria total de la máquina. No se presupone que el
controlador haga composición, fuentes ni aplicaciones.

Una sola vista principal con barra de comandos (editor, calculadora,
ejecución). Ventanas solapadas se considerarán después, con un presupuesto
fijo y comparativa A/B: el compositor puede no merecer su coste a 8 bits.
Entrada física y pantalla independientes de un PC anfitrión son requisitos
del perfil Desktop, no del perfil serie H01.

## Herramientas, no firmware

El ensamblador del host py65 emite código W65C02; tools/build.py resuelve
símbolos, mide ocupación, rechaza ramas fuera de rango y solapamientos, y
coloca los vectores. No hay intérprete de Python en ROM. El lenguaje
lineal x del invitado es nativo, con 8 bits de acumulador y una longitud
acotada. No asumir que bytecode es menor: futuras primitivas nativas se
compararán con bytecode por ROM total, RAM e instrucciones.
