"""TOOL-05 reference implementation: live MySQL order-candidate provider.

Developer B (Jenn Fang) owns the structured lookup (team plan v0.5, task 5); this
module is a reviewed reference implementation she can adopt, own and extend.
It implements the injectable provider contract recorded in
docs/03-Handoffs/John_2026-11-17-complaint-session-api.md ("B -> C structured-
provider integration") and TOOL-05 in docs/02-Design/api-catalog_v0.9.1.md.

Contract summary:
- `resolve(text)`: extract order references from the complaint text and return
  read-only candidates from the seeded instructor `orders` table.
- `revalidate(version, received_date, identity)`: recheck one saved selection
  against the current published source fingerprint and the ORIGINAL complaint
  context; the API turns a mismatch into 409 SOURCE_CHANGED.
- Failures raise; they must never become a successful empty search. The API
  maps provider exceptions to 503 DEPENDENCY_UNAVAILABLE.

Honest limits (documented, not hidden):
- Fresh lookups default to today in Singapore. The API applies a valid pasted
  email Date header as the eligibility cutoff and retains it for revalidation.
  A pasted date is user-supplied, not independently authenticated.
- The provider returns customer and valid postal values to the server; phone
  stays in MySQL. Address is used only to derive the public operations zone;
  candidates expose only a masked postal sector.
- Contact/case-log cross references (TOOL-05 contact_context) are not used as
  automatic matches; that evidence stays out until B reviews it.
- `case_customer(order_id)` reads only the complaint-record customer for one
  order number (identity confirmation); `corporate_history(account, month)`
  counts logged complaints for a business account (client Q16/Q17). Neither
  returns free text to the API response.

Configuration (all optional; environment overrides the project-root .env):
    CAPSTONE_DB_HOST (127.0.0.1), CAPSTONE_DB_PORT (3306),
    CAPSTONE_DB_USER (root), CAPSTONE_DB_PASSWORD (capstone),
    CAPSTONE_DB_NAME (merlion_express)

Requires `mysql-connector-python` (in backend/api_service/requirements.txt).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from backend.unstructured.llm import read_dotenv
from .service import order_references

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
REPORT_ZONE = ZoneInfo('Asia/Singapore')
MAX_CANDIDATES = 50  # validate_source rejects more than 50; fail honestly instead.
ORDER_COLUMNS = 'system_version, order_id, order_date, promised_date, status, customer_name, postal_code, delivery_address'


class SqlProviderError(RuntimeError):
    """Live lookup failure. Any exception from the provider becomes a 503."""


def _config():
    # Match server-side model settings: this checkout only, with exported values
    # taking precedence (including an explicitly empty local MySQL password).
    values = read_dotenv(Path(__file__).resolve().parents[2] / '.env')
    def pick(name, default):
        return os.environ.get(name, values.get(name, default))

    return {
        'host': pick('CAPSTONE_DB_HOST', '127.0.0.1'),
        'port': int(pick('CAPSTONE_DB_PORT', '3306')),
        'user': pick('CAPSTONE_DB_USER', 'root'),
        'password': pick('CAPSTONE_DB_PASSWORD', 'capstone'),
        'database': pick('CAPSTONE_DB_NAME', 'merlion_express'),
    }


def readiness_issue(exc):
    """Translate driver error codes into fixed, credential-free diagnostics."""
    messages = {
        1045: 'MySQL authentication failed; set CAPSTONE_DB_USER and CAPSTONE_DB_PASSWORD in the project .env or environment.',
        1044: 'MySQL database access denied; check grants for CAPSTONE_DB_USER.',
        1049: 'MySQL database missing; check CAPSTONE_DB_NAME and database/createdb_seed_sql_data.md.',
        1146: 'MySQL source table missing; follow database/createdb_seed_sql_data.md.',
        1054: 'MySQL orders schema is incompatible; check the seeded source columns.',
        1142: 'MySQL SELECT access denied; check read grants for CAPSTONE_DB_USER.',
        2003: 'MySQL connection failed; check CAPSTONE_DB_HOST and CAPSTONE_DB_PORT.',
    }
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if getattr(exc, 'errno', None) in messages:
            return messages[exc.errno]
        exc = exc.__cause__
    return 'Seeded orders are unavailable; check database configuration, schema and seed data.'


def _connect():
    # Imported lazily so the API service imports cleanly without the driver.
    import mysql.connector

    config = _config()
    try:
        return mysql.connector.connect(
            host=config['host'], port=config['port'], user=config['user'],
            password=config['password'], database=config['database'],
            connection_timeout=3, charset='utf8mb4',
        )
    except Exception as exc:  # credentials, network, server down
        # [guard] the driver's error text never escapes: callers see the fixed message.
        raise SqlProviderError('orders lookup could not connect to MySQL') from exc


class MySqlProvider:
    """Live structured provider over the seeded instructor `orders` table."""

    available = True

    def __init__(self, connection_factory=_connect, today=None):
        self._connection_factory = connection_factory
        # [tz] "today" for eligibility is the Singapore calendar date.
        self._today = today or (lambda: datetime.now(REPORT_ZONE).date())

    def check_ready(self):
        """Verify read access, required columns and at least one seeded order."""
        # [integrity] readiness checks the same fingerprint the reads use, so a
        # table that passes here is the table the API publishes.
        # [bound] LIMIT 1 probe: structure check, never a data sweep.
        try:
            with self._cursor() as cursor:
                self._fingerprint(cursor)
                cursor.execute(
                    f'SELECT {ORDER_COLUMNS} FROM orders LIMIT 1')
                if cursor.fetchone() is None:
                    raise SqlProviderError('orders table has no seeded rows')
        except Exception as exc:
            raise SqlProviderError('seeded orders are unavailable') from exc

    # -- provider contract -------------------------------------------------
    def resolve(self, text):
        """Return the provider result shape for the order references in text."""
        # [rule] client Q12: only an explicit V1-/V2- prefix names the system; every
        # reference carries its own version hint set (bare, #N and ORDN offer both).
        refs = order_references(text)
        numbers = list(refs)
        with self._cursor() as cursor:
            version = self._fingerprint(cursor)
            rows = []
            for number in numbers:
                rows.extend(self._query(cursor, int(number), refs[number]))
        candidates = [self._candidate(row) for row in rows]
        # [bound] at most MAX_CANDIDATES candidates per lookup; more is a data defect.
        if len(candidates) > MAX_CANDIDATES:
            raise SqlProviderError('orders lookup exceeded the candidate limit')
        # [honest] no matching row is a genuine not_found, never an error.
        status = 'found' if candidates else 'not_found'
        # [cite] every candidate carries its own SQL lineage citation (see _candidate).
        return self._result(status, candidates, version)

    def revalidate(self, saved_version, received_date, identity):
        """Recheck one saved identity; echo the saved received_date unchanged."""
        # [integrity] revalidation re-reads the live fingerprint and row so a saved
        # selection is re-verified against the same published data; the complaint
        # date is echoed unchanged, never re-derived (issue #44 date cutoff).
        try:
            number = int(identity['order_id'])
            versions = [str(identity['system_version'])]
        except (KeyError, TypeError, ValueError) as exc:
            raise SqlProviderError('invalid revalidation identity') from exc
        with self._cursor() as cursor:
            version = self._fingerprint(cursor)
            rows = self._query(cursor, number, versions)
        return self._result('found' if rows else 'not_found',
                            [self._candidate(row) for row in rows],
                            version, received_date)

    def case_customer(self, number):
        """Return the distinct complaint-record customers logged for one order number.

        The names stay inside the API; the caller only compares them with the
        verified order customer and asks the user when they disagree.
        """
        # [guard] customer names are compared inside the API and never returned,
        # stored or logged (issue #45 identity check).
        if type(number) is not int or number <= 0:
            raise SqlProviderError('invalid case-log identity')
        with self._cursor() as cursor:
            cursor.execute(
                "SELECT CAST(raw_values AS CHAR) FROM raw_case_log"
                " WHERE JSON_UNQUOTE(JSON_EXTRACT(raw_values, '$.\"Order Ref\".value')) = %s",
                (str(number),),
            )
            rows = cursor.fetchall()
        names = set()
        for row in rows:
            try:
                entry = json.loads(row[0]).get('Customer')
            except (ValueError, TypeError, IndexError):
                continue
            value = entry.get('value') if isinstance(entry, dict) else None
            if isinstance(value, str) and value.strip():
                names.add(' '.join(value.split()))
        if not names:
            return {'status': 'not_found', 'customers': []}
        return {'status': 'found', 'customers': sorted(names)}

    def case_resolution(self, number):
        """Return the client's logged complaint handling for one order number.

        The client's staff may have resolved a case differently from the guide's
        rule; the API shows that disagreement instead of hiding it (issue #46).
        Case numbers, categories and resolutions are not personal data.
        """
        # [honest] raw rows that cannot be parsed or carry no resolution are skipped,
        # never invented.
        if type(number) is not int or number <= 0:
            raise SqlProviderError('invalid case-log identity')
        with self._cursor() as cursor:
            cursor.execute(
                "SELECT CAST(raw_values AS CHAR) FROM raw_case_log"
                " WHERE JSON_UNQUOTE(JSON_EXTRACT(raw_values, '$.\"Order Ref\".value')) = %s"
                " ORDER BY raw_case_id",
                (str(number),),
            )
            rows = cursor.fetchall()

        def value(data, key):
            entry = data.get(key)
            raw = entry.get('value') if isinstance(entry, dict) else None
            text = str(raw).strip() if isinstance(raw, (str, int, float)) and str(raw).strip() else None
            if not text or text.lower() == 'null':
                return None
            return text

        cases = []
        for row in rows:
            try:
                data = json.loads(row[0])
            except (ValueError, TypeError, IndexError):
                continue
            case_no, resolution = value(data, 'Case No'), value(data, 'Resolution')
            if not resolution:
                continue
            opened = value(data, 'Date Opened')
            cases.append({'case_no': case_no or 'unnumbered', 'category': value(data, 'Category'),
                          'resolution': resolution,
                          'opened_on': opened[:10] if opened and re.match(r'^\d{4}-\d{2}-\d{2}', opened) else None,
                          # [cite] each logged case cites its own raw_case_log row, so the
                          # logged handling can be opened next to the guide's rule (issue #46).
                          'citation': {'type': 'sql', 'source_id': 'sql:raw_case_log',
                                       'ref': 'merlion_express.raw_case_log',
                                       'locator': f'case:{case_no}' if case_no else 'raw_case_log',
                                       'record_key': {'case_no': case_no}}})
        if not cases:
            return {'status': 'not_found', 'cases': []}
        return {'status': 'found', 'cases': cases}

    def corporate_history(self, account, month):
        """Count one account's logged complaints in a calendar month (client Q16/Q17)."""
        # [guard] strict input shapes: the account and month come from user free text.
        if not re.fullmatch(r'MERL-C-\d{4}', account, re.I) or not re.fullmatch(r'\d{4}-\d{2}', month):
            raise SqlProviderError('invalid corporate history request')
        try:
            start = date.fromisoformat(month + '-01')
        except ValueError as exc:
            raise SqlProviderError('invalid corporate history request') from exc
        next_month = date(start.year + (start.month == 12), 1 if start.month == 12 else start.month + 1, 1)
        # [rule] client Q16: "three complaints in a month" counts by calendar month.
        with self._cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM clean_cases
                WHERE opened_on >= %s AND opened_on < %s
                  AND UPPER(JSON_UNQUOTE(JSON_EXTRACT(review_flags, '$.corporate_account'))) = %s
                """,
                (start, next_month, account.upper()),
            )
            count = int(cursor.fetchone()[0])
        identity = {'account': account.upper(), 'month': month}
        result = {'status': 'found' if count else 'not_found', **identity, 'count': count}
        if count:
            # [cite] the count cites the clean_cases range it came from.
            result['citation'] = {'type': 'sql', 'source_id': 'sql:clean_cases',
                                  'ref': 'merlion_express.clean_cases',
                                  'locator': f"corporate:{account.upper()}:{month}",
                                  'record_key': identity}
        return result

    def delivery_history(self, system_version, order_id):
        """Read latest delivery and stable driver evidence for one composite identity."""
        # [guard] strict composite identity: free text never reaches SQL.
        if system_version not in ('v1', 'v2') or type(order_id) is not int or order_id <= 0:
            raise SqlProviderError('invalid delivery identity')

        identity = {'system_version': system_version, 'order_id': order_id}
        with self._cursor() as cursor:
            # [rule] client Q04: the export carries only the latest attempt; earlier
            # ones are unavailable anywhere, so this is the whole history.
            cursor.execute(
                """
                SELECT delivered_time, outcome, was_late, remarks, driver_id
                FROM deliveries
                WHERE system_version = %s AND order_id = %s
                ORDER BY delivered_time DESC, delivery_id DESC
                LIMIT 1
                """,
                (system_version, order_id),
            )
            row = cursor.fetchone()
            if row is None:
                # [honest] no delivery row is a genuine not_found; the API renders
                # it as its own evidence card, never as failure.
                return {
                    'status': 'not_found',
                    'delivery': None,
                    'driver': None,
                    'citations': [],
                }

            delivered_time, outcome, was_late, remarks, driver_id = row
            delivery = {
                'delivered_time': (
                    delivered_time.isoformat()
                    if hasattr(delivered_time, 'isoformat')
                    else str(delivered_time)
                ) if delivered_time is not None else None,
                'outcome': outcome,
                'was_late': bool(was_late) if was_late is not None else None,
                'remarks': remarks,
            }
            # [cite] the delivery row and (when present) the driver row each cite
            # their own SQL source, so the card's facts are checkable.
            citations = [{
                'source_id': 'sql:deliveries',
                'type': 'sql',
                'ref': 'merlion_express.deliveries',
                'locator': 'system_version/order_id/latest',
                'record_key': identity,
            }]

            driver = None
            if driver_id is not None:
                # [integrity] the driver is read by stable driver_id, not by name.
                cursor.execute(
                    """
                    SELECT driver_code
                    FROM drivers
                    WHERE driver_id = %s
                    """,
                    (driver_id,),
                )
                driver_row = cursor.fetchone()
                if driver_row is not None:
                    driver_code = driver_row[0]
                    driver = {
                        'driver_id': int(driver_id),
                        'driver_code': driver_code,
                    }
                    citations.append({
                        'source_id': 'sql:drivers',
                        'type': 'sql',
                        'ref': 'merlion_express.drivers',
                        'locator': 'driver_id',
                        'record_key': {'driver_id': int(driver_id)},
                    })
                else:
                    driver = {'driver_id': int(driver_id), 'driver_code': None}

            return {
                'status': 'found',
                'delivery': delivery,
                'driver': driver,
                'citations': citations,
            }

    def order_evidence(self, system_version, order_id):
        """Read zone, delivery and stable driver evidence for an order."""
        # [guard] strict composite identity: free text never reaches SQL.
        if system_version not in ('v1', 'v2') or type(order_id) is not int or order_id <= 0:
            raise SqlProviderError('invalid order evidence identity')

        identity = {'system_version': system_version, 'order_id': order_id}
        with self._cursor() as cursor:
            cursor.execute(
                """
                SELECT o.delivery_address, o.postal_code,
                       d.delivered_time, d.driver_id,
                       dr.driver_code
                FROM orders o
                LEFT JOIN deliveries d
                  ON d.system_version=o.system_version
                 AND d.order_id=o.order_id
                LEFT JOIN drivers dr ON dr.driver_id=d.driver_id
                WHERE o.system_version=%s AND o.order_id=%s
                ORDER BY d.delivered_time DESC, d.delivery_id DESC
                LIMIT 1
                """,
                (system_version, order_id),
            )
            row = cursor.fetchone()

        if row is None:
            # [honest] no order row is a genuine not_found for the evidence lookup.
            return {
                'status': 'not_found',
                'zone': None,
                'driver_code': None,
                'citations': [],
            }

        address, postal_code, delivered_time, driver_id, driver_code = row
        # [rule] client Q03/Q26: the ops zone comes from the delivery-address town
        # via the reviewed mapping; an unresolvable town stays unresolved honestly.
        zone = None
        zone_status = 'missing_address'
        if isinstance(address, str):
            from database.populate_clean_zones import zone_from_address
            zone = zone_from_address(address)
            zone_status = 'resolved_address_town' if zone else 'unknown_address_town'

        # [cite] one citation per source actually read: orders row, latest delivery
        # row, driver row — the caller can check each fact against its table.
        citations = [{
            'source_id': 'sql:orders',
            'type': 'sql',
            'ref': 'merlion_express.orders',
            'locator': 'system_version/order_id',
            'record_key': identity,
        }]
        if delivered_time is not None or driver_id is not None:
            citations.append({
                'source_id': 'sql:deliveries',
                'type': 'sql',
                'ref': 'merlion_express.deliveries',
                'locator': 'system_version/order_id/latest',
                'record_key': identity,
            })
        if driver_code is not None:
            citations.append({
                'source_id': 'sql:drivers',
                'type': 'sql',
                'ref': 'merlion_express.drivers',
                'locator': 'driver_id',
                'record_key': {'driver_id': int(driver_id)},
            })

        return {
            'status': 'found',
            'zone': zone,
            'zone_status': zone_status,
            'postal_code': postal_code,
            'driver_id': int(driver_id) if driver_id is not None else None,
            'driver_code': driver_code,
            'delivered_time': (
                delivered_time.isoformat()
                if hasattr(delivered_time, 'isoformat')
                else str(delivered_time)
            ) if delivered_time is not None else None,
            'citations': citations,
        }

    def rate_inputs(self, system_version, order_id):
        """Read the composite order and latest exported time without returning its address."""
        # [guard] strict composite identity: free text never reaches SQL.
        if system_version not in ('v1', 'v2') or type(order_id) is not int or order_id <= 0:
            raise SqlProviderError('invalid rate identity')
        from database.populate_clean_zones import zone_from_address

        with self._cursor() as cursor:
            cursor.execute(
                """
                SELECT o.order_date, o.parcel_weight_kg, o.cod_amount, o.delivery_address,
                       (SELECT d.delivered_time FROM deliveries d
                        WHERE d.system_version = o.system_version AND d.order_id = o.order_id
                        ORDER BY d.delivered_time DESC, d.delivery_id DESC LIMIT 1)
                FROM orders o
                WHERE o.system_version = %s AND o.order_id = %s
                LIMIT 2
                """,
                (system_version, order_id),
            )
            rows = cursor.fetchall()
        # [integrity] exactly one row is expected; zero means not on file, more
        # would be a composite-identity data defect.
        if len(rows) != 1:
            return None
        order_date, weight_kg, expected_cod, address, delivered_time = rows[0]
        zone = zone_from_address(address)
        # [rule] client Q19: CBD means Raffles Place / Marina / Cecil Street / Shenton Way / Tanjong Pagar — by address.
        # [guard] the delivery address itself is consumed here and never returned.
        in_cbd = None
        if isinstance(address, str) and address.strip():
            normalized = ' '.join(address.upper().split())
            in_cbd = bool(re.search(r'\b(?:RAFFLES PLACE|MARINA|CECIL STREET|SHENTON WAY|TANJONG PAGAR)\b', normalized))
            if re.search(r'\b(?:SENTOSA|JURONG ISLAND)\b', normalized):
                zone = 'Sentosa / Jurong Island'
        return {
            'identity': {'system_version': system_version, 'order_id': order_id},
            'order_date': order_date,
            'weight_kg': weight_kg,
            'expected_cod': expected_cod,
            'price_zone': zone,
            'in_cbd': in_cbd,
            'delivered_time': delivered_time,
        }

    # -- internals ----------------------------------------------------------
    def _cursor(self):
        try:
            connection = self._connection_factory()
        except SqlProviderError:
            raise
        except Exception as exc:
            raise SqlProviderError('orders lookup could not connect to MySQL') from exc
        return _CursorScope(connection)

    def _fingerprint(self, cursor):
        """Cheap deterministic snapshot identity of the published orders data."""
        # [integrity] every read publishes this source_version; revalidation compares
        # against it so a changed table invalidates saved evidence.
        cursor.execute(
            "SELECT COUNT(*), COALESCE(SUM(CRC32(CONCAT_WS('|', system_version,"
            " order_id, IFNULL(order_date, ''), IFNULL(promised_date, ''),"
            " IFNULL(status, '')))), 0) FROM orders")
        count, crc = cursor.fetchone()
        digest = hashlib.sha256(f'{int(count)}:{crc}'.encode()).hexdigest()[:16]
        return f'orders-{digest}'

    def _query(self, cursor, number, versions):
        if versions == ['v1', 'v2']:
            cursor.execute(
                f'SELECT {ORDER_COLUMNS} FROM orders WHERE order_id = %s ORDER BY system_version', (number,))
        else:
            placeholders = ', '.join(['%s'] * len(versions))
            cursor.execute(
                f'SELECT {ORDER_COLUMNS} FROM orders WHERE order_id = %s AND system_version IN ({placeholders})'
                ' ORDER BY system_version', (number, *versions))
        rows = cursor.fetchall()
        seen = set()
        for row in rows:
            key = (row[0], int(row[1]))
            if key in seen:
                # [integrity] Numbering restarted on the v2 migration; the composite pair is
                # unique in the supplied dump. A duplicate is a data defect.
                raise SqlProviderError(f'duplicate order identity {key[0]}:{key[1]}')
            seen.add(key)
        return rows

    def _candidate(self, row):
        system_version, order_id, order_date, promised_date, status, customer_name, postal_code, address = row
        # [guard] Reuse the reviewed town mapping; never return the source address.
        from database.populate_clean_zones import zone_from_address
        identity = {'system_version': system_version, 'order_id': int(order_id)}
        # [guard] Keep SQL values for verified order display; the API masks candidate postal codes.
        return {
            **identity,
            'created': order_date.isoformat() if hasattr(order_date, 'isoformat') else str(order_date),
            'promised_date': (promised_date.isoformat() if hasattr(promised_date, 'isoformat') else str(promised_date)) if promised_date is not None else None,
            'status': status,
            'zone': zone_from_address(address),
            'customer': customer_name if isinstance(customer_name, str) and customer_name.strip() else None,
            'postal_code': postal_code if isinstance(postal_code, str) and len(postal_code) == 6 and postal_code.isascii() and postal_code.isdigit() else None,
            # [cite] per-candidate SQL lineage: the composite record_key points at the
            # exact orders row behind the candidate.
            'citation': {
                'type': 'sql',
                'source_id': 'sql:orders',
                'ref': 'merlion_express.orders',
                'locator': 'order:row',
                'record_key': identity,
            },
        }

    def _result(self, status, candidates, version=None, received_date=None):
        return {
            'status': status,
            'source_version': version or '',
            # [tz] fresh lookups default to today in Singapore unless the API supplies the complaint date.
            'received_date': received_date or self._today().isoformat(),
            'candidates': candidates,
        }


class _CursorScope:
    """Open a connection/cursor pair; close both on exit."""

    def __init__(self, connection):
        self._connection = connection
        self._cursor = connection.cursor()

    def __enter__(self):
        return self._cursor

    def __exit__(self, *_):
        try:
            self._cursor.close()
        finally:
            self._connection.close()
        return False
