"""Tunn parser: stmicroelectronics. Ingen IMAP. Kontrakt: parse(msg) -> list[Signal]."""
from email.message import EmailMessage

from . import Signal, register
from .generic import parse_generic

SOURCE = "stmicroelectronics"
DOMAINS = ['st.com', 'mail.st.com', 'news.st.com']

def parse(msg: EmailMessage) -> list[Signal]:
    return parse_generic(msg, SOURCE)

register(SOURCE, DOMAINS, parse)
