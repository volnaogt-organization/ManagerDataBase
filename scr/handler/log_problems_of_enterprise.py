import time
import logging
import pandas as pd

from datetime import timedelta, datetime

from scr.excel_assets.readers.excel_fast_reader_row import ExcelReader
from scr.database_assets.handling_database.handler_log_problems_of_enterprise import SQLiteDatabaseLogProblemsEnterprise


class HandlerLogProblemsEnterprise:
    def __init__(self):
        self.reader_data = None
        self.data_color_cell = {}
        self.data = {}

        # Настраиваем один раз при старте
        logging.basicConfig(
            level=logging.INFO,  # Минимальный уровень (DEBUG не попадёт в лог)
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            # filename="app.log",  # Раскомментируйте, чтобы писать в файл вместо консоли
            # encoding="utf-8",    # Обязательно для кириллицы при записи в файл
        )

    def read_file(self, path_to_file):
        reader = ExcelReader(
            file_path=path_to_file
            , sheet_name='11403'
            , header_row=1
        )
        self.data = reader.get_dict_all_data()

    def save_database(self):
        database_log_problems_of_enterprise = SQLiteDatabaseLogProblemsEnterprise()
        database_log_problems_of_enterprise.delete_all()

        date = datetime.now().strftime("%d.%m.%Y")

        def fmt(v):
            return v.strftime("%d.%m.%Y") if hasattr(v, "strftime") else str(v)[:10]

        for idx_row, row_data in self.data.items():
            date_letter = fmt(row_data.get('Дата', None))
            draw_no_str = row_data.get('ДСЕ', None)
            completion_date = fmt(row_data.get('Дата выполнения:', None))
            database_log_problems_of_enterprise.set_program_db(
                Number=row_data.get('номер ', None)
                , DateLetter=date_letter
                , FullNOtarck=row_data.get('ФИО', None)
                , DrawNoStr=draw_no_str
                , ShortName=row_data.get('Наименов.', None)
                , Flow=row_data.get('Изделие', None)
                , WorkCenter=row_data.get('РЦ', None)
                , WipAtWorkCenter=row_data.get('В НЗП на РЦ', None)
                , Programmer=row_data.get('Программист ( Ф.И.О.)  ', None)
                #
                , UpAndKnError=row_data.get('Ошибка УП и КН', None)
                , NoteBasing=row_data.get('Замечание по базированию', None)
                , ProcessingNote=row_data.get('Замечание по обработке', None)
                , InquiryRegardingDdTd=row_data.get('Запрос по КД и ТД', None)
                , Rigging=row_data.get('Оснастка', None)
                , Route=row_data.get('Маршрут', None)
                , LaborIntensity=row_data.get('Трудоемкость', None)
                , RationalizationProposal=row_data.get('Рацпредложение', None)
                , Transfer=row_data.get('Перевод', None)
                , Other=row_data.get('Другое', None)
                #
                , DescriptionIssue=row_data.get('Описание вопроса ', None)
                , QuestionReceived=row_data.get('Вопрос принят ФИО', None)
                , DescriptionSolution=row_data.get('Описание решения (формат чата)', None)
                , Comment=row_data.get('коментарий', None)
                , CompletionDate=completion_date
                , QuestionWithdrawn=row_data.get('Вопрос снят ФИО', None)
                , Confirm=row_data.get('Подтверждаю (Краснов)', None)
                #
                , DateStart=date
                , DateLetterDrawNoStrCompletionDate=f'{date_letter}/{draw_no_str}/{completion_date}'
            )

    def run(self, *args):
        st_time = time.time()
        print('Проблемы и задачи УП')
        path_to_file = r"Y:\Производство\цех 100\ЧПУ 11403\Проблемы и задачи УП и технологии.xlsx"
        self.read_file(path_to_file=path_to_file)
        self.save_database()
        elapsed = time.time() - st_time
        duration = timedelta(seconds=elapsed)
        print('Готово')

        return f''

    def main(self, path_to_file):
        self.read_file(path_to_file=path_to_file)
        self.save_database()
        return self.data


if __name__ == '__main__':
    app = HandlerLogProblemsEnterprise()
    app.main(
        path_to_file=r"C:\Users\yakovlev_nd\Desktop\Tests\ManagerDataBase\Проблемы и задачи УП и технологии.xlsx"
    )
