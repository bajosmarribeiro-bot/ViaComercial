import calendar
from datetime import date, datetime
from io import BytesIO

import pandas as pd
import streamlit as st

import db
import financeiro_db as findb
import veiculo_db as vdb
from tema import kpi_card_html

MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]

findb.iniciar_tabelas()
vdb.iniciar_tabelas()
veiculo_atual = vdb.obter_ou_criar_veiculo_padrao()


def _formatar_periodo(ano, mes):
    return f"{MESES_PT[mes - 1]}/{ano}"


def _opcoes_periodo():
    comissoes = findb.listar_comissoes()
    despesas_rota = findb.listar_despesas_rota()
    despesas_veiculo = vdb.listar_despesas_veiculo(veiculo_atual["id"])
    periodos = set()
    for frame, coluna in (
        (comissoes, "data_venda"),
        (despesas_rota, "data_despesa"),
        (despesas_veiculo, "data_lancamento"),
    ):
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


def _mapa_campanhas():
    return {
        linha.id: (linha.nome_campanha or f"{linha.termo} - {linha.cidade}")
        for linha in db.listar_buscas().itertuples()
    }


def _rota_label(linha, mapa_campanhas):
    if pd.notna(getattr(linha, "busca_id", None)):
        return mapa_campanhas.get(int(linha.busca_id))
    rota_manual = getattr(linha, "rota_manual", None)
    if pd.notna(rota_manual) and str(rota_manual).strip():
        return rota_manual
    return None


def _rotulo_campanha_atual(busca_id, opcoes_campanha):
    if pd.notna(busca_id):
        for rotulo, valor in opcoes_campanha.items():
            if valor == int(busca_id):
                return rotulo
    return "Todas as campanhas"


def _confirmar_exclusao(chave, ao_confirmar):
    chave_estado = f"confirmar_excluir_{chave}"
    if st.session_state.get(chave_estado):
        st.warning("Excluir este lançamento? Essa ação não pode ser desfeita.")
        col_sim, col_nao = st.columns(2)
        with col_sim:
            if st.button("Sim, excluir", key=f"sim_{chave}", type="primary", use_container_width=True):
                ao_confirmar()
                st.session_state[chave_estado] = False
                st.rerun()
        with col_nao:
            if st.button("Cancelar", key=f"nao_{chave}", use_container_width=True):
                st.session_state[chave_estado] = False
                st.rerun()
    else:
        if st.button("🗑️ Excluir", key=f"excluir_{chave}", use_container_width=True):
            st.session_state[chave_estado] = True
            st.rerun()


@st.dialog("Editar venda/comissão")
def _editar_comissao_dialog(linha):
    cliente_nome = st.text_input("Cliente", value=linha.cliente_nome or "")
    numero_pedido = st.text_input("Número do pedido", value=linha.numero_pedido or "")
    col_a, col_b = st.columns(2)
    with col_a:
        valor_venda = st.number_input(
            "Valor da venda (R$)", min_value=0.0, value=float(linha.valor_venda), step=50.0, format="%.2f"
        )
        data_venda = st.date_input("Data da venda", value=pd.to_datetime(linha.data_venda).date())
    with col_b:
        percentual = st.number_input(
            "% de comissão", min_value=0.0, max_value=100.0,
            value=float(linha.percentual_comissao), step=0.5, format="%.2f",
        )
        data_previsao_valor = (
            pd.to_datetime(linha.data_previsao_pgto).date()
            if pd.notna(linha.data_previsao_pgto) else date.today()
        )
        data_previsao = st.date_input("Previsão de pagamento", value=data_previsao_valor)
    status = st.selectbox(
        "Status", findb.STATUS_COMISSAO,
        index=findb.STATUS_COMISSAO.index(linha.status) if linha.status in findb.STATUS_COMISSAO else 0,
    )
    observacoes = st.text_area("Observações", value=linha.observacoes or "")

    col_salvar, col_cancelar = st.columns(2)
    with col_salvar:
        if st.button("💾 Salvar", type="primary", use_container_width=True, key="salvar_comissao"):
            findb.atualizar_comissao(
                linha.id, cliente_nome, numero_pedido, valor_venda, percentual,
                data_venda.isoformat(), data_previsao.isoformat(), observacoes, status,
            )
            st.toast("Venda atualizada!", icon="💾")
            st.rerun()
    with col_cancelar:
        if st.button("Cancelar", use_container_width=True, key="cancelar_comissao"):
            st.rerun()


@st.dialog("Editar despesa de rota")
def _editar_despesa_rota_dialog(linha, opcoes_categoria, opcoes_campanha, busca_atual_label):
    col_a, col_b = st.columns(2)
    categorias_lista = list(opcoes_categoria.keys())
    with col_a:
        categoria_sel = st.selectbox(
            "Categoria", categorias_lista,
            index=categorias_lista.index(linha.categoria_nome) if linha.categoria_nome in categorias_lista else 0,
        )
        valor = st.number_input("Valor (R$)", min_value=0.0, value=float(linha.valor), step=10.0, format="%.2f")
        data_despesa = st.date_input("Data", value=pd.to_datetime(linha.data_despesa).date())
    with col_b:
        campanhas_lista = list(opcoes_campanha.keys())
        campanha_sel = st.selectbox(
            "Campanha/rota cadastrada", campanhas_lista,
            index=campanhas_lista.index(busca_atual_label) if busca_atual_label in campanhas_lista else 0,
        )
        rota_manual = st.text_input(
            "Ou nome da rota/viagem",
            value=linha.rota_manual if pd.notna(getattr(linha, "rota_manual", None)) else "",
        )
        pago = st.checkbox("Pago", value=bool(linha.pago))
    descricao = st.text_input("Descrição", value=linha.descricao or "")

    col_salvar, col_cancelar = st.columns(2)
    with col_salvar:
        if st.button("💾 Salvar", type="primary", use_container_width=True, key="salvar_despesa_rota"):
            findb.atualizar_despesa_rota(
                linha.id, opcoes_campanha[campanha_sel], opcoes_categoria[categoria_sel], categoria_sel,
                descricao, valor, data_despesa.isoformat(), pago, rota_manual.strip() or None,
            )
            st.toast("Despesa atualizada!", icon="💾")
            st.rerun()
    with col_cancelar:
        if st.button("Cancelar", use_container_width=True, key="cancelar_despesa_rota"):
            st.rerun()


@st.dialog("Editar abastecimento")
def _editar_abastecimento_dialog(linha, opcoes_campanha, busca_atual_label):
    col_a, col_b = st.columns(2)
    with col_a:
        data_lancamento = st.date_input("Data", value=pd.to_datetime(linha.data_lancamento).date())
        odometro_km = st.number_input("KM no painel", min_value=0.0, value=float(linha.odometro_km), step=1.0)
        litros = st.number_input("Litros", min_value=0.0, value=float(linha.litros), step=1.0, format="%.2f")
    with col_b:
        valor_total = st.number_input(
            "Valor total (R$)", min_value=0.0, value=float(linha.valor_total), step=10.0, format="%.2f"
        )
        tanque_cheio = st.checkbox("Tanque cheio", value=bool(linha.tanque_cheio))
        campanhas_lista = list(opcoes_campanha.keys())
        campanha_sel = st.selectbox(
            "Campanha/rota cadastrada", campanhas_lista,
            index=campanhas_lista.index(busca_atual_label) if busca_atual_label in campanhas_lista else 0,
        )
        rota_manual = st.text_input(
            "Ou nome da rota/viagem",
            value=linha.rota_manual if pd.notna(getattr(linha, "rota_manual", None)) else "",
        )

    col_salvar, col_cancelar = st.columns(2)
    with col_salvar:
        if st.button("💾 Salvar", type="primary", use_container_width=True, key="salvar_abastecimento"):
            vdb.atualizar_despesa_veiculo(
                linha.id, opcoes_campanha[campanha_sel], vdb.CATEGORIA_COMBUSTIVEL,
                data_lancamento.isoformat(), odometro_km, litros, tanque_cheio, valor_total,
                None, linha.descricao, rota_manual.strip() or None,
            )
            st.toast("Abastecimento atualizado!", icon="💾")
            st.rerun()
    with col_cancelar:
        if st.button("Cancelar", use_container_width=True, key="cancelar_abastecimento"):
            st.rerun()


@st.dialog("Editar manutenção")
def _editar_manutencao_dialog(linha, opcoes_categoria_veiculo, opcoes_campanha, busca_atual_label):
    col_a, col_b = st.columns(2)
    with col_a:
        categoria_sel = st.selectbox(
            "Categoria", opcoes_categoria_veiculo,
            index=opcoes_categoria_veiculo.index(linha.categoria) if linha.categoria in opcoes_categoria_veiculo else 0,
        )
        data_lancamento = st.date_input("Data", value=pd.to_datetime(linha.data_lancamento).date())
        odometro_km = st.number_input(
            "KM (opcional)", min_value=0.0,
            value=float(linha.odometro_km) if pd.notna(linha.odometro_km) else 0.0, step=1.0,
        )
    with col_b:
        valor_total = st.number_input(
            "Valor (R$)", min_value=0.0, value=float(linha.valor_total), step=10.0, format="%.2f"
        )
        proximo_alerta = st.number_input(
            "Alertar próxima troca em (KM)", min_value=0.0,
            value=float(linha.proximo_km_alerta) if pd.notna(linha.proximo_km_alerta) else 0.0, step=1000.0,
        )
        campanhas_lista = list(opcoes_campanha.keys())
        campanha_sel = st.selectbox(
            "Campanha/rota cadastrada", campanhas_lista,
            index=campanhas_lista.index(busca_atual_label) if busca_atual_label in campanhas_lista else 0,
        )
        rota_manual = st.text_input(
            "Ou nome da rota/viagem",
            value=linha.rota_manual if pd.notna(getattr(linha, "rota_manual", None)) else "",
        )
    descricao = st.text_area("Descrição", value=linha.descricao or "")

    col_salvar, col_cancelar = st.columns(2)
    with col_salvar:
        if st.button("💾 Salvar", type="primary", use_container_width=True, key="salvar_manutencao"):
            vdb.atualizar_despesa_veiculo(
                linha.id, opcoes_campanha[campanha_sel], categoria_sel, data_lancamento.isoformat(),
                odometro_km if odometro_km > 0 else None, None, False, valor_total,
                proximo_alerta if proximo_alerta > 0 else None, descricao, rota_manual.strip() or None,
            )
            st.toast("Manutenção atualizada!", icon="💾")
            st.rerun()
    with col_cancelar:
        if st.button("Cancelar", use_container_width=True, key="cancelar_manutencao"):
            st.rerun()


def _renderizar_alertas_veiculo():
    alertas = vdb.obter_alertas(veiculo_atual["id"], veiculo_atual["odometro_atual"])
    for alerta in alertas:
        if alerta["nivel"] == "vermelho":
            st.error(f"🔴 **{alerta['categoria']}** vencida! Já passou {abs(alerta['faltam']):,.0f} km do previsto.")
        else:
            st.warning(f"🟡 **{alerta['categoria']}** se aproximando: faltam {alerta['faltam']:,.0f} km.")


def _renderizar_regua_meta():
    hoje = date.today()
    ano_mes_atual = f"{hoje.year:04d}-{hoje.month:02d}"
    meta = findb.obter_meta(ano_mes_atual)
    comissoes_mes_atual = findb.listar_comissoes(mes=hoje.month, ano=hoje.year)
    recebido_mes = (
        comissoes_mes_atual.loc[comissoes_mes_atual["status"] == "Recebida", "valor_comissao"].sum()
        if not comissoes_mes_atual.empty else 0.0
    )

    with st.expander(f"🎯 Meta de {_formatar_periodo(hoje.year, hoje.month)}", expanded=True):
        col_form, col_info = st.columns([1, 2])
        with col_form:
            with st.form("form_meta"):
                meta_fat = st.number_input(
                    "Meta de faturamento (R$)", min_value=0.0,
                    value=float(meta["meta_faturamento"]) if meta else 0.0, step=500.0,
                )
                meta_com = st.number_input(
                    "Meta de comissão (R$)", min_value=0.0,
                    value=float(meta["meta_comissao"]) if meta else 0.0, step=100.0,
                )
                if st.form_submit_button("💾 Salvar meta do mês", use_container_width=True):
                    findb.salvar_meta(ano_mes_atual, meta_fat, meta_com)
                    st.toast("Meta salva!", icon="🎯")
                    st.rerun()

        with col_info:
            if meta and meta["meta_comissao"] > 0:
                pct = recebido_mes / meta["meta_comissao"]
                falta = max(meta["meta_comissao"] - recebido_mes, 0)
                st.progress(min(pct, 1.0))
                st.caption(f"{pct * 100:.0f}% da meta de comissão atingido — faltam {_moeda(falta)}")

                dias_passados = hoje.day
                dias_no_mes = calendar.monthrange(hoje.year, hoje.month)[1]
                projecao = recebido_mes / dias_passados * dias_no_mes if dias_passados else recebido_mes
                st.caption(f"📈 Projeção pro fim do mês (run rate): {_moeda(projecao)}")

                mes_anterior = hoje.month - 1 or 12
                ano_anterior = hoje.year if hoje.month > 1 else hoje.year - 1
                total_mes_anterior = findb.total_comissoes_recebidas_ate_dia(ano_anterior, mes_anterior, dias_passados)
                diferenca = recebido_mes - total_mes_anterior
                seta = "🔼" if diferenca >= 0 else "🔽"
                st.caption(
                    f"{seta} Mesmo período do mês passado: {_moeda(total_mes_anterior)} "
                    f"(diferença: {_moeda(diferenca)})"
                )
            else:
                st.info("Defina uma meta de comissão acima pra acompanhar o progresso do mês.")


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

    hoje = date.today()
    vencidas = comissoes_df[
        (comissoes_df["status"] == "A Receber")
        & (pd.to_datetime(comissoes_df["data_previsao_pgto"], errors="coerce").dt.date < hoje)
    ]
    estornadas = comissoes_df[comissoes_df["status"] == "Estornada"]
    if not vencidas.empty or not estornadas.empty:
        st.caption(
            f"⚠️ Inadimplência: {len(vencidas)} comissão(ões) vencida(s), somando {_moeda(vencidas['valor_comissao'].sum())}. "
            f"Estornos: {len(estornadas)}, somando {_moeda(estornadas['valor_comissao'].sum())}."
        )

    for linha in comissoes_df.itertuples():
        with st.container(border=True):
            col1, col2, col3, col4, col5 = st.columns([3, 2, 2, 2, 2])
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
                if linha.status == "Aguardando Faturamento":
                    if st.button("📄 Faturar", key=f"faturar_{linha.id}", use_container_width=True):
                        findb.atualizar_status_comissao(linha.id, "A Receber")
                        st.rerun()
                elif linha.status == "A Receber":
                    if st.button("✅ Marcar recebida", key=f"receber_{linha.id}", use_container_width=True):
                        findb.atualizar_status_comissao(linha.id, "Recebida")
                        st.rerun()
                else:
                    cor = "#25D366" if linha.status == "Recebida" else "#8B97AC"
                    st.markdown(
                        f"<span style='color:{cor}; font-weight:600;'>{linha.status}</span>",
                        unsafe_allow_html=True,
                    )
                if linha.status != "Estornada":
                    if st.button("↩️ Estornar", key=f"estornar_{linha.id}", use_container_width=True):
                        findb.atualizar_status_comissao(linha.id, "Estornada")
                        st.rerun()
            with col5:
                if st.button("✏️ Editar", key=f"editar_comissao_{linha.id}", use_container_width=True):
                    _editar_comissao_dialog(linha)
                _confirmar_exclusao(
                    f"comissao_{linha.id}", lambda linha=linha: findb.excluir_comissao(linha.id)
                )


def _renderizar_aba_despesas_rota(busca_id_filtro, despesas_df):
    opcoes_campanha = _opcoes_campanha()
    categorias_despesa = findb.listar_categorias(tipo="despesa")
    opcoes_categoria = {linha.nome: linha.id for linha in categorias_despesa.itertuples()}

    with st.form("form_nova_despesa_rota", clear_on_submit=True):
        st.markdown("##### Lançar despesa de rota")
        col_a, col_b = st.columns(2)
        with col_a:
            rotulo_categoria = st.selectbox("Categoria", list(opcoes_categoria.keys()))
            valor = st.number_input("Valor (R$)", min_value=0.0, step=10.0, format="%.2f")
            data_despesa = st.date_input("Data da despesa", value=date.today())
        with col_b:
            rotulo_campanha = st.selectbox("Campanha/rota cadastrada (opcional)", list(opcoes_campanha.keys()))
            rota_manual = st.text_input(
                "Ou digite o nome da rota/viagem (se não tiver campanha cadastrada)"
            )
            descricao = st.text_input("Descrição")
            pago = st.checkbox("Já foi pago")

        enviado = st.form_submit_button("💾 Lançar despesa", type="primary", use_container_width=True)
        if enviado:
            findb.inserir_despesa_rota(
                busca_id=opcoes_campanha[rotulo_campanha],
                categoria_id=opcoes_categoria[rotulo_categoria],
                categoria_nome=rotulo_categoria,
                descricao=descricao,
                valor=valor,
                data_despesa=data_despesa.isoformat(),
                pago=pago,
                rota_manual=rota_manual.strip() or None,
            )
            st.toast("Despesa lançada!", icon="🧾")
            st.rerun()

    st.markdown("##### Despesas lançadas")
    if despesas_df.empty:
        st.info("Nenhuma despesa lançada neste período/campanha ainda.")
        return

    mapa_campanhas = _mapa_campanhas()

    for linha in despesas_df.itertuples():
        with st.container(border=True):
            col1, col2, col3, col4 = st.columns([3, 2, 2, 2])
            with col1:
                st.markdown(f"**{linha.categoria_nome}**")
                if linha.descricao:
                    st.caption(linha.descricao)
                rota_label = _rota_label(linha, mapa_campanhas)
                if rota_label:
                    st.caption(f"🗺️ {rota_label}")
            with col2:
                st.caption("Valor")
                st.write(_moeda(linha.valor))
            with col3:
                pago_novo = st.checkbox("Pago", value=bool(linha.pago), key=f"pago_rota_{linha.id}")
                if pago_novo != bool(linha.pago):
                    findb.atualizar_pago_despesa_rota(linha.id, pago_novo)
                    st.rerun()
            with col4:
                if st.button("✏️ Editar", key=f"editar_rota_{linha.id}", use_container_width=True):
                    _editar_despesa_rota_dialog(
                        linha, opcoes_categoria, opcoes_campanha,
                        _rotulo_campanha_atual(linha.busca_id, opcoes_campanha),
                    )
                _confirmar_exclusao(
                    f"despesa_rota_{linha.id}", lambda linha=linha: findb.excluir_despesa_rota(linha.id)
                )


def _renderizar_aba_veiculo(odometro_atual):
    opcoes_campanha = _opcoes_campanha()
    categorias_veiculo = findb.listar_categorias(tipo="veiculo")
    opcoes_categoria_veiculo = [
        linha.nome for linha in categorias_veiculo.itertuples() if linha.nome != vdb.CATEGORIA_COMBUSTIVEL
    ]

    aba_abastecimento, aba_manutencao, aba_historico = st.tabs(
        ["⛽ Abastecimento", "🔧 Manutenções", "📑 Histórico do veículo"]
    )

    with aba_abastecimento:
        with st.form("form_abastecimento", clear_on_submit=True):
            st.markdown("##### Registrar abastecimento")
            col_a, col_b = st.columns(2)
            with col_a:
                data_lancamento = st.date_input("Data", value=date.today(), key="data_abastecimento")
                odometro_km = st.number_input(
                    "KM atual no painel", min_value=0.0, value=float(odometro_atual), step=1.0
                )
                litros = st.number_input("Litros abastecidos", min_value=0.0, step=1.0, format="%.2f")
            with col_b:
                valor_total = st.number_input("Valor total (R$)", min_value=0.0, step=10.0, format="%.2f")
                tanque_cheio = st.checkbox("Enchi o tanque completamente", value=True)
                rotulo_campanha = st.selectbox(
                    "Campanha/rota cadastrada (opcional)", list(opcoes_campanha.keys()), key="campanha_abastecimento"
                )
                rota_manual = st.text_input(
                    "Ou digite o nome da rota/viagem", key="rota_manual_abastecimento"
                )

            enviado = st.form_submit_button("💾 Lançar abastecimento", type="primary", use_container_width=True)
            if enviado:
                if odometro_km < odometro_atual:
                    st.error(f"O KM informado é menor que o odômetro atual registrado ({odometro_atual:,.0f} km).")
                elif litros <= 0 or valor_total <= 0:
                    st.error("Preencha os litros e o valor total.")
                else:
                    vdb.inserir_abastecimento(
                        veiculo_id=veiculo_atual["id"],
                        busca_id=opcoes_campanha[rotulo_campanha],
                        data_lancamento=data_lancamento.isoformat(),
                        odometro_km=odometro_km,
                        litros=litros,
                        valor_total=valor_total,
                        tanque_cheio=tanque_cheio,
                        rota_manual=rota_manual.strip() or None,
                    )
                    st.toast("Abastecimento registrado!", icon="⛽")
                    st.rerun()

        abastecimentos = vdb.listar_despesas_veiculo(veiculo_atual["id"], categoria=vdb.CATEGORIA_COMBUSTIVEL)
        if not abastecimentos.empty:
            mapa_campanhas = _mapa_campanhas()
            st.markdown("##### Últimos abastecimentos")
            for linha in abastecimentos.head(10).itertuples():
                with st.container(border=True):
                    col1, col2, col3, col4, col5 = st.columns([2, 2, 2, 2, 2])
                    with col1:
                        st.caption("Data / KM")
                        st.write(f"{linha.data_lancamento} — {linha.odometro_km:,.0f} km")
                        rota_label = _rota_label(linha, mapa_campanhas)
                        if rota_label:
                            st.caption(f"🗺️ {rota_label}")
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
                    with col5:
                        if st.button("✏️ Editar", key=f"editar_abast_{linha.id}", use_container_width=True):
                            _editar_abastecimento_dialog(
                                linha, opcoes_campanha,
                                _rotulo_campanha_atual(linha.busca_id, opcoes_campanha),
                            )
                        _confirmar_exclusao(
                            f"abast_{linha.id}", lambda linha=linha: vdb.excluir_despesa_veiculo(linha.id)
                        )

    with aba_manutencao:
        with st.form("form_manutencao", clear_on_submit=True):
            st.markdown("##### Registrar manutenção / gasto do veículo")
            col_a, col_b = st.columns(2)
            with col_a:
                categoria = st.selectbox("Categoria", opcoes_categoria_veiculo)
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
                    "Campanha/rota cadastrada (opcional)", list(opcoes_campanha.keys()), key="campanha_manutencao"
                )
                rota_manual = st.text_input(
                    "Ou digite o nome da rota/viagem", key="rota_manual_manutencao"
                )
            descricao = st.text_area("Descrição", height=68)

            enviado = st.form_submit_button("💾 Lançar manutenção", type="primary", use_container_width=True)
            if enviado:
                if valor_total <= 0:
                    st.error("Informe o valor do gasto.")
                else:
                    vdb.inserir_despesa_veiculo(
                        veiculo_id=veiculo_atual["id"],
                        busca_id=opcoes_campanha[rotulo_campanha],
                        categoria=categoria,
                        data_lancamento=data_lancamento.isoformat(),
                        odometro_km=odometro_km if odometro_km > 0 else None,
                        valor_total=valor_total,
                        proximo_km_alerta=proximo_alerta if proximo_alerta > 0 else None,
                        descricao=descricao,
                        rota_manual=rota_manual.strip() or None,
                    )
                    st.toast("Manutenção registrada!", icon="🔧")
                    st.rerun()

        manutencoes = vdb.listar_despesas_veiculo(veiculo_atual["id"])
        manutencoes = manutencoes[manutencoes["categoria"] != vdb.CATEGORIA_COMBUSTIVEL]
        if not manutencoes.empty:
            mapa_campanhas = _mapa_campanhas()
            st.markdown("##### Últimas manutenções")
            for linha in manutencoes.head(10).itertuples():
                with st.container(border=True):
                    col1, col2, col3, col4 = st.columns([2, 2, 2, 2])
                    with col1:
                        st.markdown(f"**{linha.categoria}**")
                        if linha.descricao:
                            st.caption(linha.descricao)
                        rota_label = _rota_label(linha, mapa_campanhas)
                        if rota_label:
                            st.caption(f"🗺️ {rota_label}")
                    with col2:
                        st.caption("Data / KM")
                        km_texto = f"{linha.odometro_km:,.0f} km" if pd.notna(linha.odometro_km) else "—"
                        st.write(f"{linha.data_lancamento} — {km_texto}")
                    with col3:
                        st.caption("Valor")
                        st.write(_moeda(linha.valor_total))
                        if pd.notna(linha.proximo_km_alerta):
                            st.caption(f"Próximo alerta: {linha.proximo_km_alerta:,.0f} km")
                    with col4:
                        if st.button("✏️ Editar", key=f"editar_manut_{linha.id}", use_container_width=True):
                            _editar_manutencao_dialog(
                                linha, opcoes_categoria_veiculo, opcoes_campanha,
                                _rotulo_campanha_atual(linha.busca_id, opcoes_campanha),
                            )
                        _confirmar_exclusao(
                            f"manut_{linha.id}", lambda linha=linha: vdb.excluir_despesa_veiculo(linha.id)
                        )

    with aba_historico:
        categoria_filtro = st.selectbox("Filtrar por categoria", ["Todas"] + vdb.TODAS_CATEGORIAS)
        categoria_param = None if categoria_filtro == "Todas" else categoria_filtro
        despesas = vdb.listar_despesas_veiculo(veiculo_atual["id"], categoria=categoria_param)
        if despesas.empty:
            st.info("Nenhum lançamento ainda.")
        else:
            tabela = despesas[
                ["data_lancamento", "categoria", "odometro_km", "litros", "valor_total", "descricao"]
            ].rename(
                columns={
                    "data_lancamento": "Data", "categoria": "Categoria", "odometro_km": "KM",
                    "litros": "Litros", "valor_total": "Valor (R$)", "descricao": "Descrição",
                }
            )
            st.dataframe(tabela, use_container_width=True, hide_index=True)
            st.caption(f"Total: {_moeda(despesas['valor_total'].sum())}")

            buffer_excel = BytesIO()
            with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
                tabela.to_excel(writer, index=False, sheet_name="Histórico Veículo")
            buffer_excel.seek(0)
            st.download_button(
                "⬇️ Exportar histórico do veículo (Excel)",
                data=buffer_excel,
                file_name=f"historico_veiculo_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )


def _renderizar_aba_dre(comissoes_df, despesas_rota_df, despesas_veiculo_df, rotulo_periodo):
    st.markdown("##### 📋 Plano de contas")
    categorias_df = findb.listar_categorias()

    with st.expander("➕ Nova categoria"):
        with st.form("form_nova_categoria", clear_on_submit=True):
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                nome_categoria = st.text_input("Nome da categoria")
            with col_b:
                tipo_categoria = st.selectbox("Tipo", ["despesa", "veiculo", "receita"])
            with col_c:
                ignorar = st.checkbox("Ignorar no DRE")
            if st.form_submit_button("💾 Criar categoria", use_container_width=True):
                if nome_categoria.strip():
                    findb.criar_categoria(nome_categoria.strip(), tipo_categoria, ignorar)
                    st.toast("Categoria criada!", icon="📋")
                    st.rerun()
                else:
                    st.error("Digite um nome pra categoria.")

    for linha in categorias_df.itertuples():
        col_nome, col_tipo, col_ignorar = st.columns([3, 2, 2])
        with col_nome:
            st.write(linha.nome)
        with col_tipo:
            st.caption(linha.tipo)
        with col_ignorar:
            novo_ignorar = st.checkbox(
                "Ignorar no DRE", value=bool(linha.ignorar_na_dre), key=f"ignorar_{linha.id}"
            )
            if novo_ignorar != bool(linha.ignorar_na_dre):
                findb.atualizar_ignorar_na_dre(linha.id, novo_ignorar)
                st.rerun()

    st.markdown("---")
    st.markdown(f"##### 📊 DRE gerencial — {rotulo_periodo}")
    st.caption("Categorias marcadas como \"ignorar no DRE\" continuam valendo no extrato de caixa, só saem dessa conta.")

    dre = findb.calcular_dre(comissoes_df, despesas_rota_df, despesas_veiculo_df, categorias_df)

    linhas_dre = pd.DataFrame(
        [
            {"Linha": "Receita (comissões recebidas)", "Valor": dre["receita"]},
            {"Linha": "(-) Custos de rota", "Valor": -dre["custo_rota"]},
            {"Linha": "(-) Custos de veículo", "Valor": -dre["custo_veiculo"]},
            {"Linha": "(=) Lucro líquido gerencial", "Valor": dre["lucro"]},
        ]
    )
    st.dataframe(
        linhas_dre.assign(Valor=linhas_dre["Valor"].map(_moeda)),
        use_container_width=True,
        hide_index=True,
    )

    buffer_excel = BytesIO()
    with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
        linhas_dre.to_excel(writer, index=False, sheet_name="DRE")
    buffer_excel.seek(0)
    st.download_button(
        "⬇️ Exportar DRE (Excel)",
        data=buffer_excel,
        file_name=f"dre_viacomercial_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


st.markdown("### 💰 Financeiro")

_renderizar_alertas_veiculo()
_renderizar_regua_meta()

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
despesas_rota_df_atual = findb.listar_despesas_rota(mes=mes_sel, ano=ano_sel, busca_id=busca_id_sel)
despesas_veiculo_df_atual = vdb.listar_despesas_veiculo(veiculo_atual["id"], mes=mes_sel, ano=ano_sel)

kpis_atual = findb.calcular_kpis(comissoes_df_atual, despesas_rota_df_atual, despesas_veiculo_df_atual)

kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
with kpi1:
    st.markdown(kpi_card_html("💵", _moeda(kpis_atual["total_vendas"]), "Vendas"), unsafe_allow_html=True)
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
    st.markdown(
        kpi_card_html("🧾", _moeda(kpis_atual["custos_totais"]), "Custos (Rota + Veículo)", cor_valor="#8B97AC"),
        unsafe_allow_html=True,
    )
with kpi5:
    cor_lucro = "#25D366" if kpis_atual["lucro_liquido"] >= 0 else "#EF4444"
    st.markdown(
        kpi_card_html("📈", _moeda(kpis_atual["lucro_liquido"]), "Lucro Líquido Real", cor_valor=cor_lucro),
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

aba_comissoes, aba_despesas_rota, aba_veiculo, aba_dre = st.tabs(
    ["💼 Comissões & Recebimentos", "🧾 Despesas de Rota", "🚗 Veículo & Frota", "📊 DRE & Plano de Contas"]
)

with aba_comissoes:
    _renderizar_aba_comissoes(busca_id_sel, comissoes_df_atual)

with aba_despesas_rota:
    _renderizar_aba_despesas_rota(busca_id_sel, despesas_rota_df_atual)

with aba_veiculo:
    _renderizar_aba_veiculo(veiculo_atual["odometro_atual"])

with aba_dre:
    _renderizar_aba_dre(comissoes_df_atual, despesas_rota_df_atual, despesas_veiculo_df_atual, rotulo_periodo_sel)
