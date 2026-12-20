import sqlite3

import pandas as pd

import db

STATUS_COMISSAO = ["Aguardando Faturamento", "A Receber", "Recebida", "Estornada"]
STATUS_ABERTOS = ["Aguardando Faturamento", "A Receber"]
CATEGORIAS_DESPESA_PADRAO = ["Combustível", "Pedágio", "Alimentação", "Hospedagem", "Outros"]
CATEGORIAS_VEICULO_PADRAO = [
    "Combustível", "Troca de Óleo", "Pneus", "Revisão / Mecânica",
    "Pedágio", "Lavagem", "Seguro / IPVA", "Outros",
]


def _colunas(conn, tabela):
    return {linha["name"] for linha in conn.execute(f"PRAGMA table_info({tabela})")}


def _tabelas_existentes(conn):
    return {
        linha["name"] for linha in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }


def _migrar_despesas_para_despesas_rota(conn):
    """Versões antigas tinham uma tabela 'despesas' simples. Renomeia pra
    'despesas_rota' preservando os dados, sem precisar recriar nada."""
    if "despesas" in _tabelas_existentes(conn) and "despesas_rota" not in _tabelas_existentes(conn):
        conn.execute("ALTER TABLE despesas RENAME TO despesas_rota")


def _seed_categorias_padrao(conn):
    existe = conn.execute("SELECT COUNT(*) AS qtd FROM categorias_financeiras").fetchone()["qtd"]
    if existe:
        return
    linhas = [("Comissão de Venda", "receita")]
    linhas += [(nome, "despesa") for nome in CATEGORIAS_DESPESA_PADRAO]
    linhas += [(nome, "veiculo") for nome in CATEGORIAS_VEICULO_PADRAO]
    conn.executemany("INSERT INTO categorias_financeiras (nome, tipo) VALUES (?, ?)", linhas)


def iniciar_tabelas():
    with db.conectar() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS comissoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER REFERENCES leads(id),
                busca_id INTEGER REFERENCES buscas(id),
                cliente_nome TEXT,
                numero_pedido TEXT,
                valor_venda REAL NOT NULL,
                percentual_comissao REAL NOT NULL,
                valor_comissao REAL NOT NULL,
                data_venda TEXT NOT NULL,
                data_previsao_pgto TEXT,
                status TEXT NOT NULL DEFAULT 'Aguardando Faturamento',
                observacoes TEXT,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )

        _migrar_despesas_para_despesas_rota(conn)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS despesas_rota (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                busca_id INTEGER REFERENCES buscas(id),
                categoria_id INTEGER REFERENCES categorias_financeiras(id),
                categoria_nome TEXT NOT NULL,
                descricao TEXT,
                valor REAL NOT NULL,
                data_despesa TEXT NOT NULL,
                pago INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        colunas_despesas_rota = _colunas(conn, "despesas_rota")
        if "categoria" in colunas_despesas_rota and "categoria_nome" not in colunas_despesas_rota:
            try:
                conn.execute("ALTER TABLE despesas_rota RENAME COLUMN categoria TO categoria_nome")
            except sqlite3.OperationalError:
                pass
        if "categoria_id" not in _colunas(conn, "despesas_rota"):
            try:
                conn.execute("ALTER TABLE despesas_rota ADD COLUMN categoria_id INTEGER")
            except sqlite3.OperationalError:
                pass
        if "rota_manual" not in _colunas(conn, "despesas_rota"):
            try:
                conn.execute("ALTER TABLE despesas_rota ADD COLUMN rota_manual TEXT")
            except sqlite3.OperationalError:
                pass
        for coluna, definicao in (
            ("data_vencimento", "TEXT"), ("data_pagamento", "TEXT"),
            ("forma_pagamento", "TEXT"), ("conta_pagamento", "TEXT"),
            ("numero_documento", "TEXT"), ("fornecedor", "TEXT"),
        ):
            if coluna not in _colunas(conn, "despesas_rota"):
                try:
                    conn.execute(f"ALTER TABLE despesas_rota ADD COLUMN {coluna} {definicao}")
                except sqlite3.OperationalError:
                    pass

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS categorias_financeiras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                tipo TEXT NOT NULL,
                ignorar_na_dre INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        _seed_categorias_padrao(conn)

        colunas_comissoes = _colunas(conn, "comissoes")
        for coluna in ("forma_pagamento", "conta_pagamento", "data_pagamento"):
            if coluna not in colunas_comissoes:
                try:
                    conn.execute(f"ALTER TABLE comissoes ADD COLUMN {coluna} TEXT")
                except sqlite3.OperationalError:
                    pass

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS metas_mensais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ano_mes TEXT NOT NULL UNIQUE,
                meta_faturamento REAL NOT NULL DEFAULT 0,
                meta_comissao REAL NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )


# --- categorias financeiras (plano de contas) --------------------------

def listar_categorias(tipo=None):
    query = "SELECT * FROM categorias_financeiras"
    params = []
    if tipo:
        query += " WHERE tipo = ?"
        params.append(tipo)
    query += " ORDER BY nome"
    with db.conectar() as conn:
        return pd.read_sql_query(query, conn, params=params)


def criar_categoria(nome, tipo, ignorar_na_dre=False):
    with db.conectar() as conn:
        conn.execute(
            "INSERT INTO categorias_financeiras (nome, tipo, ignorar_na_dre) VALUES (?, ?, ?)",
            (nome, tipo, int(bool(ignorar_na_dre))),
        )


def atualizar_ignorar_na_dre(categoria_id, ignorar_na_dre):
    with db.conectar() as conn:
        conn.execute(
            "UPDATE categorias_financeiras SET ignorar_na_dre = ? WHERE id = ?",
            (int(bool(ignorar_na_dre)), int(categoria_id)),
        )


# --- metas mensais -------------------------------------------------------

def obter_meta(ano_mes):
    with db.conectar() as conn:
        linha = conn.execute("SELECT * FROM metas_mensais WHERE ano_mes = ?", (ano_mes,)).fetchone()
        return dict(linha) if linha else None


def salvar_meta(ano_mes, meta_faturamento, meta_comissao):
    with db.conectar() as conn:
        existente = conn.execute(
            "SELECT id FROM metas_mensais WHERE ano_mes = ?", (ano_mes,)
        ).fetchone()
        if existente:
            conn.execute(
                "UPDATE metas_mensais SET meta_faturamento = ?, meta_comissao = ? WHERE ano_mes = ?",
                (float(meta_faturamento), float(meta_comissao), ano_mes),
            )
        else:
            conn.execute(
                "INSERT INTO metas_mensais (ano_mes, meta_faturamento, meta_comissao) VALUES (?, ?, ?)",
                (ano_mes, float(meta_faturamento), float(meta_comissao)),
            )


# --- comissões ------------------------------------------------------------

def inserir_comissao(lead_id, busca_id, cliente_nome, numero_pedido, valor_venda,
                      percentual_comissao, data_venda, data_previsao_pgto, observacoes,
                      status="Aguardando Faturamento", forma_pagamento=None, conta_pagamento=None,
                      data_pagamento=None):
    valor_comissao = round(float(valor_venda) * float(percentual_comissao) / 100, 2)
    with db.conectar() as conn:
        conn.execute(
            """
            INSERT INTO comissoes
                (lead_id, busca_id, cliente_nome, numero_pedido, valor_venda,
                 percentual_comissao, valor_comissao, data_venda, data_previsao_pgto,
                 status, observacoes, forma_pagamento, conta_pagamento, data_pagamento)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lead_id, busca_id, cliente_nome, numero_pedido, float(valor_venda),
                float(percentual_comissao), valor_comissao, data_venda, data_previsao_pgto,
                status, observacoes, forma_pagamento, conta_pagamento, data_pagamento,
            ),
        )
    return valor_comissao


def listar_comissoes(mes=None, ano=None, busca_id=None):
    query = "SELECT * FROM comissoes WHERE 1=1"
    params = []
    if mes and ano:
        query += " AND strftime('%Y-%m', data_venda) = ?"
        params.append(f"{ano:04d}-{mes:02d}")
    if busca_id:
        query += " AND busca_id = ?"
        params.append(busca_id)
    query += " ORDER BY data_venda DESC, id DESC"
    with db.conectar() as conn:
        return pd.read_sql_query(query, conn, params=params)


def atualizar_status_comissao(comissao_id, status):
    with db.conectar() as conn:
        conn.execute("UPDATE comissoes SET status = ? WHERE id = ?", (status, int(comissao_id)))


def atualizar_comissao(comissao_id, cliente_nome, numero_pedido, valor_venda, percentual_comissao,
                        data_venda, data_previsao_pgto, observacoes, status):
    valor_comissao = round(float(valor_venda) * float(percentual_comissao) / 100, 2)
    with db.conectar() as conn:
        conn.execute(
            """
            UPDATE comissoes
            SET cliente_nome = ?, numero_pedido = ?, valor_venda = ?, percentual_comissao = ?,
                valor_comissao = ?, data_venda = ?, data_previsao_pgto = ?, observacoes = ?, status = ?
            WHERE id = ?
            """,
            (
                cliente_nome, numero_pedido, float(valor_venda), float(percentual_comissao),
                valor_comissao, data_venda, data_previsao_pgto, observacoes, status, int(comissao_id),
            ),
        )
    return valor_comissao


def excluir_comissao(comissao_id):
    with db.conectar() as conn:
        conn.execute("DELETE FROM comissoes WHERE id = ?", (int(comissao_id),))


def total_comissoes_recebidas_ate_dia(ano, mes, dia_limite):
    with db.conectar() as conn:
        linha = conn.execute(
            """
            SELECT COALESCE(SUM(valor_comissao), 0) AS total FROM comissoes
            WHERE status = 'Recebida'
              AND strftime('%Y-%m', data_venda) = ?
              AND CAST(strftime('%d', data_venda) AS INTEGER) <= ?
            """,
            (f"{ano:04d}-{mes:02d}", dia_limite),
        ).fetchone()
        return float(linha["total"])


# --- despesas de rota -----------------------------------------------------

def inserir_despesa_rota(busca_id, categoria_id, categoria_nome, descricao, valor, data_despesa, pago,
                          rota_manual=None, data_vencimento=None, data_pagamento=None,
                          forma_pagamento=None, conta_pagamento=None, numero_documento=None,
                          fornecedor=None):
    with db.conectar() as conn:
        conn.execute(
            """
            INSERT INTO despesas_rota
                (busca_id, categoria_id, categoria_nome, descricao, valor, data_despesa, pago, rota_manual,
                 data_vencimento, data_pagamento, forma_pagamento, conta_pagamento, numero_documento,
                 fornecedor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                busca_id, categoria_id, categoria_nome, descricao, float(valor), data_despesa,
                int(bool(pago)), rota_manual, data_vencimento, data_pagamento, forma_pagamento,
                conta_pagamento, numero_documento, fornecedor,
            ),
        )


def listar_despesas_rota(mes=None, ano=None, busca_id=None):
    query = "SELECT * FROM despesas_rota WHERE 1=1"
    params = []
    if mes and ano:
        query += " AND strftime('%Y-%m', data_despesa) = ?"
        params.append(f"{ano:04d}-{mes:02d}")
    if busca_id:
        query += " AND busca_id = ?"
        params.append(busca_id)
    query += " ORDER BY data_despesa DESC, id DESC"
    with db.conectar() as conn:
        return pd.read_sql_query(query, conn, params=params)


def atualizar_pago_despesa_rota(despesa_id, pago):
    with db.conectar() as conn:
        conn.execute("UPDATE despesas_rota SET pago = ? WHERE id = ?", (int(bool(pago)), int(despesa_id)))


def atualizar_despesa_rota(despesa_id, busca_id, categoria_id, categoria_nome, descricao, valor,
                            data_despesa, pago, rota_manual):
    with db.conectar() as conn:
        conn.execute(
            """
            UPDATE despesas_rota
            SET busca_id = ?, categoria_id = ?, categoria_nome = ?, descricao = ?, valor = ?,
                data_despesa = ?, pago = ?, rota_manual = ?
            WHERE id = ?
            """,
            (
                busca_id, categoria_id, categoria_nome, descricao, float(valor),
                data_despesa, int(bool(pago)), rota_manual, int(despesa_id),
            ),
        )


def excluir_despesa_rota(despesa_id):
    with db.conectar() as conn:
        conn.execute("DELETE FROM despesas_rota WHERE id = ?", (int(despesa_id),))


# --- KPIs e DRE -------------------------------------------------------------

def calcular_kpis(comissoes_df, despesas_rota_df, despesas_veiculo_df):
    if not comissoes_df.empty:
        validas = comissoes_df[comissoes_df["status"] != "Estornada"]
        total_vendas = validas["valor_venda"].sum()
        a_receber = comissoes_df.loc[
            comissoes_df["status"].isin(STATUS_ABERTOS), "valor_comissao"
        ].sum()
        recebidas = comissoes_df.loc[comissoes_df["status"] == "Recebida", "valor_comissao"].sum()
    else:
        total_vendas = a_receber = recebidas = 0.0

    custo_rota = despesas_rota_df["valor"].sum() if not despesas_rota_df.empty else 0.0
    custo_veiculo = despesas_veiculo_df["valor_total"].sum() if not despesas_veiculo_df.empty else 0.0
    custos_totais = custo_rota + custo_veiculo

    return {
        "total_vendas": float(total_vendas),
        "a_receber": float(a_receber),
        "recebidas": float(recebidas),
        "custos_totais": float(custos_totais),
        "lucro_liquido": float(recebidas - custos_totais),
    }


def montar_extrato(comissoes_df, despesas_rota_df, despesas_veiculo_df):
    """Lê comissões, despesas de rota e despesas de veículo e devolve um
    único extrato ordenado por data, pra ser o protagonista da tela."""
    colunas = ["data", "descricao", "tipo", "categoria", "rota", "valor", "status",
               "tipo_origem", "id_origem", "veiculo_id"]

    mapa_campanhas = {
        linha.id: (linha.nome_campanha or f"{linha.termo} - {linha.cidade}")
        for linha in db.listar_buscas().itertuples()
    }

    def _rota(busca_id, rota_manual=None):
        if pd.notna(busca_id):
            return mapa_campanhas.get(int(busca_id))
        if rota_manual is not None and pd.notna(rota_manual) and str(rota_manual).strip():
            return rota_manual
        return None

    linhas = []
    for linha in comissoes_df.itertuples():
        status = (
            "Pago" if linha.status == "Recebida"
            else ("Estornada" if linha.status == "Estornada" else linha.status)
        )
        descricao = linha.cliente_nome or "Cliente avulso"
        if linha.numero_pedido:
            descricao += f" (Pedido #{linha.numero_pedido})"
        linhas.append({
            "data": linha.data_venda, "descricao": descricao, "tipo": "Entrada",
            "categoria": "Comissão de Venda", "rota": _rota(linha.busca_id),
            "valor": linha.valor_comissao, "status": status,
            "tipo_origem": "comissao", "id_origem": linha.id, "veiculo_id": None,
        })

    for linha in despesas_rota_df.itertuples():
        linhas.append({
            "data": linha.data_despesa, "descricao": linha.descricao or linha.categoria_nome,
            "tipo": "Saída", "categoria": linha.categoria_nome,
            "rota": _rota(linha.busca_id, getattr(linha, "rota_manual", None)),
            "valor": -linha.valor, "status": "Pago" if linha.pago else "A Pagar",
            "tipo_origem": "despesa_rota", "id_origem": linha.id, "veiculo_id": None,
        })

    for linha in despesas_veiculo_df.itertuples():
        linhas.append({
            "data": linha.data_lancamento, "descricao": linha.descricao or linha.categoria,
            "tipo": "Saída", "categoria": linha.categoria,
            "rota": _rota(linha.busca_id, getattr(linha, "rota_manual", None)),
            "valor": -linha.valor_total,
            "status": "Pago" if getattr(linha, "pago", 1) else "A Pagar",
            "tipo_origem": "despesa_veiculo", "id_origem": linha.id,
            "veiculo_id": linha.veiculo_id,
        })

    if not linhas:
        return pd.DataFrame(columns=colunas)

    extrato = pd.DataFrame(linhas)
    extrato["data_ordenacao"] = pd.to_datetime(extrato["data"], errors="coerce")
    extrato = extrato.sort_values("data_ordenacao", ascending=False).drop(columns="data_ordenacao")
    return extrato.reset_index(drop=True)


def calcular_dre(comissoes_df, despesas_rota_df, despesas_veiculo_df, categorias_df):
    """DRE gerencial: categorias marcadas como 'ignorar_na_dre' entram no
    extrato/fluxo de caixa normalmente, mas ficam de fora dessa conta."""
    receita = (
        comissoes_df.loc[comissoes_df["status"] == "Recebida", "valor_comissao"].sum()
        if not comissoes_df.empty else 0.0
    )

    ignoradas_rota = set(
        categorias_df.loc[
            (categorias_df["tipo"] == "despesa") & (categorias_df["ignorar_na_dre"] == 1), "nome"
        ]
    )
    custo_rota = (
        despesas_rota_df.loc[~despesas_rota_df["categoria_nome"].isin(ignoradas_rota), "valor"].sum()
        if not despesas_rota_df.empty else 0.0
    )

    ignoradas_veiculo = set(
        categorias_df.loc[
            (categorias_df["tipo"] == "veiculo") & (categorias_df["ignorar_na_dre"] == 1), "nome"
        ]
    )
    custo_veiculo = (
        despesas_veiculo_df.loc[
            ~despesas_veiculo_df["categoria"].isin(ignoradas_veiculo), "valor_total"
        ].sum()
        if not despesas_veiculo_df.empty else 0.0
    )

    return {
        "receita": float(receita),
        "custo_rota": float(custo_rota),
        "custo_veiculo": float(custo_veiculo),
        "lucro": float(receita - custo_rota - custo_veiculo),
    }
