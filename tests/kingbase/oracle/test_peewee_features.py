"""Kingbase Oracle mode: synchronous Peewee feature regression."""

from peewee import BooleanField
from peewee import CharField
from peewee import DatabaseProxy
from peewee import ForeignKeyField
from peewee import IntegrityError
from peewee import JOIN
from peewee import Model
from peewee import TextField
from peewee import fn

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


db_proxy = DatabaseProxy()


class BaseModel(Model):
    class Meta:
        database = db_proxy
        schema = 'public'


class User(BaseModel):
    username = CharField(unique=True)


class Tweet(BaseModel):
    user = ForeignKeyField(User, backref='tweets')
    content = TextField()
    is_published = BooleanField(default=True)


class DualUniqueRow(BaseModel):
    code = CharField(unique=True)
    email = CharField(unique=True)
    payload = CharField()


class NullableJoinNode(BaseModel):
    name = CharField(primary_key=True)
    parent = ForeignKeyField('self', backref='children', null=True)


class TestOracleNullableJoin(SyncKingbaseTestCase):
    database_mode = 'oracle'
    models = (NullableJoinNode,)

    def test_nullable_foreign_key_inner_join_and_cte(self):
        root = NullableJoinNode.create(name='root')
        NullableJoinNode.create(name='child', parent=root)

        parent_cte = (NullableJoinNode.select(NullableJoinNode.name)
                      .cte('parents', columns=('name',)))
        cte_query = (NullableJoinNode
                     .select(NullableJoinNode.name,
                             parent_cte.c.name.alias('parent_name'))
                     .join(parent_cte, on=(NullableJoinNode.parent ==
                                           parent_cte.c.name))
                     .with_cte(parent_cte))
        original_sql, original_params = cte_query.sql()
        self.assertNotIn('IS NOT NULL', original_sql)
        self.assertEqual(original_params, [])
        self.assertEqual(
            [(node.name, node.parents['parent_name']) for node in cte_query],
            [('child', 'root')])
        self.assertEqual(cte_query.sql(), (original_sql, original_params))

        parent_alias = NullableJoinNode.alias()
        plain_query = (NullableJoinNode.select(NullableJoinNode.name)
                       .join(parent_alias,
                             on=(NullableJoinNode.parent ==
                                 parent_alias.name)))
        self.assertEqual([node.name for node in plain_query], ['child'])


class TestPeeweeFeatures(SyncKingbaseTestCase):
    database_mode = 'oracle'
    models = (User, Tweet)

    def test_basic_crud(self):
        user = User.create(username='alice')
        self.assertEqual(User.select().count(), 1)

        user.username = 'alice_updated'
        user.save()
        self.assertEqual(User.get_by_id(user.id).username, 'alice_updated')

        user.delete_instance()
        self.assertEqual(User.select().count(), 0)

    def test_oracle_pagination(self):
        for name in ('alice', 'bob', 'cindy', 'dave'):
            User.create(username=name)

        page = User.select().order_by(User.username).limit(2).offset(1)
        sql, params = page.sql()
        self.assertIn('OFFSET %s ROWS FETCH NEXT %s ROWS ONLY', sql)
        self.assertEqual(params, [1, 2])
        self.assertEqual([user.username for user in page], ['bob', 'cindy'])

        last_page = User.select().order_by(User.username).paginate(2, 3)
        self.assertEqual([user.username for user in last_page], ['dave'])

        empty_page = User.select().order_by(User.username).offset(4)
        self.assertEqual(list(empty_page), [])

        inner_page = (User.select(User.username)
                      .order_by(User.username).limit(2).offset(1))
        nested = (User.select().where(User.username.in_(inner_page))
                  .order_by(User.username))
        self.assertEqual([user.username for user in nested], ['bob', 'cindy'])

        compound = (User.select(User.username).where(User.username < 'cindy') |
                    User.select(User.username).where(User.username >= 'cindy'))
        compound = compound.order_by(User.username).limit(2).offset(1)
        self.assertEqual([user.username for user in compound], ['bob', 'cindy'])

    def test_foreign_key_and_joins(self):
        bob = User.create(username='bob')
        Tweet.create(user=bob, content='Hello Kingbase Oracle!')
        Tweet.create(user=bob, content='Testing ORM.')

        query = (Tweet
                 .select(Tweet, User)
                 .join(User)
                 .where(User.username == 'bob'))

        self.assertEqual(query.count(), 2)
        self.assertEqual(query[0].user.username, 'bob')

    def test_aggregation(self):
        cindy = User.create(username='cindy')
        Tweet.create(user=cindy, content='1')
        Tweet.create(user=cindy, content='2')

        query = (User
                 .select(User.username, fn.COUNT(Tweet.id).alias('tweet_count'))
                 .join(Tweet, JOIN.LEFT_OUTER)
                 .group_by(User.username)
                 .where(User.username == 'cindy'))

        result = list(query)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].tweet_count, 2)

    def test_transactions(self):
        with self.assertRaises(IntegrityError):
            with self.db.atomic():
                User.create(username='dave')
                User.create(username='dave')

        self.assertEqual(
            User.select().where(User.username == 'dave').count(), 0)

    def test_safe_schema_repeat(self):
        self.db.create_tables(self.models, safe=True)
        user_indexes = self.db.get_indexes(User._meta.table_name)
        self.assertEqual(
            len([index for index in user_indexes
                 if index.unique and index.columns == ['username']]), 1)
        self.assertEqual(len(self.db.get_foreign_keys(Tweet._meta.table_name)), 1)

    def test_empty_string_is_distinct_from_null(self):
        user = User.create(username='empty_content')
        Tweet.create(user=user, content='')
        self.assertEqual(Tweet.get(Tweet.content == '').content, '')
        self.assertEqual(Tweet.select().where(Tweet.content.is_null()).count(), 0)
        self.assertEqual(
            self.db.execute_sql('SHOW ora_input_emptystr_isnull').fetchone()[0],
            'off')


class TestOracleMergeTargets(SyncKingbaseTestCase):
    database_mode = 'oracle'
    models = (DualUniqueRow,)

    def test_explicit_unique_target_and_nonunique_rejection(self):
        with self.assertRaisesRegex(ValueError, 'multiple inferable conflict targets'):
            DualUniqueRow.replace(code='c1', email='first@example.test',
                                  payload='old').sql()

        invalid = (DualUniqueRow
                   .insert(code='c1', email='first@example.test', payload='old')
                   .on_conflict('REPLACE', conflict_target=[DualUniqueRow.payload]))
        with self.assertRaisesRegex(ValueError, 'model-declared primary key or'):
            invalid.sql()

        for email, payload in (('first@example.test', 'old'),
                               ('second@example.test', 'new')):
            (DualUniqueRow
             .insert(code='c1', email=email, payload=payload)
             .on_conflict('REPLACE', conflict_target=[DualUniqueRow.code])
             .execute())

        row = DualUniqueRow.get(DualUniqueRow.code == 'c1')
        self.assertEqual(row.email, 'second@example.test')
        self.assertEqual(row.payload, 'new')

    def test_implicit_replace_deletes_all_unique_conflicts(self):
        first = DualUniqueRow.create(
            code='c1', email='first@example.test', payload='first')
        second = DualUniqueRow.create(
            code='c2', email='second@example.test', payload='second')

        DualUniqueRow.replace(
            code='c1', email='second@example.test', payload='replacement').execute()
        rows = list(DualUniqueRow.select())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].code, 'c1')
        self.assertEqual(rows[0].email, 'second@example.test')
        self.assertEqual(rows[0].payload, 'replacement')
        self.assertNotIn(rows[0].id, (first.id, second.id))

        DualUniqueRow.replace_many(
            [('c1', 'third@example.test', 'third'),
             ('c3', 'fourth@example.test', 'fourth')],
            fields=[DualUniqueRow.code, DualUniqueRow.email,
                    DualUniqueRow.payload]).execute()
        self.assertEqual(
            sorted((row.code, row.email, row.payload)
                   for row in DualUniqueRow.select()),
            [('c1', 'third@example.test', 'third'),
             ('c3', 'fourth@example.test', 'fourth')])
