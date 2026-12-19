"""Croatian HUB3A payment payload and bundled PDF417 barcode."""

from __future__ import annotations

from pathlib import Path

from hrvatko.resources import barcode_file

HUB30_PAYLOAD = (
    "HRVHUB30\n"
    "EUR\n"
    "000000000001000\n"
    "\n"
    "\n"
    "\n"
    "ŽELJKO VIDAKOVIĆ\n"
    "\n"
    "\n"
    "HR6524020063207733180\n"
    "HR99\n"
    "\n"
    "\n"
    "Donation\n"
)

RECIPIENT = "ŽELJKO VIDAKOVIĆ"
IBAN = "HR6524020063207733180"
MODEL = "HR99"
AMOUNT_EUR = "10.00"
DESCRIPTION = "Donation"
CONTACT_EMAIL = "zeljko.kistoth@gmail.com"


def barcode_path() -> Path:
    return barcode_file()
