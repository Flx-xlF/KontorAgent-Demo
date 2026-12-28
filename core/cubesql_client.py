"""Pure-Python native binary TCP client for cubeSQL Server (SQLS protocol v4).

Zero external dependencies (100% Python 3 stdlib). Supports clear-text SHA-1
challenge-response authentication, zlib-compressed cursors, rowid stripping,
and transactional parent/child inserts. Never opens .sdb files directly via SQLite.
"""

from __future__ import annotations

import hashlib
import os
import socket
import struct
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import zlib


DEFAULT_CUBESQL_HOST = "127.0.0.1"
DEFAULT_CUBESQL_PORT = 4430
DEFAULT_CUBESQL_DATABASE = "demo_business.sdb"
DEFAULT_CUBESQL_TIMEOUT = 12

PROTOCOL_SIGNATURE = b"SQLS"
PROTOCOL_VERSION = 4
HEADER_SIZE = 32

CMD_CONNECT = 1
CMD_SELECT = 2
CMD_EXECUTE = 3
CMD_CLOSE = 7
CMD_CHUNK = 9
CMD_ENDCHUNK = 10

SEL_NONE = 0
SEL_CLEAR_CONNECT_PHASE1 = 20
SEL_CLEAR_CONNECT_PHASE2 = 21
SEL_CHUNK_OK = 25

FLAG_CLIENT_COMPRESSION = 0x01
FLAG_SERVER_ROWID = 0x04
FLAG_SERVER_COMPRESSED = 0x08
FLAG_SERVER_PARTIAL = 0x20
FLAG_SERVER_TABLE_NAME = 0x80

END_CHUNK_CODE = 777

TYPE_NONE = 0
TYPE_INTEGER = 1
TYPE_FLOAT = 2
TYPE_TEXT = 3
TYPE_BLOB = 4
TYPE_BOOLEAN = 5
TYPE_DATE = 6
TYPE_TIME = 7
TYPE_TIMESTAMP = 8
TYPE_CURRENCY = 9

ENCRYPTION_MODES = {
    "none": 0,
    "aes128": 2,
    "aes192": 3,
    "aes256": 4,
    "ssl": 8,
    "ssl_aes128": 10,
    "ssl_aes192": 11,
    "ssl_aes256": 12,
}


class CubeSQLError(Exception):
    """Raised on cubeSQL connection, protocol, locking (7020), or SQL errors."""


def _pack_header(
    packet_size: int,
    num_fields: int,
    command: int,
    selector: int = SEL_NONE,
    timeout: int = DEFAULT_CUBESQL_TIMEOUT,
) -> bytes:
    return struct.pack(
        ">4sIBBBBBBBBIIIHH",
        PROTOCOL_SIGNATURE,
        packet_size,
        command,
        selector,
        FLAG_CLIENT_COMPRESSION,
        0,
        0,
        0,
        PROTOCOL_VERSION,
        0,
        num_fields,
        0,
        timeout,
        0,
        0,
    )


def _unpack_header(raw: bytes) -> Dict[str, Any]:
    if len(raw) != HEADER_SIZE:
        raise CubeSQLError(
            f"Expected {HEADER_SIZE}-byte cubeSQL header, got {len(raw)} bytes."
        )
    sig, pkt_size, err_code, flag1, enc_pkt, exp_size, rows, cols, nfields, r1, r2 = (
        struct.unpack(">4sIHBBIIIIHH", raw)
    )
    if sig != PROTOCOL_SIGNATURE:
        raise CubeSQLError(f"Invalid cubeSQL protocol signature: {sig!r}")
    return {
        "packet_size": pkt_size,
        "error_code": err_code,
        "flag1": flag1,
        "encrypted_packet": enc_pkt,
        "expanded_size": exp_size,
        "rows": rows,
        "cols": cols,
        "num_fields": nfields,
        "reserved1": r1,
        "reserved2": r2,
    }


def _decode_field(raw: bytes, col_type: int) -> Any:
    if col_type == TYPE_BLOB:
        return raw
    text = raw.decode("utf-8", errors="replace")
    if col_type == TYPE_INTEGER:
        try:
            return int(text)
        except ValueError:
            return text
    if col_type in (TYPE_FLOAT, TYPE_CURRENCY):
        try:
            return float(text)
        except ValueError:
            return text
    if col_type == TYPE_BOOLEAN:
        low = text.strip().lower()
        if low in {"1", "true", "t", "yes"}:
            return True
        if low in {"0", "false", "f", "no"}:
            return False
        return bool(text)
    return text


class CubeSQLClient:
    """Native binary TCP client for cubeSQL Server (protocol v4)."""

    def __init__(
        self,
        host: str = DEFAULT_CUBESQL_HOST,
        port: int = DEFAULT_CUBESQL_PORT,
        username: str = "",
        password: str = "",
        database: Optional[str] = None,
        timeout: int = DEFAULT_CUBESQL_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.username = username
        self.password = password
        self.database = database
        self.timeout = int(timeout)
        self._sock: Optional[socket.socket] = None

    def __enter__(self) -> "CubeSQLClient":
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def _recv_exact(self, nbytes: int) -> bytes:
        assert self._sock is not None
        chunks: List[bytes] = []
        remaining = nbytes
        while remaining > 0:
            try:
                chunk = self._sock.recv(remaining)
            except socket.timeout as exc:
                raise CubeSQLError(
                    f"Timed out waiting for cubeSQL response ({self.timeout}s): {exc}"
                ) from exc
            except OSError as exc:
                raise CubeSQLError(f"Socket error receiving from cubeSQL: {exc}") from exc
            if not chunk:
                raise CubeSQLError("Connection closed unexpectedly by cubeSQL server.")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _read_packet(
        self,
        expected_size: Optional[int] = None,
        expected_fields: Optional[int] = None,
    ) -> Tuple[Dict[str, Any], bytes, bool]:
        hdr = _unpack_header(self._recv_exact(HEADER_SIZE))
        is_end_chunk = hdr["error_code"] == END_CHUNK_CODE
        err = 0 if is_end_chunk else hdr["error_code"]
        if err:
            err_payload = self._recv_exact(hdr["packet_size"]) if hdr["packet_size"] > 0 else b""
            msg = err_payload.rstrip(b"\x00").decode("utf-8", errors="replace")
            raise CubeSQLError(f"cubeSQL error {err}: {msg}")
        if is_end_chunk:
            return hdr, b"", True

        if expected_size is not None and hdr["packet_size"] != expected_size:
            raise CubeSQLError(
                f"Unexpected packet size {hdr['packet_size']} (expected {expected_size})."
            )
        if expected_fields is not None and hdr["num_fields"] != expected_fields:
            raise CubeSQLError(
                f"Unexpected field count {hdr['num_fields']} (expected {expected_fields})."
            )

        payload = self._recv_exact(hdr["packet_size"]) if hdr["packet_size"] > 0 else b""
        if hdr["encrypted_packet"] != 0:
            raise CubeSQLError(
                "Encrypted cubeSQL packet received; configure native TLS/dylib transport for encrypted mode."
            )
        if hdr["flag1"] & FLAG_SERVER_COMPRESSED:
            payload = zlib.decompress(payload)
        return hdr, payload, False

    def _send_statement(self, command: int, sql: str) -> None:
        assert self._sock is not None
        sql_bytes = sql.encode("utf-8") + b"\x00"
        packet_size = 4 + len(sql_bytes)
        header = _pack_header(packet_size, 1, command, SEL_NONE, self.timeout)
        try:
            self._sock.sendall(header + struct.pack(">I", len(sql_bytes)) + sql_bytes)
        except socket.timeout as exc:
            raise CubeSQLError(
                f"Timed out sending SQL statement to cubeSQL ({self.timeout}s): {exc}"
            ) from exc
        except OSError as exc:
            raise CubeSQLError(f"Socket error sending SQL statement to cubeSQL: {exc}") from exc

    def _connect_once(self) -> None:
        """Open one TCP socket, run SHA-1 challenge-response auth, and select database."""
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            sock.settimeout(self.timeout)
        except OSError as exc:
            raise CubeSQLError(
                f"Could not connect to cubeSQL server at {self.host}:{self.port}: {exc}"
            ) from exc
        self._sock = sock

        try:
            user_hash = (
                hashlib.sha1(self.username.encode("utf-8")).hexdigest().encode("ascii") + b"\x00"
            )
            hdr1 = _pack_header(
                4 + len(user_hash), 1, CMD_CONNECT, SEL_CLEAR_CONNECT_PHASE1, self.timeout
            )
            self._sock.sendall(hdr1 + struct.pack(">I", len(user_hash)) + user_hash)

            _, randpool, _ = self._read_packet(expected_size=20, expected_fields=1)
            pw_inner = hashlib.sha1(
                hashlib.sha1(self.password.encode("utf-8")).digest()
            ).digest()
            pw_hash = hashlib.sha1(randpool + pw_inner).digest()
            hdr2 = _pack_header(
                4 + len(pw_hash), 1, CMD_CONNECT, SEL_CLEAR_CONNECT_PHASE2, self.timeout
            )
            self._sock.sendall(hdr2 + struct.pack(">I", len(pw_hash)) + pw_hash)
            self._read_packet(expected_size=0, expected_fields=0)

            if self.database:
                escaped = self.database.replace('"', '""')
                self.execute(f'USE DATABASE "{escaped}";')
        except Exception:
            self.close()
            raise

    def connect(self) -> None:
        """Open TCP connection with short backoff retries on error 7020."""
        delays = (0.25, 0.5)
        for attempt in range(len(delays) + 1):
            try:
                self._connect_once()
                return
            except CubeSQLError as exc:
                if "error 7020" in str(exc) and attempt < len(delays):
                    time.sleep(delays[attempt])
                    continue
                raise

    def execute(self, sql: str) -> None:
        """Execute a non-query SQL statement on cubeSQL."""
        if self._sock is None:
            raise CubeSQLError("Not connected to cubeSQL server.")
        self._send_statement(CMD_EXECUTE, sql)
        self._read_packet()

    def select(self, sql: str) -> Tuple[List[str], List[Dict[str, Any]]]:
        """Run a SELECT / SHOW / PRAGMA query and return (columns, rows)."""
        if self._sock is None:
            raise CubeSQLError("Not connected to cubeSQL server.")
        self._send_statement(CMD_SELECT, sql)

        server_types: List[int] = []
        col_names: List[str] = []
        all_rows: List[Dict[str, Any]] = []
        has_rowid = False

        hdr, payload, is_end = self._read_packet()
        if is_end:
            return [], []

        while True:
            chunk_rows, has_rowid = self._parse_cursor_packet(
                hdr, payload, server_types, col_names, has_rowid
            )
            all_rows.extend(chunk_rows)
            if not (hdr["flag1"] & FLAG_SERVER_PARTIAL):
                break
            ack_hdr = _pack_header(0, 0, CMD_CHUNK, SEL_CHUNK_OK, self.timeout)
            self._sock.sendall(ack_hdr)
            hdr, payload, is_end = self._read_packet()
            if is_end:
                break

        visible_cols = col_names[1:] if has_rowid else col_names
        return visible_cols, all_rows

    def _parse_cursor_packet(
        self,
        hdr: Dict[str, Any],
        payload: bytes,
        server_types: List[int],
        col_names: List[str],
        has_rowid: bool,
    ) -> Tuple[List[Dict[str, Any]], bool]:
        nrows = hdr["rows"]
        ncols = hdr["cols"]
        if ncols == 0:
            return [], has_rowid

        first_packet = len(server_types) == 0
        if first_packet:
            has_rowid = bool(hdr["flag1"] & FLAG_SERVER_ROWID)
            has_tables = bool(hdr["flag1"] & FLAG_SERVER_TABLE_NAME)
            for idx in range(ncols):
                col_type = struct.unpack(">I", payload[idx * 4 : (idx + 1) * 4])[0]
                server_types.append(col_type)

            sizes_offset = ncols * 4
            names_offset = sizes_offset + (nrows * ncols * 4)
            cursor = names_offset
            for _ in range(ncols):
                nul = payload.index(0, cursor)
                col_names.append(payload[cursor:nul].decode("utf-8", errors="replace"))
                cursor = nul + 1
            if has_tables:
                for _ in range(ncols):
                    nul = payload.index(0, cursor)
                    cursor = nul + 1
            data_offset = cursor
        else:
            sizes_offset = 0
            data_offset = nrows * ncols * 4

        cell_count = nrows * ncols
        sizes: List[int] = [
            struct.unpack(">i", payload[sizes_offset + i * 4 : sizes_offset + (i + 1) * 4])[0]
            for i in range(cell_count)
        ]

        rows_out: List[Dict[str, Any]] = []
        cursor = data_offset
        cell_idx = 0
        for _ in range(nrows):
            row_dict: Dict[str, Any] = {}
            for col_idx in range(ncols):
                size = sizes[cell_idx]
                cell_idx += 1
                if size == -1:
                    val: Any = None
                else:
                    raw = payload[cursor : cursor + size]
                    cursor += size
                    val = _decode_field(raw, server_types[col_idx])
                if not (has_rowid and col_idx == 0):
                    row_dict[col_names[col_idx]] = val
            rows_out.append(row_dict)

        return rows_out, has_rowid

    def close(self) -> None:
        """Send CMD_CLOSE cleanly and close the TCP socket."""
        if self._sock is None:
            return
        try:
            self._sock.sendall(_pack_header(0, 0, CMD_CLOSE, SEL_NONE, self.timeout))
        except OSError:
            pass
        finally:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


def cubesql_config(
    host: Optional[str] = None,
    port: Optional[int] = None,
    database: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    encryption: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve cubeSQL connection configuration from arguments and environment."""
    resolved_host = (host or os.environ.get("CUBESQL_HOST") or DEFAULT_CUBESQL_HOST).strip()
    raw_port = port if port is not None else os.environ.get("CUBESQL_PORT", DEFAULT_CUBESQL_PORT)
    resolved_port = int(raw_port)
    resolved_db = (
        database
        if database is not None
        else os.environ.get("CUBESQL_DATABASE", DEFAULT_CUBESQL_DATABASE)
    ).strip()
    resolved_user = (
        username if username is not None else os.environ.get("CUBESQL_USER", "")
    ).strip()
    resolved_pass = password if password is not None else os.environ.get("CUBESQL_PASS", "")
    resolved_enc = (
        encryption if encryption is not None else os.environ.get("CUBESQL_ENCRYPTION", "none")
    ).strip().lower()
    if resolved_enc not in ENCRYPTION_MODES:
        raise CubeSQLError(
            f"Unsupported encryption '{resolved_enc}'. Choose from: {', '.join(sorted(ENCRYPTION_MODES))}."
        )
    timeout = int(os.environ.get("CUBESQL_TIMEOUT_SECONDS", DEFAULT_CUBESQL_TIMEOUT))
    return {
        "host": resolved_host,
        "port": resolved_port,
        "database": resolved_db,
        "username": resolved_user,
        "password": resolved_pass,
        "encryption": resolved_enc,
        "encryption_code": ENCRYPTION_MODES[resolved_enc],
        "timeout": timeout,
    }


def run_cubesql_select(
    sql: str,
    *,
    host: Optional[str] = None,
    port: Optional[int] = None,
    database: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    encryption: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Execute a read query on cubeSQL using the pure-stdlib TCP client."""
    cfg = cubesql_config(
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        encryption=encryption,
    )
    if cfg["encryption_code"] != 0:
        raise CubeSQLError(
            "Pure-stdlib demo client supports CUBESQL_ENCRYPTION=none; "
            "attach a native TLS/dylib transport for encrypted servers."
        )
    with CubeSQLClient(
        host=cfg["host"],
        port=cfg["port"],
        username=cfg["username"],
        password=cfg["password"],
        database=cfg["database"] or None,
        timeout=cfg["timeout"],
    ) as client:
        return client.select(sql)


def run_cubesql_execute(
    sql: str,
    *,
    host: Optional[str] = None,
    port: Optional[int] = None,
    database: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    encryption: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute a write/DDL statement inside a transaction on cubeSQL."""
    cfg = cubesql_config(
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        encryption=encryption,
    )
    if cfg["encryption_code"] != 0:
        raise CubeSQLError(
            "Pure-stdlib demo client supports CUBESQL_ENCRYPTION=none."
        )
    with CubeSQLClient(
        host=cfg["host"],
        port=cfg["port"],
        username=cfg["username"],
        password=cfg["password"],
        database=cfg["database"] or None,
        timeout=cfg["timeout"],
    ) as client:
        client.execute("BEGIN TRANSACTION;")
        try:
            client.execute(sql)
            client.execute("COMMIT;")
        except Exception:
            try:
                client.execute("ROLLBACK;")
            except CubeSQLError:
                pass
            raise
        return {"ok": True}


def run_cubesql_insert_parent_children(
    parent_sql: str,
    children_sql_builder: Callable[[int], List[str]],
    *,
    host: Optional[str] = None,
    port: Optional[int] = None,
    database: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    encryption: Optional[str] = None,
) -> Dict[str, Any]:
    """Insert a parent row and child rows atomically inside one cubeSQL transaction."""
    cfg = cubesql_config(
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        encryption=encryption,
    )
    if cfg["encryption_code"] != 0:
        raise CubeSQLError(
            "Atomic multi-statement draft insert requires CUBESQL_ENCRYPTION=none."
        )
    with CubeSQLClient(
        host=cfg["host"],
        port=cfg["port"],
        username=cfg["username"],
        password=cfg["password"],
        database=cfg["database"] or None,
        timeout=cfg["timeout"],
    ) as client:
        client.execute("BEGIN TRANSACTION;")
        try:
            client.execute(parent_sql)
            _, rows = client.select("SELECT last_insert_rowid() AS new_id;")
            if not rows or rows[0].get("new_id") is None:
                raise CubeSQLError("Could not determine inserted parent _rowid.")
            parent_id = int(rows[0]["new_id"])
            child_sqls = children_sql_builder(parent_id)
            for child_sql in child_sqls:
                client.execute(child_sql)
            client.execute("COMMIT;")
            return {"ok": True, "parent_id": parent_id, "children_inserted": len(child_sqls)}
        except Exception:
            try:
                client.execute("ROLLBACK;")
            except CubeSQLError:
                pass
            raise
