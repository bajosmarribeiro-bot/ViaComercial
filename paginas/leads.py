from io import BytesIO

import pandas as pd
import streamlit as st

import db
from componente_card import renderizar_card_lead
from tema import APP_NAME, kpi_card_html
from util_leads import MAX_PARADAS_ROTA, SEM_BAIRRO, link_rota_bairro

CARDS_POR_LINHA = 3

area_cabecalho = st.container()

# --- seletor de busca (campanha) ---------------------------------------
buscas_df = db.listar_buscas()
contagem_por_busca = db.contar_leads_por_busca()

ROTULO_TODAS = "Todas as buscas"
mapa_rotulo_para_id = {ROTULO_TODAS: None}
rotulos = [ROTULO_TODAS]
for linha in buscas_df.itertuples():
    nome_campanha = linha.nome_campanha or f"{linha.termo} - {linha.cidade}"
    qtd = contagem_por_busca.get(linha.id, 0)
    data_curta = pd.to_datetime(linha.criado_em).strftime("%d/%m")
    rotulo = f"{nome_campanha} ({qtd} leads - {data_curta})"
    rotulos.append(rotulo)
    mapa_rotulo_para_id[rotulo] = linha.id

# se veio de um redirecionamento da "Nova busca", já seleciona essa campanha
forcar_busca_id = st.session_state.pop("forcar_busca_id", None)
if forcar_busca_id is not None:
    rotulo_alvo = next(
        (rotulo for rotulo, busca_id in mapa_rotulo_para_id.items() if busca_id == forcar_busca_id),
        None,
    )
    if rotulo_alvo:
        st.session_state["busca_selecionada"] = rotulo_alvo

area_kpis = st.container()
st.markdown("#### Lista para qualificar")

col_busca, col_sel = st.columns([3, 2])
with col_busca:
    texto_filtro = st.text_input(
        "Buscar por nome, decisor, bairro ou endereço",
        placeholder="Buscar por nome, decisor, bairro ou endereço",
        label_visibility="collapsed",
    )
with col_sel:
    rotulo_selecionado = st.selectbox(
        "Busca", rotulos, key="busca_selecionada", label_visibility="collapsed"
    )

filtro_rapido = st.pills(
    "Filtro rápido",
    ["Todos", "📱 Com WhatsApp", "⭐ Alta Prioridade", "⏳ Pendentes", "🌐 Com Site"],
    default="Todos",
    label_visibility="collapsed",
) or "Todos"

leads_df = db.load_leads_from_db(busca_id=mapa_rotulo_para_id[rotulo_selecionado])

if leads_df.empty:
    with area_cabecalho:
        st.markdown(
            f'<div style="font-size:1.5rem; font-weight:700; color:var(--cor-texto);">{APP_NAME}</div>'
            '<div style="color:var(--cor-texto-secundario); font-size:0.85rem; margin-top:2px;">'
            "Qualifique contatos, trace itinerários por bairro e inicie abordagens via "
            "WhatsApp em um clique.</div>",
            unsafe_allow_html=True,
        )
    with area_kpis:
        st.info("Nenhum lead salvo ainda. Faça uma busca na aba 'Nova busca'.")
else:
    # --- KPIs -----------------------------------------------------
    tem_telefone = leads_df["telefone"].notna() & (leads_df["telefone"].astype(str).str.strip() != "")
    prioridade_alta_mask = leads_df["prioridade"] == "Alta"
    contatados = leads_df["status"] != "Novo"
    pct_contatados = int(round(100 * contatados.sum() / len(leads_df))) if len(leads_df) else 0
    pct_telefone = int(round(100 * tem_telefone.sum() / len(leads_df))) if len(leads_df) else 0

    with area_kpis:
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(
                kpi_card_html("📊", len(leads_df), "Total Extraídos"),
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                kpi_card_html(
                    "📞", int(tem_telefone.sum()), f"Com Telefone · {pct_telefone}%",
                    cor_valor="#25D366",
                ),
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                kpi_card_html(
                    "⭐", int(prioridade_alta_mask.sum()), "Prioridade Alta",
                    cor_valor="#F59E0B",
                ),
                unsafe_allow_html=True,
            )
        with c4:
            st.markdown(
                kpi_card_html("✅", f"{int(contatados.sum())}/{len(leads_df)}", f"Já Contactados · {pct_contatados}%"),
                unsafe_allow_html=True,
            )
            st.progress(pct_contatados / 100)

    # --- filtros ----------------------------------------------------
    filtrado = leads_df.copy()
    if texto_filtro:
        alvo = texto_filtro.lower()
        mascara = pd.Series(False, index=filtrado.index)
        for campo in ["nome", "decisor_nome", "bairro", "endereco"]:
            mascara = mascara | filtrado[campo].astype(str).str.lower().str.contains(alvo, na=False)
        filtrado = filtrado[mascara]

    if filtro_rapido == "📱 Com WhatsApp":
        filtrado = filtrado[
            filtrado["telefone"].notna() & (filtrado["telefone"].astype(str).str.strip() != "")
        ]
    elif filtro_rapido == "⭐ Alta Prioridade":
        filtrado = filtrado[filtrado["prioridade"] == "Alta"]
    elif filtro_rapido == "⏳ Pendentes":
        filtrado = filtrado[filtrado["status"] == "Novo"]
    elif filtro_rapido == "🌐 Com Site":
        filtrado = filtrado[
            filtrado["site"].notna() & (filtrado["site"].astype(str).str.strip() != "")
        ]

    ordem_prioridade = {"Alta": 0, "Normal": 1}
    filtrado = filtrado.sort_values(
        "prioridade", key=lambda col: col.map(ordem_prioridade), kind="stable"
    )

    with st.expander("✉️ Mensagem do WhatsApp"):
        modelo_mensagem = st.text_area(
            "Modelo da mensagem (use {nome} para o nome da empresa)",
            value="Olá {nome}, tudo bem? Aqui é [seu nome] da [sua empresa]...",
            key="modelo_mensagem",
        )

    # --- exportação ---------------------------------------------------
    export_df = filtrado.drop(columns=["id", "busca_id"]).copy()
    export_df["telefone"] = export_df["telefone"].astype(str)  # preserva zero à esquerda

    csv_bytes = export_df.to_csv(index=False, sep=";").encode("utf-8-sig")

    buffer_excel = BytesIO()
    with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False, sheet_name="Leads")

    # contexto exibido na pill do cabeçalho: a campanha selecionada, ou a
    # mais recente quando "Todas as buscas" está escolhido
    busca_id_selecionada = mapa_rotulo_para_id[rotulo_selecionado]
    if busca_id_selecionada is not None:
        linha_contexto = buscas_df[buscas_df["id"] == busca_id_selecionada].iloc[0]
        contexto_pill = linha_contexto["nome_campanha"] or f"{linha_contexto['termo']} - {linha_contexto['cidade']}"
    elif not buscas_df.empty:
        linha_contexto = buscas_df.iloc[0]
        contexto_pill = linha_contexto["nome_campanha"] or f"{linha_contexto['termo']} - {linha_contexto['cidade']}"
    else:
        contexto_pill = None

    # --- cabeçalho (título + pill de contexto + botões de exportar) -----
    with area_cabecalho:
        col_titulo, col_botoes = st.columns([3, 2])
        with col_titulo:
            pill_html = (
                f' <span class="badge" style="color:#A5B4FC; border-color:#6366F144;">{contexto_pill}</span>'
                if contexto_pill else ""
            )
            st.markdown(
                '<div style="font-size:1.5rem; font-weight:700; color:var(--cor-texto);">'
                f"{APP_NAME}{pill_html}</div>"
                '<div style="color:var(--cor-texto-secundario); font-size:0.85rem; margin-top:2px;">'
                "Qualifique contatos, trace itinerários por bairro e inicie abordagens via "
                "WhatsApp em um clique.</div>",
                unsafe_allow_html=True,
            )
        with col_botoes:
            sub_csv, sub_xlsx = st.columns(2)
            sub_csv.download_button(
                "⬇️ Exportar CSV", data=csv_bytes, file_name="leads.csv",
                mime="text/csv", use_container_width=True,
            )
            sub_xlsx.download_button(
                "⬇️ Exportar Excel", data=buffer_excel.getvalue(), file_name="leads.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )

    st.caption(f"{len(filtrado)} de {len(leads_df)} leads")

    # --- rota com todas as lojas filtradas -----------------------------
    rota_geral = link_rota_bairro(filtrado["destino"].tolist())
    if rota_geral:
        url_rota_geral, truncado_geral = rota_geral
        st.link_button(f"🗺️ Rota com todas as lojas filtradas ({len(filtrado)})", url_rota_geral)
        if truncado_geral:
            st.caption(
                f"A rota geral mostra só as primeiras {MAX_PARADAS_ROTA} lojas (limite do "
                "Google Maps). Use as rotas por bairro abaixo para cobrir o restante."
            )

    # --- acordeões por bairro -------------------------------------------
    bairros_presentes = sorted(
        filtrado["bairro"].fillna(SEM_BAIRRO).unique(), key=lambda b: (b == SEM_BAIRRO, b)
    )

    for bairro in bairros_presentes:
        grupo = filtrado[filtrado["bairro"].fillna(SEM_BAIRRO) == bairro]
        titulo = SEM_BAIRRO if bairro == SEM_BAIRRO else f"Bairro {bairro}"

        with st.expander(f"📍 {titulo} ({len(grupo)} loja(s))", expanded=True):
            rota = link_rota_bairro(grupo["destino"].tolist())
            if rota:
                url_rota, truncado = rota
                st.link_button("🗺️ Gerar rota com todas as lojas do bairro", url_rota)
                if truncado:
                    st.caption(
                        "Mostrando rota com as primeiras lojas deste bairro "
                        "(limite do Google Maps)."
                    )

            leads_grupo = list(grupo.iterrows())
            for inicio in range(0, len(leads_grupo), CARDS_POR_LINHA):
                fatia = leads_grupo[inicio:inicio + CARDS_POR_LINHA]
                colunas = st.columns(CARDS_POR_LINHA)
                for coluna, (_, lead) in zip(colunas, fatia):
                    with coluna:
                        renderizar_card_lead(lead, modelo_mensagem)
