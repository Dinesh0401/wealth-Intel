"""Enforce the dependency rule for pure domain and use-case modules."""
import ast
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"src"/"wealthintel"
ALLOWED={"dataclasses","datetime","decimal","enum","typing","uuid","re","urllib","hashlib","hmac","abc","collections","math","functools","itertools","statistics","operator","types","__future__","wealthintel"}

def test_domain_and_application_dependencies():
    paths=list(ROOT.glob("modules/*/domain.py"))+list(ROOT.glob("modules/*/application.py"))+list(ROOT.glob("shared/*.py"))
    assert len(paths)>=9
    violations=[]
    for p in paths:
        for n in ast.walk(ast.parse(p.read_text())):
            if isinstance(n,ast.Import):
                imports=[a.name for a in n.names]
            elif isinstance(n,ast.ImportFrom):
                imports=[n.module or ""]
            else:
                continue
            for name in imports:
                root=name.split(".")[0]
                if (root and root not in ALLOWED) or "adapters" in name.split(".") or name.endswith("bootstrap"):
                    violations.append(f"{p.relative_to(ROOT)}:{n.lineno}: {name}")
                if p.name=="domain.py" and (name.endswith("application") or ".application." in name.split(".")):
                    violations.append(f"{p.relative_to(ROOT)}:{n.lineno}: domain imports application")
    assert not violations,violations
