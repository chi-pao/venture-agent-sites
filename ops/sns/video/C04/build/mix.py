import json,subprocess,random
d=json.load(open('tl.json'));T=d['total'];random.seed(4);S=[]
for t in (1.5,3.2,8.3,12.0,25.0,26.0,36.2,37.0,37.8,39.4,40.6): S.append(('pop.wav',t,0.8))
S.append(('rewind.wav',7.6,0.9))
for k in range(12): S.append(('key.wav',9.8+1.2*k/12+random.uniform(-.02,.02),0.7))
for k in range(52): S.append(('key.wav',13.2+2.6*k/52+random.uniform(-.02,.02),0.7))
S.append(('send.wav',15.9,0.7))
t=16.0
while t<23.0: S.append(('heart.wav',t,0.9)); t+=0.8
for k in range(7): S.append(('tick.wav',19.4+0.5*k,0.6))
S.append(('ding2.wav',23.4,1.0))
t=30.0
while t<33.4: S.append(('tick.wav',t,0.45)); t+=0.25
S.append(('whoosh.wav',44.0,0.7))
for v in d['voices']: S.append((v['n']+'.wav',v['t0'],1.6))
ins=['-i','../q1/bgm.mp3'];fl=[f'[0]atrim=20:{20+T},asetpts=PTS-STARTPTS,volume=0.10,afade=in:d=0.5,afade=out:st={T-2}:d=2[b]'];labs=['[b]'];k=1
for f,t,v in S:
    ins+=['-i',f];ms=max(0,int(t*1000));fl.append(f'[{k}]aresample=44100,volume={v},adelay={ms}|{ms}[x{k}]');labs.append(f'[x{k}]');k+=1
fl.append(''.join(labs)+f'amix=inputs={len(labs)}:normalize=0,atrim=0:{T},alimiter=limit=0.95[a]')
subprocess.run(['ffmpeg','-v','error','-y',*ins,'-filter_complex',';'.join(fl),'-map','[a]','-ar','44100','mix.m4a'],check=True);print('ok',len(S))
