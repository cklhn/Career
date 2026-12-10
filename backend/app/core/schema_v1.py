from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "sql" / "v1_schema.sql"


def load_schema_statements(path: Path = SCHEMA_PATH) -> list[str]:
    """读取权威建表脚本，返回交由 Alembic 逐条执行的语句。"""

    statements: list[str] = []
    pending: list[str] = []
    in_dollar_quote = False
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("--"):
            continue
        pending.append(raw_line)
        if raw_line.count("$$") % 2 == 1:
            in_dollar_quote = not in_dollar_quote
        if in_dollar_quote or not line.endswith(";"):
            continue
        statement = "\n".join(pending).strip()[:-1].strip()
        pending.clear()
        if statement.upper() not in {"BEGIN", "COMMIT"}:
            statements.append(statement)
    if pending:
        raise ValueError("v1_schema.sql 最后一条 SQL 缺少分号")
    return statements
