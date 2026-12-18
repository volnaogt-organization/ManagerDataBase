import os
import urllib
import pyodbc
import pandas as pd

from datetime import datetime
from sqlalchemy import create_engine

from scr.database_assets.handling_database.handler_report_2012 import SQLiteDatabaseReport2012


class Header2012:
    def __init__(self):
        self.database_reort2012 = SQLiteDatabaseReport2012()

        self.server = 'DC-HV-SQLVOLNA'
        self.report_2012 = 'SAP_RT'
        self.name_script = 'cprt_HPY_ProgramsMod2'

        self.bool_search_results = 1
        self.row_index_list_dse = ''
        self.list_data_from_database = []

    def script_invocation(self, name_dse):
        available_drivers = [d for d in pyodbc.drivers() if 'SQL Server' in d]

        if not available_drivers:
            raise RuntimeError(
                "В системе не найдено ни одного ODBC драйвера для SQL Server! Установите Microsoft ODBC Driver.")

        chosen_driver = available_drivers[0]

        conn_str = f'DRIVER={{{chosen_driver}}};SERVER={self.server};DATABASE={self.report_2012};Trusted_Connection=yes;'
        # 1. Экранируем строку подключения для SQLAlchemy
        params = urllib.parse.quote_plus(conn_str)
        # 2. Создаем движок (engine), который требует pandas
        engine = create_engine(f"mssql+pyodbc:///?odbc_connect={params}")
        sql_query = f"EXEC {self.name_script} 1, '{name_dse}'"

        try:
            df = pd.read_sql(sql_query, engine)

            data_list = df.to_dict(orient="records")
            print(
                f"      ├─ [{name_dse}] [{self.row_index_list_dse}]: получено строк: {len(data_list)}"
            )

            if len(data_list) == 0:
                data_list.append({
                    'Matnr': None
                    , 'DrawNoStr': None
                    , 'ShortName': None
                    , 'FinishedGoodsName': None
                    , 'SumAmount': None
                })
                self.bool_search_results = 0
        except Exception as e:
            print(f"Ошибка при выполнении: {e}")
            return

        self.list_data_from_database = data_list.copy()

    def save_report_in_database(self, name_dse: str = None):
        if name_dse is None:
            return {}

        date = datetime.now().strftime("%d.%m.%Y")

        self.database_reort2012.delete_by_name_import(name_dse)

        data_save = {}
        for row_data in self.list_data_from_database:
            in_out_pt = f"{name_dse}/{row_data.get('DrawNoStr', '')}/{row_data.get('ProductProg', '')}"

            self.database_reort2012.set_program_db(
                NameImport=name_dse,
                DateStart=date,
                InOutPt=in_out_pt,
                SearchResults=self.bool_search_results,
                **row_data
            )
            try:
                list_product_prog = str(row_data.get('ProductProg','')).split(';')
            except:
                list_product_prog = [None,None]
            if 0<len(list_product_prog)<2:
                list_product_prog = [list_product_prog[0], list_product_prog[0]]


            try:
                data_save[len(data_save)] = {
                    'PDrawNoStr': row_data.get('PDrawNoStr','')
                    , 'SearchResults': self.bool_search_results
                    ,'TeamNo':row_data.get('TeamNo','')
                    ,'DrawNoStr':row_data.get('DrawNoStr','')
                    ,'ShortName':row_data.get('ShortName','')
                    ,'ProductProg: name':list_product_prog[0]
                    ,'ProductProg: date last mod':list_product_prog[1]
                }
            except Exception as error_save:
                raise error_save
                # print('assets_2012:',error_save)

        return self.list_data_from_database

    def main(self, name_dse,row_index_list_dse=''):
        self.row_index_list_dse = row_index_list_dse
        self.bool_search_results = 1
        self.script_invocation(name_dse=name_dse)
        return self.save_report_in_database(name_dse=name_dse)


if __name__ == "__main__":
    app = Header2012()
    app.main('ПБИН.714300.035')
