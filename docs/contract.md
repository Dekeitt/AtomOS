# Contrato de escritorio mínimo — propuesta

Para decir que un escritorio es «el más pequeño» hay que fijar antes qué debe
hacer. Esta es la propuesta de AtomOS, **sin acordar con nadie externo**. Está
escrita a partir de lo que AtomOS ya hace, así que le favorece: antes de usarla
para una candidatura debe revisarla alguien ajeno.

## Qué debe hacer

| # | Un sistema cumple si… |
|---|---|
| 1 | Arranca solo desde su imagen, con el almacén de datos vacío |
| 2 | Muestra al menos tres aplicaciones en una pantalla gráfica y permite volver al inicio con el teclado |
| 3 | Edita un texto de 60 caracteres, con borrado |
| 4 | Lo conserva sin alimentación. Un corte en cualquier escritura deja el texto anterior o el nuevo, nunca otro |
| 5 | Calcula suma, resta, multiplicación y división de 8 bits, y avisa al dividir por cero |
| 6 | Ejecuta un programa que el usuario ha escrito en la propia máquina |
| 7 | En reposo trabaja menos del 0,1 % del tiempo |

[`tests/test_contract.py`](../tests/test_contract.py) lo comprueba **desde fuera**:
teclas, píxeles e interruptor de corriente, sin mirar direcciones ni registros
del sistema. H04, H05 y H07 lo cumplen en emulación.

## Qué se cuenta

- La **imagen completa**, con relleno, y también todo firmware que necesite: BIOS,
  ROM del ordenador, cargador, controlador programable de teclado o terminal.
- Aparte: RAM instalada y usada, memoria de vídeo y almacén de datos.
- Se publican fuentes, forma de construirla y SHA-256.

## Qué no exige

Ventanas, ratón, color, ficheros con nombre ni multitarea. dekeOS, GEOS y ZX Desk
ofrecen varias de esas cosas: cumplir este contrato en menos bytes no hace a
AtomOS equivalente a ellos. Un título honesto tendría que decirlo: «el menor
escritorio **de aplicaciones a pantalla completa**».
