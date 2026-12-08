"""Unit and live-TiDB integration tests for validation and CRUD workflows."""

from __future__ import annotations

from datetime import date, time
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import initialize_database
from src.repository import (
    DomainError,
    create_member,
    create_reservation,
    create_resource,
    delete_member,
    delete_reservation,
    delete_resource,
    get_dashboard_stats,
    list_categories,
    search_members,
    search_reservations,
    search_resources,
    update_member,
    update_reservation,
    update_resource,
)
from src.validators import (
    validate_member_input,
    validate_reservation_input,
    validate_resource_input,
)


class ValidatorTests(unittest.TestCase):
    def test_resource_validation(self) -> None:
        self.assertEqual(
            validate_resource_input("SR-999", "테스트실", "공학관 1층", 6, "사용가능"),
            [],
        )
        errs = validate_resource_input("", "", "", 0, "잘못된상태")
        self.assertGreaterEqual(len(errs), 4)

    def test_member_validation(self) -> None:
        self.assertEqual(
            validate_member_input("2025108999", "테스터", "컴퓨터공학과", "test@campus.ac.kr", "010-9999-8888"),
            [],
        )
        errs = validate_member_input("12", "", "", "bad-email", "123")
        self.assertEqual(len(errs), 5)

    def test_reservation_validation_time_and_maintenance(self) -> None:
        errs = validate_reservation_input(
            date(2026, 12, 10),
            time(14, 0),
            time(12, 0),
            "",
            "예약완료",
            "점검중",
        )
        self.assertEqual(len(errs), 3)


class LiveTiDBCrudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        initialize_database(seed_if_empty=True)

    def test_seed_counts_and_search(self) -> None:
        stats = get_dashboard_stats()
        self.assertGreaterEqual(stats["total_resources"], 12)
        self.assertGreaterEqual(stats["total_members"], 10)
        self.assertGreaterEqual(stats["total_reservations"], 14)
        self.assertGreaterEqual(len(list_categories()), 4)

        found_res = search_resources(keyword="스터디룸", search_by="자원명")
        self.assertGreaterEqual(len(found_res), 2)

        found_mem = search_members(keyword="김민준")
        self.assertEqual(len(found_mem), 1)

    def test_full_crud_overlap_and_fk_integrity(self) -> None:
        res_id = None
        mem_id = None
        rsv_id = None
        try:
            # 1. Create resource & member
            res_id = create_resource(
                category_id=1,
                resource_code="TEST-901",
                resource_name="자동테스트 스터디룸",
                location="테스트관 9층",
                capacity=6,
                status="사용가능",
                description="통합 테스트용 자원",
            )
            mem_id = create_member(
                student_no="2099108999",
                name="테스트학생",
                department="소프트웨어학과",
                email="autotest999@campus.ac.kr",
                phone="010-9000-9000",
            )

            # 2. Update resource & member
            update_resource(
                resource_id=res_id,
                category_id=1,
                resource_code="TEST-901",
                resource_name="자동테스트 스터디룸(수정)",
                location="테스트관 9층 901호",
                capacity=8,
                status="사용가능",
                description="수정된 설명",
            )
            update_member(
                member_id=mem_id,
                student_no="2099108999",
                name="테스트학생(수정)",
                department="컴퓨터공학과",
                email="autotest999@campus.ac.kr",
                phone="010-9000-9001",
            )

            # 3. Create reservation
            rsv_id = create_reservation(
                member_id=mem_id,
                resource_id=res_id,
                reserve_date=date(2026, 12, 20),
                start_time=time(10, 0),
                end_time=time(12, 0),
                purpose="자동 CRUD 테스트 예약",
            )
            searched = search_reservations(keyword="자동 CRUD 테스트", search_by="이용목적")
            self.assertTrue(any(r["reservation_id"] == rsv_id for r in searched))

            # 4. Overlap prevention check
            with self.assertRaises(DomainError):
                create_reservation(
                    member_id=mem_id,
                    resource_id=res_id,
                    reserve_date=date(2026, 12, 20),
                    start_time=time(11, 0),
                    end_time=time(13, 0),
                    purpose="중복 시간 테스트",
                )

            # 5. Referential integrity check (cannot delete resource/member with active reservation)
            with self.assertRaises(DomainError):
                delete_resource(res_id)
            with self.assertRaises(DomainError):
                delete_member(mem_id)

            # 6. Update reservation
            update_reservation(
                reservation_id=rsv_id,
                member_id=mem_id,
                resource_id=res_id,
                reserve_date=date(2026, 12, 20),
                start_time=time(13, 0),
                end_time=time(15, 0),
                purpose="자동 CRUD 테스트 예약(시간변경)",
                status="반납완료",
            )
        finally:
            # 7. Clean up in FK-safe order
            if rsv_id is not None:
                delete_reservation(rsv_id)
            if res_id is not None:
                delete_resource(res_id)
            if mem_id is not None:
                delete_member(mem_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
