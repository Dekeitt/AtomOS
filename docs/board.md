# H02 — Placa: diseño, montaje y mediciones

**Estado: diseño en papel. No se ha construido ni medido nada.** Lo que sigue se
ha comprobado por programa contra las hojas de datos. Los apartados «Puesta en
marcha» y «Mediciones» son el trabajo que queda.

El esquema es [`tools/board.py`](../tools/board.py): cada pin de cada chip con su
red. Las pruebas arrancan las tres ROM reales pasando cada acceso por ese
cableado. `make board` imprime el listado y los márgenes; `make flash`, la imagen
que se graba.

## Dos montajes sobre la misma placa

| | Montaje de 5 V | Montaje de 3,3 V |
|---|---|---|
| Para qué | H01: consola serie, primer arranque | H04, H05 y H07: pantalla y teclado |
| Flash (U4) | SST39SF010A | SST39VF010 |
| Entrada y salida | MC6850 (U10) | W65C22 (U9) y OLED (DS1) |
| Oscilador (X1) | 2 MHz → CPU a 500 kHz | 4 MHz → CPU a 1 MHz |
| Supervisores (U11 / U12) | MCP130-475 / MCP112-450 | MCP130-315 / MCP112-290 |
| R17–R24 | Montadas | Sin montar |

Hacen falta dos porque el MC6850 sólo funciona a 5 V y el SSD1306 admite como
mucho 3,3 V en sus señales. **Nunca se montan a la vez U9 y U10** (sus salidas de
interrupción chocarían) **ni DS1 a 5 V.**

Por lo mismo, los dos perfiles H03 quedan fuera: necesitan el ACIA y la pantalla
a la vez. La pantalla paralela se prueba con H04. **La variante SPI no tiene
placa todavía**; exigiría adaptar niveles.

## Componentes

| Ref. | Pieza | Función |
|---|---|---|
| U1 | W65C02S6TPG-14 | CPU |
| U2 | AS6C62256-55PCN | SRAM. A9–A14 a masa: sólo existen 512 B |
| U3 | FM16W08-SG (SOIC, con adaptador) | NVRAM F-RAM. A10–A12 a masa: 1 KiB |
| U4 | SST39VF010 / SST39SF010A, 70 ns, PLCC-32 en zócalo | ROM. La CPU ve 2 KiB |
| U5 | CD74AC139E | Toda la selección de direcciones |
| U6 | SN74HC10N | Escritura, lectura y señal «hay tecla» |
| U7 | SN74AC74N | Reloj en dos fases |
| U8 | CD74HC30E | Junta las 8 filas del teclado |
| U9 | W65C22S6TPG-14 | Teclado y temporizador antirrebote |
| U10 | MC6850P | Puerto serie (5 V) |
| U11, U12 | MCP130 (bondout D), MCP112, TO-92 | Reset y parada del reloj |
| DS1 | UG-2864HSWEG01, 0,96″, SSD1306 | Pantalla, bus paralelo 8080 |
| X1 | Oscilador CMOS de medio DIP | |
| S0–S63 | Pulsador + diodo Schottky (BAT85) | Matriz 8×8, cátodo hacia la columna |
| — | 100 nF junto a cada chip | |

Resistencias, condensadores y puentes: `make board`.

**Alimentación.** 3,3 V para todo y, aparte, **3,5–4,2 V para VBAT** del panel
(red `VOLED`): su bomba de carga no funciona con 3,3 V. Desde USB sirven dos
reguladores, de 3,3 y 4,0 V.

## Cómo se seleccionan los chips

| Dirección | Chip | Además responde en |
|---|---|---|
| `$0000–$01FF` | SRAM | `$0000–$3FFF`, repetida |
| `$4000–$4001` | ACIA | `$4000–$4FFF` |
| `$6000–$6001` | OLED | `$2000–$2FFF` y `$6000–$6FFF` |
| `$7000–$700F` | VIA | `$7000–$7FFF` |
| `$8000–$83FF` | F-RAM | `$8000–$BFFF` |
| `$F800–$FFFF` | ROM | `$C000–$FFFF` |

Un único 74AC139 basta. En las 65.536 direcciones nunca hay dos chips
hablando a la vez. El emulador rechaza las repeticiones; la placa no, así que un
programa nativo que escriba en `$2000` pintará basura en la pantalla.

Tres reglas decidieron el diseño:

- **La F-RAM exige que CE# suba y baje en cada acceso.** Un CE# fijo, normal en
  una SRAM, la haría fallar. Su mitad del 139 sólo se activa con PHI2 alto.
- **El VIA y el ACIA exigen lo contrario:** estar seleccionados antes de que PHI2
  suba. Usan la otra mitad, que no depende del reloj.
- **Los datos de la CPU desaparecen 10 ns después de que PHI2 baje**, y una puerta
  puede tardar más. U7 divide el reloj en cuatro cuartos: se escribe en el
  tercero y sobra el último entero.

## Apagado

U11 pone la CPU en reset al bajar de 3,0–3,15 V. U12 detiene el reloj, y con él
CE# de la F-RAM, a 2,83–2,97 V. La F-RAM trabaja hasta 2,7 V: entre los dos umbrales
deja de haber escrituras nuevas antes de que la memoria quede fuera de rango. Al
encender, el reloj arranca primero y el reset se mantiene al menos 150 ms.

Queda un caso: que U12 corte a mitad de un acceso. Puede dañar la fila de 8 bytes
en curso. Con la CPU en reset no debería ser la F-RAM, pero hay que comprobarlo.

## Márgenes a 3,3 V y 1 MHz

Peor caso de las hojas de datos, en ns. Para los 74HC, sin cifra a 3,3 V, se usa la
de 2 V, más lenta.

| Límite | Hay | Hace falta |
|---|---:|---:|
| Acceso de F-RAM y flash | 471 | 70 |
| F-RAM: precarga | 490 | 60 |
| F-RAM: dato antes de fin de escritura | 210 | 30 |
| **F-RAM: sin pulso falso al cambiar la dirección** | **0,5** | 0 |
| OLED: pulso de escritura | 130 | 60 |
| OLED: dato tras la escritura | 140 | 7 |
| VIA: selección antes de PHI2 | 446 | 10 |
| Teclado: subida de una fila | 4.000 | 1.204 |

El de 0,5 ns es el único ajustado. Compara el 139 más lento con el más rápido, que
aquí son el mismo chip, y no incluye el desfase entre las dos salidas de U7. Es
**lo primero que hay que ver con el osciloscopio**: CE# de U3 debe bajar una sola
vez por acceso.

No pude descargar la hoja de la AS6C62256; el patillaje es el de la HM62256B,
compatible. Hay que comprobar sus tiempos a 3,3 V. En el montaje de 5 V, las
R17–R24 suben el nivel alto del 6850 (2,4 V garantizados) al que pide la CPU
(3,5 V); por eso va a 500 kHz.

## Grabar

```sh
make flash        # build/atom-flash.bin, 8 KiB
```

Se graba desde la dirección 0 con un programador externo. JP1 y JP2 eligen perfil:

| JP1 | JP2 | Arranca |
|---|---|---|
| — | — | H01 consola |
| Puesto | — | H04 escritorio |
| — | Puesto | H05 aplicaciones |
| Puesto | Puesto | [H07 bajo consumo](power.md) |

La F-RAM se conserva al cambiar: H04, H05 y H07 leen la nota A de H01.

## Puesta en marcha

Cada paso sólo tiene sentido si el anterior ha salido bien.

1. **Sin chips:** tensiones en cada zócalo; ningún corto entre VDD, VOLED y masa.
2. **U7, U11, U12 y X1:** PHI2 a la mitad del ciclo y `QUARTER` adelantada un
   cuarto. Bajar la alimentación despacio y anotar a qué tensión cae cada
   supervisor: primero U11, después U12.
3. **CPU con `$EA` (NOP) fijado por resistencias en D0–D7**, sin memorias: A0–A15
   deben contar.
4. **Montaje de 5 V, H01.** Terminal a **31.250 baudios** 8N1 (PHI2 entre 16), con
   adaptador USB tolerante a 5 V. Debe salir el indicador. Probar `?`, editar,
   `s`, apagar, encender y `r`. Pegar texto rápido pierde letras: el 6850 guarda
   sólo un byte y H01 no controla el flujo. Medir con qué pausa deja de ocurrir.
5. **WAI:** en espera, RDY debe estar bajo; una tecla lo sube sin que aparezca
   una lectura del vector `$FFFE`.
6. **Montaje de 3,3 V, H04:** CE# de U3 con osciloscopio. Orientación de la
   pantalla: el texto se lee con el conector abajo o arriba; anotarlo.
7. **Teclado:** las 64 teclas, dos a la vez en la misma fila, en la misma columna
   y tres en esquina. Registrar rebotes: el firmware espera 10 ms.
8. **H05:** `primes.txt` y su versión nativa, comparando la foto con las capturas.

### Cortes reales

Un MOSFET corta la alimentación en un instante al azar mientras un equipo externo
pulsa «guardar» en bucle. Tras cada corte se lee la nota: debe ser la anterior o
la nueva, nunca otra cosa. Con **1.000 cortes sin ningún fallo** se puede afirmar,
al 95 %, que falla menos de un 0,3 %. Guardar la lista completa, también los
fallos.

## Mediciones

Una resistencia en serie por raíl (VDD y VOLED), leída con multímetro para el
reposo y osciloscopio para la actividad. Publicar equipo, tensión, temperatura,
hash de la ROM y datos crudos.

| Medida | Cómo |
|---|---|
| Reposo | Esperando tecla, 60 s, cada raíl por separado |
| Apagado automático | Lo mismo con H07 a partir de 40 s sin teclas. La diferencia con H05 es el ahorro |
| Actividad | Con `1[1]`, que mantiene la CPU ocupada 6,3 s |
| Latencia | De soltar la tecla (CA1 sube) a la última escritura de la OLED; el emulador da 10,5 ms, 10 de ellos de antirrebote |
| Frecuencia máxima | Subir X1 hasta que falle el paso 8; anotar el último valor bueno |
| Arranque | De la subida de RES# a la última escritura de la OLED |

**La pantalla dominará el consumo:** su hoja da 17–23 mA típicos por VBAT. H04 y
H05 nunca la apagan; [H07](power.md) sí, tras 33,6 s sin teclas. El reloj no se
para durante WAI, así que con la pantalla apagada el oscilador pasará a ser
probablemente el mayor gasto.

## Qué comprueba `tests/test_board.py`

Que cada chip tiene todos sus pines y cada red dos extremos y un solo emisor; las
65.536 direcciones en ambos montajes; un ciclo limpio de F-RAM por acceso; los
tamaños físicos de 512 B, 1 KiB y 2 KiB; que H01, H04, H05 y H07 arrancan, editan y
guardan por el cableado con los mismos píxeles y ciclos que en el emulador; y los
márgenes de la tabla. **No comprueba** ruido, trazado, consumo ni nada analógico.

## Hojas de datos

[W65C02S](https://eater.net/datasheets/w65c02s.pdf) ·
[W65C22](https://eater.net/datasheets/w65c22.pdf) ·
[FM16W08](https://www.infineon.com/assets/row/public/documents/10/49/infineon-fm16w08-64-kbit-8-k-8-wide-voltage-bytewide-f-ram-memory-datasheet-en.pdf) ·
[SST39VF010](https://ww1.microchip.com/downloads/en/DeviceDoc/20005023B.pdf) ·
[SST39SF010A](https://ww1.microchip.com/downloads/en/DeviceDoc/20005022C.pdf) ·
[CD74AC139](https://www.ti.com/lit/ds/symlink/cd74ac139.pdf) ·
[SN74AC74](https://www.ti.com/lit/ds/symlink/sn74ac74.pdf) ·
[SN74HC10](https://www.ti.com/lit/ds/symlink/sn74hc10.pdf) ·
[CD74HC30](https://www.ti.com/lit/ds/symlink/cd74hc30.pdf) ·
[SSD1306](https://academy.cba.mit.edu/classes/output_devices/OLED/SSD1306.pdf) ·
[UG-2864HSWEG01](https://cdn-shop.adafruit.com/datasheets/UG-2864HSWEG01.pdf) ·
[MCP130](https://ww1.microchip.com/downloads/en/DeviceDoc/11184d.pdf) ·
[MCP112](https://ww1.microchip.com/downloads/en/DeviceDoc/20001889F.pdf) ·
[MC6850](http://www.classiccmp.org/dunfield/r/6850.pdf)
