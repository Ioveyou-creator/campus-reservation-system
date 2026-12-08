# 🏫 캠퍼스 스터디룸·기자재 예약 관리 시스템

**Antigravity 2.0**을 활용하여 설계·구현한 웹 기반 데이터베이스 응용시스템입니다.  
**Streamlit** 웹 프론트엔드와 **TiDB Cloud Serverless(MySQL 호환)** 클라우드 데이터베이스를 연동하여 스터디룸·집중실·대여 기자재 및 이용자 예약 내역의 **검색/조회/등록/수정/삭제(CRUD)** 기능을 제공합니다.

---

## 1. 주요 기능

- **🏠 홈 대시보드**: 총 자원 수, 사용 가능 자원, 예약/이용 중 건수, 등록 회원 수, 분류별·상태별 통계 시각화
- **🔍 통합 조회 & 상세보기**:
  - 스터디룸·기자재, 예약 내역, 이용자(회원) 목록 조회
  - 키워드 검색, 검색 기준 선택, 분류/상태/날짜별 조건 필터, 페이지네이션
  - 선택한 자원의 상세 정보, 최근 예약 이력, 동일 분류 관련 자원 표시
- **➕ 신규 등록 (Create) & 유효성 검증**:
  - 예약·자원·회원 등록 폼 제공
  - 종료 시각 검증, `점검중` 자원 예약 차단, **동일 자원·날짜·시간대 중복 예약 방지**
- **✏️ 정보 수정 (Update)**:
  - 기존 자원·회원·예약(상태 변경 포함) 수정 및 동일 유효성/중복 검사 적용
- **🗑️ 삭제 및 무결성 관리 (Delete)**:
  - 삭제 전 경고 안내 및 명시적 확인 체크박스 제공
  - `ON DELETE RESTRICT` 외래키 제약 및 사전 검증을 통한 참조 무결성 보호

---

## 2. 기술 스택

- **AI 개발 도구**: Antigravity 2.0
- **웹 프레임워크**: Streamlit (Python 3.12)
- **클라우드 데이터베이스**: TiDB Cloud Serverless (`PyMySQL` + `certifi` TLS/SSL)
- **배포 플랫폼**: Streamlit Community Cloud (GitHub 연동)

---

## 3. 데이터베이스 구조 (3NF, 4개 테이블)

- `categories` (`1`) — `resources` (`N`): 자원 분류 및 공간/기자재 정보
- `resources` (`1`) — `reservations` (`N`): 자원별 예약 내역
- `members` (`1`) — `reservations` (`N`): 이용자(학생)별 예약 내역

자세한 설계서와 SQL 스크립트는 아래 파일에서 확인할 수 있습니다.
- 설계서 및 ERD: [`docs/DESIGN.md`](docs/DESIGN.md)
- 테이블 DDL: [`sql/schema.sql`](sql/schema.sql)
- 샘플 데이터: [`sql/seed.sql`](sql/seed.sql)

---

## 4. 로컬 실행 방법

### 1) 저장소 이동 및 가상환경 구성
```bash
git clone <YOUR_GITHUB_REPO_URL>
cd campus-reservation-system

python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2) TiDB Cloud 접속 정보 설정
`.streamlit/secrets.toml.example`을 복사해 `.streamlit/secrets.toml` 파일을 만들고 본인의 TiDB Cloud 접속 정보를 입력합니다.

```toml
[tidb]
host = "gateway01.ap-northeast-1.prod.aws.tidbcloud.com"
port = 4000
user = "<YOUR_TIDB_USER>"
password = "<YOUR_TIDB_PASSWORD>"
database = "campus_reservation"
```

### 3) 데이터베이스 초기화 및 앱 실행
```bash
python scripts/init_db.py
streamlit run app.py
```

---

## 5. Streamlit Community Cloud 배포 방법

1. 프로젝트를 Public GitHub 저장소에 Push합니다. (`.streamlit/secrets.toml`은 `.gitignore`에 의해 제외됩니다.)
2. [Streamlit Community Cloud](https://share.streamlit.io/)에 GitHub 계정으로 로그인 후 **Create app**을 클릭합니다.
3. 저장소, 브랜치(`main`), 메인 파일 경로(`app.py`)를 선택합니다.
4. **Advanced settings → Secrets** 항목에 위 `.streamlit/secrets.toml` 내용과 동일하게 `[tidb]` 접속 정보를 입력한 뒤 **Deploy**를 클릭합니다.

---

## 6. 프로젝트 구조

```text
campus-reservation-system/
├── app.py                     # Streamlit 메인 웹 애플리케이션
├── requirements.txt           # Python 의존성 목록
├── README.md                  # 프로젝트 설명 및 실행/배포 가이드
├── .gitignore                 # 비밀정보/가상환경 Git 제외 설정
├── .streamlit/
│   ├── config.toml            # Streamlit UI 테마 설정
│   └── secrets.toml.example   # DB 접속 설정 예시 템플릿
├── docs/
│   └── DESIGN.md              # 요구사항 분석, ERD, 3NF 테이블 정의서
├── scripts/
│   └── init_db.py             # TiDB Cloud 스키마 및 샘플 데이터 초기화 스크립트
├── sql/
│   ├── schema.sql             # 테이블 생성 DDL
│   └── seed.sql               # 초기 샘플 데이터 (각 주요 테이블 10건 이상)
├── src/
│   ├── __init__.py
│   ├── db.py                  # TiDB Cloud TLS 연결 및 초기화 모듈
│   ├── repository.py          # CRUD, 검색, 중복/무결성 검증 비즈니스 로직
│   └── validators.py          # 입력값 유효성 검증 모듈
└── tests/
    └── test_crud.py           # 단위 테스트 및 실DB 통합 CRUD 테스트
```
