"""Shared route helpers for turning rows into dicts and building SQL."""

import sqlite3
from typing import Any, Dict, List, Optional, Tuple


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def rows_to_list(rows) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def build_insert(table: str, fields: Dict[str, Any]) -> Tuple[str, List[Any]]:
    cols = list(fields.keys())
    placeholders = ", ".join(["?"] * len(cols))
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"
    return sql, [fields[c] for c in cols]


def build_update(table: str, fields: Dict[str, Any], touch_updated: bool = False) -> Tuple[str, List[Any]]:
    assignments = [f"{k} = ?" for k in fields]
    if touch_updated:
        assignments.append("updated_at = CURRENT_TIMESTAMP")
    sql = f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ?"
    return sql, list(fields.values())
