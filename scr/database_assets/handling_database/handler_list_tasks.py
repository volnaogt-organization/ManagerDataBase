import os
from typing import Dict, Any, List

from scr.database_assets.receiver_sqlite_database import SQLiteManager

LIST_TASKS_SCHEMA = {
    'PDrawNoStr': 'TEXT',
    'PShortName': 'TEXT',

    'DrawNoStr': 'TEXT',
    'ShortName': 'TEXT',
    'ProductProg': 'TEXT',

    'WorkCenter2012': 'TEXT',
    'WorkCenter': 'TEXT',
    'Comments': 'TEXT',
    'CompletionDate': 'TEXT',
    'DataSource': 'TEXT',

    'Execution': 'TEXT',
    'Closed': 'TEXT',
    'DateLetter': 'TEXT',

    'PDrawNoStrDrawNoStrDataSource': 'TEXT',

}

LIST_TASKS_COLUMNS = list(LIST_TASKS_SCHEMA.keys())


class SQLiteDatabaseListTasks:
    def __init__(self,
                 db_path: str = r"\\volna.dmn\data\obmen\Служба Главного инженера\ОГТ\ЧПУ\Программы Python\database_program\report_table.db"):
        """
        Инициализация менеджера для Проблем и задач УП и технологий.
        :param db_path: Путь к файлу базы данных.
        """
        self.name_dict = 'list_tasks'

        self.data_base = SQLiteManager(
            db_path=db_path,
            table_name=self.name_dict,
            schema=LIST_TASKS_SCHEMA,
            unique_keys=['PDrawNoStrDrawNoStrDataSource'],
            indexes=['PDrawNoStr', 'DrawNoStr', 'Comments', 'CompletionDate', 'WorkCenter']
        )

    def get_all_db_program(self) -> Dict[str, Dict[str, Dict[str, Dict[str, Any]]]]:
        """
        Возвращает данные в формате вложенного словаря.
        Структура: PDrawNoStr -> DrawNoStr -> DataSource -> данные_строки.
        """
        rows = self.data_base.get_all()
        result = {}

        for row in rows:
            team_no = row['PDrawNoStr']
            matnr = row['DrawNoStr']
            draw_no = row['DataSource']

            result.setdefault(team_no, {}).setdefault(matnr, {})[draw_no] = row

        return result

    def get_program_data_PDrawNoStr(self, draw_no_str: str) -> List[Dict[str, Any]]:
        """Получить данные по конкретному DrawNoStr."""
        return self.data_base.get_by_field('DrawNoStr', draw_no_str)

    def get_program_data_DrawNoStr(self, draw_no_str: str) -> List[Dict[str, Any]]:
        """Получить данные по конкретному DrawNoStr."""
        return self.data_base.get_by_field('DrawNoStr', draw_no_str)

    def set_program_db(self, **kwargs):
        """
        Записывает или обновляет данные.
        Использует kwargs для чистоты кода при большом количестве аргументов.
        """
        data = {col: kwargs.get(col, '') for col in LIST_TASKS_COLUMNS}

        existing = self.data_base.get_by_field('PDrawNoStrDrawNoStrDataSource',
                                               data['PDrawNoStrDrawNoStrDataSource'])

        if existing:
            old = existing[0]
            for col in LIST_TASKS_COLUMNS:
                if not data[col]:
                    data[col] = old[col]

        self.data_base.upsert(data)

    def upsert_many(self, rows: List[Dict[str, Any]]) -> None:
        """Пакетная вставка/обновление: один SELECT на все ключи + один батч."""
        if not rows:
            return

        keys = [r['PDrawNoStrDrawNoStrDataSource'] for r in rows]
        placeholders = ','.join('?' * len(keys))
        query = (f"SELECT * FROM {self.data_base.table_name} "
                 f"WHERE PDrawNoStrDrawNoStrDataSource IN ({placeholders})")
        existing = {
            r['PDrawNoStrDrawNoStrDataSource']: r
            for r in self.data_base.execute_query(query, keys)
        }

        merged = []
        for row in rows:
            key = row['PDrawNoStrDrawNoStrDataSource']
            old = existing.get(key)
            if old:
                merged.append({col: row.get(col) or old[col] for col in LIST_TASKS_COLUMNS})
            else:
                merged.append({col: row.get(col, '') for col in LIST_TASKS_COLUMNS})

        self.data_base.upsert_many(merged)  # или executemany в одной транзакции

    def delete_by_name_import(self, name_import: str):
        """Удаляет все записи с указанным DateStart."""
        query = f"DELETE FROM {self.data_base.table_name} WHERE DateStart = ?"
        self.data_base.execute_query(query, (name_import,))

    def replace_all_notifications(self, rows: List[Dict[str, Any]]):
        """Полная замена содержимого таблицы уведомлений одним батчем."""
        self.data_base.replace_all(rows)

    def delete_all(self):
        """Удаляет все записи из таблицы."""
        query = f"DELETE FROM {self.data_base.table_name}"
        self.data_base.execute_query(query)

    def __del__(self):
        """Безопасное закрытие соединения при удалении объекта."""
        if hasattr(self, 'data_base') and self.data_base:
            self.data_base.close()
