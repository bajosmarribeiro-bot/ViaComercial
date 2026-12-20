import base64
from pathlib import Path

import streamlit as st

APP_NAME = "ViaComercial"
APP_SUBTITLE = "Prospecção, Rotas & Gestão de Campo"

DIR_ASSETS = Path(__file__).resolve().parent / "assets"
LOGO_DARK = DIR_ASSETS / "viacomercial_dark.png"
LOGO_ICON = DIR_ASSETS / "viacomercial_icon.png"
LOGO_LIGHT = DIR_ASSETS / "viacomercial_light.png"

TOKENS_ESCURO = """
<style>
:root {
    color-scheme: dark;
    --cor-fundo: #0B0F19;
    --cor-card: #111827;
    --cor-borda: #1F293D;
    --cor-acento: #25D366;
    --cor-acento-2: #6366F1;
    --cor-ambar: #F59E0B;
    --cor-texto: #F5F7FA;
    --cor-texto-secundario: #8B97AC;
    --cor-texto-terciario: #6B7686;
    --cor-sidebar: #0D1320;
    --cor-expander: #131B2E;
    --cor-input-bg: #1C2436;
    --cor-sombra: rgba(0, 0, 0, 0.25);
}
</style>
"""

TOKENS_CLARO = """
<style>
:root {
    color-scheme: light;
    --cor-fundo: #F2F4F8;
    --cor-card: #FFFFFF;
    --cor-borda: #DCE2EC;
    --cor-acento: #1E9E57;
    --cor-acento-2: #4F46E5;
    --cor-ambar: #B45309;
    --cor-texto: #101828;
    --cor-texto-secundario: #5B6472;
    --cor-texto-terciario: #808A99;
    --cor-sidebar: #FFFFFF;
    --cor-expander: #F7F9FC;
    --cor-input-bg: #F3F5F9;
    --cor-sombra: rgba(16, 24, 40, 0.08);
}
</style>
"""

CSS_BASE = """
<style>
.stApp {
    background-color: var(--cor-fundo);
}

#MainMenu, footer, [data-testid="stToolbarActions"] {
    visibility: hidden;
}

[data-testid="stHeader"] {
    background-color: var(--cor-fundo) !important;
}

section[data-testid="stSidebar"] {
    background-color: var(--cor-sidebar);
    border-right: 1px solid var(--cor-borda);
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: var(--cor-card);
    border: 1px solid var(--cor-borda);
    border-radius: 14px;
    box-shadow: 0 2px 6px var(--cor-sombra);
}

div[data-testid="stExpander"] details {
    background-color: var(--cor-expander);
    border: 1px solid var(--cor-borda);
    border-radius: 12px;
}

div[data-testid="stExpander"] details summary {
    background-color: var(--cor-expander) !important;
}

.lead-card-nome {
    font-size: 1.0rem;
    font-weight: 600;
    color: var(--cor-texto);
}

.lead-card-meta {
    color: var(--cor-texto-secundario);
    font-size: 0.82rem;
}

.lead-card-endereco {
    color: var(--cor-texto-terciario);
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
    color: var(--cor-texto);
}

.kpi-rotulo {
    color: var(--cor-texto-secundario);
    font-size: 0.8rem;
}

.kpi-icone {
    font-size: 1.3rem;
}

/* botões de pílula (st.pills) */
div[data-testid="stPills"] label {
    border-radius: 999px !important;
}

/* indicador nativo de rádio/checkbox acompanha o tema */
input[type="radio"], input[type="checkbox"] {
    accent-color: var(--cor-acento-2);
}

/* caixa desenhada do st.checkbox quando desmarcada (não é um
   <input> nativo, então accent-color sozinho não alcança) */
[data-testid="stCheckbox"] label:has(input:not(:checked)) > div:not([data-testid]) {
    background-color: var(--cor-input-bg) !important;
    border: 1px solid var(--cor-borda) !important;
}

/* texto padrão do app acompanha o tema (inclui diálogos/popovers,
   que são renderizados fora de .stApp) */
.stApp, p, li, span,
h1, h2, h3, h4, h5, h6 {
    color: var(--cor-texto);
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
    color: var(--cor-texto-secundario) !important;
}
[data-testid="stWidgetLabel"] p {
    color: var(--cor-texto-secundario) !important;
}

/* widgets nativos (campos de texto, número, data, seleção) acompanham o tema,
   independente do tema claro/escuro do navegador do visitante */
[class*="react-aria-"] > div,
[data-testid="stDateInputField"],
[data-testid="stNumberInputField"],
[data-testid="stTextInputField"],
[data-testid="stTextAreaRootElement"] {
    background-color: var(--cor-input-bg) !important;
    border-color: var(--cor-borda) !important;
}
[class*="react-aria-"] input,
[class*="react-aria-"] textarea,
[class*="react-aria-"] [role="spinbutton"],
[class*="react-aria-"] [role="group"],
[class*="react-aria-"] button {
    color: var(--cor-texto) !important;
}
[data-testid="stSelectboxVirtualDropdown"] {
    background-color: var(--cor-card) !important;
    border: 1px solid var(--cor-borda) !important;
}
[data-testid="stSelectboxVirtualDropdown"] [role="option"] {
    color: var(--cor-texto) !important;
}

[data-testid="stBaseButton-secondary"],
[data-testid="stBaseLinkButton-secondary"] {
    background-color: var(--cor-card) !important;
    color: var(--cor-texto) !important;
    border: 1px solid var(--cor-borda) !important;
}

[data-testid="stButtonGroup"] [role="radio"],
[data-testid="stRadioGroup"] [role="radio"] {
    background-color: var(--cor-card) !important;
    color: var(--cor-texto) !important;
    border-color: var(--cor-borda) !important;
}

[data-testid="stPopover"] > div,
[data-testid="stPopoverBody"] {
    background-color: var(--cor-card) !important;
    border: 1px solid var(--cor-borda) !important;
}

[data-testid="stDialog"] > div,
[data-testid="stDialog"] > div > div {
    background-color: var(--cor-fundo) !important;
}

[data-testid="stAlertContainer"] {
    border: 1px solid var(--cor-borda);
}

[data-testid="stDataFrame"] {
    background-color: var(--cor-card) !important;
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
    st.session_state.setdefault("tema_ui", "escuro")
    tokens = TOKENS_CLARO if st.session_state["tema_ui"] == "claro" else TOKENS_ESCURO
    st.markdown(tokens, unsafe_allow_html=True)
    st.markdown(CSS_BASE, unsafe_allow_html=True)


def logo_topo():
    """Logo do topo (sidebar/cabeçalho): escura no tema escuro, clara no tema claro."""
    return LOGO_LIGHT if st.session_state.get("tema_ui") == "claro" else LOGO_DARK


def _corrigir_tema_vazio():
    """Evita ficar sem tema selecionado se o usuário clicar de novo
    na opção já ativa (st.segmented_control permite desmarcar)."""
    if st.session_state.get("tema_ui") is None:
        st.session_state["tema_ui"] = "escuro"


def seletor_tema():
    st.segmented_control(
        "Tema",
        ["escuro", "claro"],
        key="tema_ui",
        label_visibility="collapsed",
        format_func=lambda v: "🌙 Escuro" if v == "escuro" else "☀️ Claro",
        on_change=_corrigir_tema_vazio,
    )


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


def kpi_card_html(icone, valor, rotulo, cor_valor=None):
    cor_valor = cor_valor or "var(--cor-texto)"
    return (
        '<div class="kpi-card">'
        f'<div class="kpi-topo"><span class="kpi-icone">{icone}</span>'
        f'<span class="kpi-valor" style="color:{cor_valor};">{valor}</span></div>'
        f'<div class="kpi-rotulo">{rotulo}</div>'
        "</div>"
    )
