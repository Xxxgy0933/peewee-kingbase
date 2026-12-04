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
            db = ka.AsyncKingbaseOracleDatabase('test', host='127.0.0.1')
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


class AsyncOracleUser(Model):
    username = CharField(max_length=64, unique=True)
    email = CharField(max_length=128)


class AsyncOracleJSONUser(Model):
    username = CharField(max_length=50)
    meta_data = JSONField(default={}, null=True)

    class Meta:
        table_name = 'async_oracle_json_user'


class AsyncOracleAdvancedTypeUser(Model):
    uid = UUIDField(default=uuid.uuid4)
    tags = ArrayField(default=[], null=True)

    class Meta:
        table_name = 'async_oracle_adv_user'


class TestAsyncOracleMode(AsyncKingbaseTestCase):
    database_mode = 'oracle'

    async def test_mode_and_parameter_binding(self):
        self.assertEqual(await self.db.afetchval('SHOW database_mode'),
                         'oracle')
        self.assertEqual(await self.db.afetchval(
            'SELECT CAST(%s AS INTEGER) FROM DUAL', (42,)), 42)


class TestAsyncOracleORM(AsyncKingbaseTestCase):
    database_mode = 'oracle'
    models = [AsyncOracleUser, AsyncOracleJSONUser, AsyncOracleAdvancedTypeUser]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        AsyncOracleUser._meta.database = cls.db
        AsyncOracleJSONUser._meta.database = cls.db
        AsyncOracleAdvancedTypeUser._meta.database = cls.db

    async def test_async_upsert(self):
        q1 = AsyncOracleUser.insert(username='alpha', email='v1')
        sql, params = q1.sql()
        await self.db.aexecute(sql, params)

        q2 = (
            AsyncOracleUser
            .insert(username='alpha', email='v2')
            .on_conflict(
                conflict_target=[AsyncOracleUser.username],
                preserve=[AsyncOracleUser.email]))
        sql, params = q2.sql()
        await self.db.aexecute(sql, params)

        q3 = AsyncOracleUser.select().where(
            AsyncOracleUser.username == 'alpha')
        sql, params = q3.sql()
        row = await self.db.afetchrow(sql, params)

        self.assertIsNotNone(row)
        self.assertEqual(row['email'], 'v2')

    async def test_async_crud(self):
        q_insert = AsyncOracleUser.insert(username='crud_user', email='v1')
        sql, params = q_insert.sql()
        await self.db.aexecute(sql, params)

        q_select = AsyncOracleUser.select().where(
            AsyncOracleUser.username == 'crud_user')
        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertEqual(row['email'], 'v1')

        q_update = (
            AsyncOracleUser
            .update(email='v2')
            .where(AsyncOracleUser.username == 'crud_user'))
        sql, params = q_update.sql()
        await self.db.aexecute(sql, params)

        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertEqual(row['email'], 'v2')

        q_delete = AsyncOracleUser.delete().where(
            AsyncOracleUser.username == 'crud_user')
        sql, params = q_delete.sql()
        await self.db.aexecute(sql, params)

        sql, params = q_select.sql()
        row = await self.db.afetchrow(sql, params)
        self.assertIsNone(row)

    async def test_async_empty_string_after_pool_reuse(self):
        # Each call acquires and releases a pooled connection. The pool's
        # RESET ALL must not restore Oracle's empty-string-as-NULL default.
        for name in ('empty_1', 'empty_2'):
            await self.db.aexecute(
                AsyncOracleUser.insert(username=name, email=''))
            row = await self.db.afetchrow(
                AsyncOracleUser.select().where(
                    AsyncOracleUser.username == name))
            self.assertEqual(row['email'], '')
            self.assertEqual(
                await self.db.afetchval('SHOW ora_input_emptystr_isnull'),
                'off')

    async def test_async_transaction(self):
        async with self.db.atransaction():
            await self.db.aexecute(
                AsyncOracleUser.insert(username='tx_user', email='v1'))
            row = await self.db.afetchrow(
                AsyncOracleUser.select().where(
                    AsyncOracleUser.username == 'tx_user'))
            self.assertIsNotNone(row)

        row = await self.db.afetchrow(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username == 'tx_user'))
        self.assertIsNotNone(row)

        try:
            async with self.db.atransaction():
                await self.db.aexecute(
                    AsyncOracleUser.insert(username='tx_rollback', email='v1'))
                raise RuntimeError('force rollback')
        except RuntimeError:
            pass

        row = await self.db.afetchrow(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username == 'tx_rollback'))
        self.assertIsNone(row)

    async def test_async_raw_sql_literal_placeholder(self):
        row = await self.db.afetchrow(
            "SELECT '%s' AS literal, %s AS bound FROM DUAL -- %s",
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
        committed_row = AsyncOracleUser.select().where(
            AsyncOracleUser.username == committed_name)
        rolled_back_row = AsyncOracleUser.select().where(
            AsyncOracleUser.username == rolled_back_name)
        try:
            async with self.db.atransaction():
                await self.db.aexecute(AsyncOracleUser.insert(
                    username=committed_name, email='committed'))
                self.assertIsNotNone(await self.db.afetchrow(committed_row))
                self.assertIsNone(await second.afetchrow(committed_row))
            self.assertIsNotNone(await second.afetchrow(committed_row))

            with self.assertRaisesRegex(RuntimeError, 'force rollback'):
                async with self.db.atransaction():
                    await self.db.aexecute(AsyncOracleUser.insert(
                        username=rolled_back_name, email='rolled back'))
                    self.assertIsNotNone(await self.db.afetchrow(rolled_back_row))
                    self.assertIsNone(await second.afetchrow(rolled_back_row))
                    raise RuntimeError('force rollback')
            self.assertIsNone(await self.db.afetchrow(rolled_back_row))
            self.assertIsNone(await second.afetchrow(rolled_back_row))
        finally:
            await second.close_async()

    async def test_async_create_backfill(self):
        user = await self.db.acreate(
            AsyncOracleUser, username='create_user', email='v1')
        self.assertIsNotNone(user.id)

        fetched = await self.db.aget(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username == 'create_user'))
        self.assertEqual(fetched.email, 'v1')

    async def test_async_model_api(self):
        for i in range(3):
            await self.db.acreate(
                AsyncOracleUser,
                username='api_user_%d' % i,
                email='v%d' % i)

        rows = await self.db.alist(
            AsyncOracleUser.select().order_by(AsyncOracleUser.id))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].username, 'api_user_0')

        count = await self.db.acount(AsyncOracleUser.select())
        self.assertEqual(count, 3)

        exists = await self.db.aexists(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username == 'api_user_2'))
        self.assertTrue(exists)

    async def test_async_replace(self):
        q = AsyncOracleUser.replace(username='merge_user', email='v1')
        sql, params = q.sql()
        await self.db.aexecute(sql, params)

        q2 = AsyncOracleUser.replace(username='merge_user', email='v2')
        sql2, params2 = q2.sql()
        print(f"\n[DEBUG SQL]: {sql2}")
        print(f"[DEBUG PARAMS]: {params2}")

        # 截图里是 $1/$2 版，这是经过执行层转换后的形态：
        translated = self.db._translate_placeholders(sql2)
        print(f"[TRANSLATED SQL]: {translated}")
        await self.db.aexecute(sql2, params2)

        row = await self.db.afetchrow(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username == 'merge_user'))
        self.assertIsNotNone(row)
        self.assertEqual(row['email'], 'v2')

    async def test_async_batch_insert_returning(self):
        data = [
            {'username': 'batch_0', 'email': 'b0@example.com'},
            {'username': 'batch_1', 'email': 'b1@example.com'},
            {'username': 'batch_2', 'email': 'b2@example.com'},
        ]
        query = AsyncOracleUser.insert_many(data).returning(AsyncOracleUser.id)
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
            AsyncOracleJSONUser,
            username='json_user',
            meta_data=payload)

        fetched = await self.db.aget(
            AsyncOracleJSONUser.select().where(
                AsyncOracleJSONUser.username == 'json_user'))
        self.assertIsInstance(fetched.meta_data, dict)
        self.assertEqual(fetched.meta_data, payload)

    async def test_async_placeholder_escaping(self):
        await self.db.acreate(
            AsyncOracleUser,
            username='100%_pure',
            email='test_%_email')

        fetched = await self.db.aget(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username == '100%_pure'))
        self.assertEqual(fetched.username, '100%_pure')

        res = await self.db.alist(
            AsyncOracleUser.select().where(
                AsyncOracleUser.username.contains('%_pure')))
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].email, 'test_%_email')

        await self.db.aexecute(
            AsyncOracleUser.delete().where(
                AsyncOracleUser.username == '100%_pure'))

    async def test_async_uuid_array_types(self):
        test_uuid = uuid.uuid4()
        test_tags = ['t1', 't2', 't3']

        await self.db.acreate(
            AsyncOracleAdvancedTypeUser,
            uid=test_uuid,
            tags=test_tags)

        res = await self.db.aget(
            AsyncOracleAdvancedTypeUser.select().where(
                AsyncOracleAdvancedTypeUser.uid == test_uuid))
        # 兼容 Oracle 模式下降级为字符串的情况
        actual_uid = uuid.UUID(res.uid) if isinstance(res.uid, str) else res.uid
        self.assertEqual(actual_uid, test_uuid)
        self.assertEqual(res.tags, test_tags)

    async def test_async_integrity_error(self):
        await self.db.acreate(
            AsyncOracleUser, username='dup_user', email='v1')
        with self.assertRaises(peewee.IntegrityError):
            await self.db.acreate(
                AsyncOracleUser, username='dup_user', email='v2')

    async def test_async_does_not_exist(self):
        with self.assertRaises(AsyncOracleUser.DoesNotExist):
            await self.db.aget(
                AsyncOracleUser.select().where(
                    AsyncOracleUser.username == 'no_such_user_xyz'))

    async def test_async_integrity_error_cause_preserved(self):
        await self.db.acreate(
            AsyncOracleUser, username='cause_user', email='v1')
        from asynckb.exceptions import UniqueViolationError
        with self.assertRaises(peewee.IntegrityError) as cm:
            await self.db.acreate(
                AsyncOracleUser, username='cause_user', email='v2')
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
                AsyncOracleUser,
                username='stress_%d' % i,
                email='test')

        await asyncio.gather(*[worker(i) for i in range(CONCURRENCY)])

        count = await self.db.acount(AsyncOracleUser.select())
        self.assertEqual(count, CONCURRENCY)


class AsyncOracleDualUnique(Model):
    code = CharField(max_length=32, unique=True)
    email = CharField(max_length=64, unique=True)
    payload = CharField(max_length=32)

    class Meta:
        table_name = 'async_oracle_dual_unique'


class TestAsyncOracleMergeTargets(AsyncKingbaseTestCase):
    database_mode = 'oracle'
    models = [AsyncOracleDualUnique]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        AsyncOracleDualUnique._meta.database = cls.db

    async def test_ambiguous_target_rejected_and_explicit_target_executes(self):
        with self.assertRaisesRegex(ValueError, 'multiple inferable conflict targets'):
            AsyncOracleDualUnique.replace(
                code='c1', email='first@example.test', payload='old').sql()

        invalid = (AsyncOracleDualUnique
                   .insert(code='c1', email='first@example.test', payload='old')
                   .on_conflict('REPLACE',
                                conflict_target=[AsyncOracleDualUnique.payload]))
        with self.assertRaisesRegex(ValueError, 'model-declared primary key or'):
            invalid.sql()

        for email, payload in (('first@example.test', 'old'),
                               ('second@example.test', 'new')):
            query = (AsyncOracleDualUnique
                     .insert(code='c1', email=email, payload=payload)
                     .on_conflict('REPLACE',
                                  conflict_target=[AsyncOracleDualUnique.code]))
            await self.db.aexecute(query)

        row = await self.db.afetchrow(
            AsyncOracleDualUnique.select().where(
                AsyncOracleDualUnique.code == 'c1'))
        self.assertEqual(row['email'], 'second@example.test')
        self.assertEqual(row['payload'], 'new')
