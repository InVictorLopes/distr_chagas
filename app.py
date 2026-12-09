# ==============================================================================
# Chagas | app.py
# Painel de distribuição dos vetores da doença de Chagas (triatomíneos /
# barbeiros) no Brasil, por Unidade da Federação. Shiny for Python + ECharts.
#
# Abas:
#   Panorama          KPIs, mapa com 4 métricas, detalhe da UF clicada,
#                     riqueza por UF (cor = região) e espécies por gênero.
#   Espécie           ficha da espécie: mapa de presença, selos, países,
#                     espécies que mais co-ocorrem, texto do livro.
#   Comparar estados  espécies só em A / em ambos / só em B + matriz de
#                     similaridade (Jaccard) entre todas as UFs.
#   Dados             matriz espécie × UF, tabela, download CSV, nota da fonte.
#
# Fonte: Galvão, C. & Gurgel-Gonçalves, R. (2014). "Vetores conhecidos no
# Brasil". In: Galvão, C. (org.) Vetores da doença de Chagas no Brasil.
# Curitiba: SBZ, pp. 88-170. SciELO Books, CC BY-NC-SA 3.0.
# Dados extraídos do PDF por prep/extrair_pdf.py -> data/*.csv
# Malha das UFs: API de malhas do IBGE (data/br_uf.geojson).
#
# Rodar:  python -m shiny run app.py --port 8010
# ==============================================================================

from __future__ import annotations

import io
import math
import random
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from htmltools import Tag
from shiny import App, reactive, render, ui
from shiny.render.renderer import Jsonifiable, Renderer

AQUI = Path(__file__).resolve().parent
DATA = AQUI / "data"

# ---------------------------------------------------------------- dados -------
ESP = pd.read_csv(DATA / "especies.csv")
OCO = pd.read_csv(DATA / "ocorrencias.csv")
DIV = pd.read_csv(DATA / "divergencias.csv")
# A malha (data/br_uf.geojson) vai direto para o navegador, servida em geo/.

REGIOES = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]
UFS = pd.DataFrame([
    ("RO", 11, "Rondônia", "Norte"), ("AC", 12, "Acre", "Norte"), ("AM", 13, "Amazonas", "Norte"),
    ("RR", 14, "Roraima", "Norte"), ("PA", 15, "Pará", "Norte"), ("AP", 16, "Amapá", "Norte"),
    ("TO", 17, "Tocantins", "Norte"), ("MA", 21, "Maranhão", "Nordeste"), ("PI", 22, "Piauí", "Nordeste"),
    ("CE", 23, "Ceará", "Nordeste"), ("RN", 24, "Rio Grande do Norte", "Nordeste"),
    ("PB", 25, "Paraíba", "Nordeste"), ("PE", 26, "Pernambuco", "Nordeste"), ("AL", 27, "Alagoas", "Nordeste"),
    ("SE", 28, "Sergipe", "Nordeste"), ("BA", 29, "Bahia", "Nordeste"), ("MG", 31, "Minas Gerais", "Sudeste"),
    ("ES", 32, "Espírito Santo", "Sudeste"), ("RJ", 33, "Rio de Janeiro", "Sudeste"),
    ("SP", 35, "São Paulo", "Sudeste"), ("PR", 41, "Paraná", "Sul"), ("SC", 42, "Santa Catarina", "Sul"),
    ("RS", 43, "Rio Grande do Sul", "Sul"), ("MS", 50, "Mato Grosso do Sul", "Centro-Oeste"),
    ("MT", 51, "Mato Grosso", "Centro-Oeste"), ("GO", 52, "Goiás", "Centro-Oeste"),
    ("DF", 53, "Distrito Federal", "Centro-Oeste"),
], columns=["uf", "cod", "nome", "regiao"])
UF_NOME = dict(zip(UFS.uf, UFS.nome))
UF_REGIAO = dict(zip(UFS.uf, UFS.regiao))
ORDEM_UF = UFS.assign(o=UFS.regiao.map(REGIOES.index)).sort_values(["o", "uf"]).uf.tolist()
UF_ESCOLHAS = {u: f"{UF_NOME[u]} ({u})" for u in sorted(UF_NOME, key=UF_NOME.get)}
UF_COD = dict(zip(UFS.uf, UFS.cod.astype(str)))  # a malha do IBGE identifica a UF por "codarea"

GENEROS = sorted(ESP.genero.unique())
ESPECIES = ESP.especie.tolist()
ESP_IDX = ESP.set_index("especie")
UFS_DA_ESPECIE = OCO.groupby("especie").uf.apply(set).to_dict()  # todas as UFs, inclusive históricas

# O que o mapa conta. botão = rótulo curto do seletor; titulo = pergunta que o mapa
# responde; explica = uma frase em linguagem simples; unid = unidade nas legendas.
METRICA_INFO = {
    "riqueza": dict(
        botao="Todas as espécies", titulo="Quantas espécies de barbeiro vivem em cada estado?",
        explica="Cada estado é pintado pelo número de espécies de barbeiro já registradas nele. "
                "Quanto mais escuro, mais espécies.",
        unid=("espécie", "espécies")),
    "exclusivas": dict(
        botao="Só existem no estado", titulo="Quais estados têm espécies que não existem em nenhum outro?",
        explica="Conta as espécies encontradas em um único estado do país. "
                "Estado claro = nenhuma espécie só dele.",
        unid=("espécie exclusiva", "espécies exclusivas")),
    "brasil": dict(
        botao="Só existem no Brasil", titulo="Onde vivem as espécies que só existem no Brasil?",
        explica="Conta, em cada estado, as espécies que não têm registro em nenhum outro país.",
        unid=("espécie só do Brasil", "espécies só do Brasil")),
    "infectadas": dict(
        botao="Já achadas com o parasita", titulo="Onde vivem as espécies já encontradas com o parasita?",
        explica="Conta as espécies que já foram encontradas naturalmente infectadas pelo Trypanosoma cruzi, "
                "o parasita da doença de Chagas. Mostra onde há vetores capazes de transmitir, não casos da doença.",
        unid=("espécie já achada com o parasita", "espécies já achadas com o parasita")),
}
METRICAS = {k: v["botao"] for k, v in METRICA_INFO.items()}


def n_unid(n: int, m: str) -> str:
    um, varios = METRICA_INFO[m]["unid"]
    return f"{n} {um if n == 1 else varios}"


SITUACAO_TXT = {"atual": "presente", "atual (foco residual)": "presente (focos residuais)",
                "histórico": "só registro antigo (histórico)"}


def n_estados(n: int) -> str:
    return f"{n} estado" + ("s" if n != 1 else "")

# ---------------------------------------------------------------- tema --------
# Paleta de referência (validada): rampa sequencial azul + categórica p/ regiões.
# Usada pelos gráficos ECharts (option montado no servidor, ver render_echarts).
TEMAS = {
    "light": dict(
        texto="#0b0b0b", texto2="#52514e", grade="#e6e5e1", vazio="#ebeae5", borda="#ffffff", contorno="#c9c8c1",
        atual="#2a78d6", hist="#b9b8ae",
        seq=["#efeeea", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"],
        regioes=["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"], hover="#ffffff",
    ),
    "dark": dict(
        texto="#f0efec", texto2="#c3c2b7", grade="#34342f", vazio="#2a2a27", borda="#1a1a19", contorno="#4a4a45",
        atual="#3987e5", hist="#5d5c55",
        seq=["#2a2a27", "#0d366b", "#184f95", "#1c5cab", "#256abf", "#3987e5", "#6da7ec", "#b7d3f6"],
        regioes=["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181"], hover="#262624",
    ),
}
FAMILIA = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"


def italico(nome: str) -> str:
    return f"<i>{nome}</i>"


def abreviar(nome: str) -> str:
    g, e = nome.split(" ", 1)
    return f"{g[0]}. {e}"


# ---------------------------------------------------------------- ECharts -----
# O servidor monta o `option` do ECharts como dict; o navegador (www/app.js,
# binding "chagas.echarts") aplica com setOption. Marcadores no payload:
#   JS("function(...){...}")   vira função JavaScript no navegador
#   "__mapa__": True           registra a malha das UFs (baixada 1x por página)
#   "__clique__": "<inputId>"  clique vira input do Shiny: o campo `clique` do
#                              item, ou o rótulo do eixo (triggerEvent), ou o nome
#   "__altura__": 480          altura do gráfico em px (matriz cresce com os dados)
class JS(str):
    """Trecho de código JavaScript que deve chegar ao navegador como função."""


def _limpar(x: Any) -> Any:
    if isinstance(x, JS):
        return {"__js__": str(x)}
    if isinstance(x, dict):
        return {str(k): _limpar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray, pd.Series, pd.Index)):
        return [_limpar(v) for v in (x.tolist() if hasattr(x, "tolist") else x)]
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if math.isnan(float(x)) else float(x)
    return x


def output_echarts(id: str, height: str = "400px") -> Tag:
    return ui.div(ui.div(class_="ec-grafico"), id=id, class_="chg-echarts", style=f"height:{height}")


class render_echarts(Renderer[dict]):
    """Decorador de saída: a função devolve o `option` (dict) do ECharts."""

    def auto_output_ui(self) -> Tag:
        return output_echarts(self.output_id)

    async def transform(self, value: dict) -> Jsonifiable:
        return _limpar(value)


DICA = JS("function(p){return (p.data && p.data.dica) || p.name;}")
PCT = JS("function(v){return Math.round(v*100)+'%';}")


def base(t: dict, **kw) -> dict:
    """Option comum: fundo transparente, fonte do painel e tooltip no tema."""
    o = {
        "backgroundColor": "transparent",
        "textStyle": {"fontFamily": FAMILIA, "color": t["texto"]},
        "animationDuration": 450,
        "animationDurationUpdate": 300,
        "tooltip": {"trigger": "item", "formatter": DICA, "backgroundColor": t["hover"],
                    "borderColor": t["grade"], "padding": [8, 11],
                    "textStyle": {"color": t["texto"], "fontFamily": FAMILIA, "fontSize": 12},
                    "extraCssText": "border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.16);"},
    }
    o.update(kw)
    return o


def eixo_valor(t: dict) -> dict:
    return {"type": "value", "splitLine": {"lineStyle": {"color": t["grade"]}},
            "axisLabel": {"color": t["texto2"]}, "axisLine": {"show": False}, "axisTick": {"show": False}}


def eixo_cat(t: dict, dados: list, **kw) -> dict:
    e = {"type": "category", "data": dados, "axisTick": {"show": False},
         "axisLine": {"lineStyle": {"color": t["grade"]}},
         "axisLabel": {"color": t["texto2"], "interval": 0}}
    for k, v in kw.items():
        if isinstance(v, dict) and isinstance(e.get(k), dict):
            e[k] = {**e[k], **v}
        else:
            e[k] = v
    return e


def legenda_visual(t: dict, **kw) -> dict:
    return {"textStyle": {"color": t["texto2"], "fontSize": 11}, "itemWidth": 10, "itemHeight": 110, **kw}


def opcao_mapa(t: dict, itens: list[dict], visual: dict, sel: str | None = None,
               clique: str | None = None) -> dict:
    """Coroplético das UFs. `itens`: [{uf, valor, dica}]; `sel` ganha contorno forte."""
    dados = []
    for i in itens:
        d = {"name": UF_COD[i["uf"]], "value": i["valor"], "dica": i["dica"], "clique": i["uf"]}
        if i["uf"] == sel:
            d["itemStyle"] = {"borderColor": t["texto"], "borderWidth": 2.6}
        dados.append(d)
    return base(
        t, __mapa__=True, __clique__=clique, visualMap=visual,
        series=[{
            "type": "map", "map": "BR_UF", "nameProperty": "codarea", "roam": False,
            # layoutCenter/layoutSize mantêm a proporção; com top/bottom/left/right o
            # ECharts estica o mapa até preencher a caixa. aspectScale ~ cos(15°S).
            "aspectScale": 0.97, "layoutCenter": ["50%", "50%"], "layoutSize": "96%",
            "selectedMode": False, "label": {"show": False},
            "itemStyle": {"areaColor": t["vazio"], "borderColor": t["contorno"], "borderWidth": 0.8},
            "emphasis": {"label": {"show": False},
                         "itemStyle": {"areaColor": None, "borderColor": t["texto"], "borderWidth": 1.6}},  # None: mantém a cor
            "data": dados,
        }],
    )


def visual_presenca(t: dict, **kw) -> dict:
    return {"type": "piecewise", "selectedMode": False, "orient": "vertical", "itemGap": 6,
            "itemWidth": 12, "itemHeight": 12, "textStyle": {"color": t["texto2"], "fontSize": 11},
            "pieces": [{"value": 2, "label": "presente", "color": t["atual"]},
                       {"value": 1, "label": "só registro antigo", "color": t["hist"]},
                       {"value": 0, "label": "sem registro", "color": t["vazio"]}], **kw}


# ---------------------------------------------------------------- ícones ------
def icone(nome: str) -> ui.HTML:
    caminhos = {
        "inseto": '<path d="M12 7a4 4 0 0 1 4 4v4a4 4 0 0 1-8 0v-4a4 4 0 0 1 4-4zM9.5 4.5 11 7M14.5 4.5 13 7'
                  'M4 11h4M16 11h4M4.5 16.5 8 15M19.5 16.5 16 15M12 11v8"/>',
        "mapa": '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
        "estrela": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
        "bandeira": '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
        "micro": '<circle cx="12" cy="12" r="4.5"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3'
                 'M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
        "dado": '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.2" fill="currentColor"/>'
                '<circle cx="15" cy="15" r="1.2" fill="currentColor"/><circle cx="15" cy="9" r="1.2" '
                'fill="currentColor"/><circle cx="9" cy="15" r="1.2" fill="currentColor"/>',
        "baixar": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    }
    return ui.HTML(f'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
                   f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{caminhos[nome]}</svg>')


def chip_especie(nome: str, extra: str = "", classe: str = "") -> ui.Tag:
    return ui.tags.button(ui.HTML(italico(nome)), ui.span(extra, class_="chip-extra") if extra else None,
                          class_=f"chip {classe}", type="button", **{"data-especie": nome},
                          title="Abrir ficha da espécie")


def kpi(ic: str, valor: int | str, rotulo: str, numero: bool = True) -> ui.Tag:
    v = ui.span("0", class_="countup", **{"data-v": str(valor)}) if numero else ui.span(valor)
    return ui.div(ui.div(icone(ic), class_="kpi-ic"), ui.div(ui.div(v, class_="kpi-v"),
                                                             ui.div(rotulo, class_="kpi-r")), class_="kpi")


# ---------------------------------------------------------------- UI ----------
def versao(arquivo: str) -> str:
    """URL do asset com ?v=<mtime>, para o navegador não usar CSS/JS antigos do cache."""
    return f"static/{arquivo}?v={int((AQUI / 'www' / arquivo).stat().st_mtime)}"


sidebar = ui.sidebar(
    ui.div("Filtros", class_="side-title"),
    ui.input_selectize("generos", "Gênero", GENEROS, multiple=True, options={"placeholder": "Todos os gêneros"}),
    ui.input_selectize("especies", "Espécies", ESPECIES, multiple=True,
                       options={"placeholder": "Todas as espécies"}),
    ui.input_switch("so_infectadas", "Só espécies já achadas com o parasita", False),
    ui.input_switch("so_brasil", "Só espécies que existem apenas no Brasil", False),
    ui.input_switch("historico", "Contar registros antigos", True),
    ui.p("Registros antigos: onde o T. infestans vivia antes do controle da doença (hoje só restam focos "
         "na BA e no RS) e registros antigos de duas espécies no Pará.", class_="fonte"),
    ui.p("Os filtros valem para todas as abas.", class_="fonte"),
    ui.input_action_button("limpar", "Limpar filtros", class_="btn-ghost w-100"),
    ui.div(
        ui.p(ui.tags.b("Fonte"), ui.br(), "Galvão & Gurgel-Gonçalves (2014). Vetores conhecidos no Brasil. In: "
             "Galvão, C. (org.) Vetores da doença de Chagas no Brasil. SBZ / SciELO Books. Malha: IBGE.",
             class_="fonte"),
        class_="mt-auto",
    ),
    width=290, id="barra_lateral",
)

aba_panorama = ui.nav_panel(
    "Panorama",
    ui.div(
        ui.div(
            ui.div("Doença de Chagas · vetores", class_="hero-eyebrow"),
            ui.h2("Onde vivem os barbeiros no Brasil"),
            ui.p("Distribuição por estado das 65 espécies de triatomíneos conhecidas no país. "
                 "Clique em um estado ou em uma espécie para explorar.", class_="hero-sub"),
            class_="hero-text",
        ),
        ui.output_ui("kpis"),
        class_="hero",
    ),
    ui.layout_columns(
        ui.card(
            ui.card_header(ui.output_text("titulo_mapa", inline=True)),
            ui.div(
                ui.span("Contar no mapa:", class_="rotulo-inline"),
                ui.input_radio_buttons("metrica", None, METRICAS, inline=True),
                class_="mapa-controle",
            ),
            ui.output_ui("explica_mapa"),
            output_echarts("mapa", "500px"),
            ui.div(ui.output_ui("legenda_mapa"), class_="nota"),
            full_screen=True,
        ),
        ui.card(
            ui.card_header(ui.output_text("titulo_uf", inline=True), ui.output_ui("botao_limpar_uf", inline=True),
                           class_="d-flex justify-content-between align-items-center"),
            ui.output_ui("detalhe_uf"),
            full_screen=True,
        ),
        col_widths=[7, 5],
    ),
    ui.layout_columns(
        ui.card(ui.card_header(ui.output_text("titulo_barras", inline=True),
                               ui.span("mesma contagem do mapa · cor = região do país", class_="muted-sm")),
                output_echarts("barras", "640px"), full_screen=True),
        ui.card(ui.card_header("Espécies por gênero",
                               ui.span("gênero = grupo de espécies aparentadas", class_="muted-sm")),
                output_echarts("generos_plot", "640px"), full_screen=True),
        col_widths=[7, 5],
    ),
    value="panorama",
)

aba_especie = ui.nav_panel(
    "Espécie",
    ui.div(
        ui.input_selectize("esp_ficha", None, ESPECIES, selected="Triatoma infestans", width="360px"),
        ui.input_action_button("sortear", ui.span(icone("dado"), " Surpreenda-me"), class_="btn-ghost"),
        class_="d-flex flex-wrap gap-2 align-items-center mb-3",
    ),
    ui.layout_columns(
        ui.card(ui.output_ui("ficha"), class_="ficha-card"),
        ui.card(ui.card_header("Distribuição no Brasil"), output_echarts("mapa_especie", "480px"), full_screen=True),
        col_widths=[5, 7],
    ),
    ui.layout_columns(
        ui.card(ui.card_header("Vizinhas de distribuição",
                               ui.span("espécies que vivem nos mesmos estados que esta", class_="muted-sm")),
                ui.output_ui("coocorrencia")),
        ui.card(ui.card_header("O que diz o livro"), ui.output_ui("texto_livro")),
        col_widths=[7, 5],
    ),
    value="especie",
)

aba_comparar = ui.nav_panel(
    "Comparar estados",
    ui.div(
        ui.input_selectize("uf_a", None, UF_ESCOLHAS, selected="BA", width="240px"),
        ui.span("×", class_="vs"),
        ui.input_selectize("uf_b", None, UF_ESCOLHAS, selected="MT", width="240px"),
        ui.input_action_button("trocar", "⇄ Trocar", class_="btn-ghost"),
        class_="d-flex flex-wrap gap-2 align-items-center mb-3",
    ),
    ui.output_ui("comparacao"),
    ui.card(
        ui.card_header("Quais estados têm fauna parecida?",
                       ui.span("quanto mais escuro, mais espécies em comum · clique num quadrado para comparar os dois",
                               class_="muted-sm")),
        output_echarts("similaridade", "660px"),
        full_screen=True,
    ),
    value="comparar",
)

aba_dados = ui.nav_panel(
    "Dados",
    ui.card(ui.card_header("Presença de cada espécie em cada estado", ui.span("clique no nome de uma espécie para abrir a ficha",
                                                           class_="muted-sm")),
            output_echarts("matriz", "480px"), full_screen=True),
    ui.card(
        ui.card_header("Tabela de espécies",
                       ui.download_button("baixar", ui.span(icone("baixar"), " Baixar CSV"), class_="btn-ghost btn-sm"),
                       class_="d-flex justify-content-between align-items-center"),
        ui.output_data_frame("tabela"), full_screen=True,
    ),
    ui.card(
        ui.card_header("Nota sobre a fonte"),
        ui.p("A distribuição vem do campo “Distribuição” de cada ficha de espécie. Em algumas espécies o "
             "próprio livro diverge entre a ficha e a Tabela 8.1; nesses casos o painel segue a ficha:",
             class_="small mb-2"),
        ui.output_data_frame("divergencias"),
    ),
    value="dados",
)

app_ui = ui.page_navbar(
    aba_panorama, aba_especie, aba_comparar, aba_dados,
    ui.nav_spacer(),
    ui.nav_control(ui.input_dark_mode(id="modo", mode="light")),
    title=ui.span(ui.span(icone("inseto"), class_="logo"), "Chagas", ui.span("vetores no Brasil", class_="brand-sub")),
    id="abas",
    sidebar=sidebar,
    fillable=False,
    header=ui.head_content(
        ui.tags.title("Chagas · vetores no Brasil"),
        ui.tags.link(rel="stylesheet", href=versao("app.css")),
        ui.tags.script(src="static/echarts.min.js"),
        ui.tags.script(src=versao("app.js")),
    ),
)


# ---------------------------------------------------------------- server ------
def server(input, output, session):
    uf_sel = reactive.value(None)

    @reactive.calc
    def t() -> dict:
        return TEMAS.get(input.modo() or "light", TEMAS["light"])

    # ---------- filtros
    @reactive.effect
    @reactive.event(input.limpar)
    def _limpar():
        ui.update_selectize("generos", selected=[])
        ui.update_selectize("especies", selected=[])
        ui.update_switch("so_infectadas", value=False)
        ui.update_switch("so_brasil", value=False)
        ui.update_switch("historico", value=True)
        uf_sel.set(None)

    @reactive.calc
    def especies_f() -> pd.DataFrame:
        e = ESP
        if input.generos():
            e = e[e.genero.isin(input.generos())]
        if input.especies():
            e = e[e.especie.isin(input.especies())]
        if input.so_infectadas():
            e = e[e.infeccao_natural]
        if input.so_brasil():
            e = e[e.so_no_brasil]
        return e

    @reactive.calc
    def oco_f() -> pd.DataFrame:
        o = OCO[OCO.especie.isin(especies_f().especie)]
        if not input.historico():
            o = o[o.situacao != "histórico"]
        return o

    @reactive.calc
    def oco_metrica() -> pd.DataFrame:
        o = oco_f().merge(ESP[["especie", "n_ufs", "so_no_brasil", "infeccao_natural"]], on="especie")
        m = input.metrica()
        if m == "exclusivas":
            o = o[o.n_ufs == 1]
        elif m == "brasil":
            o = o[o.so_no_brasil]
        elif m == "infectadas":
            o = o[o.infeccao_natural]
        return o

    @reactive.calc
    def riqueza() -> pd.DataFrame:
        r = oco_metrica().groupby("uf").especie.nunique().rename("n").reset_index()
        return UFS.merge(r, on="uf", how="left").fillna({"n": 0}).astype({"n": int})

    # ---------- navegação por cliques
    @reactive.effect
    @reactive.event(input.uf_click)
    def _clique_uf():
        u = input.uf_click()
        if u in UF_NOME:
            uf_sel.set(None if uf_sel.get() == u else u)

    @reactive.effect
    @reactive.event(input.ir_uf)
    def _ir_uf():  # tag de UF na ficha da espécie -> Panorama com o estado selecionado
        u = input.ir_uf()
        if u in UF_NOME:
            uf_sel.set(u)
            ui.update_navset("abas", selected="panorama")

    @reactive.effect
    @reactive.event(input.limpar_uf)
    def _limpar_uf():
        uf_sel.set(None)

    @reactive.effect
    @reactive.event(input.ver_especie)
    def _abrir_ficha():
        nome = input.ver_especie()
        if nome in ESP_IDX.index:
            ui.update_selectize("esp_ficha", selected=nome)
            ui.update_navset("abas", selected="especie")

    @reactive.effect
    @reactive.event(input.sortear)
    def _sortear():
        atual = input.esp_ficha()
        ui.update_selectize("esp_ficha", selected=random.choice([e for e in ESPECIES if e != atual]))

    @reactive.effect
    @reactive.event(input.trocar)
    def _trocar():
        a, b = input.uf_a(), input.uf_b()
        ui.update_selectize("uf_a", selected=b)
        ui.update_selectize("uf_b", selected=a)

    @reactive.effect
    @reactive.event(input.par_uf)
    def _par():
        a, b = input.par_uf()
        ui.update_selectize("uf_a", selected=a)
        ui.update_selectize("uf_b", selected=b)

    # =============================================================== PANORAMA
    @render.ui
    def kpis():
        e, o, r = especies_f(), oco_f(), riqueza()
        n_esp = o.especie.nunique()
        n_uf = o.uf.nunique()
        top = r.sort_values("n", ascending=False).iloc[0]
        presentes = e[e.especie.isin(o.especie)]
        return ui.div(
            kpi("inseto", n_esp, f"espécies (de {len(ESP)} conhecidas)"),
            kpi("mapa", n_uf, "estados com barbeiros"),
            kpi("estrela", top.nome if top.n > 0 else "—",
                f"estado com mais: {n_unid(int(top.n), input.metrica())}" if top.n > 0 else "sem dados",
                numero=False),
            kpi("bandeira", int(presentes.so_no_brasil.sum()), "só existem no Brasil"),
            kpi("micro", int(presentes.infeccao_natural.sum()), "já achadas com o parasita"),
            class_="kpi-row",
        )

    @render.text
    def titulo_mapa():
        return METRICA_INFO[input.metrica()]["titulo"]

    @render.ui
    def explica_mapa():
        return ui.p(METRICA_INFO[input.metrica()]["explica"], class_="explica")

    @render.text
    def titulo_barras():
        return "Ranking dos estados: " + METRICA_INFO[input.metrica()]["unid"][1]

    @render_echarts
    def mapa():
        th, r, o, m = t(), riqueza(), oco_metrica(), input.metrica()
        lista = o.groupby("uf").especie.apply(
            lambda s: ("Entre elas:<br>" if len(set(s)) > 10 else "")
            + "<br>".join(italico(abreviar(x)) for x in sorted(set(s))[:10])
            + (f"<br>e mais {len(set(s)) - 10}" if len(set(s)) > 10 else ""))
        dica_clique = f"<br><br><span style='opacity:.65'>Clique para ver a lista completa</span>"
        itens = [{"uf": x.uf, "valor": x.n,
                  "dica": f"<b>{x.nome}</b><br>{n_unid(x.n, m)}"
                          + (f"<br><br>{lista[x.uf]}{dica_clique}" if x.uf in lista.index else "")}
                 for x in r.itertuples()]
        zmax = max(int(r.n.max()), 1)
        visual = legenda_visual(th, type="continuous", min=0, max=zmax, inRange={"color": th["seq"]},
                                text=[f"{zmax} {METRICA_INFO[m]['unid'][1 if zmax != 1 else 0]}", "nenhuma"],
                                left=10, bottom=14, calculable=False)
        return opcao_mapa(th, itens, visual, uf_sel.get(), clique="uf_click")

    @render.ui
    def legenda_mapa():
        r, m = riqueza(), input.metrica()
        filtros = [txt for ativo, txt in [
            (input.generos(), "gênero"), (input.especies(), "espécies escolhidas"),
            (input.so_infectadas(), "só já achadas com o parasita"),
            (input.so_brasil(), "só existem no Brasil"), (not input.historico(), "sem registros antigos"),
        ] if ativo]
        aviso = ui.span(" Filtros da barra lateral em uso: " + ", ".join(filtros) + ".",
                        class_="aviso-filtro") if filtros else None
        if r.n.max() == 0:
            return ui.span("Nenhum estado tem espécies que atendam a esta contagem e aos filtros.", aviso)
        top = r[r.n > 0].sort_values("n", ascending=False).head(3)
        destaque = ", ".join(f"{x.nome} ({x.n})" for x in top.itertuples())
        return ui.span(f"Estados com mais {METRICA_INFO[m]['unid'][1]}: {destaque}. "
                       "Clique em um estado para ver quais são.", aviso)

    @render.text
    def titulo_uf():
        u = uf_sel.get()
        unid = METRICA_INFO[input.metrica()]["unid"][1]
        return f"{UF_NOME[u]}: {unid}" if u else f"{unid[0].upper()}{unid[1:]} em cada região"

    @render.ui
    def botao_limpar_uf():
        if uf_sel.get():
            return ui.input_action_button("limpar_uf", "× Ver todas as regiões", class_="btn-ghost btn-sm")
        return ui.span("clique num estado do mapa para ver só ele", class_="muted-sm")

    @render.ui
    def detalhe_uf():
        o = oco_metrica()
        u = uf_sel.get()
        if u:
            d = o[o.uf == u].drop_duplicates("especie").sort_values(["n_ufs", "especie"])
            if d.empty:
                return ui.p("Nenhuma espécie deste estado entra nesta contagem com os filtros atuais.",
                            class_="text-muted")
            excl = d[d.n_ufs == 1]
            resumo = ui.div(
                ui.div(ui.span(str(len(d)), class_="big"), " espécie" + ("s" if len(d) != 1 else "")),
                ui.div(ui.span(str(len(excl)), class_="big"), " só existe" + ("m" if len(excl) != 1 else "") + " aqui"),
                ui.div("região ", ui.span(UF_REGIAO[u], class_="big sm")),
                class_="uf-resumo",
            )
            legenda = ui.div(
                ui.span(ui.span("só existe aqui", class_="chip chip-excl chip-mini"),
                        ui.span("tracejado = registro antigo", class_="chip chip-hist chip-mini")),
                ui.span("O número em cada espécie diz em quantos estados ela vive. "
                        "Da mais rara para a mais espalhada; clique para abrir a ficha."),
                class_="legenda-chips",
            )
            chips = [chip_especie(x.especie, n_estados(int(x.n_ufs)),
                                  "chip-excl" if x.n_ufs == 1 else ("chip-hist" if x.situacao == "histórico" else ""))
                     for x in d.itertuples()]
            return ui.div(resumo, legenda, ui.div(*chips, class_="chips"), class_="scroll")
        o = o.assign(regiao=o.uf.map(UF_REGIAO))
        blocos = []
        for i, reg in enumerate(REGIOES):
            s = sorted(o[o.regiao == reg].especie.unique())
            blocos.append(ui.div(
                ui.div(ui.span(class_="dot", style=f"background:{t()['regioes'][i]}"),
                       ui.tags.b(reg), ui.span(f"{len(s)} espécies", class_="muted-sm"), class_="reg-head"),
                ui.div(*[chip_especie(x) for x in s], class_="chips") if s else ui.p("—", class_="text-muted"),
                class_="reg-bloco",
            ))
        return ui.div(*blocos, class_="scroll")

    @render_echarts
    def barras():
        th, r, sel = t(), riqueza().sort_values(["n", "uf"]), uf_sel.get()
        series = []
        for i, reg in enumerate(REGIOES):
            dados = []
            for x in r.itertuples():
                if x.regiao != reg:
                    dados.append(None)   # mesma categoria (UF) em todas as séries; empilhar alinha
                    continue
                d = {"value": x.n, "dica": f"<b>{x.nome}</b> · {reg}<br>{x.n} espécies", "clique": x.uf}
                if x.uf == sel:
                    d["itemStyle"] = {"borderColor": th["texto"], "borderWidth": 2}
                dados.append(d)
            series.append({"type": "bar", "name": reg, "stack": "uf", "data": dados, "barCategoryGap": "28%",
                           "itemStyle": {"color": th["regioes"][i], "borderRadius": [0, 4, 4, 0]},
                           "label": {"show": True, "position": "right", "color": th["texto2"], "fontSize": 11},
                           "emphasis": {"focus": "series"}})
        return base(
            th, __clique__="uf_click", series=series,
            legend={"top": 0, "left": 0, "icon": "roundRect", "itemWidth": 10, "itemHeight": 10,
                    "textStyle": {"color": th["texto2"]}},
            grid={"left": 4, "right": 34, "top": 34, "bottom": 4, "containLabel": True},
            xAxis=eixo_valor(th),
            yAxis=eixo_cat(th, r.uf.tolist(), triggerEvent=True, axisLabel={"fontWeight": 600}),
        )

    @render_echarts
    def generos_plot():
        th = t()
        o = oco_metrica()
        g = (ESP[ESP.especie.isin(o.especie)].groupby("genero").especie.agg(["count", list])
             .sort_values(["count"], kind="stable"))
        if g.empty:
            return {"__mensagem__": "Nenhuma espécie com os filtros atuais."}
        dados = [{"value": n, "dica": f"<b><i>{gen}</i></b> · {n} espécie{'s' if n != 1 else ''}<br><br>"
                                     + "<br>".join(italico(abreviar(x)) for x in sorted(v)[:12])
                                     + ("<br>…" if len(v) > 12 else "")}
                 for gen, n, v in zip(g.index, g["count"], g["list"])]
        return base(
            th, series=[{"type": "bar", "data": dados, "barCategoryGap": "30%",
                         "itemStyle": {"color": th["atual"], "borderRadius": [0, 4, 4, 0]},
                         "label": {"show": True, "position": "right", "color": th["texto2"], "fontSize": 11}}],
            grid={"left": 4, "right": 34, "top": 8, "bottom": 4, "containLabel": True},
            xAxis=eixo_valor(th),
            yAxis=eixo_cat(th, g.index.tolist(), axisLabel={"fontStyle": "italic"}),
        )

    # =============================================================== ESPÉCIE
    @reactive.calc
    def especie_atual() -> str:
        e = input.esp_ficha()
        return e if e in ESP_IDX.index else "Triatoma infestans"

    @render.ui
    def ficha():
        nome = especie_atual()
        e = ESP_IDX.loc[nome]
        o = OCO[OCO.especie == nome]
        n_atual = int((o.situacao != "histórico").sum())
        n = int(e.n_ufs)
        if n == 1:
            amp, cls = "Restrita a um estado", "selo-excl"
        elif n <= 5:
            amp, cls = "Distribuição restrita", "selo-neutro"
        elif n <= 12:
            amp, cls = "Distribuição moderada", "selo-neutro"
        else:
            amp, cls = "Distribuição ampla", "selo-azul"
        selos = [ui.span(amp, class_=f"selo {cls}")]
        selos.append(ui.span("Só registrada no Brasil", class_="selo selo-verde") if e.so_no_brasil
                     else ui.span("Também fora do Brasil", class_="selo selo-neutro"))
        selos.append(ui.span("Já achada com o parasita", class_="selo selo-alerta") if e.infeccao_natural
                     else ui.span("Nunca achada com o parasita", class_="selo selo-neutro"))
        regioes = sorted({UF_REGIAO[u] for u in o.uf}, key=REGIOES.index)
        paises = [p.strip() for p in str(e.fora_do_brasil).replace(" e ", ", ").split(",")] \
            if isinstance(e.fora_do_brasil, str) else []
        return ui.div(
            ui.div(e.genero, class_="ficha-genero"),
            ui.h3(ui.HTML(italico(nome)), class_="ficha-nome"),
            ui.div(*selos, class_="selos"),
            ui.div(
                ui.div(ui.span(str(n), class_="big"), ui.span(" de 27 estados", class_="muted-sm")),
                ui.div(ui.div(class_="barra-fill", style=f"width:{n / 27 * 100:.0f}%"), class_="barra"),
                ui.p(f"{n_atual} com registro atual" + (f" · {n - n_atual} só com registro antigo" if n != n_atual else ""),
                     class_="nota"),
                class_="ficha-bloco",
            ),
            ui.div(ui.div("Regiões", class_="rotulo"),
                   ui.div(*[ui.span(r, class_="tag") for r in regioes], class_="chips"), class_="ficha-bloco"),
            ui.div(ui.div("Estados", class_="rotulo"),
                   ui.div(*[ui.tags.button(u, class_="tag tag-uf" + (" tag-hist" if s == "histórico" else ""),
                                           title=UF_NOME[u], type="button", **{"data-uf": u})
                            for u, s in sorted(zip(o.uf, o.situacao), key=lambda x: ORDEM_UF.index(x[0]))],
                          class_="chips"), class_="ficha-bloco"),
            ui.div(ui.div("Fora do Brasil", class_="rotulo"),
                   ui.div(*[ui.span(p, class_="tag") for p in paises], class_="chips") if paises
                   else ui.p("Nenhum registro fora do Brasil na ficha.", class_="nota"),
                   class_="ficha-bloco"),
        )

    @render_echarts
    def mapa_especie():
        th = t()
        nome = especie_atual()
        sit = OCO[OCO.especie == nome].set_index("uf").situacao
        itens = [{"uf": x.uf, "valor": 0 if x.uf not in sit.index else (1 if sit[x.uf] == "histórico" else 2),
                  "dica": f"<b>{x.nome}</b><br>" + SITUACAO_TXT.get(sit.get(x.uf), "sem registro")
                          + "<br><span style='opacity:.65'>Clique para ver o estado no Panorama</span>"}
                 for x in UFS.itertuples()]
        return opcao_mapa(th, itens, visual_presenca(th, left=10, bottom=14), clique="ir_uf")

    @render.ui
    def coocorrencia():
        nome = especie_atual()
        a = UFS_DA_ESPECIE[nome]
        sims = []
        for outra, b in UFS_DA_ESPECIE.items():
            if outra != nome and a & b:
                sims.append((len(a & b) / len(a | b), outra, len(a & b)))
        sims.sort(reverse=True)
        if not sims:
            return ui.p("Nenhuma outra espécie divide estados com esta.", class_="text-muted")
        linhas = [ui.div(
            chip_especie(o),
            ui.div(ui.div(class_="barra-fill", style=f"width:{s * 100:.0f}%"), class_="barra barra-sm"),
            ui.span(f"{s * 100:.0f}% dos estados coincidem · {n_estados(k)} em comum", class_="muted-sm"),
            class_="sim-linha",
        ) for s, o, k in sims[:8]]
        return ui.div(*linhas)

    @render.ui
    def texto_livro():
        e = ESP_IDX.loc[especie_atual()]
        return ui.div(
            ui.tags.blockquote(f"Distribuição: {e.distribuicao_texto}", class_="citacao"),
            ui.p("Galvão & Gurgel-Gonçalves (2014), cap. 8.", class_="nota"),
        )

    # =============================================================== COMPARAR
    @render.ui
    def comparacao():
        a, b = input.uf_a(), input.uf_b()
        if not a or not b:
            return None
        o = oco_f()
        sa, sb = set(o[o.uf == a].especie), set(o[o.uf == b].especie)
        so_a, ambos, so_b = sorted(sa - sb), sorted(sa & sb), sorted(sb - sa)
        jac = len(sa & sb) / len(sa | sb) if sa | sb else 0

        def coluna(titulo, itens, classe):
            return ui.card(
                ui.card_header(titulo, ui.span(str(len(itens)), class_=f"contagem {classe}")),
                ui.div(*[chip_especie(x) for x in itens], class_="chips") if itens
                else ui.p("—", class_="text-muted"),
            )

        return ui.div(
            ui.div(
                ui.div(ui.span(f"{jac * 100:.0f}%", class_="big"), class_="sim-valor"),
                ui.div(ui.tags.b(f"{UF_NOME[a]} e {UF_NOME[b]}"),
                       ui.p(f"têm {len(ambos)} espécies em comum, de {len(sa | sb)} que aparecem em pelo menos "
                            "um dos dois. Essa proporção é a semelhança entre eles.", class_="mb-0 muted-sm")),
                class_="sim-topo",
            ),
            ui.layout_columns(
                coluna(f"Só em {UF_NOME[a]}", so_a, "c-a"),
                coluna("Nos dois", ambos, "c-ab"),
                coluna(f"Só em {UF_NOME[b]}", so_b, "c-b"),
                col_widths=[4, 4, 4],
            ),
        )

    @render_echarts
    def similaridade():
        th = t()
        o = oco_f()
        conj = {u: set(o[o.uf == u].especie) for u in ORDEM_UF}
        a, b = input.uf_a(), input.uf_b()
        dados = []
        for yi, u in enumerate(ORDEM_UF):
            for xi, v in enumerate(ORDEM_UF):
                if u == v:
                    continue
                uni = conj[u] | conj[v]
                s = len(conj[u] & conj[v]) / len(uni) if uni else 0
                d = {"value": [xi, yi, round(s, 4)], "clique": [u, v],
                     "dica": f"<b>{UF_NOME[u]} × {UF_NOME[v]}</b><br>{s * 100:.0f}% · "
                             f"{len(conj[u] & conj[v])} em comum"}
                if {u, v} == {a, b}:
                    d["itemStyle"] = {"borderColor": th["texto"], "borderWidth": 2}
                dados.append(d)
        dados.sort(key=lambda d: "itemStyle" in d)  # par escolhido por último: a borda fica por cima
        return base(
            th, __clique__="par_uf",
            grid={"left": 4, "right": 76, "top": 4, "bottom": 4, "containLabel": True},
            xAxis=eixo_cat(th, ORDEM_UF, position="top", splitArea={"show": False},
                           axisLabel={"fontSize": 11}),
            yAxis=eixo_cat(th, ORDEM_UF, inverse=True, axisLabel={"fontSize": 11}),
            visualMap=legenda_visual(th, type="continuous", min=0, max=1, inRange={"color": th["seq"]},
                                     formatter=PCT, right=4, top="middle", calculable=False,
                                     text=["mais parecidos", "nada em comum"]),
            series=[{"type": "heatmap", "data": dados,
                     "itemStyle": {"borderColor": th["borda"], "borderWidth": 1.5, "borderRadius": 3},
                     "emphasis": {"itemStyle": {"borderColor": th["texto"], "borderWidth": 2}}}],
        )

    # =============================================================== DADOS
    @render_echarts
    def matriz():
        th, o = t(), oco_f()
        esp = o.groupby("especie").uf.nunique().sort_values(kind="stable").index.tolist()
        if not esp:
            return {"__mensagem__": "Nenhuma espécie com os filtros atuais."}
        val = {"atual": 2, "atual (foco residual)": 2, "histórico": 1}
        rot = {0: "sem registro", 1: "só registro antigo", 2: "presente"}
        m = (o.assign(v=o.situacao.map(val)).pivot_table(index="especie", columns="uf", values="v", aggfunc="max")
             .reindex(index=esp, columns=ORDEM_UF).fillna(0).astype(int))
        dados = [{"value": [xi, yi, int(m.iat[yi, xi])], "clique": nome,
                  "dica": f"<i>{nome}</i> · {UF_NOME[uf]}<br>{rot[int(m.iat[yi, xi])]}"}
                 for yi, nome in enumerate(esp) for xi, uf in enumerate(ORDEM_UF)]
        return base(
            th, __clique__="ver_especie", __altura__=max(320, 17 * len(esp) + 90),
            # margem fixa: o containLabel mede mal o itálico e cortava os nomes longos
            grid={"left": 196, "right": 8, "top": 52, "bottom": 4},
            xAxis=eixo_cat(th, ORDEM_UF, position="top", axisLabel={"fontSize": 11}),
            yAxis=eixo_cat(th, esp, triggerEvent=True,
                           axisLabel={"fontStyle": "italic", "fontSize": 11}),
            visualMap=visual_presenca(th, orient="horizontal", top=0, right=8),
            series=[{"type": "heatmap", "data": dados,
                     "itemStyle": {"borderColor": th["borda"], "borderWidth": 2, "borderRadius": 3},
                     "emphasis": {"itemStyle": {"borderColor": th["texto"], "borderWidth": 1.5}}}],
        )

    @reactive.calc
    def tabela_df() -> pd.DataFrame:
        o = oco_f()
        e = especies_f()
        e = e[e.especie.isin(o.especie)]
        return pd.DataFrame({
            "Espécie": e.especie,
            "Gênero": e.genero,
            "Nº de estados": e.especie.map(o.groupby("especie").uf.nunique()),
            "Estados": e.especie.map(o.groupby("especie").uf.apply(lambda s: ", ".join(sorted(s)))),
            "Fora do Brasil": e.fora_do_brasil.fillna("—"),
            "Já achada com o parasita": e.infeccao_natural.map({True: "sim", False: "sem registro"}),
        }).sort_values("Nº de estados", ascending=False)

    @render.data_frame
    def tabela():
        return render.DataGrid(tabela_df(), filters=True, height="440px", width="100%")

    @render.download(filename="triatomineos_por_uf.csv")
    def baixar():
        buf = io.StringIO()
        oco_f().merge(UFS[["uf", "nome", "regiao"]], on="uf").merge(
            ESP[["especie", "genero", "so_no_brasil", "infeccao_natural"]], on="especie"
        ).to_csv(buf, index=False)
        yield buf.getvalue().encode("utf-8-sig")

    @render.data_frame
    def divergencias():
        d = DIV.rename(columns={"especie": "Espécie", "n_ufs_tabela": "UFs na Tabela 8.1",
                                "n_ufs_ficha": "UFs na ficha", "texto_ficha": "Texto da ficha"})
        return render.DataGrid(d, width="100%")


app = App(app_ui, server, static_assets={"/static": AQUI / "www", "/geo": DATA})
