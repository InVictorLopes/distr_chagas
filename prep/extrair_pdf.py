# ==============================================================================
# Chagas | prep/extrair_pdf.py
# Extrai a distribuição por UF das 65 espécies de triatomíneos (barbeiros) do
# capítulo 8 "Vetores conhecidos no Brasil" (Galvão & Gurgel-Gonçalves, 2014,
# in: Galvão, C. (org.) Vetores da doença de Chagas no Brasil. SBZ/SciELO Books).
#
# Fonte primária: o campo "Distribuição:" de cada ficha de espécie.
# A Tabela 8.1 do livro é usada só para conferência (o próprio livro diverge
# entre tabela e fichas em algumas espécies; as divergências vão para
# data/divergencias.csv e aparecem no painel).
#
# Rodar:  python prep/extrair_pdf.py "C:/caminho/galvao-9788598203096-08.pdf"
# Saída:  data/ocorrencias.csv, data/especies.csv, data/divergencias.csv
# ==============================================================================

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
import pypdf

AQUI = Path(__file__).resolve().parent.parent
DATA = AQUI / "data"

UF = {
    "Acre": "AC", "Alagoas": "AL", "Amazonas": "AM", "Amapá": "AP", "Bahia": "BA", "Ceará": "CE",
    "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA",
    "Minas Gerais": "MG", "Mato Grosso do Sul": "MS", "Mato Grosso": "MT", "Pará": "PA",
    "Paraíba": "PB", "Pernambuco": "PE", "Piauí": "PI", "Paraná": "PR", "Rio de Janeiro": "RJ",
    "Rio Grande do Norte": "RN", "Rondônia": "RO", "Roraima": "RR", "Rio Grande do Sul": "RS",
    "Sergipe": "SE", "São Paulo": "SP", "Santa Catarina": "SC", "Tocantins": "TO",
}
# Espécies que o livro lista como NÃO encontradas naturalmente infectadas por tripanosomatídeos
SEM_INFECCAO = {
    "Alberprosenia malheiroi", "Belminus laportei", "Microtriatoma trinidadensis", "Panstrongylus diasi",
    "Panstrongylus lenti", "Parabelminus yurupucu", "Rhodnius amazonicus", "Triatoma baratai",
    "Triatoma jatai", "Triatoma pintodiasi",
}
# Registros que a ficha marca como históricos / ocasionais (espécie, UF)
HISTORICO = {("Panstrongylus megistus", "PA"), ("Psammolestes tertius", "PA")}
# Correções de grafia da tabela
GRAFIA = {"Alberprosenia malheroi": "Alberprosenia malheiroi", "Triatoma wygodzinsky": "Triatoma wygodzinskyi"}


def ufs_no_texto(s: str) -> list[str]:
    """Acha nomes de UF num trecho, tolerando espaços quebrados pela extração ('Pa raná')."""
    z = s.replace(" ", "")
    achadas = []
    for nome in sorted(UF, key=len, reverse=True):  # 'Mato Grosso do Sul' antes de 'Mato Grosso'
        k = nome.replace(" ", "")
        if k in z:
            achadas.append(UF[nome])
            z = z.replace(k, "#")
    return sorted(achadas)


def limpar(s: str) -> str:
    s = re.sub(r"-\s*\n\s*", "", s)
    return re.sub(r"\s+", " ", s).strip()


def main(pdf: str) -> None:
    texto = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(pdf).pages)

    # ---- Tabela 8.1 (ordem das espécies + total de UFs, para conferência)
    i, j = texto.index("Espécies AC AL"), texto.index("Total 2 7 10")
    linhas, genero = [], None
    for ln in texto[i:j].splitlines()[1:]:
        m = re.match(r"(.+?)\s+((?:•\s*)+)(\d+)$", ln.strip())
        if not m:
            continue
        nome = m.group(1).strip()
        g, ep = nome.split(" ", 1)
        if g.endswith("."):
            g = genero
        genero = g
        nome = GRAFIA.get(f"{g} {ep}", f"{g} {ep}")
        linhas.append((nome, int(m.group(3))))

    # ---- Fichas: blocos "Distribuição:" e "Distribuição fora do Brasil:" na mesma ordem
    corpo = texto[j:]
    marcas = list(re.finditer(r"Distribui[çc][ãa]o\s*(?:geogr[áa]fica)?\s*:", corpo))
    assert len(marcas) == len(linhas) == 65, (len(marcas), len(linhas))

    ocorr, especies, diverg = [], [], []
    for k, ((nome, n_tab), m) in enumerate(zip(linhas, marcas)):
        fim = marcas[k + 1].start() if k + 1 < len(marcas) else len(corpo)
        trecho = corpo[m.end():fim]
        br = re.split(r"Distribui[çc][ãa]o fora|\n\s*\d+\s*\n|Vetores conhecidos|Curiosidades|Habitat", trecho)[0]
        br = limpar(br)
        fora = ""
        mf = re.search(r"Distribui[çc][ãa]o fora do Brasil\s*:(.*?)(?:\n\s*\d+\s*\n|Vetores conhecidos|$)", trecho, re.S)
        if mf:
            fora = limpar(mf.group(1)).rstrip(".")

        if nome == "Triatoma infestans":  # ficha separa distribuição atual x anterior ao controle
            atual, antes = br.split("Antes do sucesso", 1)
            ufs_atual = ufs_no_texto(atual)
            for uf in ufs_no_texto(antes):
                ocorr.append((nome, uf, "atual (foco residual)" if uf in ufs_atual else "histórico"))
            ufs = ufs_no_texto(antes)
        else:
            ufs = ufs_no_texto(br)
            for uf in ufs:
                ocorr.append((nome, uf, "histórico" if (nome, uf) in HISTORICO else "atual"))

        if len(ufs) != n_tab:
            diverg.append((nome, n_tab, len(ufs), br))
        especies.append({
            "especie": nome,
            "genero": nome.split()[0],
            "n_ufs": len(ufs),
            "n_ufs_tabela": n_tab,
            "fora_do_brasil": fora,
            "so_no_brasil": fora == "",
            "infeccao_natural": nome not in SEM_INFECCAO,
            "distribuicao_texto": br,
        })

    DATA.mkdir(exist_ok=True)
    pd.DataFrame(ocorr, columns=["especie", "uf", "situacao"]).to_csv(DATA / "ocorrencias.csv", index=False)
    pd.DataFrame(especies).to_csv(DATA / "especies.csv", index=False)
    pd.DataFrame(diverg, columns=["especie", "n_ufs_tabela", "n_ufs_ficha", "texto_ficha"]).to_csv(
        DATA / "divergencias.csv", index=False)
    print(f"{len(especies)} espécies, {len(ocorr)} ocorrências espécie×UF, {len(diverg)} divergências tabela×ficha")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / "Documents" / "galvao-9788598203096-08.pdf"))
