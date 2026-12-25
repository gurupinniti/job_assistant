import os
import sys
import tempfile
from pathlib import Path

os.environ["JOBLARK_DATA_DIR"] = tempfile.mkdtemp(prefix="joblark-test-")
os.environ["JOBLARK_TOKEN"] = "test-token"
os.environ["JOBLARK_HEADLESS"] = "1"
os.environ["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
for name in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "SERPER_API_KEY"):
    os.environ.pop(name, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
