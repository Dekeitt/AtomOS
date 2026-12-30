# H04 — escritorio nativo de 2 KiB

Estado: firmware y contrato de placa comprobados en emulación lógica.
H02 (silicio, temporización, consumo y placa física) sigue abierto.

## Perfil y memoria

| Recurso | Tamaño / dirección |
|---|---|
| ROM completa (incluye fuente, mapa de teclas, vectores y relleno) | 2.048 B, $F800–$FFFF |
| Ocupación real | 1.742 B; 306 B de relleno |
| SRAM | 512 B, $0000–$01FF |
| Página cero utilizada | 79 B de espacio ($00–$4E) |
| Pila hardware | $0100–$01FF; 11 B de máxima profundidad observada en el benchmark |
| NVRAM | 128 B, $8000–$807F |
| SSD1306 GDDRAM | 1.024 B, separada de SRAM |
| OLED en bus 8080 | $6000 comando, $6001 datos |
| W65C22 dedicado a teclado | $7000–$700F |

CPU W65C02, código nativo desde reset; sin BIOS, UART, cargador, heap,
framebuffer en RAM ni microcontrolador auxiliar programable. Los periféricos
tienen su propia lógica fija. Los requisitos de pantalla y memoria externa
no desaparecen al contar el ROM. El perfil desktop requiere el bus paralelo
de H03, no el bus SPI de ese hito. La ROM de escritorio y la ROM SPI tienen
igual tamaño, pero son distintas y no intercambiables.

## Diseño

El escritorio es navegación modal por vistas de pantalla completa, no
un compositor. Tres aplicaciones comparten las primitivas de glifos
comprimidos 3×5 (dos bytes por glifo en ROM) y los servicios de persistencia
e interpretación H01. No hay buffers de pantalla, colas, tareas o
estructuras de ventanas. La CPU escribe directamente en GDDRAM; se redibuja
una vista al navegar, y una edición normal sólo modifica cuatro bytes.

- **1 NOTES:** una nota de hasta 60 bytes. Backspace borra el último carácter,
  Delete vacía la nota, Enter la guarda atómicamente (modelo de bytes
  duraderos). Indicador `*` si hay cambios sin guardar, `+` si está limpia.
  Esc vuelve a inicio y mantiene las ediciones en RAM; reset sólo recupera
  lo guardado.
- **2 CALCULATOR:** operandos y resultado hexadecimales de 8 bits, entrada
  0–9 y A–F; +, -, *, /, Enter o =. Desbordamiento módulo 256, división
  entera (truncada) y ERR ante divisor 0. Del reinicia, Esc vuelve a inicio.
  Un operador después de resultado lo reutiliza, un dígito inicia cálculo
  nuevo. Cada nuevo dígito desplaza cuatro bits (quedan los dos últimos).
  Una operación binaria cada vez, sin precedencia. Multiplicación por
  sumas y división por restas, ambas acotadas a 255 iteraciones; no se
  incorpora una biblioteca aritmética. Sólo cinco bytes de estado.
- **3 PROGRAM:** interpreta la misma nota (incluso cambios sin guardar),
  Enter ejecuta, Esc vuelve. Tokens 0–9, +, -, ., ! según H01, hasta 60
  tokens, la salida visible se limita a 64 caracteres; ! se dibuja como
  glifo (ASCII no imprimible usa signo de interrogación), no emite UART.
  No hay carga de código externo ni aislamiento.

Capturas reproducibles desde la memoria de pantalla real del modelo:

| Inicio | Notas |
|---|---|
| ![Home](captures/desktop-home.png) | ![Notes](captures/desktop-notes.png) |
| **Programa** | **Calculadora** |
| ![Program](captures/desktop-program.png) | ![Calculator](captures/desktop-calc.png) |

## Teclado matricial sin sondeo periódico

Contrato lógico de placa (no es un esquema eléctrico listo para fabricar):

- PA0–PA7 del W65C22: ocho columnas de salida. PB0–PB7: ocho filas de
  entrada con pull-ups externos adecuados a la tensión elegida. Cada
  pulsador cierra una intersección; usar un diodo de aislamiento por
  tecla (corriente de fila hacia columna baja). Dimensionar diodos,
  resistencias, umbrales, carga y niveles para la placa real.
- Las ocho filas alimentan una AND externa; su salida va a CA1 (alta si
  todas las filas están altas). IRQB del VIA conecta a IRQB de la CPU.
  Configurar y verificar las señales de reset y bus, temporización y
  niveles en el prototipo. No conectar directamente salidas entre sí.
- En reposo todas las columnas están bajas, CA1 detecta el flanco de
  bajada al pulsar. WAI despierta ante IRQ enmascarada; no se necesita
  ISR, cambio de contexto ni tick.
- T1 se carga en modo one-shot con 10.000 cuentas (~10 ms a 1 MHz),
  despierta al terminar y valida la pulsación. Se deshabilita CA1
  temporalmente durante T1; después se escanean columnas una a una.
  La más baja con tecla, y después la fila más baja, gana. Se decodifica
  el contacto contra una tabla de 64 B inmutable en ROM.
- Se restauran columnas bajas, CA1 cambia al flanco ascendente y WAI
  espera la liberación de todas las teclas; otro T1 comprueba antirrebote
  y se retorna la tecla. No hay autorepetición en firmware, modificadores
  ni rollover; una pulsación demasiado breve se descarta. Mientras se
  dibuja, una pulsación enteramente transitoria puede perderse.
- Los IRQ quedan enmascarados en el procesador como en H01. Se limpia
  la bandera de CA1 antes de comprobar el nivel para minimizar la
  carrera entre comprobación y WAI. T1 no genera interrupciones
  periódicas. No hay un tick programado mientras no hay pulsación.

Mapa de teclas (columnas de la matriz como filas en esta tabla):

| PA / PB | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| PA0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| PA1 | 9 | 0 | A | B | C | D | E | F |
| PA2 | G | H | I | J | K | L | M | N |
| PA3 | O | P | Q | R | S | T | U | V |
| PA4 | W | X | Y | Z | espacio | . | , | ? |
| PA5 | + | - | * | / | = | ! | : | ; |
| PA6 | [ | ] | ( | ) | < | > | # | $ |
| PA7 | @ | _ | " | ' | Esc | Enter | BKSP | Del |

Referencia de registros y modos T1/CA1:
[W65C22 datasheet, WDC](https://www.wdc65xx.com/wdc/documentation/w65c22.pdf),
especialmente §§2.5–2.6. Validar en el prototipo, incluido comportamiento
de WAI con IRQ enmascarada en W65C02S. El modelo no simula rebote
analógico, ruido, propagación, diodos ni consumo eléctrico.

## Medición reproducible

```sh
make desktop test demo-desktop
# Ventana local (Tkinter en el anfitrión; no precisa UART):
make desktop-run
# Captura sin entorno gráfico (Bash):
python3 tools/run_desktop.py --keys $'19+.0-.7.+.\r\e3\r' --nvram build/demo-desktop.bin --screen build/program.png
```

El visor sólo traduce teclas del anfitrión a contactos de fila/columna
y amplía GDDRAM; la CPU invitada realiza toda la operación. El teclado
del anfitrión puede repetir eventos según su configuración; no implica
autorepetición en el invitado. La prueba headless ejecuta la misma
ruta de emulación y genera los mismos píxeles que el benchmark.
El modo gráfico Tk requiere Python con Tk y entorno gráfico; no se
ha validado en una sesión gráfica real. El fichero de NVRAM del visor
no reproduce cortes eléctricos reales.

| Operación | Instrucciones | Ciclos CPU activos | Ciclos transcurridos simulados | Bytes OLED |
|---|---:|---:|---:|---:|
| Arranque frío | 8.816 | 26.148 | 26.148 | 1.220 |
| Inicio → Notas | 8.557 | 25.325 | 50.170 | 1.212 |
| Primer carácter (incl. cambio indicador) | 348 | 1.057 | 25.867 | 8 |
| Siguiente carácter | 285 | 853 | 25.523 | 4 |
| Guardar 10 B | 438 | 1.296 | 25.855 | 4 |
| Ejecutar nota de 10 B | 2.428 | 7.012 | 31.571 | 288 |
| Teclear FF*02= (6 teclas) | 7.442 | 23.066 | 171.504 | 288 |

El programa de demo `9+.0-.7.+.` muestra `0AFF0708`; la calculadora
muestra `FE`. Guardar la nota genera 15 escrituras NVRAM. En reposo
indefinido no se ejecutan instrucciones, no se escribe pantalla
y no hay temporizador armado. Mantener una tecla no asignada en inicio
por 15.000 frente a 1.000.000 ciclos cuesta las mismas **113
instrucciones / 338 ciclos activos**: el modelo adelanta el tiempo
mientras WAI espera el evento. El tiempo de espera modelado no implica
que la placa deje de consumir corriente; el reloj y los periféricos
siguen activos. Estos valores no son mediciones de latencia ni energía
en hardware. T1 se representa a nivel de instrucción, no de flanco de
bus. La duración de cada contacto de prueba es 15.000 ciclos.

SHA-256 del ROM desktop:
`cfb6606d2b09d3f3d840bb675419016d6e3f5d37fdd18a7a441e6e5fe03015f6`.

29 tests locales, incluidos los 20 anteriores con sus tres hashes
preservados. Los nueve nuevos ejercitan los 64 contactos (60 imprimibles
y 4 de control), prioridad de teclas simultáneas, pulsación corta/larga,
WAI, puerto VIA, vistas, escritura parcial del OLED, aritmética,
persistencia, cortes y límites. No se afirma un récord mundial: la
categoría requiere un contrato comparable y validación física.
