# H06 — comparación de tamaños

2026-12-30. Tamaños, dependencias y arranque en emulación. Consumo, latencia y
arranque real esperan a la placa ([H02](board.md)).

**Conclusión: AtomOS no tiene hoy ningún récord que pueda demostrar.** Es mayor
que otros sistemas como consola y como entorno programable. Como escritorio no
hemos encontrado uno menor, pero los que hemos encontrado hacen bastante más, y
no encontrar no es demostrar.

## Método

- **Imagen**: el fichero completo que se graba o arranca.
- **Ocupado**: la imagen menos el relleno. Los 6 B de vectores del 6502 y los
  2 B de firma del sector de arranque **cuentan**: sin ellos no arranca. En los
  sistemas ajenos el relleno se deduce de la racha de bytes iguales antes de la
  firma; en bootOS, milliForth y WozMon coincide con sus listados o fuentes.
- **Medido**: ensamblado aquí desde un commit fijado. El SHA-256 está en
  [`tools/compare.py`](../tools/compare.py), que falla si algo cambia.
- **Declarado**: cifra de sus autores, no comprobada. Nunca se mezcla con las
  medidas en la misma tabla.
- Los sistemas ajenos se han ensamblado y seis se han [arrancado](#arrancados-en-emulación).
  Las funciones que no aparecen ahí salen de su código y su documentación.

```sh
mkdir -p ../compare-src && cd ../compare-src
python3 ../AtomOS/tools/compare.py --clone-commands | sh
cd ../AtomOS && make compare SOURCES=../compare-src
```

Hacen falta `git`, `nasm`, `cc65` y GNU binutils para x86. Medido con NASM 2.16.01,
ca65 2.18 (paquete Ubuntu 2.19-1) y binutils 2.42. Se ejecutan sólo ensambladores
y enlazadores, no los Makefile de cada proyecto. En este repositorio no se copia
código ni binarios ajenos.

## 1. Monitor o consola

Contrato: arrancar solo y aceptar órdenes por teclado o terminal.

| Sistema | CPU | Imagen | Ocupado | Persistencia | Necesita fuera de su imagen |
|---|---|---:|---:|---|---|
| [WozMon](https://github.com/jefftranter/6502) | 6502 | 256 B | **254 B** | No | Pantalla y teclado del Apple 1 (sin firmware) |
| **AtomOS H01** | 65C02 | 512 B | **498 B** | Una nota de 60 B, a prueba de cortes en emulación | Terminal serie y NVRAM |
| [bootOS](https://github.com/nanochess/bootOS) | 8088 | 512 B | **500 B** | 32 ficheros de 512 B | BIOS de PC y disquete |
| [OSle](https://github.com/shikaan/osle) | x86 | 512 B | **512 B** | Ficheros | BIOS de PC y disco; utilidades aparte |

- **H01 no es el más pequeño**: WozMon ocupa la mitad, en la misma familia de CPU y
  también sin firmware. A cambio no edita texto ni guarda nada: examina, modifica
  y ejecuta memoria.
- bootOS ocupa 2 B más que H01 y hace más: ficheros con nombre y carga de
  programas. Pero llama a la BIOS para pantalla, teclado y disco. En un IBM PC
  5150 [esa ROM es de 8 KB](https://www.pcjs.org/machines/pcx86/ibm/5150/rom/),
  aunque bootOS sólo use una parte. H01 lleva dentro todos sus controladores.
- El terminal serie de H01 también es una dependencia con su propio firmware.

RAM: H01 tiene 512 B en total. WozMon usa 8 B de página cero y 128 B de buffer,
además de la pila. bootOS se reubica en 512 B, pide otros 768 B y carga cada
programa en 512 B más, sin contar la RAM de la BIOS. OSle coloca sus procesos a
partir de la dirección 128 KiB.

## 2. Entorno programable

Contrato: escribir un programa en la propia máquina y ejecutarlo.

| Sistema | CPU | Imagen | Ocupado | Lenguaje | Necesita fuera de su imagen |
|---|---|---:|---:|---|---|
| [milliForth](https://github.com/fuzzballcat/milliForth) | x86 | 512 B | **330 B** | Forth mínimo | BIOS de PC |
| [sectorforth](https://github.com/cesarblum/sectorforth) | 386 | 512 B | **512 B** | Forth mínimo | BIOS de PC |
| [sectorlisp](https://github.com/jart/sectorlisp) | 8086 | 512 B | **512 B** | LISP | BIOS de PC |
| [milliForth-6502](https://github.com/agsb/milliforth-6502) | 6502 | 584 B | **584 B** | Forth mínimo | Vectores, cargador y consola: usa el puerto de un emulador |
| **AtomOS H05** | 65C02 | 2.048 B | **1.972 B** | Bytecode de un carácter y código nativo | NVRAM |
| [2KSA](https://github.com/jefftranter/6502) | 6502 | 2.048 B | **2.048 B** | Ensamblador simbólico | Rutinas de consola de la ROM del KIM-1 |
| [Tiny BASIC](https://github.com/jefftranter/6502) | 6502 | 2.489 B | **2.489 B** | BASIC | Pantalla y teclado del Apple 1; vector de reset |
| [Apple 1 BASIC](https://github.com/jefftranter/6502) | 6502 | 4.096 B | **4.096 B** | BASIC | Pantalla y teclado del Apple 1; alguien que salte a él |
| [fig-FORTH](https://github.com/jefftranter/6502) | 6502 | 6.111 B | **6.111 B** | Forth completo | Rutinas de la ROM de OSI |

- **H05 tampoco es el más pequeño**: hay un Forth para 6502 en menos de un tercio.
  Además un Forth o un BASIC admiten programas mayores y más generales que
  nuestras notas de 60 B.
- H05 incluye en sus 1.972 B lo que los demás no llevan: controlador de pantalla
  gráfica, fuente, exploración del teclado y guardado protegido. De los otros
  ocho sólo fig-FORTH trae rutinas de disco.
- La cifra de milliForth coincide con la que publica el port 6502 (328 B, más los
  2 B de firma). Su README dice 336.
- La densidad de código de x86 y 6502 es distinta. Para comparar
  implementaciones hay que mirar dentro de la misma CPU.

RAM: H05 funciona con 512 B. sectorforth y milliForth reparten pilas y diccionario
por un segmento de 64 KiB, y sectorlisp pone la pila en 32 KiB. Es espacio
asignado, no un mínimo medido.

## 3. Escritorio

Contrato: varias aplicaciones en pantalla gráfica, con notas y sin ordenador anfitrión.

| Sistema | Tamaño | Origen | RAM | Ventanas y ratón |
|---|---:|---|---:|---|
| **AtomOS H04** | 1.742 B de 2.048 B | Medido | 512 B | **No** |
| **AtomOS H05** | 1.972 B de 2.048 B | Medido | 512 B | **No** |
| [dekeOS](https://github.com/Dekeitt/DekeOS) (`e3ffabe`) | 16.312 B | Declarado | 24 KiB | Sí |
| [GEOS](https://github.com/mist64/geos), sólo KERNAL (`617efdc`) | 20 KB | Declarado | 64 KB | Menús, diálogos y puntero |
| [ZX Desk](https://github.com/mindbox77/zxdesk) (`b1ec326`) | 21.929 B | Declarado: suma de sus dos regiones de código | 48 KB | Sí |

AtomOS cuenta aparte 1.024 B de GDDRAM en el SSD1306 y su NVRAM (128 B en H04,
1.024 B en H05).

- Es la única categoría en la que AtomOS sale menor, unas ocho veces frente al
  siguiente. **No es una comparación homogénea**: AtomOS muestra una aplicación a
  pantalla completa cada vez, sin ventanas, ratón ni ficheros con nombre.
- Las búsquedas de escritorios de menos de 4 KB para 6502, Z80, x86 y
  microcontroladores no dieron ninguno comparable. Hay menús y calculadoras sobre
  el mismo SSD1306, como [SCOTT](https://github.com/zooxo/scott), sin medir aquí.
- NanoOS (procesos, MMU y FAT) es otra categoría y no se compara.

## Arrancados en emulación

`python3 tools/boot_others.py`, con las mismas imágenes medidas (QEMU 8.2.2):

| Sistema | Lo que se ha visto |
|---|---|
| WozMon | Examina memoria, guarda un programa y lo ejecuta |
| bootOS | Guarda un programa con nombre, lo ejecuta y lo conserva tras reiniciar |
| OSle | Arranca su intérprete de órdenes. Con sólo su imagen no hay ficheros ni forma de crearlos desde él: vienen en utilidades aparte |
| sectorforth y milliForth | Definen dos palabras nuevas y las ejecutan |
| sectorlisp | Evalúa una expresión |

Los otros cinco de esta página siguen sólo ensamblados. QEMU no reproduce la
velocidad de un PC, así que aquí no se mide latencia.

## Qué se puede afirmar

| Afirmación | ¿Respaldada? |
|---|---|
| «El sistema operativo más pequeño del mundo» | **No.** WozMon, milliForth y milliForth-6502 ocupan menos |
| «La consola más pequeña» o «el entorno programable más pequeño» | **No** |
| «Notas, calculadora y programas, con pantalla, teclado y guardado, en 2 KiB de ROM y 512 B de RAM, sin BIOS» | **Sí, en emulación** |
| «El escritorio más pequeño» | **Todavía no.** Hay una [propuesta de contrato](contract.md); falta acordarla, buscar más y revisión externa |

## Límites y pendiente

- Lista de candidatos, no censo: puede faltar alguno menor.
- Sin medir: GEOS, ZX Desk, [Tali Forth 2](https://github.com/scotws/taliforth2),
  [Contiki](https://github.com/contiki-os/contiki),
  [romforth](https://github.com/romforth/romforth) (declara 859 B en
  6502) y la interfaz gráfica de
  [6502_Kernel](https://github.com/dasien/6502_kernel) (banco de 16 KB previsto en
  su diseño).
- Pico de RAM de los sistemas ajenos: sólo se recoge lo asignado en su código.
- Sin comparar: latencia, energía y arranque en hardware.
- Falta revisión externa, licencia y release etiquetada.
