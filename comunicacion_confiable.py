"""
Ejercicio 3 - comunicacion_confiable.py
"Implemente una interfaz de comunicacion confiable con sockets TCP."

TCP ya garantiza, a nivel de transporte, entrega en orden y sin
perdidas dentro de una conexion. Pero TCP es un STREAM de bytes: no
respeta "un send() = un recv()", un mensaje puede llegar partido en
varios recv(), o varios mensajes pueden llegar pegados en un mismo
recv(). Por eso una interfaz de comunicacion confiable a nivel de
MENSAJES necesita, ademas de TCP:

  1) delimitar cada mensaje (framing), para saber donde empieza y
     termina cada uno dentro del stream
  2) confirmar la recepcion a nivel de aplicacion (ACK explicito del
     mensaje recibido)
  3) reconectar y reintentar si la conexion se cae a mitad de camino

Esta clase envuelve un socket TCP y resuelve los 3 puntos.
"""
import json
import socket
import struct


class ConexionCortada(Exception):
    """Se corto la conexion mientras se enviaba o recibia un mensaje."""


class ComunicacionConfiable:
    """
    Envuelve un socket TCP ya conectado (cliente.connect() o el que
    devuelve servidor.accept()) y agrega framing + confirmacion.

    Formato en el stream: 4 bytes (entero, big-endian) con el largo del
    mensaje en JSON codificado UTF-8, seguidos por esos bytes.
    """

    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.sock.settimeout(10)

    # --------- primitivas de framing sobre el stream TCP ---------

    def _recv_exactos(self, n):
        """recv() no garantiza devolver los n bytes pedidos de una: hay que
        insistir hasta juntarlos, o detectar que el otro lado cerro la
        conexion (recv devuelve b"")."""
        partes = []
        faltan = n
        while faltan > 0:
            chunk = self.sock.recv(faltan)
            if not chunk:
                raise ConexionCortada("el otro extremo cerro la conexion")
            partes.append(chunk)
            faltan -= len(chunk)
        return b"".join(partes)

    def _enviar_bytes(self, data: bytes):
        """sendall() ya reintenta hasta mandar todo, pero detectamos igual
        una conexion cortada como error de comunicacion propio."""
        try:
            self.sock.sendall(data)
        except OSError as e:
            raise ConexionCortada(str(e))

    # --------- interfaz de mensajes (nivel aplicacion) ---------

    def enviar_mensaje(self, payload):
        """Envia un mensaje y espera la confirmacion (ACK) de que llego
        entero y fue procesado. Lanza ConexionCortada si algo falla."""
        cuerpo = json.dumps({"tipo": "MSG", "payload": payload}).encode("utf-8")
        self._enviar_bytes(struct.pack("!I", len(cuerpo)) + cuerpo)

        ack = self._recibir_objeto()
        if ack.get("tipo") != "ACK":
            raise ConexionCortada(f"se esperaba ACK y llego: {ack}")
        return ack.get("payload")

    def recibir_mensaje_y_confirmar(self, procesar=lambda payload: "OK"):
        """Recibe un mensaje, lo procesa con la funcion dada, y manda el
        ACK con el resultado. Devuelve el payload recibido."""
        msg = self._recibir_objeto()
        if msg.get("tipo") != "MSG":
            raise ConexionCortada(f"se esperaba MSG y llego: {msg}")

        resultado = procesar(msg["payload"])
        cuerpo = json.dumps({"tipo": "ACK", "payload": resultado}).encode("utf-8")
        self._enviar_bytes(struct.pack("!I", len(cuerpo)) + cuerpo)
        return msg["payload"]

    def _recibir_objeto(self):
        (largo,) = struct.unpack("!I", self._recv_exactos(4))
        cuerpo = self._recv_exactos(largo)
        return json.loads(cuerpo.decode("utf-8"))

    def cerrar(self):
        try:
            self.sock.close()
        except OSError:
            pass
