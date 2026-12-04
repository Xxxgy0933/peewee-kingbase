"""Kingbase array metadata and explicit UUID reflection in both modes."""

import uuid

from peewee import BooleanField
from peewee import CharField
from peewee import DatabaseProxy
from peewee import Field
from peewee import IntegerField
from peewee import Model
from peewee import TextField
from peewee import UUIDField
from playhouse.postgres_ext import ArrayField
from playhouse.kingbase_reflection import KingbaseIntrospector as Introspector
from playhouse.kingbase_reflection import generate_models

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class IntegerArrayField(Field):
    field_type = 'integer[]'
    passthrough = True


class BooleanArrayField(Field):
    field_type = 'boolean[]'
    passthrough = True


class TextMatrixField(Field):
    field_type = 'text[][]'
    passthrough = True


class ReflectionArrayPayload(Model):
    uid = UUIDField()
    numbers = IntegerArrayField()
    flags = BooleanArrayField()
    matrix = TextMatrixField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class ExtendedReflectionTests:
    models = (ReflectionArrayPayload,)

    def test_array_types_dimensions_and_uuid_override_round_trip(self):
        table = ReflectionArrayPayload._meta.table_name
        identifier = uuid.uuid4()
        original = ReflectionArrayPayload.create(
            uid=identifier,
            numbers=[1, -2, 3],
            flags=[True, False, True],
            matrix=[['alpha', 'beta'], ['中文', 'delta']])

        default = Introspector.from_database(self.db)
        default_model = default.generate_models(table_names=[table])[table]
        if self.database_mode == 'mysql':
            self.assertIsInstance(default_model.uid, CharField)

        introspector = Introspector.from_database(
            self.db, field_overrides={(table, 'uid'): UUIDField})
        reflected = introspector.generate_models(table_names=[table])[table]
        self.assertIsInstance(reflected.uid, UUIDField)
        for name, field_class, dimensions in (
                ('numbers', IntegerField, 1),
                ('flags', BooleanField, 1),
                ('matrix', TextField, 2)):
            field = getattr(reflected, name)
            self.assertIsInstance(field, ArrayField)
            self.assertEqual(field.dimensions, dimensions,
                             (name, introspector.metadata.get_columns(table)[name]
                              .extra_parameters))
            column = introspector.metadata.get_columns(table)[name]
            self.assertIs(column.extra_parameters['field_class'], field_class)
            self.assertEqual(column.extra_parameters['dimensions'], dimensions)

        read = reflected.get_by_id(original.id)
        self.assertEqual(read.uid, identifier)
        self.assertEqual(read.numbers, [1, -2, 3])
        self.assertEqual(read.flags, [True, False, True])
        self.assertEqual(read.matrix, [['alpha', 'beta'], ['中文', 'delta']])

        next_uid = uuid.uuid4()
        created = reflected.create(
            uid=next_uid,
            numbers=[5, 8],
            flags=[False, True],
            matrix=[['one', 'two']])
        written = ReflectionArrayPayload.get_by_id(created.id)
        self.assertEqual(written.uid, next_uid)
        self.assertEqual(written.numbers, [5, 8])
        self.assertEqual(written.flags, [False, True])
        self.assertEqual(written.matrix, [['one', 'two']])

        helper_model = generate_models(
            self.db, table_names=[table],
            field_overrides={(table, 'uid'): UUIDField})[table]
        self.assertIsInstance(helper_model.uid, UUIDField)

        with self.assertRaisesRegex(ValueError, 'Unknown reflected column'):
            Introspector.from_database(
                self.db, field_overrides={(table, 'uid_typo'): UUIDField}
            ).generate_models(table_names=[table])
        with self.assertRaisesRegex(ValueError, 'Unknown reflected table'):
            Introspector.from_database(
                self.db, field_overrides={('missing_table', 'uid'): UUIDField}
            ).generate_models()


class TestKingbaseMySQLExtendedReflection(
        ExtendedReflectionTests, SyncKingbaseTestCase):
    database_mode = 'mysql'


class TestKingbaseOracleExtendedReflection(
        ExtendedReflectionTests, SyncKingbaseTestCase):
    database_mode = 'oracle'
