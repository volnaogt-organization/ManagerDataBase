import os
import time
import random
import logging

from datetime import timedelta
from pathlib import Path

from scr.manager_database import MainLogic
from scr.handler.handlers_excel.handler_reader_excel import DataAcquisition, ReaderExcelColumn

# ─── Константы ───────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)

RESULT_REPORT_PATH = Path.cwd() / 'result_manager_database_reports.xlsx'

PROGRAMS_NO_SAVE = {365, 4}

PROGRAM_ALIASES = {
    '1': 1010, '1010': 1010,
    '2': 2012, '2012': 2012,
    '3': 3,
    '4': 4, 'сз': 4,
    '5': 5, 'жп': 5, 'журнал проблем': 5,
    '6': 6, 'список': 6, 'задачи': 6,
    '365': 365, 'годовой отчет': 365, 'годовой отчёт': 365,
}

DEFAULT_REPORT_PATHS = {
    4: r"Y:\Служба Главного инженера\ОГТ\ЧПУ\ДСЕ по СЗ и Извещениям.xlsx",
    5: r"Y:\Производство\цех 100\ЧПУ 11403\Проблемы и задачи УП и технологии.xlsx",
}


# ─── Утилиты ─────────────────────────────────────────────────────────────────
def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def strip_path(path: str) -> str:
    """Убирает кавычки и пробелы из пути, скопированного из проводника."""
    return path.strip().replace('"', '').replace("'", '')


def split_dse_input(raw: str) -> list[str]:
    """Разбирает строку с ДСЕ, разделённых символом '$'."""
    return [part.strip() for part in raw.split('$') if part.strip()]


def ask_open_excel(indent: str = '   ') -> None:
    answer = input(f'{indent}└ Открыть excel файл? [y/N]: ').strip().lower()
    if answer in ('y', 'yes'):
        os.startfile(RESULT_REPORT_PATH)


def report_duration(duration: timedelta, no_save: bool, indent: str = '   ') -> None:
    bullet = '└' if no_save else '├'
    print(f'{indent}{bullet}[Success] Время выполнения программы: {duration} сек.')


def run_and_report(action, program: int, indent: str = '   ') -> None:
    """Выполняет действие, замеряет время, печатает отчёт и предлагает открыть файл."""
    start = time.time()
    action()
    duration = timedelta(seconds=time.time() - start)
    no_save = program in PROGRAMS_NO_SAVE
    report_duration(duration, no_save, indent)
    if not no_save:
        ask_open_excel(indent)


# ─── Промпты ─────────────────────────────────────────────────────────────────
def main_menu_prompt() -> str:
    line = 'Выберите отчет который хотите обновить в базе данных:'
    pad = (61 - len(line) - 2) / 2
    return f"""╔══════════════════════════════════════════════════════════════╗
{'║':<22} {'Manager DataBase':<40}║
╚══════════════════════════════════════════════════════════════╝
  ┌───────────────────────────────────────────────────────────┐
 ┌┤{'':<{pad}}{line}{'':<{pad}}│
 │└───────────────────────────────────────────────────────────┘
 ├[1] 1010
 ├[2] 2012
 ├[3] УП по очередям
 ├[4] ДСЕ по СЗ и Извещениям
 ├[5] Проблемы и задачи УП и технологии
 ├[6] Список задач
 ├[365] Загрузка годового отчета
 ├[0] Конец
 └─[Программа №:  """


def input_mode_prompt() -> str:
    line = 'Выберите способ ввода ДСЕ: '
    pad = (61 - len(line) - 2) / 2
    return f"""
  ┌───────────────────────────────────────────────────────────┐
 ┌┤{'':<{pad}}{line}{'':<{pad}}│
 │└───────────────────────────────────────────────────────────┘
 ├[1] Одно ДСЕ (или несколько через '$')
 ├[2] Прочитать столбец из Excel файла
 ├[0] Назад
 └─[Ввод: """


# ─── Выбор пользователя ──────────────────────────────────────────────────────
def choose_program():
    """Возвращает номер программы, None для выхода или -1 при неверном вводе."""
    raw = input(main_menu_prompt()).strip()
    if raw == '0':
        return None
    program = PROGRAM_ALIASES.get(raw.lower())
    if program is None:
        input('Такой программы нет, ошибка.')
        return -1
    return program


def choose_input_mode(program: int):
    """Возвращает режим ('1'..'5'), None для возврата в меню или -1 при ошибке."""
    if program in (1010, 2012):
        raw = input(input_mode_prompt()).strip()
        if raw == '0':
            return None
        if raw not in ('1', '2'):
            return -1
        return raw
    if program in (4, 5):
        return '4'
    if program == 6:
        return '5'
    return '3'


# ─── Обработчики режимов ─────────────────────────────────────────────────────

def handle_single_dse(program: int) -> str:
    print("  [1i]┐")
    print("      ├ Пример : ЛТИЯ.716713.001$ЛТИЯ.712341.004")
    while True:
        raw = input("      ├ Одно ДСЕ (или несколько через '$'), или 0 для отмены выбора: ").strip()
        if raw == '0':
            return 'menu'
        dse_list = split_dse_input(raw)
        run_and_report(
            lambda dse_list=dse_list: MainLogic().start_generate_report_database_volna(
                dse_list=dse_list,
                user_selected_program=program,
                save_input=1,
            ),
            program,
            indent='      ',
        )


def handle_excel_column(program: int) -> str:
    while True:
        path = strip_path(input(" ┌[2i] Введите путь к файлу, или 0 для отмены выбора: "))
        if path in ('0', 'выход'):
            print(' └[0] Выход')
            time.sleep(random.randint(5, 15) / 10)
            clear_screen()
            return 'menu'

        print(f' └[2i] Открытие файла: {os.path.basename(path)}')
        view = DataAcquisition(path)

        sheets = view.get_list_excel_file()
        print(''' ┌───────────────────────────┐
 │   Выберите лист файла:    │
 └┬──────────────────────────┘''')
        for i, sheet in enumerate(sheets):
            print(f'  ├─[{i}] {sheet}')
        sheet_name = sheets[int(input('  └┬[Ввод: '))]

        headers = view.get_headers(name_list=sheet_name)
        for i, header in enumerate(headers, 1):
            print(f'   ├[{i}] {header}')
        column_index = int(input('   ├[Ввод: '))
        header_name = headers[column_index - 1]
        print(f'{header_name}: ', end='')

        data = ReaderExcelColumn(
            path_to_excel_file=path,
            name_sheet=sheet_name,
        ).get_data_column([column_index])
        dse_list = list(dict.fromkeys(data.get(header_name, [])))
        print(len(dse_list))

        run_and_report(
            lambda dse_list=dse_list: MainLogic().start_generate_report_database_volna(
                dse_list=dse_list,
                user_selected_program=program,
                save_input=1,
            ),
            program,
            indent='   ',
        )
        return 'mode'


def handle_file_program(program: int) -> str:
    while True:
        path = strip_path(input(" ┌[3i] Введите путь к файлу, или 0 для отмены выбора: "))
        if path in ('0', 'выход'):
            print(' └[0] Выход')
            time.sleep(random.randint(5, 15) / 10)
            clear_screen()
            return 'menu'

        print(f' └┬[3i] Запуск программы: [{program}]')
        if program in (3, 365):
            run_and_report(
                lambda path=path: MainLogic.start_copy_report(
                    path_to_excel_file=path,
                    user_selected_program=program,
                ),
                program,
                indent='  ',
            )


def handle_semi_automatic(program: int) -> str:
    while True:
        choice = input('''\n  ┌[ Источник ссылки:
  ├[1] Ввести другую
  ├[2] Использовать сохранённую
  ├[0] Назад
  └┬[Ввод: ''').strip()

        if '1' == choice:
            path = strip_path(input(f"   ├─[{program}i][1] Введите путь к файлу, или 0 для отмены выбора: "))
            if path in ('0', 'выход'):
                print('   └[0] Выход')
                time.sleep(random.randint(5, 15) / 10)
                clear_screen()
                return 'menu'
        elif '2' == choice:
            path = DEFAULT_REPORT_PATHS[program]
        else:
            print('   └[0] Выход')
            time.sleep(random.randint(5, 15) / 10)
            clear_screen()
            return 'menu'

        print(f'   └┬[{program}i] Запуск программы: [{program}]')
        run_and_report(
            lambda path=path: MainLogic().start_semi_automatic_update_report(
                path_to_excel_file=path,
                user_selected_program=program,
            ),
            program,
            indent='   ',
        )


def handle_task_list(program: int) -> str:
    while True:
        choice = input('''┌[ Источник ссылки:
├[1] По годовому отчёту
├[2] По списку изделий
├[0] Назад
└┬[Ввод: ''').strip()

        if choice == '0':
            time.sleep(random.randint(5, 15) / 10)
            clear_screen()
            return 'menu'

        if choice == '1':
            logger.debug('~Получение данных из таблицы годового отчета')
            from scr.database_assets.handling_database.handler_annual_plan import SQLiteDatabaseAnnualPlan
            print(' ├─ Получение данных')

            rows = SQLiteDatabaseAnnualPlan().get_all_values_by_column(column_name='DrawNoStr')
            list_dse = sorted({dse['DrawNoStr'] for dse in rows})
            logger.debug(f'~Данные получены, всего {len(list_dse)} дсе')

            logger.debug('~Начало обработки.')
            from scr.handler.llist_tasks import HandlerListTasks
            HandlerListTasks().main(list_dse=list_dse)
            logger.debug('~Обработка окончена')
            continue

        if choice == '2':

            print("  [6i]┐")
            print("      ├ Пример : ЛТИЯ.716713.001$ЛТИЯ.712341.004")

            raw = input("      ├ Одно ДСЕ (или несколько через '$'), или 0 для отмены выбора: ").strip()
            if raw == '0':
                time.sleep(random.randint(5, 15) / 10)
                clear_screen()
                return 'menu'
            dse_list = split_dse_input(raw)
            if len(dse_list) > 0:
                from scr.handler.llist_tasks import HandlerListTasks
                logger.debug('~Запуск метода обработки. \n~Передача данных в обрабоотчик списка задач')
                HandlerListTasks().main(list_dse=dse_list)
                logger.debug('~Обработка окончена. \n~Выход из обработчика')

            time.sleep(random.randint(5, 15) / 10)
            clear_screen()
            continue


MODE_HANDLERS = {
    '1': handle_single_dse,
    '2': handle_excel_column,
    '3': handle_file_program,
    '4': handle_semi_automatic,
    '5': handle_task_list,
}


def main() -> None:
    while True:
        program = choose_program()
        if program is None:
            print('Нажмите Enter для выхода.')
            break
        if program == -1:
            continue

        while True:
            mode = choose_input_mode(program)
            if mode is None:
                clear_screen()
                break
            if mode == -1:
                continue

            if MODE_HANDLERS[mode](program) == 'menu':
                break


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        encoding="utf-8"
    )

    main()
