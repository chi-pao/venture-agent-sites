import json,subprocess
def dur(f): return float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f],capture_output=True,text=True).stdout)
scenes=[('s1',0),('s2',3.2),('s3',7.6),('s4',9.6),('s5',19.4),('s6',23.4),('s7',29.4),('s8',34.0),('s9',39.0),('s10',44.0)]
V=[('v2',3.4,'なんにちめに、うれたと、おもうでちゅ？'),('v4',16.0,'うれるかなあ……ドキドキでちゅ'),('v6',24.9,'うれたでちゅ！！'),('v7',30.6,'おされるのに、うれないでちゅ……'),('v8',34.3,'どうやったら、のびるでちゅか……'),('v9',39.2,'どうしたらのびるか、コメントでおしえてでちゅ！'),('v10',44.3,'')]
d={'total':49.5,'scenes':[{'id':a,'t0':b} for a,b in scenes],'voices':[{'n':n,'t0':t,'d':dur(n+'.wav'),'text':x} for n,t,x in V],
 'expr':[['tired',0,3.2],['normal',3.2,9.6],['typing',9.6,19.4],['normal',19.4,23.4],['surprised',23.4,24.8],['happy',24.8,29.4],['tired',29.4,34],['angry',34,36],['typing',36,39],['happy',39,44],['normal',44,49.5]]}
json.dump(d,open('tl.json','w'),ensure_ascii=False)
