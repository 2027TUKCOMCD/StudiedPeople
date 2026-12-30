"""#44 final calibration and sensitivity study. Offline experiments only."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from time import perf_counter
import argparse
import csv
import numpy as np
from spoofguard import sim
from spoofguard.acceleration import AccelerationBaseline, acceleration_series, normalize_acceleration
from spoofguard.experiments import _imu_chunk
from spoofguard.scenarios import CORE

# Same noise draws and same bias per seed. Only the noise amplitude changes.
SENSORS={"MTi-30":sim.IMU_NOISE_STD,"ADIS16490-noise":0.0001109}
WINDOWS=tuple(range(10,31))
HORIZONS=(10,30,60)
N_CAL=500
EVAL_SEEDS=range(50201,50301)
RATES=(0.5,1.5,3.0)

def run(sc, profile, ids, attack, rate):
    n=sim.run_steps(sc)
    noise=sim.make_noise(ids,n,profile,imu={"enabled":True,"window_s":30})
    res=sim.run_batch(sc,attack,rate,np.arange(len(ids)),False,noise,record=True,avoidance=False)
    # Since IMU is not used for steering/detection, changing only the sensor random error
    # can be applied to recorded measurements without running the ship again.
    d=sim._imu_errors(ids,n,dict(noise["imu_config"],noise_std=SENSORS["ADIS16490-noise"]))-noise["imu_error"]
    f=res["frames"]
    return res,noise,f["imu_acc"]+d.transpose(1,0,2)

def series(res, alt, sensor, w):
    f=res["frames"]
    s=acceleration_series(f["gps"],f["imu_acc"] if sensor=="MTi-30" else alt,
                          f["imu_heading"],f["gps_ok"],window_s=w,dt=sim.DT)
    t=np.arange(len(s["acc_usable"]))[:,None]*sim.DT
    end=np.fmin(np.fmin(res["collision_t"],res["ground_t"]),res["arrive_t"])
    s["acc_usable"] &= (t<end)|np.isnan(end)
    return s

def auc(a,c):
    d=a[:,None]-c[None,:]
    return float(((d>0)+0.5*(d==0)).mean())

def stats(s, z, res, attack):
    t=np.arange(len(s["acc_usable"]))[:,None]*sim.DT
    valid=s["acc_usable"] & (True if attack=="none" else (t>=res["spoof_start"]))
    raw=np.hypot(s["acc_delta"][...,0],s["acc_delta"][...,1])
    counts=valid.sum(axis=0)
    def measure(x):
        m=np.where(valid,x,0).sum(axis=0)/np.maximum(counts,1)
        peak=np.where(valid,x,-np.inf).max(axis=0)
        k=counts>0
        return (float(m[k].mean()),float(peak[k].mean())) if k.any() else (None,None)
    return (*measure(raw),*measure(z["acc_residual"]),int(valid.sum()))

def task(case):
    sc,p=case
    n=sim.run_steps(sc);refs={}; calibration=[]; t0=perf_counter()
    acc={(s,w):(0,np.zeros(2),np.zeros(2)) for s in SENSORS for w in WINDOWS}
    for start in range(1,N_CAL+1,min(_imu_chunk(n),250)):
        ids=range(start,min(start+min(_imu_chunk(n),250),N_CAL+1))
        res,noise,alt=run(sc,p,ids,"none",0.)
        for key,(count,mean,m2) in acc.items():
            sensor,w=key
            s=series(res,alt,sensor,w)
            sample=s["acc_delta"][s["acc_usable"]]; k=len(sample)
            if not k:continue
            bm=sample.mean(axis=0); b2=((sample-bm)**2).sum(axis=0)
            diff=bm-mean
            acc[key]=(count+k,mean+diff*k/(count+k),m2+b2+diff*diff*count*k/(count+k))
        del res,noise,alt
    for (sensor,w),(count,mean,m2) in acc.items():
        std=np.sqrt(m2/count)
        refs[sensor,w]=AccelerationBaseline(w,sim.DT,tuple(mean),tuple(std),count)
        calibration.append(dict(scenario=sc,profile=p,sensor=sensor,window=w,samples=count,mean_forward=mean[0],mean_starboard=mean[1],std_forward=std[0],std_starboard=std[1]))
    print("CAL",sc,p,round(perf_counter()-t0,2),flush=True)

    normal,nn,na=run(sc,p,EVAL_SEEDS,"none",0.)
    starts=sim._spoof_t0(sim.SCENARIOS[sc],nn,np.arange(len(EVAL_SEEDS))).astype(int)
    ri=np.arange(len(EVAL_SEEDS))[:,None]
    indices={h:np.clip(starts[:,None]+np.arange(h)[None,:],0,n) for h in HORIZONS}
    inrange={h:(starts[:,None]+np.arange(h)[None,:]<=n).all(axis=1) for h in HORIZONS}
    normal_peaks={};normal_valid={};summary=[];metrics=[]
    for key,ref in refs.items():
        sensor,w=key
        s=series(normal,na,sensor,w); z=normalize_acceleration(s,ref,window_s=w,dt=sim.DT)
        normal_peaks[key]={h:z["acc_residual"][indices[h],ri].max(axis=1) for h in HORIZONS}
        normal_valid[key]={h:z["acc_usable"][indices[h],ri].all(axis=1) for h in HORIZONS}
        if w==30:
            rawmean,rawpeak,zm,zp,count=stats(s,z,normal,"none")
            summary.append(dict(scenario=sc,profile=p,sensor=sensor,window=w,attack="none",rate=0.,mean_raw=rawmean,mean_peak_raw=rawpeak,mean_z=zm,mean_peak_z=zp,samples=count))
    del normal,nn,na
    for attack,rate in [("jump",1.5)]+[(a,r) for r in RATES for a in ("accel","sine","drift")]:
        res,noise,alt=run(sc,p,EVAL_SEEDS,attack,rate)
        assert np.array_equal(res["spoof_start"],starts)
        keys=list(refs) if rate==1.5 else [k for k in refs if k[1]==30]
        # All candidates have the same eligibility on complete post-start intervals
        # (start>=60s; windows<=30s). Intersect masks anyway for fair comparisons.
        peaks={};eligible={h:inrange[h].copy() for h in HORIZONS}
        for key in keys:
            sensor,w=key
            s=series(res,alt,sensor,w);z=normalize_acceleration(s,refs[key],window_s=w,dt=sim.DT)
            peaks[key]={h:z["acc_residual"][indices[h],ri].max(axis=1) for h in HORIZONS}
            for h in HORIZONS:
                eligible[h] &= normal_valid[key][h] & z["acc_usable"][indices[h],ri].all(axis=1)
            if w==30:
                rawmean,rawpeak,zm,zp,count=stats(s,z,res,attack)
                summary.append(dict(scenario=sc,profile=p,sensor=sensor,window=w,attack=attack,rate=rate,mean_raw=rawmean,mean_peak_raw=rawpeak,mean_z=zm,mean_peak_z=zp,samples=count))
        for key in keys:
            sensor,w=key
            for h in HORIZONS:
                k=eligible[h]
                if k.any():
                    a=peaks[key][h][k];c=normal_peaks[key][h][k]
                    metrics.append(dict(scenario=sc,profile=p,sensor=sensor,window=w,attack=attack,rate=rate,horizon=h,pairs=int(k.sum()),auc=auc(a,c),median_attack_peak=float(np.median(a)),median_normal_peak=float(np.median(c))))
        del res,noise,alt
    return calibration,summary,metrics

def save(path,rows):
    with open(path,"w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="새 결과 디렉터리")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    cases=[(s,p) for p in ("random","channel") for s in CORE]
    ca=[];su=[];me=[]
    with ProcessPoolExecutor(max_workers=4) as pool:
        fut={pool.submit(task,c):c for c in cases}
        for f in as_completed(fut):
            c,s,m=f.result();ca+=c;su+=s;me+=m
            save(out/"calibration.csv",ca);save(out/"residuals.csv",su);save(out/"metrics.csv",me)
            print("DONE",fut[f],len(me),flush=True)
    print("COMPLETE",len(ca),len(su),len(me),flush=True)
