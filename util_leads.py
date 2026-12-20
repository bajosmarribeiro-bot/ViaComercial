import re
from urllib.parse import quote

import pandas as pd

COLUNAS = {
    "title": "Nome",
    "phone": "Telefone",
    "website": "Site",
    "address": "Endereço",
    "neighborhood": "Bairro",
    "totalScore": "Nota",
    "reviewsCount": "Avaliações",
}

SEM_BAIRRO = "Sem bairro identificado"
MAX_PARADAS_ROTA = 24  # limite do Google Maps: 23 waypoints + 1 destino


def digitos_telefone(telefone):
    if pd.isna(telefone) or not str(telefone).strip():
        return ""
    return re.sub(r"\D", "", str(telefone))


def link_whatsapp(telefone, mensagem=None):
    digitos = digitos_telefone(telefone)
    if not digitos:
        return None
    url = f"https://wa.me/{digitos}"
    if mensagem:
        url += f"?text={quote(mensagem)}"
    return url


def destino_do_local(row):
    """Retorna 'lat,lng' se disponível, senão o endereço em texto."""
    local = row.get("location")
    lat = local.get("lat") if isinstance(local, dict) else None
    lng = local.get("lng") if isinstance(local, dict) else None
    if lat is None:
        lat = row.get("lat") or row.get("latitude")
    if lng is None:
        lng = row.get("lng") or row.get("longitude")
    if lat is not None and lng is not None:
        return f"{lat},{lng}"
    endereco = row.get("address")
    if endereco and not pd.isna(endereco):
        return str(endereco)
    return None


def link_rota_individual(destino):
    if not destino:
        return None
    return "https://www.google.com/maps/dir/?api=1&destination=" + quote(destino) + "&travelmode=driving"


def link_rota_bairro(destinos):
    destinos = [d for d in destinos if d]
    if len(destinos) < 2:
        return None
    truncado = len(destinos) > MAX_PARADAS_ROTA
    destinos = destinos[:MAX_PARADAS_ROTA]
    *paradas, ultimo = destinos
    waypoints = "optimize:true|" + "|".join(quote(p) for p in paradas)
    url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&destination={quote(ultimo)}&waypoints={waypoints}&travelmode=driving"
    )
    return url, truncado


def montar_df_final(items):
    """Recebe a lista crua de resultados do Apify e devolve a tabela já pronta,
    com Prioridade, Bairro, Destino (para rotas) e link de rota individual."""
    df = pd.DataFrame(items)

    if "phone" not in df.columns and "phoneUnformatted" in df.columns:
        df["phone"] = df["phoneUnformatted"]
    elif "phone" in df.columns and "phoneUnformatted" in df.columns:
        df["phone"] = df["phone"].fillna(df["phoneUnformatted"])

    for coluna in COLUNAS:
        if coluna not in df.columns:
            df[coluna] = None

    df["Destino"] = df.apply(destino_do_local, axis=1)
    df["Como chegar"] = df["Destino"].apply(link_rota_individual)

    if "placeId" not in df.columns:
        df["placeId"] = None

    df_final = df[list(COLUNAS.keys()) + ["Destino", "Como chegar", "placeId"]].rename(columns=COLUNAS)
    df_final = df_final.rename(columns={"placeId": "PlaceId"})
    df_final["Nota"] = pd.to_numeric(df_final["Nota"], errors="coerce")
    df_final["Avaliações"] = pd.to_numeric(df_final["Avaliações"], errors="coerce")
    df_final["Bairro"] = df_final["Bairro"].fillna("").replace("", SEM_BAIRRO)

    alta_prioridade = (
        df_final["Nota"].isna() | (df_final["Nota"] < 4.5) | (df_final["Avaliações"] < 30)
    )
    df_final.insert(0, "Prioridade", alta_prioridade.map({True: "Alta", False: "Normal"}))

    return df_final
