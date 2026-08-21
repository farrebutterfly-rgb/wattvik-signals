"""Arkivering av PCN-dokument (endast tillverkares PCN — riktade till
marknaden, arkivering OK enligt WO-001).

Primärt mål är R2. Om R2-env saknas skrivs till lokalt arkiv under
data/pcn_archive/ och det loggas. R2-uppladdning aktiveras när konto finns
(ingen API-registrering får göras av agenten).
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from . import config

log = logging.getLogger(__name__)


def archive_document(source: str, url: str, content: bytes) -> Path:
    """Spara dokument lokalt (R2-stub). Returnerar sökvägen."""
    digest = hashlib.sha256(url.encode()).hexdigest()[:16]
    suffix = ".pdf" if url.lower().endswith(".pdf") else ".html"
    dest = config.archive_dir() / source / f"{digest}{suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        dest.write_bytes(content)
    if not config.r2_configured():
        log.info("R2 ej konfigurerat — PCN-dok arkiverat lokalt: %s", dest)
    return dest
