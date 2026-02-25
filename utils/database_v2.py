from typing import Dict, List, Callable

import numpy as np
import psycopg2.extensions
from sqlalchemy import Engine, create_engine, text, MetaData, and_, select, false, delete
from sqlalchemy.dialects.postgresql import insert

DATABASES = {
    "default": {
        "NAME": "swap_settle",
        "USER": "raulxue",
        "PASSWORD": "raulxue",
        "HOST": "10.83.20.198",
        "PORT": "5900"
    }
}
pgsql = DATABASES["default"]
DATASET_URL = {
    "PGSQL": f"postgresql://{pgsql['USER']}:{pgsql['PASSWORD']}@{pgsql['HOST']}:{pgsql['PORT']}"
}


class Database(object):

    def __init__(self, url: str, engine: Engine = None, schema=None):
        if engine:
            self.engine = engine
        else:
            self.engine = create_engine(
                url,
                pool_size=5,
                pool_pre_ping=True,
                pool_recycle=1800
            )
            print(f'Engine created: {schema}')
        self.metadata = MetaData()
        self.metadata.reflect(bind=self.engine, schema=schema)
        self.schema = schema


    def query(self, sql: str):
        """
        执行自定义sql语句
        :param sql: sql语句
        :return: 生成器
        """
        with self.engine.connect() as conn:
            result = conn.execute(text(sql), {})
            conn.commit()
            return result

    def select(self, table_name: str, **filters) -> list:
        """
        查询select("test",id=0,type=0)
        :param table_name: 表名
        :param filters: 约束, 如: col={">=":1}
        :return: 结果元组
        """
        # Get table object
        table = self.metadata.tables[f"{self.schema}.{table_name}"]

        # Build WHERE clauses
        where_clauses = []
        for column_name, value in filters.items():
            column = table.c[column_name]
            if isinstance(value, dict):
                # Handle operator-based conditions (e.g., market={'<>': 'XDCE'})
                operator, val = next(iter(value.items()))
                where_clauses.append(self._generate_clause(column, operator, val))
            else:
                # Direct equality
                where_clauses.append(column == value)

        # Build and return select query
        stmt = select(table).where(and_(*where_clauses))
        with self.engine.connect() as conn:
            result = conn.execute(stmt)
            return list(result.mappings())


    def upsert_many_pg(self, table_name: str, rows: List[Dict], key_columns: list) -> bool:
        """
        批量插入更新,不存在就插入,存在就更新
        :param table_name: 表名
        :param rows: List of dictionaries with column names and values.
        :param key_columns: 关键字,关键字相同则认为数据相同
        :return:
        """

        if not rows:
            return False
        # Deduplicate data_list by key_columns (keep last row)
        present_key_columns = [col for col in key_columns if col in rows[0]]
        if not present_key_columns:
            deduplicated_rows = rows
        else:
            unique_data = {}
            for row in rows:
                key = tuple(row[col] for col in present_key_columns)
                unique_data[key] = row
            deduplicated_rows = list(unique_data.values())

        # Reflect the table
        table = self.metadata.tables[f"{self.schema}.{table_name}"]

        # Prepare update columns (exclude conflict column)
        update_columns = {col: getattr(insert(table).excluded, col)
                          for col in deduplicated_rows[0].keys() if col not in key_columns}

        # Build UPSERT statement
        stmt = insert(table).values(deduplicated_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=key_columns,
            set_=update_columns
        )

        # Execute UPSERT
        with self.engine.connect() as conn:
            conn.execute(stmt)
            conn.commit()
        return True


    def upsert_many_flex(self, table_name: str, data: List[Dict], keys: list) -> bool:
        """
        批量插入更新,不存在就插入,存在就更新, columns created if not exist
        :param table_name: 表名
        :param data: 插入数据[{row1:v1,row2:v2...}...]
        :param keys: 关键字,关键字相同则认为数据相同
        :return:
        """
        raise NotImplementedError


    def delete(self, table_name: str, **filters) -> Callable[[], int]:
        """
        删除数据
        :param table_name: 表名
        :param filters:"字段名"=值
        :return: 删除行数
        """
        # Get table object
        table = self.metadata.tables[f"{self.schema}.{table_name}"]

        # Build WHERE clauses
        where_clauses = []
        for column_name, value in filters.items():
            column = table.c[column_name]
            if isinstance(value, dict):
                # Handle operator-based conditions (e.g., market={'<>': 'XDCE'})
                operator, val = next(iter(value.items()))
                where_clauses.append(self._generate_clause(column, operator, val))
            else:
                where_clauses.append(column == value)
        stmt = delete(table).where(and_(*where_clauses))
        with self.engine.connect() as conn:
            result = conn.execute(stmt)
            conn.commit()
            return result.rowcount


    @staticmethod
    def _generate_clause(column, op, value):
        if op in ("like",):
            return column.like(value)
        if op in ("ilike",):
            return column.ilike(value)
        if op in ("notlike",):
            return column.notlike(value)
        if op in ("notilike",):
            return column.notilike(value)
        if op in (">", "gt"):
            return column > value
        if op in ("<", "lt"):
            return column < value
        if op in (">=", "gte"):
            return column >= value
        if op in ("<=", "lte"):
            return column <= value
        if op in ("=", "==", "is"):
            return column == value
        if op in ("!=", "<>", "not"):
            return column != value
        if op in ("in",):
            return column.in_(value)
        if op in ("notin",):
            return column.notin_(value)
        if op in ("between", ".."):
            start, end = value
            return column.between(start, end)
        if op in ("startswith",):
            return column.like(value + "%")
        if op in ("endswith",):
            return column.like("%" + value)
        return false()

class SwapSettle(Database):
    instances = {}
    initiated_schema = []
    def __new__(cls, schema):
        if schema is None:
            raise ValueError("Schema cannot be None")
        if schema not in cls.instances:
            instance = super(SwapSettle, cls).__new__(cls)
            cls.instances[schema] = instance
        return cls.instances[schema]

    def __init__(self, schema):
        if schema in self.initiated_schema:
            return
        url = DATASET_URL["PGSQL"]
        psycopg2.extensions.register_adapter(np.int64, psycopg2._psycopg.AsIs)
        super().__init__(f"{url}/swap_settle", schema=schema)
        self.initiated_schema.append(schema)


class RiskMssql(Database):
    def __init__(self, charset=None, db: str = 'oversea', schema=None):
        url = 'mssql+pymssql://zqtzb_public:touzibumen@10.83.20.198:3033'

        if charset:
            super().__init__(f"{url}/{db}?charset={charset}", schema=schema)
        else:
            super().__init__(f"{url}/{db}", schema=schema)


class TestDB(Database):
    def __init__(self, schema=None):
        super().__init__("sqlite:///sqlite.db", schema=schema)


if __name__ == '__main__':
    HK_DESK_DB = SwapSettle(schema="hk_desk")

    value_date = '20250901'
    treasury_query = f"""
    select  to_date('{value_date}','yyyymmdd') as value_date,'Treasury'as account, currency, sum(side*amount) as debit 
    from hk_desk.cash_flow_v2 
    where account = 'Treasury' and value_date <= '{value_date}'
    group by currency;
    """

    #df = pd.DataFrame(HK_DESK_DB.query(treasury_query))
    #print(df)
    SETTLE_DB = SwapSettle(schema="settle")
    print(SETTLE_DB.select("security", security_id='AMD', currency_id='USD',
                                     market={"<>": "XDCE"}))