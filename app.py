import streamlit as st

import auth
import db
from tema import APP_NAME, APP_SUBTITLE, injetar_css

st.set_page_config(page_title=APP_NAME, layout="wide")
injetar_css()
auth.exigir_login()
db.iniciar_banco()

pagina_leads = st.Page("paginas/leads.py", title="Leads", icon="📋")
pagina_busca = st.Page("paginas/nova_busca.py", title="Nova busca", icon="🔍")
pagina_financeiro = st.Page("paginas/financeiro.py", title="Financeiro", icon="💰")
pagina_veiculo = st.Page("paginas/veiculo.py", title="Veículo & Financeiro", icon="🚗")

pagina_atual = st.navigation(
    [pagina_leads, pagina_busca, pagina_financeiro, pagina_veiculo], position="hidden"
)

with st.sidebar:
    st.markdown(
        '<div style="display:flex; align-items:center; gap:10px; margin-bottom:20px;">'
        '<div style="width:38px; height:38px; border-radius:10px; background:#6366F1;'
        ' display:flex; align-items:center; justify-content:center; font-size:1.2rem;">📍</div>'
        f'<div><div style="font-weight:700; color:#F5F7FA; line-height:1.1;">{APP_NAME}</div>'
        f'<div style="font-size:0.72rem; color:#8B97AC;">{APP_SUBTITLE}</div></div>'
        "</div>",
        unsafe_allow_html=True,
    )

    st.page_link(pagina_leads, label="Leads", icon="📋")
    st.page_link(pagina_busca, label="Nova busca", icon="🔍")
    st.page_link(pagina_financeiro, label="Financeiro", icon="💰")
    st.page_link(pagina_veiculo, label="Veículo & Financeiro", icon="🚗")

    st.markdown("<hr style='border-color:#1F293D; margin:18px 0;'>", unsafe_allow_html=True)
    auth.botao_sair()

    st.markdown("<hr style='border-color:#1F293D; margin:18px 0;'>", unsafe_allow_html=True)

    buscas_recentes = db.listar_buscas().head(5)
    if not buscas_recentes.empty:
        linha = buscas_recentes.iloc[0]
        nome_ultima = linha["nome_campanha"] or f"{linha['termo']} - {linha['cidade']}"
        st.markdown(
            '<div class="kpi-card" style="font-size:0.8rem;">'
            '<div style="color:#25D366;">● Última busca</div>'
            f'<div style="color:#F5F7FA; font-weight:600; margin-top:4px;">{nome_ultima}</div>'
            f'<div style="color:#8B97AC;">{linha["criado_em"]}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

        st.markdown(
            '<div style="font-size:0.78rem; color:#8B97AC; margin:14px 0 6px;">HISTÓRICO DE BUSCAS</div>',
            unsafe_allow_html=True,
        )
        for linha in buscas_recentes.itertuples():
            nome_campanha = linha.nome_campanha or f"{linha.termo} - {linha.cidade}"
            if st.button(f"🗂️ {nome_campanha}", key=f"hist_{linha.id}", use_container_width=True):
                st.session_state["forcar_busca_id"] = int(linha.id)
                st.switch_page(pagina_leads)

pagina_atual.run()
