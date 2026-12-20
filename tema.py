import base64
from pathlib import Path

import streamlit as st

APP_NAME = "ViaComercial"
APP_SUBTITLE = "Prospecção, Rotas & Gestão de Campo"

DIR_ASSETS = Path(__file__).resolve().parent / "assets"
LOGO_DARK = DIR_ASSETS / "viacomercial_dark.png"
LOGO_ICON = DIR_ASSETS / "viacomercial_icon.png"
LOGO_LIGHT = DIR_ASSETS / "viacomercial_light.png"

CSS_DARK = """
<style>
:root {
    --cor-fundo: #0B0F19;
    --cor-card: #111827;
    --cor-borda: #1F293D;
    --cor-acento: #25D366;
    --cor-acento-2: #6366F1;
    --cor-ambar: #F59E0B;
}

.stApp {
    background-color: var(--cor-fundo);
}

#MainMenu, footer, [data-testid="stToolbarActions"] {
    visibility: hidden;
}

section[data-testid="stSidebar"] {
    background-color: #0D1320;
    border-right: 1px solid var(--cor-borda);
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: var(--cor-card);
    border: 1px solid var(--cor-borda);
    border-radius: 14px;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);
}

div[data-testid="stExpander"] details {
    background-color: #131B2E;
    border: 1px solid var(--cor-borda);
    border-radius: 12px;
}

.lead-card-nome {
    font-size: 1.0rem;
    font-weight: 600;
    color: #F5F7FA;
}

.lead-card-meta {
    color: #8B97AC;
    font-size: 0.82rem;
}

.lead-card-endereco {
    color: #6B7686;
    font-size: 0.78rem;
}

.badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    border: 1px solid var(--cor-borda);
    white-space: nowrap;
}

.kpi-card {
    background-color: var(--cor-card);
    border: 1px solid var(--cor-borda);
    border-radius: 12px;
    padding: 14px 16px;
}

.kpi-topo {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.kpi-valor {
    font-size: 1.6rem;
    font-weight: 700;
    color: #F5F7FA;
}

.kpi-rotulo {
    color: #8B97AC;
    font-size: 0.8rem;
}

.kpi-icone {
    font-size: 1.3rem;
}

/* botões de pílula (st.pills) */
div[data-testid="stPills"] label {
    border-radius: 999px !important;
}

/* --- Responsividade mobile/tablet (iPhone 11 e similares) --- */

[data-testid='stDialog'] > div > div {
    max-width: 900px;
    width: 92vw;
}

@media (min-width: 768px) {
    [data-testid='stDialog'] > div > div {
        max-width: 920px;
    }
}

@media (max-width: 640px) {
    .stApp, .block-container {
        max-width: 100%;
        overflow-x: hidden;
    }

    .block-container {
        padding-left: calc(0.75rem + env(safe-area-inset-left));
        padding-right: calc(0.75rem + env(safe-area-inset-right));
        padding-top: calc(1rem + env(safe-area-inset-top));
        padding-bottom: calc(1rem + env(safe-area-inset-bottom));
    }

    [data-testid='stDialog'] > div > div {
        width: 96vw;
        max-width: 96vw;
        max-height: 88dvh;
        overflow-y: auto;
    }

    /* grade fluida de 2 colunas pros KPIs do Financeiro */
    [class*="st-key-fin_kpis"] [data-testid="stHorizontalBlock"],
    [class*="st-key-nl_faixa_datas"] [data-testid="stHorizontalBlock"] {
        display: grid !important;
        grid-template-columns: 1fr 1fr;
        gap: 10px;
    }
    [class*="st-key-fin_kpis"] [data-testid="stColumn"],
    [class*="st-key-nl_faixa_datas"] [data-testid="stColumn"] {
        width: 100% !important;
        flex: unset !important;
        min-width: 0 !important;
    }

    /* extrato com rolagem horizontal isolada, sem empurrar a página */
    [class*="st-key-fin_extrato_tabela"] {
        overflow-x: auto;
        -webkit-overflow-scrolling: touch;
    }
    [class*="st-key-fin_extrato_tabela"] [data-testid="stHorizontalBlock"] {
        flex-wrap: nowrap !important;
        width: 700px !important;
    }

    /* área de toque confortável pro menu de ações (⋮) */
    [data-testid="stPopover"] button {
        min-height: 44px;
    }
}
</style>
"""

BADGES_STATUS = {
    "Novo": ("🟡", "#FBBF24"),
    "Em Contato": ("🔵", "#60A5FA"),
    "Com Interesse": ("🟢", "#25D366"),
    "Visita Agendada": ("🟣", "#A78BFA"),
    "Sem Interesse": ("⚪", "#8B97AC"),
}

OPCOES_STATUS = list(BADGES_STATUS.keys())

CORES_PRIORIDADE = {
    "Alta": "#F59E0B",
    "Normal": "#8B97AC",
}

COR_CONTACTADO = "#2DD4BF"


def injetar_css():
    st.markdown(CSS_DARK, unsafe_allow_html=True)


def imagem_base64(caminho):
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode()


def badge_status_html(status):
    emoji, cor = BADGES_STATUS.get(status, ("🟡", "#FBBF24"))
    return (
        f'<span class="badge" style="color:{cor}; border-color:{cor}44;">'
        f"{emoji} {status}</span>"
    )


def badge_prioridade_html(prioridade):
    cor = CORES_PRIORIDADE.get(prioridade, CORES_PRIORIDADE["Normal"])
    texto = "ALTA" if prioridade == "Alta" else "NORMAL"
    return f'<span class="badge" style="color:{cor}; border-color:{cor}44;">{texto}</span>'


def badge_topo_html(status, prioridade):
    """Badge do topo do card: CONTACTADO (se já saiu de 'Novo') tem
    prioridade sobre o badge de prioridade."""
    if status and status != "Novo":
        return (
            f'<span class="badge" style="color:{COR_CONTACTADO}; '
            f'border-color:{COR_CONTACTADO}44;">CONTACTADO</span>'
        )
    return badge_prioridade_html(prioridade)


def kpi_card_html(icone, valor, rotulo, cor_valor="#F5F7FA"):
    return (
        '<div class="kpi-card">'
        f'<div class="kpi-topo"><span class="kpi-icone">{icone}</span>'
        f'<span class="kpi-valor" style="color:{cor_valor};">{valor}</span></div>'
        f'<div class="kpi-rotulo">{rotulo}</div>'
        "</div>"
    )
