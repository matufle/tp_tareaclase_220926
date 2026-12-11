#!/usr/bin/env bash
# Corre un escenario completo con Docker y guarda la salida en pruebas/<escenario>.txt y .csv
#   bash correr_escenario.sh 1   -> relojes desfasados y con deriva (caso normal)
#   bash correr_escenario.sh 2   -> PC3 con la hora muy mal (+1 hora): se descarta del promedio
#   bash correr_escenario.sh 3   -> PC3 se cae en medio de la sincronización y después vuelve
cd "$(dirname "$0")" || exit 1
mkdir -p pruebas
export MSYS_NO_PATHCONV=1

case "${1:-1}" in
  1) export ESCENARIO=escenario1_normal ;;
  2) export ESCENARIO=escenario2_reloj_defectuoso PC3_DESFASE=3600 ;;
  3) export ESCENARIO=escenario3_caida_pc3 RONDAS=8 ;;
  *) echo "Escenario 1, 2 o 3"; exit 1 ;;
esac
SALIDA="pruebas/$ESCENARIO.txt"

docker compose down -t 1 >/dev/null 2>&1
docker compose build -q
echo "=== $ESCENARIO ===" | tee "$SALIDA"

if [ "${1:-1}" = 3 ]; then
    docker compose up -d
    sleep 9;  echo ">>> [$(date +%T)] se apaga PC3 (docker stop pc3)" | tee -a "$SALIDA"; docker stop -t 1 pc3 >/dev/null
    sleep 7;  echo ">>> [$(date +%T)] vuelve PC3 (docker start pc3)" | tee -a "$SALIDA"; docker start pc3 >/dev/null
    docker wait pc1 >/dev/null
    docker compose logs --no-log-prefix pc1 >> "$SALIDA"
    for n in pc2 pc3; do echo; echo "--- log de $n ---"; docker compose logs --no-log-prefix "$n"; done >> "$SALIDA"
else
    docker compose up -d
    docker wait pc1 >/dev/null
    docker compose logs --no-log-prefix pc1 | tee -a "$SALIDA"
    for n in pc2 pc3; do echo; echo "--- log de $n ---"; docker compose logs --no-log-prefix "$n"; done >> "$SALIDA"
fi
docker compose down -t 1 >/dev/null 2>&1
echo "Listo: $SALIDA y pruebas/$ESCENARIO.csv"
