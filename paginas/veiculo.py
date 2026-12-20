from datetime import date, datetime
from io import BytesIO

import pandas as pd
import streamlit as st

import db
import veiculo_db as vdb
from tema import kpi_card_html

MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]

vdb.iniciar_tabelas()
veiculo_atual = vdb.obter_ou_criar_veiculo_padrao()


def _formatar_periodo(ano, mes):
    return f"{MESES_PT[mes - 1]}/{ano}"


def _opcoes_periodo(veiculo_id):
    despesas = vdb.listar_despesas_veiculo(veiculo_id)
    periodos = set()
    if not despesas.empty:
        datas = pd.to_datetime(despesas["data_lancamento"], errors="coerce").dropna()
        for data_item in datas:
            periodos.add((data_item.year, data_item.month))
    periodos = sorted(periodos, reverse=True)
    opcoes = {"Todos os períodos": (None, None)}
    for ano, mes in periodos:
        opcoes[_formatar_periodo(ano, mes)] = (ano, mes)
    return opcoes


def _opcoes_campanha():
    buscas = db.listar_buscas()
    opcoes = {"Nenhuma (gasto avulso)": None}
    for linha in buscas.itertuples():
        nome = linha.nome_campanha or f"{linha.termo} - {linha.cidade}"
        opcoes[f"{nome} (#{linha.id})"] = linha.id
    return opcoes


def _moeda(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _renderizar_alertas(veiculo_id, odometro_atual):
    alertas = vdb.obter_alertas(veiculo_id, odometro_atual)
    for alerta in alertas:
        if alerta["nivel"] == "vermelho":
            st.error(
                f"🔴 **{alerta['categoria']}** vencida! Já passou {abs(alerta['faltam']):,.0f} km do previsto."
            )
        else:
            st.warning(
                f"🟡 **{alerta['categoria']}** se aproximando: faltam {alerta['faltam']:,.0f} km."
            )


def _renderizar_dados_veiculo(veiculo):
    with st.expander("⚙️ Dados do veículo"):
        with st.form("form_dados_veiculo"):
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                nome = st.text_input("Nome/apelido", value=veiculo["nome"])
            with col_b:
                placa = st.text_input("Placa", value=veiculo["placa"] or "")
            with col_c:
                odometro = st.number_input(
                    "Odômetro atual (km)", min_value=0.0, value=float(veiculo["odometro_atual"]), step=1.0
                )
            if st.form_submit_button("💾 Salvar"):
                vdb.atualizar_veiculo(veiculo["id"], nome, placa, odometro)
                st.toast("Dados do veículo atualizados!", icon="🚗")
                st.rerun()


def _renderizar_aba_abastecimento(veiculo_id, odometro_atual):
    opcoes_campanha = _opcoes_campanha()

    with st.form("form_abastecimento", clear_on_submit=True):
        st.markdown("##### Registrar abastecimento")
        col_a, col_b = st.columns(2)
        with col_a:
            data_lancamento = st.date_input("Data", value=date.today())
            odometro_km = st.number_input(
                "KM atual no painel", min_value=0.0, value=float(odometro_atual), step=1.0
            )
            litros = st.number_input("Litros abastecidos", min_value=0.0, step=1.0, format="%.2f")
        with col_b:
            valor_total = st.number_input("Valor total (R$)", min_value=0.0, step=10.0, format="%.2f")
            tanque_cheio = st.checkbox("Enchi o tanque completamente", value=True)
            rotulo_campanha = st.selectbox("Vincular a uma campanha/rota (opcional)", list(opcoes_campanha.keys()))

        enviado = st.form_submit_button("💾 Lançar abastecimento", type="primary", use_container_width=True)
        if enviado:
            if odometro_km < odometro_atual:
                st.error(f"O KM informado é menor que o odômetro atual registrado ({odometro_atual:,.0f} km).")
            elif litros <= 0 or valor_total <= 0:
                st.error("Preencha os litros e o valor total.")
            else:
                vdb.inserir_abastecimento(
                    veiculo_id=veiculo_id,
                    busca_id=opcoes_campanha[rotulo_campanha],
                    data_lancamento=data_lancamento.isoformat(),
                    odometro_km=odometro_km,
                    litros=litros,
                    valor_total=valor_total,
                    tanque_cheio=tanque_cheio,
                )
                st.toast("Abastecimento registrado!", icon="⛽")
                st.rerun()

    st.markdown("##### Últimos abastecimentos")
    abastecimentos = vdb.listar_despesas_veiculo(veiculo_id, categoria=vdb.CATEGORIA_COMBUSTIVEL)
    if abastecimentos.empty:
        st.info("Nenhum abastecimento lançado ainda.")
        return

    for linha in abastecimentos.head(10).itertuples():
        with st.container(border=True):
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.caption("Data / KM")
                st.write(f"{linha.data_lancamento} — {linha.odometro_km:,.0f} km")
            with col2:
                st.caption("Litros")
                st.write(f"{linha.litros:,.2f} L" + (" (cheio)" if linha.tanque_cheio else ""))
            with col3:
                st.caption("Valor")
                st.write(_moeda(linha.valor_total))
            with col4:
                st.caption("R$/litro")
                preco_litro = linha.valor_total / linha.litros if linha.litros else 0
                st.write(_moeda(preco_litro))


def _renderizar_aba_manutencao(veiculo_id, odometro_atual):
    opcoes_campanha = _opcoes_campanha()

    with st.form("form_manutencao", clear_on_submit=True):
        st.markdown("##### Registrar manutenção / gasto")
        col_a, col_b = st.columns(2)
        with col_a:
            categoria = st.selectbox("Categoria", vdb.CATEGORIAS_MANUTENCAO)
            data_lancamento = st.date_input("Data", value=date.today(), key="data_manutencao")
            odometro_km = st.number_input(
                "KM no momento (opcional)", min_value=0.0, value=float(odometro_atual), step=1.0,
                key="km_manutencao",
            )
        with col_b:
            valor_total = st.number_input("Valor (R$)", min_value=0.0, step=10.0, format="%.2f", key="valor_manutencao")
            proximo_alerta = st.number_input(
                "Alertar próxima troca em (KM, opcional)", min_value=0.0, step=1000.0,
                help="Ex.: se a próxima revisão deve ser feita aos 50.000 km, digite 50000.",
            )
            rotulo_campanha = st.selectbox(
                "Vincular a uma campanha/rota (opcional)", list(opcoes_campanha.keys()), key="campanha_manutencao"
            )
        descricao = st.text_area("Descrição", height=68)

        enviado = st.form_submit_button("💾 Lançar manutenção", type="primary", use_container_width=True)
        if enviado:
            if valor_total <= 0:
                st.error("Informe o valor do gasto.")
            else:
                vdb.inserir_despesa_veiculo(
                    veiculo_id=veiculo_id,
                    busca_id=opcoes_campanha[rotulo_campanha],
                    categoria=categoria,
                    data_lancamento=data_lancamento.isoformat(),
                    odometro_km=odometro_km if odometro_km > 0 else None,
                    valor_total=valor_total,
                    proximo_km_alerta=proximo_alerta if proximo_alerta > 0 else None,
                    descricao=descricao,
                )
                st.toast("Manutenção registrada!", icon="🔧")
                st.rerun()

    st.markdown("##### Últimas manutenções")
    manutencoes = vdb.listar_despesas_veiculo(veiculo_id)
    manutencoes = manutencoes[manutencoes["categoria"] != vdb.CATEGORIA_COMBUSTIVEL]
    if manutencoes.empty:
        st.info("Nenhuma manutenção lançada ainda.")
        return

    for linha in manutencoes.head(10).itertuples():
        with st.container(border=True):
            col1, col2, col3 = st.columns([2, 2, 2])
            with col1:
                st.markdown(f"**{linha.categoria}**")
                if linha.descricao:
                    st.caption(linha.descricao)
            with col2:
                st.caption("Data / KM")
                km_texto = f"{linha.odometro_km:,.0f} km" if pd.notna(linha.odometro_km) else "—"
                st.write(f"{linha.data_lancamento} — {km_texto}")
            with col3:
                st.caption("Valor")
                st.write(_moeda(linha.valor_total))
                if pd.notna(linha.proximo_km_alerta):
                    st.caption(f"Próximo alerta: {linha.proximo_km_alerta:,.0f} km")


def _renderizar_aba_historico(veiculo_id, mes, ano):
    categoria_filtro = st.selectbox("Filtrar por categoria", ["Todas"] + vdb.TODAS_CATEGORIAS)
    categoria_param = None if categoria_filtro == "Todas" else categoria_filtro

    despesas = vdb.listar_despesas_veiculo(veiculo_id, mes=mes, ano=ano, categoria=categoria_param)
    if despesas.empty:
        st.info("Nenhum lançamento neste período/categoria ainda.")
        return

    tabela = despesas[
        ["data_lancamento", "categoria", "odometro_km", "litros", "valor_total", "descricao"]
    ].rename(
        columns={
            "data_lancamento": "Data",
            "categoria": "Categoria",
            "odometro_km": "KM",
            "litros": "Litros",
            "valor_total": "Valor (R$)",
            "descricao": "Descrição",
        }
    )
    st.dataframe(tabela, use_container_width=True, hide_index=True)
    st.caption(f"Total do período: {_moeda(despesas['valor_total'].sum())}")

    buffer_excel = BytesIO()
    with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
        tabela.to_excel(writer, index=False, sheet_name="Histórico Veículo")
    buffer_excel.seek(0)

    nome_arquivo = f"historico_veiculo_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    st.download_button(
        "⬇️ Exportar histórico (Excel)",
        data=buffer_excel,
        file_name=nome_arquivo,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


st.markdown("### 🚗 Veículo & Financeiro")

_renderizar_alertas(veiculo_atual["id"], veiculo_atual["odometro_atual"])
_renderizar_dados_veiculo(veiculo_atual)

opcoes_periodo_atual = _opcoes_periodo(veiculo_atual["id"])
rotulo_periodo_sel = st.selectbox("Período", list(opcoes_periodo_atual.keys()))
ano_sel, mes_sel = opcoes_periodo_atual[rotulo_periodo_sel]

despesas_periodo = vdb.listar_despesas_veiculo(veiculo_atual["id"], mes=mes_sel, ano=ano_sel)
gasto_total_mes = despesas_periodo["valor_total"].sum() if not despesas_periodo.empty else 0.0
consumo_medio = vdb.calcular_consumo_medio(veiculo_atual["id"])
custo_km = vdb.calcular_custo_por_km(veiculo_atual["id"], mes=mes_sel, ano=ano_sel)

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
with kpi1:
    st.markdown(kpi_card_html("💰", _moeda(gasto_total_mes), "Gasto Total no Período"), unsafe_allow_html=True)
with kpi2:
    valor_consumo = f"{consumo_medio:.1f} km/l" if consumo_medio else "—"
    st.markdown(kpi_card_html("⛽", valor_consumo, "Consumo Médio (último ciclo)", cor_valor="#25D366"), unsafe_allow_html=True)
with kpi3:
    valor_custo_km = _moeda(custo_km) + "/km" if custo_km else "—"
    st.markdown(kpi_card_html("📉", valor_custo_km, "Custo por KM Rodado", cor_valor="#F59E0B"), unsafe_allow_html=True)
with kpi4:
    st.markdown(
        kpi_card_html("🧭", f"{veiculo_atual['odometro_atual']:,.0f} km", "Odômetro Atual", cor_valor="#6366F1"),
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

aba_abastecimento, aba_manutencao, aba_historico = st.tabs(
    ["⛽ Abastecimento", "🔧 Manutenções & Gastos", "📑 Histórico & Exportação"]
)

with aba_abastecimento:
    _renderizar_aba_abastecimento(veiculo_atual["id"], veiculo_atual["odometro_atual"])

with aba_manutencao:
    _renderizar_aba_manutencao(veiculo_atual["id"], veiculo_atual["odometro_atual"])

with aba_historico:
    _renderizar_aba_historico(veiculo_atual["id"], mes_sel, ano_sel)
