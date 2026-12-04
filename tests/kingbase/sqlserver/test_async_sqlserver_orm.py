"""Async Peewee smoke tests against an isolated V9R4C19 database."""

import asyncio
import unittest
import uuid

import peewee
from peewee import CharField, Field, Model, UUIDField
from tests.kingbase.test_async_base import AsyncKingbaseTestCase


class TestDriverMissing(unittest.IsolatedAsyncioTestCase):
    async def test_async_driver_missing_maps_to_improperly_configured(self):
        import playhouse.kingbase_async as ka
        self.assertIsNotNone(ka.asynckb)
        real = ka.asynckb
        try:
            ka.asynckb = None
            db = ka.AsyncKingbaseSQLServerDatabase('test', host='127.0.0.1')
            with self.assertRaises(peewee.ImproperlyConfigured):
                await db.afetchval('SELECT 1')
            with self.assertRaises(peewee.ImproperlyConfigured):
                await db.aexecute('SELECT 1')
        finally:
            ka.asynckb = real


class JSONField(Field):
    field_type = 'json'

    def db_value(self, value):
        return value

    def python_value(self, value):
        return value


class JSONListField(Field):
    # SQL Server compatibility mode does not parse PostgreSQL text[] DDL.
    # Use its supported JSONB column to validate list round trips instead.
    field_type = 'jsonb'

    def db_value(self, value):
        return value

    def python_value(self, value):
        return value


class AsyncSQLServerUser(Model):
    name = CharField(unique=True)
    email = CharField()


class AsyncSQLServerJSONUser(Model):
    name = CharField(max_length=50)
    meta_data = JSONField(default={}, null=True)

    class Meta:
        table_name = 'async_sqlserver_json_user'


class AsyncSQLServerAdvancedTypeUser(Model):
    uid = UUIDField(default=uuid.uuid4)
    tags = JSONListField(default=[], null=True)

    class Meta:
        table_name = 'async_sqlserver_adv_user'


class TestAsyncSQLServerORM(AsyncKingbaseTestCase):
    database_mode = 'sqlserver'
    models = [AsyncSQLServerUser, AsyncSQLServerJSONUser,
              AsyncSQLServerAdvancedTypeUser]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        AsyncSQLServerUser._meta.database = cls.db
        AsyncSQLServerJSONUser._meta.database = cls.db
        AsyncSQLServerAdvancedTypeUser._meta.database = cls.db

    async def test_crud_and_model_mapping(self):
        row = await self.db.acreate(AsyncSQLServerUser,
                                    name='alpha', email='first')
        self.assertIsInstance(row.id, int)
        found = await self.db.aget(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name == 'alpha'))
        self.assertEqual(found.email, 'first')
        await self.db.aexecute(
            AsyncSQLServerUser.update(email='second').where(
                AsyncSQLServerUser.id == row.id))
        self.assertEqual(await self.db.afetchval(
            AsyncSQLServerUser.select(AsyncSQLServerUser.email).where(
                AsyncSQLServerUser.id == row.id)), 'second')

    async def test_transaction_commit_and_rollback(self):
        async with self.db.atransaction():
            await self.db.aexecute(
                AsyncSQLServerUser.insert(name='committed', email='yes'))
        self.assertTrue(await self.db.aexists(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name == 'committed')))
        with self.assertRaisesRegex(RuntimeError, 'rollback'):
            async with self.db.atransaction():
                await self.db.aexecute(
                    AsyncSQLServerUser.insert(name='rolled', email='no'))
                raise RuntimeError('rollback')
        self.assertFalse(await self.db.aexists(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name == 'rolled')))

    async def test_mode_and_parameter_binding(self):
        self.assertEqual(await self.db.afetchval('SHOW database_mode'),
                         'sqlserver')
        self.assertEqual(await self.db.afetchval(
            'SELECT CAST(%s AS INTEGER) + CAST(%s AS INTEGER)', (2, 3)), 5)

    async def test_async_upsert(self):
        q1 = AsyncSQLServerUser.insert(name='alpha', email='v1')
        sql, params = q1.sql()
        await self.db.aexecute(sql, params)

        q2 = (
            AsyncSQLServerUser
            .insert(name='alpha', email='v2')
            .on_conflict(
                conflict_target=[AsyncSQLServerUser.name],
                preserve=[AsyncSQLServerUser.email]))
        sql, params = q2.sql()
        await self.db.aexecute(sql, params)

        q3 = AsyncSQLServerUser.select().where(
            AsyncSQLServerUser.name == 'alpha')
        sql, params = q3.sql()
        row = await self.db.afetchrow(sql, params)

        self.assertIsNotNone(row)
        self.assertEqual(row['email'], 'v2')

    async def test_async_crud(self):
        q_insert = AsyncSQLServerUser.insert(name='crud_user', email='v1')
        sql, params = q_insert.sql()
        await self.db.aexecute(sql, params)

        q_select = AsyncSQLServerUser.select().where(
            AsyncSQLServerUser.name == 'crud_user')
        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertEqual(row['email'], 'v1')

        q_update = (
            AsyncSQLServerUser
            .update(email='v2')
            .where(AsyncSQLServerUser.name == 'crud_user'))
        sql, params = q_update.sql()
        await self.db.aexecute(sql, params)

        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertEqual(row['email'], 'v2')

        q_delete = AsyncSQLServerUser.delete().where(
            AsyncSQLServerUser.name == 'crud_user')
        sql, params = q_delete.sql()
        await self.db.aexecute(sql, params)

        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertIsNone(row)

    async def test_async_raw_sql_literal_placeholder(self):
        row = await self.db.afetchrow(
            "SELECT '%s' AS literal, %s AS bound -- %s",
            ['bound-value'])
        self.assertEqual(row['literal'], '%s')
        self.assertEqual(row['bound'], 'bound-value')

    async def test_async_transaction_database_instance_isolation(self):
        second = self.db.__class__(self.db.database, **self.db.connect_params)
        try:
            async with self.db.atransaction():
                primary, primary_release = await self.db._conn()
                other, other_release = await second._conn()
                try:
                    self.assertFalse(primary_release)
                    self.assertTrue(other_release)
                    self.assertIsNot(primary, other)
                finally:
                    if other_release:
                        await second._release(other)
        finally:
            await second.close_async()

    async def test_async_transaction_visibility_across_database_objects(self):
        second = self.db.__class__(self.db.database, **self.db.connect_params)
        committed_name = 'visible_' + uuid.uuid4().hex[:12]
        rolled_back_name = 'rolled_' + uuid.uuid4().hex[:12]
        committed_row = AsyncSQLServerUser.select().where(
            AsyncSQLServerUser.name == committed_name)
        rolled_back_row = AsyncSQLServerUser.select().where(
            AsyncSQLServerUser.name == rolled_back_name)
        try:
            async with self.db.atransaction():
                await self.db.aexecute(AsyncSQLServerUser.insert(
                    name=committed_name, email='committed'))
                self.assertIsNotNone(await self.db.afetchrow(committed_row))
                self.assertIsNone(await second.afetchrow(committed_row))
            self.assertIsNotNone(await second.afetchrow(committed_row))

            with self.assertRaisesRegex(RuntimeError, 'force rollback'):
                async with self.db.atransaction():
                    await self.db.aexecute(AsyncSQLServerUser.insert(
                        name=rolled_back_name, email='rolled back'))
                    self.assertIsNotNone(await self.db.afetchrow(rolled_back_row))
                    self.assertIsNone(await second.afetchrow(rolled_back_row))
                    raise RuntimeError('force rollback')
            self.assertIsNone(await self.db.afetchrow(rolled_back_row))
            self.assertIsNone(await second.afetchrow(rolled_back_row))
        finally:
            await second.close_async()

    async def test_async_create_backfill(self):
        user = await self.db.acreate(
            AsyncSQLServerUser, name='create_user', email='v1')
        self.assertIsNotNone(user.id)

        fetched = await self.db.aget(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name == 'create_user'))
        self.assertEqual(fetched.email, 'v1')

    async def test_async_model_api(self):
        for i in range(3):
            await self.db.acreate(
                AsyncSQLServerUser,
                name='api_user_%d' % i,
                email='v%d' % i)

        rows = await self.db.alist(
            AsyncSQLServerUser.select().order_by(AsyncSQLServerUser.id))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].name, 'api_user_0')

        count = await self.db.acount(AsyncSQLServerUser.select())
        self.assertEqual(count, 3)

        exists = await self.db.aexists(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name == 'api_user_2'))
        self.assertTrue(exists)

    async def test_async_batch_insert_returning(self):
        data = [
            {'name': 'batch_0', 'email': 'b0@example.com'},
            {'name': 'batch_1', 'email': 'b1@example.com'},
            {'name': 'batch_2', 'email': 'b2@example.com'},
        ]
        query = (AsyncSQLServerUser.insert_many(data)
                 .returning(AsyncSQLServerUser.id))
        rows = await self.db.alist(query)
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertIsNotNone(row.id)

    async def test_async_json_codec(self):
        payload = {
            'level': 3,
            'tags': ['a', 'b', 'c'],
            'nested': {'enabled': True, 'count': 42},
        }
        await self.db.acreate(
            AsyncSQLServerJSONUser,
            name='json_user',
            meta_data=payload)

        fetched = await self.db.aget(
            AsyncSQLServerJSONUser.select().where(
                AsyncSQLServerJSONUser.name == 'json_user'))
        self.assertIsInstance(fetched.meta_data, dict)
        self.assertEqual(fetched.meta_data, payload)

    async def test_async_placeholder_escaping(self):
        await self.db.acreate(
            AsyncSQLServerUser,
            name='100%_pure',
            email='test_%_email')

        fetched = await self.db.aget(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name == '100%_pure'))
        self.assertEqual(fetched.name, '100%_pure')

        res = await self.db.alist(
            AsyncSQLServerUser.select().where(
                AsyncSQLServerUser.name.contains('%_pure')))
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].email, 'test_%_email')

        await self.db.aexecute(
            AsyncSQLServerUser.delete().where(
                AsyncSQLServerUser.name == '100%_pure'))

    async def test_async_uuid_json_list_types(self):
        test_uuid = uuid.uuid4()
        test_tags = ['t1', 't2', 't3']

        await self.db.acreate(
            AsyncSQLServerAdvancedTypeUser,
            uid=test_uuid,
            tags=test_tags)

        res = await self.db.aget(
            AsyncSQLServerAdvancedTypeUser.select().where(
                AsyncSQLServerAdvancedTypeUser.uid == test_uuid))
        # 兼容驱动将 UUID 作为字符串返回的情况
        actual_uid = uuid.UUID(res.uid) if isinstance(res.uid, str) else res.uid
        self.assertEqual(actual_uid, test_uuid)
        self.assertEqual(res.tags, test_tags)

    async def test_async_integrity_error(self):
        await self.db.acreate(
            AsyncSQLServerUser, name='dup_user', email='v1')
        with self.assertRaises(peewee.IntegrityError):
            await self.db.acreate(
                AsyncSQLServerUser, name='dup_user', email='v2')

    async def test_async_does_not_exist(self):
        with self.assertRaises(AsyncSQLServerUser.DoesNotExist):
            await self.db.aget(
                AsyncSQLServerUser.select().where(
                    AsyncSQLServerUser.name == 'no_such_user_xyz'))

    async def test_async_integrity_error_cause_preserved(self):
        await self.db.acreate(
            AsyncSQLServerUser, name='cause_user', email='v1')
        from asynckb.exceptions import UniqueViolationError
        with self.assertRaises(peewee.IntegrityError) as cm:
            await self.db.acreate(
                AsyncSQLServerUser, name='cause_user', email='v2')
        self.assertIsInstance(cm.exception.__cause__, UniqueViolationError)

    async def test_async_pool_acquire_timeout(self):
        db2 = type(self.db)(**self._connect_kwargs_for_timeout())
        try:
            pool = await db2.acreate_pool()
            holder = await pool.acquire()
            try:
                with self.assertRaises(peewee.OperationalError) as cm:
                    await db2.afetchval('SELECT 1')
                self.assertIsInstance(
                    cm.exception.__cause__, asyncio.TimeoutError)
            finally:
                await pool.release(holder)
        finally:
            await db2.aclose_pool()

    def _connect_kwargs_for_timeout(self):
        kwargs = dict(self.db.connect_params)
        kwargs['database'] = self.db.database
        kwargs['acquire_timeout'] = 0.3
        kwargs['pool_size'] = 1
        kwargs['pool_min_size'] = 1
        return kwargs

    async def test_async_stress_concurrency(self):
        CONCURRENCY = 100

        async def worker(i):
            await self.db.acreate(
                AsyncSQLServerUser,
                name='stress_%d' % i,
                email='test')

        await asyncio.gather(*[worker(i) for i in range(CONCURRENCY)])

        count = await self.db.acount(AsyncSQLServerUser.select())
        self.assertEqual(count, CONCURRENCY)

    async def test_async_case_insensitive_match_and_concat(self):
        await self.db.acreate(AsyncSQLServerUser,
                              name='CaseAlpha', email='first')
        query = AsyncSQLServerUser.select().where(
            AsyncSQLServerUser.name.ilike('casealpha'))
        self.assertEqual((await self.db.aget(query)).name, 'CaseAlpha')
        expression = AsyncSQLServerUser.name + '-suffix'
        self.assertEqual(await self.db.afetchval(
            AsyncSQLServerUser.select(expression)), 'CaseAlpha-suffix')
