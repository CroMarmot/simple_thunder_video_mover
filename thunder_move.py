# thunder_move.py powered by ali-tongyiqianwen
import shutil
import time
import logging
from pathlib import Path
from typing import List, Set, Optional
from datetime import datetime

import typer
from rich.console import Console

app_name = "thunder_move"

app = typer.Typer()
console = Console()

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".flv", ".wmv", ".webm", ".ts", ".m4v"}

# 全局：记录所有已成功移动的文件夹
COMPLETED_FOLDERS: Set[Path] = set()

# 全局 logger，初始为 None
logger: Optional[logging.Logger] = None


def setup_logger(log_file: str = "thunder_move.log") -> None:
    global logger
    logging.basicConfig(
        filename=log_file,
        filemode="a",
        format="%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s",
        level=logging.INFO,
        encoding="utf-8",
    )
    logger = logging.getLogger(app_name)


def log_info(msg: str) -> None:
    if logger:
        logger.info(msg)


def log_warning(msg: str) -> None:
    if logger:
        logger.warning(msg)


def log_error(msg: str) -> None:
    if logger:
        logger.error(msg)


def log_debug(msg: str) -> None:
    if logger:
        logger.debug(msg)


def is_file_locked(filepath: Path) -> bool:
    try:
        with open(filepath, "rb"):
            pass
        return False
    except IOError:
        return True


def classify_folder(folder: Path, max_videos_cnt: int) -> str:
    if not folder.is_dir():
        return "other"

    files = [f for f in folder.iterdir() if f.is_file()]
    if not files:
        return "other"

    torrent_files = [f for f in files if f.suffix.lower() == ".torrent"]
    if len(torrent_files) != 1:
        return "other"

    non_torrent = [f for f in files if f.suffix.lower() != ".torrent"]
    if not non_torrent or len(non_torrent) > max_videos_cnt:
        return "other"

    xltd_files = []
    video_files = []

    for f in non_torrent:
        if f.suffix.lower() in VIDEO_EXTS:
            video_files.append(f)
        elif f.suffix == ".xltd":
            fname_lower = f.name.lower()
            if any(fname_lower.endswith(ext + ".bt.xltd") for ext in VIDEO_EXTS):
                xltd_files.append(f)
            else:
                return "other"
        else:
            return "other"

    if xltd_files:
        return "waiting"
    elif video_files and len(video_files) == len(non_torrent):
        if all(not is_file_locked(v) for v in video_files):
            return "complete"

    return "other"


def resolve_collision(target_dir: Path, filename: str) -> Path:
    dest = target_dir / filename
    if not dest.exists():
        return dest

    stem = Path(filename).stem
    suffix = Path(filename).suffix
    i = 1
    while True:
        candidate = target_dir / f"{stem}_{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def move_videos_to_parent(video_paths: List[Path], target_dir: Path) -> bool:
    for video in video_paths:
        dest = resolve_collision(target_dir, video.name)
        if dest.name != video.name:
            log_warning(f"Name collision resolved: {video.name} → {dest.name}")
        try:
            shutil.move(str(video), str(dest))
            log_info(f"Moved: {video} → {dest}")
        except Exception as e:
            log_error(f"Failed to move {video} → {dest}: {e}")
            return False
    return True


def scan_and_move(target_dir: Path, max_videos_cnt: int) -> List[Path]:
    global COMPLETED_FOLDERS

    waiting_folders: List[Path] = []

    for subfolder in target_dir.iterdir():
        if not subfolder.is_dir() or subfolder in COMPLETED_FOLDERS:
            continue

        status = classify_folder(subfolder, max_videos_cnt)
        if status == "waiting":
            waiting_folders.append(subfolder)
        elif status == "complete":
            files = [f for f in subfolder.iterdir() if f.is_file()]
            videos = [f for f in files if f.suffix.lower() in VIDEO_EXTS]
            success = move_videos_to_parent(videos, target_dir)
            if success:
                COMPLETED_FOLDERS.add(subfolder)
                try:
                    subfolder.rmdir()
                    log_info(f"Removed empty folder: {subfolder}")
                except OSError as e:
                    log_debug(f"Could not remove folder {subfolder}: {e}")

    return waiting_folders


def display_status(last_scan_time: datetime, waiting: List[Path]) -> None:
    console.clear()
    title = f"[bold blue]thunder-video-mover[/bold blue] - Last scan: {last_scan_time.strftime('%Y-%m-%d %H:%M:%S')}"
    console.print(title, justify="center")
    console.print()

    console.print(f"[bold cyan]Waiting Folders ({len(waiting)}):[/bold cyan]")
    if waiting:
        for f in waiting:
            console.print(f"• {f.name}")
    else:
        console.print("—")

    console.print()
    if COMPLETED_FOLDERS:
        console.print(
            f"[bold green]Completed Folders ({len(COMPLETED_FOLDERS)}):[/bold green]"
        )
        for f in sorted(COMPLETED_FOLDERS, key=lambda x: x.name):
            console.print(f"• {f.name}")


@app.command()
def main(
    folder: str = typer.Argument(..., help="Thunder download folder"),
    max_videos_cnt: int = typer.Option(
        4,
        "--max-videos-cnt",
        "-m",
        help="Maximum number of video files allowed per torrent task",
        min=1,
        max=20,
    ),
    gap: int = typer.Option(60, "--gap", help="scan time gap (in seconds)", min=60),
    log: bool = typer.Option(
        False,
        "--log",
        help="Enable logging to 'thunder_move.log'",
    ),
    once: bool = typer.Option(
        False,
        "--once",
        help="Run once and exit (do not poll continuously)",
    ),
) -> None:
    target_dir = Path(folder).resolve()
    if not target_dir.exists():
        console.print(f"❌ Folder does not exist: {target_dir}", style="red")
        raise typer.Exit(code=1)

    # 初始化日志（如果启用）
    if log:
        setup_logger()
        console.print("📝 Logging enabled → thunder_move.log", style="dim")
    else:
        console.print("🔇 Logging disabled", style="dim")

    if once:
        console.print(
            "⚡ Running in --once mode: scanning once and exiting...", style="yellow"
        )
        waiting = scan_and_move(target_dir, max_videos_cnt)
        # 可选：显示结果（非必须，因无持续界面）
        console.print(
            f"✅ Completed one-time scan. Found {len(waiting)} waiting folders.",
            style="green",
        )
        return  # 直接退出

    # 否则进入轮询模式
    console.print(
        f"🕒 Polling mode: checking {target_dir} every {gap}s (max_videos={max_videos_cnt})...",
        style="cyan",
    )
    console.print()

    last_scan = datetime.now()
    while True:
        waiting = scan_and_move(target_dir, max_videos_cnt)
        display_status(last_scan, waiting)
        last_scan = datetime.now()
        time.sleep(gap)


if __name__ == "__main__":
    app()
