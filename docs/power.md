# H07 — AtomOS Ultra Low Power

Estado: comprobado en emulación lógica. **No hay ninguna medida de corriente**:
eso exige la placa ([H02](board.md)).

H07 es H05 con tres cambios, en los mismos 2 KiB. H05 queda congelado para poder
medir la diferencia en la misma placa.

| | H05 | H07 |
|---|---:|---:|
| ROM ocupada | 1.972 B | 2.039 B (9 B libres) |
| Página cero | 112 B | 114 B |
| SRAM, NVRAM, pantalla, ABI v1, lenguaje y formato | — | Iguales |

SHA-256: `26d4d3931f64740f91464ceca1486acc155e0518ce8906331f1ad79456b36bf5`.

```sh
make lowpower             # build/atom-lowpower.rom
make lowpower-run         # visor local: se apaga a los 33 s sin tocar nada
make bench-power          # las medidas de esta página
```

## Qué cambia al usarlo

**La pantalla se apaga sola** tras 33,6 s sin teclas a 1 MHz, también si un
programa espera una (`?` o `ABI_KEY`). Una tecla cualquiera la enciende al
pulsarla y **no hace nada más**: no se escribe ni se ejecuta. El contenido sigue
donde estaba. No se apaga mientras un programa trabaja ni con una tecla mantenida.

**Antes de apagarse, guarda** la nota con cambios. Quitar la alimentación con la
pantalla apagada no pierde trabajo. También significa que un borrado con Del se
guarda si se abandona la máquina: la versión anterior queda en la otra copia,
pero no hay forma de recuperarla desde el teclado.

**Un guardado que falla se ve.** Hasta H05, `+` aparecía aunque la NVRAM no
hubiera aceptado los datos. Ahora cada byte se relee al escribirlo:

| Marca | Significa |
|---|---|
| `+` | guardada y comprobada |
| `*` | con cambios |
| `X` | no se pudo guardar. La nota sigue en RAM y la copia anterior, intacta |

Con `X`, Enter lo reintenta sobre la misma copia, nunca sobre la buena. Cambiar
de nota o encadenar con `@` no avanza hasta que se guarde, para no perderla. El
límite: si se apaga la máquina con `X`, se pierde lo que no se guardó. H01–H05 no
hacen esta comprobación.

## Cómo funciona

- Con la pantalla encendida, el temporizador del W65C22 despierta a la CPU cada
  65 ms para descontar. Al llegar a 512, `AE 8D 10`: pantalla y bomba de carga
  apagadas.
- Apagada, no queda ningún temporizador en marcha. La CPU está en WAI hasta CA1.
- Al despertar se reenvían los 25 bytes de configuración y `8D 14 AF`. Así se
  recupera también de un registro alterado por ruido, no de una GDDRAM borrada.
  En ese caso, volver a Inicio redibuja todo salvo la nota, y elegir otra la redibuja.

Según la [hoja del SSD1306](https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf),
`AE` es su modo de reposo y la bomba se habilita antes de `AF`.

## Medidas en el modelo, a 1 MHz

| Ciclos activos | H05 | H07 |
|---|---:|---:|
| Arranque en frío | 28.569 | 28.508 |
| Abrir notas | 19.665 | 19.629 |
| Primer carácter | 1.319 | 1.389 |
| Carácter siguiente | 862 | 980 |
| Guardar 2 B | 1.347 | 1.524 |
| Volver a Inicio | 24.326 | 24.331 |
| Tecla que enciende la pantalla | — | 819 |

| Un minuto escribiendo y después | Pantalla encendida, H05 | H07 | CPU activa, H05 | H07 |
|---|---:|---:|---:|---:|
| 1 min quieto | 120 s | 92,5 s (77 %) | 0,056 s | 0,136 s |
| 9 min quieto | 600 s | 92,5 s (15 %) | 0,056 s | 0,136 s |
| 59 min quieto | 3.600 s | 92,5 s (2,6 %) | 0,056 s | 0,136 s |

**La CPU trabaja más, no menos**: contar cuesta unos 54 ciclos cada 65 ms, un
0,083 % del tiempo, y sólo con la pantalla encendida. Se paga porque la pantalla
es, con diferencia, lo que más consume según las hojas de datos: su
[hoja](https://cdn-shop.adafruit.com/datasheets/UG-2864HSWEG01.pdf) da 17,3 mA
típicos por VBAT con la mitad de los píxeles encendidos y 1–5 µA en reposo por
VDD y VCC. No da el reposo por VBAT con la bomba interna: hay que medirlo.

## Qué no ahorra

- **El oscilador sigue en marcha** durante WAI. Con la pantalla apagada pasará a
  ser probablemente el mayor gasto; pararlo exige cambiar la placa, no la ROM.
- El contraste sigue en `$7F`. Bajarlo ahorraría, pero hay que ver el panel.
- Un programa nativo que no termina sigue exigiendo un reset.

## Pruebas

Las de comportamiento de H05 se repiten sobre esta ROM. Las propias cubren
el tiempo hasta apagarse, una tecla en cada fase del último disparo, rebotes,
cortes de alimentación en cada byte del guardado automático y NVRAM que ignora
escrituras en cada posición. Las pruebas detectaron los 18 errores introducidos a
propósito en la ROM.
