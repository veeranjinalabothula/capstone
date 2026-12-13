from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import textwrap
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "demo"
DEMO.mkdir(parents=True, exist_ok=True)

FFMPEG = shutil.which("ffmpeg")
if not FFMPEG:
    winget_root = (
        Path.home()
        / "AppData"
        / "Local"
        / "Microsoft"
        / "WinGet"
        / "Packages"
    )
    matches = list(winget_root.glob("Gyan.FFmpeg*/ffmpeg-9.1-full_build/bin/ffmpeg.exe"))
    if matches:
        FFMPEG = str(matches[0])
    else:
        raise RuntimeError("FFmpeg is not installed")
FFPROBE = shutil.which("ffprobe") or str(Path(FFMPEG).with_name("ffprobe.exe"))


def api(method: str, url: str, payload: dict | None = None) -> dict:
    response = httpx.request(method, url, json=payload, timeout=20.0)
    response.raise_for_status()
    return response.json()


def synthesize(text: str, wav_path: Path) -> None:
    escaped = text.replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$s.Rate = 0;"
        "$s.SetOutputToWaveFile('" + str(wav_path).replace("\\", "\\\\") + "');"
        "$s.Speak('" + escaped + "');"
        "$s.Dispose();"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("\n", "\\n")
    )


def create_segment(
    index: int,
    duration: int,
    title: str,
    body: str,
    narration: str,
) -> Path:
    wav = DEMO / f"segment-{index:02d}.wav"
    mp4 = DEMO / f"segment-{index:02d}.mp4"
    synthesize(narration, wav)

    wrapped = "\n".join(textwrap.wrap(body, width=68))
    title_text = escape_drawtext(title)
    body_text = escape_drawtext(wrapped)
    filter_text = (
        f"drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='{title_text}'"
        ":fontcolor=white:fontsize=44:x=(w-text_w)/2:y=70,"
        f"drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='{body_text}'"
        ":fontcolor=#e5e7eb:fontsize=28:x=80:y=180:line_spacing=16,"
        "drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='AI TECH CONSULTANT - LIVE DEMO'"
        ":fontcolor=#a5b4fc:fontsize=24:x=80:y=h-70"
    )

    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#111827:s=1280x720:r=30:d={duration}",
            "-i",
            str(wav),
            "-vf",
            filter_text,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-af",
            f"apad=pad_dur={duration}",
            "-t",
            str(duration),
            "-shortest",
            str(mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return mp4


def prepare_face_intro(source: Path) -> Path:
    narration = DEMO / "segment-01.wav"
    if not narration.exists():
        raise FileNotFoundError(f"Intro narration is missing: {narration}")
    output = DEMO / "face-intro.mp4"
    probe = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(source),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    source_has_audio = bool(probe.stdout.strip())
    command = [FFMPEG, "-y", "-i", str(source)]
    audio_input = "0:a:0"
    if not source_has_audio:
        command.extend(["-i", str(narration)])
        audio_input = "1:a:0"
    command.extend(
        [
            "-map",
            "0:v:0",
            "-map",
            audio_input,
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-af",
            "apad,atrim=duration=30",
            "-t",
            "30",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "24",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(output),
        ]
    )
    subprocess.run(command, check=True)
    return output


def media_duration(path: Path) -> int:
    probe = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return round(float(probe.stdout.strip()))


def assemble(segment_files: list[Path]) -> Path:
    concat = DEMO / "segments.txt"
    concat.write_text(
        "".join(f"file '{path.as_posix()}'\n" for path in segment_files),
        encoding="utf-8",
    )
    output = DEMO / "AI-Tech-Consultant-Demo.mp4"
    durations = [media_duration(path) for path in segment_files]
    filters = []
    concat_inputs = []
    for index, duration in enumerate(durations):
        filters.append(
            f"[{index}:v:0]scale=1280:720:force_original_aspect_ratio=decrease,"
            f"pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p,"
            f"setpts=PTS-STARTPTS[v{index}]"
        )
        filters.append(
            f"[{index}:a:0]aresample=48000,apad,atrim=duration={duration},"
            f"asetpts=PTS-STARTPTS[a{index}]"
        )
        concat_inputs.append(f"[v{index}][a{index}]")
    filters.append(
        f"{''.join(concat_inputs)}concat=n={len(segment_files)}:v=1:a=1[outv][outa]"
    )
    command = [FFMPEG, "-y"]
    for path in segment_files:
        command.extend(["-i", str(path)])
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[outv]",
            "-map",
            "[outa]",
            "-t",
            str(sum(durations)),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "24",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    subprocess.run(
        command,
    )
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the narrated project demo")
    parser.add_argument("--assemble-only", action="store_true")
    parser.add_argument("--face-source", type=Path)
    args = parser.parse_args()

    if args.assemble_only:
        segment_files = [DEMO / f"segment-{index:02d}.mp4" for index in range(1, 10)]
        missing = [path for path in segment_files if not path.exists()]
        if missing:
            raise FileNotFoundError(f"Missing demo segment: {missing[0]}")
        if args.face_source:
            prepare_face_intro(args.face_source)
    else:
        knowledge_health = api("GET", "http://127.0.0.1:8001/health")
        knowledge_query = api(
            "POST",
            "http://127.0.0.1:8001/query",
            {"question": "How do I enable search filters?", "limit": 3},
        )
        unknown_query = api(
            "POST",
            "http://127.0.0.1:8001/query",
            {"question": "quantum submarine anchoring protocol", "limit": 3},
        )
        inbox_draft = api(
            "POST",
            "http://127.0.0.1:3000/drafts",
            {"email": "How do I enable search filters on my website?"},
        )
        refund_draft = api(
            "POST",
            "http://127.0.0.1:3000/drafts",
            {"email": "Please cancel my annual plan and refund the unused months."},
        )

        meeting_a = (
            ROOT / "task3-meeting-to-scope" / "data" / "meeting-a.txt"
        ).read_text()
        meeting_c = (
            ROOT / "task3-meeting-to-scope" / "data" / "meeting-c-follow-up.txt"
        ).read_text()
        scope_initial = api(
            "POST",
            "http://127.0.0.1:8002/meetings/analyze",
            {
                "title": "Meeting A",
                "meeting_date": "2026-12-10",
                "kind": "initial",
                "text": meeting_a,
            },
        )
        scope_followup = api(
            "POST",
            "http://127.0.0.1:8002/meetings/analyze",
            {
                "project_id": scope_initial["project_id"],
                "title": "Meeting C - Follow-up",
                "meeting_date": "2026-12-12",
                "kind": "follow_up",
                "text": meeting_c,
            },
        )

        (DEMO / "api-results.json").write_text(
            json.dumps(
                {
                    "knowledge_health": knowledge_health,
                    "knowledge_query": knowledge_query,
                    "unknown_query": unknown_query,
                    "inbox_draft": inbox_draft,
                    "refund_draft": refund_draft,
                    "scope_initial": scope_initial,
                    "scope_followup": scope_followup,
                },
                indent=2,
            )
        )

        segments = [
            (
                30,
                "Assignment Introduction",
                "AI Tech Consultant\nThree connected tasks\nKnowledge, Inbox, and Meeting Scope",
                "Hello. This is a demo of the AI Tech Consultant capstone assignment. The project connects a Python Knowledge Brain, a strict TypeScript Inbox Agent, and a Python Meeting to Scope system.",
            ),
            (
                70,
                "Task 1 - Knowledge Brain",
                f"Health: {knowledge_health['status']}\nArticles: {knowledge_health['articles']}\nAPI: http://127.0.0.1:8001",
                "First, the Knowledge Brain answers questions from indexed product evidence. It exposes a typed API and returns citations, confidence, images, and human escalation.",
            ),
            (
                60,
                "Supported Knowledge Answer",
                f"Status: {knowledge_query['status']}\nAnswer: {knowledge_query['answer'][:240]}\nSources: {len(knowledge_query['sources'])}",
                "Here is a supported search-question answer. It comes from the search article and is returned with citation and source data.",
            ),
            (
                60,
                "Failure and Escalation",
                f"Status: {unknown_query['status']}\nNeeds human: {unknown_query['needs_human']}\nEscalation: {unknown_query['escalation_id']}",
                "Next is the required failure case. The system receives an unknown question, refuses to invent evidence, and creates an expert escalation.",
            ),
            (
                90,
                "Task 2 - Inbox Agent",
                f"Category: {inbox_draft['category']}\nRisk: {inbox_draft['risk']}\nApproval required: {inbox_draft['approvalRequired']}\nEvidence sources: {len(inbox_draft['evidence'])}",
                "The Inbox Agent calls the Knowledge Brain instead of duplicating knowledge logic. It classifies the email, drafts a grounded reply, and records evidence.",
            ),
            (
                60,
                "Safety - Refund Request",
                f"Category: {refund_draft['category']}\nRisk: {refund_draft['risk']}\nApproval required: {refund_draft['approvalRequired']}",
                "A refund request remains subject to human approval. The Inbox Agent does not promise a refund or execute a commercial action automatically.",
            ),
            (
                70,
                "Task 3 - Meeting to Scope",
                f"Project: {scope_initial['project_id']}\nRequirements: {len(scope_initial['scope']['requirements'])}\nLikely hours: {scope_initial['scope']['total_likely_hours']}\nStatus: {scope_initial['status']}",
                "The Meeting system stages a transcript into requirements, calls the Knowledge Brain for feasibility, estimates tasks, and keeps the proposal pending approval.",
            ),
            (
                60,
                "Follow-up Change Detection",
                f"Added: {len(scope_followup['change_report']['added'])}\nRemoved: {len(scope_followup['change_report']['removed'])}\nModified: {len(scope_followup['change_report']['modified'])}\nOut of scope: {len(scope_followup['change_report']['potentially_out_of_scope'])}",
                "The follow-up meeting is compared with the approved baseline. It identifies added, removed, modified, and potentially out-of-scope items.",
            ),
            (
                70,
                "Submission Summary",
                "Tests: Knowledge 4, Scope 5, Inbox 6\nLocal eval: 20/20 per task\nCrawl: 1718/1719 (one URL 404)\nEquivalent article: not recovered\nClaude comparison: not run\nRun: python run_all.py",
                "The project includes the fifty-email dataset, transcripts, automated tests, local evaluation results, and one-command startup. These are local results; the real Claude model comparison has not yet been run. The sitemap crawl stored 1,718 of 1,719 URLs. The remaining URL returns HTTP 404, and its related folder page contains only placeholder text rather than equivalent article content. This demo is generated from actual local API results.",
            ),
        ]

        segment_files = [
            create_segment(index, *segment)
            for index, segment in enumerate(segments, start=1)
        ]
        if args.face_source:
            prepare_face_intro(args.face_source)

    face_intro = DEMO / "face-intro.mp4"
    if face_intro.exists():
        segment_files[0] = face_intro
    print(assemble(segment_files))


if __name__ == "__main__":
    main()
