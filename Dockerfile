# Imagen de cada computadora: solo Python 3, sin librerías externas.
FROM ubuntu:24.04
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY comunicacion_confiable.py reloj.py esclavo.py coordinador.py ./
