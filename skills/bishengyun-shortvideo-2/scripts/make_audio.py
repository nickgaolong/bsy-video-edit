"""Mix existing local tracks with the presenter. No audio is synthesized or downloaded.

3.6.0 (koubou-video-edit lessons):
  - optional voice mastering chain (EQ + 2-stage compression + de-esser, --voice-master soft|off, default soft);
  - whole-mix loudness target (--target-lufs, default -16.0; 0 = keep old relative behaviour) via linear gain + limiter;
  - per-window voice-vs-music margin report (speech should sit >= ~15 dB above the bed; hard gate at 12 dB).
"""
from core import *
import argparse,sys,math,array
MASTER_SOFT=("highpass=f=70,equalizer=f=220:t=q:w=1.1:g=1.0,equalizer=f=380:t=q:w=1.2:g=-1.8,"
             "equalizer=f=3000:t=q:w=1:g=2.2,highshelf=f=8500:g=2,"
             "acompressor=threshold=-22dB:ratio=2.2:attack=8:release=140:knee=6,"
             "deesser=i=0.25:m=0.4:f=0.5,"
             "acompressor=threshold=-14dB:ratio=2.6:attack=2:release=70:knee=5")
BAL_MIN_MEDIAN_DB=12.0
BAL_FLOOR=0.012

def run(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def ffprobe_duration(ffprobe, path):
    r = run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    try:
        return float(r.stdout.strip().splitlines()[0])
    except Exception:
        return 0.0


def loudness(ffmpeg, path):
    r = run([ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = r.stderr or ""
    i_l, lra, peak = None, None, None
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith("I:"):
            try:
                i_l = float(s.split()[1])
            except Exception:
                pass
        elif s.startswith("LRA:"):
            try:
                lra = float(s.split()[1])
            except Exception:
                pass
        elif s.startswith("Peak:"):
            try:
                peak = float(s.split()[1])
            except Exception:
                pass
    return {"integrated_lufs": i_l, "lra": lra, "true_peak_dbfs": peak}


def _pcm(path, ar=16000):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(ar), "-f", "f32le", "-"])
    return array.array("f", raw[: len(raw) // 4 * 4])


def _frame_rms(x, ar=16000, hop=0.01):
    step = max(1, int(hop * ar))
    out = []
    for i in range(len(x) // step):
        seg = x[i * step:(i + 1) * step]
        s = 0.0
        for v in seg:
            s += v * v
        out.append(math.sqrt(s / step))
    return out


def balance(voice_path, bed_path, win=2.0, ar=16000):
    """Per-2s-window voice-vs-music margin while speaking. Returns dict or None when nothing usable."""
    v, b = _frame_rms(_pcm(voice_path, ar), ar), _frame_rms(_pcm(bed_path, ar), ar)
    n = min(len(v), len(b))
    if n < 100:
        return None
    hop = 100  # 0.01s frames
    w = max(10, int(win / 0.01))
    rows = []
    for i in range(0, n - w + 1, w):
        sv, sb = v[i:i + w], b[i:i + w]
        speak = sum(1 for r in sv if r > BAL_FLOOR) / w
        if speak < 0.25:
            continue
        rv = math.sqrt(sum(r * r for r in sv) / w)
        rb = math.sqrt(sum(r * r for r in sb) / w)
        if rb <= 1e-6:
            continue
        rows.append((round(i * 0.01, 1), round(20 * math.log10(rv / rb), 1)))
    if not rows:
        return None
    dbs = sorted(d for _, d in rows)
    mn = min(rows, key=lambda r: r[1])
    return {"win_s": win, "windows": len(rows), "median_db": round(dbs[len(dbs) // 2], 1),
            "p10_db": round(dbs[int(len(dbs) * 0.1)], 1), "min_db": mn[1], "min_at": mn[0],
            "list": rows}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project",type=Path,required=True)
    ap.add_argument("--master",default="edit/rough_cut_v3.mp4")
    ap.add_argument("--sfx-plan",default="preview/sfx.json")
    ap.add_argument("--sfx-bus")
    ap.add_argument("--bgm")
    ap.add_argument("--bgm-gain-db",type=float,default=-19)
    ap.add_argument("--sfx-volume",type=float,default=1)
    ap.add_argument("--out",default="final/audio/audio_mix.m4a")
    ap.add_argument("--verify")
    ap.add_argument("--report")
    ap.add_argument("--voice-master",choices=["soft","off"],default="soft",help="人声母带链（soft=EQ+两级压缩+去齿音；off=原声）")
    ap.add_argument("--target-lufs",type=float,default=-16.0,help="成片混音响度目标（0=不做线性归一，保持旧行为）")
    a=ap.parse_args()
    p=a.project.resolve()
    out=local(p,a.out)
    dest=local(p,a.report) if a.report else out.with_name("audio_report.json")
    verify=local(p,a.verify) if a.verify else out.with_name("sfx_verify.json")
    master=(p/a.master).resolve()
    require(len({out,dest,verify})==3 and not any(x.exists() for x in (out,dest,verify)),"请先另存旧版混音和报告")
    require(out.suffix==".m4a","输出需为 m4a")
    dur=float(probe(master)["video"]["duration"])
    out.parent.mkdir(parents=True,exist_ok=True)
    cues=[];bg=None
    with tempfile.TemporaryDirectory(dir=out.parent) as stage:
        stage=Path(stage)
        if a.voice_master=="soft":
            vsrc=stage/"voice_m.wav"
            r=subprocess.run(["ffmpeg","-v","error","-y","-i",str(master),"-map","0:a:0","-af",MASTER_SOFT,
                              "-ar","44100","-ac","2","-c:a","pcm_f32le",str(vsrc)],capture_output=True,text=True,encoding="utf-8",errors="replace")
            require(r.returncode==0,"人声母带链失败 "+((r.stderr or "")[-300:]))
        else:
            vsrc=master
        voice=loudness("ffmpeg",vsrc)
        args=["ffmpeg","-v","error","-y","-i",str(vsrc)]
        graphs=[];tracks=["[voice]"];j=0;bg=None
        if a.bgm:
            path=(p/a.bgm).resolve()
            require(path.is_file() and ffprobe_duration("ffprobe",path)>=dur,"配乐不存在或短于成片")
            j+=1
            args+=["-i",str(path)]
            graphs+=["[0:a]asplit=2[voice][side]",
                     f"[{j}:a]atrim=0:{dur},asetpts=PTS-STARTPTS,volume={a.bgm_gain_db}dB,afade=in:st=0:d={min(1.5,dur/3)},afade=out:st={max(0,dur-3)}:d={min(3,dur)}[bg]",
                     "[bg][side]sidechaincompress=threshold=0.03:ratio=5:attack=25:release=380,asplit=2[music][bed]"]
            tracks.append("[music]")
            bg=dict(path=path.name,sha256=sha(path),gain_db=a.bgm_gain_db)
        else:
            graphs.append("[0:a]anull[voice]")
        if a.sfx_bus:
            fx=(p/a.sfx_bus).resolve()
            require(fx.is_file() and abs(ffprobe_duration("ffprobe",fx)-dur)<=.06,"音效总线须与成片等长")
            plan=read(p/a.sfx_plan,{"events":[]})
            if plan.get("events"):require(plan.get("timeline")==timeline_hash(p),"请更新音效计划")
            j+=1
            args+=["-i",str(fx)]
            graphs.append(f"[{j}:a]volume={a.sfx_volume}[fx]")
            tracks.append("[fx]")
            buf=array.array("h",subprocess.check_output(["ffmpeg","-v","error","-i",str(fx),"-ac","1","-ar","12000","-f","s16le","-"]))
            for event in plan.get("events",[]):
                start=round(float(event.get("t_play", event["t"]))*12000)
                samples=buf[start:start+3000]
                rms=math.sqrt(sum(x*x for x in samples)/max(1,len(samples)))
                cues.append(dict(t=event["t"],t_play=round(float(event.get("t_play", event["t"])),3),signal=rms*a.sfx_volume>10))
        graphs.append("".join(tracks)+f"amix=inputs={len(tracks)}:normalize=0:duration=first,alimiter=limit=0.81:level=0:latency=1[mix0]")
        mix0=stage/"mix0.wav"; bed=stage/"bed.wav"
        cmd=args+["-filter_complex",";".join(graphs),"-map","[mix0]","-c:a","pcm_f32le","-ar","44100","-ac","2",str(mix0)]
        if a.bgm:
            cmd+=["-map","[bed]","-c:a","pcm_f32le","-ar","44100","-ac","2",str(bed)]
        r=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
        require(r.returncode==0,"混音失败 "+((r.stderr or "")[-400:]))
        pre=loudness("ffmpeg",mix0)
        gain=0.0
        file=stage/out.name
        # 3.7.1: 响度归一改为「限幅后迭代收敛」。旧写法在线性增益会顶破真峰值时把它钳到 -1.4 dBTP，硬档风格
        # （sharp_contrast / bold_poster，音效峰值高、事件多）前级限幅后 LUFS 只有 -21，钳完永远到不了 -16。
        # 现在：先按 pre LUFS 给初始增益，编码→量→把残差补进增益再编，最多 4 轮；残差 <=0.4 LU 提前停。
        if a.target_lufs and a.target_lufs!=0 and pre["integrated_lufs"] is not None:
            gain=max(-12.0,min(18.0,a.target_lufs-pre["integrated_lufs"]))
            mix=None
            for _pass in range(4):
                r=subprocess.run(["ffmpeg","-v","error","-y","-i",str(mix0),"-af",f"volume={gain:.2f}dB,alimiter=limit=0.83:attack=5:release=80:level=0",
                                  "-c:a","aac","-b:a","192k","-ar","44100","-ac","2",str(file)],capture_output=True,text=True,encoding="utf-8",errors="replace")
                require(r.returncode==0,"编码失败 "+((r.stderr or "")[-400:]))
                mix=loudness("ffmpeg",file)
                if mix["integrated_lufs"] is None: break
                err=a.target_lufs-mix["integrated_lufs"]
                if abs(err)<=0.4 or _pass==3: break
                gain=round(max(-12.0,min(18.0,gain+err)),2)
        else:
            r=subprocess.run(["ffmpeg","-v","error","-y","-i",str(mix0),"-af",f"volume={gain:.2f}dB,alimiter=limit=0.83:attack=5:release=80:level=0",
                              "-c:a","aac","-b:a","192k","-ar","44100","-ac","2",str(file)],capture_output=True,text=True,encoding="utf-8",errors="replace")
            require(r.returncode==0,"编码失败 "+((r.stderr or "")[-400:]))
            mix=loudness("ffmpeg",file)
        require(abs(ffprobe_duration("ffprobe",file)-dur)<=.06,"音画长度差超出 60ms")
        require(all(c["signal"] for c in cues),"音效窗口检测到静音")
        if a.target_lufs and a.target_lufs!=0:
            require(abs(mix["integrated_lufs"]-a.target_lufs)<=1.2 and mix["true_peak_dbfs"]<=-1,"响度或峰值超标 "+str(mix))
        else:
            require(abs(voice["integrated_lufs"]-mix["integrated_lufs"])<=1.5 and mix["true_peak_dbfs"]<=-1,"响度或峰值超标 "+str(mix))
        bal=balance(vsrc,bed) if a.bgm else None
        if bal:
            require(bal["median_db"]>=BAL_MIN_MEDIAN_DB,"人声比配乐只高 %.1f dB（应 ≥%.0f dB），把配乐调小或把 bgm_gain_db 调低"%(bal["median_db"],BAL_MIN_MEDIAN_DB))
        save(verify,dict(events=len(cues),ok=sum(c["signal"] for c in cues),checks=cues,mode="signal-only"))
        save(dest,dict(status="PASS",sha256=sha(file),master_sha256=sha(master),timeline=timeline_hash(p),bgm=bg,
                       loudness=dict(voice_source=voice,mix_pre_gain=pre,mix=mix),gain_db=round(gain,2),
                       target_lufs=a.target_lufs,voice_master=a.voice_master,balance=bal))
        file.rename(out)
        print("MAKE_AUDIO_OK",out)
        print("  voice=%s  mix=%.1f LUFS  TP=%.1f dBFS  gain=%+.2f dB  (target %s)"%(a.voice_master,mix["integrated_lufs"],mix["true_peak_dbfs"],gain,a.target_lufs))
        if bal:
            print("  voice-music margin: median %.1f dB, p10 %.1f dB, min %.1f dB @%.1fs (%d windows)"%(bal["median_db"],bal["p10_db"],bal["min_db"],bal["min_at"],bal["windows"]))
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,OSError,TypeError) as exc:sys.exit("混音未完成 "+str(exc))
