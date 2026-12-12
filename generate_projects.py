import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEMO_DIR = ROOT / "demo"
OUTPUT_FILE = ROOT / "projects-data.js"
VIDEO_EXTENSIONS = {".mp4", ".webm", ".ogg", ".ogv", ".mov", ".m4v"}


def main():
    if not DEMO_DIR.is_dir():
        raise FileNotFoundError(f"Demo folder not found: {DEMO_DIR}")

    project_folders = sorted(
        (folder for folder in DEMO_DIR.iterdir() if folder.is_dir()),
        key=lambda folder: folder.name.casefold(),
    )
    projects = []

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
            video = video_files[0].relative_to(ROOT).as_posix()

        projects.append(
            {
                "student": folder.name,
                "title": title,
                "video": video,
            }
        )

    generated_data = json.dumps(projects, ensure_ascii=True, indent=2)
    OUTPUT_FILE.write_text(
        f"window.PROJECTS = {generated_data};\n",
        encoding="utf-8",
    )
    print(f"Generated project data for {len(projects)} student folder(s).")


if __name__ == "__main__":
    main()
