"""Probes that add package-file imports, new modules, and other-library imports. Each must break a contract."""
import os, pathlib, subprocess, shutil, gen
holes=0; n=0
for f in ("cases.txt",):
    for line in open(f):
        if not line.strip() or line.startswith("#"): continue
        name,*edits=line.split()
        n+=1
        d=pathlib.Path("probe");
        if d.exists(): shutil.rmtree(d)
        gen.build(d)
        for e in edits:
            if "=" not in e: print("SKIPPED TOKEN", name, e); continue
            mod,imp=e.split("=",1); parts=mod.split("."); p=d/"capex_engine"
            for x in parts[:-1]:
                p=p/x; p.mkdir(exist_ok=True)
                if not (p/"__init__.py").exists(): (p/"__init__.py").touch()
            l=("import capex_engine"+imp) if imp.startswith(".") else (("import "+imp) if imp else "")
            with open(p/(parts[-1]+".py"),"a") as fh: fh.write(l+"\n")
        out=subprocess.run(["uvx","--from","import-linter","lint-imports"],capture_output=True,text=True,env=dict(os.environ,PYTHONPATH="probe",COLUMNS="300"))
        if out.returncode==0:
            holes+=1; print("NOT CAUGHT", line.strip())
print(n,"probes,",holes,"not caught")
