"""裸 ksycopg2 连接探测：database_mode 与 DUAL。"""
from playhouse.kingbase_native import _preload_kingbase_client_libs
from tests.kingbase._common import kingbase_connect_kwargs


_preload_kingbase_client_libs()
import ksycopg2

print(f'✅ 成功导入 ksycopg2，版本: {ksycopg2.__version__}')

conn_params = kingbase_connect_kwargs()
conn_params.pop('database', None)

try:
    print('>>> 正在发起底层裸连接...')
    conn = ksycopg2.connect(**conn_params)
    cursor = conn.cursor()

    cursor.execute('SHOW database_mode;')
    dialect = cursor.fetchone()[0]

    cursor.execute('SELECT 1 FROM DUAL')
    dual = cursor.fetchone()

    print('🎉 裸驱动连接成功！')
    print(f'🔍 当前数据库实例方言模式为: 【 {dialect} 】')
    print(f'🔍 DUAL 探测: {dual!r}')

    cursor.close()
    conn.close()

except Exception as e:
    print('❌ 连接失败，具体原因：')
    print(e)
