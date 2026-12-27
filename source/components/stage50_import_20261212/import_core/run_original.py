"""No observer. Opt-in rejection/cleanup hooks alone; original compact unchanged."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from diagnostic_runner import cli
if __name__=='__main__':raise SystemExit(cli('original'))
