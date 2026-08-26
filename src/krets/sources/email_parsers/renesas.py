"""Tunn parser: renesas. Ingen IMAP. Kontrakt: parse(msg) -> list[Signal]."""
from email.message import EmailMessage

from . import Signal, register
from .generic import parse_generic

SOURCE = "renesas"
DOMAINS = ['renesas.com', 'news.renesas.com']

def parse(msg: EmailMessage) -> list[Signal]:
    return parse_generic(msg, SOURCE)

register(SOURCE, DOMAINS, parse)
