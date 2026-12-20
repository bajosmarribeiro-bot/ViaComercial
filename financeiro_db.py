import pandas as pd

import db

STATUS_COMISSAO = ["A Receber", "Recebida", "Estornada"]
CATEGORIAS_DESPESA = ["Combustível", "Pedágio", "Alimentação", "Hospedagem", "Outros"]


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
                status TEXT NOT NULL DEFAULT 'A Receber',
                observacoes TEXT,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS despesas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                busca_id INTEGER REFERENCES buscas(id),
                categoria TEXT NOT NULL,
                descricao TEXT,
                valor REAL NOT NULL,
                data_despesa TEXT NOT NULL,
                pago INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )


def inserir_comissao(lead_id, busca_id, cliente_nome, numero_pedido, valor_venda,
                      percentual_comissao, data_venda, data_previsao_pgto, observacoes):
    valor_comissao = round(float(valor_venda) * float(percentual_comissao) / 100, 2)
    with db.conectar() as conn:
        conn.execute(
            """
            INSERT INTO comissoes
                (lead_id, busca_id, cliente_nome, numero_pedido, valor_venda,
                 percentual_comissao, valor_comissao, data_venda, data_previsao_pgto,
                 status, observacoes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'A Receber', ?)
            """,
            (
                lead_id, busca_id, cliente_nome, numero_pedido, float(valor_venda),
                float(percentual_comissao), valor_comissao, data_venda, data_previsao_pgto,
                observacoes,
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


def inserir_despesa(busca_id, categoria, descricao, valor, data_despesa, pago):
    with db.conectar() as conn:
        conn.execute(
            """
            INSERT INTO despesas (busca_id, categoria, descricao, valor, data_despesa, pago)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (busca_id, categoria, descricao, float(valor), data_despesa, int(bool(pago))),
        )


def listar_despesas(mes=None, ano=None, busca_id=None):
    query = "SELECT * FROM despesas WHERE 1=1"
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


def atualizar_pago_despesa(despesa_id, pago):
    with db.conectar() as conn:
        conn.execute("UPDATE despesas SET pago = ? WHERE id = ?", (int(bool(pago)), int(despesa_id)))


def calcular_kpis(comissoes_df, despesas_df):
    if not comissoes_df.empty:
        validas = comissoes_df[comissoes_df["status"] != "Estornada"]
        total_vendas = validas["valor_venda"].sum()
        a_receber = comissoes_df.loc[comissoes_df["status"] == "A Receber", "valor_comissao"].sum()
        recebidas = comissoes_df.loc[comissoes_df["status"] == "Recebida", "valor_comissao"].sum()
    else:
        total_vendas = a_receber = recebidas = 0.0

    total_despesas = despesas_df["valor"].sum() if not despesas_df.empty else 0.0

    return {
        "total_vendas": float(total_vendas),
        "a_receber": float(a_receber),
        "recebidas": float(recebidas),
        "saldo_liquido": float(recebidas - total_despesas),
    }
