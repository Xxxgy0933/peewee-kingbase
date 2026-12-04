"""Kingbase MySQL mode reflection of driver-sensitive field types."""

import datetime

from peewee import DatabaseProxy
from peewee import DateTimeField
from peewee import Model
from playhouse.mysql_ext import JSONField
from playhouse.kingbase_reflection import KingbaseIntrospector as Introspector

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class ReflectionPayload(Model):
    payload = JSONField()
    created_at = DateTimeField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class TestKingbaseMySQLReflection(SyncKingbaseTestCase):
    database_mode = 'mysql'
    models = (ReflectionPayload,)

    def test_generated_model_reads_json_and_datetime(self):
        payload = {'nested': [1, True], 'label': '金仓'}
        created_at = datetime.datetime(2026, 10, 2, 11, 30)
        row = ReflectionPayload.create(payload=payload, created_at=created_at)

        introspector = Introspector.from_database(self.db)
        generated = introspector.generate_models(
            table_names=[ReflectionPayload._meta.table_name])
        reflected = generated[ReflectionPayload._meta.table_name]
        self.assertIsInstance(reflected.payload, JSONField)
        self.assertIsInstance(reflected.created_at, DateTimeField)
        result = reflected.get_by_id(row.id)
        self.assertEqual(result.payload, payload)
        self.assertEqual(result.created_at, created_at)
        self.assertIn('from playhouse.mysql_ext import JSONField',
                      introspector.get_additional_imports())
