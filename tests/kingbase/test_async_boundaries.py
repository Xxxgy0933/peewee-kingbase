"""Kingbase SQL and transaction boundaries that do not require a server."""

import asyncio
import unittest
from unittest.mock import AsyncMock

from peewee import CharField, CompositeKey, Model
from playhouse.kingbase_async import AsyncKingbaseMySQLDatabase
from playhouse.kingbase_async import AsyncKingbaseOracleDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase


oracle_db = KingbaseOracleDatabase('compile_only')


class MultiUniqueRow(Model):
    code = CharField(unique=True)
    email = CharField(unique=True)

    class Meta:
        database = oracle_db


class DefaultRow(Model):
    code = CharField(unique=True)
    payload = CharField(default='generated')

    class Meta:
        database = oracle_db


class CompositeUniqueRow(Model):
    tenant = CharField()
    code = CharField()
    payload = CharField()

    class Meta:
        database = oracle_db
        indexes = ((('tenant', 'code'), True),)


class CompositePrimaryRow(Model):
    tenant = CharField()
    code = CharField()
    payload = CharField()

    class Meta:
        database = oracle_db
        primary_key = CompositeKey('tenant', 'code')


class AddedUniqueIndexRow(Model):
    code = CharField(column_name='external_code')

    class Meta:
        database = oracle_db


AddedUniqueIndexRow.add_index(AddedUniqueIndexRow.code, unique=True)


class PartialUniqueRow(Model):
    code = CharField()

    class Meta:
        database = oracle_db


PartialUniqueRow.add_index(
    PartialUniqueRow.index(PartialUniqueRow.code, unique=True)
    .where(PartialUniqueRow.code != 'excluded'))


class TestOracleMergeTarget(unittest.TestCase):
    def test_multiple_inferable_unique_keys_are_rejected(self):
        query = MultiUniqueRow.replace(code='code-1', email='a@example.test')
        with self.assertRaisesRegex(ValueError, 'multiple inferable conflict targets'):
            query.sql()

    def test_explicit_target_selects_only_that_key(self):
        query = (MultiUniqueRow
                 .insert(code='code-1', email='a@example.test')
                 .on_conflict('REPLACE', conflict_target=[MultiUniqueRow.code]))
        sql, params = query.sql()
        self.assertIn('ON (t."code" = src."code")', sql)
        self.assertEqual(params, ['code-1', 'a@example.test'])

    def test_sparse_replace_only_uses_supplied_columns(self):
        sql, params = MultiUniqueRow.replace(code='code-1').sql()
        self.assertIn('ON (t."code" = src."code")', sql)
        self.assertNotIn('"email"', sql)
        self.assertEqual(params, ['code-1'])

    def test_explicit_target_must_be_in_source(self):
        query = (MultiUniqueRow
                 .insert(code='code-1')
                 .on_conflict('REPLACE', conflict_target=[MultiUniqueRow.email]))
        with self.assertRaisesRegex(ValueError, 'must be present'):
            query.sql()

    def test_explicit_target_must_be_declared_unique(self):
        query = (DefaultRow
                 .insert(code='code-1', payload='value')
                 .on_conflict('REPLACE', conflict_target=[DefaultRow.payload]))
        with self.assertRaisesRegex(ValueError, 'model-declared primary key or'):
            query.sql()

    def test_duplicate_explicit_target_is_rejected(self):
        query = (DefaultRow
                 .insert(code='code-1', payload='value')
                 .on_conflict('REPLACE', conflict_target=[
                     DefaultRow.code, DefaultRow.code]))
        with self.assertRaisesRegex(ValueError, 'model-declared primary key or'):
            query.sql()

    def test_explicit_target_must_belong_to_target_model(self):
        query = (DefaultRow
                 .insert(code='code-1', payload='value')
                 .on_conflict('REPLACE', conflict_target=[MultiUniqueRow.code]))
        with self.assertRaisesRegex(ValueError, 'fields of the target model'):
            query.sql()

    def test_explicit_composite_unique_target_requires_full_key(self):
        query = (CompositeUniqueRow
                 .insert(tenant='a', code='c', payload='value')
                 .on_conflict('REPLACE', conflict_target=[
                     CompositeUniqueRow.code, CompositeUniqueRow.tenant]))
        sql, params = query.sql()
        self.assertIn('t."code" = src."code" AND '
                      't."tenant" = src."tenant"', sql)
        self.assertEqual(params, ['a', 'c', 'value'])

        inferred_sql, inferred_params = CompositeUniqueRow.replace(
            tenant='a', code='c', payload='value').sql()
        self.assertIn('t."tenant" = src."tenant" AND '
                      't."code" = src."code"', inferred_sql)
        self.assertEqual(inferred_params, params)

        partial = (CompositeUniqueRow
                   .insert(tenant='a', code='c', payload='value')
                   .on_conflict('REPLACE', conflict_target=[
                       CompositeUniqueRow.code]))
        with self.assertRaisesRegex(ValueError, 'model-declared primary key or'):
            partial.sql()

    def test_explicit_composite_primary_key_is_allowed(self):
        query = (CompositePrimaryRow
                 .insert(tenant='a', code='c', payload='value')
                 .on_conflict('REPLACE', conflict_target=[
                     CompositePrimaryRow.tenant, CompositePrimaryRow.code]))
        sql, params = query.sql()
        self.assertIn('t."tenant" = src."tenant" AND '
                      't."code" = src."code"', sql)
        self.assertEqual(params, ['a', 'c', 'value'])

    def test_added_unique_index_and_field_name_are_allowed(self):
        query = (AddedUniqueIndexRow
                 .insert(code='c')
                 .on_conflict('REPLACE', conflict_target=['code']))
        sql, params = query.sql()
        self.assertIn('ON (t."external_code" = src."external_code")', sql)
        self.assertEqual(params, ['c'])

    def test_partial_unique_index_is_not_a_full_conflict_target(self):
        query = (PartialUniqueRow
                 .insert(code='c')
                 .on_conflict('REPLACE', conflict_target=[PartialUniqueRow.code]))
        with self.assertRaisesRegex(ValueError, 'model-declared primary key or'):
            query.sql()

    def test_model_default_is_included_without_extra_conflict_target(self):
        sql, params = DefaultRow.replace(code='code-1').sql()
        self.assertIn('ON (t."code" = src."code")', sql)
        self.assertIn('"payload"', sql)
        self.assertEqual(params, ['code-1', 'generated'])


class TestPlaceholderTranslation(unittest.TestCase):
    def test_literals_identifiers_and_comments_are_untouched(self):
        sql = ("SELECT '%s', \"column%s\", `alias%s`, %s -- %s\n"
               "/* outer %s /* inner %s */ end */ WHERE value = %s")
        expected = ("SELECT '%s', \"column%s\", `alias%s`, $1 -- %s\n"
                    "/* outer %s /* inner %s */ end */ WHERE value = $2")
        self.assertEqual(
            AsyncKingbaseMySQLDatabase._translate_placeholders(sql, ['x', 'y']),
            expected)

    def test_dollar_oracle_and_escaped_literals_are_untouched(self):
        sql = ("SELECT $$%s$$, $tag$%s$tag$, q'[%s]', E'it\\'s %s', "
               "'it''s %s', %%s, %s")
        expected = sql[:-2] + '$1'
        self.assertEqual(
            AsyncKingbaseOracleDatabase._translate_placeholders(sql, ['value']),
            expected)

    def test_native_numbered_parameters_and_json_operator_remain_valid(self):
        sql = "SELECT data #>> '{path}', $1, '%s'"
        self.assertEqual(
            AsyncKingbaseMySQLDatabase._translate_placeholders(sql, ['x']), sql)

    def test_mysql_hash_comment_adjacent_to_code_is_not_bound(self):
        sql = 'SELECT 1#comment %s\n, %s AS bound'
        self.assertEqual(
            AsyncKingbaseMySQLDatabase._translate_placeholders(sql, ['x']),
            'SELECT 1#comment %s\n, $1 AS bound')
        self.assertEqual(
            AsyncKingbaseMySQLDatabase._translate_placeholders('SELECT 1#%s', []),
            'SELECT 1#%s')
        with self.assertRaisesRegex(ValueError, 'count does not match'):
            AsyncKingbaseMySQLDatabase._translate_placeholders(
                'SELECT 1#%s', ['x'])

    def test_hash_operators_and_oracle_mode_are_not_mysql_comments(self):
        for operator in ('#>', '#>>', '#-'):
            sql = 'SELECT data %s %s' % (operator, '%s')
            self.assertEqual(
                AsyncKingbaseMySQLDatabase._translate_placeholders(sql, ['x']),
                'SELECT data %s $1' % operator)
        self.assertEqual(
            AsyncKingbaseOracleDatabase._translate_placeholders(
                'SELECT 1#%s', ['x']), 'SELECT 1#$1')

    def test_binding_mismatch_and_unclosed_literal_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'count does not match'):
            AsyncKingbaseMySQLDatabase._translate_placeholders(
                'SELECT %s, %s', ['only-one'])
        with self.assertRaisesRegex(ValueError, 'count does not match'):
            AsyncKingbaseMySQLDatabase._translate_placeholders(
                "SELECT '%s'", ['not-bound'])
        with self.assertRaisesRegex(ValueError, 'Unterminated'):
            AsyncKingbaseMySQLDatabase._translate_placeholders(
                "SELECT 'unclosed %s", [])
        with self.assertRaisesRegex(ValueError, 'Mixed SQL placeholder styles'):
            AsyncKingbaseMySQLDatabase._translate_placeholders(
                'SELECT $1, %s', ['value'])

    def test_backslash_escaped_mysql_literal_is_not_rewritten(self):
        sql = "SELECT 'it\\'s %s' AS literal, %s AS bound"
        self.assertEqual(
            AsyncKingbaseMySQLDatabase._translate_placeholders(sql, ['x']),
            "SELECT 'it\\'s %s' AS literal, $1 AS bound")


class FakeTransaction:
    def __init__(self, connection):
        self.connection = connection

    async def start(self):
        self.connection.events.append('start')

    async def commit(self):
        self.connection.events.append('commit')

    async def rollback(self):
        self.connection.events.append('rollback')

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            await self.rollback()
        else:
            await self.commit()


class FakeConnection:
    def __init__(self):
        self.events = []
        self.statements = []

    def transaction(self):
        return FakeTransaction(self)

    async def execute(self, sql, *params):
        self.statements.append((sql, params))
        return 'SELECT 1'


class FakePool:
    def __init__(self, connection):
        self.connection = connection
        self.acquired = 0
        self.released = 0

    async def acquire(self, timeout=None):
        self.acquired += 1
        return self.connection

    async def release(self, connection):
        assert connection is self.connection
        self.released += 1


class TestAsyncConnectionOwnership(unittest.IsolatedAsyncioTestCase):
    async def test_two_database_objects_keep_separate_transaction_connections(self):
        mysql = AsyncKingbaseMySQLDatabase('mysql_test')
        oracle = AsyncKingbaseOracleDatabase('oracle_test')
        mysql_conn, oracle_conn = FakeConnection(), FakeConnection()
        mysql_pool, oracle_pool = FakePool(mysql_conn), FakePool(oracle_conn)
        mysql.acreate_pool = AsyncMock(return_value=mysql_pool)
        oracle.acreate_pool = AsyncMock(return_value=oracle_pool)

        async with mysql.atransaction():
            self.assertEqual(await mysql._conn(), (mysql_conn, False))
            self.assertEqual(await oracle._conn(), (oracle_conn, True))
            async with oracle.atransaction():
                self.assertEqual(await oracle._conn(), (oracle_conn, False))
                self.assertEqual(await mysql._conn(), (mysql_conn, False))
                self.assertEqual(
                    await asyncio.create_task(mysql._conn()),
                    (mysql_conn, False))

        self.assertEqual(mysql_conn.events, ['start', 'commit'])
        self.assertEqual(oracle_conn.events, ['start', 'commit'])
        self.assertEqual(mysql_pool.released, 1)
        self.assertEqual(oracle_pool.released, 1)
        self.assertEqual(await mysql._conn(), (mysql_conn, True))

    async def test_execute_converts_only_bound_placeholder(self):
        db = AsyncKingbaseMySQLDatabase('mysql_test')
        connection = FakeConnection()
        pool = FakePool(connection)
        db.acreate_pool = AsyncMock(return_value=pool)

        await db.aexecute("SELECT '%s' AS literal, %s AS bound", ['value'])
        self.assertEqual(connection.statements,
                         [("SELECT '%s' AS literal, $1 AS bound", ('value',))])
        self.assertEqual(pool.released, 1)


if __name__ == '__main__':
    unittest.main()
