from datetime import date, datetime
from io import BytesIO

import pandas as pd
import streamlit as st

import db
import financeiro_db as findb
from tema import kpi_card_html

MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]

findb.iniciar_tabelas()


def _formatar_periodo(ano, mes):
    return f"{MESES_PT[mes - 1]}/{ano}"


def _opcoes_periodo():
    comissoes = findb.listar_comissoes()
    despesas = findb.listar_despesas()
    periodos = set()
    for frame, coluna in ((comissoes, "data_venda"), (despesas, "data_despesa")):
        if not frame.empty:
            datas = pd.to_datetime(frame[coluna], errors="coerce").dropna()
            for data_item in datas:
                periodos.add((data_item.year, data_item.month))
    periodos = sorted(periodos, reverse=True)
    opcoes = {"Todos os períodos": (None, None)}
    for ano, mes in periodos:
        opcoes[_formatar_periodo(ano, mes)] = (ano, mes)
    return opcoes


def _opcoes_campanha():
    buscas = db.listar_buscas()
    opcoes = {"Todas as campanhas": None}
    for linha in buscas.itertuples():
        nome = linha.nome_campanha or f"{linha.termo} - {linha.cidade}"
        opcoes[f"{nome} (#{linha.id})"] = linha.id
    return opcoes


def _moeda(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _renderizar_aba_comissoes(busca_id_filtro, comissoes_df):
    todos_leads = db.load_leads_from_db(busca_id_filtro)
    opcoes_lead = {"Nenhum (cliente avulso)": None}
    for linha in todos_leads.itertuples():
        if linha.nome:
            opcoes_lead[f"{linha.nome} (lead #{linha.id})"] = linha.id

    with st.form("form_nova_comissao", clear_on_submit=True):
        st.markdown("##### Lançar nova venda")
        col_a, col_b = st.columns(2)
        with col_a:
            rotulo_lead = st.selectbox("Cliente (lead extraído)", list(opcoes_lead.keys()))
            numero_pedido = st.text_input("Número do pedido")
            valor_venda = st.number_input("Valor da venda (R$)", min_value=0.0, step=50.0, format="%.2f")
        with col_b:
            percentual = st.number_input(
                "% de comissão", min_value=0.0, max_value=100.0, value=5.0, step=0.5, format="%.2f"
            )
            data_venda = st.date_input("Data da venda", value=date.today())
            data_previsao = st.date_input("Previsão de pagamento", value=date.today())
        observacoes = st.text_area("Observações", height=70)

        enviado = st.form_submit_button("💾 Lançar venda", type="primary", use_container_width=True)
        if enviado:
            lead_id = opcoes_lead[rotulo_lead]
            cliente_nome = rotulo_lead.split(" (lead #")[0] if lead_id else "Cliente avulso"
            valor_comissao = findb.inserir_comissao(
                lead_id=lead_id,
                busca_id=busca_id_filtro,
                cliente_nome=cliente_nome,
                numero_pedido=numero_pedido,
                valor_venda=valor_venda,
                percentual_comissao=percentual,
                data_venda=data_venda.isoformat(),
                data_previsao_pgto=data_previsao.isoformat(),
                observacoes=observacoes,
            )
            st.toast(f"Venda lançada! Comissão calculada: {_moeda(valor_comissao)}", icon="💾")
            st.rerun()

    st.markdown("##### Vendas lançadas")
    if comissoes_df.empty:
        st.info("Nenhuma venda lançada neste período/campanha ainda.")
        return

    for linha in comissoes_df.itertuples():
        with st.container(border=True):
            col1, col2, col3, col4 = st.columns([3, 2, 2, 2])
            with col1:
                st.markdown(f"**{linha.cliente_nome or 'Cliente avulso'}**")
                if linha.numero_pedido:
                    st.caption(f"Pedido #{linha.numero_pedido}")
            with col2:
                st.caption("Venda")
                st.write(_moeda(linha.valor_venda))
            with col3:
                st.caption(f"Comissão ({linha.percentual_comissao:.1f}%)")
                st.write(_moeda(linha.valor_comissao))
            with col4:
                if linha.status == "A Receber":
                    if st.button("✅ Marcar recebida", key=f"receber_{linha.id}", use_container_width=True):
                        findb.atualizar_status_comissao(linha.id, "Recebida")
                        st.rerun()
                else:
                    cor = "#25D366" if linha.status == "Recebida" else "#8B97AC"
                    st.markdown(
                        f"<span style='color:{cor}; font-weight:600;'>{linha.status}</span>",
                        unsafe_allow_html=True,
                    )


def _renderizar_aba_despesas(despesas_df):
    opcoes_campanha = _opcoes_campanha()

    with st.form("form_nova_despesa", clear_on_submit=True):
        st.markdown("##### Lançar despesa de rota")
        col_a, col_b = st.columns(2)
        with col_a:
            categoria = st.selectbox("Categoria", findb.CATEGORIAS_DESPESA)
            valor = st.number_input("Valor (R$)", min_value=0.0, step=10.0, format="%.2f")
            data_despesa = st.date_input("Data da despesa", value=date.today())
        with col_b:
            rotulo_campanha = st.selectbox("Campanha/rota (opcional)", list(opcoes_campanha.keys()))
            descricao = st.text_input("Descrição")
            pago = st.checkbox("Já foi pago")

        enviado = st.form_submit_button("💾 Lançar despesa", type="primary", use_container_width=True)
        if enviado:
            findb.inserir_despesa(
                busca_id=opcoes_campanha[rotulo_campanha],
                categoria=categoria,
                descricao=descricao,
                valor=valor,
                data_despesa=data_despesa.isoformat(),
                pago=pago,
            )
            st.toast("Despesa lançada!", icon="🧾")
            st.rerun()

    st.markdown("##### Despesas lançadas")
    if despesas_df.empty:
        st.info("Nenhuma despesa lançada neste período/campanha ainda.")
        return

    for linha in despesas_df.itertuples():
        with st.container(border=True):
            col1, col2, col3 = st.columns([3, 2, 2])
            with col1:
                st.markdown(f"**{linha.categoria}**")
                if linha.descricao:
                    st.caption(linha.descricao)
            with col2:
                st.caption("Valor")
                st.write(_moeda(linha.valor))
            with col3:
                pago_novo = st.checkbox("Pago", value=bool(linha.pago), key=f"pago_{linha.id}")
                if pago_novo != bool(linha.pago):
                    findb.atualizar_pago_despesa(linha.id, pago_novo)
                    st.rerun()


def _renderizar_aba_extrato(comissoes_df, despesas_df):
    linhas = []
    for linha in comissoes_df.itertuples():
        if linha.status != "Estornada":
            linhas.append(
                {
                    "Data": linha.data_venda,
                    "Tipo": "Entrada",
                    "Descrição": f"Comissão - {linha.cliente_nome or 'Cliente avulso'}",
                    "Valor": linha.valor_comissao,
                    "Status": linha.status,
                }
            )
    for linha in despesas_df.itertuples():
        descricao = f"{linha.categoria} - {linha.descricao or ''}".strip(" -")
        linhas.append(
            {
                "Data": linha.data_despesa,
                "Tipo": "Saída",
                "Descrição": descricao,
                "Valor": -linha.valor,
                "Status": "Pago" if linha.pago else "Pendente",
            }
        )

    if not linhas:
        st.info("Nenhum lançamento neste período/campanha ainda.")
        return

    extrato_df = pd.DataFrame(linhas).sort_values("Data", ascending=False)
    st.dataframe(extrato_df, use_container_width=True, hide_index=True)

    buffer_excel = BytesIO()
    with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
        extrato_df.to_excel(writer, index=False, sheet_name="Extrato")
    buffer_excel.seek(0)

    nome_arquivo = f"extrato_financeiro_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    st.download_button(
        "⬇️ Exportar extrato (Excel)",
        data=buffer_excel,
        file_name=nome_arquivo,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


st.markdown("### 💰 Financeiro & Comissões")

col_periodo, col_campanha = st.columns(2)
opcoes_periodo_atual = _opcoes_periodo()
with col_periodo:
    rotulo_periodo_sel = st.selectbox("Período", list(opcoes_periodo_atual.keys()))
ano_sel, mes_sel = opcoes_periodo_atual[rotulo_periodo_sel]

opcoes_campanha_atual = _opcoes_campanha()
with col_campanha:
    rotulo_campanha_sel = st.selectbox("Campanha", list(opcoes_campanha_atual.keys()))
busca_id_sel = opcoes_campanha_atual[rotulo_campanha_sel]

comissoes_df_atual = findb.listar_comissoes(mes=mes_sel, ano=ano_sel, busca_id=busca_id_sel)
despesas_df_atual = findb.listar_despesas(mes=mes_sel, ano=ano_sel, busca_id=busca_id_sel)
kpis_atual = findb.calcular_kpis(comissoes_df_atual, despesas_df_atual)

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
with kpi1:
    st.markdown(kpi_card_html("💵", _moeda(kpis_atual["total_vendas"]), "Total em Vendas"), unsafe_allow_html=True)
with kpi2:
    st.markdown(
        kpi_card_html("⏳", _moeda(kpis_atual["a_receber"]), "Comissões a Receber", cor_valor="#F59E0B"),
        unsafe_allow_html=True,
    )
with kpi3:
    st.markdown(
        kpi_card_html("✅", _moeda(kpis_atual["recebidas"]), "Comissões Recebidas", cor_valor="#25D366"),
        unsafe_allow_html=True,
    )
with kpi4:
    cor_saldo = "#25D366" if kpis_atual["saldo_liquido"] >= 0 else "#EF4444"
    st.markdown(
        kpi_card_html("📊", _moeda(kpis_atual["saldo_liquido"]), "Saldo Líquido da Operação", cor_valor=cor_saldo),
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

aba_comissoes, aba_despesas, aba_extrato = st.tabs(
    ["💼 Comissões / Pedidos", "🧾 Despesas de Rota", "📑 Extrato / Exportar"]
)

with aba_comissoes:
    _renderizar_aba_comissoes(busca_id_sel, comissoes_df_atual)

with aba_despesas:
    _renderizar_aba_despesas(despesas_df_atual)

with aba_extrato:
    _renderizar_aba_extrato(comissoes_df_atual, despesas_df_atual)
