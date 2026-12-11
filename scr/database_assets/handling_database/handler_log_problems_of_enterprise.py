import os
from typing import Dict, Any, List

from scr.database_assets.receiver_sqlite_database import SQLiteManager

LOG_PROBLEMS_OF_ENTERPRISE_SCHEMA = {
    'Number':'TEXT',
    'DateLetter': 'TEXT',
    'DrawNoStr': 'TEXT',
    'ShortName': 'TEXT',
    'WorkCenter': 'TEXT',
    'Flow': 'TEXT',
    'WipAtWorkCenter': 'TEXT',
    'Programmer': 'TEXT',

    'UpAndKnError':'TEXT',
    'NoteBasing': 'TEXT',
    'ProcessingNote':'TEXT',
    'InquiryRegardingDdTd':'TEXT',
    'Rigging':'TEXT',
    'Route':'TEXT',
    'LaborIntensity':'TEXT',
    'RationalizationProposal':'TEXT',
    'Transfer':'TEXT',
    'Other':'TEXT',

    'DescriptionIssue':'TEXT',
    'QuestionReceived':'TEXT',
    'DescriptionSolution':'TEXT',
    'Comment':'TEXT',
    'CompletionDate':'TEXT',
    'QuestionWithdrawn':'TEXT',
    'Confirm':'TEXT',
    'FullNOtarck':'TEXT',

    'DateStart':'TEXT',
    'DateLetterDrawNoStrCompletionDate':'TEXT',
}

LOG_PROBLEMS_OF_ENTERPRISE_COLUMNS = list(LOG_PROBLEMS_OF_ENTERPRISE_SCHEMA.keys())


class SQLiteDatabaseLogProblemsEnterprise:
    def __init__(self, db_path: str = r"\\volna.dmn\data\obmen\Служба Главного инженера\ОГТ\ЧПУ\Программы Python\database_program\report_table.db"):
        """
        Инициализация менеджера для Проблем и задач УП и технологий.
        :param db_path: Путь к файлу базы данных.
        """
        self.name_dict = 'log_problems_of_enterprise'

        self.data_base = SQLiteManager(
            db_path=db_path,
            table_name=self.name_dict,
            schema=LOG_PROBLEMS_OF_ENTERPRISE_SCHEMA,
            unique_keys=['DateLetterDrawNoStrCompletionDate'],
            indexes=['DrawNoStr', 'ShortName','Comment','CompletionDate', 'QuestionWithdrawn']
        )

    def get_all_db_program(self) -> Dict[str, Dict[str, Dict[str, Dict[str, Any]]]]:
        """
        Возвращает данные в формате вложенного словаря.
        Структура: WorkCenter -> DrawNoStr -> AccountingOrder -> данные_строки.
        """
        rows = self.data_base.get_all()
        result = {}

        for row in rows:
            team_no = row['WorkCenter']
            matnr = row['DrawNoStr']
            draw_no = row['DrawNoStr']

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
        data = {col: kwargs.get(col, '') for col in LOG_PROBLEMS_OF_ENTERPRISE_COLUMNS}

        existing = self.data_base.get_by_field('DateLetterDrawNoStrCompletionDate', data['DateLetterDrawNoStrCompletionDate'])

        if existing:
            old = existing[0]
            for col in LOG_PROBLEMS_OF_ENTERPRISE_COLUMNS:
                if not data[col]:
                    data[col] = old[col]

        self.data_base.upsert(data)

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
