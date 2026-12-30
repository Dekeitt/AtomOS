# AtomOS

**Un sistema operativo experimental autónomo para una CPU de 8 bits, construido desde cero.**

Heredero de la filosofía de [NanoOS](https://github.com/Dekeitt/nano-os) y
[dekeOS](https://github.com/Dekeitt/DekeOS), no de su código. El objetivo es
minimizar ROM, RAM, instrucciones, dispositivos y consumo **sin ocultar el
coste de las funciones en firmware externo**.

## Hito 07 — la pantalla se apaga sola, en los mismos **2 KiB**

- Tras 33,6 s sin teclas **guarda la nota y apaga la pantalla**, lo que más
  consume según las hojas de datos. Con ella apagada, la CPU no ejecuta nada.
- **Cada escritura en NVRAM se comprueba.** Si falla, se ve (`X`), la nota no se
  pierde de la RAM y la copia anterior queda intacta.
- 2.039 B ocupados. Mismas ABI, notas y programas que H05. 166 tests.

```sh
make lowpower test bench-power
make lowpower-run
```

Sólo en emulación: el ahorro en miliamperios está sin medir.
[Uso, medidas y límites](docs/power.md).

## Hito 05 — ocho notas, programas y ABI en los mismos **2 KiB**

![Primos menores de 50 calculados por un programa de 47 caracteres](docs/captures/apps-run.png)

- **Ocho notas** de 60 B, cada una con guardado protegido ante cortes.
- **Lenguaje con bucles, condiciones, variables, teclado y errores**, que se
  escribe en la propia máquina. El de la captura calcula primos en 47 caracteres.
- **Programas nativos** de hasta 60 B que se cargan desde una nota y usan una
  ABI de siete llamadas en direcciones fijas. Sin aislamiento.
- Cambiar de vista envía la mitad de datos a la pantalla.

| Métrica H05 | Resultado |
|---|---:|
| ROM completa / ocupada | **2.048 B** / 1.972 B |
| SRAM mapeada / página cero usada | 512 B / 112 B |
| NVRAM / GDDRAM separadas | 1.024 B / 1.024 B |
| Verificación local acumulada | 85 tests |

```sh
make apps test demo-apps
make apps-run
```

Sólo en emulación: la placa física (H02) sigue pendiente.
[Uso, lenguaje, ABI, formato y medidas](docs/apps.md).

## Hito 04 — escritorio autónomo de **2 KiB de ROM**

Ya funciona en el modelo de hardware de 8 bits sin ninguna entrada UART.
El W65C02 ejecuta un escritorio por vistas a pantalla completa con notas,
calculadora hexadecimal y ejecución de programas. El teclado es una
matriz pasiva de 64 teclas leída por la propia CPU mediante W65C22.

| Inicio | Calculadora |
|---|---|
| ![Inicio](docs/captures/desktop-home.png) | ![Calculadora](docs/captures/desktop-calc.png) |
| **Notas** | **Intérprete** |
| ![Notas](docs/captures/desktop-notes.png) | ![Programa](docs/captures/desktop-program.png) |

Estas capturas son píxeles de la GDDRAM generados por el código máquina.
No hay renderizador de UI en el anfitrión.

| Métrica H04 | Resultado |
|---|---:|
| ROM completa | **2.048 B** |
| ROM ocupada | 1.742 B |
| Relleno disponible | 306 B |
| SRAM física mapeada / página cero usada | 512 B / 79 B |
| Pila máxima observada | 11 B |
| NVRAM / GDDRAM separadas | 128 B / 1.024 B |
| Arranque frío | 8.816 instrucciones / 26.148 ciclos activos |
| Reposo lógico | 0 instrucciones, ningún tick |
| Verificación local acumulada | 29 tests |

```sh
make desktop test demo-desktop
make desktop-run
```

El visor local usa Tkinter para mostrar los píxeles, no para implementar
el escritorio; el modo headless está probado, la ventana Tk no se ha
ensayado en entorno gráfico. Teclas 1/2/3 abren apps, Esc regresa a inicio.
No se necesita UART ni firmware de teclado auxiliar. El hardware real
sigue pendiente: no se afirma consumo medido ni récord mundial.

[Arquitectura de escritorio, matriz, métricas y uso](docs/desktop.md).

## Hito 03 — primera interfaz en **1 KiB de ROM**

El perfil visual dibuja directamente en un controlador SSD1306 de
128 × 64, sin framebuffer en la SRAM de la CPU. El perfil serie H01
conserva su SHA-256 exactamente. H02 (placa física) sigue pendiente;
H03 se adelantó como implementación en emulación.

![Captura real de la GDDRAM del perfil OLED, ampliada 4x](docs/captures/atom-oled.png)

Captura generada por el código máquina de AtomOS: se editó y guardó
el programa `9+.0-.7.+.`, que imprime `0AFF0708`. No es una maqueta
ni un renderizado de texto en el anfitrión; los píxeles salen de las
escrituras del invitado en GDDRAM.

| Perfil | ROM completa | Bytes usados | SRAM | VRAM de pantalla |
|---|---:|---:|---:|---:|
| Serie (H01) | 512 B | 498 B | 512 B | 0 B |
| OLED paralelo | **1.024 B** | 1.012 B | 512 B | 1.024 B |
| OLED SPI | 2.048 B | 1.077 B | 512 B | 1.024 B |

Los dos perfiles OLED muestran nota, menú e intérprete, y conservan la
consola serie para entrada y salida. Cada edición o borrado de un carácter
escribe exactamente 4 bytes de GDDRAM. Los 20 tests locales incluyen
equivalencia de píxeles entre ambos buses y el binario H01 inalterado.

```sh
make oled oled-spi test demo
printf 'e9+.0-.7.+.\nxs' | python3 tools/run.py --rom build/atom-oled.rom --nvram build/oled.bin --screen build/oled.png
```

`build/oled.png` es la captura de la sesión a su salida; `make demo`
también genera `build/atom-screen.png` y la comparación reproducible.
Usar `--rom build/atom-oled-spi.rom` para el perfil SPI. En el modelo
actual la entrada sigue llegando por UART, no por teclado autónomo.
No hay compositor, ventanas solapadas o multitarea.

[Arquitectura de pantalla y bus A/B](docs/oled.md).

## Hito 01 — ROM de 512 bytes (perfil serie intacto)

| Medición | Resultado en el modelo W65C02 |
|---|---:|
| Imagen ROM completa, incluidos vectores | **512 B** |
| Bytes ocupados (código, datos, vectores) | **498 B** |
| Relleno de la imagen | 14 B |
| RAM direccionable de la placa | **512 B** |
| Estado y buffer de nota en página cero | 68 B |
| Pila máxima observada en el benchmark | 5 B |
| NVRAM direccionable | 128 B |
| Arranque en frío hasta espera de entrada | 66 instrucciones / 223 ciclos de CPU modelados |
| Guardar nota de 60 B | 625 instrucciones / 1.911 ciclos / 65 escrituras |
| Reposo lógico sin entrada | 0 instrucciones |

No requiere BIOS, cargador, intérprete externo ni sistema operativo invitado.
El código máquina se ejecuta en el lugar desde ROM. La CPU es emulada por
py65; **no se ha probado aún en silicio real**. Los tiempos no son medidas de
hardware y no incluyen transmisión UART, reset eléctrico ni espera de
periféricos. La terminal serie es externa; H01 no tiene gráficos. El perfil OLED separado sí tiene una interfaz visual básica.

### Qué hace

- Consola interactiva de un carácter, con ayuda.
- Editor de una nota ASCII de hasta 60 bytes (borrado, capacidad acotada).
- Lectura y guardado explícito en NVRAM.
- Recuperación de la nota tras reset: dos registros alternos y publicación
  del nuevo registro al final.
- Intérprete lineal integrado con acumulador de 8 bits, capaz de producir
  resultados y salida serie; no es una VM general ni ejecuta binarios externos.
- Espera de eventos con WAI, sin heartbeat, scheduler periódico ni heap.

El guardado transaccional se prueba en cada posición de escritura, incluso
antes de la primera escritura y al finalizar el commit, tanto en NVRAM
virgen como cuando ya hay dos generaciones. Garantía limitada al contrato
de escrituras individuales atómicas y duraderas especificado en la
[arquitectura](docs/architecture.md).

## Compilar y probar

Python 3 en el anfitrión; py65 1.2.0 es herramienta de ensamblado y emulación,
**no una dependencia del binario invitado**.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make build test bench
make run
```

En Windows se puede usar WSL para la consola interactiva. El ROM plano sale
en `build/atom.rom` y las direcciones en `build/symbols.json`.

| Tecla | Acción |
|---|---|
| `?` | Ayuda |
| `e` | Reemplazar nota, terminar con Enter |
| Backspace / Delete | Borrar el último carácter durante edición |
| `r` | Leer nota |
| `s` | Guardar nota |
| `x` | Interpretar la nota como programa |
| Ctrl+C / Ctrl+D | Salir del emulador (no del firmware) |

No hace falta Enter después de los comandos de un carácter. Los símbolos
del lenguaje de programas son:

| Símbolo | Operación |
|---|---|
| 0–9 | Carga ese número en el acumulador |
| + / - | Incrementa / decrementa con wrap de 8 bits |
| . | Imprime el acumulador en dos dígitos hexadecimales |
| ! | Emite el acumulador como byte por UART |
| Otro | Ignorado |

Ejemplo: escribir `e9+.0-.`, Enter, después `x` da `0AFF`.
Para guardar, `s`. El intérprete no proporciona saltos, pila de operandos,
seguridad de aplicaciones ni Turing-completitud. Tiene un límite intrínseco
de 60 instrucciones de entrada. Todo el estado de trabajo reside en RAM.

```sh
printf 'e9+.0-.\nxsr' | python3 tools/run.py --nvram build/demo.bin
printf 'r' | python3 tools/run.py --nvram build/demo.bin
```

## Documentación

- [Arquitectura y mapa de memoria (H01)](docs/architecture.md)
- [Interfaz OLED, medidas y contrato de placa (H03)](docs/oled.md)
- [Escritorio autónomo, teclado y calculadora (H04)](docs/desktop.md)
- [Aplicaciones, ABI y lenguaje (H05)](docs/apps.md)
- [Bajo consumo y escrituras comprobadas (H07)](docs/power.md)
- [Verificación sin placa: cobertura de las ROM y límites](docs/verification.md)
- [Contrato de escritorio mínimo, propuesta](docs/contract.md)
- [Placa: esquema, montaje y mediciones (H02, sin construir)](docs/board.md)
- [Benchmark reproducible y límites](docs/measurements.md)
- [Comparación de tamaños con otros sistemas (H06, primera parte)](docs/comparison.md)
- [Hoja de ruta y criterios del récord](docs/roadmap.md)
- [Código nativo](src/atom.asm)
- [Pruebas end-to-end en máquina virtual](tests/test_atom.py)

## Qué no afirmamos

No afirmamos que AtomOS ya sea el sistema operativo más pequeño del mundo:
existen monitores, Forths y sistemas de sector de arranque aún menores o con
funciones diferentes. La [comparación medida](docs/comparison.md) lo confirma:
WozMon (254 B) y milliForth (330 B) ocupan menos que H01, y milliForth-6502
(584 B) menos que H05. H01 es una base para medir y evolucionar, no todavía
un escritorio completo. Sin aislamiento ni sistema de archivos general. H03 tiene un controlador gráfico mínimo. H04 ya tiene un escritorio
modal de 2 KiB verificado en emulación, sin ventanas solapadas, multitarea
ni aislamiento. Faltan la placa real, medir consumo y latencia, y una revisión externa.
La licencia queda pendiente de elección.
