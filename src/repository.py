"""Repository layer encapsulating all TiDB Cloud SQL CRUD and analytics."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

import pymysql

from src.db import get_connection
from src.validators import (
    ACTIVE_RESERVATION_STATUSES,
    validate_member_input,
    validate_reservation_input,
    validate_resource_input,
)


class DomainError(Exception):
    """Raised when business validation or referential integrity prevents an operation."""


def to_time_obj(value: Any) -> time:
    """Normalize MySQL TIME (timedelta or time or str) into datetime.time."""
    if isinstance(value, time):
        return value
    if isinstance(value, timedelta):
        total_seconds = int(value.total_seconds())
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return time(hour=hours % 24, minute=minutes, second=seconds)
    if isinstance(value, str):
        parts = value.split(":")
        return time(int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0)
    raise TypeError(f"Unsupported time value: {value!r}")


def format_time_hhmm(value: Any) -> str:
    """Format MySQL TIME / timedelta / time as HH:MM."""
    t = to_time_obj(value)
    return t.strftime("%H:%M")


def _normalize_reservation_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(row)
    if "start_time" in normalized and normalized["start_time"] is not None:
        normalized["start_time_obj"] = to_time_obj(normalized["start_time"])
        normalized["start_time_str"] = format_time_hhmm(normalized["start_time"])
    if "end_time" in normalized and normalized["end_time"] is not None:
        normalized["end_time_obj"] = to_time_obj(normalized["end_time"])
        normalized["end_time_str"] = format_time_hhmm(normalized["end_time"])
    return normalized


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
def list_categories() -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT category_id, category_name, description "
                "FROM categories ORDER BY category_id ASC"
            )
            return list(cur.fetchall())
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Resources CRUD & Search
# ---------------------------------------------------------------------------
def search_resources(
    keyword: str = "",
    search_by: str = "전체",
    category_id: int | None = None,
    status: str = "전체",
) -> list[dict[str, Any]]:
    sql = """
        SELECT
            r.resource_id,
            r.category_id,
            c.category_name,
            r.resource_code,
            r.resource_name,
            r.location,
            r.capacity,
            r.status,
            r.description,
            r.created_at,
            COALESCE(SUM(CASE WHEN res.status IN ('예약완료', '이용중') THEN 1 ELSE 0 END), 0) AS active_reservation_count
        FROM resources r
        JOIN categories c ON r.category_id = c.category_id
        LEFT JOIN reservations res ON r.resource_id = res.resource_id
        WHERE 1=1
    """
    params: list[Any] = []

    kw = keyword.strip()
    if kw:
        like_kw = f"%{kw}%"
        if search_by == "자원명":
            sql += " AND r.resource_name LIKE %s"
            params.append(like_kw)
        elif search_by == "자원코드":
            sql += " AND r.resource_code LIKE %s"
            params.append(like_kw)
        elif search_by == "위치":
            sql += " AND r.location LIKE %s"
            params.append(like_kw)
        elif search_by == "설명":
            sql += " AND COALESCE(r.description, '') LIKE %s"
            params.append(like_kw)
        else:
            sql += (
                " AND (r.resource_name LIKE %s OR r.resource_code LIKE %s "
                "OR r.location LIKE %s OR c.category_name LIKE %s OR COALESCE(r.description, '') LIKE %s)"
            )
            params.extend([like_kw, like_kw, like_kw, like_kw, like_kw])

    if category_id is not None:
        sql += " AND r.category_id = %s"
        params.append(category_id)

    if status and status != "전체":
        sql += " AND r.status = %s"
        params.append(status)

    sql += """
        GROUP BY
            r.resource_id, r.category_id, c.category_name, r.resource_code,
            r.resource_name, r.location, r.capacity, r.status, r.description, r.created_at
        ORDER BY r.resource_id ASC
    """

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = list(cur.fetchall())
            for r in rows:
                r["active_reservation_count"] = int(r["active_reservation_count"] or 0)
            return rows
    finally:
        conn.close()


def get_resource_by_id(resource_id: int) -> dict[str, Any] | None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.*, c.category_name
                FROM resources r
                JOIN categories c ON r.category_id = c.category_id
                WHERE r.resource_id = %s
                """,
                (resource_id,),
            )
            return cur.fetchone()
    finally:
        conn.close()


def get_related_resources(
    category_id: int, exclude_resource_id: int, limit: int = 5
) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT resource_id, resource_code, resource_name, location, capacity, status
                FROM resources
                WHERE category_id = %s AND resource_id <> %s
                ORDER BY resource_id ASC
                LIMIT %s
                """,
                (category_id, exclude_resource_id, limit),
            )
            return list(cur.fetchall())
    finally:
        conn.close()


def create_resource(
    category_id: int,
    resource_code: str,
    resource_name: str,
    location: str,
    capacity: int,
    status: str,
    description: str = "",
) -> int:
    errors = validate_resource_input(resource_code, resource_name, location, capacity, status)
    if errors:
        raise DomainError("\n".join(errors))

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO resources
                    (category_id, resource_code, resource_name, location, capacity, status, description)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    category_id,
                    resource_code.strip().upper(),
                    resource_name.strip(),
                    location.strip(),
                    int(capacity),
                    status,
                    description.strip() or None,
                ),
            )
            new_id = cur.lastrowid
        conn.commit()
        return int(new_id)
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("이미 존재하는 자원 코드이거나 유효하지 않은 분류입니다.") from exc
    finally:
        conn.close()


def update_resource(
    resource_id: int,
    category_id: int,
    resource_code: str,
    resource_name: str,
    location: str,
    capacity: int,
    status: str,
    description: str = "",
) -> None:
    errors = validate_resource_input(resource_code, resource_name, location, capacity, status)
    if errors:
        raise DomainError("\n".join(errors))

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            if status == "점검중":
                cur.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM reservations
                    WHERE resource_id = %s AND status IN ('예약완료', '이용중')
                    """,
                    (resource_id,),
                )
                active_cnt = int(cur.fetchone()["cnt"])
                if active_cnt > 0:
                    raise DomainError(
                        f"진행/예정 중인 예약이 {active_cnt}건 있어 '점검중'으로 변경할 수 없습니다. "
                        "먼저 해당 예약을 취소하거나 반납 완료 처리해 주세요."
                    )

            cur.execute(
                """
                UPDATE resources
                SET category_id = %s,
                    resource_code = %s,
                    resource_name = %s,
                    location = %s,
                    capacity = %s,
                    status = %s,
                    description = %s
                WHERE resource_id = %s
                """,
                (
                    category_id,
                    resource_code.strip().upper(),
                    resource_name.strip(),
                    location.strip(),
                    int(capacity),
                    status,
                    description.strip() or None,
                    resource_id,
                ),
            )
            if cur.rowcount == 0:
                raise DomainError("수정할 자원을 찾을 수 없습니다.")
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("중복된 자원 코드이거나 잘못된 분류입니다.") from exc
    finally:
        conn.close()


def delete_resource(resource_id: int) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM reservations WHERE resource_id = %s",
                (resource_id,),
            )
            ref_count = int(cur.fetchone()["cnt"])
            if ref_count > 0:
                raise DomainError(
                    f"참조 무결성 보호: 이 자원에 연결된 예약 이력이 {ref_count}건 존재하여 삭제할 수 없습니다. "
                    "관련 예약을 먼저 삭제하거나 자원 상태를 '점검중'으로 변경해 주세요."
                )

            cur.execute("DELETE FROM resources WHERE resource_id = %s", (resource_id,))
            if cur.rowcount == 0:
                raise DomainError("삭제할 자원을 찾을 수 없습니다.")
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("외래키 제약조건으로 인해 자원을 삭제할 수 없습니다.") from exc
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Members CRUD & Search
# ---------------------------------------------------------------------------
def search_members(keyword: str = "", department: str = "전체") -> list[dict[str, Any]]:
    sql = """
        SELECT
            m.member_id,
            m.student_no,
            m.name,
            m.department,
            m.email,
            m.phone,
            m.created_at,
            COUNT(res.reservation_id) AS reservation_count
        FROM members m
        LEFT JOIN reservations res ON m.member_id = res.member_id
        WHERE 1=1
    """
    params: list[Any] = []
    kw = keyword.strip()
    if kw:
        like_kw = f"%{kw}%"
        sql += " AND (m.student_no LIKE %s OR m.name LIKE %s OR m.department LIKE %s OR m.email LIKE %s)"
        params.extend([like_kw, like_kw, like_kw, like_kw])

    if department and department != "전체":
        sql += " AND m.department = %s"
        params.append(department)

    sql += """
        GROUP BY m.member_id, m.student_no, m.name, m.department, m.email, m.phone, m.created_at
        ORDER BY m.member_id ASC
    """

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = list(cur.fetchall())
            for r in rows:
                r["reservation_count"] = int(r["reservation_count"] or 0)
            return rows
    finally:
        conn.close()


def create_member(
    student_no: str,
    name: str,
    department: str,
    email: str,
    phone: str,
) -> int:
    errors = validate_member_input(student_no, name, department, email, phone)
    if errors:
        raise DomainError("\n".join(errors))

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO members (student_no, name, department, email, phone)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    student_no.strip(),
                    name.strip(),
                    department.strip(),
                    email.strip().lower(),
                    phone.strip(),
                ),
            )
            new_id = cur.lastrowid
        conn.commit()
        return int(new_id)
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("이미 등록된 학번 또는 이메일입니다.") from exc
    finally:
        conn.close()


def update_member(
    member_id: int,
    student_no: str,
    name: str,
    department: str,
    email: str,
    phone: str,
) -> None:
    errors = validate_member_input(student_no, name, department, email, phone)
    if errors:
        raise DomainError("\n".join(errors))

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE members
                SET student_no = %s,
                    name = %s,
                    department = %s,
                    email = %s,
                    phone = %s
                WHERE member_id = %s
                """,
                (
                    student_no.strip(),
                    name.strip(),
                    department.strip(),
                    email.strip().lower(),
                    phone.strip(),
                    member_id,
                ),
            )
            if cur.rowcount == 0:
                raise DomainError("수정할 회원을 찾을 수 없습니다.")
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("다른 회원과 중복된 학번 또는 이메일입니다.") from exc
    finally:
        conn.close()


def delete_member(member_id: int) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM reservations WHERE member_id = %s",
                (member_id,),
            )
            ref_count = int(cur.fetchone()["cnt"])
            if ref_count > 0:
                raise DomainError(
                    f"참조 무결성 보호: 이 회원의 예약 기록이 {ref_count}건 존재하여 삭제할 수 없습니다. "
                    "먼저 관련 예약 기록을 삭제해 주세요."
                )

            cur.execute("DELETE FROM members WHERE member_id = %s", (member_id,))
            if cur.rowcount == 0:
                raise DomainError("삭제할 회원을 찾을 수 없습니다.")
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("외래키 제약조건으로 인해 회원을 삭제할 수 없습니다.") from exc
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Reservations CRUD, Search & Conflict Validation
# ---------------------------------------------------------------------------
def search_reservations(
    keyword: str = "",
    search_by: str = "전체",
    status: str = "전체",
    reserve_date: date | None = None,
) -> list[dict[str, Any]]:
    sql = """
        SELECT
            res.reservation_id,
            res.member_id,
            m.student_no,
            m.name AS member_name,
            m.department,
            res.resource_id,
            r.resource_code,
            r.resource_name,
            r.location,
            c.category_name,
            res.reserve_date,
            res.start_time,
            res.end_time,
            res.purpose,
            res.status,
            res.created_at
        FROM reservations res
        JOIN members m ON res.member_id = m.member_id
        JOIN resources r ON res.resource_id = r.resource_id
        JOIN categories c ON r.category_id = c.category_id
        WHERE 1=1
    """
    params: list[Any] = []

    kw = keyword.strip()
    if kw:
        like_kw = f"%{kw}%"
        if search_by == "자원명":
            sql += " AND r.resource_name LIKE %s"
            params.append(like_kw)
        elif search_by == "예약자":
            sql += " AND (m.name LIKE %s OR m.student_no LIKE %s)"
            params.extend([like_kw, like_kw])
        elif search_by == "이용목적":
            sql += " AND res.purpose LIKE %s"
            params.append(like_kw)
        else:
            sql += (
                " AND (r.resource_name LIKE %s OR r.resource_code LIKE %s "
                "OR m.name LIKE %s OR m.student_no LIKE %s OR res.purpose LIKE %s)"
            )
            params.extend([like_kw, like_kw, like_kw, like_kw, like_kw])

    if status and status != "전체":
        sql += " AND res.status = %s"
        params.append(status)

    if reserve_date is not None:
        sql += " AND res.reserve_date = %s"
        params.append(reserve_date.strftime("%Y-%m-%d"))

    sql += " ORDER BY res.reserve_date DESC, res.start_time ASC, res.reservation_id DESC"

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return [_normalize_reservation_row(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_reservations_for_resource(resource_id: int, limit: int = 8) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    res.reservation_id,
                    m.name AS member_name,
                    m.student_no,
                    res.reserve_date,
                    res.start_time,
                    res.end_time,
                    res.purpose,
                    res.status
                FROM reservations res
                JOIN members m ON res.member_id = m.member_id
                WHERE res.resource_id = %s
                ORDER BY res.reserve_date DESC, res.start_time ASC
                LIMIT %s
                """,
                (resource_id, limit),
            )
            return [_normalize_reservation_row(row) for row in cur.fetchall()]
    finally:
        conn.close()


def _find_conflicts(
    cur: pymysql.cursors.Cursor,
    resource_id: int,
    reserve_date: date,
    start_time: time,
    end_time: time,
    exclude_reservation_id: int | None = None,
) -> list[dict[str, Any]]:
    sql = """
        SELECT reservation_id, start_time, end_time, status
        FROM reservations
        WHERE resource_id = %s
          AND reserve_date = %s
          AND status IN ('예약완료', '이용중')
          AND start_time < %s
          AND end_time > %s
    """
    params: list[Any] = [
        resource_id,
        reserve_date.strftime("%Y-%m-%d"),
        end_time.strftime("%H:%M:%S"),
        start_time.strftime("%H:%M:%S"),
    ]
    if exclude_reservation_id is not None:
        sql += " AND reservation_id <> %s"
        params.append(exclude_reservation_id)

    cur.execute(sql, params)
    return [_normalize_reservation_row(r) for r in cur.fetchall()]


def create_reservation(
    member_id: int,
    resource_id: int,
    reserve_date: date,
    start_time: time,
    end_time: time,
    purpose: str,
    status: str = "예약완료",
) -> int:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT resource_id, resource_name, status FROM resources WHERE resource_id = %s",
                (resource_id,),
            )
            resource = cur.fetchone()
            if not resource:
                raise DomainError("선택한 자원을 찾을 수 없습니다.")

            errors = validate_reservation_input(
                reserve_date, start_time, end_time, purpose, status, resource["status"]
            )
            if errors:
                raise DomainError("\n".join(errors))

            if status in ACTIVE_RESERVATION_STATUSES:
                conflicts = _find_conflicts(cur, resource_id, reserve_date, start_time, end_time)
                if conflicts:
                    c = conflicts[0]
                    raise DomainError(
                        f"중복 예약 불가: '{resource['resource_name']}' 자원은 {reserve_date} "
                        f"{c['start_time_str']}~{c['end_time_str']}에 이미 예약되어 있습니다."
                    )

            cur.execute(
                """
                INSERT INTO reservations
                    (member_id, resource_id, reserve_date, start_time, end_time, purpose, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    member_id,
                    resource_id,
                    reserve_date.strftime("%Y-%m-%d"),
                    start_time.strftime("%H:%M:%S"),
                    end_time.strftime("%H:%M:%S"),
                    purpose.strip(),
                    status,
                ),
            )
            new_id = cur.lastrowid
        conn.commit()
        return int(new_id)
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("유효하지 않은 회원 또는 자원 정보입니다.") from exc
    finally:
        conn.close()


def update_reservation(
    reservation_id: int,
    member_id: int,
    resource_id: int,
    reserve_date: date,
    start_time: time,
    end_time: time,
    purpose: str,
    status: str,
) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT resource_id, resource_name, status FROM resources WHERE resource_id = %s",
                (resource_id,),
            )
            resource = cur.fetchone()
            if not resource:
                raise DomainError("선택한 자원을 찾을 수 없습니다.")

            errors = validate_reservation_input(
                reserve_date, start_time, end_time, purpose, status, resource["status"]
            )
            if errors:
                raise DomainError("\n".join(errors))

            if status in ACTIVE_RESERVATION_STATUSES:
                conflicts = _find_conflicts(
                    cur,
                    resource_id,
                    reserve_date,
                    start_time,
                    end_time,
                    exclude_reservation_id=reservation_id,
                )
                if conflicts:
                    c = conflicts[0]
                    raise DomainError(
                        f"중복 예약 불가: '{resource['resource_name']}' 자원은 {reserve_date} "
                        f"{c['start_time_str']}~{c['end_time_str']}에 다른 예약이 존재합니다."
                    )

            cur.execute(
                """
                UPDATE reservations
                SET member_id = %s,
                    resource_id = %s,
                    reserve_date = %s,
                    start_time = %s,
                    end_time = %s,
                    purpose = %s,
                    status = %s
                WHERE reservation_id = %s
                """,
                (
                    member_id,
                    resource_id,
                    reserve_date.strftime("%Y-%m-%d"),
                    start_time.strftime("%H:%M:%S"),
                    end_time.strftime("%H:%M:%S"),
                    purpose.strip(),
                    status,
                    reservation_id,
                ),
            )
            if cur.rowcount == 0:
                raise DomainError("수정할 예약 내역을 찾을 수 없습니다.")
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DomainError("유효하지 않은 회원 또는 자원 정보입니다.") from exc
    finally:
        conn.close()


def delete_reservation(reservation_id: int) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM reservations WHERE reservation_id = %s",
                (reservation_id,),
            )
            if cur.rowcount == 0:
                raise DomainError("삭제할 예약 내역을 찾을 수 없습니다.")
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Dashboard Analytics
# ---------------------------------------------------------------------------
def get_dashboard_stats() -> dict[str, Any]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_resources,
                    COALESCE(SUM(CASE WHEN status = '사용가능' THEN 1 ELSE 0 END), 0) AS available_resources,
                    COALESCE(SUM(CASE WHEN status = '점검중' THEN 1 ELSE 0 END), 0) AS maintenance_resources
                FROM resources
                """
            )
            res_row = cur.fetchone()

            cur.execute("SELECT COUNT(*) AS total_members FROM members")
            mem_row = cur.fetchone()

            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_reservations,
                    COALESCE(SUM(CASE WHEN status IN ('예약완료', '이용중') THEN 1 ELSE 0 END), 0) AS active_reservations,
                    COALESCE(SUM(CASE WHEN status = '이용중' THEN 1 ELSE 0 END), 0) AS in_use_reservations
                FROM reservations
                """
            )
            rsv_row = cur.fetchone()

            cur.execute(
                """
                SELECT c.category_name, COUNT(r.resource_id) AS resource_count
                FROM categories c
                LEFT JOIN resources r ON c.category_id = r.category_id
                GROUP BY c.category_id, c.category_name
                ORDER BY c.category_id ASC
                """
            )
            category_breakdown = [
                {"category_name": x["category_name"], "resource_count": int(x["resource_count"])}
                for x in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT status, COUNT(*) AS cnt
                FROM reservations
                GROUP BY status
                """
            )
            status_breakdown = {x["status"]: int(x["cnt"]) for x in cur.fetchall()}

            return {
                "total_resources": int(res_row["total_resources"] or 0),
                "available_resources": int(res_row["available_resources"] or 0),
                "maintenance_resources": int(res_row["maintenance_resources"] or 0),
                "total_members": int(mem_row["total_members"] or 0),
                "total_reservations": int(rsv_row["total_reservations"] or 0),
                "active_reservations": int(rsv_row["active_reservations"] or 0),
                "in_use_reservations": int(rsv_row["in_use_reservations"] or 0),
                "category_breakdown": category_breakdown,
                "status_breakdown": status_breakdown,
            }
    finally:
        conn.close()
