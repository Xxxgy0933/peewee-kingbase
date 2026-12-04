"""Safe, environment-configured fixtures for Kingbase synchronous tests."""

import unittest
import uuid

from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase
from playhouse.kingbase_native import KingbaseSQLServerDatabase
from tests.kingbase._common import get_database_mode
from tests.kingbase._common import kingbase_mysql_connect_kwargs
from tests.kingbase._common import kingbase_oracle_connect_kwargs
from tests.kingbase._common import kingbase_sqlserver_connect_kwargs


class SyncKingbaseTestCase(unittest.TestCase):
    """Give every test its own tables and remove only those tables."""

    database_mode = None
    models = ()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._original_schemas = {model: model._meta.schema
                                 for model in cls.models}
        if cls.database_mode == 'sqlserver':
            for model in cls.models:
                if model._meta.schema == 'public':
                    model._meta.schema = 'dbo'
        if cls.database_mode == 'mysql':
            cls.db = KingbaseMySQLDatabase(**kingbase_mysql_connect_kwargs())
        elif cls.database_mode == 'oracle':
            cls.db = KingbaseOracleDatabase(**kingbase_oracle_connect_kwargs())
        elif cls.database_mode == 'sqlserver':
            cls.db = KingbaseSQLServerDatabase(
                **kingbase_sqlserver_connect_kwargs())
        else:
            raise ValueError('database_mode must be mysql, oracle or sqlserver')

        try:
            cls.db.connect()
            actual_mode = get_database_mode(cls.db)
            if actual_mode != cls.database_mode:
                raise RuntimeError(
                    'Expected Kingbase database_mode=%s, got %s' %
                    (cls.database_mode, actual_mode))
            cls.db.bind(cls.models)
        except BaseException:
            if not cls.db.is_closed():
                cls.db.close()
            for model, schema in cls._original_schemas.items():
                model._meta.schema = schema
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if not cls.db.is_closed():
                cls.db.close()
        finally:
            for model, schema in cls._original_schemas.items():
                model._meta.schema = schema
            super().tearDownClass()

    def setUp(self):
        super().setUp()
        suffix = uuid.uuid4().hex[:16]
        original_names = {model: model._meta.table_name for model in self.models}
        for model in self.models:
            model._meta.set_table_name('kb_%s_%s' %
                                       (model.__name__.lower()[:20], suffix))

        try:
            # safe=True alone is not isolation: an existing table would later
            # be dropped by tearDown. Fail before registering the cleanup.
            if any(model.table_exists() for model in self.models):
                raise RuntimeError('Generated test table name already exists')
        except BaseException:
            for model, name in original_names.items():
                model._meta.set_table_name(name)
            raise

        self.addCleanup(self._cleanup_tables, original_names)
        self.db.create_tables(self.models, safe=False)

    def _cleanup_tables(self, original_names):
        try:
            self.db.drop_tables(self.models, safe=True)
        finally:
            for model, name in original_names.items():
                model._meta.set_table_name(name)
