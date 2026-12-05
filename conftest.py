import os as _os, tempfile as _tempfile
_os.environ.setdefault("TRACE_DIR", _tempfile.mkdtemp(prefix="arcade-traces-"))
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "shared"))
