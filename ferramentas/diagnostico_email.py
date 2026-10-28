#!/usr/bin/env python3
"""Testa a conexão com o servidor de e-mail. Uso: python ferramentas/diagnostico_email.py"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, email_envio  # noqa: E402

config.carregar_env()
print(json.dumps(email_envio.diagnosticar(), indent=1, ensure_ascii=False))
