# Where dcode keeps its own files. dcode is installed in editable mode, so the
# package stays in the cloned repo and these point there, whichever folder you
# start dcode in.
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the cloned repo
ENV_FILE = ROOT / '.env'
CHAT_DIR = ROOT / 'chat-history'
