import os
import time
import concurrent.futures

from datetime import timedelta, datetime

from scr.handler.handlers_db.assets_1010 import Header1010
from scr.handler.handlers_db.assets_2012 import Header2012

from scr.handler.annual_plan import HandlerAnnualPlan
from scr.handler.queue_management import HandlerQueueManagement
from scr.handler.sz_notifications import HandlerSzNotifications
from scr.handler.log_problems_of_enterprise import HandlerLogProblemsEnterprise


class MainLogic:
    def __init__(self):
        pass

    def _process_single_dse(self, dse, dse_index, total_dse, user_selected_program):
        """
        Изолированная функция-воркер.
        Она создает СВОЙ собственный экземпляр класса отчета,
        чтобы потоки не мешали друг другу.
        """
        row_index_list_dse = f'{dse_index}/{total_dse}'

        if user_selected_program == 1010:
            report_handler = Header1010()
            result = report_handler.main(name_dse=dse, row_index_list_dse=row_index_list_dse)
        elif user_selected_program == 2012:
            report_handler = Header2012()
            result = report_handler.main(name_dse=dse, row_index_list_dse=row_index_list_dse)
        else:
            return None

        return dse, result

    @staticmethod
    def start_copy_report(path_to_excel_file, user_selected_program: int = None):
        if user_selected_program is None:
            return
        if user_selected_program == 365:
            os.path.isfile(path_to_excel_file)
            HandlerAnnualPlan().main(path_to_excel_file)
        elif user_selected_program == 3:
            os.path.isfile(path_to_excel_file)
            save_data = HandlerQueueManagement().main(path_to_excel_file)

            from scr.excel_assets.enters.excel_enter import ExcelDataInserter

            writer = ExcelDataInserter(file_path=os.path.join(os.getcwd(), 'result_manager_database_reports.xlsx'))
            writer.insert_data(data={'': save_data},
                               sheet_name=f'QM {datetime.now().strftime("%d.%m.%Y")}')

    def start_semi_automatic_update_report(self, path_to_excel_file: str, user_selected_program: int = None):
        if user_selected_program is None:
            return
        os.path.isfile(path_to_excel_file)
        if user_selected_program == 4:
            HandlerSzNotifications().main(path_to_file=path_to_excel_file)
        elif user_selected_program == 5:
            HandlerLogProblemsEnterprise().main(path_to_file=path_to_excel_file)

    def start_generate_report_database_volna(self, dse_list: list, user_selected_program: int = None, save_input=0,
                                             max_threads=6):
        if user_selected_program is None or not dse_list:
            return

        save_data = {}
        total_dse = len(dse_list)
        t_start = time.time()

        print(f"      ├ Начало обработки {total_dse} элементов в {max_threads} потоков...")

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_threads) as executor:
            futures = [
                executor.submit(
                    self._process_single_dse,
                    dse,
                    i + 1,
                    total_dse,
                    user_selected_program
                )
                for i, dse in enumerate(dse_list)
            ]

            for future in concurrent.futures.as_completed(futures):
                try:
                    dse, result = future.result()
                    if result:
                        save_data[dse] = result
                except Exception as e:
                    print(f"Ошибка при обработке одного из DSE: {e}")

        elapsed = time.time() - t_start
        duration = timedelta(seconds=elapsed)
        print(f'      ├ Время обращения к базе данных: {duration}')

        if bool(save_input):
            from scr.excel_assets.enters.excel_enter import ExcelDataInserter

            writer = ExcelDataInserter(file_path=os.path.join(os.getcwd(), 'result_manager_database_reports.xlsx'))
            writer.insert_data(data=save_data,
                               sheet_name=f'rep-{user_selected_program} date-{datetime.now().strftime("%d.%m.%Y")}')
