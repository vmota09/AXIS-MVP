# Dockerfile único para Render e Hugging Face Spaces.
#
# A porta vem da variável PORT: o Render a injeta com um valor que muda a cada
# deploy e derruba o serviço se a aplicação não escutar exatamente nela. Sem a
# variável, cai em 7860, que é o `app_port` declarado no README para o Spaces.
#
# Build local:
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

# Porta padrão do Spaces. O Render ignora o EXPOSE e usa a variável PORT.
EXPOSE 7860

# Forma shell (sem colchetes) porque a variável precisa ser expandida em tempo
# de execução: com a forma JSON, o uvicorn receberia a string "${PORT}".
#
# `preparar_deploy.py` roda ANTES do uvicorn e recusa subir sem AXIS_SEGREDO —
# nem Spaces nem Render dão shell, então um erro de configuração precisa
# aparecer no log do deploy, com o operador na frente do painel, e não virar
# sessão morrendo em silêncio semanas depois. Ele também cria a conta inicial
# a partir de AXIS_USUARIO_INICIAL/AXIS_SENHA_INICIAL quando o banco ainda não
# tem nenhuma; sem isso o app publicado fica trancado, porque o portão de
# login barra inclusive quem publicou.
CMD python ferramentas/preparar_deploy.py \
    && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}
