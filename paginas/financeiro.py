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
MESES_ABREV = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

CORES_STATUS = {
    "Pago": "#25D366",
    "A Receber": "#F59E0B",
    "Aguardando Faturamento": "#60A5FA",
    "A Pagar": "#EF4444",
    "Estornada": "#8B97AC",
}

findb.iniciar_tabelas()
vdb.iniciar_tabelas()
veiculo_atual = vdb.obter_ou_criar_veiculo_padrao()


# --- helpers -----------------------------------------------------------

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
    opcoes = {}
    hoje = date.today()
    opcoes[_formatar_periodo(hoje.year, hoje.month)] = (hoje.year, hoje.month)
    for ano, mes in periodos:
        opcoes.setdefault(_formatar_periodo(ano, mes), (ano, mes))
    opcoes["Todos os períodos"] = (None, None)
    return opcoes


def _opcoes_campanha():
    buscas = db.listar_buscas()
    opcoes = {"Todas as campanhas": None}
    for linha in buscas.itertuples():
        nome = linha.nome_campanha or f"{linha.termo} - {linha.cidade}"
        opcoes[f"{nome} (#{linha.id})"] = linha.id
    return opcoes


def _opcoes_conta():
    opcoes = {"Todas as contas": None}
    for linha in vdb.listar_veiculos().itertuples():
        opcoes[linha.nome] = linha.id
    return opcoes


def _moeda(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _rotulo_campanha_atual(busca_id, opcoes_campanha):
    if pd.notna(busca_id):
        for rotulo, valor in opcoes_campanha.items():
            if valor == int(busca_id):
                return rotulo
    return "Todas as campanhas"


def _menu_acoes_extrato(chave, rotulo_pendente, acao_pendente, ao_editar, ao_excluir):
    chave_confirmar = f"confirmar_excluir_{chave}"
    with st.popover("⋮", use_container_width=True):
        if rotulo_pendente and acao_pendente:
            if st.button(rotulo_pendente, key=f"pendente_{chave}", use_container_width=True):
                acao_pendente()
                st.rerun()
        if st.button("✏️ Editar", key=f"editar_{chave}", use_container_width=True):
            ao_editar()
        if st.session_state.get(chave_confirmar):
            st.caption("⚠️ Excluir? Não pode ser desfeito.")
            col_sim, col_nao = st.columns(2)
            with col_sim:
                if st.button("Sim", key=f"sim_{chave}", type="primary", use_container_width=True):
                    ao_excluir()
                    st.session_state[chave_confirmar] = False
                    st.rerun()
            with col_nao:
                if st.button("Não", key=f"nao_{chave}", use_container_width=True):
                    st.session_state[chave_confirmar] = False
                    st.rerun()
        else:
            if st.button("🗑️ Excluir", key=f"excluir_{chave}", use_container_width=True):
                st.session_state[chave_confirmar] = True
                st.rerun()


def _renderizar_alertas_veiculo():
    alertas = vdb.obter_alertas(veiculo_atual["id"], veiculo_atual["odometro_atual"])
    for alerta in alertas:
        if alerta["nivel"] == "vermelho":
            st.error(f"🔴 **{alerta['categoria']}** vencida! Já passou {abs(alerta['faltam']):,.0f} km do previsto.")
        else:
            st.warning(f"🟡 **{alerta['categoria']}** se aproximando: faltam {alerta['faltam']:,.0f} km.")


# --- modais de edição (um lançamento existente) -------------------------

@st.dialog("Editar venda/comissão", width="large")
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


@st.dialog("Editar despesa de rota", width="large")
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


@st.dialog("Editar abastecimento", width="large")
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


@st.dialog("Editar manutenção", width="large")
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


# --- modal de meta -------------------------------------------------------

@st.dialog("Configurar meta do mês", width="large")
def _configurar_meta_dialog(ano_mes, meta_atual):
    meta_fat = st.number_input(
        "Meta de faturamento (R$)", min_value=0.0,
        value=float(meta_atual["meta_faturamento"]) if meta_atual else 0.0, step=500.0,
    )
    meta_com = st.number_input(
        "Meta de comissão (R$)", min_value=0.0,
        value=float(meta_atual["meta_comissao"]) if meta_atual else 0.0, step=100.0,
    )
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("💾 Salvar", type="primary", use_container_width=True, key="salvar_meta"):
            findb.salvar_meta(ano_mes, meta_fat, meta_com)
            st.toast("Meta salva!", icon="🎯")
            st.rerun()
    with col_b:
        if st.button("Cancelar", use_container_width=True, key="cancelar_meta"):
            st.rerun()


# --- modal de novo lançamento --------------------------------------------

FORMAS_PAGAMENTO = ["PIX", "Dinheiro", "Boleto", "Cartão", "Transferência"]
TIPOS_LANCAMENTO = ["Entrada (Comissão/Venda)", "Saída (Despesa de Rota)", "Veículo / Abastecimento"]
VALOR_CAMPANHA_LIVRE = "__livre__"


def _opcoes_conta_lancamento(tipo):
    veiculos = {linha.nome: linha.id for linha in vdb.listar_veiculos().itertuples()}
    if tipo == "Veículo / Abastecimento":
        return veiculos
    return {"Caixa / Conta Principal": "principal", **veiculos}


def _limpar_campos_lote():
    st.session_state["nl_valor"] = 0.0
    st.session_state["nl_descricao"] = ""
    st.session_state["nl_documento"] = ""


def _limpar_estado_lancamento():
    for chave in list(st.session_state.keys()):
        if chave.startswith("nl_"):
            del st.session_state[chave]


@st.dialog("➕ Novo Lançamento", width="large")
def modal_novo_lancamento():
    opcoes_campanha_base = _opcoes_campanha()

    # Faixa 0 — tipo, campanha/rota e lead/cliente
    col_tipo, col_campanha, col_lead = st.columns([2.2, 1.6, 1.6])
    with col_tipo:
        tipo = st.segmented_control(
            "Tipo de lançamento", TIPOS_LANCAMENTO, key="nl_tipo", default=TIPOS_LANCAMENTO[0], wrap=True
        )
    tipo = tipo or TIPOS_LANCAMENTO[0]

    with col_campanha:
        opcoes_campanha = dict(opcoes_campanha_base)
        opcoes_campanha["✏️ Outra rota (digitar)"] = VALOR_CAMPANHA_LIVRE
        rotulo_campanha = st.selectbox("Campanha/Rota", list(opcoes_campanha.keys()), key="nl_campanha")
        valor_campanha_sel = opcoes_campanha[rotulo_campanha]
        rota_manual_sel = None
        if valor_campanha_sel == VALOR_CAMPANHA_LIVRE:
            rota_manual_sel = st.text_input("Nome da rota/viagem", key="nl_rota_manual")

    lead_id_sel = None
    with col_lead:
        if tipo == "Entrada (Comissão/Venda)":
            todos_leads = db.load_leads_from_db()
            opcoes_lead = {"Nenhum (cliente avulso)": None}
            for linha in todos_leads.itertuples():
                if linha.nome:
                    opcoes_lead[f"{linha.nome} (lead #{linha.id})"] = linha.id
            rotulo_lead = st.selectbox("Lead/Cliente", list(opcoes_lead.keys()), key="nl_lead")
            lead_id_sel = opcoes_lead[rotulo_lead]
            if st.session_state.get("nl_lead_anterior") != rotulo_lead:
                st.session_state["nl_lead_anterior"] = rotulo_lead
                if lead_id_sel:
                    st.session_state["nl_cliente"] = rotulo_lead.split(" (lead #")[0]

    st.markdown("---")

    # Faixa 1 — favorecido e categoria
    col_cliente, col_categoria = st.columns(2)
    with col_cliente:
        cliente_fornecedor = st.text_input("Cliente / Fornecedor", key="nl_cliente")
    with col_categoria:
        if tipo == "Entrada (Comissão/Venda)":
            categorias = findb.listar_categorias(tipo="receita")
        elif tipo == "Saída (Despesa de Rota)":
            categorias = findb.listar_categorias(tipo="despesa")
        else:
            categorias = findb.listar_categorias(tipo="veiculo")
        opcoes_categoria = {linha.nome: linha.id for linha in categorias.itertuples()}
        rotulo_categoria = st.selectbox("Categoria *", list(opcoes_categoria.keys()), key="nl_categoria")

    # Faixa 2 — datas em sequência e valor
    with st.container(key="nl_faixa_datas"):
        col_emissao, col_vencimento, col_pagamento, col_valor = st.columns(4)
        with col_emissao:
            emissao = st.date_input("Data de Emissão", value=date.today(), key="nl_emissao")
        if st.session_state.get("nl_emissao_anterior") != emissao:
            st.session_state["nl_emissao_anterior"] = emissao
            st.session_state["nl_vencimento"] = emissao
            st.session_state["nl_pagamento"] = emissao
        with col_vencimento:
            vencimento = st.date_input("1º Vencimento", key="nl_vencimento")
        with col_pagamento:
            pagamento = st.date_input("Data de Pagamento", key="nl_pagamento")
        with col_valor:
            valor = st.number_input("Valor (R$) *", min_value=0.0, step=10.0, format="%.2f", key="nl_valor")

    litros = tanque_cheio = alerta_km = odometro_km = None
    if tipo == "Veículo / Abastecimento":
        col_odometro, col_litros, col_tanque, col_alerta = st.columns(4)
        with col_odometro:
            odometro_km = st.number_input(
                "Odômetro (km)", min_value=0.0, value=float(veiculo_atual["odometro_atual"]),
                step=1.0, key="nl_odometro",
            )
        with col_litros:
            litros = st.number_input("Litros", min_value=0.0, step=1.0, format="%.2f", key="nl_litros")
        with col_tanque:
            tanque_cheio = st.checkbox("Tanque cheio", value=True, key="nl_tanque_cheio")
        with col_alerta:
            alerta_km = st.number_input(
                "Alertar próxima troca em (km)", min_value=0.0, step=1000.0, key="nl_alerta_km"
            )

    # Faixa 3 — liquidação
    col_situacao, col_forma, col_conta = st.columns(3)
    with col_situacao:
        situacao = st.selectbox(
            "Situação", ["Pago / Realizado", "Pendente / A Receber"], key="nl_situacao"
        )
    with col_forma:
        forma_pagamento = st.selectbox("Forma de Pagamento", FORMAS_PAGAMENTO, key="nl_forma_pagamento")
    with col_conta:
        opcoes_conta = _opcoes_conta_lancamento(tipo)
        rotulos_conta = ["Selecione..."] + list(opcoes_conta.keys())
        rotulo_conta = st.selectbox("Conta / Veículo", rotulos_conta, key="nl_conta")
        conta_valida = rotulo_conta != "Selecione..."

    # Faixa 4 — detalhamento
    col_descricao, col_documento = st.columns([3, 1])
    with col_descricao:
        descricao = st.text_input("Descrição / Histórico", key="nl_descricao")
    with col_documento:
        numero_documento = st.text_input("Nº Documento/Pedido/NF", key="nl_documento")

    st.markdown("---")
    st.checkbox("Continuar adicionando em lote", key="nl_lote")
    col_cancelar, col_salvar = st.columns(2)

    with col_cancelar:
        if st.button("Cancelar", use_container_width=True, key="nl_cancelar"):
            _limpar_estado_lancamento()
            st.rerun()

    with col_salvar:
        if st.button("💾 Salvar Lançamento", type="primary", use_container_width=True, key="nl_salvar"):
            pago = situacao == "Pago / Realizado"
            erro = None
            if not valor or valor <= 0:
                erro = "Informe um valor maior que zero."
            elif tipo == "Veículo / Abastecimento" and not conta_valida:
                erro = "Selecione o veículo em Conta/Veículo."
            elif pago and not conta_valida:
                erro = "Selecione uma conta/veículo pra lançamentos já pagos."

            if erro:
                st.error(erro)
            else:
                busca_id_sel = valor_campanha_sel if valor_campanha_sel != VALOR_CAMPANHA_LIVRE else None
                conta_id_sel = opcoes_conta.get(rotulo_conta) if conta_valida else None
                conta_rotulo_sel = rotulo_conta if conta_valida else None
                data_pagamento_final = pagamento.isoformat() if pago else None

                if tipo == "Entrada (Comissão/Venda)":
                    nome_final = cliente_fornecedor.strip() or "Cliente avulso"
                    valor_comissao = findb.inserir_comissao(
                        lead_id=lead_id_sel, busca_id=busca_id_sel, cliente_nome=nome_final,
                        numero_pedido=numero_documento, valor_venda=valor, percentual_comissao=100,
                        data_venda=emissao.isoformat(), data_previsao_pgto=vencimento.isoformat(),
                        observacoes=descricao, status="Recebida" if pago else "Aguardando Faturamento",
                        forma_pagamento=forma_pagamento, conta_pagamento=conta_rotulo_sel,
                        data_pagamento=data_pagamento_final,
                    )
                    st.toast(f"Venda lançada! Comissão: {_moeda(valor_comissao)}", icon="💾")

                elif tipo == "Saída (Despesa de Rota)":
                    findb.inserir_despesa_rota(
                        busca_id=busca_id_sel, categoria_id=opcoes_categoria[rotulo_categoria],
                        categoria_nome=rotulo_categoria, descricao=descricao, valor=valor,
                        data_despesa=emissao.isoformat(), pago=pago, rota_manual=rota_manual_sel,
                        data_vencimento=vencimento.isoformat(), data_pagamento=data_pagamento_final,
                        forma_pagamento=forma_pagamento, conta_pagamento=conta_rotulo_sel,
                        numero_documento=numero_documento, fornecedor=cliente_fornecedor.strip() or None,
                    )
                    st.toast("Despesa lançada!", icon="🧾")

                else:
                    eh_combustivel = rotulo_categoria == vdb.CATEGORIA_COMBUSTIVEL
                    vdb.inserir_despesa_veiculo(
                        veiculo_id=conta_id_sel, busca_id=busca_id_sel, categoria=rotulo_categoria,
                        data_lancamento=emissao.isoformat(),
                        odometro_km=odometro_km if odometro_km and odometro_km > 0 else None,
                        valor_total=valor,
                        proximo_km_alerta=alerta_km if alerta_km and alerta_km > 0 else None,
                        descricao=descricao, rota_manual=rota_manual_sel,
                        litros=litros if eh_combustivel and litros and litros > 0 else None,
                        tanque_cheio=bool(tanque_cheio) if eh_combustivel else False,
                        pago=pago, data_vencimento=vencimento.isoformat(),
                        data_pagamento=data_pagamento_final, forma_pagamento=forma_pagamento,
                        conta_pagamento=conta_rotulo_sel, numero_documento=numero_documento,
                        fornecedor=cliente_fornecedor.strip() or None,
                    )
                    st.toast("Lançamento de veículo registrado!", icon="🚗")

                if st.session_state.get("nl_lote"):
                    _limpar_campos_lote()
                    st.rerun(scope="fragment")
                else:
                    _limpar_estado_lancamento()
                    st.rerun()


# --- visões secundárias ---------------------------------------------------

CORES_TIPO = {"Entrada": "#25D366", "Saída": "#EF4444"}

COLUNAS_EXTRATO = [1.1, 2.8, 0.9, 1.5, 1.3, 1.3, 1.8]


def _badge_html(texto, cor):
    return f"<span class='badge' style='color:{cor}; border-color:{cor}44;'>{texto}</span>"


def _renderizar_cabecalho_extrato():
    colunas = st.columns(COLUNAS_EXTRATO)
    for col, rotulo in zip(colunas, ["DATA", "DESCRIÇÃO", "TIPO", "CATEGORIA", "VALOR", "STATUS", "AÇÕES"]):
        with col:
            st.caption(f"**{rotulo}**")
    st.markdown("<hr style='margin:2px 0 10px 0; border-color:var(--cor-borda);'>", unsafe_allow_html=True)


def _renderizar_linha_extrato(linha, comissoes_por_id, despesas_rota_por_id, despesas_veiculo_por_id,
                               opcoes_categoria_despesa, opcoes_campanha, opcoes_categoria_veiculo):
    with st.container(border=True):
        col_data, col_desc, col_tipo, col_categoria, col_valor, col_status, col_acoes = st.columns(
            COLUNAS_EXTRATO
        )
        with col_data:
            st.write(linha.data)
        with col_desc:
            st.markdown(f"**{linha.descricao}**")
            if linha.rota:
                st.caption(f"🗺️ {linha.rota}")
        with col_tipo:
            cor_tipo = CORES_TIPO.get(linha.tipo, "#8B97AC")
            st.markdown(_badge_html(linha.tipo, cor_tipo), unsafe_allow_html=True)
        with col_categoria:
            st.write(linha.categoria)
        with col_valor:
            cor_valor = "#25D366" if linha.tipo == "Entrada" else "#EF4444"
            sinal = "+" if linha.tipo == "Entrada" else "-"
            st.markdown(
                f"<div style='text-align:right; color:{cor_valor}; font-weight:600;'>"
                f"{sinal}{_moeda(abs(linha.valor))}</div>",
                unsafe_allow_html=True,
            )
        with col_status:
            cor_status = CORES_STATUS.get(linha.status, "#8B97AC")
            st.markdown(_badge_html(linha.status, cor_status), unsafe_allow_html=True)
        with col_acoes:
            chave = f"{linha.tipo_origem}_{linha.id_origem}"

            if linha.tipo_origem == "comissao":
                original = comissoes_por_id.get(linha.id_origem)
                if original is not None:
                    rotulo_pendente, acao_pendente = None, None
                    if original.status == "Aguardando Faturamento":
                        rotulo_pendente = "📄 Marcar como Faturado"
                        acao_pendente = lambda o=original: findb.atualizar_status_comissao(o.id, "A Receber")
                    elif original.status == "A Receber":
                        rotulo_pendente = "✅ Marcar como Recebido"
                        acao_pendente = lambda o=original: findb.atualizar_status_comissao(o.id, "Recebida")
                    _menu_acoes_extrato(
                        chave, rotulo_pendente, acao_pendente,
                        lambda o=original: _editar_comissao_dialog(o),
                        lambda o=original: findb.excluir_comissao(o.id),
                    )

            elif linha.tipo_origem == "despesa_rota":
                original = despesas_rota_por_id.get(linha.id_origem)
                if original is not None:
                    rotulo_pendente = None if original.pago else "✅ Marcar como Pago"
                    acao_pendente = (
                        None if original.pago
                        else (lambda o=original: findb.atualizar_pago_despesa_rota(o.id, True))
                    )
                    _menu_acoes_extrato(
                        chave, rotulo_pendente, acao_pendente,
                        lambda o=original: _editar_despesa_rota_dialog(
                            o, opcoes_categoria_despesa, opcoes_campanha,
                            _rotulo_campanha_atual(o.busca_id, opcoes_campanha),
                        ),
                        lambda o=original: findb.excluir_despesa_rota(o.id),
                    )

            elif linha.tipo_origem == "despesa_veiculo":
                original = despesas_veiculo_por_id.get(linha.id_origem)
                if original is not None:
                    pago_atual = getattr(original, "pago", 1)
                    rotulo_pendente = None if pago_atual else "✅ Marcar como Pago"
                    acao_pendente = (
                        None if pago_atual
                        else (lambda o=original: vdb.atualizar_pago_despesa_veiculo(o.id, True))
                    )

                    def _editar_veiculo(o=original):
                        if o.categoria == vdb.CATEGORIA_COMBUSTIVEL:
                            _editar_abastecimento_dialog(
                                o, opcoes_campanha, _rotulo_campanha_atual(o.busca_id, opcoes_campanha),
                            )
                        else:
                            _editar_manutencao_dialog(
                                o, opcoes_categoria_veiculo, opcoes_campanha,
                                _rotulo_campanha_atual(o.busca_id, opcoes_campanha),
                            )

                    _menu_acoes_extrato(
                        chave, rotulo_pendente, acao_pendente,
                        _editar_veiculo,
                        lambda o=original: vdb.excluir_despesa_veiculo(o.id),
                    )


def _renderizar_extrato(comissoes_df, despesas_rota_df, despesas_veiculo_df):
    opcoes_campanha = _opcoes_campanha()
    opcoes_conta = _opcoes_conta()
    categorias_despesa = findb.listar_categorias(tipo="despesa")
    opcoes_categoria_despesa = {linha.nome: linha.id for linha in categorias_despesa.itertuples()}
    categorias_veiculo = findb.listar_categorias(tipo="veiculo")
    opcoes_categoria_veiculo = [linha.nome for linha in categorias_veiculo.itertuples()]

    col_busca, col_campanha, col_conta = st.columns([2, 2, 2])
    with col_busca:
        texto_busca = st.text_input("🔎 Buscar (descrição, categoria, valor)", "")
    with col_campanha:
        rotulo_campanha_sel = st.selectbox("Campanha/Rota", list(opcoes_campanha.keys()))
    with col_conta:
        rotulo_conta_sel = st.selectbox("Conta/Veículo", list(opcoes_conta.keys()))

    status_sel = st.pills("Status", ["Todos", "A Pagar", "A Receber", "Pago"], default="Todos") or "Todos"

    extrato = findb.montar_extrato(comissoes_df, despesas_rota_df, despesas_veiculo_df)

    busca_id_sel = opcoes_campanha[rotulo_campanha_sel]
    if busca_id_sel is not None:
        mapa_campanhas_nome = {v: k for k, v in opcoes_campanha.items() if v is not None}
        extrato = extrato[extrato["rota"] == mapa_campanhas_nome.get(busca_id_sel)]

    conta_id_sel = opcoes_conta[rotulo_conta_sel]
    if conta_id_sel is not None:
        extrato = extrato[(extrato["tipo_origem"] == "despesa_veiculo") & (extrato["veiculo_id"] == conta_id_sel)]

    if status_sel == "A Receber":
        extrato = extrato[extrato["status"].isin(["A Receber", "Aguardando Faturamento"])]
    elif status_sel != "Todos":
        extrato = extrato[extrato["status"] == status_sel]

    if texto_busca.strip():
        termo = texto_busca.strip().lower()
        extrato = extrato[
            extrato["descricao"].str.lower().str.contains(termo, na=False)
            | extrato["categoria"].str.lower().str.contains(termo, na=False)
            | extrato["valor"].astype(str).str.contains(termo, na=False)
        ]

    st.caption(f"{len(extrato)} lançamento(s)")

    if extrato.empty:
        st.info("Nenhum lançamento encontrado com esses filtros.")
        return

    comissoes_por_id = {linha.id: linha for linha in comissoes_df.itertuples()}
    despesas_rota_por_id = {linha.id: linha for linha in despesas_rota_df.itertuples()}
    despesas_veiculo_por_id = {linha.id: linha for linha in despesas_veiculo_df.itertuples()}

    with st.container(key="fin_extrato_tabela"):
        _renderizar_cabecalho_extrato()
        for linha in extrato.itertuples():
            _renderizar_linha_extrato(
                linha, comissoes_por_id, despesas_rota_por_id, despesas_veiculo_por_id,
                opcoes_categoria_despesa, opcoes_campanha, opcoes_categoria_veiculo,
            )


def _renderizar_dre_e_categorias(comissoes_df, despesas_rota_df, despesas_veiculo_df, rotulo_periodo):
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


def _renderizar_frota(rotulo_periodo):
    with st.expander("⚙️ Dados do veículo"):
        with st.form("form_dados_veiculo"):
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                nome = st.text_input("Nome/apelido", value=veiculo_atual["nome"])
            with col_b:
                placa = st.text_input("Placa", value=veiculo_atual["placa"] or "")
            with col_c:
                odometro = st.number_input(
                    "Odômetro atual (km)", min_value=0.0, value=float(veiculo_atual["odometro_atual"]), step=1.0
                )
            if st.form_submit_button("💾 Salvar"):
                vdb.atualizar_veiculo(veiculo_atual["id"], nome, placa, odometro)
                st.toast("Dados do veículo atualizados!", icon="🚗")
                st.rerun()

    consumo_medio = vdb.calcular_consumo_medio(veiculo_atual["id"])
    custo_km = vdb.calcular_custo_por_km(veiculo_atual["id"])

    col1, col2, col3 = st.columns(3)
    with col1:
        valor_consumo = f"{consumo_medio:.1f} km/l" if consumo_medio else "—"
        st.markdown(kpi_card_html("⛽", valor_consumo, "Consumo Médio (último ciclo)", cor_valor="#25D366"), unsafe_allow_html=True)
    with col2:
        valor_custo_km = (_moeda(custo_km) + "/km") if custo_km else "—"
        st.markdown(kpi_card_html("📉", valor_custo_km, "Custo por KM Rodado", cor_valor="#F59E0B"), unsafe_allow_html=True)
    with col3:
        st.markdown(
            kpi_card_html("🧭", f"{veiculo_atual['odometro_atual']:,.0f} km", "Odômetro Atual", cor_valor="#6366F1"),
            unsafe_allow_html=True,
        )

    st.markdown("---")
    categoria_filtro = st.selectbox("Filtrar histórico por categoria", ["Todas"] + vdb.TODAS_CATEGORIAS)
    categoria_param = None if categoria_filtro == "Todas" else categoria_filtro
    despesas = vdb.listar_despesas_veiculo(veiculo_atual["id"], categoria=categoria_param)
    if despesas.empty:
        st.info("Nenhum lançamento do veículo ainda.")
        return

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


def _renderizar_exportar(comissoes_df, despesas_rota_df, despesas_veiculo_df, categorias_df, rotulo_periodo):
    extrato = findb.montar_extrato(comissoes_df, despesas_rota_df, despesas_veiculo_df)
    if not extrato.empty:
        buffer_extrato = BytesIO()
        with pd.ExcelWriter(buffer_extrato, engine="openpyxl") as writer:
            extrato.drop(columns=["tipo_origem", "id_origem", "veiculo_id"]).to_excel(
                writer, index=False, sheet_name="Extrato"
            )
        buffer_extrato.seek(0)
        st.download_button(
            f"⬇️ Exportar Extrato — {rotulo_periodo} (Excel)",
            data=buffer_extrato,
            file_name=f"extrato_viacomercial_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    else:
        st.info("Nenhum lançamento no período selecionado pra exportar.")

    dre = findb.calcular_dre(comissoes_df, despesas_rota_df, despesas_veiculo_df, categorias_df)
    linhas_dre = pd.DataFrame(
        [
            {"Linha": "Receita (comissões recebidas)", "Valor": dre["receita"]},
            {"Linha": "(-) Custos de rota", "Valor": -dre["custo_rota"]},
            {"Linha": "(-) Custos de veículo", "Valor": -dre["custo_veiculo"]},
            {"Linha": "(=) Lucro líquido gerencial", "Valor": dre["lucro"]},
        ]
    )
    buffer_dre = BytesIO()
    with pd.ExcelWriter(buffer_dre, engine="openpyxl") as writer:
        linhas_dre.to_excel(writer, index=False, sheet_name="DRE")
    buffer_dre.seek(0)
    st.download_button(
        f"⬇️ Exportar DRE — {rotulo_periodo} (Excel)",
        data=buffer_dre,
        file_name=f"dre_viacomercial_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    historico_veiculo = vdb.listar_despesas_veiculo(veiculo_atual["id"])
    if not historico_veiculo.empty:
        tabela_veiculo = historico_veiculo[
            ["data_lancamento", "categoria", "odometro_km", "litros", "valor_total", "descricao"]
        ].rename(
            columns={
                "data_lancamento": "Data", "categoria": "Categoria", "odometro_km": "KM",
                "litros": "Litros", "valor_total": "Valor (R$)", "descricao": "Descrição",
            }
        )
        buffer_veiculo = BytesIO()
        with pd.ExcelWriter(buffer_veiculo, engine="openpyxl") as writer:
            tabela_veiculo.to_excel(writer, index=False, sheet_name="Histórico Veículo")
        buffer_veiculo.seek(0)
        st.download_button(
            "⬇️ Exportar Histórico Completo do Veículo (Excel)",
            data=buffer_veiculo,
            file_name=f"historico_veiculo_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )


# --- cabeçalho -------------------------------------------------------------

opcoes_periodo_atual = _opcoes_periodo()
rotulos_periodo = list(opcoes_periodo_atual.keys())

col_titulo, col_meta, col_periodo, col_novo = st.columns([1.6, 2.6, 1.6, 1.6])
with col_titulo:
    st.markdown("### 💰 Financeiro")
    st.markdown(
        '<span class="badge" style="color:var(--cor-acento-2); '
        'border-color:var(--cor-acento-2)44; margin-top:-10px; display:inline-block;">'
        "Gestão Financeira</span>",
        unsafe_allow_html=True,
    )
with col_periodo:
    rotulo_periodo_sel = st.selectbox("Período", rotulos_periodo, label_visibility="collapsed")
ano_sel, mes_sel = opcoes_periodo_atual[rotulo_periodo_sel]

with col_meta:
    if ano_sel and mes_sel:
        ano_mes_sel = f"{ano_sel:04d}-{mes_sel:02d}"
        meta = findb.obter_meta(ano_mes_sel)
        comissoes_meta = findb.listar_comissoes(mes=mes_sel, ano=ano_sel)
        recebido_mes = (
            comissoes_meta.loc[comissoes_meta["status"] == "Recebida", "valor_comissao"].sum()
            if not comissoes_meta.empty else 0.0
        )
        meta_comissao_valor = meta["meta_comissao"] if meta else 0.0
        pct = (recebido_mes / meta_comissao_valor * 100) if meta_comissao_valor else 0.0
        st.markdown(
            f"🎯 Meta {MESES_ABREV[mes_sel - 1]}/{ano_sel}: **{pct:.0f}%** · "
            f"{_moeda(recebido_mes)} / {_moeda(meta_comissao_valor)}"
        )
        if st.button("⚙️ Configurar meta", key="btn_config_meta"):
            _configurar_meta_dialog(ano_mes_sel, meta)
    else:
        st.caption("Selecione um mês específico pra ver a meta.")

with col_novo:
    if st.button("➕ Novo Lançamento", type="primary", use_container_width=True):
        modal_novo_lancamento()

_renderizar_alertas_veiculo()

# --- dados do período e KPIs -----------------------------------------------

comissoes_df_periodo = findb.listar_comissoes(mes=mes_sel, ano=ano_sel)
despesas_rota_df_periodo = findb.listar_despesas_rota(mes=mes_sel, ano=ano_sel)
despesas_veiculo_df_periodo = vdb.listar_despesas_veiculo(veiculo_atual["id"], mes=mes_sel, ano=ano_sel)

kpis_atual = findb.calcular_kpis(comissoes_df_periodo, despesas_rota_df_periodo, despesas_veiculo_df_periodo)

with st.container(key="fin_kpis"):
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
            kpi_card_html(
                "🧾", _moeda(kpis_atual["custos_totais"]), "Custos (Rota + Veículo)",
                cor_valor="var(--cor-texto-secundario)",
            ),
            unsafe_allow_html=True,
        )
    with kpi5:
        cor_lucro = "#25D366" if kpis_atual["lucro_liquido"] >= 0 else "#EF4444"
        st.markdown(
            kpi_card_html("📈", _moeda(kpis_atual["lucro_liquido"]), "Lucro Líquido Real", cor_valor=cor_lucro),
            unsafe_allow_html=True,
        )

st.markdown("<br>", unsafe_allow_html=True)

visao = st.radio(
    "Visão", ["📑 Extrato", "📊 DRE & Categorias", "🚗 Frota & KM", "⬇️ Exportar"],
    horizontal=True, label_visibility="collapsed",
)

if visao == "📑 Extrato":
    _renderizar_extrato(comissoes_df_periodo, despesas_rota_df_periodo, despesas_veiculo_df_periodo)
elif visao == "📊 DRE & Categorias":
    _renderizar_dre_e_categorias(
        comissoes_df_periodo, despesas_rota_df_periodo, despesas_veiculo_df_periodo, rotulo_periodo_sel
    )
elif visao == "🚗 Frota & KM":
    _renderizar_frota(rotulo_periodo_sel)
else:
    categorias_df_atual = findb.listar_categorias()
    _renderizar_exportar(
        comissoes_df_periodo, despesas_rota_df_periodo, despesas_veiculo_df_periodo,
        categorias_df_atual, rotulo_periodo_sel,
    )
