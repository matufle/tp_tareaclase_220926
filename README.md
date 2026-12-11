# Sincronización de relojes con el algoritmo de Berkeley

Trabajo de **Sistemas Distribuidos** (ISI - UTN FRCU, 2026). Programas para sincronizar **3 computadoras**
con el algoritmo de Berkeley, usando como capa de comunicación la interfaz de **comunicación confiable
con sockets TCP** del TP de sockets (`comunicacion_confiable.py`, tomada sin cambios de
[tp_comunicacion_sockets](https://github.com/matufle/tp_comunicacion_sockets)).

| Computadora | Programa | Rol |
|---|---|---|
| PC1 | `coordinador.py` | Coordinador (maestro / demonio de tiempo). También tiene su propio reloj y participa del promedio |
| PC2 | `esclavo.py` | Esclavo |
| PC3 | `esclavo.py` | Esclavo |

## El algoritmo

A diferencia de Cristian o NTP, Berkeley no busca la hora "real" de un servidor de referencia. Hace que
las computadoras **se pongan de acuerdo entre sí** en una hora común: el promedio de sus relojes.

```
   PC1 (coordinador)                  PC2                    PC3
        |---- HORA? ------------------>|                      |
        |<--- 10:00:12.5 (RTT medido) -|                      |
        |---- HORA? ---------------------------------------->|
        |<--- 09:59:51.7 (RTT medido) -----------------------|
        |  diferencias: PC1 0 | PC2 +12,5 | PC3 -8,3          |
        |  promedio = (0 + 12,5 - 8,3) / 3 = +1,4 s           |
        |---- AJUSTAR -11,1 s -------->|                      |
        |---- AJUSTAR  +9,7 s -------------------------------->|
        |  PC1 se ajusta +1,4 s                               |
```

En cada ronda, el coordinador:

1. **Pide la hora** a cada esclavo y mide el tiempo de ida y vuelta (RTT). Estima la hora del esclavo
   en el momento de la respuesta como `hora_esclavo + RTT/2`, para compensar el viaje del mensaje.
2. Calcula la **diferencia** de cada reloj respecto del suyo (la propia es 0).
3. Calcula un **promedio tolerante a fallos**: descarta los relojes que se alejan de la mediana más que
   `--umbral` segundos, y las mediciones con RTT mayor a `--rtt-max`. Así un reloj roto no arrastra al resto.
4. Envía a cada nodo **cuánto tiene que corregir** (`promedio - su_diferencia`), no la hora correcta:
   como es una diferencia, el tiempo que tarda el mensaje en llegar no la afecta. El coordinador también
   se corrige.
5. Los relojes descartados **también reciben su corrección**: no participan del promedio, pero se arreglan.

### Detalles de implementación

- **Comunicación:** cada mensaje viaja con `ComunicacionConfiable`, sobre TCP con *framing* (4 bytes de
  largo + JSON) y ACK de aplicación. La respuesta del esclavo (su hora o el resultado del ajuste) viaja
  dentro del ACK, así que cada pedido es un *petición-respuesta* confiable. Si un esclavo se cae, el
  coordinador lo saca de esa ronda y se reconecta solo en la siguiente.
- **Relojes simulados (`reloj.py`):** si las tres "computadoras" corren en la misma PC o en Docker,
  comparten el reloj del sistema y no habría nada que sincronizar. Por eso cada nodo tiene un reloj
  propio que arranca con un **desfase** (segundos adelantado o atrasado) y avanza con una **deriva**
  (en ppm, como un oscilador de cuarzo real: +2000 ppm adelanta 2 ms por segundo). En 3 PCs reales se
  puede arrancar con desfase y deriva 0 y sincronizar las diferencias reales de sus relojes.
- **Nunca atrasar el reloj de golpe:** si la corrección es positiva, el reloj se adelanta. Si es negativa,
  en modo `gradual` (por defecto) el reloj **no vuelve hacia atrás**, porque eso rompería el orden de los
  eventos, los timestamps de archivos y los logs. En cambio, corre a mitad de velocidad hasta absorber la
  diferencia, como `adjtime()` en Unix. Si el atraso supera 60 s, salta, como hace NTP cuando la
  diferencia es enorme. Con `--modo-ajuste salto`, todas las correcciones se aplican de golpe.
- **Hora de sincronización:** mientras un reloj está frenando, informa al coordinador la hora a la que
  *va a llegar* (hora mostrada + atraso pendiente). Si informara la mostrada, el coordinador lo seguiría
  viendo adelantado, lo volvería a corregir y el promedio de todo el grupo se correría ronda a ronda. Este
  error apareció en la primera versión y está corregido.

## Cómo correrlo

Solo necesita **Python 3** (sin librerías externas). `graficar.py` usa matplotlib.

### Opción A: 3 computadoras reales (misma red)

```bash
# PC2
python3 esclavo.py --nombre PC2 --puerto 9000
# PC3
python3 esclavo.py --nombre PC3 --puerto 9000
# PC1 (coordinador): IP de PC2 e IP de PC3
python3 coordinador.py --nombre PC1 --esclavos 192.168.0.12:9000 192.168.0.13:9000 --rondas 10 --periodo 5
```

Para que se note la sincronización, se puede arrancar cada esclavo desfasado, por ejemplo
`--desfase 12.5 --deriva 2000` en PC2 y `--desfase -8.3 --deriva -1500` en PC3. En Windows, abrir el
puerto 9000 en el firewall de las PCs esclavas.

### Opción B: una sola PC con Docker (3 contenedores)

```bash
bash correr_escenario.sh 1     # relojes desfasados y con deriva
bash correr_escenario.sh 2     # PC3 con la hora mal por 1 hora
bash correr_escenario.sh 3     # PC3 se cae en medio de la sincronización y vuelve
python3 graficar.py pruebas/*.csv
```

La salida de cada escenario queda en `pruebas/<escenario>.txt`, las mediciones de cada ronda en `.csv`
y los gráficos en `.png`. En Windows se corre desde Git Bash o WSL.

### Opción C: una sola PC sin Docker (3 terminales)

```bash
python3 esclavo.py --nombre PC2 --puerto 9002 --desfase 12.5 --deriva 2000
python3 esclavo.py --nombre PC3 --puerto 9003 --desfase -8.3 --deriva -1500
python3 coordinador.py --nombre PC1 --esclavos 127.0.0.1:9002 127.0.0.1:9003 --deriva 300
```

### Parámetros del coordinador

| Parámetro | Por defecto | Qué hace |
|---|---|---|
| `--esclavos` | (obligatorio) | `host:puerto` de cada esclavo |
| `--rondas` / `--periodo` | 8 / 5 s | Cantidad de rondas y tiempo entre rondas |
| `--umbral` | 60 s | Distancia máxima a la mediana para entrar en el promedio |
| `--rtt-max` | 1 s | RTT máximo para aceptar una medición |
| `--desfase` / `--deriva` | 0 / 0 | Reloj simulado del coordinador (los esclavos tienen los mismos parámetros) |
| `--modo-ajuste` | `gradual` | `gradual` (nunca atrasa de golpe) o `salto` |
| `--csv` | - | Guarda las mediciones de cada ronda |

## Resultados

Ejecutado con Docker (3 contenedores en la red `berkeleynet`), 10 rondas cada 3 s. Relojes iniciales:
PC1 en hora con +300 ppm, PC2 +12,5 s con +2000 ppm, PC3 -8,3 s con -1500 ppm.

### Escenario 1: relojes desfasados y con deriva

![Escenario 1](pruebas/escenario1_normal.png)

| Ronda | Diferencia máxima entre relojes (antes de corregir) | PC1 vs. hora real | PC2 vs. hora real (lo que muestra) | PC3 vs. hora real |
|---|---|---|---|---|
| 1 | 20,80 s | 0,00 s | +12,50 s | -8,30 s |
| 2 | 10,4 ms | +1,40 s | +11,00 s (frenando) | +1,40 s |
| 5 | 10,6 ms | +1,40 s | +6,51 s (frenando) | +1,40 s |
| 10 | 10,3 ms | +1,41 s | +1,41 s | +1,40 s |

- En la **primera ronda**, la diferencia entre relojes pasó de 20,8 s a unos 10 ms. Ese resto es la deriva
  acumulada en los 3 s entre rondas: PC2 y PC3 se separan 3500 ppm × 3 s ≈ 10,5 ms. Por eso la
  sincronización tiene que repetirse periódicamente.
- PC3 (atrasado) **saltó hacia adelante**. PC2 (adelantado 11,1 s) **no volvió atrás**: frenó a mitad
  de velocidad, 1,5 s por ronda, y alcanzó al grupo en la ronda 9.
- El grupo quedó **1,4 s adelantado respecto de la hora real**: el promedio de los tres relojes. Berkeley
  logra que las computadoras coincidan entre sí (sincronización interna), no que tengan la hora exacta.
  Para eso hace falta una referencia externa (NTP, GPS).

### Escenario 2: un reloj defectuoso

PC3 arranca con una hora de más. La mediana de las diferencias es +12,5 s; PC3 se aleja +3587,5 s de
la mediana y queda **descartado del promedio**: el promedio se calcula con PC1 y PC2 (+6,25 s), y PC3
igual recibe su corrección (-3593,75 s, aplicada de golpe por ser enorme). Desde la ronda 2 los tres
relojes participan y quedan a unos 10 ms. Sin el descarte, el promedio se habría corrido unos 20 minutos
y habría arrastrado a todos.

![Escenario 2](pruebas/escenario2_reloj_defectuoso.png)

### Escenario 3: una computadora se cae

PC3 se apagó en la ronda 5 (`docker stop pc3`). El coordinador marcó `SIN RESPUESTA`, la dejó fuera de
las rondas 5 y 6 y siguió sincronizando a las otras dos. Al volver (`docker start pc3`), el coordinador
**se reconectó solo** en la ronda 7. Como el reloj de PC3 reinició con su desfase original (-8,3 s) y
quedó dentro del umbral de 60 s, entró al promedio y corrió al grupo -3,2 s. En la ronda 8 las horas de
sincronización volvieron a quedar a unos 10 ms, mientras PC1 y PC2 seguían frenando para absorber ese
atraso sin volver hacia atrás. Con un umbral más chico (por ejemplo `--umbral 2`), PC3 se habría descartado
al volver y se habría corregido sin mover a los demás. El umbral es un compromiso entre tolerar relojes
defectuosos y aceptar relojes que realmente se fueron.

![Escenario 3](pruebas/escenario3_caida_pc3.png)

## Limitaciones

- El coordinador es un **punto único de falla**. Si se cae, las PCs dejan de sincronizarse (cada una
  sigue con su deriva). En sistemas reales se elige un nuevo coordinador con un algoritmo de elección
  (por ejemplo, el del matón o el del anillo).
- La estimación `RTT/2` supone que la ida y la vuelta tardan lo mismo; si no, queda un error de hasta
  RTT/2 (menos de 1 ms en las pruebas).
- La hora del grupo es el promedio de los relojes: no está alineada con la hora real.

## Archivos

| Archivo | Contenido |
|---|---|
| `coordinador.py` | Coordinador (PC1) |
| `esclavo.py` | Esclavo (PC2 y PC3) |
| `reloj.py` | Reloj simulado con desfase, deriva y ajuste gradual |
| `comunicacion_confiable.py` | Comunicación confiable sobre TCP (TP de sockets) |
| `docker-compose.yml`, `Dockerfile` | Las 3 computadoras en contenedores |
| `correr_escenario.sh` | Corre un escenario y guarda la evidencia |
| `graficar.py` | Gráficos de cada escenario |
| `pruebas/` | Salida, mediciones y gráficos de los 3 escenarios |
