"""交付前端到端联调：真实 FastAPI 服务 + 真实 LLM。

用法（在项目根目录）：

    # 1. 只灌样例视频，不调 LLM
    .venv/bin/python -m scripts.e2e.practice_e2e seed

    # 2. 起真实服务 + 真实 LLM，跑 generate / grade / review
    LLM_PROVIDER=real \
    LLM_BASE_URL=https://api.deepseek.com \
    LLM_MODEL=deepseek-chat \
    LLM_API_KEY=$DEEPSEEK_API_KEY \
    LLM_RESPONSE_FORMAT=json_object \
    .venv/bin/python -m scripts.e2e.practice_e2e run --videos 2

    # 3. 不烧钱先验证脚本链路（Fake LLM）
    .venv/bin/python -m scripts.e2e.practice_e2e run --videos 2 --fake

数据集：`data/mbz_sample_videos.json`（videoId / 标题来自平台实测，课件按课程主题构造）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
# 优先本地可覆盖副本（data/ 已 gitignore），没有再回退仓库内置副本
DATA_CANDIDATES = (
    ROOT / "data" / "mbz_sample_videos.json",
    ROOT / "scripts" / "e2e" / "fixtures" / "mbz_sample_videos.json",
)
HOST = "127.0.0.1"
PORT = 8001
BASE = f"http://{HOST}:{PORT}/api/v1"


def _load_sample() -> dict[str, Any]:
    for path in DATA_CANDIDATES:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    raise SystemExit(f"缺少数据集：{DATA_CANDIDATES[0]} 或 {DATA_CANDIDATES[1]}")


def seed() -> None:
    """把样例视频写进业务库（Video 表），供 D-18 从 content_md 读出题。"""

    from shared.infrastructure.db.models import Chapter, Course, Video
    from shared.infrastructure.db.session import SessionLocal, init_db

    sample = _load_sample()
    course = sample["course"]
    init_db()
    with SessionLocal() as session:
        if session.get(Course, course["courseId"]) is None:
            session.add(
                Course(
                    course_id=course["courseId"],
                    title=course["courseTitle"],
                    subject_level1="人工智能",
                )
            )
        chapter_id = course["chapterId"]
        if session.get(Chapter, chapter_id) is None:
            session.add(
                Chapter(
                    chapter_id=chapter_id,
                    course_id=course["courseId"],
                    title="Transformer 热身赛",
                    sort_order=1,
                )
            )
        for item in sample["videos"]:
            row = session.get(Video, item["videoId"])
            if row is None:
                session.add(
                    Video(
                        video_id=item["videoId"],
                        chapter_id=chapter_id,
                        course_id=course["courseId"],
                        title=item["title"],
                        duration_seconds=item.get("durationSeconds") or 0,
                        content_md=item["courseDocument"],
                        summary=item.get("summary"),
                    )
                )
            else:
                row.title = item["title"]
                row.content_md = item["courseDocument"]
                row.summary = item.get("summary")
        session.commit()
    print(f"seed ok: {len(sample['videos'])} 个视频已写入 data/mbz.db")


def _wait_health(client: httpx.Client, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if client.get(f"{BASE}/health").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    raise SystemExit("服务启动超时（20s），请检查 8001 端口是否被占用")


def _start_server(*, fake: bool, timeout: int) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "sqlite:///./data/mbz.db")
    if fake:
        env["LLM_PROVIDER"] = "fake"
    env.setdefault("LLM_TIMEOUT", str(timeout))
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "contexts.self_practice.interface.dev_app:app",
            "--host",
            HOST,
            "--port",
            str(PORT),
            "--log-level",
            "warning",
        ],
        cwd=ROOT,
        env=env,
    )


def _build_answers(practice_id: str, questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """从 DB 读参考答案构造作答，验证「答对得满分」的判分链路。

    出题响应按防作弊要求不含答案，所以这里直接读 `practice_question`：
    - indefinite / code：直接用参考答案，必然判对；
    - essay / scenario：把 rubric 要点拼成一段话，交给 LLM 批改。
    """
    from sqlalchemy import select

    from shared.infrastructure.db.models import PracticeQuestion
    from shared.infrastructure.db.session import SessionLocal

    references: dict[str, dict[str, Any]] = {}
    with SessionLocal() as session:
        rows = session.scalars(
            select(PracticeQuestion).where(PracticeQuestion.practice_id == practice_id)
        ).all()
        for row in rows:
            references[row.question_id] = dict(row.reference_answer or {})

    answers: list[dict[str, Any]] = []
    for question in questions:
        question_id = question["questionId"]
        reference = references.get(question_id) or {}
        if question["type"] in {"indefinite", "code"}:
            answer = reference.get("answer")
        else:
            points = reference.get("points") or []
            answer = "；".join(str(point) for point in points) if points else "我的作答"
        answers.append({"questionId": question_id, "answer": answer})
    return answers


def _print(payload: dict[str, Any], *, head: int = 2) -> None:
    data = payload.get("data") or {}
    print(
        json.dumps(
            {k: v for k, v in data.items() if k not in {"questions", "results"}},
            ensure_ascii=False,
        )
    )
    for question in (data.get("questions") or [])[:head]:
        print("  Q:", json.dumps(question, ensure_ascii=False)[:220])


def run(*, videos: int, fake: bool, timeout: int) -> None:
    sample = _load_sample()
    course = sample["course"]
    selected = sample["videos"][:videos]
    student_id = f"stu_e2e_{int(time.time())}"
    payload = {
        "studentId": student_id,
        "courseId": course["courseId"],
        "courseTitle": course["courseTitle"],
        "videos": [{"videoId": item["videoId"], "title": item["title"]} for item in selected],
    }

    proc = _start_server(fake=fake, timeout=timeout)
    started = time.time()
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout + 30.0, connect=10.0)) as client:
            _wait_health(client)
            print(f"[generate] {len(selected)} 个视频，LLM={'fake' if fake else 'real'}")
            t0 = time.time()
            response = client.post(f"{BASE}/practice/generate", json=payload)
            elapsed = time.time() - t0
            print(f"  status={response.status_code} 耗时={elapsed:.1f}s")
            body = response.json()
            if response.status_code != 200:
                print("  错误：", json.dumps(body, ensure_ascii=False)[:600])
                raise SystemExit(1)
            data = body["data"]
            questions = data["questions"]
            by_type: dict[str, int] = {}
            for question in questions:
                by_type[question["type"]] = by_type.get(question["type"], 0) + 1
            print(f"  practiceId={data['practiceId']} 题目数={len(questions)} 题型={by_type}")
            print(f"  warnings={data['warnings']}")
            _print(body)
            assert "referenceAnswer" not in json.dumps(questions, ensure_ascii=False), (
                "出题响应泄露参考答案"
            )

            practice_id = data["practiceId"]
            if not questions:
                print("  （Fake 模式没有预设题目；真实模式请不带 --fake）")
                return
            answers = _build_answers(practice_id, questions)

            print(f"[grade] {len(answers)} 条作答")
            t0 = time.time()
            graded = client.post(
                f"{BASE}/practice/grade",
                json={"practiceId": practice_id, "answers": answers},
            )
            print(f"  status={graded.status_code} 耗时={time.time() - t0:.1f}s")
            body = graded.json()
            if graded.status_code != 200:
                print("  错误：", json.dumps(body, ensure_ascii=False)[:600])
                raise SystemExit(1)
            result = body["data"]
            print(
                f"  total={result['totalScore']} full={result['fullScore']} "
                f"correct={result['correctCount']} count={result['questionCount']}"
            )
            print(f"  results 条数={len(result['results'])}")
            manual = [item for item in result["results"] if item["isCorrect"] is None]
            print(f"  转人工={len(manual)}")

            print("[review]")
            reviewed = client.get(f"{BASE}/practice/{practice_id}")
            review = reviewed.json()["data"]
            print(
                f"  status={reviewed.status_code} status={review['status']} "
                f"correctCount={review['correctCount']} startedAt={review['startedAt']}"
            )
            assert review["questions"], "回顾没有题目"
            assert review["questions"][0].get("referenceAnswer"), "已提交回顾缺少参考答案"

            print(f"\nE2E OK，总耗时 {time.time() - started:.1f}s")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description="练习闭环交付前联调")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="写入样例视频到 data/mbz.db")
    run_parser = sub.add_parser("run", help="起服务并跑 generate/grade/review")
    run_parser.add_argument("--videos", type=int, default=2, help="使用的视频数（控成本）")
    run_parser.add_argument("--fake", action="store_true", help="用 FakeLLMAdapter，不烧钱")
    run_parser.add_argument("--timeout", type=int, default=90, help="单次 LLM 超时秒数")
    args = parser.parse_args()

    if args.command == "seed":
        seed()
    else:
        run(videos=args.videos, fake=args.fake, timeout=args.timeout)


if __name__ == "__main__":
    main()
