"""Redirect prior regression harnesses without modifying their checked-in evidence."""
import importlib.util
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
CAPTURE=Path(__file__).parent
kind=sys.argv[1]
if kind=='security':
    source=ROOT/'captures/m1-1-security-2026-10-04/smoke.py'
elif kind=='lifecycle':
    source=ROOT/'captures/m1-2-outcomes-2026-10-04/smoke.py'
elif kind=='browser':
    support=ROOT/'captures/m1-2-outcomes-2026-10-04/smoke.py'
    spec=importlib.util.spec_from_file_location('smoke',support)
    assert spec and spec.loader
    module=importlib.util.module_from_spec(spec)
    sys.modules['smoke']=module
    spec.loader.exec_module(module)
    source=ROOT/'captures/m1-2-outcomes-2026-10-04/browser_journey.py'
else:
    raise ValueError('unknown harness')
spec=importlib.util.spec_from_file_location('prior_'+kind,source)
assert spec and spec.loader
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.CAPTURE=CAPTURE/('regression-'+kind)
module.CAPTURE.mkdir(parents=True,exist_ok=True)
module.main()
