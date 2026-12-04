"""Kingbase Oracle mode synchronous DDL and RETURNING smoke test."""

import uuid

from peewee import CharField, DatabaseProxy, IntegerField, Model

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class OracleDialectUser(Model):
    name = CharField(max_length=64)
    age = IntegerField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class TestKingbaseOracleDialect(SyncKingbaseTestCase):
    database_mode = 'oracle'
    models = (OracleDialectUser,)

    def test_insert_sql_and_returning(self):
        sql, params = OracleDialectUser.insert(name='Alice', age=30).sql()
        self.assertIn('INSERT', sql.upper())
        self.assertEqual(params, ['Alice', 30])

        row = OracleDialectUser.create(name='Alice', age=30)
        self.assertIsNotNone(row.id)
        self.assertEqual(OracleDialectUser.get_by_id(row.id).name, 'Alice')
        self.assertEqual(self.db.execute_sql('SELECT 1 FROM DUAL').fetchone(),
                         (1,))

    def test_mixed_case_metadata(self):
        suffix = uuid.uuid4().hex[:10]
        generated_table_name = 'KbMiXeD' + suffix
        view_name = 'KbViEw' + suffix

        class MixedCaseModel(Model):
            Id = IntegerField(primary_key=True)

            class Meta:
                database = self.db
                schema = 'public'
                table_name = generated_table_name

        self.assertFalse(self.db.table_exists(MixedCaseModel))
        self.db.create_tables([MixedCaseModel], safe=False)
        self.addCleanup(self.db.drop_tables, [MixedCaseModel], safe=True)

        self.assertTrue(self.db.table_exists(MixedCaseModel))
        self.assertIn(generated_table_name, self.db.get_tables())
        self.assertEqual(self.db.get_primary_keys(generated_table_name), ['Id'])
        self.assertEqual(
            [(column.name, column.primary_key)
             for column in self.db.get_columns(generated_table_name)],
            [('Id', True)])

        self.db.execute_sql('CREATE VIEW "%s" AS SELECT "Id" FROM "%s"' %
                            (view_name, generated_table_name))
        self.addCleanup(self.db.execute_sql, 'DROP VIEW "%s"' % view_name)
        self.assertIn(view_name, [view.name for view in self.db.get_views()])
