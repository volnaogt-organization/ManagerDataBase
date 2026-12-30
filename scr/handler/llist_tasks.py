import logging
import threading

import pandas as pd

from typing import Dict, List, Any, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

from scr.handler.handlers_db.assets_2012 import Header2012
from scr.handler.sz_notifications import HandlerSzNotifications
from scr.handler.log_problems_of_enterprise import HandlerLogProblemsEnterprise

from scr.database_assets.handling_database.handler_list_tasks import SQLiteDatabaseListTasks

logger = logging.getLogger(__name__)


class _ThreadDB:
    """Обработчики SQLite нельзя шарить между потоками —
    держим по одному экземпляру (и соединению) на поток."""

    def __init__(self) -> None:
        self._local = threading.local()

    def _get(self, attr: str, factory):
        handler = getattr(self._local, attr, None)
        if handler is None:
            handler = factory()
            setattr(self._local, attr, handler)
        return handler

    @property
    def report2012(self):
        from scr.database_assets.handling_database.handler_report_2012 import SQLiteDatabaseReport2012
        return self._get('report2012', SQLiteDatabaseReport2012)

    @property
    def sz(self):
        from scr.database_assets.handling_database.handler_sz_notifications import SQLiteDatabaseSzNotifications
        return self._get('sz', SQLiteDatabaseSzNotifications)

    @property
    def jp(self):
        from scr.database_assets.handling_database.handler_log_problems_of_enterprise import SQLiteDatabaseLogProblemsEnterprise
        return self._get('jp', SQLiteDatabaseLogProblemsEnterprise)


class HandlerListTasks:
    def __init__(self, debug_mode: int = 0, max_workers: int = 6):
        self.max_workers = max_workers
        self.return_data: Dict[str, dict] = {}
        self.data: Dict[str, Any] = {}
        self.debug_mode = debug_mode
        self._db = _ThreadDB()

    def _process_single_dse(self, dse: str) -> Tuple[str, Dict[str, List[dict]]]:
        """Обрабатывает один DSE, собирает данные и обогащает их из других БД."""
        Header2012().main(name_dse=dse)

        save_data: Dict[str, List[dict]] = {}
        sz_cache: Dict[str, list] = {}
        jp_cache: Dict[str, list] = {}

        report_db = self._db.report2012
        sz_db = self._db.sz
        jp_db = self._db.jp

        for row in report_db.get_program_data_pdraw_no_str(draw_no_str=dse):
            draw_no = row.get('DrawNoStr')
            if not draw_no:
                continue

            rows = save_data.setdefault(draw_no, [])

            if pd.isna(row.get('ProductProg')):
                row_2012 = dict(row)
                row_2012['DataSource'] = '2012'
                rows.append(row_2012)

            if draw_no not in sz_cache:
                sz_cache[draw_no] = sz_db.get_program_data_DrawNoStr(draw_no)
            for row_sz in sz_cache[draw_no]:
                row_sz_dict = dict(row_sz)
                row_sz_dict['DataSource'] = 'SZ'
                rows.append(row_sz_dict)

            if draw_no not in jp_cache:
                jp_cache[draw_no] = jp_db.get_program_data_DrawNoStr(draw_no)
            for row_jp in jp_cache[draw_no]:
                row_jp_dict = dict(row_jp)
                row_jp_dict['DataSource'] = 'JP'
                rows.append(row_jp_dict)

        return dse, save_data

    def _collect(self, list_dse: List[str]) -> Dict[str, Dict[str, List[dict]]]:
        """Внешние хендлеры и обработка 2012 гонятся параллельно в одном пуле."""
        handlers = [HandlerSzNotifications(), HandlerLogProblemsEnterprise()]
        save_data: Dict[str, Dict[str, List[dict]]] = {}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(worker.run, list_dse): ('handler', worker.__class__.__name__)
                for worker in handlers
            }
            futures.update({
                executor.submit(self._process_single_dse, dse): ('dse', dse)
                for dse in list_dse
            })

            for future in as_completed(futures):
                kind, key = futures[future]
                try:
                    result = future.result()
                except Exception as e:
                    logger.error(f"Ошибка ({kind} {key}): {e}", exc_info=True)
                    continue

                if kind == 'handler':
                    self.data[key] = result
                    logger.debug(f"Хендлер {key} успешно завершил работу.")
                elif result[1]:
                    save_data[result[0]] = result[1]

        return save_data

    @staticmethod
    def _build_record(dse_name: str, draw_no: str, row: dict) -> dict | None:
        """Формирует одну запись для итоговой БД. None — неизвестный источник."""
        data_source = str(row.get('DataSource', '')).upper()

        record = {
            'PDrawNoStr': dse_name,
            'DrawNoStr': draw_no,
            'WorkCenter2012': None,
            'WorkCenter': None,
            'ProductProg': None,
            'Comments': None,
            'CompletionDate': None,
            'Execution': None,
            'Closed': None,
            'DateLetter': None,
            'DataSource': data_source,
        }

        if data_source == '2012':
            work_center = row.get('TeamNo')
            record.update({
                'WorkCenter2012': work_center,
                'WorkCenter': work_center,
                'ProductProg': row.get('ProductProg'),
                'PDrawNoStrDrawNoStrDataSource': f'{dse_name}/{draw_no}/{work_center}/2012',
            })
        elif data_source == 'SZ':
            work_center = row.get('WorkCenter')
            record.update({
                'DateLetter': row.get('DateLetter'),
                'WorkCenter': work_center,
                'Comments': row.get('Comments'),
                'CompletionDate': row.get('Completed'),
                'Execution': row.get('Completed'),
                'Closed': row.get('Closed'),
                'PDrawNoStrDrawNoStrDataSource': f'{dse_name}/{draw_no}/{work_center}/SZ',
            })
        elif data_source == 'JP':
            work_center = row.get('WorkCenter')
            record.update({
                'WorkCenter': work_center,
                'Comments': row.get('Comments'),
                'CompletionDate': row.get('CompletionDate'),
                'Execution': row.get('CompletionDate'),
                'PDrawNoStrDrawNoStrDataSource': f'{dse_name}/{draw_no}/{work_center}/JP',
            })
        else:
            return None

        return record

    def _save_in_database(self, save_data: Dict[str, Dict[str, List[dict]]]) -> None:
        """Собирает все записи и сохраняет одним батчем в одной транзакции."""
        if not save_data:
            logger.info("Нет данных для сохранения в БД.")
            return

        records = []

        for dse_name, draws_dict in save_data.items():
            for draw_no, rows_list in draws_dict.items():
                # Имена изделия/детали берём из записи 2012 один раз, а не в цикле
                info_2012 = next(
                    (r for r in rows_list if r.get('DataSource') == '2012'), None
                )
                p_short_name = (info_2012 or {}).get('PShortName', '')
                short_name = (info_2012 or {}).get('ShortName', '')

                for row in rows_list:
                    record = self._build_record(dse_name, draw_no, row)
                    if record is None:
                        continue

                    record['PShortName'] = p_short_name
                    record['ShortName'] = short_name
                    records.append(record)

                    self.return_data[record['PDrawNoStrDrawNoStrDataSource']] = {
                        'ДСЕ Изделия': dse_name,
                        'ДСЕ Имя Изделия': p_short_name,
                        'ДСЕ Детали': draw_no,
                        'ДСЕ Имя Детали': short_name,
                        'РЦ': record['WorkCenter'],
                        'Примечание': record['Comments'],
                        'Дата выполнено': record['CompletionDate'],
                        'Закрыто': record['Closed'],

                        'Дата письма': record['DateLetter'],
                        'Отчет': record['DataSource'],
                    }

        SQLiteDatabaseListTasks().upsert_many(records)

    def main(self, list_dse: List[str]) -> Dict[str, dict]:
        logger.debug(f"Запуск обработки для {len(list_dse)} DSE...")

        save_data = self._collect(list_dse)

        logger.debug('Сохранение в БД')
        self._save_in_database(save_data)
        logger.debug("Обработка и сохранение завершены.")

        return self.return_data.copy()


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        encoding="utf-8"
    )

    app = HandlerListTasks()
    app.main(['ЛТИЯ.464121.004-03'])