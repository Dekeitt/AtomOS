# H05 — ocho registros, ABI y programas en los mismos 2 KiB

Estado: comprobado en emulación lógica. La placa física (H02) sigue pendiente;
nada de lo que sigue es una medida de silicio, tiempo real o consumo.

| Recurso | H04 | H05 |
|---|---:|---:|
| ROM completa | 2.048 B | **2.048 B** |
| ROM ocupada | 1.742 B | 1.972 B (76 B libres) |
| SRAM mapeada | 512 B | 512 B |
| Página cero utilizada | 79 B | 112 B |
| Pila observada en el benchmark | 11 B | 13 B |
| NVRAM | 128 B | **1.024 B** |
| GDDRAM del SSD1306 | 1.024 B | 1.024 B |

El único recurso de hardware que crece es la NVRAM: ocho registros de 60 B con
dos copias cada uno. Teclado, pantalla y mapa de E/S son los de
[H04](desktop.md). Los binarios H01, H03 y H04 no cambian ni un byte.

SHA-256: `b364b336489b631f487528198263dba812037b0835b00a02a36b5daea824109b`.

| Inicio | Ejecutar |
|---|---|
| ![Inicio](captures/apps-home.png) | ![Primos menores de 50](captures/apps-run.png) |
| **Notas** | **Calculadora** |
| ![Notas](captures/apps-notes.png) | ![Calculadora](captures/apps-calculator.png) |

## Uso

La nota seleccionada está siempre en pantalla. Arriba a la derecha, su letra y
`+` (guardada) o `*` (con cambios).

- **Inicio:** `1`–`3` abren una aplicación; `A`–`H` seleccionan una nota.
  Cambiar de nota **guarda antes** la que tenga cambios.
- **1 NOTES:** escribir, Backspace, Del (vaciar), Enter (guardar).
- **2 RUN:** Enter ejecuta la nota, esté guardada o no.
- **3 CALCULATOR:** hexadecimal de 8 bits, `+ - * / <`. Ahora encadena:
  `1+2+3=` da `06`; en H04 el segundo operador descartaba el primer operando.
- Esc vuelve siempre a Inicio.

```sh
make apps                 # build/atom-apps.rom
make apps-run             # visor local (Tk)
python3 tools/record.py put build/apps-nvram.bin A programs/primes.txt
python3 tools/record.py put build/apps-nvram.bin B programs/tally.asm
python3 tools/record.py list build/apps-nvram.bin
python3 tools/run_desktop.py --apps --keys $'A2\r' --screen build/primes.png
```

El visor ejecuta la máquina por tramos: la ventana atiende al teclado y puede
cerrarse mientras un programa trabaja, y una tecla lo detiene. Con `--keys`,
cada tecla se pulsa cuando el sistema la espera; si un programa no termina en
50 millones de instrucciones (`--limit`), acaba con un error claro. En ambos
casos el fichero de NVRAM conserva todo lo que el firmware llegó a escribir.

## El lenguaje

Cada carácter es una instrucción sobre un acumulador de 8 bits.

| Símbolo | Operación |
|---|---|
| `0`–`9` | carga ese número |
| `$HH` | carga dos dígitos hexadecimales |
| `'C` | carga el código del carácter C |
| `A`–`Z` | carga la variable |
| `=A` | guarda en la variable |
| `+A` `-A` `*A` `/A` | opera con la variable, módulo 256 |
| `<A` | 1 si es menor que la variable, 0 si no |
| `+` `-` `<` sin variable | operan con 1: incrementar, decrementar, **negación lógica** |
| `[` … `]` | repite mientras el acumulador no sea cero; si es cero al entrar, lo salta |
| `.` / `!` / `"TEXTO"` | escribe en hexadecimal / como carácter / un texto |
| `?` | espera una tecla y carga su ASCII; Esc termina el programa |
| `@A`–`@H` | sigue en otra nota, conservando las variables |
| espacio | nada |

```text
9=N[N.-=N]                                         09 08 07 … 01
1=B9=N[A+B=CB=AC=BA." "N-=N]                       Fibonacci
$32=M2=N[N=D1[D-=DN/D*D=TN-T]D-<[N." "0]N+=N-M]    primos menores de 50, 47 B
1[?!1]                                             máquina de escribir
```

Los programas de H01 conservan su resultado si sólo usan sus símbolos y
espacios. Dos diferencias deliberadas: un carácter desconocido, que antes se
ignoraba, ahora es un error; y una letra tras `+` o `-` es su operando.

### Límites y errores

La salida muestra `ERR`, la causa y la posición (hexadecimal, desde 0). Si
falla una nota encadenada, queda seleccionada la culpable; si todo va bien, se
vuelve a la inicial.

| Código | Causa |
|---|---|
| `S` | símbolo desconocido, operando ausente o corchetes sin pareja |
| `Z` | división por cero |
| `T` | 65.536 instrucciones sin leer una tecla (la posición no es significativa) |

El programa sólo puede escribir en sus 26 variables y en la salida. Una tecla
mantenida detiene un programa largo: se comprueba cada 256 instrucciones, sin
interrupción periódica. En el modelo, a 1 MHz, `1[1]` agota el límite en 6,3 s
y `1[@A]`, que se encadena a sí mismo, en 11 s. Dos notas que se llamen una a
otra redibujan cada vez y tardan unos dos minutos.

La salida son 64 celdas; al llenarse se borra y continúa desde el principio. Un
error necesita ocho: si no caben, se borra antes para mostrarlo entero. Al
saltar un bloque, los corchetes de `"TEXTO"` y `'C` no cuentan.

## Registros

Registro *n* en `$8000 + 128·n`, con dos copias de 64 B en el formato de
[H01](architecture.md): marca `$A5`, generación, longitud, XOR y datos. Se
invalida la copia antigua, se escribe entera y se publica al final:
longitud + 5 escrituras. La nota A **es** la nota de H01–H04, así que una
imagen anterior se abre tal cual, y H04 lee la nota A de H05. Entre dos copias
válidas gana la segunda sólo si su generación va de 1 a 127 por delante; la ROM,
H04 y `record.py` aplican la misma regla.

Las garantías y sus límites son los de H01: escritura de byte atómica y
duradera. Se prueban los 66 puntos de corte de un registro de 60 B, con el
registro vacío y con cada una de las copias en vigor, al guardar y al cambiar
de nota, comprobando también que los registros vecinos no cambian.

## Aplicaciones

**Integradas.** Una palabra en la tabla `apps` apunta a tres textos (título y
dos ayudas) seguidos del código. El último carácter de cada texto lleva el bit
7, sin terminadores ni longitudes. El menú de Inicio se dibuja desde la tabla.

**Cargables.** Un registro que empieza por `$D8` (`CLD`) es código máquina de
hasta 60 B. Al seleccionarlo ya está en su sitio, `$0008`: se ejecuta en el
propio buffer de la nota, sin copia ni RAM extra, y vuelve con `RTS`. Recibe `ACC` y
`VARS` a cero, o como los dejó la nota que lo encadenó. Ningún
texto puede confundirse con un programa, porque el teclado no produce códigos
por encima de `$5F`. El editor no permite modificarlo, sólo vaciarlo con Del.

[`programs/tally.asm`](../programs/tally.asm) es una aplicación independiente
de 38 B que sólo usa la ABI: un contador que guarda su valor dentro de sí
mismo, con la misma protección ante cortes que una nota.
[`programs/launcher.asm`](../programs/launcher.asm), de 23 B, arranca otra nota.

> **No hay aislamiento.** El W65C02 no lo ofrece. Un programa nativo puede
> escribir en cualquier dirección, incluida toda la NVRAM, o no volver nunca.
> Los límites de memoria e instrucciones sólo rigen para el intérprete.

### ABI v1

Direcciones fijas junto a los vectores: no cambian aunque crezca la ROM. A es
entrada y salida; A, X, Y y los indicadores se destruyen. Llamar con `JSR`, en
modo binario y con las interrupciones enmascaradas, como se recibe el control.
Cada llamada usa como máximo 12 B de pila además de su dirección de retorno;
el programa dispone de unos 200. `LEN`, `NOTE`, `ACC`, `RIGHT` y `VARS` no cambian,
salvo con `ABI_CHAIN`.

| Dirección | Nombre | Función |
|---|---|---|
| `$FFE5` | `ABI_KEY` | espera una tecla: A = ASCII |
| `$FFE8` | `ABI_OUT` | dibuja A en la celda `OUTPOS` y avanza |
| `$FFEB` | `ABI_HEX` | dibuja A con dos dígitos |
| `$FFEE` | `ABI_CLEAR` | borra la salida; `OUTPOS` = 0 |
| `$FFF1` | `ABI_SAVE` | guarda `LEN` bytes de `NOTE` en este registro |
| `$FFF4` | `ABI_CHAIN` | A = registro 0–7: lo ejecuta en lugar de este. **No vuelve** |
| `$FFF7` | `ABI_ARITH` | `ACC` op `RIGHT`, A = `+ - * / <`; C=0 resultado, C=1 error |

Memoria pública: `LEN` `$06`, `NOTE` `$08`–`$43`, `OUTPOS` `$44` (0–63),
`ACC` `$4C`, `RIGHT` `$4D` y `VARS` `$56`–`$6F`, 26 B libres para el programa.
Un cambio hecho por el programa en su propio registro no se marca con `*`:
debe llamar a `ABI_SAVE` para conservarlo.

`ABI_CHAIN` sustituye a `ABI_SELECT`, que cargaba otra nota y volvía a un código
ya sobrescrito: no tenía ningún uso válido. Ahora la llamada descarta la pila y
ejecuta la nota, sea texto o código máquina; es lo mismo que hace `@N`. Al
terminar la última, el control vuelve a RUN y a la nota inicial. Da igual entrar
con `JMP` o `JSR`. Guarda antes la nota si está marcada con `*`. Un valor de A
fuera de 0–7 no se comprueba.

## Medidas

```sh
make bench-apps           # esta tabla
make sizemap              # bytes por rutina
```

Instrucciones / bytes enviados a la pantalla:

| Operación | H04 | H05 |
|---|---:|---:|
| Arranque en frío | 8.816 / 1.220 | 9.109 / 1.040 |
| Abrir notas | 8.557 / 1.212 | 6.250 / 648 |
| Volver a Inicio | 8.832 / 1.220 | 7.718 / 648 |
| Abrir programa | 9.512 / 1.240 | 6.582 / 648 |
| Abrir calculadora | 9.784 / 1.268 | 9.075 / 932 |
| Primer carácter (cambia el indicador) | 348 / 8 | 425 / 12 |
| Carácter siguiente | 285 / 4 | 288 / 4 |
| Guardar 10 B | 438 / 4 | 502 / 8 |
| Ejecutar `9+.0-.7.+.` | 2.428 / 288 | 2.591 / 288 |
| Un dígito en la calculadora | 1.239 / 48 | 410 / 8 |

Cambiar de vista envía cerca de la mitad porque la nota no se redibuja y cada
fila se escribe una sola vez, texto y relleno, en lugar de borrar y dibujar.
**Empeoran** el arranque (un 3 % más de instrucciones), el guardado y el
primer carácter: se prefirió reutilizar rutinas a añadir casos especiales.

### Intérprete frente a código nativo

Los primos menores de 50, con el mismo algoritmo y los mismos píxeles:

| | Bytes guardados | Instrucciones | Ciclos activos |
|---|---:|---:|---:|
| Interpretado, `primes.txt` | 47 | 612.729 | 1.901.020 |
| Nativo, `primes.asm` | 46 | 18.058 | 51.142 |

El intérprete **no ahorra espacio** aquí y cuesta unas 37 veces más ciclos. Lo
que aporta es poder escribir programas con el propio teclado y que un error no
bloquee la máquina.

### De dónde salieron los bytes

- Calculadora sin textos: de 356 a 296 B, 139 de ellos (aritmética y
  conversión hexadecimal) compartidos con el intérprete o la ABI.
- La cabecera del registro ocupa en RAM el mismo orden que en NVRAM: cargar y
  guardar son copias directas, y validar es comprobar que el XOR total es cero.
- El lenguaje reutiliza los operadores: `<` sin operando evita un símbolo de
  negación, y todos los no reconocidos acaban en la misma rutina aritmética.

### Aritmética

Ciclos de `ABI_ARITH`, con los 65.536 pares de operandos comprobados:

| Algoritmo | Bytes extra | Mínimo | Media | Máximo |
|---|---:|---:|---:|---:|
| Multiplicar sumando (antes) | — | 30 | 1.303 | 2.578 |
| **Multiplicar por bits (ahora)** | +7 | 151 | 167 | 183 |
| **Dividir restando (se mantiene)** | — | 45 | 66 | 2.085 |
| Dividir por bits (descartado) | +16 | 203 | 208 | 259 |

Dividir por bits sólo mejora el peor caso y triplica la media. También se
descartó dar a la calculadora su propia lista de operadores: reconocerlos con
la rutina aritmética cuesta como mucho 2.085 ciclos por pulsación, que ya dura
más de 20.000, y ahorra bytes.

## Pruebas

47 nuevas, 76 en total. Las del sistema se ejecutan contra el código máquina. El texto en pantalla se
comprueba leyendo los píxeles de la GDDRAM. El visor se prueba con el comando documentado, con programas que no
terminan y, si hay pantalla, con una ventana Tk real. `make test`.
