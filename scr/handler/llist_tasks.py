import logging
import concurrent.futures

from concurrent.futures import ThreadPoolExecutor, as_completed

from scr.handler.handlers_db.assets_2012 import Header2012
from scr.handler.sz_notifications import HandlerSzNotifications
from scr.handler.log_problems_of_enterprise import HandlerLogProblemsEnterprise

from scr.database_assets.handling_database.handler_sz_notifications import SQLiteDatabaseSzNotifications
from scr.database_assets.handling_database.handler_log_problems_of_enterprise import SQLiteDatabaseLogProblemsEnterprise


class HandlerListTasks:
    def __init__(self, debug_mode=0):
        self.max_workers = 6
        self.data = {}
        # Настраиваем один раз при старте
        logging.basicConfig(
            level=logging.INFO,  # Минимальный уровень (DEBUG не попадёт в лог)
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            # filename="app.log",  # Раскомментируйте, чтобы писать в файл вместо консоли
            # encoding="utf-8",    # Обязательно для кириллицы при записи в файл
        )
        self.debug_mode = debug_mode

    def _process_single_dse(self, dse):
        data = Header2012().main(name_dse=dse)
        save_data = {}
        # for idx_row, row in data.items():
        #     DrawNoStr = row.get('DrawNoStr')
        #
        #     save_data.update(row)

        # PDrawNoStr = row.get('PDrawNoStr')
        # PShortName = row.get('PShortName')
        # DrawNoStr = row.get('DrawNoStr')
        # ShortName = row.get('ShortName')
        # PDrawNoStrDrawNoStrDataSource = f'{PDrawNoStr}/{DrawNoStr}'

        for idx_row, row in data.items():
            DrawNoStr = row.get('DrawNoStr')

            if not DrawNoStr in save_data.keys(): save_data[DrawNoStr] = {}
            row['DataSource'] = '2012'
            save_data[DrawNoStr][len(save_data[DrawNoStr].values())] = row

            data_sz = SQLiteDatabaseSzNotifications().get_program_data_DrawNoStr(DrawNoStr)
            data_jp = SQLiteDatabaseLogProblemsEnterprise().get_program_data_DrawNoStr(DrawNoStr)

            if len(data_sz) != 0:
                for row_sz in data_sz:
                    row_sz['DataSource'] = 'SZ'
                    save_data[DrawNoStr][len(save_data[DrawNoStr].values())] = row_sz
            if len(data_jp) != 0:
                for row_jp in data_jp:
                    row_jp['DataSource'] = 'JP'
                    save_data[DrawNoStr][len(save_data[DrawNoStr].values())] = row_jp
        return dse, save_data

    def run_2012_for_list(self, list_dse: list):
        save_data = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(
                    self._process_single_dse,
                    dse,
                )
                for i, dse in enumerate(list_dse)
            ]
            for future in concurrent.futures.as_completed(futures):
                # try:
                dse, result = future.result()
                if result:
                    save_data[dse] = result
            # except Exception as e:
            #     print(f"Ошибка при обработке одного из DSE: {e}")
        print('=====================================')
        print('=====================================')
        import os
        from scr.excel_assets.enters.excel_enter import ExcelDataInserter

        data_return = {}
        for PDrawNoStr, data_PDrawNoStr in save_data.items():
            for DrawNoStr, data_DrawNoStr in data_PDrawNoStr.items():

                PShortName = ''
                ShortName = ''

                for idx_row, row in data_DrawNoStr.items():
                    if not PDrawNoStr in data_return.keys(): data_return[PDrawNoStr] = {}
                    if not DrawNoStr in data_return[PDrawNoStr].keys(): data_return[DrawNoStr] = {}

                    if row.get('DataSource') in [2012, '2012']:
                        PShortName = row.get('PShortName')
                        ShortName = row.get('ShortName')

                        data_return= {
                            'PDrawNoStr': row.get('PDrawNoStr')
                            , 'PShortName': PShortName
                            , 'DrawNoStr': row.get('DrawNoStr')
                            , 'ShortName': ShortName
                            , 'WorkCenter': row.get('TeamNo')
                            , 'Comments': None
                            , 'CompletionDate': None
                            , 'DataSource': '2012'
                            , 'PDrawNoStrDrawNoStrDataSource': f'{PDrawNoStr}/{DrawNoStr}/2012'

                        }
                    elif row.get('DataSource') in ['SZ', 'sz']:
                        data_return = {
                            'PDrawNoStr': PDrawNoStr
                            , 'PShortName': PShortName
                            , 'DrawNoStr': DrawNoStr
                            , 'ShortName': ShortName
                            , 'WorkCenter': row.get('WorkCenter')
                            , 'Comments': row.get('Comments')
                            , 'CompletionDate': row.get('Completed')
                            , 'DataSource': 'SZ'
                            , 'PDrawNoStrDrawNoStrDataSource': f'{PDrawNoStr}/{DrawNoStr}/SZ'

                        }
                    elif row.get('DataSource') in ['JP', 'jp']:
                        data_return= {
                            'PDrawNoStr': PDrawNoStr
                            , 'PShortName': PShortName
                            , 'DrawNoStr': DrawNoStr
                            , 'ShortName': ShortName
                            , 'WorkCenter': row.get('WorkCenter')
                            , 'Comments': row.get('Comments')
                            , 'CompletionDate': row.get('CompletionDate')
                            , 'DataSource': 'JP'
                            , 'PDrawNoStrDrawNoStrDataSource': f'{PDrawNoStr}/{DrawNoStr}/JP'

                        }

                    from scr.database_assets.handling_database.handler_list_tasks import SQLiteDatabaseListTasks

                    SQLiteDatabaseListTasks().set_program_db(**data_return)
        # for i,ii in data_return.items():
        #     print(i,ii)
        # from datetime import datetime
        # ExcelDataInserter(file_path=os.path.join(os.getcwd(), f'Test.xlsx')).insert_data(data={'': data_return}, sheet_name=f'4435feef')

    def main(self, list_dse):
        workers = [HandlerSzNotifications(), HandlerLogProblemsEnterprise()]

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Отправляем каждую задачу в пул потоков
            futures = {
                executor.submit(worker.run, list_dse): worker.__class__.__name__
                for worker in workers

            }

            for future in as_completed(futures):
                class_name = futures[future]
                try:
                    self.data[class_name] = future.result()
                except Exception as e:
                    print(f"Ошибка в {class_name}: {e}")
                    logging.info(f"Ошибка в {class_name}: {e}")


if __name__ == '__main__':
    app = HandlerListTasks()
    # app.main(['ПБИН.464318.002-14', 'ПБИН.464651.001-05'])
    app.run_2012_for_list(['ЛТИЯ.464121.004-03'])
