# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/e2e/smtp_stub.py
"""Servidor SMTP mínimo para pruebas (biblioteca estándar). Acepta mensajes sin autenticación ni
TLS y cuenta los destinatarios. No guarda contenidos."""

from __future__ import annotations

import socketserver
import threading


class _Manejador(socketserver.StreamRequestHandler):
    def _responder(self, linea: str) -> None:
        self.wfile.write((linea + "\r\n").encode())

    def handle(self) -> None:
        servidor: SmtpStub = self.server  # type: ignore[assignment]
        self._responder("220 stub SMTP de prueba")
        en_datos = False
        while True:
            crudo = self.rfile.readline()
            if not crudo:
                return
            linea = crudo.decode("utf-8", errors="replace").rstrip("\r\n")
            if en_datos:
                if linea == ".":
                    en_datos = False
                    servidor.registrar_mensaje()
                    self._responder("250 OK")
                continue
            comando = linea.upper()
            if comando.startswith(("EHLO", "HELO")):
                self._responder("250 stub")
            elif comando.startswith("MAIL FROM") or comando.startswith("RCPT TO"):
                if comando.startswith("RCPT TO"):
                    servidor.registrar_destinatario()
                self._responder("250 OK")
            elif comando == "DATA":
                en_datos = True
                self._responder("354 terminar con .")
            elif comando in ("RSET", "NOOP"):
                self._responder("250 OK")
            elif comando == "QUIT":
                self._responder("221 chau")
                return
            else:
                self._responder("250 OK")


class SmtpStub(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Manejador)
        self._lock = threading.Lock()
        self.destinatarios = 0
        self.mensajes = 0

    def registrar_destinatario(self) -> None:
        with self._lock:
            self.destinatarios += 1

    def registrar_mensaje(self) -> None:
        with self._lock:
            self.mensajes += 1

    @property
    def puerto(self) -> int:
        return int(self.server_address[1])

    def arrancar(self) -> None:
        threading.Thread(target=self.serve_forever, daemon=True).start()
