import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEMO_DIR = ROOT / "demo"
OUTPUT_FILE = ROOT / "projects-data.js"
VIDEO_EXTENSIONS = {".mp4", ".webm", ".ogg", ".ogv", ".mov", ".m4v"}
MAX_VIDEO_BYTES = 4 * 1024 * 1024

TOPIC_RULES = (
    (
        "3D Vision & Spatial Computing",
        ("3d", "3d scan", "spatial", "point cloud"),
    ),
    (
        "Long-Document Processing",
        ("annual report", "lease", "statute", "long document", "financial filing"),
    ),
    (
        "Visual Intelligence & Generation",
        (
            "image generation",
            "text-to-image",
            "outdoor photos",
            "facial motion generation",
            "hdr image",
            "vision-guided",
        ),
    ),
    (
        "Evaluation, Reliability & Security",
        ("vulnerability", "vuln", "root cause", "distractor susceptibility"),
    ),
    (
        "Agentic Workflows & Creative Tools",
        ("course creation", "level design", "game companion", "multi-agent"),
    ),
)
DEFAULT_TOPIC = "Domain-Specific Assistants"
TOPIC_ORDER = (
    "Long-Document Processing",
    "Evaluation, Reliability & Security",
    "Agentic Workflows & Creative Tools",
    DEFAULT_TOPIC,
    "3D Vision & Spatial Computing",
    "Visual Intelligence & Generation",
)


def probe_duration(path):
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise RuntimeError("FFprobe is required to determine the video duration.")

    result = subprocess.run(
        [
            ffprobe,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not determine the duration of {path}.") from exc


def compress_video(path):
    if path.stat().st_size <= MAX_VIDEO_BYTES:
        return path

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError(
            "FFmpeg is required to compress videos over 4 MB. "
            "Install FFmpeg and ensure ffmpeg.exe is on PATH."
        )

    duration = probe_duration(path)
    if duration <= 0:
        raise RuntimeError(f"Invalid duration for {path}.")

    audio_bitrate_kbps = 96
    target_bytes = int(MAX_VIDEO_BYTES * 0.9)
    video_bitrate_kbps = max(
        32,
        int((target_bytes * 8 / duration - audio_bitrate_kbps * 1000) / 1000),
    )
    temp_path = path.with_name(f".{path.stem}.compressed.mp4")
    pass_log = path.with_name(f".{path.stem}.ffmpeg-pass")

    print(
        f"Compressing {path.relative_to(ROOT).as_posix()} "
        f"(~{video_bitrate_kbps} kbps video)...",
        file=sys.stderr,
    )

    for attempt in range(5):
        for pass_number in (1, 2):
            command = [
                ffmpeg,
                "-y",
                "-i", str(path),
                "-vf", "scale='min(1280,iw)':-2",
                "-c:v", "libx264",
                "-preset", "medium",
                "-b:v", f"{video_bitrate_kbps}k",
                "-pass", str(pass_number),
                "-passlogfile", str(pass_log),
                "-movflags", "+faststart",
            ]
            if pass_number == 1:
                command.extend(["-an", "-f", "mp4", os.devnull])
            else:
                command.extend(
                    ["-c:a", "aac", "-b:a", f"{audio_bitrate_kbps}k", str(temp_path)]
                )

            try:
                subprocess.run(command, check=True)
            except subprocess.CalledProcessError as exc:
                temp_path.unlink(missing_ok=True)
                raise RuntimeError(f"FFmpeg failed while compressing {path}.") from exc

        for suffix in ("-0.log", "-0.log.mbtree", ".log", ".log.mbtree"):
            pass_file = Path(f"{pass_log}{suffix}")
            pass_file.unlink(missing_ok=True)

        if temp_path.stat().st_size <= MAX_VIDEO_BYTES:
            break

        output_size = temp_path.stat().st_size
        temp_path.unlink()
        if attempt == 4 or video_bitrate_kbps == 32:
            raise RuntimeError(
                f"Could not compress {path} below 4 MB after retrying."
            )
        video_bitrate_kbps = max(
            32,
            int(video_bitrate_kbps * MAX_VIDEO_BYTES / output_size * 0.9),
        )

    if path.suffix.casefold() == ".mp4":
        try:
            temp_path.replace(path)
            return path
        except PermissionError:
            compressed_path = path.with_name(f"{path.stem}.compressed.mp4")
            temp_path.replace(compressed_path)
            print(
                f"Warning: {path.name} is locked; using {compressed_path.name}.",
                file=sys.stderr,
            )
            return compressed_path

    final_path = path.with_suffix(".mp4")
    temp_path.replace(final_path)
    path.unlink()
    return final_path


def classify_topic(title):
    normalized_title = title.casefold()
    for topic, keywords in TOPIC_RULES:
        if any(keyword in normalized_title for keyword in keywords):
            return topic
    return DEFAULT_TOPIC


def main():
    if not DEMO_DIR.is_dir():
        raise FileNotFoundError(f"Demo folder not found: {DEMO_DIR}")

    project_folders = sorted(
        (folder for folder in DEMO_DIR.iterdir() if folder.is_dir()),
        key=lambda folder: folder.name.casefold(),
    )
    projects_by_topic = {}

    for folder in project_folders:
        files = sorted(
            (path for path in folder.rglob("*") if path.is_file()),
            key=lambda path: path.as_posix().casefold(),
        )
        title_files = [path for path in files if path.suffix.casefold() == ".txt"]
        title_file = next(
            (path for path in title_files if path.name.casefold() == "title.txt"),
            title_files[0] if title_files else None,
        )
        video_files = [
            path for path in files if path.suffix.casefold() in VIDEO_EXTENSIONS
        ]
        generated_videos = [
            path
            for path in video_files
            if path.name.casefold().endswith(".compressed.mp4")
        ]
        if generated_videos:
            video_files = generated_videos

        title = ""
        if title_file is None:
            print(f"Warning: {folder.name} has no .txt title file.", file=sys.stderr)
        else:
            title = title_file.read_text(encoding="utf-8-sig").strip()
            if not title:
                print(f"Warning: {title_file} is empty.", file=sys.stderr)

        video = None
        if not video_files:
            print(f"Warning: {folder.name} has no supported video file.", file=sys.stderr)
        else:
            if len(video_files) > 1:
                print(
                    f"Warning: {folder.name} has multiple videos; using {video_files[0].name}.",
                    file=sys.stderr,
                )
            video_path = compress_video(video_files[0])
            video = video_path.relative_to(ROOT).as_posix()

        topic = classify_topic(title)
        projects_by_topic.setdefault(topic, []).append(
            {"student": folder.name, "title": title, "video": video}
        )

    categories = [
        {"topic": topic, "projects": projects_by_topic[topic]}
        for topic in TOPIC_ORDER
        if topic in projects_by_topic
    ]
    generated_data = json.dumps(categories, ensure_ascii=True, indent=2)
    OUTPUT_FILE.write_text(
        f"window.PROJECT_CATEGORIES = {generated_data};\n",
        encoding="utf-8",
    )
    project_count = sum(len(category["projects"]) for category in categories)
    print(f"Generated project data for {project_count} student folder(s).")


if __name__ == "__main__":
    main()
