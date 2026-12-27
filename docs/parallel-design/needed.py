"""Imports the design needs. Each must PASS all contracts."""
import os, pathlib, subprocess, shutil, gen
bad=n=0
for line in open("needed.txt"):
    name,*edits=line.split(); n+=1
    d=pathlib.Path("probe")
    if d.exists(): shutil.rmtree(d)
    gen.build(d)
    for e in edits:
        mod,imp=e.split("=",1); parts=mod.split("."); p=d/"capex_engine"
        for x in parts[:-1]: p=p/x
        l=("import capex_engine"+imp) if imp.startswith(".") else ("from __future__ import annotations" if imp=="__future__" else "import "+imp)
        f=p/(parts[-1]+".py"); f.write_text(l+"\n"+f.read_text())
    out=subprocess.run(["uvx","--from","import-linter","lint-imports"],capture_output=True,text=True,env=dict(os.environ,PYTHONPATH="probe",COLUMNS="300"))
    if out.returncode!=0:
        bad+=1; print("BLOCKED", line.strip(), [l[:70] for l in out.stdout.splitlines() if " BROKEN" in l], out.stdout[-200:] if "kept," not in out.stdout else "")
print(n,"needed-import cases,",bad,"blocked")
