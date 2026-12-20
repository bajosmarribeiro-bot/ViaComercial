from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import streamlit as st

CSV_MUNICIPIOS = Path(__file__).parent / "dados" / "municipios_brasil.csv"

RAIO_TERRA_KM = 6371.0

OPCOES_POPULACAO_MINIMA = {
    "Todas": 0,
    "> 20.000 hab": 20_000,
    "> 50.000 hab": 50_000,
    "> 100.000 hab": 100_000,
}


@st.cache_data
def carregar_municipios():
    df = pd.read_csv(CSV_MUNICIPIOS, encoding="utf-8-sig")
    df["cidade_uf"] = df["nome_cidade"] + " - " + df["uf"]
    return df


def listar_opcoes_cidade_origem():
    df = carregar_municipios()
    return sorted(df["cidade_uf"].tolist())


def listar_ufs():
    df = carregar_municipios()
    return sorted(df["uf"].unique().tolist())


def classificar_porte(populacao):
    if pd.isna(populacao):
        return "Pequeno Porte"
    if populacao >= 100_000:
        return "Pólo Regional"
    if populacao >= 20_000:
        return "Médio Porte"
    return "Pequeno Porte"


def _haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * RAIO_TERRA_KM * np.arcsin(np.sqrt(a))


def buscar_cidades_no_raio(cidade_origem_uf, ufs_destino, raio_km, populacao_minima):
    """Retorna as cidades (exceto a origem) dentro do raio, nos estados
    escolhidos, com população >= populacao_minima, já com distância e porte."""
    df = carregar_municipios()
    origem = df[df["cidade_uf"] == cidade_origem_uf]
    if origem.empty:
        return pd.DataFrame()
    origem = origem.iloc[0]

    candidatas = df[df["cidade_uf"] != cidade_origem_uf].copy()
    if ufs_destino:
        candidatas = candidatas[candidatas["uf"].isin(ufs_destino)]
    if populacao_minima:
        candidatas = candidatas[candidatas["populacao_estimada"] >= populacao_minima]

    candidatas["distancia_km"] = _haversine_km(
        origem["latitude"], origem["longitude"], candidatas["latitude"], candidatas["longitude"]
    )
    candidatas = candidatas[candidatas["distancia_km"] <= raio_km]
    candidatas["porte"] = candidatas["populacao_estimada"].apply(classificar_porte)

    return candidatas[["cidade_uf", "uf", "distancia_km", "populacao_estimada", "porte"]].reset_index(drop=True)


def _coordenadas(cidade_uf):
    df = carregar_municipios()
    linha = df[df["cidade_uf"] == cidade_uf].iloc[0]
    return linha["latitude"], linha["longitude"]


def _nome_sem_uf(cidade_uf):
    return cidade_uf.split(" - ")[0]


def ordenar_rota_otimizada(origem_uf, cidades_uf):
    """Ordena as cidades por vizinho mais próximo a partir da origem, pra
    evitar ziguezague — é uma heurística gulosa, não a rota matematicamente
    ótima, mas evita o zigue-zague óbvio."""
    restantes = list(cidades_uf)
    lat_atual, lon_atual = _coordenadas(origem_uf)
    ordem = []
    while restantes:
        distancias = [
            (_haversine_km(lat_atual, lon_atual, *_coordenadas(c)), c) for c in restantes
        ]
        distancias.sort(key=lambda item: item[0])
        _, proxima = distancias[0]
        ordem.append(proxima)
        lat_atual, lon_atual = _coordenadas(proxima)
        restantes.remove(proxima)
    return ordem


def resumo_itinerario(origem_uf, ordem, circular):
    """Retorna (texto do itinerário, distância total em km)."""
    pontos = [origem_uf] + list(ordem) + ([origem_uf] if circular else [])
    nomes = [_nome_sem_uf(origem_uf)]
    total_km = 0.0
    for i in range(len(pontos) - 1):
        lat_a, lon_a = _coordenadas(pontos[i])
        lat_b, lon_b = _coordenadas(pontos[i + 1])
        distancia = _haversine_km(lat_a, lon_a, lat_b, lon_b)
        total_km += distancia
        nomes.append(f"{_nome_sem_uf(pontos[i + 1])} ({distancia:.0f} km)")
    return " ➔ ".join(nomes), total_km


def link_itinerario_google_maps(origem_uf, ordem, circular):
    def termo(cidade_uf):
        nome, uf = cidade_uf.split(" - ")
        return quote(f"{nome}, {uf}, Brasil")

    origem_txt = termo(origem_uf)
    if circular:
        destino_txt = origem_txt
        paradas = ordem
    else:
        destino_txt = termo(ordem[-1])
        paradas = ordem[:-1]

    url = f"https://www.google.com/maps/dir/?api=1&origin={origem_txt}&destination={destino_txt}"
    if paradas:
        url += "&waypoints=" + "|".join(termo(c) for c in paradas)
    url += "&travelmode=driving"
    return url
