"""JSONB and array round trips through Kingbase reflected models."""

import json

from peewee import DatabaseProxy
from peewee import Field
from peewee import Model
from peewee import TextField
from playhouse.postgres_ext import ArrayField
from playhouse.postgres_ext import BinaryJSONField
from playhouse.kingbase_reflection import KingbaseIntrospector as Introspector

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class JSONBPassField(Field):
    field_type = 'JSONB'

    def db_value(self, value):
        return json.dumps(value) if value is not None else None

    def python_value(self, value):
        return json.loads(value) if isinstance(value, str) else value


class TextArrayPassField(Field):
    field_type = 'text[]'
    passthrough = True


class AdvancedReflectionPayload(Model):
    data = JSONBPassField()
    tags = TextArrayPassField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class AdvancedReflectionTests:
    models = (AdvancedReflectionPayload,)

    def test_generated_model_reads_and_writes_jsonb_and_array(self):
        data = {'nested': {'count': 3}, 'flags': [True, False]}
        tags = ['alpha', 'beta', '中文']
        original = AdvancedReflectionPayload.create(data=data, tags=tags)

        introspector = Introspector.from_database(self.db)
        reflected = introspector.generate_models(
            table_names=[AdvancedReflectionPayload._meta.table_name])[
                AdvancedReflectionPayload._meta.table_name]
        self.assertIsInstance(reflected.data, BinaryJSONField)
        self.assertIsInstance(reflected.tags, ArrayField)
        columns = introspector.metadata.get_columns(
            AdvancedReflectionPayload._meta.table_name)
        self.assertIs(columns['tags'].extra_parameters['field_class'],
                      TextField)
        imports = introspector.get_additional_imports()
        self.assertIn('playhouse.postgres_ext', imports)
        if self.database_mode == 'mysql':
            self.assertIn('import ArrayField', imports)
            self.assertIn('import BinaryJSONField', imports)

        read = reflected.get_by_id(original.id)
        self.assertEqual(read.data, data)
        self.assertEqual(read.tags, tags)

        created = reflected.create(data={'source': 'reflected'},
                                   tags=['reflected', 'write'])
        written = AdvancedReflectionPayload.get_by_id(created.id)
        self.assertEqual(written.data, {'source': 'reflected'})
        self.assertEqual(written.tags, ['reflected', 'write'])


class TestKingbaseMySQLAdvancedReflection(AdvancedReflectionTests,
                                          SyncKingbaseTestCase):
    database_mode = 'mysql'


class TestKingbaseOracleAdvancedReflection(AdvancedReflectionTests,
                                           SyncKingbaseTestCase):
    database_mode = 'oracle'
