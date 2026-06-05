# 사업자등록 진위·상태 확인

국세청 **사업자등록정보 진위확인 및 상태조회 API**(공공데이터포털)를 사용하는 웹 앱입니다.  
사업자등록번호로 등록 상태를 조회하거나, 대표자 정보와 대조해 진위 여부를 확인할 수 있습니다.

---

## 폴더 구성

| 파일 | 설명 |
|------|------|
| `server.py` | Flask 서버 (API 프록시, API 키는 서버에서만 사용) |
| `index.html` | 웹 화면 (3개 탭: 상태 조회 / 진위 확인 / 부분 입력) |
| `requirements.txt` | Python 패키지 목록 |
| `.env.example` | API 키 설정 예시 (복사해서 `.env` 생성) |
| `run.bat` | Windows 로컬 실행 |
| `render.yaml` | Render Blueprint 배포 설정 |
| `Procfile` | Railway 등 배포용 시작 명령 |
| `.gitignore` | Git 업로드 시 제외 목록 |
| `README.md` | 이 문서 |

선택 파일 (없어도 앱 실행에 문제 없음):

| 파일 | 설명 |
|------|------|
| `scripts/publish_github.py` | GitHub 자동 push 스크립트 |
| `push_github.bat` | 위 스크립트 실행 배치 |

---

## 기능

### ① 상태 조회
- **입력:** 사업자등록번호 (10자리)
- **출력:** 납세자 상태, 과세 유형(코드+명칭), 직전 과세 유형, 폐업일, 세금계산서 적용일 등

### ② 진위 확인
- **입력:** 사업자등록번호 + 대표자성명 (+ 개업일자 권장)
- **출력:** 등록 정보 일치 여부 및 관련 상태 전체
- 개업일자 없이 조회 시 → 등록 여부만 확인, 성명 일치는 개업일자 입력 필요

### ③ 부분 입력 검증
- **번호만** → 상태 조회
- **번호 + 성명** → 가능 범위 내 검증
- **성명만** → 국세청 API 미지원 (안내 메시지 표시)

---

## API 키 발급

1. [공공데이터포털](https://www.data.go.kr) 접속
2. **국세청_사업자등록정보 진위확인 및 상태조회 서비스** 활용신청
3. 승인 후 **일반 인증키** 복사

---

## 로컬 실행 (Windows)

### 1) API 키 설정

```powershell
copy .env.example .env
```

`.env` 파일을 열어 아래처럼 입력:

```env
ODCLOUD_SERVICE_KEY=발급받은_인증키
```

### 2) 실행

**방법 A — 배치 파일**

`run.bat` 더블클릭

**방법 B — 명령어**

```powershell
pip install -r requirements.txt
python server.py
```

### 3) 접속

브라우저에서 **http://127.0.0.1:5060**

---

## GitHub에 올릴 때

이 폴더를 **통째로** public 저장소에 올리면 됩니다.

### ✅ 올려도 되는 파일
- `server.py`, `index.html`, `requirements.txt`, `README.md`
- `.env.example`, `render.yaml`, `Procfile`, `run.bat`, `.gitignore`

### ❌ 올리면 안 되는 파일
- **`.env`** — 실제 API 키가 들어 있음 (유출 위험)
- **`.github_token`** — GitHub 토큰 (있을 경우)
- **`.git`** — 로컬 Git 기록 (ZIP 업로드 시 불필요)

> Public 저장소에는 `.env` 대신 `.env.example`만 올리고, 실제 키는 배포 사이트 환경변수에 넣으세요.

---

## 웹 배포 (Public URL 만들기)

GitHub Pages만으로는 **동작하지 않습니다.** Python 서버(Render, Railway 등)가 필요합니다.

### Render 배포 (추천)

1. GitHub에 이 폴더 push
2. [Render](https://render.com) 가입 → GitHub 연동
3. **New → Blueprint** → 저장소 선택
4. `render.yaml` 자동 적용 확인
5. 환경변수 추가:
   - 이름: `ODCLOUD_SERVICE_KEY`
   - 값: 공공데이터포털 인증키
6. Deploy → 생성된 URL로 접속 (예: `https://truefalse-xxxx.onrender.com`)

**Blueprint 없이 수동 설정:**

| 항목 | 값 |
|------|-----|
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python server.py` |
| Environment | `ODCLOUD_SERVICE_KEY` = 인증키 |

### Railway 배포

1. GitHub 저장소 연결
2. Variables에 `ODCLOUD_SERVICE_KEY` 추가
3. Start Command: `python server.py`
4. Public URL 생성 후 접속

### 무료 플랜 참고
- Render 무료: 미사용 시 슬립 → 첫 접속이 30초~1분 걸릴 수 있음
- API 키는 반드시 호스팅 **Environment Variables**에 설정

---

## API 제한 사항

| 항목 | 내용 |
|------|------|
| 진위확인 | 개업일자(YYYYMMDD) 필요 시 대표자성명까지 검증 가능 |
| 성명 단독 조회 | 국세청 API 미지원 |
| 1회 요청 | 최대 100건 (본 앱은 1건씩 처리) |
| 호출 방식 | POST만 지원 (서버가 대신 호출) |

---

## 문제 해결

| 증상 | 확인 사항 |
|------|-----------|
| `ODCLOUD_SERVICE_KEY가 설정되지 않았습니다` | `.env` 또는 배포 환경변수 확인 |
| 조회는 되는데 배포에서 안 됨 | Render/Railway에 환경변수 이름 정확히 `ODCLOUD_SERVICE_KEY` |
| 진위확인만 안 됨 | 개업일자(YYYYMMDD) 입력 여부 확인 |
| 첫 접속이 매우 느림 | Render 무료 슬립 모드 — 잠시 후 재시도 |

---

## 기술 스택

- Python 3 + Flask
- HTML / CSS / JavaScript (Vanilla)
- 국세청 사업자등록정보 진위확인 및 상태조회 API

## 라이선스

MIT — 자유 이용 가능. API 이용은 공공데이터포털 및 국세청 서비스 약관을 따릅니다.
