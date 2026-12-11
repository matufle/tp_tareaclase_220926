#!/usr/bin/env python3
"""Grafica, para cada escenario, cuánto se aleja cada reloj (lo que muestra) de la hora real en cada ronda
y la dispersión entre relojes antes de corregir. Uso: python3 graficar.py pruebas/escenario1_normal.csv ..."""
import csv
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

COLORES = {"PC1": "#2563eb", "PC2": "#dc2626", "PC3": "#16a34a"}

for ruta in sys.argv[1:]:
    filas = list(csv.DictReader(open(ruta)))
    rondas = [int(f["ronda"]) for f in filas]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.2))
    for pc, color in COLORES.items():
        col = f"error_real_{pc}"
        xs = [r for r, f in zip(rondas, filas) if f.get(col)]
        ys = [float(f[col]) for f in filas if f.get(col)]
        a1.plot(xs, ys, "o-", color=color, label=pc)
    a1.axhline(0, color="gray", lw=0.8, ls="--")
    a1.set_title("Desfase de cada reloj respecto de la hora real")
    a1.set_xlabel("Ronda"); a1.set_ylabel("segundos"); a1.legend(); a1.grid(alpha=0.3)
    a2.plot(rondas, [float(f["dispersion_antes_s"]) for f in filas], "o-", color="#7c3aed")
    a2.set_yscale("log")
    a2.set_title("Diferencia entre el reloj más adelantado y el más atrasado\n(hora de sincronización, al inicio de cada ronda, escala log)")
    a2.set_xlabel("Ronda"); a2.set_ylabel("segundos"); a2.grid(alpha=0.3, which="both")
    fig.suptitle(ruta.split("/")[-1].replace(".csv", ""))
    fig.tight_layout()
    salida = ruta.replace(".csv", ".png")
    fig.savefig(salida, dpi=110)
    print("Gráfico:", salida)
