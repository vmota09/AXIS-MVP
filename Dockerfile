# Serve para Render e Hugging Face Spaces. A porta vem de PORT (Render);
# sem ela, 7860 (Spaces).
FROM python:3.12-slim

# Bibliotecas de sistema do WeasyPrint (PDF).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 libpangoft2-1.0-0 libcairo2 libgdk-pixbuf-2.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 axis && mkdir -p /data && chown axis:axis /data

USER axis
ENV PATH="/home/axis/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1
WORKDIR /home/axis/app

COPY --chown=axis requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=axis . .

ARG AXIS_COMMIT=""
ENV AXIS_COMMIT=$AXIS_COMMIT

EXPOSE 7860

# preparar_deploy recusa subir sem AXIS_SEGREDO e cria a conta inicial.
CMD python ferramentas/preparar_deploy.py \
    && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}
