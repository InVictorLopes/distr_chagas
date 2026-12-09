# Chagas: vetores no Brasil

Painel em Shiny for Python (gráficos em ECharts) com a distribuição por UF das 65 espécies de triatomíneos (barbeiros) registradas no Brasil.

**Fonte:** Galvão, C. & Gurgel-Gonçalves, R. (2014). *Vetores conhecidos no Brasil*. In: Galvão, C. (org.) *Vetores da doença de Chagas no Brasil*. Curitiba: SBZ, pp. 88–170. SciELO Books, licença CC BY-NC-SA 3.0. Malha das UFs: API de malhas do IBGE.

## Rodar

```
pip install -r requirements.txt
python -m shiny run app.py --port 8010
```

## Servidor (VM Python, Docker)

Mesmo padrão do dengue_pe: `Dockerfile` + `docker-compose.yml`. A porta do host vem do `.env` (fora do git; modelo em `.env.example`, `PORTA=8513`). Os dados (`data/`) são pequenos e vão dentro da imagem.

```
git clone https://github.com/InVictorLopes/Chagas_vetores_brasil.git ~/chagas
cd ~/chagas
cp .env.example .env
sudo docker compose up -d --build
```

Atualizar depois: `git pull origin main` e `sudo docker compose up -d --build`.

## Regenerar os dados a partir do PDF

```
python prep/extrair_pdf.py "C:/Users/Victor Hugo/Documents/galvao-9788598203096-08.pdf"
```

Gera `data/ocorrencias.csv` (espécie × UF × situação), `data/especies.csv` e `data/divergencias.csv`.

A distribuição vem do campo "Distribuição:" de cada ficha de espécie. Em 8 espécies o próprio livro diverge entre a ficha e a Tabela 8.1. O painel segue a ficha e lista essas divergências. Para *T. infestans*, a ficha separa os focos residuais atuais (BA, RS) da distribuição anterior ao controle, marcada como "histórico".

## O que o painel mostra

Quatro abas, com modo claro e escuro (botão no canto superior direito) e filtros na barra lateral (gênero, espécie, só infectadas, só sem registro fora do Brasil, incluir registros históricos):

- **Panorama:** indicadores animados e um mapa com 4 métricas (todas as espécies, exclusivas de um estado, sem registro fora do Brasil, já encontradas infectadas). Clicar em um estado lista as espécies dele, da mais restrita à mais ampla. Abaixo, espécies por estado (cor = região) e por gênero.
- **Espécie:** ficha com selos (amplitude, endemismo, infecção natural), mapa de presença, estados, regiões e países, as espécies com distribuição mais parecida (índice de Jaccard) e o texto do livro. O botão "Surpreenda-me" sorteia uma espécie.
- **Comparar estados:** espécies só em A, nos dois e só em B, com a similaridade entre os estados. Inclui uma matriz de similaridade entre todas as UFs; clicar numa célula compara o par.
- **Dados:** matriz espécie × UF (clique numa espécie para abrir a ficha), tabela filtrável, download em CSV e nota sobre as divergências da fonte.

Qualquer nome de espécie (chip) em qualquer aba abre a ficha dela.

Arquivos estáticos ficam em `www/` (servidos em `/static`): `app.css` (visual), `app.js` (binding dos gráficos ECharts, contador animado e cliques) e `echarts.min.js` (ECharts 5.6, local, sem CDN). A malha `data/br_uf.geojson` é servida em `/geo` e registrada no navegador.

Os gráficos são montados no servidor como `option` do ECharts (dict Python) pelo decorador `@render_echarts` em `app.py`; o `www/app.js` aplica com `setOption`. O payload aceita `JS("function(...)")` para funções, `__mapa__` (usa a malha das UFs), `__clique__` (nome do input que recebe o clique) e `__altura__` (altura em px).
