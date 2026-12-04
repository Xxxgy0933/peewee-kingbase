"""Run Kingbase compatibility-mode matrices with disposable users and databases.

The password is loaded from the protected local env file by the shell wrapper.
This runner never prints it or passes it as a command-line argument.
"""

import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import uuid

from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase
from playhouse.kingbase_native import KingbaseSQLServerDatabase


ROOT = pathlib.Path(__file__).resolve().parents[2]
RESULTS = ROOT / 'tests' / 'kingbase' / 'results'
MODES = (
    ('mysql', 54323, 'KingbaseES V009R003C018', KingbaseMySQLDatabase,
     'kingbase_mysql', 'KINGBASE_DB', 'kingbase',
     'tests.kingbase.mysql.test_async_mysql_orm',
     '/home/wang/KES-V9R3C18-MySQL/Server/bin/ksql'),
    ('oracle', 54324, 'KingbaseES V009R002C016', KingbaseOracleDatabase,
     'kingbase_oracle', 'KINGBASE_ORACLE_DB', 'kingbase_oracle',
     'tests.kingbase.oracle.test_async_oracle_orm',
     '/home/wang/KES-V9R2C16-Oracle/Server/bin/ksql'),
    ('sqlserver', 54325, 'KingbaseES V009R004C019', KingbaseSQLServerDatabase,
     'kingbase_sqlserver', 'KINGBASE_SQLSERVER_DB', 'kingbase_sqlserver',
     'tests.kingbase.sqlserver.test_async_sqlserver_orm',
     '/home/wang/KES-V9R4C19-SQLServer/Server/bin/ksql'),
)


def required(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError('Missing %s in protected test config' % name)
    return value


def system_sql(spec, sql):
    _, port, _, _, _, _, _, _, client = spec
    cmd = [client, '-h', '/tmp', '-p', str(port), '-U', 'system',
           '-d', 'template1', '-v', 'ON_ERROR_STOP=1', '-Atq']
    result = subprocess.run(cmd, input=sql, text=True, capture_output=True,
                            check=False)
    if result.returncode:
        # Do not include stderr: server errors may repeat the input SQL.
        raise RuntimeError('System SQL failed on port %s' % port)
    return result.stdout.strip()


def test_command(spec, kind, dbname, user, password, run_dir):
    mode, port, _, _, engine, dbkey, prefix, module, _ = spec
    env = os.environ.copy()
    env.pop('LD_LIBRARY_PATH', None)
    env['PYTHONPATH'] = str(ROOT)
    env.update(KINGBASE_HOST='127.0.0.1', KINGBASE_PORT=str(port),
               KINGBASE_USER=user, KINGBASE_PASSWORD=password)
    if dbname:
        env[dbkey] = dbname
    if kind == 'sync':
        index = {'mysql': 0, 'oracle': 1, 'sqlserver': 2}[mode]
        cmd = [sys.executable, '-c',
               'from tests.kingbase.run_schema_tests import MODES, run_mode; '
               'run_mode(MODES[%d])' % index]
    elif kind == 'async':
        cmd = [sys.executable, '-m', 'unittest', '-v', module]
    else:
        cmd = [sys.executable, str(ROOT / 'runtests.py'), '-e', engine,
               '--%s-host' % prefix, '127.0.0.1',
               '--%s-port' % prefix, str(port),
               '--%s-user' % prefix, user, '-v', '2']
        if kind == 'db_tests':
            cmd.append('db_tests')
        elif kind == 'full':
            cmd.extend(filter(None, os.environ.get(
                'KINGBASE_TEST_TARGETS', '').split(',')))
    with tempfile.TemporaryDirectory(prefix='kes-test-cwd-') as cwd:
        with (run_dir / ('%s_%s.log' % (kind, mode))).open('w') as log:
            return subprocess.run(cmd, cwd=cwd, env=env, stdout=log,
                                  stderr=subprocess.STDOUT, check=False).returncode


def main():
    selected_modes = tuple(filter(None, os.environ.get(
        'KINGBASE_TEST_MODES', 'mysql,oracle').split(',')))
    selected_kinds = tuple(filter(None, os.environ.get(
        'KINGBASE_TEST_KINDS', 'sync,db_tests,async,full').split(',')))
    if not selected_modes or set(selected_modes) - {'mysql', 'oracle', 'sqlserver'}:
        raise RuntimeError('Invalid KINGBASE_TEST_MODES')
    if not selected_kinds or set(selected_kinds) - {
            'sync', 'db_tests', 'async', 'full'}:
        raise RuntimeError('Invalid KINGBASE_TEST_KINDS')
    specs = tuple(spec for spec in MODES if spec[0] in selected_modes)
    if required('KINGBASE_HOST') != '127.0.0.1':
        raise RuntimeError('This runner requires KINGBASE_HOST=127.0.0.1')
    for spec in specs:
        mode, port = spec[:2]
        if int(required('KINGBASE_%s_PORT' % mode.upper())) != port:
            raise RuntimeError('Unexpected %s port' % mode)
        admin_db = required('KINGBASE_%s_ADMIN_DB' % mode.upper())
        if admin_db != ('master' if mode == 'sqlserver' else 'template1'):
            raise RuntimeError('Unexpected admin database for %s' % mode)
    user = required('KINGBASE_USER')
    password = required('KINGBASE_PASSWORD')
    if user != 'kbtest_v9retest':
        raise RuntimeError('Unexpected disposable test role')

    for spec in specs:
        mode, port, version = spec[:3]
        actual = system_sql(spec, 'SELECT version(); SHOW database_mode;')
        if actual.splitlines() != [version, mode]:
            raise RuntimeError('Version or mode mismatch on port %s' % port)
        if system_sql(spec, "SELECT count(*) FROM pg_roles WHERE rolname='%s';" % user) != '0':
            raise RuntimeError('Test role already exists on port %s' % port)

    stamp = datetime.datetime.now().strftime('%Y-%m-%d-%H%M%S')
    run_dir = RESULTS / ('v9-new-full-%s-%s' % (stamp, uuid.uuid4().hex[:6]))
    run_dir.mkdir(parents=True)
    report = {'versions': {spec[0]: spec[2] for spec in specs},
              'selected_kinds': selected_kinds,
              'selected_targets': os.environ.get('KINGBASE_TEST_TARGETS', ''),
              'role': user, 'results': {}, 'cleanup': {}}
    created_roles = []
    try:
        for spec in specs:
            # The generated secret contains only URL-safe characters.
            system_sql(spec, "CREATE USER %s WITH SUPERUSER CREATEDB PASSWORD '%s';" %
                       (user, password))
            created_roles.append(spec)
        for spec in specs:
            mode, port, _, cls, _, _, _, _, _ = spec
            admin_db = required('KINGBASE_%s_ADMIN_DB' % mode.upper())
            admin = cls(admin_db, host='127.0.0.1', port=port,
                        user=user, password=password)
            admin.connect()
            try:
                if admin.execute_sql('SHOW database_mode').fetchone()[0].lower() != mode:
                    raise RuntimeError('Mode mismatch using temporary role')
                if not admin.execute_sql(
                        'SELECT rolsuper FROM pg_roles WHERE rolname=%s', (user,)
                        ).fetchone()[0]:
                    raise RuntimeError('Temporary role is not a superuser')
                for kind in selected_kinds:
                    dbname = None
                    if kind != 'sync':
                        dbname = 'kb_retest_%s_%s_%s' % (
                            mode, kind, uuid.uuid4().hex[:10])
                        # MySQL mode under STRICT_ALL_TABLES does not treat
                        # double quotes as identifier delimiters.
                        delimiter = '`' if mode == 'mysql' else '"'
                        admin.execute_sql('CREATE DATABASE %s%s%s' % (
                            delimiter, dbname, delimiter))
                    else:
                        # The nested schema runner creates a database from
                        # template1; Kingbase requires no other sessions there.
                        admin.close()
                    try:
                        print('START %s %s' % (mode, kind), flush=True)
                        status = test_command(spec, kind, dbname, user,
                                              password, run_dir)
                        report['results']['%s_%s' % (kind, mode)] = status
                        print('END %s %s exit=%s' % (mode, kind, status),
                              flush=True)
                    finally:
                        if dbname:
                            admin.execute_sql('DROP DATABASE %s%s%s' % (
                                delimiter, dbname, delimiter))
                        else:
                            admin.connect()
            finally:
                admin.close()
    finally:
        for spec in reversed(created_roles):
            mode = spec[0]
            try:
                system_sql(spec, 'DROP USER %s;' % user)
                role_count = system_sql(
                    spec, "SELECT count(*) FROM pg_roles WHERE rolname='%s';" % user)
                db_count = system_sql(spec,
                                      "SELECT count(*) FROM pg_database WHERE "
                                      "datname LIKE 'kb_retest_%' OR "
                                      "datname LIKE 'kb_schema_%';")
                report['cleanup'][mode] = {'roles': int(role_count),
                                           'databases': int(db_count)}
            except Exception as exc:
                # Still attempt cleanup on the other instance.
                report['cleanup'][mode] = {'error': str(exc)}
        (run_dir / 'summary.json').write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + '\n')
        print('RESULTS %s' % run_dir, flush=True)
    if any(result.get('error') or result.get('roles') != 0 or
           result.get('databases') != 0
           for result in report['cleanup'].values()):
        return 3
    return 0 if all(code == 0 for code in report['results'].values()) else 1


if __name__ == '__main__':
    sys.exit(main())
