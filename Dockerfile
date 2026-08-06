# Dockerfile pronto para Hugging Face Spaces (SDK: docker).
# O Spaces publica na porta declarada em `app_port` no README.md — 7860.
#
# Build local equivalente ao do Spaces:
#   docker build --build-arg AXIS_COMMIT=$(git rev-parse HEAD) -t axis .
#   docker run -p 7860:7860 -e AXIS_DADOS=/data -v axis_dados:/data axis

FROM python:3.12-slim

# Bibliotecas de sistema exigidas pelo WeasyPrint (geração de PDF).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 libpangoft2-1.0-0 libcairo2 libgdk-pixbuf-2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# HF Spaces roda como usuário não-root com UID 1000.
RUN useradd -m -u 1000 axis

# Ponto de montagem do volume de dados. Criado com dono certo ainda como root:
# se AXIS_DADOS=/data for definido sem volume montado, a aplicação continua
# gravando (em disco efêmero) em vez de morrer na inicialização.
RUN mkdir -p /data && chown axis:axis /data

USER axis
ENV PATH="/home/axis/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1
WORKDIR /home/axis/app

COPY --chown=axis requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=axis . .

# Commit publicado, exposto em /api/versao. O .git não entra na imagem (veja
# .dockerignore), então o hash tem que vir por aqui. No Spaces, que constrói
# sem build-arg, /api/versao consulta o Hub e responde do mesmo jeito.
ARG AXIS_COMMIT=""
ENV AXIS_COMMIT=$AXIS_COMMIT

EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
