import unittest

from playhouse.kingbase_async import AsyncKingbaseMySQLDatabase
from playhouse.kingbase_async import AsyncKingbaseOracleDatabase
from playhouse.kingbase_async import AsyncKingbaseSQLServerDatabase
from tests.kingbase._common import kingbase_mysql_connect_kwargs
from tests.kingbase._common import kingbase_oracle_connect_kwargs
from tests.kingbase._common import kingbase_sqlserver_connect_kwargs


class AsyncKingbaseTestCase(unittest.IsolatedAsyncioTestCase):
    """Kingbase 异步测试基类。

    用法：
        class MyTest(AsyncKingbaseTestCase):
            database_mode = 'mysql'      # 'mysql' | 'oracle'
            models = [MyModel]
    """

    database_mode = None
    models = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        choices = {
            'mysql': (AsyncKingbaseMySQLDatabase,
                      kingbase_mysql_connect_kwargs),
            'oracle': (AsyncKingbaseOracleDatabase,
                       kingbase_oracle_connect_kwargs),
            'sqlserver': (AsyncKingbaseSQLServerDatabase,
                          kingbase_sqlserver_connect_kwargs),
        }
        db_cls, parameters = choices[cls.database_mode]
        kwargs = parameters()
        cls.db = db_cls(**kwargs)

    async def asyncSetUp(self):
        self._created_models = []
        if self.models:
            await self.db.acreate_tables(self.models, safe=True)
            self._created_models = list(self.models)

    async def asyncTearDown(self):
        if self._created_models:
            try:
                await self.db.adrop_tables(self._created_models, safe=True)
            except Exception:
                pass
        await self.db.aclose_pool()
