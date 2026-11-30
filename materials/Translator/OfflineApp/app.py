"""Project tZ offline batch translator. Windows / Python 3.9."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time

from engine import LANGUAGES, OfflineModel, shielded_parts, valid_translation
from formats import LANGS, collect, export

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
class Stop(Exception):
    pass

class Controls:
    def __init__(self):
        self.active = sys.stdin.isatty() and os.name == "nt"
        self.paused = False

    def tick(self):
        if not self.active:
            return
        import msvcrt
        while True:
            if msvcrt.kbhit():
                key = msvcrt.getwch().lower()
                if key in ("p","з"," "):
                    self.paused = not self.paused
                    print("ПАУЗА. Пробіл — продовжити, Q — вийти." if self.paused else "Продовження.",flush=True)
                elif key in ("q","й"):
                    raise Stop
            if not self.paused:
                return
            time.sleep(0.10)

class Translator:
    def __init__(self, db, runtime, tick, device):
        self.db, self.runtime, self.tick, self.device = db, runtime, tick, device
        self.model = None
        db.execute("CREATE TABLE IF NOT EXISTS cache (src, dst, text, translated, PRIMARY KEY(src,dst,text))")

    def batch(self, src, dst, texts):
        pieces = [list(shielded_parts(value)) for value in texts]
        source_code = "en" if src=="EN" else LANGUAGES[src]
        dest_code = "en" if dst=="EN" else LANGUAGES[dst]
        found, pending = {}, []
        for part in dict.fromkeys(p.strip() for row in pieces for protected,p in row if not protected and any(c.isalpha() for c in p)):
            self.tick()
            row = self.db.execute("SELECT translated FROM cache WHERE src=? AND dst=? AND text=?",(src,dst,part)).fetchone()
            if row:
                found[part] = row[0]
            else:
                pending.append(part)
        for start in range(0,len(pending),12):
            self.tick()
            batch = pending[start:start+12]
            if dst=="STREW":
                values = [re.sub(r"[^\W\d_]+", "Strewberrie", p, flags=re.UNICODE) for p in batch]
            else:
                if self.model is None:
                    self.model = OfflineModel(self.runtime,self.device)
                values = self.model.translate(dest_code,batch,source_code) if source_code != dest_code else batch
                if dst in ("CN","CH"):
                    conv = self.model.simplified if dst=="CN" else self.model.traditional
                    values = [conv.convert(v) for v in values]
            with self.db:
                for part,v in zip(batch,values):
                    found[part] = v
                    self.db.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?,?)",(src,dst,part,v))
        outputs = []
        for row in pieces:
            output = ""
            for protected,part in row:
                if not protected and part.strip() in found:
                    output += part[:len(part)-len(part.lstrip())]+found[part.strip()].strip()+part[len(part.rstrip()):]
                else:
                    output += part
            outputs.append(output)
        return outputs

def merge(dest, data, note, name):
    for tab,entries in data.items():
        current = dest.setdefault(tab,{})
        for k,v in entries.items():
            if k in current and current[k] != v:
                note("Конфлікт у збірці",name,*tab,k,current[k],v)
            else:
                current[k]=v

def localize(name, incoming, earlier, baseline, langs, tr, note):
    result = {tab:dict(rows) for tab,rows in earlier.items()}
    for tab,rows in incoming.items():
        result.setdefault(tab,{}).update(rows)
    for cat in sorted({cat for _,cat in incoming}):
        keys = dict.fromkeys(k for (lang,c),rows in incoming.items() if c==cat for k in rows)
        origins = {}
        for k in keys:
            for lang in LANGS:
                rows = incoming.get((lang,cat),{})
                if lang != "STREW" and k in rows and rows[k].strip():
                    origins[k]=(lang,rows[k])
                    if lang!="EN": note("Джерело замість EN",name,cat,k,lang)
                    break
            if k not in origins and k in incoming.get(("EN",cat),{}):
                origins[k]=("EN",incoming[("EN",cat)][k])
        for lang in langs:
            tr.tick()
            dest = result.setdefault((lang,cat),{})
            pending = {}
            for k in keys:
                if k not in origins:
                    note("Немає джерела",name,cat,k)
                    continue
                src,value = origins[k]
                provided = incoming.get((lang,cat),{}).get(k)
                if provided is not None and valid_translation(lang,value,provided):
                    dest[k]=provided
                    continue
                previous = earlier.get((src,cat),{}).get(k)
                candidate = dest.get(k) if previous==value else None
                if previous is not None and previous!=value:
                    note("Оновлений оригінал",name,cat,k,previous,value)
                if candidate is None and baseline.get((src,cat),{}).get(k)==value:
                    candidate = baseline.get((lang,cat),{}).get(k)
                if candidate is not None and valid_translation(lang,value,candidate):
                    dest[k]=candidate
                    continue
                if k.startswith("HEADER_") or not value.strip():
                    dest[k]=value
                else:
                    pending.setdefault(src,[]).append((k,value))
            for src,items in pending.items():
                print(f"{name} | {cat} | {src} -> {lang} | {len(items)}",flush=True)
                for start in range(0,len(items),48):
                    group = items[start:start+48]
                    values = tr.batch(src,lang,[v for _,v in group])
                    for (k,v),out in zip(group,values):
                        if not valid_translation(lang,v,out,check_script=True):
                            note("Перевірити переклад (залишено оригінал)",name,lang,cat,k,v,out)
                            dest[k]=v
                        else:
                            dest[k]=out
                            if v==out and any(c.isalpha() for c in v):
                                note("Збіг з оригіналом",name,lang,cat,k,v)
    return result

def extras(source, target, tick, recursive=True):
    if not source.exists(): return
    paths = source.rglob("*") if recursive else source.iterdir()
    for directory in paths:
        if directory.name not in LANGS or not directory.is_dir(): continue
        for file in directory.iterdir():
            tick()
            if file.is_file() and (file.suffix.lower() not in (".json",".txt") or file.stem.lower() in ("language","credits_translator")):
                out=target/"JSON"/"Translate"/directory.name/file.name
                out.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(file,out)

def project(args, controls):
    tick=controls.tick
    root=args.root.resolve()
    base=args.mode=="game"
    trans=root/"materials"/"Translator"
    inbox=trans/"Files for translation"
    if base:
        jobs=[p for p in (inbox/"Project Zomboid_t",inbox/"Project Zomboid") if p.is_dir()]
    else:
        jobs=sorted(p for p in inbox.iterdir() if p.is_dir() and p.name.casefold() not in ("project zomboid_t","project zomboid","txt"))
    if not jobs:
        raise ValueError(f"Немає вхідних папок для режиму {args.mode} у {inbox}")
    source=root/"source"/("Project Zomboid lacal" if base else "Mods lacal")
    bundle=source/"OfflineBuild"
    old=source/".OfflineBuild.previous"
    staging=source/".OfflineBuild.pending"
    source.mkdir(parents=True,exist_ok=True)
    if old.exists() and not bundle.exists(): old.rename(bundle)
    if old.exists(): shutil.rmtree(old)
    if staging.exists(): shutil.rmtree(staging)
    staging.mkdir()
    logs=[]
    def note(*args):
        logs.append(list(args))
    modroot=root/"Contents"/"mods"/("Project_tZ_base" if base else "Project_tZ_mods")/"42.22.2"/"media"/"lua"/"shared"/"Translate"
    baseline=collect(modroot,note,tick)
    if base: merge(baseline,collect(source,note,tick,deep=False),note,"source")
    validjobs={}
    for job in jobs:
        data=collect(job,note,tick)
        if data: validjobs[job.name]=data
        else: note("Порожня папка",str(job))
    if not validjobs: raise ValueError("Вхідні папки не містять таблиць перекладу.")
    current={}
    # Recover previously exported per-mod inputs even when the inbox was emptied.
    prior=bundle/"PerMod"
    previous_names={p.name for p in prior.iterdir() if p.is_dir()} if prior.exists() else set()
    persistent=HERE/"state"
    persistent.mkdir(exist_ok=True)
    with contextlib.closing(sqlite3.connect(persistent/"translations.sqlite3")) as db:
        tr=Translator(db,args.runtime.resolve(),tick,args.device)
        for name in sorted(previous_names | validjobs.keys()):
            tick()
            previous=collect(prior/name/"JSON"/"Translate",note,tick)
            if name in validjobs:
                if not base and (source/name).is_dir() and name not in ("OfflineBuild",".OfflineBuild.pending",".OfflineBuild.previous"):
                    legacy=collect(source/name,note,tick)
                    for tab,rows in legacy.items():
                        dest=previous.setdefault(tab,{})
                        for k,v in rows.items(): dest.setdefault(k,v)
                current[name]=localize(name,validjobs[name],previous,baseline,args.languages,tr,note)
            else: current[name]=previous
            export(staging/"PerMod"/name,current[name],tick)
            extras(prior/name/"JSON"/"Translate",staging/"PerMod"/name,tick)
            if name in validjobs: extras(inbox/name,staging/"PerMod"/name,tick)
    merged={tab:dict(entries) for tab,entries in baseline.items()}
    for name,rows in current.items(): merge(merged,rows,note,name)
    # Keep previously assembled translations even if their contributing mod is unavailable.
    merge(merged,collect(bundle/"Merged"/"JSON"/"Translate",note,tick),note,"Попередня збірка")
    export(staging/"Merged",merged,tick)
    extras(bundle/"Merged"/"JSON"/"Translate",staging/"Merged",tick)
    for name in current:
        extras(staging/"PerMod"/name/"JSON"/"Translate",staging/"Merged",tick)
    if base: extras(source,staging/"Merged",tick,recursive=False)
    extras(modroot,staging/"Merged",tick)
    (staging/"report.json").write_text(json.dumps(logs,ensure_ascii=False,indent=2),"utf-8")
    tick()
    if bundle.exists(): bundle.rename(old)
    try:
        staging.rename(bundle)
    except BaseException:
        if old.exists() and not bundle.exists(): old.rename(bundle)
        raise
    if old.exists(): shutil.rmtree(old)
    print(f"Готово: {bundle}\nЗаписів у report.json: {len(logs)}")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--runtime",type=Path,default=HERE.parent/"offline_runtime")
    parser.add_argument("--mode",choices=("mods","game"),default="mods")
    parser.add_argument("--languages",nargs="+",choices=LANGS,default=LANGS)
    parser.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    args=parser.parse_args()
    state=HERE/"state"
    state.mkdir(exist_ok=True)
    import msvcrt
    with (state/"run.lock").open("a+b") as lock:
        lock.seek(0)
        try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError: raise ValueError("Інший екземпляр уже працює.")
        print("Пробіл або P — пауза / продовжити. Q — зупинити зі збереженням перекладених пакетів.",flush=True)
        project(args,Controls())

if __name__=="__main__":
    try: main()
    except (Stop,KeyboardInterrupt): print("Зупинено. Наступний запуск використає збережені пакети.")
    except (OSError,ValueError,ImportError,RuntimeError,sqlite3.Error) as e:
        sys.exit("Помилка: "+str(e))

