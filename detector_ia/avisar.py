"""Avisa al teléfono con Twilio (SMS, llamada o WhatsApp). Sin dependencias.

Variables (en .env.twilio o en el entorno): TWILIO_SID, TWILIO_TOKEN, TWILIO_DE, TWILIO_PARA
  TWILIO_DE / TWILIO_PARA en formato +521234567890 (WhatsApp: whatsapp:+14155238886 / whatsapp:+52...)
Uso: python avisar.py "mensaje" [--llamar]
"""

from __future__ import annotations

import base64
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def _cargar_env() -> None:
    f = Path(__file__).parent / ".env.twilio"
    if f.exists():
        for linea in f.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                k, v = linea.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def avisar(texto: str, llamar: bool = False) -> str:
    _cargar_env()
    sid, token = os.environ["TWILIO_SID"], os.environ["TWILIO_TOKEN"]
    de, para = os.environ["TWILIO_DE"], os.environ["TWILIO_PARA"]
    base = f"https://api.twilio.com/2010-04-01/Accounts/{sid}"
    # Cuenta de prueba: solo mensaje demo en llamadas y plantilla fija en SMS (texto libre bloqueado).
    if llamar:
        url = f"{base}/Calls.json"
        datos = {"To": para, "From": de, "Url": "http://demo.twilio.com/docs/voice.xml"}
    else:
        url = f"{base}/Messages.json"
        datos = {"To": para, "From": de, "Body": "sms_appointment_reminders"}
    req = urllib.request.Request(url, urllib.parse.urlencode(datos).encode())
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return f"HTTP {r.status}"


def _peticion(url: str, datos: dict | None = None) -> dict:
    import json

    sid, token = os.environ["TWILIO_SID"], os.environ["TWILIO_TOKEN"]
    req = urllib.request.Request(url, urllib.parse.urlencode(datos).encode() if datos else None)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def llamar_hasta_contestar(
    texto: str, intentos: int = 30, espera: int = 20, ring_seg: int = 8
) -> bool:
    """Llama; si no contestas (no-answer/busy/failed/canceled) vuelve a llamar hasta que contestes."""
    import time

    _cargar_env()
    sid = os.environ["TWILIO_SID"]
    base = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls"
    url = "http://demo.twilio.com/docs/voice.xml"  # la cuenta de prueba no admite texto propio
    for n in range(1, intentos + 1):
        llamada = _peticion(
            f"{base}.json",
            {
                "To": os.environ["TWILIO_PARA"],
                "From": os.environ["TWILIO_DE"],
                "Url": url,
            },
        )
        estado, t0 = llamada["status"], time.time()
        while estado in ("queued", "ringing", "in-progress", "initiated"):
            time.sleep(3)
            info = _peticion(f"{base}/{llamada['sid']}.json")
            estado = info["status"]
            if estado in ("queued", "ringing") and time.time() - t0 > ring_seg:
                # cuelga antes de que entre el buzón (la prueba no admite Timeout al crear la llamada)
                try:
                    _peticion(f"{base}/{llamada['sid']}.json", {"Status": "canceled"})
                    estado = "canceled"
                except urllib.error.HTTPError:  # ya terminó (contestada o buzón)
                    estado = "completed"
        if estado == "completed" and int(info.get("duration") or 0) >= 10:
            print(f"Contestada en el intento {n}")
            return True
        print(f"Intento {n}: {estado}; reintento en {espera}s")
        time.sleep(espera)
    return False


if __name__ == "__main__":
    print(avisar(" ".join(a for a in sys.argv[1:] if a != "--llamar"), "--llamar" in sys.argv))
