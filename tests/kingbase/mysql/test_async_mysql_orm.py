import asyncio
import unittest
import uuid

import peewee
from peewee import UUIDField, CharField, Field, Model

from tests.kingbase.test_async_base import AsyncKingbaseTestCase


class TestDriverMissing(unittest.IsolatedAsyncioTestCase):
    """asynckb 缺失时，装饰路径应抛 ImproperlyConfigured 而非 NameError。"""

    async def test_async_driver_missing_maps_to_improperly_configured(self):
        import playhouse.kingbase_async as ka

        self.assertIsNotNone(ka.asynckb)
        real = ka.asynckb
        try:
            ka.asynckb = None
            db = ka.AsyncKingbaseMySQLDatabase('test', host='127.0.0.1')
            with self.assertRaises(peewee.ImproperlyConfigured):
                await db.afetchval('SELECT 1')
            with self.assertRaises(peewee.ImproperlyConfigured):
                await db.aexecute('SELECT 1')
        finally:
            ka.asynckb = real


class JSONField(Field):
    field_type = 'json'

    def db_value(self, value):
        # 核心：直接透传 dict，交由底层的 asynckb codec 去 dumps
        return value

    def python_value(self, value):
        # 核心：直接接收底层的 dict
        return value


class ArrayField(Field):
    field_type = 'text[]'  # PG 原生数组类型

    def db_value(self, value):
        return value

    def python_value(self, value):
        return value


class AsyncMySQLUser(Model):
    username = CharField(max_length=64, unique=True)
    email = CharField(max_length=128)


class AsyncMySQLJSONUser(Model):
    username = CharField(max_length=50)
    meta_data = JSONField(default={}, null=True)

    class Meta:
        table_name = 'async_mysql_json_user'


class AsyncMySQLAdvancedTypeUser(Model):
    uid = UUIDField(default=uuid.uuid4)
    tags = ArrayField(default=[], null=True)

    class Meta:
        table_name = 'async_mysql_adv_user'


class TestAsyncMySQLORM(AsyncKingbaseTestCase):
    database_mode = 'mysql'
    models = [AsyncMySQLUser, AsyncMySQLJSONUser, AsyncMySQLAdvancedTypeUser]

    async def test_async_mode_and_bound_query(self):
        self.assertEqual(await self.db.afetchval('SHOW database_mode'), 'mysql')
        self.assertEqual(await self.db.afetchval('SELECT %s', ['bound-value']),
                         'bound-value')

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        AsyncMySQLUser._meta.database = cls.db
        AsyncMySQLJSONUser._meta.database = cls.db
        AsyncMySQLAdvancedTypeUser._meta.database = cls.db

    async def test_async_upsert(self):
        q1 = AsyncMySQLUser.insert(username='alpha', email='v1')
        sql, params = q1.sql()
        await self.db.aexecute(sql, params)

        q2 = (
            AsyncMySQLUser
            .insert(username='alpha', email='v2')
            .on_conflict(preserve=[AsyncMySQLUser.email]))
        sql, params = q2.sql()
        await self.db.aexecute(sql, params)

        q3 = AsyncMySQLUser.select().where(
            AsyncMySQLUser.username == 'alpha')
        sql, params = q3.sql()
        row = await self.db.afetchrow(sql, params)

        self.assertEqual(row['email'], 'v2')

    async def test_async_crud(self):
        q_insert = AsyncMySQLUser.insert(username='crud_user', email='v1')
        sql, params = q_insert.sql()
        await self.db.aexecute(sql, params)

        q_select = AsyncMySQLUser.select().where(
            AsyncMySQLUser.username == 'crud_user')
        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertEqual(row['email'], 'v1')

        q_update = (
            AsyncMySQLUser
            .update(email='v2')
            .where(AsyncMySQLUser.username == 'crud_user'))
        sql, params = q_update.sql()
        await self.db.aexecute(sql, params)

        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertEqual(row['email'], 'v2')

        q_delete = AsyncMySQLUser.delete().where(
            AsyncMySQLUser.username == 'crud_user')
        sql, params = q_delete.sql()
        await self.db.aexecute(sql, params)

        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertIsNone(row)

    async def test_async_transaction(self):
        async with self.db.atransaction():
            await self.db.aexecute(
                AsyncMySQLUser.insert(username='tx_user', email='v1'))
            row = await self.db.afetchrow(
                AsyncMySQLUser.select().where(
                    AsyncMySQLUser.username == 'tx_user'))
            self.assertIsNotNone(row)

        row = await self.db.afetchrow(
            AsyncMySQLUser.select().where(
                AsyncMySQLUser.username == 'tx_user'))
        self.assertIsNotNone(row)

        try:
            async with self.db.atransaction():
                await self.db.aexecute(
                    AsyncMySQLUser.insert(username='tx_rollback', email='v1'))
                raise RuntimeError('force rollback')
        except RuntimeError:
            pass

        row = await self.db.afetchrow(
            AsyncMySQLUser.select().where(
                AsyncMySQLUser.username == 'tx_rollback'))
        self.assertIsNone(row)

    async def test_async_transaction_visibility_across_database_objects(self):
        second = self.db.__class__(self.db.database, **self.db.connect_params)
        committed_name = 'visible_' + uuid.uuid4().hex[:12]
        rolled_back_name = 'rolled_' + uuid.uuid4().hex[:12]
        committed_row = AsyncMySQLUser.select().where(
            AsyncMySQLUser.username == committed_name)
        rolled_back_row = AsyncMySQLUser.select().where(
            AsyncMySQLUser.username == rolled_back_name)
        try:
            async with self.db.atransaction():
                await self.db.aexecute(AsyncMySQLUser.insert(
                    username=committed_name, email='committed'))
                self.assertIsNotNone(await self.db.afetchrow(committed_row))
                self.assertIsNone(await second.afetchrow(committed_row))
            self.assertIsNotNone(await second.afetchrow(committed_row))

            with self.assertRaisesRegex(RuntimeError, 'force rollback'):
                async with self.db.atransaction():
                    await self.db.aexecute(AsyncMySQLUser.insert(
                        username=rolled_back_name, email='rolled back'))
                    self.assertIsNotNone(await self.db.afetchrow(rolled_back_row))
                    self.assertIsNone(await second.afetchrow(rolled_back_row))
                    raise RuntimeError('force rollback')
            self.assertIsNone(await self.db.afetchrow(rolled_back_row))
            self.assertIsNone(await second.afetchrow(rolled_back_row))
        finally:
            await second.close_async()

    async def test_async_raw_sql_literal_placeholder(self):
        row = await self.db.afetchrow(
            "SELECT '%s' AS literal, %s AS bound -- %s", ['bound-value'])
        self.assertEqual(row['literal'], '%s')
        self.assertEqual(row['bound'], 'bound-value')

    async def test_async_raw_sql_hash_comment_placeholder(self):
        row = await self.db.afetchrow(
            'SELECT 1 AS marker#comment %s\n, %s AS bound', ['bound-value'])
        self.assertEqual(row['marker'], 1)
        self.assertEqual(row['bound'], 'bound-value')
        for operator in ('#>', '#>>', '#-'):
            row = await self.db.afetchrow(
                "SELECT '{\"a\": 1}'::jsonb %s '{a}' AS result, " % operator +
                '%s AS bound', ['bound-value'])
            self.assertEqual(row['bound'], 'bound-value')

    async def test_async_create_backfill(self):
        user = await self.db.acreate(
            AsyncMySQLUser, username='create_user', email='v1')
        self.assertIsNotNone(user.id)

        fetched = await self.db.aget(
            AsyncMySQLUser.select().where(
                AsyncMySQLUser.username == 'create_user'))
        self.assertEqual(fetched.email, 'v1')

    async def test_async_model_api(self):
        for i in range(3):
            await self.db.acreate(
                AsyncMySQLUser,
                username='api_user_%d' % i,
                email='v%d' % i)

        rows = await self.db.alist(
            AsyncMySQLUser.select().order_by(AsyncMySQLUser.id))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].username, 'api_user_0')

        count = await self.db.acount(AsyncMySQLUser.select())
        self.assertEqual(count, 3)

        exists = await self.db.aexists(
            AsyncMySQLUser.select().where(
                AsyncMySQLUser.username == 'api_user_2'))
        self.assertTrue(exists)

    async def test_async_batch_insert_returning(self):
        data = [
            {'username': 'batch_0', 'email': 'b0@example.com'},
            {'username': 'batch_1', 'email': 'b1@example.com'},
            {'username': 'batch_2', 'email': 'b2@example.com'},
        ]
        query = AsyncMySQLUser.insert_many(data).returning(AsyncMySQLUser.id)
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
            AsyncMySQLJSONUser,
            username='json_user',
            meta_data=payload)

        fetched = await self.db.aget(
            AsyncMySQLJSONUser.select().where(
                AsyncMySQLJSONUser.username == 'json_user'))
        self.assertIsInstance(fetched.meta_data, dict)
        self.assertEqual(fetched.meta_data, payload)

    async def test_async_placeholder_escaping(self):
        await self.db.acreate(
            AsyncMySQLUser,
            username='100%_pure',
            email='test_%_email')

        fetched = await self.db.aget(
            AsyncMySQLUser.select().where(
                AsyncMySQLUser.username == '100%_pure'))
        self.assertEqual(fetched.username, '100%_pure')

        res = await self.db.alist(
            AsyncMySQLUser.select().where(
                AsyncMySQLUser.username.contains('%_pure')))
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].email, 'test_%_email')

        await self.db.aexecute(
            AsyncMySQLUser.delete().where(
                AsyncMySQLUser.username == '100%_pure'))

    async def test_async_uuid_array_types(self):
        test_uuid = uuid.uuid4()
        test_tags = ['t1', 't2', 't3']

        await self.db.acreate(
            AsyncMySQLAdvancedTypeUser,
            uid=test_uuid,
            tags=test_tags)

        res = await self.db.aget(
            AsyncMySQLAdvancedTypeUser.select().where(
                AsyncMySQLAdvancedTypeUser.uid == test_uuid))
        # 兼容 MySQL 模式下降级为字符串的情况
        actual_uid = uuid.UUID(res.uid) if isinstance(res.uid, str) else res.uid
        self.assertEqual(actual_uid, test_uuid)
        self.assertEqual(res.tags, test_tags)

    async def test_async_integrity_error(self):
        await self.db.acreate(
            AsyncMySQLUser, username='dup_user', email='v1')
        with self.assertRaises(peewee.IntegrityError):
            await self.db.acreate(
                AsyncMySQLUser, username='dup_user', email='v2')

    async def test_async_does_not_exist(self):
        with self.assertRaises(AsyncMySQLUser.DoesNotExist):
            await self.db.aget(
                AsyncMySQLUser.select().where(
                    AsyncMySQLUser.username == 'no_such_user_xyz'))

    async def test_async_integrity_error_cause_preserved(self):
        await self.db.acreate(
            AsyncMySQLUser, username='cause_user', email='v1')
        from asynckb.exceptions import UniqueViolationError
        with self.assertRaises(peewee.IntegrityError) as cm:
            await self.db.acreate(
                AsyncMySQLUser, username='cause_user', email='v2')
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
                AsyncMySQLUser,
                username='stress_%d' % i,
                email='test')

        await asyncio.gather(*[worker(i) for i in range(CONCURRENCY)])

        count = await self.db.acount(AsyncMySQLUser.select())
        self.assertEqual(count, CONCURRENCY)
