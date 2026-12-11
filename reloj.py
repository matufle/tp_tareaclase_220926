"""Reloj local simulado de cada computadora.

Si las tres "computadoras" corren en la misma PC (o en contenedores Docker), todas leen el mismo
reloj del sistema operativo y no habría nada que sincronizar. Por eso cada nodo tiene un reloj
lógico propio que arranca con un DESFASE (segundos adelantado o atrasado respecto de la hora real)
y avanza con una DERIVA (en ppm: partes por millón; +1000 ppm = adelanta 1 ms por segundo),
como el oscilador de cuarzo de una PC real.

Ajustes:
  - adelantar (delta > 0): se suma de inmediato.
  - atrasar (delta < 0): en modo "gradual" el reloj NO vuelve hacia atrás (eso rompería el orden
    de los eventos, timestamps de archivos, logs, etc.). En su lugar corre más lento hasta absorber
    la diferencia, como hace adjtime() en Unix. En modo "salto" se resta de golpe.
    Si el atraso es enorme (más de max_gradual segundos), frenar tardaría horas: se salta, como
    hace NTP cuando la diferencia supera su umbral.
"""
import threading
import time
from datetime import datetime


class Reloj:
    def __init__(self, desfase_s=0.0, deriva_ppm=0.0, modo_ajuste="gradual", frenado=0.5, max_gradual=60.0):
        self._lock = threading.Lock()
        self._ref_real = time.monotonic()
        self._valor = time.time() + desfase_s          # hora que muestra este reloj
        self._tasa = 1.0 + deriva_ppm / 1e6             # velocidad de avance
        self._pendiente = 0.0                           # atraso todavía no aplicado (modo gradual)
        self.modo_ajuste = modo_ajuste
        self.frenado = frenado                          # 0.5: mientras frena, avanza a la mitad de velocidad
        self.max_gradual = max_gradual                  # atrasos mayores se aplican de golpe (como el umbral de NTP)

    def _avanzar(self):
        ahora = time.monotonic()
        dt = ahora - self._ref_real
        avance = dt * self._tasa
        if self._pendiente < 0:
            freno = min(-self._pendiente, avance * self.frenado)
            avance -= freno
            self._pendiente += freno
        self._valor += avance
        self._ref_real = ahora

    def hora(self):
        with self._lock:
            self._avanzar()
            return self._valor

    def hora_sincronizacion(self):
        """Hora que se usa en el algoritmo: la mostrada MÁS el atraso que todavía falta absorber.
        Si se informara solo la mostrada, un reloj que está frenando parecería seguir adelantado,
        el coordinador lo volvería a corregir y el promedio del grupo se correría ronda a ronda."""
        with self._lock:
            self._avanzar()
            return self._valor + self._pendiente

    def ajustar(self, delta):
        with self._lock:
            self._avanzar()
            if delta >= 0 or self.modo_ajuste == "salto" or -delta > self.max_gradual:
                self._valor += delta
            else:
                self._pendiente += delta
            return self._valor

    def pendiente(self):
        with self._lock:
            return self._pendiente


def formato(t):
    """Hora legible con milisegundos."""
    return datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-3]
