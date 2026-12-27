"""저장된 HTTP 바이트만으로 같은 MCP 도구 결과를 재현한다."""
import subprocess
import sys
from pathlib import Path


def test_recorded_network_tools():
    script = Path(__file__).resolve().parents[1] / "scripts" / "record_network_samples.py"
    subprocess.run([sys.executable, str(script), "--replay"], check=True)
