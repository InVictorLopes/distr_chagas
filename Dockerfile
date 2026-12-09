# Painel Chagas (vetores no Brasil) em container, no mesmo padrao do dengue_pe.
# O app usa so caminhos relativos (static/...), entao funciona na raiz ou atras
# de um nginx que corta um prefixo (ex.: /cenarios/chagas/).
FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s CMD curl -fs http://localhost:8000/ > /dev/null || exit 1
CMD ["python", "-m", "shiny", "run", "app.py", "--host", "0.0.0.0", "--port", "8000"]
