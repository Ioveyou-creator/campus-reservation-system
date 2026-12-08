"""Input validation helpers for resources, members, and reservations."""

from __future__ import annotations

from datetime import date, time
import re

VALID_RESOURCE_STATUSES = ("사용가능", "점검중")
VALID_RESERVATION_STATUSES = ("예약완료", "이용중", "반납완료", "취소됨")
ACTIVE_RESERVATION_STATUSES = ("예약완료", "이용중")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9\-+\s]{8,20}$")
_CODE_RE = re.compile(r"^[A-Za-z0-9\-_]{2,20}$")
_STUDENT_NO_RE = re.compile(r"^[A-Za-z0-9]{4,20}$")


def validate_resource_input(
    resource_code: str,
    resource_name: str,
    location: str,
    capacity: int,
    status: str,
) -> list[str]:
    """Validate resource creation/update fields and return error messages."""
    errors: list[str] = []
    code = resource_code.strip()
    name = resource_name.strip()
    loc = location.strip()

    if not code:
        errors.append("자원 코드를 입력해 주세요.")
    elif not _CODE_RE.match(code):
        errors.append("자원 코드는 영문/숫자/하이픈(-) 2~20자여야 합니다.")

    if not name:
        errors.append("자원명을 입력해 주세요.")
    elif len(name) > 100:
        errors.append("자원명은 100자 이내여야 합니다.")

    if not loc:
        errors.append("위치/보관 장소를 입력해 주세요.")
    elif len(loc) > 100:
        errors.append("위치/보관 장소는 100자 이내여야 합니다.")

    if capacity < 1 or capacity > 200:
        errors.append("수용 인원/수량은 1 이상 200 이하의 정수여야 합니다.")

    if status not in VALID_RESOURCE_STATUSES:
        errors.append(f"상태는 {', '.join(VALID_RESOURCE_STATUSES)} 중 하나여야 합니다.")

    return errors


def validate_member_input(
    student_no: str,
    name: str,
    department: str,
    email: str,
    phone: str,
) -> list[str]:
    """Validate member creation/update fields and return error messages."""
    errors: list[str] = []
    sno = student_no.strip()
    mname = name.strip()
    dept = department.strip()
    mail = email.strip()
    tel = phone.strip()

    if not sno:
        errors.append("학번을 입력해 주세요.")
    elif not _STUDENT_NO_RE.match(sno):
        errors.append("학번은 영문/숫자 4~20자여야 합니다.")

    if not mname:
        errors.append("이름을 입력해 주세요.")
    if not dept:
        errors.append("학과/소속을 입력해 주세요.")

    if not mail:
        errors.append("이메일을 입력해 주세요.")
    elif not _EMAIL_RE.match(mail):
        errors.append("올바른 이메일 형식이 아닙니다. (예: user@campus.ac.kr)")

    if not tel:
        errors.append("연락처를 입력해 주세요.")
    elif not _PHONE_RE.match(tel):
        errors.append("올바른 연락처 형식이 아닙니다. (예: 010-1234-5678)")

    return errors


def validate_reservation_input(
    reserve_date: date | None,
    start_time: time | None,
    end_time: time | None,
    purpose: str,
    status: str,
    resource_status: str,
) -> list[str]:
    """Validate reservation fields including time order and resource availability."""
    errors: list[str] = []
    if reserve_date is None:
        errors.append("이용 일자를 선택해 주세요.")
    if start_time is None or end_time is None:
        errors.append("시작 시각과 종료 시각을 모두 입력해 주세요.")
    elif start_time >= end_time:
        errors.append("종료 시각은 시작 시각보다 이후여야 합니다.")

    if not purpose.strip():
        errors.append("이용 목적을 입력해 주세요.")
    elif len(purpose.strip()) > 200:
        errors.append("이용 목적은 200자 이내여야 합니다.")

    if status not in VALID_RESERVATION_STATUSES:
        errors.append(f"예약 상태는 {', '.join(VALID_RESERVATION_STATUSES)} 중 하나여야 합니다.")

    if status in ACTIVE_RESERVATION_STATUSES and resource_status != "사용가능":
        errors.append("현재 '점검중'인 자원은 예약 또는 이용 중 상태로 등록/변경할 수 없습니다.")

    return errors
