# 캠퍼스 스터디룸·기자재 예약 관리 시스템 설계서 (1단계)

## 1. 요구사항 분석
### 1.1 시스템 개요
대학 캠퍼스 내 스터디룸, 1인 집중실, 대여용 기자재(노트북, 카메라, 태블릿 등)의 예약 및 이용 현황을 체계적으로 관리하기 위한 웹 기반 데이터베이스 응용시스템입니다.

### 1.2 핵심 기능 요구사항 (CRUD)
1. **검색 및 조회 (Read)**
   - 자원(스터디룸/기자재) 및 예약 내역 목록 조회
   - 키워드 검색(자원명, 위치, 예약자명, 학번 등) 및 검색 기준·분류·상태별 조건 필터링
   - 페이지네이션 및 선택 항목 상세 정보·연관 데이터(동일 분류 자원, 해당 자원의 예약 이력) 조회
   - 전체 현황 요약 통계 대시보드(총 자원 수, 사용 가능 수, 예약·이용 중 건수, 등록 회원 수)
2. **등록 (Create)**
   - 신규 자원 등록, 신규 회원 등록, 신규 예약 등록 폼 제공
   - 필수값 누락, 시작/종료 시간 역전, `점검중` 자원 예약 차단, **동일 자원·동일 시간대 중복 예약 방지** 유효성 검증
3. **수정 (Update)**
   - 기존 자원 정보·상태 변경 및 예약 일시·목적·상태(`예약완료` → `이용중` → `반납완료` / `취소됨`) 수정
   - 수정 시에도 시간 유효성 및 중복 예약 검증 수행
4. **삭제 (Delete)**
   - 삭제 전 명시적 확인 UI(체크박스/확인 버튼) 제공
   - 외래키(FK) 데이터 무결성 보호: 활성 예약이 연결된 자원은 삭제를 제한하고 안내 메시지 표시

---

## 2. 데이터베이스 설계 조건 충족 여부
- **테이블 수**: 4개 (`categories`, `resources`, `members`, `reservations`) — 조건(2~5개) 충족
- **기본키(PK)**: 모든 테이블에 대리키(`*_id AUTO_INCREMENT`) 적용
- **외래키(FK) 및 1:N 관계**:
  - `categories (1)` : `resources (N)` (`resources.category_id` → `categories.category_id`)
  - `resources (1)` : `reservations (N)` (`reservations.resource_id` → `resources.resource_id`)
  - `members (1)` : `reservations (N)` (`reservations.member_id` → `members.member_id`)
- **정규화 (최소 3NF)**:
  - **1NF**: 모든 컬럼이 원자값을 가짐 (다중 값·반복 그룹 없음)
  - **2NF**: 단일 PK 구조로 부분 함수 종속 없음
  - **3NF**: 분류명(`categories`), 회원 학과/연락처(`members`), 자원 위치/정원(`resources`)을 별도 테이블로 분리하여 `reservations` 내 이행적 함수 종속 제거
- **샘플 데이터**: 주요 테이블(`resources` 12건, `members` 10건, `reservations` 14건)에 각 10건 이상 포함

---

## 3. ERD (Entity-Relationship Diagram)

```mermaid
erDiagram
    categories ||--o{ resources : "1:N 분류 포함"
    resources ||--o{ reservations : "1:N 예약 대상"
    members ||--o{ reservations : "1:N 예약 신청"

    categories {
        INT category_id PK
        VARCHAR category_name UK
        VARCHAR description
    }

    resources {
        INT resource_id PK
        INT category_id FK
        VARCHAR resource_code UK
        VARCHAR resource_name
        VARCHAR location
        INT capacity
        VARCHAR status
        TEXT description
        TIMESTAMP created_at
    }

    members {
        INT member_id PK
        VARCHAR student_no UK
        VARCHAR name
        VARCHAR department
        VARCHAR email UK
        VARCHAR phone
        TIMESTAMP created_at
    }

    reservations {
        INT reservation_id PK
        INT member_id FK
        INT resource_id FK
        DATE reserve_date
        TIME start_time
        TIME end_time
        VARCHAR purpose
        VARCHAR status
        TIMESTAMP created_at
    }
```

---

## 4. 테이블 정의서

### 4.1 `categories` (자원 분류)
| 컬럼명 | 데이터 타입 | 제약조건 | 설명 |
|---|---|---|---|
| `category_id` | `INT` | `PK, AUTO_INCREMENT` | 분류 고유 ID |
| `category_name` | `VARCHAR(50)` | `NOT NULL, UNIQUE` | 분류명 (그룹 스터디룸 등) |
| `description` | `VARCHAR(200)` | `NULL` | 분류 설명 |

### 4.2 `resources` (스터디룸 및 기자재)
| 컬럼명 | 데이터 타입 | 제약조건 | 설명 |
|---|---|---|---|
| `resource_id` | `INT` | `PK, AUTO_INCREMENT` | 자원 고유 ID |
| `category_id` | `INT` | `FK -> categories(category_id), NOT NULL` | 분류 ID |
| `resource_code` | `VARCHAR(20)` | `NOT NULL, UNIQUE` | 자원 관리 코드 (예: `SR-101`) |
| `resource_name` | `VARCHAR(100)` | `NOT NULL` | 자원명 |
| `location` | `VARCHAR(100)` | `NOT NULL` | 위치 또는 보관 장소 |
| `capacity` | `INT` | `NOT NULL, DEFAULT 1` | 수용 인원 또는 보유 수량 |
| `status` | `VARCHAR(20)` | `NOT NULL, DEFAULT '사용가능'` | 상태 (`사용가능`, `점검중`) |
| `description` | `TEXT` | `NULL` | 상세 사양 및 안내 |
| `created_at` | `TIMESTAMP` | `DEFAULT CURRENT_TIMESTAMP` | 등록 일시 |

### 4.3 `members` (이용자/학생)
| 컬럼명 | 데이터 타입 | 제약조건 | 설명 |
|---|---|---|---|
| `member_id` | `INT` | `PK, AUTO_INCREMENT` | 회원 고유 ID |
| `student_no` | `VARCHAR(20)` | `NOT NULL, UNIQUE` | 학번 |
| `name` | `VARCHAR(50)` | `NOT NULL` | 성명 |
| `department` | `VARCHAR(80)` | `NOT NULL` | 학과/소속 |
| `email` | `VARCHAR(120)` | `NOT NULL, UNIQUE` | 이메일 |
| `phone` | `VARCHAR(20)` | `NOT NULL` | 연락처 |
| `created_at` | `TIMESTAMP` | `DEFAULT CURRENT_TIMESTAMP` | 등록 일시 |

### 4.4 `reservations` (예약 내역)
| 컬럼명 | 데이터 타입 | 제약조건 | 설명 |
|---|---|---|---|
| `reservation_id` | `INT` | `PK, AUTO_INCREMENT` | 예약 고유 ID |
| `member_id` | `INT` | `FK -> members(member_id), NOT NULL` | 예약자 ID |
| `resource_id` | `INT` | `FK -> resources(resource_id), NOT NULL` | 예약 자원 ID |
| `reserve_date` | `DATE` | `NOT NULL` | 이용 예정일 |
| `start_time` | `TIME` | `NOT NULL` | 시작 시각 |
| `end_time` | `TIME` | `NOT NULL` | 종료 시각 |
| `purpose` | `VARCHAR(200)` | `NOT NULL` | 이용 목적 |
| `status` | `VARCHAR(20)` | `NOT NULL, DEFAULT '예약완료'` | 상태 (`예약완료`, `이용중`, `반납완료`, `취소됨`) |
| `created_at` | `TIMESTAMP` | `DEFAULT CURRENT_TIMESTAMP` | 예약 생성 일시 |
