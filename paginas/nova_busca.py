import os

import streamlit as st
from apify_client import ApifyClient
from dotenv import load_dotenv

import db
import radar_cidades
from util_leads import montar_df_final

load_dotenv(encoding="utf-8-sig")

# Local: vem do .env. Na nuvem (Streamlit Community Cloud): vem dos "Secrets"
# configurados no painel do app, já que o .env não é enviado pro GitHub.
APIFY_TOKEN = os.getenv("APIFY_TOKEN") or st.secrets.get("APIFY_TOKEN")
ACTOR_ID = "compass/crawler-google-places"

st.title("Nova busca")


def rodar_busca(termo, cidade, quantidade, nome_campanha):
    """Executa a extração para UMA cidade e salva no banco. Retorna um dict
    com o resultado (sucesso, mensagem, novos, duplicados)."""
    if not APIFY_TOKEN:
        return {"ok": False, "erro": "Token do Apify não encontrado (.env local ou Secrets na nuvem)."}
    try:
        client = ApifyClient(APIFY_TOKEN)
        run_input = {
            "searchStringsArray": [termo],
            "locationQuery": cidade,
            "maxCrawledPlacesPerSearch": int(quantidade),
            "language": "pt-BR",
            "skipClosedPlaces": False,
        }
        run = client.actor(ACTOR_ID).call(run_input=run_input)
        items = list(client.dataset(run.default_dataset_id).iterate_items())
    except Exception as e:
        mensagem = str(e).lower()
        if "401" in mensagem or "unauthorized" in mensagem or "token" in mensagem:
            return {"ok": False, "erro": "Token do Apify inválido ou expirado."}
        if "402" in mensagem or "credit" in mensagem or "payment" in mensagem or "usage" in mensagem:
            return {"ok": False, "erro": "Sem créditos suficientes no Apify."}
        return {"ok": False, "erro": f"Erro ao buscar: {e}"}

    df_final = montar_df_final(items)
    df_final["Cidade"] = cidade
    nome_final = (nome_campanha or "").strip() or f"{termo} - {cidade}"
    busca_id = db.salvar_busca(termo, cidade, int(quantidade), nome_final)
    db.atualizar_total_extraidos(busca_id, len(df_final))
    novos, duplicados = db.upsert_leads(busca_id, df_final)
    return {
        "ok": True, "busca_id": busca_id, "nome_campanha": nome_final,
        "novos": novos, "duplicados": duplicados,
    }


modo = st.radio(
    "Modo de busca",
    ["📍 Cidade Única Manual", "🛰️ Radar por Raio de Cidades"],
    horizontal=True,
)

if modo == "📍 Cidade Única Manual":
    with st.form("busca_form"):
        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            termo = st.text_input("O que procurar", placeholder="ex: clínica odontológica")
        with col2:
            cidade = st.text_input("Cidade", placeholder="ex: Vitória da Conquista - BA")
        with col3:
            quantidade = st.number_input("Quantidade de resultados", min_value=1, max_value=500, value=20, step=1)

        nome_campanha = st.text_input(
            "Nome desta busca / campanha",
            placeholder=f"ex: {termo} - {cidade}" if termo and cidade else "ex: Madeireiras em Almenara - MG",
            help="Deixe em branco para usar \"termo - cidade\" automaticamente.",
        )

        enviado = st.form_submit_button("Buscar")

    st.caption(
        "💡 Repetir a mesma busca tende a trazer os mesmos negócios (o Google Maps "
        "retorna na mesma ordem). Para achar leads novos, aumente a quantidade de "
        "resultados ou varie o termo/bairro da busca."
    )

    if enviado:
        if not termo or not cidade:
            st.error("Preencha o que procurar e a cidade antes de buscar.")
        else:
            with st.spinner("Buscando no Google Maps... isso pode levar um pouco de tempo."):
                resultado = rodar_busca(termo, cidade, quantidade, nome_campanha)
            if not resultado["ok"]:
                st.error(resultado["erro"])
            else:
                st.session_state["forcar_busca_id"] = resultado["busca_id"]
                st.switch_page("paginas/leads.py")

else:
    col_termo, col_qtd = st.columns([3, 1])
    with col_termo:
        termo_radar = st.text_input(
            "O que procurar (usado em todas as cidades da fila)",
            placeholder="ex: clínica odontológica",
            key="termo_radar",
        )
    with col_qtd:
        quantidade_radar = st.number_input(
            "Resultados por cidade", min_value=1, max_value=500, value=20, step=1, key="qtd_radar"
        )

    with st.expander("🛰️ Radar por Raio de Cidades", expanded=True):
        opcoes_cidade = radar_cidades.listar_opcoes_cidade_origem()
        indice_padrao = (
            opcoes_cidade.index("Vitória da Conquista - BA")
            if "Vitória da Conquista - BA" in opcoes_cidade else 0
        )
        cidade_origem = st.selectbox("Cidade de origem (base)", opcoes_cidade, index=indice_padrao)

        col_uf, col_raio, col_pop = st.columns(3)
        with col_uf:
            ufs_destino = st.multiselect("Estado(s) de destino", radar_cidades.listar_ufs())
        with col_raio:
            raio_km = st.slider("Raio de atuação (km)", min_value=30, max_value=600, value=400, step=10)
        with col_pop:
            pop_label = st.selectbox("População mínima", list(radar_cidades.OPCOES_POPULACAO_MINIMA.keys()))

        if st.button("🔍 Buscar cidades no raio"):
            pop_min = radar_cidades.OPCOES_POPULACAO_MINIMA[pop_label]
            st.session_state["radar_resultado"] = radar_cidades.buscar_cidades_no_raio(
                cidade_origem, ufs_destino, raio_km, pop_min
            )

        if "radar_resultado" in st.session_state:
            df_radar = st.session_state["radar_resultado"]
            if df_radar.empty:
                st.info("Nenhuma cidade encontrada com esses filtros. Tente aumentar o raio.")
            else:
                ordenar_por = st.radio(
                    "Ordenar por", ["Potencial (população)", "Distância"], horizontal=True, key="ordenar_radar"
                )
                if ordenar_por == "Potencial (população)":
                    df_radar = df_radar.sort_values("populacao_estimada", ascending=False)
                else:
                    df_radar = df_radar.sort_values("distancia_km")

                df_radar = df_radar.copy()
                df_radar.insert(0, "Selecionar", False)
                df_radar_exibicao = df_radar.rename(columns={
                    "cidade_uf": "Cidade", "distancia_km": "Distância (km)",
                    "populacao_estimada": "População", "porte": "Porte",
                })[["Selecionar", "Cidade", "Distância (km)", "População", "Porte"]]

                editado = st.data_editor(
                    df_radar_exibicao,
                    use_container_width=True,
                    hide_index=True,
                    disabled=["Cidade", "Distância (km)", "População", "Porte"],
                    column_config={
                        "Distância (km)": st.column_config.NumberColumn(format="%.0f km"),
                    },
                    key="editor_radar",
                )

                selecionadas = editado[editado["Selecionar"]]["Cidade"].tolist()

                if st.button("➕ Carregar cidades selecionadas para a fila"):
                    if not selecionadas:
                        st.warning("Selecione pelo menos uma cidade na tabela.")
                    else:
                        fila = st.session_state.setdefault("fila_cidades", [])
                        adicionadas = 0
                        for cidade_sel in selecionadas:
                            if cidade_sel not in fila:
                                fila.append(cidade_sel)
                                adicionadas += 1
                        st.toast(f"{adicionadas} cidade(s) adicionada(s) à fila.", icon="➕")
                        st.rerun()

                if len(selecionadas) >= 2:
                    st.markdown("#### 🗺️ Planejador de Rota de Prospecção")

                    chave_selecao = tuple(sorted(selecionadas))
                    if st.session_state.get("rota_chave_selecao") != chave_selecao:
                        st.session_state["rota_ordem"] = radar_cidades.ordenar_rota_otimizada(
                            cidade_origem, selecionadas
                        )
                        st.session_state["rota_chave_selecao"] = chave_selecao

                    ordem = st.session_state["rota_ordem"]

                    st.caption(
                        "Ordem sugerida (menor distância sequencial, evitando ziguezague). "
                        "Use as setas pra reordenar manualmente se preferir."
                    )
                    for i, cidade_rota in enumerate(ordem):
                        col_num, col_nome, col_up, col_down = st.columns([0.6, 4, 0.7, 0.7])
                        col_num.write(f"{i + 1}.")
                        col_nome.write(f"📍 {cidade_rota}")
                        if col_up.button("▲", key=f"rota_up_{i}", disabled=(i == 0)):
                            ordem[i - 1], ordem[i] = ordem[i], ordem[i - 1]
                            st.rerun()
                        if col_down.button("▼", key=f"rota_down_{i}", disabled=(i == len(ordem) - 1)):
                            ordem[i + 1], ordem[i] = ordem[i], ordem[i + 1]
                            st.rerun()

                    rota_circular = st.checkbox(
                        "Rota circular (volta para a cidade de origem no final)", key="rota_circular"
                    )

                    texto_resumo, total_km = radar_cidades.resumo_itinerario(
                        cidade_origem, ordem, rota_circular
                    )
                    st.info(texto_resumo)
                    st.caption(f"Distância total aproximada da viagem: {total_km:.0f} km")

                    url_itinerario = radar_cidades.link_itinerario_google_maps(
                        cidade_origem, ordem, rota_circular
                    )
                    st.link_button(
                        "🚗 Abrir Itinerário Completo no Google Maps", url_itinerario, type="primary"
                    )

    fila = st.session_state.get("fila_cidades", [])
    st.markdown(f"#### Fila de extração ({len(fila)} cidade(s))")

    if not fila:
        st.info("Nenhuma cidade na fila ainda. Use o Radar acima para encontrar e selecionar cidades.")
    else:
        for i, cidade_fila in enumerate(fila):
            col_nome, col_remover = st.columns([5, 1])
            col_nome.write(f"📍 {cidade_fila}")
            if col_remover.button("✕", key=f"remover_fila_{i}"):
                fila.pop(i)
                st.rerun()

        prefixo_campanha = st.text_input(
            "Prefixo do nome da campanha (opcional)",
            placeholder="ex: Expansão Nordeste",
            help="Cada cidade vira uma campanha própria, nomeada \"prefixo - cidade\".",
        )

        st.warning(
            f"⚠️ Isso vai rodar **{len(fila)} busca(s) separadas** no Apify — o consumo de "
            f"crédito será proporcional a {len(fila)}× o de uma busca normal."
        )

        if st.button(f"🚀 Iniciar extração em lote ({len(fila)} cidades)", type="primary"):
            if not termo_radar:
                st.error("Preencha o que procurar antes de iniciar o lote.")
            else:
                barra = st.progress(0.0, text="Iniciando...")
                resultados = []
                for i, cidade_fila in enumerate(fila):
                    nome_campanha_cidade = (
                        f"{prefixo_campanha.strip()} - {cidade_fila}" if prefixo_campanha.strip()
                        else f"{termo_radar} - {cidade_fila}"
                    )
                    barra.progress(i / len(fila), text=f"Buscando em {cidade_fila}...")
                    resultado = rodar_busca(termo_radar, cidade_fila, quantidade_radar, nome_campanha_cidade)
                    resultado["cidade"] = cidade_fila
                    resultados.append(resultado)
                barra.progress(1.0, text="Concluído!")

                st.session_state["fila_cidades"] = []
                st.session_state.pop("radar_resultado", None)

                st.success(f"Lote concluído: {len(resultados)} cidade(s) processada(s).")
                for resultado in resultados:
                    if resultado["ok"]:
                        st.write(
                            f"✅ **{resultado['cidade']}** → '{resultado['nome_campanha']}': "
                            f"{resultado['novos']} novo(s), {resultado['duplicados']} já existente(s)."
                        )
                    else:
                        st.write(f"❌ **{resultado['cidade']}**: {resultado['erro']}")

                if st.button("Ver tudo na aba Leads"):
                    st.switch_page("paginas/leads.py")
