"""
Configuração comum da suíte.

A suíte roda inteira contra SQLite, sempre. Se a `DATABASE_URL` do ambiente
vazasse para dentro dos testes, o resultado passaria a depender de quem está
rodando: na máquina de quem exportou a variável, os testes tentariam falar com
o Postgres de produção — e poderiam escrever nele.

O único teste que fala com Postgres de verdade é o de integração em
`test_banco.py`, que define a variável explicitamente a partir de
AXIS_TESTE_POSTGRES.
"""

import pytest


@pytest.fixture(autouse=True)
def suite_sempre_em_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
