"""Kingbase Oracle mode synchronous connection and CRUD smoke tests."""

from peewee import CharField, DatabaseProxy, IntegerField, Model

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class SmokeModel(Model):
    name = CharField(max_length=64)
    age = IntegerField(default=0)

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class TestOracleSmoke(SyncKingbaseTestCase):
    database_mode = 'oracle'
    models = (SmokeModel,)

    def test_dual_probe(self):
        cursor = self.db.execute_sql('SELECT 1 FROM DUAL')
        self.assertEqual(cursor.fetchone(), (1,))

    def test_minimal_crud(self):
        row = SmokeModel.create(name='oracle-smoke', age=1)
        self.assertIsNotNone(row.id)

        fetched = SmokeModel.get_by_id(row.id)
        self.assertEqual(fetched.name, 'oracle-smoke')
        self.assertEqual(fetched.age, 1)
