# 써먹는 AI 소식

AI 뉴스를 모아 보여주는 정적 사이트. 하루 세 번(한국 시간 07:17, 13:17, 19:17) 자동으로 갱신한다.
공개 가능한 출처의 제목과 링크는 `archive/`에 월별로 계속 쌓인다.
기사 삭제 요청이 오면 그 주소를 `site.yaml`의 `hidden`에 넣고 올린다. (과거 커밋 기록에는 남는다.)

## 처음 공개하기

1. GitHub에 가입·로그인한다.
2. https://github.com/new 에서 **Public** 저장소를 만든다. README 등은 추가하지 않는다.
3. https://github.com/settings/emails 에서 **Keep my email addresses private**를 켜고, 거기 표시되는 `...@users.noreply.github.com` 주소를 복사한다.
4. 이 폴더에서 PowerShell로 실행한다. 3번을 빼면 개인 메일이 커밋 기록에 공개된다.

```powershell
git init -b main
git rev-parse --show-toplevel
git config user.name "GitHub아이디"
git config user.email "복사한-noreply-주소"
git add .
git status
git commit -m "first version"
git log --format="%an <%ae> / %cn <%ce>"
git remote add origin https://github.com/GitHub아이디/저장소이름.git
git push -u origin main
```

- `rev-parse` 결과가 이 폴더(`.../ai-news-site`)가 아니면 멈춘다.
- `git status`에 올리면 안 되는 파일이 있는지 본다.
- `git log`에 나온 주소가 모두 noreply가 아니면 push하지 않는다.

5. 저장소의 **Settings → Pages → Source**를 **GitHub Actions**로 바꾼다.
6. **Actions → update-site → Run workflow**로 한 번 실행한다. (5번 전에 자동 실행된 것은 실패해도 된다.)
7. 주소: `https://GitHub아이디.github.io/저장소이름/`

## 새 소식 올리기

`picks/example.yaml`을 복사해 채우고 `draft` 줄을 지운다. 미리보기 후 올린다.

```powershell
D:\venvs\ai-news\Scripts\python.exe collect.py
```

```powershell
D:\venvs\ai-news\Scripts\python.exe build.py --drafts
```

미리보기 파일은 `preview/index.html`.

```powershell
git pull --rebase
git add picks/파일이름.yaml
git commit -m "add pick"
git push
```

공개 저장소이므로 `draft: true`인 글도 GitHub에서는 보인다.

## 문제가 생기면

- 첫 실행이 `collect.py`에서 실패: 로그의 출처 오류를 확인하고 `Run workflow`로 다시 실행한다.
- 갱신이 멈춤: Actions 탭에서 실패 기록을 본다. 60일간 저장소 활동이 없으면 예약 실행이 꺼지니 `Enable workflow`를 누른다.
- 사이트 하단의 "마지막 수집" 시각으로 갱신 여부를 확인한다.
- 예약 실행은 늦어지거나 건너뛸 수 있다. 급하면 `Run workflow`.
- 새 출처를 공개하려면 약관을 확인한 뒤 `feeds.yaml`의 `publish`, `terms`, `checked`를 적는다.

## 제목 번역

영어 원제는 그대로 두고 기계 번역을 함께 보여준다. 번역은 `translations/ko.json`에 쌓인다.

- 키 발급: Google AI Studio. 결제 수단을 연결하지 않으면 무료 등급이다. 무료 등급에 보낸 내용은 Google이 제품 개선에 쓰고 사람이 검토할 수 있다.
- 등록: 저장소 **Settings → Secrets and variables → Actions → New repository secret**, 이름 `GEMINI_API_KEY`. 키는 파일이나 채팅에 적지 않는다.
- 끄기: 그 비밀값을 지우면 새 번역이 멈춘다. 이미 번역한 것까지 숨기려면 `translations/ko.json`을 `{}`로 바꾼다.

## AI 도구·개발 자동 요약

`digest.py`가 하루에 최대 3건을 골라 `digests/YYYY-MM-DD.json`에 저장한다. RSS의 제목과 소개글만 Gemini(무료 등급)에 보낸다.

- 화면에는 "자동 요약, 직접 써보지 않음"으로 표시한다. 직접 쓴 글(`picks`)과 구분한다.
- 틀린 요약은 해당 날짜 파일에서 고치거나, `site.yaml`의 `hidden`에 주소를 넣어 내린다.
- TechCrunch RSS 약관에 AI 요약을 허용한다는 문구는 없다. 문제 제기가 오면 워크플로에서 `digest.py` 단계를 빼고 `digests`를 지운다.

## 게시판

글·댓글은 Supabase(무료 등급)에 저장하고 `board.html`이 직접 읽고 쓴다.

1. supabase.com에서 프로젝트를 만든다.
2. SQL Editor에 `board/schema.sql` 전체를 붙여넣고 Run.
3. `site.yaml`의 `board.url`, `board.key`(sb_publishable_ 키만)를 채우고 올린다.

- 글 지우기: Table Editor → posts에서 행 삭제(댓글도 함께 삭제). 잠시 숨기려면 `hidden` 체크.
- 도배 방지: 1분 3개, 하루 40개(한 접속 주소), 1시간 200개(전체). 링크는 거절. 신고 5번이면 숨김(한 접속 주소는 하루 5번까지 신고).
- 끄기: `board.url`과 `board.key`를 비우고 올린다. 데이터까지 막으려면 Supabase에서 프로젝트를 일시정지한다.

## 영상

`videos.py`가 `videos.yaml`의 공식 유튜브 채널에서 새 영상 목록을 받아 `videos/latest.json`에 저장하고, `videos.html`이 유튜브 재생기로 보여준다. 영상은 지우지 않고 쌓으며(`since` 이후), 화면에서는 이번 달은 주별, 지난 영상은 월별로 묶는다. 채널을 빼려면 `videos.yaml`에서 지운다. 영상 하나를 내리려면 `site.yaml`의 `hidden`에 시청 주소를 넣는다.

게시판 분류를 늘릴 때는 `templates/board.html`의 목록과 데이터베이스의 `posts_category_check`를 함께 바꾼다(예: `board/add-tool-category.sql`).

## 분야와 검색

`classify.py`의 단어 규칙이 기사·영상 제목에 분야와 회사를 붙이고, `templates/_filter.html`이 버튼과 검색창을 만든다. 잘못 분류되면 단어 목록을 고친다.

임원 영상은 `videos.yaml`의 `people` 이름이 제목·설명에 나온 것을 모은다. 인물이나 인터뷰 채널(`talks_only: true`)은 그 파일에서 늘리고 줄인다. GitHub 예약 실행은 늦거나 빠질 수 있으니 Actions 탭에서 `schedule` 실행이 있는지 가끔 확인한다.
