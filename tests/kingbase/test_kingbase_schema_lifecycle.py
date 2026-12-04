"""Existing-schema reflection and migration scenarios for both modes."""

import os
import subprocess
import sys
import uuid

from peewee import CharField
from peewee import Check
from peewee import CompositeKey
from peewee import DatabaseError
from peewee import DatabaseProxy
from peewee import ForeignKeyField
from peewee import Model
from peewee import TextField
from playhouse.kingbase_dataset import KingbaseDataSet
from playhouse.kingbase_pwiz import render_models
from playhouse.kingbase_reflection import KingbaseIntrospector
from playhouse.migrate import migrate
from playhouse.migrate import SchemaMigrator

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class LifecycleParent(Model):
    code = CharField(unique=True)

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class LifecycleChild(Model):
    parent = ForeignKeyField(LifecycleParent, backref='children')
    label = TextField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class LifecycleItem(Model):
    value = CharField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class SchemaLifecycleTests:
    models = (LifecycleParent, LifecycleChild, LifecycleItem)

    def _identifier_sql(self, sql):
        # These hand-written catalog fixtures use quoted identifiers in
        # both modes; MySQL mode with STRICT_ALL_TABLES uses backticks.
        return sql.replace('"', '`') if self.database_mode == 'mysql' else sql

    def test_reflect_related_existing_tables(self):
        parent = LifecycleParent.create(code='P1')
        LifecycleChild.create(parent=parent, label='existing child')
        table = LifecycleChild._meta.table_name
        parent_table = LifecycleParent._meta.table_name
        reflected = KingbaseIntrospector.from_database(self.db).generate_models(
            table_names=[table])
        self.assertIn(parent_table, reflected)
        self.assertIn(table, reflected)
        self.assertIsInstance(reflected[table].parent, ForeignKeyField)
        child = reflected[table].get()
        self.assertEqual(child.parent.code, 'P1')
        self.assertEqual(child.label, 'existing child')

    def test_reflect_mixed_case_table_and_view(self):
        suffix = uuid.uuid4().hex[:12]
        table = 'KbMixed' + suffix
        view = 'KbView' + suffix
        self.db.execute_sql(self._identifier_sql(
            'CREATE TABLE "%s" ("Id" INTEGER PRIMARY KEY, '
            '"DisplayName" TEXT)' % table))
        self.addCleanup(self.db.execute_sql,
                        self._identifier_sql('DROP TABLE IF EXISTS "%s"' % table))
        self.db.execute_sql(self._identifier_sql(
            'INSERT INTO "%s" ("Id", "DisplayName") '
            "VALUES (1, 'mixed')" % table))
        self.db.execute_sql(self._identifier_sql(
            'CREATE VIEW "%s" AS SELECT "Id", "DisplayName" '
            'FROM "%s"' % (view, table)))
        self.addCleanup(self.db.execute_sql,
                        self._identifier_sql('DROP VIEW IF EXISTS "%s"' % view))
        reflected = KingbaseIntrospector.from_database(self.db).generate_models(
            table_names=[table, view], include_views=True)
        self.assertIn(table, reflected)
        self.assertIn(view, reflected)
        self.assertEqual(reflected[table].select().count(), 1)
        self.assertEqual(reflected[view].select().count(), 1)

    def test_reflect_nondefault_schema_and_composite_key(self):
        suffix = uuid.uuid4().hex[:12]
        schema = 'kb_ns_' + suffix
        table = 'kb_pair_' + suffix
        self.db.execute_sql(self._identifier_sql('CREATE SCHEMA "%s"' % schema))
        self.addCleanup(self.db.execute_sql,
                        self._identifier_sql('DROP SCHEMA IF EXISTS "%s" CASCADE' % schema))
        self.db.execute_sql(self._identifier_sql(
            'CREATE TABLE "%s"."%s" ('
            '"key_a" INTEGER NOT NULL, "key_b" INTEGER NOT NULL, '
            '"label" TEXT, PRIMARY KEY ("key_a", "key_b"), '
            'UNIQUE ("label", "key_a"))' % (schema, table)))
        self.db.execute_sql(self._identifier_sql(
            'INSERT INTO "%s"."%s" ("key_a", "key_b", "label") '
            "VALUES (1, 2, 'pair')" % (schema, table)))
        model = KingbaseIntrospector.from_database(
            self.db, schema=schema).generate_models(table_names=[table])[table]
        self.assertIsInstance(model._meta.primary_key, CompositeKey)
        self.assertEqual(set(model._meta.primary_key.field_names),
                         {'key_a', 'key_b'})
        self.assertEqual(model.get(model.key_a == 1).label, 'pair')
        self.assertTrue(model._meta.indexes)

    def test_model_generator_uses_environment_without_embedding_secret(self):
        table = LifecycleItem._meta.table_name
        LifecycleItem.create(value='generated')
        source = render_models(self.db, tables=[table])
        self.assertNotIn(os.environ['KINGBASE_PASSWORD'], source)
        self.assertIn("os.environ['KINGBASE_PASSWORD']", source)
        namespace = {}
        exec(compile(source, '<kingbase-generated-models>', 'exec'),
             namespace)
        generated = [value for value in namespace.values()
                     if isinstance(value, type) and
                     issubclass(value, Model) and value is not Model and
                     value._meta.table_name == table]
        self.assertEqual(len(generated), 1)
        self.assertEqual(generated[0].get().value, 'generated')

    def test_model_generator_command_line_entry(self):
        table = LifecycleItem._meta.table_name
        result = subprocess.run(
            [sys.executable, '-m', 'playhouse.kingbase_pwiz',
             '--mode', self.database_mode, '--database', self.db.database,
             '--tables', table, '--uuid-column', table + '.value'],
            capture_output=True, text=True, check=True)
        self.assertIn('class ', result.stdout)
        self.assertIn(table, result.stdout)
        self.assertIn('value = UUIDField(', result.stdout)
        self.assertNotIn(os.environ['KINGBASE_PASSWORD'], result.stdout)
        compile(result.stdout, '<kingbase-pwiz-cli>', 'exec')

    def test_dataset_reflection_and_column_migration(self):
        table = LifecycleItem._meta.table_name
        dataset = KingbaseDataSet(self.db)
        self.assertIn(table, dataset.tables)
        dataset[table].insert(value='dataset', newly_added='mapped')
        row = dataset[table].find_one(value='dataset')
        self.assertEqual(row['newly_added'], 'mapped')
        self.assertIn('newly_added',
                      {column.name for column in self.db.get_columns(table)})

    def test_migrate_existing_rows_through_multiple_operations(self):
        table = LifecycleItem._meta.table_name
        original = LifecycleItem.create(value='before')
        migrator = SchemaMigrator.from_database(self.db)
        migrate(
            migrator.add_column(table, 'note', CharField(default='ready')),
            migrator.rename_column(table, 'note', 'renamed_note'))
        row = self.db.execute_sql(self._identifier_sql(
            'SELECT "value", "renamed_note" FROM "%s" WHERE "id" = %%s'
            % table), (original.id,)).fetchone()
        self.assertEqual(row, ('before', 'ready'))
        self.assertIn('renamed_note',
                      {column.name for column in self.db.get_columns(table)})

        renamed_table = table + '_renamed'
        migrate(migrator.rename_table(table, renamed_table))
        self.addCleanup(self._restore_table_name, renamed_table, table)
        self.assertEqual(
            self.db.execute_sql(self._identifier_sql(
                'SELECT COUNT(*) FROM "%s"' % renamed_table))
            .fetchone()[0], 1)

    def _restore_table_name(self, current, original):
        if current in self.db.get_tables():
            migrate(SchemaMigrator.from_database(self.db).rename_table(
                current, original))

    def test_failed_migration_transaction_and_partial_state(self):
        table = LifecycleItem._meta.table_name
        LifecycleItem.create(value='kept')
        migrator = SchemaMigrator.from_database(self.db)
        with self.assertRaises(DatabaseError):
            with self.db.atomic():
                migrate(
                    migrator.add_column(table, 'rolled_back',
                                        CharField(null=True)),
                    migrator.add_constraint(
                        table, 'kb_bad_check', Check('no_such_column > 0')))
        columns = {column.name for column in self.db.get_columns(table)}
        self.assertNotIn('rolled_back', columns)
        self.assertEqual(LifecycleItem.select().count(), 1)

        # Peewee's migrate() does not start a transaction. In autocommit mode
        # the first successful DDL operation remains after the second fails.
        with self.assertRaises(DatabaseError):
            migrate(
                migrator.add_column(table, 'kept_partial',
                                    CharField(null=True)),
                migrator.add_constraint(
                    table, 'kb_bad_check', Check('no_such_column > 0')))
        columns = {column.name for column in self.db.get_columns(table)}
        self.assertIn('kept_partial', columns)
        self.assertEqual(LifecycleItem.select().count(), 1)


class TestKingbaseMySQLSchemaLifecycle(SchemaLifecycleTests,
                                       SyncKingbaseTestCase):
    database_mode = 'mysql'


class TestKingbaseOracleSchemaLifecycle(SchemaLifecycleTests,
                                        SyncKingbaseTestCase):
    database_mode = 'oracle'


class TestKingbaseSQLServerSchemaLifecycle(SchemaLifecycleTests,
                                            SyncKingbaseTestCase):
    database_mode = 'sqlserver'
