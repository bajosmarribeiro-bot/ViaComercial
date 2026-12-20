import sqlite3

import pandas as pd

import db

CATEGORIAS_MANUTENCAO = [
    "Troca de Óleo", "Pneus", "Revisão / Mecânica", "Pedágio",
    "Lavagem", "Seguro / IPVA", "Outros",
]
CATEGORIA_COMBUSTIVEL = "Combustível"
TODAS_CATEGORIAS = [CATEGORIA_COMBUSTIVEL] + CATEGORIAS_MANUTENCAO

ALERTA_AMARELO_KM = 1000


def iniciar_tabelas():
    with db.conectar() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS veiculos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                placa TEXT,
                odometro_atual REAL NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS despesas_veiculo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                veiculo_id INTEGER NOT NULL REFERENCES veiculos(id),
                busca_id INTEGER REFERENCES buscas(id),
                categoria TEXT NOT NULL,
                data_lancamento TEXT NOT NULL,
                odometro_km REAL,
                litros REAL,
                tanque_cheio INTEGER NOT NULL DEFAULT 0,
                valor_total REAL NOT NULL,
                proximo_km_alerta REAL,
                descricao TEXT,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        colunas = {
            linha["name"] for linha in conn.execute("PRAGMA table_info(despesas_veiculo)")
        }
        if "rota_manual" not in colunas:
            try:
                conn.execute("ALTER TABLE despesas_veiculo ADD COLUMN rota_manual TEXT")
            except sqlite3.OperationalError:
                pass
        if "pago" not in colunas:
            try:
                conn.execute("ALTER TABLE despesas_veiculo ADD COLUMN pago INTEGER NOT NULL DEFAULT 1")
            except sqlite3.OperationalError:
                pass
        for coluna, definicao in (
            ("data_vencimento", "TEXT"), ("data_pagamento", "TEXT"),
            ("forma_pagamento", "TEXT"), ("conta_pagamento", "TEXT"),
            ("numero_documento", "TEXT"), ("fornecedor", "TEXT"),
        ):
            if coluna not in colunas:
                try:
                    conn.execute(f"ALTER TABLE despesas_veiculo ADD COLUMN {coluna} {definicao}")
                except sqlite3.OperationalError:
                    pass


def listar_veiculos():
    with db.conectar() as conn:
        return pd.read_sql_query("SELECT * FROM veiculos ORDER BY id", conn)


def obter_ou_criar_veiculo_padrao():
    with db.conectar() as conn:
        linha = conn.execute("SELECT * FROM veiculos ORDER BY id LIMIT 1").fetchone()
        if linha:
            return dict(linha)
        cur = conn.execute(
            "INSERT INTO veiculos (nome, placa, odometro_atual) VALUES (?, ?, ?)",
            ("Meu Veículo", "", 0),
        )
        return {"id": cur.lastrowid, "nome": "Meu Veículo", "placa": "", "odometro_atual": 0}


def atualizar_veiculo(veiculo_id, nome, placa, odometro_atual):
    with db.conectar() as conn:
        conn.execute(
            "UPDATE veiculos SET nome = ?, placa = ?, odometro_atual = ? WHERE id = ?",
            (nome, placa, float(odometro_atual), int(veiculo_id)),
        )


def _atualizar_odometro_se_maior(conn, veiculo_id, km):
    conn.execute(
        "UPDATE veiculos SET odometro_atual = ? WHERE id = ? AND odometro_atual < ?",
        (float(km), int(veiculo_id), float(km)),
    )


def inserir_despesa_veiculo(veiculo_id, busca_id, categoria, data_lancamento, odometro_km,
                             valor_total, proximo_km_alerta, descricao, rota_manual=None,
                             litros=None, tanque_cheio=False, pago=True, data_vencimento=None,
                             data_pagamento=None, forma_pagamento=None, conta_pagamento=None,
                             numero_documento=None, fornecedor=None):
    with db.conectar() as conn:
        conn.execute(
            """
            INSERT INTO despesas_veiculo
                (veiculo_id, busca_id, categoria, data_lancamento, odometro_km, litros, tanque_cheio,
                 valor_total, proximo_km_alerta, descricao, rota_manual, pago, data_vencimento,
                 data_pagamento, forma_pagamento, conta_pagamento, numero_documento, fornecedor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                veiculo_id, busca_id, categoria, data_lancamento,
                float(odometro_km) if odometro_km else None,
                float(litros) if litros else None, int(bool(tanque_cheio)),
                float(valor_total), float(proximo_km_alerta) if proximo_km_alerta else None,
                descricao, rota_manual, int(bool(pago)), data_vencimento, data_pagamento,
                forma_pagamento, conta_pagamento, numero_documento, fornecedor,
            ),
        )
        if odometro_km:
            _atualizar_odometro_se_maior(conn, veiculo_id, odometro_km)


def atualizar_pago_despesa_veiculo(despesa_id, pago):
    with db.conectar() as conn:
        conn.execute(
            "UPDATE despesas_veiculo SET pago = ? WHERE id = ?", (int(bool(pago)), int(despesa_id))
        )


def atualizar_despesa_veiculo(despesa_id, busca_id, categoria, data_lancamento, odometro_km, litros,
                               tanque_cheio, valor_total, proximo_km_alerta, descricao, rota_manual):
    with db.conectar() as conn:
        conn.execute(
            """
            UPDATE despesas_veiculo
            SET busca_id = ?, categoria = ?, data_lancamento = ?, odometro_km = ?, litros = ?,
                tanque_cheio = ?, valor_total = ?, proximo_km_alerta = ?, descricao = ?, rota_manual = ?
            WHERE id = ?
            """,
            (
                busca_id, categoria, data_lancamento,
                float(odometro_km) if odometro_km else None,
                float(litros) if litros else None,
                int(bool(tanque_cheio)), float(valor_total),
                float(proximo_km_alerta) if proximo_km_alerta else None,
                descricao, rota_manual, int(despesa_id),
            ),
        )


def excluir_despesa_veiculo(despesa_id):
    with db.conectar() as conn:
        conn.execute("DELETE FROM despesas_veiculo WHERE id = ?", (int(despesa_id),))


def listar_despesas_veiculo(veiculo_id, mes=None, ano=None, categoria=None):
    query = "SELECT * FROM despesas_veiculo WHERE veiculo_id = ?"
    params = [veiculo_id]
    if mes and ano:
        query += " AND strftime('%Y-%m', data_lancamento) = ?"
        params.append(f"{ano:04d}-{mes:02d}")
    if categoria:
        query += " AND categoria = ?"
        params.append(categoria)
    query += " ORDER BY odometro_km DESC, id DESC"
    with db.conectar() as conn:
        return pd.read_sql_query(query, conn, params=params)


def calcular_consumo_medio(veiculo_id):
    """km/l calculado entre os dois últimos abastecimentos com tanque cheio
    (soma todo o combustível posto entre eles, inclusive abastecimentos
    parciais no meio do caminho)."""
    with db.conectar() as conn:
        linhas = pd.read_sql_query(
            """
            SELECT odometro_km, litros, tanque_cheio FROM despesas_veiculo
            WHERE veiculo_id = ? AND categoria = ? AND odometro_km IS NOT NULL AND litros IS NOT NULL
            ORDER BY odometro_km ASC
            """,
            conn,
            params=(veiculo_id, CATEGORIA_COMBUSTIVEL),
        )

    cheios_idx = linhas.index[linhas["tanque_cheio"] == 1].tolist()
    if len(cheios_idx) < 2:
        return None

    i1, i2 = cheios_idx[-2], cheios_idx[-1]
    distancia = linhas.loc[i2, "odometro_km"] - linhas.loc[i1, "odometro_km"]
    litros_usados = linhas.loc[i1 + 1:i2, "litros"].sum()

    if distancia <= 0 or litros_usados <= 0:
        return None
    return float(distancia / litros_usados)


def calcular_custo_por_km(veiculo_id, mes=None, ano=None):
    despesas = listar_despesas_veiculo(veiculo_id, mes=mes, ano=ano)
    com_km = despesas.dropna(subset=["odometro_km"])
    if len(com_km) < 2:
        return None
    distancia = com_km["odometro_km"].max() - com_km["odometro_km"].min()
    if distancia <= 0:
        return None
    return float(despesas["valor_total"].sum() / distancia)


def obter_alertas(veiculo_id, odometro_atual):
    """Pra cada categoria com um alerta de km definido, pega o mais recente
    e avisa se estiver a <=1000km ou já tiver vencido."""
    with db.conectar() as conn:
        linhas = pd.read_sql_query(
            """
            SELECT categoria, proximo_km_alerta
            FROM despesas_veiculo
            WHERE veiculo_id = ? AND proximo_km_alerta IS NOT NULL
            ORDER BY id DESC
            """,
            conn,
            params=(veiculo_id,),
        )

    alertas = []
    vistos = set()
    for linha in linhas.itertuples():
        if linha.categoria in vistos:
            continue
        vistos.add(linha.categoria)
        faltam = linha.proximo_km_alerta - odometro_atual
        if faltam <= 0:
            alertas.append({"categoria": linha.categoria, "faltam": faltam, "nivel": "vermelho"})
        elif faltam <= ALERTA_AMARELO_KM:
            alertas.append({"categoria": linha.categoria, "faltam": faltam, "nivel": "amarelo"})
    return alertas
