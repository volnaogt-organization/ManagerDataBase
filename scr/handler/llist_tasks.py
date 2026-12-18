import logging
import concurrent.futures
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Any, Tuple

import pandas as pd

from scr.handler.handlers_db.assets_2012 import Header2012
from scr.handler.sz_notifications import HandlerSzNotifications
from scr.handler.log_problems_of_enterprise import HandlerLogProblemsEnterprise

from scr.database_assets.handling_database.handler_sz_notifications import SQLiteDatabaseSzNotifications
from scr.database_assets.handling_database.handler_log_problems_of_enterprise import SQLiteDatabaseLogProblemsEnterprise
from scr.database_assets.handling_database.handler_list_tasks import SQLiteDatabaseListTasks
from scr.database_assets.handling_database.handler_report_2012 import SQLiteDatabaseReport2012

logger = logging.getLogger(__name__)


class HandlerListTasks:
    def __init__(self, debug_mode: int = 0):
        self.max_workers = 6
        self.data: Dict[str, Any] = {}
        self.save_data: Dict[str, Any] = {}
        self.debug_mode = debug_mode

    def _process_single_dse(self, dse: str) -> Tuple[str, Dict[str, List[dict]]]:
        """Обрабатывает один DSE, собирает данные и обогащает их из других БД."""
        Header2012().main(name_dse=dse)
        # row_data = SQLiteDatabaseReport2012().get_program_data_pdraw_no_str(draw_no_str=dse)

        save_data = {}

        sz_cache = {}
        jp_cache = {}

        for row in SQLiteDatabaseReport2012().get_program_data_pdraw_no_str(draw_no_str=dse):
            draw_no = row.get('DrawNoStr')
            if not draw_no:
                continue

            # Инициализируем список для хранения всех записей по этому DrawNoStr
            if draw_no not in save_data:
                save_data[draw_no] = []

            # БЕЗОПАСНАЯ проверка ProductProg (избегает KeyError)
            product_prog = row.get('ProductProg')

            # ИСПРАВЛЕНО: Если значение ЕСТЬ и оно НЕ является пустым (NaN), то пропускаем эту строку
            if product_prog is not None and not pd.isna(product_prog):
                continue

            # 1. Добавляем данные 2012
            row_2012 = dict(row)  # Гарантируем, что это изменяемый словарь
            row_2012['DataSource'] = '2012'
            save_data[draw_no].append(row_2012)

            # 2. Добавляем данные SZ (с кэшированием)
            if draw_no not in sz_cache:
                sz_cache[draw_no] = SQLiteDatabaseSzNotifications().get_program_data_DrawNoStr(draw_no)

            for row_sz in sz_cache[draw_no]:
                row_sz_dict = dict(row_sz)  # Защита от sqlite3.Row или pandas.Series
                row_sz_dict['DataSource'] = 'SZ'
                save_data[draw_no].append(row_sz_dict)

            # 3. Добавляем данные JP (с кэшированием)
            if draw_no not in jp_cache:
                jp_cache[draw_no] = SQLiteDatabaseLogProblemsEnterprise().get_program_data_DrawNoStr(draw_no)

            for row_jp in jp_cache[draw_no]:
                row_jp_dict = dict(row_jp)
                row_jp_dict['DataSource'] = 'JP'
                save_data[draw_no].append(row_jp_dict)

        return dse, save_data

    def _run_2012_for_list(self, list_dse: List[str]) -> Dict[str, Dict[str, List[dict]]]:
        """Запускает обработку списка DSE в многопоточном режиме."""
        save_data = {}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Создаем задачи
            futures = {
                executor.submit(self._process_single_dse, dse): dse
                for dse in list_dse
            }

            # Собираем результаты
            for future in as_completed(futures):
                dse = futures[future]
                try:
                    _, result = future.result()
                    if result:
                        save_data[dse] = result
                except Exception as e:
                    logger.error(f"Ошибка при обработке DSE {dse}: {e}", exc_info=True)

        self.save_data = save_data
        return save_data

    def _save_in_database(self, save_data: Dict[str, Dict[str, List[dict]]] = None):
        """Сохраняет собранные данные в итоговую БД."""
        if not save_data:
            save_data = self.save_data

        if not save_data:
            logger.info("Нет данных для сохранения в БД.")
            return

        db_handler = SQLiteDatabaseListTasks()

        for dse_name, draws_dict in save_data.items():
            for draw_no, rows_list in draws_dict.items():


                p_short_name = ''
                short_name = ''

                for row in rows_list:
                    data_source = str(row.get('DataSource', '')).upper()

                    # Если это исходная запись 2012, обновляем имена для последующих записей
                    if data_source == '2012':
                        p_short_name = row.get('PShortName', '')
                        short_name = row.get('ShortName', '')

                    # Формируем базовую запись
                    db_record = {
                        'PDrawNoStr': dse_name,
                        'PShortName': p_short_name,
                        'DrawNoStr': draw_no,
                        'ShortName': short_name,
                    }

                    # Дополняем запись в зависимости от источника
                    if data_source == '2012':
                        db_record.update({
                            'WorkCenter2012': row.get('TeamNo'),
                            # 'WorkCenter': row.get('TeamNo'),
                            'ProductProg': row.get('ProductProg'),
                            'Comments': None,
                            'CompletionDate': None,
                            'DataSource': '2012',
                            'PDrawNoStrDrawNoStrDataSource': f'{dse_name}/{draw_no}/{row.get('TeamNo')}/2012'
                        })
                    elif data_source == 'SZ':
                        db_record.update({
                            'WorkCenter': row.get('WorkCenter'),
                            'Comments': row.get('Comments'),
                            'CompletionDate': row.get('Completed'),
                            'DataSource': 'SZ',
                            'PDrawNoStrDrawNoStrDataSource': f'{dse_name}/{draw_no}/{row.get('WorkCenter')}/SZ'
                        })
                    elif data_source == 'JP':
                        db_record.update({
                            'WorkCenter': row.get('WorkCenter'),
                            'Comments': row.get('Comments'),
                            'CompletionDate': row.get('CompletionDate'),
                            'DataSource': 'JP',
                            'PDrawNoStrDrawNoStrDataSource': f'{dse_name}/{draw_no}/{row.get('WorkCenter')}/JP'
                        })
                    else:
                        continue  # Пропускаем неизвестные источники

                    # Сохраняем в БД
                    db_handler.set_program_db(**db_record)

    def main(self, list_dse: List[str]):
        """Главный метод запуска."""
        logger.info(f"Запуск обработки для {len(list_dse)} DSE...")

        # 1. Предварительная обработка внешними хендлерами (у них есть метод .run)
        workers = [HandlerSzNotifications(), HandlerLogProblemsEnterprise()]

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(worker.run, list_dse): worker.__class__.__name__
                for worker in workers
            }

            for future in as_completed(futures):
                class_name = futures[future]
                try:
                    self.data[class_name] = future.result()
                    logger.debug(f"Хендлер {class_name} успешно завершил работу.")
                except Exception as e:
                    logger.error(f"Ошибка в хендлере {class_name}: {e}", exc_info=True)

        # 2. Основная обработка данных 2012 и сохранение в БД
        # (Метод _run_2012_for_list внутри себя уже создает свой ThreadPoolExecutor)
        logger.debug("Начало обработки данных 2012 и сохранения в БД...")
        self._run_2012_for_list(list_dse)
        self._save_in_database()
        logger.debug("Обработка и сохранение завершены.")


if __name__ == '__main__':
    # Базовая настройка логирования для запуска из консоли
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        encoding="utf-8"
    )

    app = HandlerListTasks()
    app.main(['ЛТИЯ.464121.004-03'])