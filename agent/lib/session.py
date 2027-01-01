"""在工作区之外保存对话历史，供下次启动恢复。"""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from openai.types.responses import ResponseInputParam

from lib import workspace


def default_session_path() -> Path:
    state_dir = Path(os.environ.get("NAMI_STATE_DIR", "~/.ai-agent")).expanduser()
    path = (state_dir / "sessions" / "default.json").resolve()
    if path.is_relative_to(workspace.WORKSPACE):
        raise ValueError("会话文件必须放在工作区之外，请调整 NAMI_STATE_DIR。")
    return path


def load_session(path: Path) -> ResponseInputParam:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    return json.loads(text)


def save_session(path: Path, input_items: ResponseInputParam) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    # 新记录写完再替换旧文件，避免留下只写了一半的历史。
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        temporary_path = Path(file.name)
        try:
            json.dump(input_items, file, ensure_ascii=False, indent=2)
            file.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)
