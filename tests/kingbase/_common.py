"""Kingbase 测试共用连接参数与 database_mode 探测。"""
import os


def _require_env(name):
    value = os.environ.get(name)
    if value is None or value == '':
        raise RuntimeError(
            f'Missing required environment variable {name!r} for Kingbase tests.')
    return value


def _build_connect_kwargs(database_env):
    kwargs = {
        'database': _require_env(database_env),
        'user': _require_env('KINGBASE_USER'),
        'password': _require_env('KINGBASE_PASSWORD'),
        'host': _require_env('KINGBASE_HOST'),
        'port': _require_env('KINGBASE_PORT'),
    }
    return kwargs


def kingbase_mysql_connect_kwargs(database=None):
    """构造 Kingbase MySQL 模式共用连接参数字典。"""
    kwargs = _build_connect_kwargs('KINGBASE_DB')
    if database is not None:
        kwargs['database'] = database
    return kwargs


def kingbase_oracle_connect_kwargs():
    """构造 Kingbase Oracle 兼容模式共用连接参数字典。"""
    return _build_connect_kwargs('KINGBASE_ORACLE_DB')


def kingbase_sqlserver_connect_kwargs():
    """Connection parameters for the isolated SQL Server mode test DB."""
    return _build_connect_kwargs('KINGBASE_SQLSERVER_DB')


def get_database_mode(db):
    """读取当前实例的 database_mode（需已连接或会自动 connect）。"""
    if db.is_closed():
        db.connect()
    cursor = db.execute_sql('SHOW database_mode')
    row = cursor.fetchone()
    return row[0].lower().strip()


def require_oracle_mode(db):
    """
    若实例不是 Oracle 模式则返回说明字符串；否则返回 None。
    供冒烟脚本在 __main__ 中友好跳过。
    """
    mode = get_database_mode(db)
    if mode != 'oracle':
        return (
            f'当前 database_mode={mode!r}，Oracle 适配测试需要 Oracle 兼容模式实例。'
            ' 请在创建实例时选择 Oracle 模式，或按金仓文档设置 '
            "compatibility_mode='oracle' 后重建实例再运行 tests.kingbase.oracle.*"
        )
    return None
