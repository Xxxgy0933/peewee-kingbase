"""Independent KingbaseES procedure, result-set and workload checks.

Run with the existing protected environment files. All DDL and workload data
live in a uniquely named database, which is dropped in a finally block.
The output JSON distinguishes a passing CALL from unsupported cursor.nextset().
"""

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import platform
import resource
import statistics
import time
import uuid
from pathlib import Path

from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase
from playhouse.kingbase_native import KingbaseSQLServerDatabase
from playhouse.kingbase_native import _load_kingbase_driver


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / 'tests' / 'kingbase' / 'results'
SPECS = {
    'mysql': ('KINGBASE_MYSQL_PORT', 'template1', KingbaseMySQLDatabase, '`'),
    'oracle': ('KINGBASE_ORACLE_PORT', 'template1', KingbaseOracleDatabase, '"'),
    'sqlserver': ('KINGBASE_SQLSERVER_PORT', 'master', KingbaseSQLServerDatabase, '"'),
}
PROCEDURES = {
    'mysql': 'CREATE PROCEDURE kb_test_insert(IN p INT) BEGIN INSERT INTO kb_proc_rows(v) VALUES (p); END',
    'oracle': 'CREATE OR REPLACE PROCEDURE kb_test_insert(p IN NUMBER) AS BEGIN INSERT INTO kb_proc_rows(v) VALUES (p); END;',
    'sqlserver': 'CREATE PROCEDURE kb_test_insert @p INT AS BEGIN INSERT INTO kb_proc_rows(v) VALUES (@p); END;',
}
RESULT_PROCEDURES = {
    'mysql': 'CREATE PROCEDURE kb_test_results() BEGIN SELECT 1 AS first_value; SELECT 2 AS second_value; END',
    'oracle': 'CREATE OR REPLACE PROCEDURE kb_test_results AS c1 SYS_REFCURSOR; c2 SYS_REFCURSOR; BEGIN OPEN c1 FOR SELECT 1 AS first_value FROM dual; DBMS_SQL.RETURN_RESULT(c1); OPEN c2 FOR SELECT 2 AS second_value FROM dual; DBMS_SQL.RETURN_RESULT(c2); END;',
    'sqlserver': 'CREATE PROCEDURE kb_test_results AS BEGIN SELECT 1 AS first_value; SELECT 2 AS second_value; END;',
}


def exception_info(exc):
    # SQL is fixed in this script; never include connection parameters.
    return {'type': type(exc).__name__, 'message': str(exc).splitlines()[0][:160]}


def percentile(values, percent):
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int((len(ordered) - 1) * percent))] * 1000, 3)


def create_database(mode, port, admin_db, quote, driver):
    name = 'kb_extra_%s_%s' % (mode, uuid.uuid4().hex[:10])
    admin = driver.connect(host='/tmp', port=port, user='system', dbname=admin_db)
    admin.autocommit = True
    try:
        with admin.cursor() as cursor:
            cursor.execute('CREATE DATABASE %s%s%s' % (quote, name, quote))
    except BaseException:
        admin.close()
        raise
    admin.close()
    return name


def capability_checks(database, driver, port, dbname, mode):
    result = {}
    raw = driver.connect(host='/tmp', port=port, user='system', dbname=dbname)
    raw.autocommit = True
    try:
        with raw.cursor() as cursor:
            cursor.execute('SELECT 1 AS first_value; SELECT 2 AS second_value')
            result['multi_statement_visible_rows'] = [list(row) for row in cursor.fetchall()]
            try:
                advanced = cursor.nextset()
                result['nextset'] = {'status': 'available' if advanced else 'no_next_result',
                                     'returned': bool(advanced)}
            except Exception as exc:
                result['nextset'] = {'status': 'unsupported', 'error': exception_info(exc)}
            cursor.execute('SELECT 1')
            result['next_query_after_multi_statement'] = int(cursor.fetchone()[0]) == 1
    finally:
        raw.close()

    database.execute_sql('CREATE TABLE kb_proc_rows(v INTEGER)')
    database.execute_sql(PROCEDURES[mode])
    database.execute_sql('CALL kb_test_insert(%s)', (7,))
    result['peewee_execute_sql_call'] = [int(row[0]) for row in
                                         database.execute_sql('SELECT v FROM kb_proc_rows ORDER BY v').fetchall()]
    raw = driver.connect(host='/tmp', port=port, user='system', dbname=dbname)
    raw.autocommit = True
    try:
        with raw.cursor() as cursor:
            try:
                cursor.callproc('kb_test_insert', (8,))
                result['driver_callproc'] = {'status': 'available'}
            except Exception as exc:
                result['driver_callproc'] = {'status': 'unsupported_for_procedure',
                                             'error': exception_info(exc)}
    finally:
        raw.close()
    result['rows_after_callproc'] = [int(row[0]) for row in
                                     database.execute_sql('SELECT v FROM kb_proc_rows ORDER BY v').fetchall()]
    result['call_passed'] = (result['peewee_execute_sql_call'] == [7] and
                             result['rows_after_callproc'] == [7])
    raw = driver.connect(host='/tmp', port=port, user='system', dbname=dbname)
    raw.autocommit = True
    result_sets = {}
    try:
        with raw.cursor() as cursor:
            cursor.execute(RESULT_PROCEDURES[mode])
            result_sets['procedure_created'] = True
            cursor.execute('CALL kb_test_results()')
            result_sets['procedure_executed'] = True
            try:
                result_sets['visible_rows'] = [list(row) for row in cursor.fetchall()]
            except Exception as exc:
                result_sets['fetch_error'] = exception_info(exc)
            try:
                result_sets['nextset_returned'] = bool(cursor.nextset())
            except Exception as exc:
                result_sets['nextset_error'] = exception_info(exc)
    finally:
        raw.close()
    result['procedure_result_sets'] = result_sets
    return result


def benchmark(database, iterations):
    database.execute_sql('CREATE TABLE kb_workload(id INTEGER PRIMARY KEY, v INTEGER NOT NULL)')
    database.execute_sql('INSERT INTO kb_workload(id, v) VALUES (1, 0)')
    for _ in range(20):
        with database.atomic():
            database.execute_sql('UPDATE kb_workload SET v = v + 1 WHERE id = 1')
            database.execute_sql('SELECT v FROM kb_workload WHERE id = 1').fetchone()
    times = []
    for _ in range(iterations):
        start = time.perf_counter()
        with database.atomic():
            database.execute_sql('UPDATE kb_workload SET v = v + 1 WHERE id = 1')
            database.execute_sql('SELECT v FROM kb_workload WHERE id = 1').fetchone()
        times.append(time.perf_counter() - start)
    expected = 20 + iterations
    actual = int(database.execute_sql('SELECT v FROM kb_workload WHERE id = 1').fetchone()[0])
    return {
        'workload': 'one transaction: UPDATE one row, SELECT it, COMMIT',
        'warmup': 20, 'measured_iterations': iterations,
        'elapsed_seconds': round(sum(times), 3),
        'throughput_transactions_per_second': round(iterations / sum(times), 2),
        'latency_p50_ms': percentile(times, .50),
        'latency_p95_ms': percentile(times, .95),
        'latency_max_ms': round(max(times) * 1000, 3),
        'correct_final_value': actual == expected,
    }


def stress_worker(cls, port, dbname, row_id, deadline, delay):
    database = cls(dbname, host='/tmp', port=port, user='system')
    completed = 0
    errors = []
    try:
        database.connect()
        while time.monotonic() < deadline:
            try:
                with database.atomic():
                    database.execute_sql('UPDATE kb_workload SET v = v + 1 WHERE id = %s', (row_id,))
                    value = database.execute_sql('SELECT v FROM kb_workload WHERE id = %s',
                                                 (row_id,)).fetchone()[0]
                if int(value) != completed + 1:
                    raise AssertionError('Incorrect committed value')
                completed += 1
            except Exception as exc:
                errors.append(exception_info(exc))
                break
            time.sleep(delay)
    finally:
        if not database.is_closed():
            database.close()
    return completed, errors


def stress(database, cls, port, dbname, duration, workers, delay):
    for row_id in range(2, 2 + workers):
        database.execute_sql('INSERT INTO kb_workload(id, v) VALUES (%s, 0)', (row_id,))
    start = time.monotonic()
    deadline = start + duration
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(stress_worker, cls, port, dbname, row_id,
                                   deadline, delay) for row_id in range(2, 2 + workers)]
        outcomes = [future.result() for future in futures]
    elapsed = time.monotonic() - start
    counts = [count for count, _ in outcomes]
    errors = [error for _, failures in outcomes for error in failures]
    observed = [int(row[0]) for row in database.execute_sql(
        'SELECT v FROM kb_workload WHERE id >= 2 ORDER BY id').fetchall()]
    return {
        'workload': 'independent per-worker row: UPDATE, SELECT, COMMIT, sleep',
        'configured_seconds': duration, 'actual_seconds': round(elapsed, 3),
        'workers': workers, 'delay_seconds': delay,
        'completed_transactions': sum(counts),
        'throughput_transactions_per_second': round(sum(counts) / elapsed, 2),
        'errors': errors, 'correct_final_values': observed == counts,
        'max_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        'passed': not errors and observed == counts and elapsed >= duration,
    }


def run_mode(mode, args, driver):
    port_key, admin_db, cls, quote = SPECS[mode]
    port = int(os.environ[port_key])
    dbname = create_database(mode, port, admin_db, quote, driver)
    result = {'mode': mode, 'port': port, 'disposable_database': True, 'cleanup': False}
    database = cls(dbname, host='/tmp', port=port, user='system')
    try:
        database.connect()
        actual_mode = str(database.execute_sql('SHOW database_mode').fetchone()[0]).lower()
        if actual_mode != mode:
            raise RuntimeError('Wrong database mode')
        result['database_version'] = str(database.execute_sql('SELECT version()').fetchone()[0])
        result['capabilities'] = capability_checks(database, driver, port, dbname, mode)
        result['benchmark'] = benchmark(database, args.iterations)
        if args.duration:
            result['stress'] = stress(database, cls, port, dbname, args.duration,
                                      args.workers, args.delay)
    except Exception as exc:
        result['error'] = exception_info(exc)
    finally:
        if not database.is_closed():
            database.close()
        try:
            admin = driver.connect(host='/tmp', port=port, user='system', dbname=admin_db)
            admin.autocommit = True
            try:
                with admin.cursor() as cursor:
                    cursor.execute('DROP DATABASE %s%s%s' % (quote, dbname, quote))
                result['cleanup'] = True
            finally:
                admin.close()
        except Exception as exc:
            result['cleanup_error'] = exception_info(exc)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--modes', default='mysql,oracle,sqlserver')
    parser.add_argument('--duration', type=int, default=600,
                        help='sustained load seconds per mode; 0 skips it')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--delay', type=float, default=.1)
    parser.add_argument('--iterations', type=int, default=200)
    args = parser.parse_args()
    modes = args.modes.split(',')
    if set(modes) - set(SPECS) or not modes or args.duration < 0 or args.workers < 1 or args.iterations < 1:
        parser.error('invalid mode or workload settings')
    driver, _, _ = _load_kingbase_driver()
    folder = RESULTS / ('additional-%s-%s' %
                        (dt.datetime.now().strftime('%Y-%m-%d-%H%M%S'), uuid.uuid4().hex[:6]))
    folder.mkdir(parents=True)
    output = {'date': dt.datetime.now().isoformat(), 'python': platform.python_version(),
              'driver': driver.__version__, 'settings': vars(args), 'results': {}}
    for mode in modes:
        print('START', mode, flush=True)
        output['results'][mode] = run_mode(mode, args, driver)
        (folder / 'result.json').write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
        item = output['results'][mode]
        print('END', mode, 'call=', item.get('capabilities', {}).get('call_passed'),
              'nextset=', item.get('capabilities', {}).get('nextset', {}).get('status'),
              'benchmark=', item.get('benchmark', {}).get('correct_final_value'),
              'stress=', item.get('stress', {}).get('passed'),
              'cleanup=', item.get('cleanup'), 'error=', item.get('error'), flush=True)
    print('RESULTS', folder, flush=True)
    return 0 if all(r.get('cleanup') and r.get('capabilities', {}).get('call_passed')
                    and r.get('benchmark', {}).get('correct_final_value')
                    and (not args.duration or r.get('stress', {}).get('passed'))
                    for r in output['results'].values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
