import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).parent / "leads.db"

STATUS_PADRAO = "Novo"

COLUNAS_NOVAS = {
    "destino": "TEXT",
    "place_id": "TEXT",
    "cidade": "TEXT",
    "decisor_nome": "TEXT",
    "status": "TEXT",
    "data_retorno": "TEXT",
    "notas_crm": "TEXT",
    "atualizado_em": "TEXT",
}

COLUNAS_NOVAS_BUSCAS = {
    "nome_campanha": "TEXT",
    "total_extraidos": "INTEGER",
}


@contextmanager
def conectar():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def iniciar_banco():
    with conectar() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS buscas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                termo TEXT NOT NULL,
                cidade TEXT NOT NULL,
                quantidade INTEGER NOT NULL,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                busca_id INTEGER NOT NULL REFERENCES buscas(id),
                nome TEXT,
                telefone TEXT,
                site TEXT,
                endereco TEXT,
                bairro TEXT,
                nota REAL,
                avaliacoes INTEGER,
                prioridade TEXT,
                como_chegar TEXT,
                contatado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )

        for coluna, tipo in COLUNAS_NOVAS.items():
            try:
                conn.execute(f"ALTER TABLE leads ADD COLUMN {coluna} {tipo}")
            except sqlite3.OperationalError:
                pass  # coluna já existe (banco criado antes dessa versão)

        for coluna, tipo in COLUNAS_NOVAS_BUSCAS.items():
            try:
                conn.execute(f"ALTER TABLE buscas ADD COLUMN {coluna} {tipo}")
            except sqlite3.OperationalError:
                pass  # coluna já existe (banco criado antes dessa versão)

        # campanhas salvas antes do nome existir: usa "termo - cidade" como nome
        conn.execute(
            """
            UPDATE buscas SET nome_campanha = termo || ' - ' || cidade
            WHERE nome_campanha IS NULL OR TRIM(nome_campanha) = ''
            """
        )

        # leads salvos antes da coluna "destino" existir: usa o endereço como destino
        conn.execute("UPDATE leads SET destino = endereco WHERE destino IS NULL OR destino = ''")

        # leads salvos antes do funil de "status": migra o antigo "contatado" (sim/não)
        conn.execute(
            """
            UPDATE leads
            SET status = CASE WHEN contatado = 1 THEN 'Em Contato' ELSE ? END
            WHERE status IS NULL OR status = ''
            """,
            (STATUS_PADRAO,),
        )

        _limpar_nan_salvo(conn)
        _remover_duplicados(conn)


def _limpar_nan_salvo(conn):
    """Corrige linhas antigas em que um campo vazio foi gravado como a
    palavra literal "nan" (por causa da afinidade TEXT da coluna) em vez de
    NULL — isso quebrava os botões de link."""
    for coluna in ("site", "como_chegar", "destino", "bairro", "endereco", "telefone", "nome", "place_id", "cidade"):
        conn.execute(
            f"UPDATE leads SET {coluna} = NULL WHERE LOWER(TRIM({coluna})) = 'nan'"
        )


def _remover_duplicados(conn):
    """Mantém só o lead mais antigo de cada grupo. Prioridade: place_id (o ID
    estável do Google Maps) e, só quando não há place_id, telefone ou
    nome+endereço — limpa duplicatas de buscas repetidas."""
    conn.execute(
        """
        DELETE FROM leads
        WHERE TRIM(COALESCE(place_id, '')) != ''
          AND id NOT IN (
              SELECT MIN(id) FROM leads
              WHERE TRIM(COALESCE(place_id, '')) != ''
              GROUP BY place_id
          )
        """
    )
    conn.execute(
        """
        DELETE FROM leads
        WHERE TRIM(COALESCE(place_id, '')) = ''
          AND TRIM(COALESCE(telefone, '')) != ''
          AND id NOT IN (
              SELECT MIN(id) FROM leads
              WHERE TRIM(COALESCE(place_id, '')) = ''
                AND TRIM(COALESCE(telefone, '')) != ''
              GROUP BY telefone
          )
        """
    )
    conn.execute(
        """
        DELETE FROM leads
        WHERE TRIM(COALESCE(place_id, '')) = ''
          AND TRIM(COALESCE(telefone, '')) = ''
          AND id NOT IN (
              SELECT MIN(id) FROM leads
              WHERE TRIM(COALESCE(place_id, '')) = ''
                AND TRIM(COALESCE(telefone, '')) = ''
              GROUP BY nome, endereco
          )
        """
    )


def salvar_busca(termo, cidade, quantidade, nome_campanha=None):
    nome_campanha = (nome_campanha or "").strip() or f"{termo} - {cidade}"
    with conectar() as conn:
        cur = conn.execute(
            "INSERT INTO buscas (termo, cidade, quantidade, nome_campanha) VALUES (?, ?, ?, ?)",
            (termo, cidade, quantidade, nome_campanha),
        )
        return cur.lastrowid


def atualizar_total_extraidos(busca_id, total):
    with conectar() as conn:
        conn.execute(
            "UPDATE buscas SET total_extraidos = ? WHERE id = ?", (int(total), int(busca_id))
        )


def contar_leads_por_busca():
    """Retorna {busca_id: quantidade de leads hoje vinculados a essa busca}."""
    with conectar() as conn:
        linhas = conn.execute(
            "SELECT busca_id, COUNT(*) AS qtd FROM leads GROUP BY busca_id"
        ).fetchall()
    return {linha["busca_id"]: linha["qtd"] for linha in linhas}


def _sanear(valor):
    """Converte NaN/None em None de verdade, pra nunca gravar o valor
    especial NaN num campo de texto (isso quebrava os botões de link)."""
    if valor is None:
        return None
    try:
        if pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass
    return valor


def upsert_leads(busca_id, df_final):
    """Insere os leads novos da busca. Se o lead já existir (mesmo place_id,
    ou telefone, ou nome+endereço quando não há os anteriores), não duplica
    e preserva os dados de CRM (decisor, status, notas, data de retorno) já
    preenchidos. Retorna (novos, duplicados)."""
    novos = 0
    duplicados = 0
    with conectar() as conn:
        for _, linha in df_final.iterrows():
            place_id = _sanear(linha.get("PlaceId"))
            telefone = _sanear(linha.get("Telefone"))
            nome = _sanear(linha.get("Nome"))
            endereco = _sanear(linha.get("Endereço"))

            existente = None
            if place_id and str(place_id).strip():
                existente = conn.execute(
                    "SELECT id, place_id FROM leads WHERE place_id = ? LIMIT 1", (place_id,)
                ).fetchone()
            if existente is None and telefone and str(telefone).strip():
                existente = conn.execute(
                    "SELECT id, place_id FROM leads WHERE telefone = ? LIMIT 1", (telefone,)
                ).fetchone()
            if existente is None and not (telefone and str(telefone).strip()):
                existente = conn.execute(
                    "SELECT id, place_id FROM leads WHERE nome = ? AND endereco = ? LIMIT 1",
                    (nome, endereco),
                ).fetchone()

            if existente:
                duplicados += 1
                if place_id and not existente["place_id"]:
                    conn.execute(
                        "UPDATE leads SET place_id = ? WHERE id = ?", (place_id, existente["id"])
                    )
                continue

            conn.execute(
                """
                INSERT INTO leads
                    (busca_id, place_id, nome, telefone, site, endereco, bairro, cidade,
                     nota, avaliacoes, prioridade, como_chegar, destino, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    busca_id,
                    place_id,
                    nome,
                    telefone,
                    _sanear(linha.get("Site")),
                    endereco,
                    _sanear(linha.get("Bairro")),
                    _sanear(linha.get("Cidade")),
                    float(linha["Nota"]) if pd.notna(linha.get("Nota")) else None,
                    int(linha["Avaliações"]) if pd.notna(linha.get("Avaliações")) else None,
                    _sanear(linha.get("Prioridade")),
                    _sanear(linha.get("Como chegar")),
                    _sanear(linha.get("Destino")),
                    STATUS_PADRAO,
                ),
            )
            novos += 1
    return novos, duplicados


def listar_buscas():
    with conectar() as conn:
        return pd.read_sql_query("SELECT * FROM buscas ORDER BY id DESC", conn)


def load_leads_from_db(busca_id=None):
    with conectar() as conn:
        if busca_id:
            return pd.read_sql_query(
                "SELECT * FROM leads WHERE busca_id = ? ORDER BY id", conn, params=(busca_id,)
            )
        return pd.read_sql_query("SELECT * FROM leads ORDER BY id", conn)


def update_lead_crm(lead_id, decisor_nome, status, data_retorno, notas_crm):
    with conectar() as conn:
        conn.execute(
            """
            UPDATE leads
            SET decisor_nome = ?, status = ?, data_retorno = ?, notas_crm = ?,
                atualizado_em = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (decisor_nome, status, data_retorno, notas_crm, int(lead_id)),
        )


def excluir_lead(lead_id):
    with conectar() as conn:
        conn.execute("DELETE FROM leads WHERE id = ?", (int(lead_id),))
