# Verificación sin placa

La compra y el montaje quedan para el final. Hasta entonces, esto es lo que se
puede comprobar en emulación y lo que no.

## Qué parte de cada ROM ejercitan las pruebas

`make coverage` ejecuta las pruebas y anota cada byte leído y cada sentido de cada
salto. Falla si queda algo sin usar que no tenga explicación.

| Perfil | Bytes usados antes | Ahora | Saltos en ambos sentidos, antes | Ahora |
|---|---:|---:|---:|---:|
| H01 consola | 490 de 498 | 494 | 30 de 34 | 34 de 34 |
| H03 paralelo | 879 de 1.012 | 1.008 | 29 de 45 | 47 de 47 |
| H03 SPI | 907 de 1.077 | 1.073 | 28 de 46 | 50 de 50 |
| H04 escritorio | 1.700 de 1.742 | 1.736 | 60 de 76 | 75 de 77 |
| H05 aplicaciones | 1.952 de 1.972 | 1.965 | 101 de 108 | 106 de 108 |
| H07 bajo consumo | 2.020 de 2.039 | 2.032 | 112 de 118 | 116 de 118 |

El total de saltos sube porque cuenta los ejecutados alguna vez. **Las pruebas
nuevas no encontraron errores en ninguna ROM**: faltaba comprobarlo.

Lo que sigue sin usarse:

- **Vectores de NMI e IRQ** (4 B en cada ROM). Nada los provoca; los dos reinician.
- **Repetición del antirrebote** (1 B): protege de un despertar que no debería darse.
- **H04, códigos de control** (1 B): ninguna tecla envía los que descarta.
- **H05 y H07, texto que cruza una página** (2 B): ninguno cruza en su sitio actual.
  Quitar esa protección ahorraría 4 B, a cambio de que un texto movido pudiera
  verse mal.

Ejecutar una instrucción no es comprobar lo que hace: la cobertura señala huecos,
no demuestra que no haya errores.

## Otros sistemas, arrancados

`tools/boot_others.py` usa las imágenes medidas en la
[comparación](comparison.md): QEMU para los sectores de arranque, sin red y con un
disco desechable, y el modelo de CPU de este proyecto para WozMon.

## Lo que ningún emulador de aquí dice

- Consumo, niveles, ruido, temporización real y duración de la NVRAM.
- Todas las ROM se han ejecutado con **un solo emulador de CPU**, py65. Un error
  suyo en una instrucción que usemos pasaría inadvertido. Repetir las pruebas en
  otro emulador independiente está pendiente.
- El visor en un escritorio real: sólo se ha probado en una pantalla virtual.
