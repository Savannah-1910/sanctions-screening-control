"""Run the whole pipeline in order: python run_all.py"""
import runpy
import sys
from pathlib import Path

SRC = Path(__file__).parent / "src"
sys.path.insert(0, str(SRC))
for step in ["step1_load_sanctions", "step2_make_customers", "step3_screen", "step4_disposition",
             "step5_completeness", "step6_control_test", "step7_kyc_refresh", "step8_report"]:
    print(f"\n=== {step} ===")
    runpy.run_path(str(SRC / f"{step}.py"), run_name="__main__")
