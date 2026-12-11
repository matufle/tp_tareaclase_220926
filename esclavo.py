#!/usr/bin/env python3
"""Esclavo del algoritmo de Berkeley (computadoras 2 y 3).

Escucha en un puerto TCP y responde los mensajes del coordinador usando la interfaz de
comunicación confiable del TP de sockets (comunicacion_confiable.py: framing + ACK):
  {"op": "HORA"}               -> devuelve la hora de su reloj local
  {"op": "AJUSTAR", "delta": d} -> aplica la corrección d (segundos) y devuelve la nueva hora

El esclavo NO recibe la hora "correcta": recibe cuánto tiene que corregir. Así el ajuste no
depende de cuánto tarde el mensaje en llegar.

Uso:
  python3 esclavo.py --nombre PC2 --puerto 9000 --desfase 12.5 --deriva 2000
"""
import argparse
import socket
import threading
import time

from comunicacion_confiable import ComunicacionConfiable, ConexionCortada
from reloj import Reloj, formato


def main():
    ap = argparse.ArgumentParser(description="Esclavo de Berkeley")
    ap.add_argument("--nombre", default=socket.gethostname())
    ap.add_argument("--puerto", type=int, default=9000)
    ap.add_argument("--desfase", type=float, default=0.0, help="segundos adelantado (+) o atrasado (-)")
    ap.add_argument("--deriva", type=float, default=0.0, help="deriva del reloj en ppm")
    ap.add_argument("--modo-ajuste", choices=["gradual", "salto"], default="gradual")
    a = ap.parse_args()

    reloj = Reloj(a.desfase, a.deriva, a.modo_ajuste)

    def log(msg):
        print(f"[{a.nombre} | reloj {formato(reloj.hora())}] {msg}", flush=True)

    def procesar(payload):
        op = payload.get("op")
        if op == "HORA":
            t = reloj.hora_sincronizacion()
            pend = reloj.pendiente()
            extra = f" (muestra {formato(reloj.hora())}, falta atrasar {-pend:.3f} s)" if pend < 0 else ""
            log(f"el coordinador pide la hora -> respondo {formato(t)}{extra}")
            # "real" es solo instrumentación para el informe (cuánto se aleja de la hora real);
            # el algoritmo NO lo usa: el coordinador solo conoce las horas de los relojes.
            return {"nombre": a.nombre, "hora": t, "mostrada": reloj.hora(), "real": time.time()}
        if op == "AJUSTAR":
            antes = reloj.hora()
            d = payload["delta"]
            reloj.ajustar(d)
            if d < 0 and reloj.modo_ajuste == "gradual" and -d <= reloj.max_gradual:
                log(f"corrección {d:+.3f} s: atrasar -> NO salto hacia atrás, freno el reloj hasta absorberlo "
                    f"(pendiente {reloj.pendiente():+.3f} s)")
            else:
                log(f"corrección {d:+.3f} s: {formato(antes)} -> {formato(reloj.hora())}")
            return {"nombre": a.nombre, "hora": reloj.hora()}
        return {"error": f"operación desconocida {op}"}

    def atender(sock, addr):
        canal = ComunicacionConfiable(sock)
        canal.sock.settimeout(None)         # el coordinador manda pedidos cada varios segundos
        log(f"coordinador conectado desde {addr[0]}")
        try:
            while True:
                canal.recibir_mensaje_y_confirmar(procesar)
        except (ConexionCortada, OSError):
            log("el coordinador se desconectó")
        finally:
            canal.cerrar()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", a.puerto))
    srv.listen()
    log(f"esclavo escuchando en el puerto {a.puerto} (desfase inicial {a.desfase:+.3f} s, "
        f"deriva {a.deriva:+.0f} ppm, ajuste {a.modo_ajuste})")
    while True:
        sock, addr = srv.accept()
        threading.Thread(target=atender, args=(sock, addr), daemon=True).start()


if __name__ == "__main__":
    main()
