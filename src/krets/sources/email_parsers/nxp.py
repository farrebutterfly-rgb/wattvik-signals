"""Tunn parser: nxp. Ingen IMAP. Kontrakt: parse(msg) -> list[Signal]."""
from email.message import EmailMessage

from . import Signal, register
from .generic import parse_generic

SOURCE = "nxp"
DOMAINS = ['nxp.com', 'news.nxp.com']

def parse(msg: EmailMessage) -> list[Signal]:
    return parse_generic(msg, SOURCE)

register(SOURCE, DOMAINS, parse)
