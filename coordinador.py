#!/usr/bin/env python3
"""Coordinador (maestro / demonio de tiempo) del algoritmo de Berkeley (computadora 1).

En cada ronda:
  1. Pide la hora a cada esclavo y mide el tiempo de ida y vuelta (RTT). Estima la hora del
     esclavo en el momento de la respuesta como  hora_esclavo + RTT/2  (como en Cristian).
  2. Calcula la diferencia de cada reloj respecto del suyo (la suya es 0).
  3. Promedio tolerante a fallos: descarta los relojes cuya diferencia se aleja de la mediana más
     que --umbral segundos (un reloj roto no arrastra al resto) y los pedidos con RTT muy alto.
  4. Cada nodo (incluido el coordinador) recibe la corrección  promedio - su_diferencia.
     Se envía la CORRECCIÓN, no la hora, para que no influya el tiempo de viaje del mensaje.
  5. Los relojes descartados también reciben su corrección (así se arreglan).

Usa la interfaz de comunicación confiable del TP de sockets (comunicacion_confiable.py).

Uso:
  python3 coordinador.py --esclavos 192.168.0.11:9000 192.168.0.12:9000 --rondas 8 --periodo 5
"""
import argparse
import csv
import socket
import statistics
import time

from comunicacion_confiable import ComunicacionConfiable, ConexionCortada
from reloj import Reloj, formato


class Esclavo:
    def __init__(self, direccion):
        host, puerto = direccion.rsplit(":", 1)
        self.host, self.puerto = host, int(puerto)
        self.nombre = direccion
        self.canal = None

    def conectar(self, intentos=30):
        for _ in range(intentos):
            try:
                s = socket.create_connection((self.host, self.puerto), timeout=3)
                self.canal = ComunicacionConfiable(s)
                return True
            except OSError:
                time.sleep(1)
        return False

    def pedir(self, mensaje):
        if self.canal is None and not self.conectar(1):
            raise ConexionCortada(f"no se pudo conectar con {self.nombre}")
        try:
            return self.canal.enviar_mensaje(mensaje)
        except (ConexionCortada, OSError):
            self.canal = None             # se reconecta en la próxima ronda
            raise


def main():
    ap = argparse.ArgumentParser(description="Coordinador de Berkeley")
    ap.add_argument("--nombre", default="PC1-coordinador")
    ap.add_argument("--esclavos", nargs="+", required=True, help="host:puerto de cada esclavo")
    ap.add_argument("--rondas", type=int, default=8)
    ap.add_argument("--periodo", type=float, default=5.0, help="segundos entre rondas")
    ap.add_argument("--umbral", type=float, default=60.0,
                    help="se descarta un reloj que se aleje de la mediana más que esto (s)")
    ap.add_argument("--rtt-max", type=float, default=1.0, help="se descarta una medición con RTT mayor (s)")
    ap.add_argument("--desfase", type=float, default=0.0)
    ap.add_argument("--deriva", type=float, default=0.0)
    ap.add_argument("--modo-ajuste", choices=["gradual", "salto"], default="gradual")
    ap.add_argument("--csv", default=None, help="archivo donde guardar las mediciones de cada ronda")
    a = ap.parse_args()

    reloj = Reloj(a.desfase, a.deriva, a.modo_ajuste)
    esclavos = [Esclavo(d) for d in a.esclavos]

    def log(msg=""):
        print(f"[{a.nombre} | reloj {formato(reloj.hora())}] {msg}" if msg else "", flush=True)

    log(f"coordinador: {len(esclavos) + 1} computadoras, {a.rondas} rondas cada {a.periodo} s, "
        f"umbral {a.umbral} s, ajuste {a.modo_ajuste}")
    for e in esclavos:
        log(f"conectando con {e.nombre}... {'OK' if e.conectar() else 'NO RESPONDE'}")

    filas = []
    for ronda in range(1, a.rondas + 1):
        log()
        log(f"================ RONDA {ronda} ================")
        # 1) Consultar la hora de cada esclavo
        lecturas = {a.nombre: {"dif": 0.0, "rtt": 0.0, "error_real": reloj.hora() - time.time()}}
        # error_real: cuánto se aleja de la hora real el reloj que ve el usuario (solo para el informe)
        for e in esclavos:
            try:
                t0 = reloj.hora_sincronizacion()
                resp = e.pedir({"op": "HORA"})
                t1 = reloj.hora_sincronizacion()
                rtt = t1 - t0
                estimada = resp["hora"] + rtt / 2         # hora del esclavo al momento t1
                lecturas[e.nombre] = {"dif": estimada - t1, "rtt": rtt,
                                      "error_real": resp["mostrada"] - resp["real"], "alias": resp["nombre"]}
                log(f"{resp['nombre']:<14} hora {formato(resp['hora'])}  RTT {rtt * 1000:6.2f} ms  "
                    f"diferencia {estimada - t1:+9.3f} s")
            except (ConexionCortada, OSError) as ex:
                log(f"{e.nombre}: SIN RESPUESTA ({ex}) -> queda fuera de esta ronda")
        log(f"{a.nombre:<14} hora {formato(reloj.hora_sincronizacion())}  (propio)     diferencia    +0.000 s")

        # 2-3) Promedio tolerante a fallos
        mediana = statistics.median(l["dif"] for l in lecturas.values())
        validas = {n: l for n, l in lecturas.items()
                   if abs(l["dif"] - mediana) <= a.umbral and l["rtt"] <= a.rtt_max}
        for n in lecturas:
            if n not in validas:
                log(f"  {lecturas[n].get('alias', n)} DESCARTADO del promedio "
                    f"(se aleja {lecturas[n]['dif'] - mediana:+.3f} s de la mediana)")
        promedio = sum(l["dif"] for l in validas.values()) / len(validas)
        log(f"promedio de {len(validas)} relojes: {promedio:+.3f} s respecto del coordinador")

        # 4-5) Enviar a cada uno su corrección (también a los descartados)
        for e in esclavos:
            if e.nombre not in lecturas:
                continue
            delta = promedio - lecturas[e.nombre]["dif"]
            try:
                e.pedir({"op": "AJUSTAR", "delta": delta})
                log(f"  -> {lecturas[e.nombre]['alias']:<14} corrección {delta:+9.3f} s")
            except (ConexionCortada, OSError):
                log(f"  -> {e.nombre}: no se pudo enviar la corrección")
        reloj.ajustar(promedio)
        log(f"  -> {a.nombre:<14} corrección {promedio:+9.3f} s (propia)")

        difs = [l["dif"] for l in lecturas.values()]
        filas.append({"ronda": ronda, "t": round(time.time(), 3),
                      "dispersion_antes_s": round(max(difs) - min(difs), 6),
                      **{f"error_real_{l.get('alias', n)}": round(l["error_real"], 6) for n, l in lecturas.items()}})
        if ronda < a.rondas:
            time.sleep(a.periodo)

    # Lectura final (sin corregir) para ver cómo quedaron los relojes
    time.sleep(a.periodo)
    log()
    log("================ ESTADO FINAL ================")
    horas = {a.nombre: (reloj.hora_sincronizacion(), reloj.hora())}
    for e in esclavos:
        try:
            r = e.pedir({"op": "HORA"})
            horas[r["nombre"]] = (r["hora"], r["mostrada"])
        except (ConexionCortada, OSError):
            pass
    for n, (h, m) in horas.items():
        extra = f"   (muestra {formato(m)}, todavía frenando)" if h - m > 0.0005 else ""
        log(f"{n:<14} {formato(h)}{extra}")
    sinc = [h for h, _ in horas.values()]
    most = [m for _, m in horas.values()]
    log(f"diferencia máxima entre relojes (sincronización): {(max(sinc) - min(sinc)) * 1000:.1f} ms")
    log(f"diferencia máxima entre relojes (lo que muestran): {(max(most) - min(most)) * 1000:.1f} ms")

    if a.csv and filas:
        campos = sorted({k for f in filas for k in f}, key=lambda k: (k != "ronda", k != "t", k))
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            w.writerows(filas)
        log(f"mediciones guardadas en {a.csv}")


if __name__ == "__main__":
    main()
