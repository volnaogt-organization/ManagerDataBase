import os
import sqlite3
import threading
import pandas as pd

from collections import Counter
from typing import Dict, List, Any, Optional



class SQLiteManager:
    """
    Универсальный потокобезопасный менеджер SQLite.
    """
    # Общий замок для всех экземпляров класса во всех потоках
    _lock = threading.Lock()

    def __init__(
            self,
            db_path: str,
            table_name: str,
            schema: Dict[str, str],
            unique_keys: List[str],
            indexes: Optional[List[str]] = None
    ):
        if os.path.dirname(db_path):
            os.makedirs(os.path.dirname(db_path), exist_ok=True)

        self.db_path = db_path
        self.table_name = table_name if (not pd.isna(table_name) and table_name != '') else 'NO_NAME_TABEL'
        self.schema = schema
        self.unique_keys = unique_keys

        with self._lock:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
            # WAL обязателен для многопоточной работы вместо MEMORY
            self.conn.execute("PRAGMA journal_mode = WAL")
            self.conn.execute("PRAGMA synchronous = NORMAL")
            self.conn.execute("PRAGMA busy_timeout = 30000")  # Ожидание разблокировки 30 сек
            self.conn.execute("PRAGMA cache_size = -64000")  # 64 МБ
            self.conn.row_factory = sqlite3.Row

            self._create_table()
            self._create_indexes(indexes or [])

    def _create_table(self):
        """Генерирует и выполняет CREATE TABLE на основе схемы."""
        cols_def = [f"{k} {v}" for k, v in self.schema.items()]
        if self.unique_keys:
            cols_def.append(f"UNIQUE({', '.join(self.unique_keys)})")

        query = f"CREATE TABLE IF NOT EXISTS {self.table_name} ({', '.join(cols_def)})"
        with self.conn:
            self.conn.execute(query)

    def _create_indexes(self, indexes: List[str]):
        with self.conn:
            for col in indexes:
                idx_name = f"idx_{self.table_name}_{col}"
                self.conn.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {self.table_name}({col})")

    def upsert(self, data: Dict[str, Any]):
        """Универсальный UPSERT (INSERT or UPDATE)."""
        insert_cols = [k for k in self.schema.keys()
                       if 'AUTOINCREMENT' not in self.schema[k].upper() or k in data]

        filtered_data = {k: data[k] for k in insert_cols if k in data}

        col_names = ', '.join(filtered_data.keys())
        placeholders = ', '.join(['?'] * len(filtered_data))

        update_cols = [k for k in filtered_data.keys() if k not in self.unique_keys]
        update_set = ', '.join([f"{k}=excluded.{k}" for k in update_cols])

        query = f"""
            INSERT INTO {self.table_name} ({col_names}) VALUES ({placeholders})
            ON CONFLICT({', '.join(self.unique_keys)}) DO UPDATE SET {update_set}
        """
        with self._lock:
            with self.conn:
                self.conn.execute(query, tuple(filtered_data.values()))

    def get_all(self) -> List[Dict[str, Any]]:
        """Получить все записи в виде списка словарей."""
        with self._lock:
            cur = self.conn.execute(f"SELECT * FROM {self.table_name}")
            return [dict(row) for row in cur.fetchall()]

    def get_by_field(self, field: str, value: Any) -> List[Dict[str, Any]]:
        """Поиск по одному полю."""
        with self._lock:
            cur = self.conn.execute(f"SELECT * FROM {self.table_name} WHERE {field} = ?", (value,))
            return [dict(row) for row in cur.fetchall()]

    def execute_query(self, query: str, params: tuple = ()):
        """Для выполнения любых кастомных SQL-запросов."""
        with self._lock:
            with self.conn:
                cur = self.conn.execute(query, params)
                return cur.fetchall()

    def replace_all(self, rows: List[Dict[str, Any]]):
        if not rows:
            with self._lock:
                with self.conn:
                    self.conn.execute(f"DELETE FROM {self.table_name}")
            return

        if self.unique_keys:
            keys = [tuple(row.get(k, '') for k in self.unique_keys) for row in rows]
            deduped = {}
            for key, row in zip(keys, rows):
                deduped[key] = row
            rows = list(deduped.values())

        cols = list(self.schema.keys())
        placeholders = ", ".join("?" for _ in cols)
        sql = f"INSERT INTO {self.table_name} ({', '.join(cols)}) VALUES ({placeholders})"
        values = [tuple(row.get(c, '') for c in cols) for row in rows]

        with self._lock:
            with self.conn:
                self.conn.execute(f"DELETE FROM {self.table_name}")
                self.conn.executemany(sql, values)

    def execute_many(self, sql: str, params_list: List[tuple]):
        """Батч-выполнение произвольного SQL с одним commit."""
        with self._lock:
            with self.conn:
                self.conn.executemany(sql, params_list)

    def upsert_many(self, rows: List[Dict[str, Any]]):
        """Пакетный UPSERT: один prepared statement + один commit."""
        if not rows:
            return

        insert_cols = [k for k in self.schema.keys()
                       if 'AUTOINCREMENT' not in self.schema[k].upper() or k in rows[0]]

        col_names = ', '.join(insert_cols)
        placeholders = ', '.join(['?'] * len(insert_cols))

        update_cols = [k for k in insert_cols if k not in self.unique_keys]
        update_set = ', '.join([f"{k}=excluded.{k}" for k in update_cols])

        query = f"""
            INSERT INTO {self.table_name} ({col_names}) VALUES ({placeholders})
            ON CONFLICT({', '.join(self.unique_keys)}) DO UPDATE SET {update_set}
        """
        values = [tuple(row.get(c) for c in insert_cols) for row in rows]

        with self._lock:
            with self.conn:
                self.conn.executemany(query, values)

    def close(self):
        with self._lock:
            self.conn.close()
