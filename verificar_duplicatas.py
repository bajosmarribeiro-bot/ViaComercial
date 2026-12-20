import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "leads.db"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

print("--- Verificando duplicatas por telefone ---")
linhas = conn.execute(
    """
    SELECT telefone, COUNT(*) as qtd
    FROM leads
    WHERE TRIM(COALESCE(telefone, '')) != ''
    GROUP BY telefone
    HAVING COUNT(*) > 1
    """
).fetchall()
if not linhas:
    print("Nenhuma duplicata por telefone encontrada.")
for linha in linhas:
    print(f"  telefone={linha['telefone']!r}  aparece {linha['qtd']}x")
    detalhes = conn.execute(
        "SELECT id, nome, busca_id FROM leads WHERE telefone = ?", (linha["telefone"],)
    ).fetchall()
    for d in detalhes:
        print(f"    id={d['id']}  busca_id={d['busca_id']}  nome={d['nome']!r}")

print()
print("--- Rodando a limpeza de duplicatas agora ---")
antes = conn.execute("SELECT COUNT(*) as n FROM leads").fetchone()["n"]

conn.execute(
    """
    DELETE FROM leads
    WHERE TRIM(COALESCE(telefone, '')) != ''
      AND id NOT IN (
          SELECT MIN(id) FROM leads
          WHERE TRIM(COALESCE(telefone, '')) != ''
          GROUP BY telefone
      )
    """
)
conn.execute(
    """
    DELETE FROM leads
    WHERE TRIM(COALESCE(telefone, '')) = ''
      AND id NOT IN (
          SELECT MIN(id) FROM leads
          WHERE TRIM(COALESCE(telefone, '')) = ''
          GROUP BY nome, endereco
      )
    """
)
conn.commit()

depois = conn.execute("SELECT COUNT(*) as n FROM leads").fetchone()["n"]
print(f"Leads antes: {antes}  |  Leads depois: {depois}  |  Removidos: {antes - depois}")

conn.close()
