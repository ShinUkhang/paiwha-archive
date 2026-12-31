#!/usr/bin/env python3
"""구글 드라이브 제출 폴더를 읽어 data/archive.json 을 갱신한다. (표준 라이브러리만 사용)

- 「학년_과목_교사명」 폴더마다 결과보고서(hwpx)를 읽어 수업 카드 하나를 만든다.
- 학생 개인정보가 담길 수 있는 파일(활동사진, 합의서, 학생별 피드백 등)은 싣지 않는다.
- 드라이브에서 폴더가 사라져도 카드는 남긴다. 내리려면 config.json 의 hide 에 폴더 이름을 적는다.
"""
import datetime, hashlib, html, io, json, os, pathlib, re, sys, urllib.request, zipfile
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CONFIG = json.loads((DATA / "config.json").read_text("utf-8"))
OUT = DATA / "archive.json"
# 폴더와 문서의 주소는 공개 파일에 적지 않는다. GitHub 에서는 Secrets, 내 컴퓨터에서는 .env.local 에서 읽는다.
_env = ROOT / ".env.local"
ENV = dict(l.split("=", 1) for l in _env.read_text().split()) if _env.exists() else {}
FOLDER_ID = os.environ.get("DRIVE_FOLDER_ID") or ENV.get("DRIVE_FOLDER_ID", "")
LINK_DOC_ID = os.environ.get("LINK_DOC_ID") or ENV.get("LINK_DOC_ID", "")
MAX_REPORT = 120 * 1024 * 1024

# 목록에 싣지 않을 파일
PRIVATE = re.compile(r"사진|보고서|학생별|피드백|합의서|협상 과정|명단|출석|에세이|소감|게시판|참여|결과화면|결과법안"
                     r"|활동 ?결과물|수업 ?결과물|코드|Code\.gs|\.gs$|웹앱소스", re.I)
# 이미지는 수업자료로 볼 수 있는 것만
IMAGE_OK = re.compile(r"활동지|분포|안내문|포스터|악보")
COVER = re.compile(r"첫 ?화면|표지|메인")
GROUPS = [("국어", "국어|문학|화법|독서|작문|언어"), ("영어", "영어"), ("수학", "수학|미적분|기하|확률"),
          ("과학", "과학|물질|세포|역학|에너지|생명|화학|물리|지구"), ("사회", "사회|역사|한국사|지리|윤리|경제|정치"),
          ("정보", "정보|파이썬|프로그래밍|인공지능|데이터"), ("예술·체육", "음악|미술|체육|연주|무용")]


def fetch(url, limit=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read(limit + 1) if limit else r.read()
    if limit and len(data) > limit:
        raise ValueError("파일이 너무 큽니다")
    return data


def key(drive_id):
    """드라이브 폴더 ID 가 공개 데이터에 드러나지 않게 바꾼다."""
    return hashlib.sha256(drive_id.encode()).hexdigest()[:12]


def list_folder(fid):
    page = fetch(f"https://drive.google.com/embeddedfolderview?id={fid}#list").decode("utf-8")
    items = []
    for b in page.split('<div class="flip-entry" ')[1:]:
        icon = re.search(r'type/([\w./+-]+)"', b)
        mod = re.search(r'flip-entry-last-modified"><div>(.*?)</div>', b)
        items.append({
            "id": re.search(r'id="entry-([\w-]+)"', b).group(1),
            "title": html.unescape(re.search(r'flip-entry-title">(.*?)</div>', b).group(1)).strip(),
            "folder": "/folders/" in re.search(r'href="([^"]+)"', b).group(1),
            "mime": icon.group(1) if icon else "",
            "mod": mod.group(1) if mod else "",
        })
    return items


def walk(fid, path=()):
    for it in list_folder(fid):
        if it["folder"]:
            yield from walk(it["id"], path + (it["title"],))
        else:
            yield {**it, "path": path}


def download(fid, limit=None):
    return fetch(f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t", limit)


# ---------- 결과보고서(hwpx) 읽기 ----------
def local(e):
    return e.tag.rsplit("}", 1)[-1]


def cell_text(tc):
    lines = []
    for p in tc.iter():
        if local(p) == "p":
            t = "".join("".join(x.itertext()) for r in p if local(r) == "run" for x in r if local(x) == "t").strip()
            if t:
                lines.append(t)
    return "\n".join(lines)


def read_report(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    rows, urls = [], []
    for n in sorted(z.namelist()):
        if re.fullmatch(r"Contents/section\d+\.xml", n):
            xml = z.read(n).decode("utf-8")
            urls += re.findall(r"https?://[^\s<>\"&;,）)]+", xml)
            for tr in ET.fromstring(xml).iter():
                if local(tr) == "tr":
                    rows.append([cell_text(c) for c in tr if local(c) == "tc"])
    d = {}
    for r in rows:
        for k, v in zip(r[::2], r[1::2]) if len(r) == 4 and r[0] not in ("도입", "전개", "정리") else [(r[0], r[1])] if len(r) == 2 else []:
            d.setdefault(re.sub(r"\s", "", k), v)
    flow = [{"step": r[0], "act": r[1], "ai": r[2], "time": r[3].replace("\n", " ")}
            for r in rows if len(r) == 4 and r[0] in ("도입", "전개", "정리")]
    return d, flow, urls


def clean(t):
    """양식의 안내 문구만 남은 칸은 빈칸으로 본다."""
    t = (t or "").strip()
    if re.fullmatch(r"\((예:|이 수업에서|실제 사용한|학생 소감|AI 활용 전|도구 사용|다른 선생님께).*\)", t, re.S):
        return ""
    return t


def tools(t):
    found = []
    for mark, name, etc in re.findall(r"(√\s*☐|[☑✔■√]|☐)?\s*(Claude|ChatGPT|Replit|CapCut|Suno|기타)(?:\s*\(([^)]*)\))?", t or ""):
        etc = etc.strip()
        if name == "기타":
            for x in re.split(r"[·,]", etc):
                x = x.strip()
                if x:
                    found.append({"제미나이": "Gemini", "구글 스프레드시트": "Google 시트"}.get(x, x))
        elif mark != "☐":
            found.append(name)
    return list(dict.fromkeys(found))


# ---------- 카드 만들기 ----------
def parse_name(name):
    parts = [p.strip() for p in (name.split("_") if "_" in name else name.split())]
    m = re.match(r"([\d,·\s]+)학년", name)
    if len(parts) < 3 or not m:
        return None
    return re.findall(r"\d", m.group(1)), " ".join(parts[1:-1]), parts[-1]


def kind(f):
    m, t = f["mime"], f["title"].lower()
    for k, pat in (("영상", r"video|\.mp4$|\.mov$"), ("음원", r"audio|\.mp3$|\.wav$"), ("이미지", r"image|\.png$|\.jpe?g$"),
                   ("PDF", r"\.pdf$"), ("한글", r"\.hwpx?$"), ("슬라이드", r"presentation|\.pptx?$"),
                   ("문서", r"document|\.docx?$"), ("시트", r"spreadsheet|\.xlsx?$")):
        if re.search(pat, m + " " + t):
            return k
    return "파일"


def make_links(urls, old):
    links, seen = [], set()
    known = {l["url"]: l["label"] for l in (old or {}).get("links", [])}
    for u in urls:
        u = re.sub(r"[?&]utm_source=[^&]*", "", html.unescape(u))
        # 교사용 관리 화면과 드라이브 폴더는 싣지 않는다
        if u in seen or "view=teacher" in u or "drive.google.com" in u or re.search(r"hancom|owpml|w3\.org|idpf|purl\.org", u):
            continue
        seen.add(u)
        label = CONFIG["linkLabels"].get(u) or known.get(u)
        if not label:
            try:
                t = re.search(r"<title>([^<]+)", fetch(u, 5_000_000).decode("utf-8", "ignore"))
                label = html.unescape(t.group(1)).strip() if t else ""
            except Exception as e:
                print("  링크 확인 실패:", u[:60], e)
        links.append({"label": label or "수업 웹페이지", "url": u})
    return links


def make_cover(files, opt):
    if opt.get("coverFile"):
        return opt["coverFile"]
    pats = [re.compile(opt["cover"])] if opt.get("cover") else [COVER]
    pick = next((f for f in files if kind(f) == "이미지" and any(p.search(f["title"]) for p in pats)), None) \
        or next((f for f in files if any(p.search(f["title"]) for p in pats) and kind(f) == "PDF"), None) \
        or next((f for f in files if kind(f) in ("PDF", "이미지") and not PRIVATE.search(f["title"])
                 and (kind(f) == "PDF" or IMAGE_OK.search(f["title"]))), None)
    if not pick:
        return ""
    rel = f"assets/covers/{pick['id']}.jpg"
    if not (ROOT / rel).exists():
        try:
            img = fetch(f"https://drive.google.com/thumbnail?id={pick['id']}&sz=w900", 8_000_000)
            if img[:2] != b"\xff\xd8" and img[:4] != b"\x89PNG":
                return ""
            (ROOT / rel).write_bytes(img)
        except Exception as e:
            print("  표지 실패:", e)
            return ""
    return rel


# ---------- 링크 문서(구글 문서) 읽기 ----------
def read_link_doc(old, today):
    """문서에서 웹 주소와 선생님 이름만 가져온다.

    문서에는 교사용 비밀번호나 학생에게 알리지 않는 메모가 섞일 수 있어 다른 글은 싣지도, 출력하지도 않는다.
    문서에서 지운 링크도 아카이브에는 남긴다. 내리려면 config.json 의 hide 에 주소를 적는다.
    """
    kept = {l["url"]: l for l in old if l["url"] not in CONFIG["hide"]}
    if not LINK_DOC_ID:
        return list(kept.values())
    try:
        text = fetch(f"https://docs.google.com/document/d/{LINK_DOC_ID}/export?format=txt", 3_000_000).decode("utf-8-sig")
    except Exception as e:
        print("링크 문서를 읽지 못해 기존 링크를 유지합니다:", type(e).__name__)
        return list(kept.values())
    teacher = ""
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r"([가-힣]{2,4})\s*(?:선생님|쌤|T\b)", line) or re.fullmatch(r"([가-힣]{3})", line)
        if m:
            teacher = m.group(1)
        for u in re.findall(r"https://[^\s<>\"')\]]+", line):
            if u in CONFIG["hide"] or re.search(r"view=teacher|admin|docs\.google\.com|drive\.google\.com", u):
                continue
            item = kept.get(u) or {"url": u, "title": "", "added": today}
            if not item["title"]:
                try:
                    t = re.search(r"<title[^>]*>([^<]+)", fetch(u, 5_000_000).decode("utf-8", "ignore"))
                    item["title"] = html.unescape(t.group(1)).strip() if t else ""
                except Exception as e:
                    print("  링크 확인 실패:", u[:60], e)
            item["teacher"] = teacher or item.get("teacher", "")
            kept[u] = item
    out = []
    for u, item in kept.items():
        extra = CONFIG.get("docItems", {}).get(u, {})
        out.append({**item, "group": extra.get("group", "수업 웹앱"), "subject": extra.get("subject", ""), "summary": extra.get("summary", ""), "cover": extra.get("cover", "")})
    print(f"문서 링크 {len(out)}건")
    return out


def main():
    prev = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"lessons": []}
    old = {l["id"]: l for l in prev["lessons"]}
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()
    top = [x for x in list_folder(FOLDER_ID) if x["folder"]]
    if not top:
        sys.exit("폴더 목록을 읽지 못했습니다. 드라이브 공유 설정을 확인하세요. 기존 데이터는 그대로 둡니다.")
    lessons, waiting = [], []
    for folder in top:
        name = folder["title"]
        parsed = parse_name(name)
        if not parsed or name.startswith("예시") or name in CONFIG["hide"]:
            continue
        grades, subject, teacher = parsed
        files = list(walk(folder["id"]))
        before = old.get(key(folder["id"]))
        report = next((f for f in files if f["title"].lower().endswith(".hwpx")
                       and ("보고서" in f["title"] or any("보고서" in p for p in f["path"]))), None)
        stamp = key(f"{report['id']}:{report['mod']}") if report else ""
        if before and before.get("stamp") == stamp:
            info = {k: before.get(k) for k in ("topic", "goal", "why", "standard", "tools", "date", "classes", "periods", "flow",
                                               "teacherUse", "studentUse", "prompt", "result", "effect", "hard", "tips", "links")}
        elif report:
            print("보고서 읽기:", name)
            try:
                d, flow, urls = read_report(download(report["id"], MAX_REPORT))
            except Exception as e:
                print("  보고서를 읽지 못함:", e)
                if before:
                    lessons.append(before)
                else:
                    waiting.append(name)
                continue
            g = lambda k: clean(d.get(k))
            info = {"topic": g("수업주제"), "goal": g("수업목표"), "why": g("AI활용이유"), "standard": g("관련성취기준"),
                    "tools": tools(d.get("활용도구")), "date": g("수업일자"), "classes": g("대상학급"), "periods": g("차시"),
                    "flow": flow, "teacherUse": g("교사가사용한방법"), "studentUse": g("학생이사용한방법"),
                    "prompt": g("대표프롬프트"), "result": g("결과물설명"), "effect": g("수업효과"),
                    "hard": g("어려웠던점"), "tips": g("개선및확산방안"), "links": make_links(urls, before)}
        else:
            info = {}
        if not info.get("topic"):
            waiting.append(name)
            continue
        mats, titles = [], set()
        for f in files:
            in_photos = any("사진" in p for p in f["path"])
            k = kind(f)
            if f is report or PRIVATE.search(f["title"]) or f["title"] in titles or (k in ("이미지", "영상") and in_photos) \
                    or (k == "이미지" and not IMAGE_OK.search(f["title"])) or f["title"].endswith((".txt", ".html")):
                continue
            titles.add(f["title"])
            mats.append({"title": f["title"], "kind": k, "url": f"https://drive.google.com/file/d/{f['id']}/view"})
        lessons.append({"id": key(folder["id"]), "folder": name, "grades": grades, "subject": subject, "teacher": teacher,
                        "group": next((g for g, p in GROUPS if re.search(p, subject)), "특강·프로젝트"),
                        **info, "files": mats, "cover": make_cover(files, CONFIG["lessons"].get(name, {})),
                        "added": (before or {}).get("added", today), "stamp": stamp})
    now = {l["id"] for l in lessons}
    current = {key(x["id"]) for x in top}
    for i, l in old.items():  # 드라이브에서 사라진 수업도 아카이브에는 남긴다
        if i not in now and i not in current and l["folder"] not in CONFIG["hide"]:
            lessons.append(l)
    OUT.write_text(json.dumps({"checked": today, "submitUrl": CONFIG["submitUrl"], "links": read_link_doc(prev.get("links", []), today),
                               "lessons": lessons},
                              ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"수업 {len(lessons)}건 저장")
    if waiting:
        print("보고서 내용이 아직 없는 폴더:", ", ".join(waiting))


if __name__ == "__main__":
    main()
