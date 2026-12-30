# ADR 0002 — Pantalla nativa, sin framebuffer de CPU

Fecha: 2026-12-30. H03 verificado en emulación; H02 físico pendiente.

## La reducción estructural

En AArch64 dekeOS evita un framebuffer completo haciendo que los
periféricos hagan el trabajo que saben hacer. AtomOS toma la misma
decisión: la pantalla tiene 1.024 B de GDDRAM y la CPU transmite
columnas, no mantiene otra copia de la imagen. No se delega el renderizador
ni las fuentes a un PC: el invitado posiciona, decodifica y emite cada glifo.

El driver de pantalla que se implementó primero usaba SPI por GPIO del
W65C22. Para reducir órdenes y código se comparó con la interfaz paralela
8080 de SSD1306, conectada al propio bus de datos de 8 bits de W65C02.
La salida es idéntica (se comparan los 1.024 bytes), pero en paralelo cada
byte ocupa un STA al registro físico en lugar de un bucle de ocho bits.
Se conservan los dos perfiles: la alternativa SPI facilita módulos que
no exponen bus paralelo. Esto cambia hardware, no simplemente software.

## Contrato de hardware

| Perfil | ROM | I/O nueva | SRAM | GDDRAM |
|---|---|---|---|---|
| Serie | $FE00–$FFFF | Ninguna | $0000–$01FF | No |
| OLED paralelo | $FC00–$FFFF | $6000 CMD, $6001 DATA | $0000–$01FF | 1.024 B externa |
| OLED SPI | $F800–$FFFF | $6000 ORB, $6002 DDRB | $0000–$01FF | 1.024 B externa |

ACIA y NVRAM mantienen el mapa H01. En ambas variantes se usa un SSD1306
de 128x64, página de ocho píxeles verticales, salida monocroma.

### Paralelo (principal)

Selección de interfaz 8080 mediante pines BS del módulo. D0–D7 al bus de
datos mediante adaptación de niveles cuando sea necesaria. A0 selecciona
D/C#; decodificación de $6000/$6001 y R/W# + PHI2 generan CS#/WR# con
setup/hold compatibles con el controlador. RD# se mantiene alto (sólo
escrituras). El circuito de reset de placa debe entregar RES# correctamente
secuenciado con las alimentaciones y antes de las escrituras CPU. La ROM
no simula esos tiempos. Especificar y verificar tiempos reales, niveles y
adaptación a la tensión del módulo antes de fabricar. No basta conectar
un módulo I2C de cuatro pines.

### SPI (alternativo)

W65C22: PB0 MOSI, PB1 reloj, PB2 D/C#, PB3 RES#, CS# a nivel bajo dedicado.
Se configuran los cuatro bits como salida, se realizan reset y dos
esperas de bucle, y se usa MSB primero, SCLK bajo entre palabras.
La placa debe garantizar secuenciación de alimentación y adaptación de
niveles apropiadas; las esperas y el timing no están validados.
Los registros de E/S son mapeados; no hay coprocesador oculto.

Referencias: [SSD1306 rev. 1.5, §8.1.2 y 9.1](https://www.olimex.com/Products/Modules/LCD/MOD-OLED-128x64/resources/SSD1306.pdf),
[W65C22S, tabla 2-1](https://www.wdc65xx.com/wdc/documentation/w65c22.pdf).

## UI y memoria

Cada celda ocupa 4 columnas x 8 filas; se dibujan 3 columnas de una fuente
original de 3x5 y 1 columna vacía. 64 glifos de 15 bits en 128 B ROM
(2 bytes/glifo en lugar de 3; la rutina desempaca cinco bits por columna).
ASCII minúscula se muestra en mayúscula; algunos caracteres se representan
por '?'. La nota conserva su ASCII original, hasta 60 B.

- Páginas 0/1: título e indicador limpio (+)/editado (*), menú integrado.
- Página 2: NOTE. Páginas 3/4: nota de 60 celdas, sin espejo en RAM.
- Página 5: OUTPUT. Páginas 6/7: primeros 64 caracteres del resultado
  del intérprete; la salida UART no se recorta.
- Al iniciar se limpia GDDRAM una vez. Al entrar en el editor se limpian
  sólo dos páginas de nota. Un carácter escrito o borrado actualiza
  exactamente 4 bytes (7 transferencias incluyendo tres comandos).
- Ejecutar limpia las dos páginas de resultados y emite caracteres.
  Guardar altera únicamente la celda indicadora y la NVRAM.

RAM en perfil paralelo: estado H01 68 B + tres bytes (OUTPOS y glifo
empaquetado en trabajo) = 71 B de página cero; SPI añade dos bytes de
driver. Pila máxima medida en escenario de benchmark: 11/14 B (no
un límite teórico probado). RAM física direccionada 512 B; NVRAM 128 B;
GDDRAM 1.024 B. No hay framebuffer CPU, composición por software general
ni cursor de hardware. La pantalla es una interfaz por vistas/páginas
(no ventanas).

## Comparación A/B reproducible

```sh
make build oled oled-spi test demo
```

Captura de ambas trazas idénticas. Entradas del escenario:
inicio, e, 9, Backspace, '9+.0-.7.+.'+Enter, x, s.

| Operación | Paralelo instr. | SPI instr. | Paralelo ciclos | SPI ciclos | Comandos / datos OLED |
|---|---:|---:|---:|---:|---:|
| Arranque en frío | 8.773 | 100.805 | 25.999 | 318.256 | 65 / 1.216 |
| Entrar a edición | 1.213 | 20.324 | 3.407 | 64.231 | 9 / 260 |
| Escribir un carácter | 148 | 649 | 454 | 2.046 | 3 / 4 |
| Borrar un carácter | 161 | 662 | 510 | 2.102 | 3 / 4 |
| Escribir el programa de 10 B | 1.471 | 6.481 | 4.555 | 20.475 | 30 / 40 |
| Ejecutarlo | 2.358 | 24.976 | 6.913 | 78.881 | 30 / 288 |
| Guardar | 291 | 792 | 914 | 2.506 | 3 / 4 |
| Reposo lógico | 0 | 0 | 0 | 0 | 0 / 0 |

El arranque paralelo usa unas 11,5 veces menos instrucciones que SPI.
Un carácter cuesta unas 4,4 veces menos instrucciones. Los perfiles
hacen el mismo trabajo gráfico. El bus paralelo exige más pines y una
interfaz de placa adecuada; no es una comparación de energía física.

- H01: 512 B/498 B ocupados, SHA-256
  c462d9c4e289c5dc6a21b366a7c0ef93dc645472e62be2a34eb864a7c69cbfe1.
- Paralelo: 1.024 B/1.012 B ocupados, SHA-256
  f9f051d8f1606e42a7d2d8efe68aec6bab738f0e4e62bda7534d47994cbab276.
- SPI: 2.048 B/1.077 B ocupados, SHA-256
  873a980208f325bade9ea80d553f247756ffcfe9dd1a02b8dd278836f5445f0e.

## Reproducción y límites

20 pruebas locales: las 11 del H01 intactas, más 9 para nuevo perfil
(tamaños, hash, inicialización con VRAM sucia, celdas exactas, límite y
cruce de páginas, equivalencia, persistencia y cortes representativos,
reposo y memoria acotada). El modelo SSD1306 sólo interpreta órdenes
usadas, no implementa texto ni fuentes. SPI se decodifica desde flancos
de GPIO; paralelo desde escrituras de registro. La captura PNG amplía
píxeles de la GDDRAM por vecino más cercano. No representa orientación
eléctrica de un panel, brillo, tiempos de OLED, UART o latencia NVRAM.
La fuente y toda la UI están en ROM. El tamaño de NVRAM y GDDRAM se
declara aparte y no se presenta como SRAM ahorrada en la máquina total.

La entrada sigue siendo UART. Una ráfaga real puede provocar overruns
mientras se dibuja: la cola del anfitrión del emulador no es un FIFO
hardware. La entrada pausada/handshake real debe probarse con la placa.
H03 no tiene teclado independiente ni calculadora propia; el
[perfil H04](desktop.md) añade ambos sin UART. No hay ventanas solapadas
ni aislamiento. H02 exige verificación física de alimentación,
timing, almacenamiento y consumo. No se afirma récord mundial.
